"""
PHEHSE 360 — management review: CRUD + live consolidated data pack.
The manager never assembles this data by hand; the pack is computed from
the same sources as every dashboard.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status as http_status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse.action import Finding, HSEAction
from app.models.hse.audit_compliance import HSEAudit
from app.models.hse.environment import WasteRecord
from app.models.hse.incident import Incident, IncidentCategory
from app.models.hse.master import Contractor
from app.models.hse.platform import ManagementReview
from app.models.hse.risk import Risk
from app.schemas.hse.platform import (
    ManagementReviewCreate, ManagementReviewRead, ManagementReviewUpdate,
)
from app.services.audit import log_event
from app.services.hse.kpi_engine import KPIFilter, compute_kpis
from app.services.hse.numbering import next_number
from app.services.permissions import require_permission

router = APIRouter(prefix="/hse/management-reviews", tags=["HSE · Management Review"])

_TRANSITIONS = {"draft": {"held"}, "held": {"closed"}}


async def _get_review(db: AsyncSession, rid: uuid.UUID, tenant_id: uuid.UUID) -> ManagementReview:
    row = (
        await db.execute(
            select(ManagementReview).where(
                ManagementReview.id == rid,
                ManagementReview.tenant_id == tenant_id,
                ManagementReview.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Management review not found")
    return row


@router.get("", response_model=Page[ManagementReviewRead], summary="List reviews")
async def list_reviews(
    params: ListParams = Depends(),
    cu: CurrentUser = Depends(require_permission("hse_kpi", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(ManagementReview).where(ManagementReview.tenant_id == cu.tenant_id,
                                       ManagementReview.is_deleted.is_(False))
    if params.status:
        q = q.where(ManagementReview.status == params.status)
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(ManagementReview.period_end.desc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([ManagementReviewRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@router.post("", response_model=ManagementReviewRead,
             status_code=http_status.HTTP_201_CREATED, summary="Create review")
async def create_review(
    payload: ManagementReviewCreate,
    cu: CurrentUser = Depends(require_permission("hse_kpi", "create")),
    db: AsyncSession = Depends(get_db),
):
    if payload.period_end < payload.period_start:
        raise HTTPException(status_code=422, detail="period_end before period_start")
    row = ManagementReview(**payload.model_dump(), tenant_id=cu.tenant_id,
                           review_number=await next_number(db, cu.tenant_id, "MRV"),
                           created_by=cu.user_id)
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return ManagementReviewRead.model_validate(row)


@router.get("/{rid}", response_model=ManagementReviewRead, summary="Get review")
async def get_review(
    rid: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_kpi", "view")),
    db: AsyncSession = Depends(get_db),
):
    return ManagementReviewRead.model_validate(await _get_review(db, rid, cu.tenant_id))


@router.patch("/{rid}", response_model=ManagementReviewRead, summary="Update review")
async def update_review(
    rid: uuid.UUID,
    payload: ManagementReviewUpdate,
    cu: CurrentUser = Depends(require_permission("hse_kpi", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_review(db, rid, cu.tenant_id)
    if row.status == "closed":
        raise HTTPException(status_code=409, detail="Closed reviews are immutable")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    row.updated_by = cu.user_id
    await db.flush()
    await db.refresh(row)
    return ManagementReviewRead.model_validate(row)


@router.post("/{rid}/transitions/{action}", summary="Review transition (draft→held→closed)")
async def review_transition(
    rid: uuid.UUID,
    action: str,
    cu: CurrentUser = Depends(require_permission("hse_kpi", "approve")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_review(db, rid, cu.tenant_id)
    target = {"hold": "held", "held": "held", "close": "closed", "closed": "closed"}.get(action)
    if target is None or target not in _TRANSITIONS.get(row.status, set()):
        raise HTTPException(status_code=409,
                            detail=f"Illegal transition {row.status} → {action}")
    before = row.status
    row.status = target
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action=f"transition:{target}", entity_type="hse_management_review",
                    entity_id=row.id, before_data={"status": before},
                    after_data={"status": target})
    return {"status": row.status}


@router.get("/{rid}/pack", summary="Live consolidated data pack for the review period")
async def review_pack(
    rid: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_kpi", "view")),
    db: AsyncSession = Depends(get_db),
):
    review = await _get_review(db, rid, cu.tenant_id)
    flt = KPIFilter(date_from=review.period_start, date_to=review.period_end)
    kpis = await compute_kpis(db, cu.tenant_id, flt)

    incidents_by_cat = (
        await db.execute(
            select(IncidentCategory.name, func.count(Incident.id))
            .join(Incident, Incident.category_id == IncidentCategory.id)
            .where(Incident.tenant_id == cu.tenant_id,
                   Incident.is_deleted.is_(False),
                   Incident.occurred_at >= flt.dt_from,
                   Incident.occurred_at <= flt.dt_to)
            .group_by(IncidentCategory.name)
        )
    ).all()

    score = func.coalesce(Risk.residual_score, Risk.initial_score)
    top_risks = (
        await db.execute(
            select(Risk).where(Risk.tenant_id == cu.tenant_id,
                               Risk.is_deleted.is_(False),
                               Risk.status.in_(["open", "under_review", "accepted"]))
            .order_by(score.desc()).limit(5)
        )
    ).scalars().all()

    from datetime import datetime, timezone
    today = datetime.now(tz=timezone.utc).date()
    overdue_actions = (
        await db.execute(
            select(HSEAction).where(
                HSEAction.tenant_id == cu.tenant_id,
                HSEAction.is_deleted.is_(False),
                HSEAction.status.in_(["open", "in_progress"]),
                HSEAction.due_date < today,
            ).order_by(HSEAction.due_date).limit(20)
        )
    ).scalars().all()

    audit_status = (
        await db.execute(
            select(HSEAudit.status, func.count(HSEAudit.id))
            .where(HSEAudit.tenant_id == cu.tenant_id, HSEAudit.is_deleted.is_(False))
            .group_by(HSEAudit.status)
        )
    ).all()
    open_findings = (
        await db.execute(
            select(func.count(Finding.id)).where(
                Finding.tenant_id == cu.tenant_id, Finding.is_deleted.is_(False),
                Finding.status != "closed",
            )
        )
    ).scalar_one()

    contractor_scores = (
        await db.execute(
            select(Contractor.name, Contractor.performance_score)
            .where(Contractor.tenant_id == cu.tenant_id,
                   Contractor.is_deleted.is_(False),
                   Contractor.performance_score.is_not(None))
            .order_by(Contractor.performance_score.desc())
        )
    ).all()

    waste_totals = (
        await db.execute(
            select(WasteRecord.waste_type, func.sum(WasteRecord.quantity))
            .where(WasteRecord.tenant_id == cu.tenant_id,
                   WasteRecord.is_deleted.is_(False),
                   WasteRecord.record_date >= review.period_start,
                   WasteRecord.record_date <= review.period_end)
            .group_by(WasteRecord.waste_type)
        )
    ).all()

    return {
        "review": ManagementReviewRead.model_validate(review).model_dump(mode="json"),
        "kpis": kpis,
        "incidents_by_category": {n: int(c) for n, c in incidents_by_cat},
        "top_risks": [
            {"id": str(r.id), "risk_number": r.risk_number, "title": r.title,
             "initial_score": r.initial_score, "residual_score": r.residual_score,
             "status": r.status}
            for r in top_risks
        ],
        "overdue_actions": [
            {"id": str(a.id), "action_number": a.action_number, "title": a.title,
             "due_date": a.due_date.isoformat(), "priority": a.priority,
             "owner_user_id": str(a.owner_user_id) if a.owner_user_id else None}
            for a in overdue_actions
        ],
        "audit_summary": {"by_status": {s: int(c) for s, c in audit_status},
                          "open_findings": int(open_findings)},
        "contractor_performance": [
            {"name": n, "score": float(s)} for n, s in contractor_scores[:6]
        ],
        "waste_totals": {t: float(q) for t, q in waste_totals},
    }


routers: list[APIRouter] = [router]
