"""
PHEHSE 360 — ONE KPI engine.

KPI definitions (name, target, unit, leading/lagging) are configurable rows
in hse_kpi_definitions; each points at a registered calculator via
formula_key. Dashboards, reports and management review all call
compute_kpis() — there is exactly one place a number can come from.

Every calculator takes the same (db, tenant_id, flt) and returns a float
(or None when the denominator is empty — surfaced as "no data", never 0).
"""
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from decimal import Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.hse.action import HSEAction
from app.models.hse.audit_compliance import ComplianceRequirement, HSEAudit
from app.models.hse.incident import Incident, IncidentCategory
from app.models.hse.inspection import Inspection
from app.models.hse.observation import Observation
from app.models.hse.permit import Permit
from app.models.hse.person import Person
from app.models.hse.platform import KPIDefinition, ManhoursEntry
from app.models.hse.risk import Risk
from app.models.hse.training import TrainingRecord, TrainingRequirement


@dataclass
class KPIFilter:
    date_from: date | None = None
    date_to: date | None = None
    site_id: uuid.UUID | None = None
    contractor_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None

    @property
    def dt_from(self) -> datetime | None:
        return datetime.combine(self.date_from, time.min, tzinfo=timezone.utc) if self.date_from else None

    @property
    def dt_to(self) -> datetime | None:
        return datetime.combine(self.date_to, time.max, tzinfo=timezone.utc) if self.date_to else None


def _f(v) -> float | None:
    if v is None:
        return None
    return float(v)


# ── Shared sub-queries ───────────────────────────────────────────────────────

def _incident_where(tenant_id: uuid.UUID, flt: KPIFilter, extra=None):
    conds = [Incident.tenant_id == tenant_id, Incident.is_deleted.is_(False)]
    if flt.dt_from is not None:
        conds.append(Incident.occurred_at >= flt.dt_from)
    if flt.dt_to is not None:
        conds.append(Incident.occurred_at <= flt.dt_to)
    if flt.site_id is not None:
        conds.append(Incident.site_id == flt.site_id)
    if flt.contractor_id is not None:
        conds.append(Incident.contractor_id == flt.contractor_id)
    if flt.project_id is not None:
        conds.append(Incident.project_id == flt.project_id)
    if extra is not None:
        conds.extend(extra)
    return and_(*conds)


async def _manhours(db: AsyncSession, tenant_id: uuid.UUID, flt: KPIFilter) -> float:
    conds = [ManhoursEntry.tenant_id == tenant_id]
    if flt.site_id is not None:
        conds.append(ManhoursEntry.site_id == flt.site_id)
    if flt.date_from is not None:
        conds.append(
            (ManhoursEntry.period_year * 100 + ManhoursEntry.period_month)
            >= flt.date_from.year * 100 + flt.date_from.month
        )
    if flt.date_to is not None:
        conds.append(
            (ManhoursEntry.period_year * 100 + ManhoursEntry.period_month)
            <= flt.date_to.year * 100 + flt.date_to.month
        )
    total = (
        await db.execute(
            select(
                func.coalesce(func.sum(ManhoursEntry.employee_hours + ManhoursEntry.contractor_hours), 0)
            ).where(and_(*conds))
        )
    ).scalar_one()
    return float(total)


# ── Calculators ──────────────────────────────────────────────────────────────

async def _recordable_count(db, tenant_id, flt) -> float:
    q = (
        select(func.count(Incident.id))
        .join(IncidentCategory, IncidentCategory.id == Incident.category_id)
        .where(_incident_where(tenant_id, flt, [IncidentCategory.is_recordable.is_(True)]))
    )
    return float((await db.execute(q)).scalar_one())


async def calc_trir(db, tenant_id, flt) -> float | None:
    """TRIR = recordable incidents × 200,000 / manhours."""
    hours = await _manhours(db, tenant_id, flt)
    if hours <= 0:
        return None
    return round(await _recordable_count(db, tenant_id, flt) * 200_000 / hours, 3)


