"""
PHEHSE 360 — ONE notification engine.

  notify()       — create in-app notifications for users/roles
  run_sweep()    — evaluate every enabled NotificationRule against live data
                   (expiring training/certs, overdue actions, pending permit
                   approvals, risk reviews due, expiring documents, ...)

The sweep is idempotent per day: a (user, type, entity) notification is not
re-created if an unread one already exists.
"""
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.hse.action import HSEAction
from app.models.hse.audit_compliance import ComplianceRequirement
from app.models.hse.master import Contractor
from app.models.hse.permit import Permit
from app.models.hse.person import Person
from app.models.hse.platform import Document, HSENotification, NotificationRule
from app.models.hse.risk import Risk
from app.models.hse.training import PersonCompetency, TrainingRecord
from app.models.tenant import Role, UserRole
from app.models.user import User


async def _role_user_ids(db: AsyncSession, tenant_id: uuid.UUID, role_codes: list[str]) -> list[uuid.UUID]:
    rows = await db.execute(
        select(UserRole.user_id)
        .join(Role, Role.id == UserRole.role_id)
        .where(UserRole.tenant_id == tenant_id, Role.code.in_(role_codes))
    )
    return list({r[0] for r in rows.all()})


async def notify(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    user_ids: list[uuid.UUID],
    notification_type: str,
    title: str,
    message: str | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    dedupe: bool = True,
) -> int:
    """Create notifications; skips users who already have an unread copy."""
    created = 0
    for uid in set(user_ids):
        if dedupe and entity_id is not None:
            existing = (
                await db.execute(
                    select(HSENotification.id).where(
                        and_(
                            HSENotification.tenant_id == tenant_id,
                            HSENotification.user_id == uid,
                            HSENotification.notification_type == notification_type,
                            HSENotification.entity_id == entity_id,
                            HSENotification.is_read.is_(False),
                        )
                    )
                )
            ).scalar_one_or_none()
            if existing:
                continue
        db.add(
            HSENotification(
                tenant_id=tenant_id,
                user_id=uid,
                notification_type=notification_type,
                title=title,
                message=message,
                entity_type=entity_type,
                entity_id=entity_id,
            )
        )
        created += 1
    await db.flush()
    return created


