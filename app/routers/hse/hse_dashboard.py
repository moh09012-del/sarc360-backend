"""
PHEHSE 360 — HSE dashboard endpoint. Every number comes from the KPI engine
or a real aggregate query — nothing is stored or invented.
"""
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse.action import HSEAction
from app.models.hse.incident import Incident, IncidentCategory
from app.models.hse.master import Site
from app.models.hse.observation import Observation
from app.models.hse.permit import Permit, PermitType
from app.services.hse.kpi_engine import KPIFilter, compute_kpis
from app.services.permissions import require_permission

router = APIRouter(prefix="/hse/dashboard", tags=["HSE · Dashboard"])


@router.get("", summary="HSE dashboard (KPIs + panels)")
async def dashboard(
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    site_id: uuid.UUID | None = Query(None),
    contractor_id: uuid.UUID | None = Query(None),
    project_id: uuid.UUID | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_kpi", "view")),
    db: AsyncSession = Depends(get_db),
):
    flt = KPIFilter(date_from=date_from, date_to=date_to, site_id=site_id,
                    contractor_id=contractor_id, project_id=project_id)
    kpis = await compute_kpis(db, cu.tenant_id, flt)

    # ── 12-month incident trend (recordable / near miss / other) ─────────
    now = datetime.now(tz=timezone.utc)
    trend_start = (now.replace(day=1) - timedelta(days=365)).replace(day=1)
    month_col = func.to_char(func.date_trunc("month", Incident.occurred_at), "YYYY-MM")
    conds = [Incident.tenant_id == cu.tenant_id, Incident.is_deleted.is_(False),
             Incident.occurred_at >= trend_start]
    if site_id:
        conds.append(Incident.site_id == site_id)
    trend_rows = (
        await db.execute(
            select(
                month_col.label("month"),
                func.sum(case((IncidentCategory.is_near_miss.is_(True), 1), else_=0)),
                func.sum(case((Incident.is_recordable.is_(True), 1), else_=0)),
                func.count(Incident.id),
            )
            .join(IncidentCategory, IncidentCategory.id == Incident.category_id)
            .where(*conds)
            .group_by("month")
            .order_by("month")
        )
    ).all()
    by_month = {m: (nm, rec, total) for m, nm, rec, total in trend_rows}
    trend = []
    cursor = trend_start
    for _ in range(13):
        key = cursor.strftime("%Y-%m")
        nm, rec, total = by_month.get(key, (0, 0, 0))
        trend.append({
            "month": key,
            "recordable": int(rec),
            "near_miss": int(nm),
            "other": int(total) - int(rec) - int(nm),
        })
        cursor = (cursor + timedelta(days=32)).replace(day=1)
    trend = trend[-12:]

    # ── Actions summary ───────────────────────────────────────────────────
    aconds = [HSEAction.tenant_id == cu.tenant_id, HSEAction.is_deleted.is_(False)]
    if site_id:
        aconds.append(HSEAction.site_id == site_id)
    status_rows = (
        await db.execute(
            select(HSEAction.status, func.count(HSEAction.id))
            .where(*aconds).group_by(HSEAction.status)
        )
    ).all()
    today = now.date()
    overdue = (
        await db.execute(
            select(func.count(HSEAction.id)).where(
                *aconds, HSEAction.status.in_(["open", "in_progress"]),
                HSEAction.due_date < today,
            )
        )
    ).scalar_one()
    actions_summary = {s: int(c) for s, c in status_rows}
    actions_summary["overdue"] = int(overdue)

    # ── Observation breakdown for the filtered period ─────────────────────
    oconds = [Observation.tenant_id == cu.tenant_id, Observation.is_deleted.is_(False)]
    if flt.dt_from is not None:
        oconds.append(Observation.observed_at >= flt.dt_from)
    if flt.dt_to is not None:
        oconds.append(Observation.observed_at <= flt.dt_to)
    if site_id:
        oconds.append(Observation.site_id == site_id)
    obs_rows = (
        await db.execute(
            select(Observation.observation_type, func.count(Observation.id))
            .where(*oconds).group_by(Observation.observation_type)
        )
    ).all()

    # ── Live permits ──────────────────────────────────────────────────────
    pconds = [Permit.tenant_id == cu.tenant_id, Permit.is_deleted.is_(False),
              Permit.status.in_(["issued", "active", "suspended"])]
    if site_id:
        pconds.append(Permit.site_id == site_id)
    permit_rows = (
        await db.execute(
            select(Permit, PermitType.name, Site.name)
            .join(PermitType, PermitType.id == Permit.permit_type_id)
            .outerjoin(Site, Site.id == Permit.site_id)
            .where(*pconds)
            .order_by(Permit.valid_to.asc().nullslast())
            .limit(10)
        )
    ).all()

    # ── Recent incidents ──────────────────────────────────────────────────
    iconds = [Incident.tenant_id == cu.tenant_id, Incident.is_deleted.is_(False)]
    if site_id:
        iconds.append(Incident.site_id == site_id)
    recent = (
        await db.execute(
            select(Incident, IncidentCategory.name)
            .join(IncidentCategory, IncidentCategory.id == Incident.category_id)
            .where(*iconds)
            .order_by(Incident.occurred_at.desc())
            .limit(5)
        )
    ).all()

    return {
        "kpis": kpis,
        "incident_trend": trend,
        "actions_summary": actions_summary,
        "observation_breakdown": {t: int(c) for t, c in obs_rows},
        "open_permits": [
            {"id": str(p.id), "permit_number": p.permit_number, "title": p.title,
             "type_name": tname, "site_name": sname,
             "valid_to": p.valid_to.isoformat() if p.valid_to else None,
             "status": p.status}
            for p, tname, sname in permit_rows
        ],
        "recent_incidents": [
            {"id": str(i.id), "incident_number": i.incident_number, "title": i.title,
             "category_name": cname, "severity": i.severity, "status": i.status,
             "occurred_at": i.occurred_at.isoformat()}
            for i, cname in recent
        ],
    }


routers: list[APIRouter] = [router]