async def calc_ltifr(db, tenant_id, flt) -> float | None:
    """LTIFR = lost-time incidents × 1,000,000 / manhours."""
    hours = await _manhours(db, tenant_id, flt)
    if hours <= 0:
        return None
    q = (
        select(func.count(Incident.id))
        .join(IncidentCategory, IncidentCategory.id == Incident.category_id)
        .where(_incident_where(tenant_id, flt, [IncidentCategory.is_lost_time.is_(True)]))
    )
    lti = float((await db.execute(q)).scalar_one())
    return round(lti * 1_000_000 / hours, 3)


async def calc_incident_count(db, tenant_id, flt) -> float:
    q = (
        select(func.count(Incident.id))
        .join(IncidentCategory, IncidentCategory.id == Incident.category_id)
        .where(_incident_where(tenant_id, flt, [IncidentCategory.is_near_miss.is_(False)]))
    )
    return float((await db.execute(q)).scalar_one())


async def calc_near_miss_count(db, tenant_id, flt) -> float:
    q = (
        select(func.count(Incident.id))
        .join(IncidentCategory, IncidentCategory.id == Incident.category_id)
        .where(_incident_where(tenant_id, flt, [IncidentCategory.is_near_miss.is_(True)]))
    )
    return float((await db.execute(q)).scalar_one())


async def calc_lost_days(db, tenant_id, flt) -> float:
    q = select(func.coalesce(func.sum(Incident.lost_days), 0)).where(_incident_where(tenant_id, flt))
    return float((await db.execute(q)).scalar_one())


def _action_conds(tenant_id, flt, extra=None):
    conds = [HSEAction.tenant_id == tenant_id, HSEAction.is_deleted.is_(False)]
    if flt.site_id is not None:
        conds.append(HSEAction.site_id == flt.site_id)
    if extra:
        conds.extend(extra)
    return and_(*conds)


async def calc_open_actions(db, tenant_id, flt) -> float:
    q = select(func.count(HSEAction.id)).where(
        _action_conds(tenant_id, flt, [HSEAction.status.in_(["open", "in_progress"])])
    )
    return float((await db.execute(q)).scalar_one())


async def calc_overdue_actions(db, tenant_id, flt) -> float:
    today = datetime.now(tz=timezone.utc).date()
    q = select(func.count(HSEAction.id)).where(
        _action_conds(
            tenant_id, flt,
            [HSEAction.status.in_(["open", "in_progress"]), HSEAction.due_date < today],
        )
    )
    return float((await db.execute(q)).scalar_one())


async def calc_action_closure_rate(db, tenant_id, flt) -> float | None:
    conds = [HSEAction.tenant_id == tenant_id, HSEAction.is_deleted.is_(False),
             HSEAction.status != "cancelled"]
    if flt.dt_from is not None:
        conds.append(HSEAction.created_at >= flt.dt_from)
    if flt.dt_to is not None:
        conds.append(HSEAction.created_at <= flt.dt_to)
    if flt.site_id is not None:
        conds.append(HSEAction.site_id == flt.site_id)
    total = float((await db.execute(select(func.count(HSEAction.id)).where(and_(*conds)))).scalar_one())
    if total == 0:
        return None
    closed = float(
        (await db.execute(
            select(func.count(HSEAction.id)).where(and_(*conds, HSEAction.status.in_(["verified", "closed"])))
        )).scalar_one()
    )
    return round(closed / total * 100, 1)