async def run_sweep(db: AsyncSession, tenant_id: uuid.UUID) -> dict[str, int]:
    """Evaluate all enabled rules for a tenant. Returns counts per rule."""
    today = datetime.now(tz=timezone.utc).date()
    rules = (
        await db.execute(
            select(NotificationRule).where(
                NotificationRule.tenant_id == tenant_id,
                NotificationRule.is_enabled.is_(True),
            )
        )
    ).scalars().all()

    results: dict[str, int] = {}
    for rule in rules:
        role_codes = [r.strip() for r in rule.notify_roles.split(",") if r.strip()]
        role_users = await _role_user_ids(db, tenant_id, role_codes)
        horizon = today + timedelta(days=rule.days_before)
        count = 0

        if rule.rule_type == "training_expiring":
            rows = (
                await db.execute(
                    select(TrainingRecord, Person.full_name)
                    .join(Person, Person.id == TrainingRecord.person_id)
                    .where(
                        TrainingRecord.tenant_id == tenant_id,
                        TrainingRecord.expiry_date.is_not(None),
                        TrainingRecord.expiry_date <= horizon,
                        TrainingRecord.expiry_date >= today,
                        TrainingRecord.is_deleted.is_(False),
                    )
                )
            ).all()
            for rec, person_name in rows:
                count += await notify(
                    db, tenant_id=tenant_id, user_ids=role_users,
                    notification_type=rule.rule_type,
                    title=f"Training expiring {rec.expiry_date}: {person_name}",
                    entity_type="training_record", entity_id=rec.id,
                )

        elif rule.rule_type == "competency_expiring":
            rows = (
                await db.execute(
                    select(PersonCompetency, Person.full_name)
                    .join(Person, Person.id == PersonCompetency.person_id)
                    .where(
                        PersonCompetency.tenant_id == tenant_id,
                        PersonCompetency.expiry_date.is_not(None),
                        PersonCompetency.expiry_date <= horizon,
                        PersonCompetency.expiry_date >= today,
                    )
                )
            ).all()
            for rec, person_name in rows:
                count += await notify(
                    db, tenant_id=tenant_id, user_ids=role_users,
                    notification_type=rule.rule_type,
                    title=f"Competency expiring {rec.expiry_date}: {person_name}",
                    entity_type="person_competency", entity_id=rec.id,
                )

        elif rule.rule_type in ("action_overdue", "action_due_soon"):
            overdue = rule.rule_type == "action_overdue"
            cond = HSEAction.due_date < today if overdue else and_(
                HSEAction.due_date >= today, HSEAction.due_date <= horizon
            )
            rows = (
                await db.execute(
                    select(HSEAction).where(
                        HSEAction.tenant_id == tenant_id,
                        HSEAction.status.in_(["open", "in_progress"]),
                        HSEAction.is_deleted.is_(False),
                        cond,
                    )
                )
            ).scalars().all()
            for act in rows:
                targets = list(role_users)
                if rule.notify_owner and act.owner_user_id:
                    targets.append(act.owner_user_id)
                label = "overdue" if overdue else f"due {act.due_date}"
                count += await notify(
                    db, tenant_id=tenant_id, user_ids=targets,
                    notification_type=rule.rule_type,
                    title=f"Action {act.action_number} {label}: {act.title[:80]}",
                    entity_type="hse_action", entity_id=act.id,
                )

        elif rule.rule_type == "permit_pending_approval":
            rows = (
                await db.execute(
                    select(Permit).where(
                        Permit.tenant_id == tenant_id,
                        Permit.status == "submitted",
                        Permit.is_deleted.is_(False),
                    )
                )
            ).scalars().all()
            for p in rows:
                count += await notify(
                    db, tenant_id=tenant_id, user_ids=role_users,
                    notification_type=rule.rule_type,
                    title=f"Permit {p.permit_number} awaiting approval: {p.title[:80]}",
                    entity_type="permit", entity_id=p.id,
                )

        elif rule.rule_type == "risk_review_due":
            rows = (
                await db.execute(
                    select(Risk).where(
                        Risk.tenant_id == tenant_id,
                        Risk.review_date.is_not(None),
                        Risk.review_date <= horizon,
                        Risk.status.in_(["open", "under_review", "accepted"]),
                        Risk.is_deleted.is_(False),
                    )
                )
            ).scalars().all()
            for r in rows:
                targets = list(role_users)
                if rule.notify_owner and r.owner_user_id:
                    targets.append(r.owner_user_id)
                count += await notify(
                    db, tenant_id=tenant_id, user_ids=targets,
                    notification_type=rule.rule_type,
                    title=f"Risk review due {r.review_date}: {r.risk_number} {r.title[:70]}",
                    entity_type="risk", entity_id=r.id,
                )

        elif rule.rule_type == "document_expiring":
            rows = (
                await db.execute(
                    select(Document).where(
                        Document.tenant_id == tenant_id,
                        Document.expiry_date.is_not(None),
                        Document.expiry_date <= horizon,
                        Document.expiry_date >= today,
                        Document.is_deleted.is_(False),
                    )
                )
            ).scalars().all()
            for d in rows:
                targets = list(role_users)
                if rule.notify_owner and d.owner_user_id:
                    targets.append(d.owner_user_id)
                count += await notify(
                    db, tenant_id=tenant_id, user_ids=targets,
                    notification_type=rule.rule_type,
                    title=f"Document expiring {d.expiry_date}: {d.title[:80]}",
                    entity_type="document", entity_id=d.id,
                )

        elif rule.rule_type == "compliance_review_due":
            rows = (
                await db.execute(
                    select(ComplianceRequirement).where(
                        ComplianceRequirement.tenant_id == tenant_id,
                        ComplianceRequirement.review_date.is_not(None),
                        ComplianceRequirement.review_date <= horizon,
                        ComplianceRequirement.is_deleted.is_(False),
                    )
                )
            ).scalars().all()
            for c in rows:
                targets = list(role_users)
                if rule.notify_owner and c.responsible_user_id:
                    targets.append(c.responsible_user_id)
                count += await notify(
                    db, tenant_id=tenant_id, user_ids=targets,
                    notification_type=rule.rule_type,
                    title=f"Compliance review due {c.review_date}: {c.title[:80]}",
                    entity_type="compliance_requirement", entity_id=c.id,
                )

        elif rule.rule_type == "contractor_prequal_expiring":
            rows = (
                await db.execute(
                    select(Contractor).where(
                        Contractor.tenant_id == tenant_id,
                        Contractor.prequalification_expiry.is_not(None),
                        Contractor.prequalification_expiry <= horizon,
                        Contractor.is_deleted.is_(False),
                    )
                )
            ).scalars().all()
            for c in rows:
                count += await notify(
                    db, tenant_id=tenant_id, user_ids=role_users,
                    notification_type=rule.rule_type,
                    title=f"Contractor prequalification expiring {c.prequalification_expiry}: {c.name[:80]}",
                    entity_type="contractor", entity_id=c.id,
                )

        results[rule.rule_type] = count

    return results
