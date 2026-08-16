"""
PHEHSE 360 — THE central action (CAPA) engine.

Every module raises actions through create_action(); none keeps its own
action list. The polymorphic (source_type, source_id) pair is validated
against the real source table in the same tenant before insert.
"""
import uuid
from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.hse.action import ACTION_SOURCE_TYPES, Finding, HSEAction
from app.services.audit import log_event
from app.services.hse.numbering import next_number

# source_type → model (imported lazily to avoid cycles)
def _source_model(source_type: str):
    from app.models.hse.audit_compliance import ComplianceRequirement, HSEAudit
    from app.models.hse.emergency import EmergencyDrill
    from app.models.hse.incident import Incident
    from app.models.hse.inspection import Inspection
    from app.models.hse.observation import Observation
    from app.models.hse.platform import ManagementReview
    from app.models.hse.risk import Risk

    return {
        "incident": Incident,
        "inspection": Inspection,
        "audit": HSEAudit,
        "observation": Observation,
        "risk": Risk,
        "compliance": ComplianceRequirement,
        "management_review": ManagementReview,
        "drill": EmergencyDrill,
    }.get(source_type)


async def validate_source(
    db: AsyncSession, tenant_id: uuid.UUID, source_type: str, source_id: uuid.UUID | None
) -> None:
    """Raise 422 if the polymorphic source reference is invalid."""
    if source_type not in ACTION_SOURCE_TYPES:
        raise HTTPException(status_code=422, detail=f"Unknown source_type '{source_type}'")
    if source_type == "other" or source_id is None:
        return
    model = _source_model(source_type)
    if model is None:
        return
    row = (
        await db.execute(
            select(model.id).where(model.id == source_id, model.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=422,
            detail=f"{source_type} {source_id} not found in this tenant",
        )


async def create_action(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    title: str,
    due_date: date,
    source_type: str = "other",
    source_id: uuid.UUID | None = None,
    finding_id: uuid.UUID | None = None,
    description: str | None = None,
    action_type: str = "corrective",
    priority: str = "medium",
    owner_user_id: uuid.UUID | None = None,
    owner_person_id: uuid.UUID | None = None,
    site_id: uuid.UUID | None = None,
) -> HSEAction:
    """Create a centralized action. Flushes; caller commits."""
    await validate_source(db, tenant_id, source_type, source_id)

    if finding_id is not None:
        finding = (
            await db.execute(
                select(Finding).where(Finding.id == finding_id, Finding.tenant_id == tenant_id)
            )
        ).scalar_one_or_none()
        if finding is None:
            raise HTTPException(status_code=422, detail="finding_id not found in this tenant")
        if finding.status == "open":
            finding.status = "actioned"

    action = HSEAction(
        tenant_id=tenant_id,
        action_number=await next_number(db, tenant_id, "ACT"),
        title=title,
        description=description,
        source_type=source_type,
        source_id=source_id,
        finding_id=finding_id,
        action_type=action_type,
        priority=priority,
        owner_user_id=owner_user_id,
        owner_person_id=owner_person_id,
        site_id=site_id,
        due_date=due_date,
        created_by=actor_user_id,
    )
    db.add(action)
    await db.flush()
    await log_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        action="create",
        entity_type="hse_actions",
        entity_id=action.id,
        after_data={"action_number": action.action_number, "source_type": source_type,
                    "source_id": str(source_id) if source_id else None},
    )
    return action


def is_overdue(action: HSEAction, today: date | None = None) -> bool:
    """Overdue = past due and not finished. Computed, never stored."""
    today = today or datetime.now(tz=timezone.utc).date()
    return action.status in ("open", "in_progress") and action.due_date < today