async def calc_training_compliance_pct(db, tenant_id, flt) -> float | None:
    """
    % of (active person, required course) pairs covered by a valid,
    unexpired training record. Requirements resolved by job_title,
    department and mandatory-for-all courses.
    """
    from app.models.hse.training import TrainingCourse

    today = datetime.now(tz=timezone.utc).date()

    persons_q = select(Person).where(
        Person.tenant_id == tenant_id, Person.is_active.is_(True), Person.is_deleted.is_(False)
    )
    if flt.site_id is not None:
        persons_q = persons_q.where(Person.site_id == flt.site_id)
    if flt.contractor_id is not None:
        persons_q = persons_q.where(Person.contractor_id == flt.contractor_id)
    persons = (await db.execute(persons_q)).scalars().all()
    if not persons:
        return None

    reqs = (
        await db.execute(
            select(TrainingRequirement).where(
                TrainingRequirement.tenant_id == tenant_id,
                TrainingRequirement.is_active.is_(True),
            )
        )
    ).scalars().all()
    mandatory_courses = {
        c.id
        for c in (
            await db.execute(
                select(TrainingCourse).where(
                    TrainingCourse.tenant_id == tenant_id,
                    TrainingCourse.is_mandatory.is_(True),
                    TrainingCourse.is_deleted.is_(False),
                )
            )
        ).scalars()
    }

    # valid (unexpired, passed) records per person
    recs = (
        await db.execute(
            select(TrainingRecord.person_id, TrainingRecord.course_id).where(
                TrainingRecord.tenant_id == tenant_id,
                TrainingRecord.is_deleted.is_(False),
                TrainingRecord.result.in_(["passed", "attended"]),
                (TrainingRecord.expiry_date.is_(None)) | (TrainingRecord.expiry_date >= today),
            )
        )
    ).all()
    valid: dict[uuid.UUID, set[uuid.UUID]] = {}
    for pid, cid in recs:
        valid.setdefault(pid, set()).add(cid)

    required_pairs = 0
    covered_pairs = 0
    for p in persons:
        needed: set[uuid.UUID] = set(mandatory_courses)
        for r in reqs:
            if r.requirement_type == "job_title" and r.job_title and p.job_title == r.job_title:
                needed.add(r.course_id)
            elif r.requirement_type == "department" and r.department and p.department == r.department:
                needed.add(r.course_id)
        required_pairs += len(needed)
        covered_pairs += len(needed & valid.get(p.id, set()))

    if required_pairs == 0:
        return None
    return round(covered_pairs / required_pairs * 100, 1)


async def calc_permit_active_count(db, tenant_id, flt) -> float:
    conds = [Permit.tenant_id == tenant_id, Permit.is_deleted.is_(False),
             Permit.status.in_(["issued", "active", "suspended"])]
    if flt.site_id is not None:
        conds.append(Permit.site_id == flt.site_id)
    if flt.contractor_id is not None:
        conds.append(Permit.contractor_id == flt.contractor_id)
    return float((await db.execute(select(func.count(Permit.id)).where(and_(*conds)))).scalar_one())


async def calc_inspection_completion_rate(db, tenant_id, flt) -> float | None:
    conds = [Inspection.tenant_id == tenant_id, Inspection.is_deleted.is_(False),
             Inspection.status != "cancelled"]
    if flt.date_from is not None:
        conds.append(Inspection.scheduled_date >= flt.date_from)
    if flt.date_to is not None:
        conds.append(Inspection.scheduled_date <= flt.date_to)
    if flt.site_id is not None:
        conds.append(Inspection.site_id == flt.site_id)
    total = float((await db.execute(select(func.count(Inspection.id)).where(and_(*conds)))).scalar_one())
    if total == 0:
        return None
    done = float(
        (await db.execute(
            select(func.count(Inspection.id)).where(and_(*conds, Inspection.status.in_(["completed", "closed"])))
        )).scalar_one()
    )
    return round(done / total * 100, 1)


async def calc_observation_count(db, tenant_id, flt) -> float:
    conds = [Observation.tenant_id == tenant_id, Observation.is_deleted.is_(False)]
    if flt.dt_from is not None:
        conds.append(Observation.observed_at >= flt.dt_from)
    if flt.dt_to is not None:
        conds.append(Observation.observed_at <= flt.dt_to)
    if flt.site_id is not None:
        conds.append(Observation.site_id == flt.site_id)
    if flt.contractor_id is not None:
        conds.append(Observation.contractor_id == flt.contractor_id)
    return float((await db.execute(select(func.count(Observation.id)).where(and_(*conds)))).scalar_one())


async def calc_open_audit_count(db, tenant_id, flt) -> float:
    conds = [HSEAudit.tenant_id == tenant_id, HSEAudit.is_deleted.is_(False),
             HSEAudit.status.in_(["planned", "in_progress", "reporting"])]
    if flt.site_id is not None:
        conds.append(HSEAudit.site_id == flt.site_id)
    return float((await db.execute(select(func.count(HSEAudit.id)).where(and_(*conds)))).scalar_one())


async def calc_compliance_pct(db, tenant_id, flt) -> float | None:
    conds = [ComplianceRequirement.tenant_id == tenant_id,
             ComplianceRequirement.is_deleted.is_(False),
             ComplianceRequirement.compliance_status.in_(
                 ["compliant", "partial", "non_compliant"])]
    if flt.site_id is not None:
        conds.append(
            (ComplianceRequirement.site_id == flt.site_id) | (ComplianceRequirement.site_id.is_(None))
        )
    total = float(
        (await db.execute(select(func.count(ComplianceRequirement.id)).where(and_(*conds)))).scalar_one()
    )
    if total == 0:
        return None
    ok = float(
        (await db.execute(
            select(func.count(ComplianceRequirement.id)).where(
                and_(*conds, ComplianceRequirement.compliance_status == "compliant")
            )
        )).scalar_one()
    )
    return round(ok / total * 100, 1)


async def calc_high_risk_open(db, tenant_id, flt) -> float:
    """Open risks whose residual (or initial) score ≥ 15 (5x5 high band default)."""
    score = func.coalesce(Risk.residual_score, Risk.initial_score)
    conds = [Risk.tenant_id == tenant_id, Risk.is_deleted.is_(False),
             Risk.status.in_(["open", "under_review"]), score >= 15]
    if flt.site_id is not None:
        conds.append(Risk.site_id == flt.site_id)
    return float((await db.execute(select(func.count(Risk.id)).where(and_(*conds)))).scalar_one())


CALCULATORS = {
    "trir": calc_trir,
    "ltifr": calc_ltifr,
    "incident_count": calc_incident_count,
    "near_miss_count": calc_near_miss_count,
    "lost_days": calc_lost_days,
    "open_actions": calc_open_actions,
    "overdue_actions": calc_overdue_actions,
    "action_closure_rate": calc_action_closure_rate,
    "training_compliance_pct": calc_training_compliance_pct,
    "permit_active_count": calc_permit_active_count,
    "inspection_completion_rate": calc_inspection_completion_rate,
    "observation_count": calc_observation_count,
    "open_audit_count": calc_open_audit_count,
    "compliance_pct": calc_compliance_pct,
    "high_risk_open": calc_high_risk_open,
}


async def compute_kpis(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    flt: KPIFilter,
    codes: list[str] | None = None,
) -> list[dict]:
    """Compute all enabled KPI definitions (or a subset by code)."""
    q = select(KPIDefinition).where(
        KPIDefinition.tenant_id == tenant_id, KPIDefinition.is_enabled.is_(True)
    ).order_by(KPIDefinition.display_order)
    if codes:
        q = q.where(KPIDefinition.code.in_(codes))
    defs = (await db.execute(q)).scalars().all()

    out: list[dict] = []
    for d in defs:
        calc = CALCULATORS.get(d.formula_key)
        value = await calc(db, tenant_id, flt) if calc else None
        target = _f(d.target_value)
        status = "no_data"
        if value is not None:
            if target is None:
                status = "info"
            elif d.direction == "lower_better":
                status = "on_target" if value <= target else "off_target"
            else:
                status = "on_target" if value >= target else "off_target"
        out.append({
            "code": d.code,
            "name": d.name,
            "unit": d.unit,
            "category": d.category,
            "direction": d.direction,
            "target": target,
            "value": value,
            "status": status,
        })
    return out
