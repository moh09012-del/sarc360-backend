"""
PHEHSE 360 — Job Safety Analysis router.

Lifecycle: draft → pending_approval → approved → expired | archived
Approval is server-stamped and SoD-guarded (approver ≠ preparer); steps are
replaced atomically and only while the JSA is a draft.
"""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse import JSA, Activity, Hazard, JSAStep, Location, Risk, RiskControl, Site
from app.schemas.hse.risk import (
    JSACreate, JSADetailRead, JSAPrefillRead, JSAPrefillSuggestion, JSARead,
    JSAStepIn, JSAStepRead, JSATransitionAction, JSAUpdate, TransitionRequest,
)
from app.services.audit import log_event
from app.services.hse.numbering import next_number
from app.services.hse.workflow import transition
from app.services.permissions import check_permission, require_permission

router = APIRouter(prefix="/hse/jsas", tags=["HSE · JSA"])

_JSA_FKS: dict[str, type] = {"activity_id": Activity, "site_id": Site, "location_id": Location}

# action → target status (the workflow map validates the source status)
_ACTIONS: dict[str, str] = {
    "submit": "pending_approval",
    "approve": "approved",
    "reject": "draft",
    "expire": "expired",
    "archive": "archived",
}


async def _ensure_live(db: AsyncSession, model, entity_id, tenant_id, label: str):
    row = await ensure_tenant_owned(db, model, entity_id, tenant_id, label)
    if row is not None and getattr(row, "is_deleted", False):
        raise HTTPException(status_code=404, detail=f"{label} {entity_id} not found")
    return row


async def _get_jsa(db: AsyncSession, jsa_id: uuid.UUID, tenant_id: uuid.UUID) -> JSA:
    row = (
        await db.execute(
            select(JSA).where(
                JSA.id == jsa_id, JSA.tenant_id == tenant_id, JSA.is_deleted.is_(False)
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"hse_jsa {jsa_id} not found")
    return row


async def _validate_jsa_fks(db: AsyncSession, data: dict, tenant_id: uuid.UUID) -> None:
    for field, fk_model in _JSA_FKS.items():
        if data.get(field) is not None:
            await _ensure_live(db, fk_model, data[field], tenant_id, field)


async def _steps_of(db: AsyncSession, jsa_id: uuid.UUID, tenant_id: uuid.UUID) -> list[JSAStep]:
    return (
        await db.execute(
            select(JSAStep)
            .where(JSAStep.tenant_id == tenant_id, JSAStep.jsa_id == jsa_id)
            .order_by(JSAStep.step_no)
        )
    ).scalars().all()


# ── Prefill (before /{jsa_id} so 'prefill' never parses as a UUID) ───────────
@router.get("/prefill", response_model=JSAPrefillRead,
            summary="Prefill suggestions for a new JSA from an activity")
async def prefill(
    activity_id: uuid.UUID = Query(...),
    cu: CurrentUser = Depends(require_permission("hse_jsa", "view")),
    db: AsyncSession = Depends(get_db),
):
    activity = await _ensure_live(db, Activity, activity_id, cu.tenant_id, "activity")

    rows = (
        await db.execute(
            select(Risk, Hazard.name)
            .join(Hazard, Hazard.id == Risk.hazard_id, isouter=True)
            .where(
                Risk.tenant_id == cu.tenant_id,
                Risk.activity_id == activity_id,
                Risk.is_deleted.is_(False),
                Risk.status != "closed",
            )
            .order_by(Risk.initial_score.desc())
        )
    ).all()

    controls_by_risk: dict[uuid.UUID, list[str]] = {}
    risk_ids = [r.id for r, _ in rows]
    if risk_ids:
        controls = (
            await db.execute(
                select(RiskControl.risk_id, RiskControl.description)
                .where(RiskControl.tenant_id == cu.tenant_id, RiskControl.risk_id.in_(risk_ids))
                .order_by(RiskControl.created_at)
            )
        ).all()
        for risk_id, description in controls:
            controls_by_risk.setdefault(risk_id, []).append(description)

    return JSAPrefillRead(
        activity_id=activity.id,
        activity_name=activity.name,
        suggestions=[
            JSAPrefillSuggestion(
                risk_id=r.id, risk_number=r.risk_number, title=r.title,
                hazard_name=hazard_name, controls=controls_by_risk.get(r.id, []),
            )
            for r, hazard_name in rows
        ],
    )


# ── CRUD ─────────────────────────────────────────────────────────────────────
@router.get("", response_model=Page[JSARead], summary="List JSAs")
async def list_jsas(
    params: ListParams = Depends(),
    activity_id: uuid.UUID | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_jsa", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(JSA).where(JSA.tenant_id == cu.tenant_id, JSA.is_deleted.is_(False))
    if params.status:
        q = q.where(JSA.status == params.status)
    if params.site_id:
        q = q.where(JSA.site_id == params.site_id)
    if activity_id:
        q = q.where(JSA.activity_id == activity_id)
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(JSA.title.ilike(like), JSA.jsa_number.ilike(like)))

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()

    if params.sort:
        desc = params.sort.startswith("-")
        col = getattr(JSA, params.sort.lstrip("-"), None)
        q = q.order_by(col.desc() if desc else col.asc()) if col is not None else q
    else:
        q = q.order_by(JSA.created_at.desc())

    rows = (await db.execute(q.offset(params.offset).limit(params.page_size))).scalars().all()
    return Page.build([JSARead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@router.post("", response_model=JSARead, status_code=http_status.HTTP_201_CREATED,
             summary="Create JSA (draft)")
async def create_jsa(
    payload: JSACreate,
    cu: CurrentUser = Depends(require_permission("hse_jsa", "create")),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    await _validate_jsa_fks(db, data, cu.tenant_id)
    data["jsa_number"] = await next_number(db, cu.tenant_id, "JSA")
    row = JSA(**data, tenant_id=cu.tenant_id, prepared_by=cu.user_id, created_by=cu.user_id)
    db.add(row)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="create", entity_type="hse_jsa", entity_id=row.id,
        after_data={k: str(v) for k, v in data.items() if v is not None},
    )
    await db.refresh(row)
    return JSARead.model_validate(row)


@router.get("/{jsa_id}", response_model=JSADetailRead, summary="Get JSA with steps")
async def get_jsa(
    jsa_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_jsa", "view")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_jsa(db, jsa_id, cu.tenant_id)
    steps = await _steps_of(db, jsa_id, cu.tenant_id)
    return JSADetailRead(
        **JSARead.model_validate(row).model_dump(),
        steps=[JSAStepRead.model_validate(s) for s in steps],
    )


@router.patch("/{jsa_id}", response_model=JSARead, summary="Update JSA")
async def update_jsa(
    jsa_id: uuid.UUID,
    payload: JSAUpdate,
    cu: CurrentUser = Depends(require_permission("hse_jsa", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_jsa(db, jsa_id, cu.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    await _validate_jsa_fks(db, data, cu.tenant_id)
    before = {k: str(getattr(row, k)) for k in data if hasattr(row, k)}
    for k, v in data.items():
        setattr(row, k, v)
    row.updated_by = cu.user_id
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="update", entity_type="hse_jsa", entity_id=row.id,
        before_data=before, after_data={k: str(v) for k, v in data.items()},
    )
    await db.refresh(row)
    return JSARead.model_validate(row)


# ── Steps (atomic replace) ───────────────────────────────────────────────────
@router.put("/{jsa_id}/steps", response_model=list[JSAStepRead],
            summary="Replace all JSA steps")
async def set_steps(
    jsa_id: uuid.UUID,
    payload: list[JSAStepIn],
    cu: CurrentUser = Depends(require_permission("hse_jsa", "edit")),
    db: AsyncSession = Depends(get_db),
):
    jsa = await _get_jsa(db, jsa_id, cu.tenant_id)
    if jsa.status != "draft":
        raise HTTPException(status_code=409, detail="Steps can only be edited on a draft JSA")

    seen: set[int] = set()
    for step in payload:
        if step.step_no in seen:
            raise HTTPException(status_code=422, detail=f"Duplicate step_no {step.step_no}")
        seen.add(step.step_no)
        if step.hazard_id is not None:
            await _ensure_live(db, Hazard, step.hazard_id, cu.tenant_id, "hazard")
        if step.risk_id is not None:
            await _ensure_live(db, Risk, step.risk_id, cu.tenant_id, "risk")

    for existing in await _steps_of(db, jsa_id, cu.tenant_id):
        await db.delete(existing)
    await db.flush()

    rows = [
        JSAStep(**step.model_dump(), jsa_id=jsa_id, tenant_id=cu.tenant_id)
        for step in sorted(payload, key=lambda s: s.step_no)
    ]
    db.add_all(rows)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="update", entity_type="hse_jsa", entity_id=jsa.id,
        after_data={"steps": [s.step_no for s in rows]},
    )
    return [JSAStepRead.model_validate(r) for r in rows]


# ── Transitions ──────────────────────────────────────────────────────────────
@router.post("/{jsa_id}/transitions/{action}", response_model=JSARead,
             summary="Transition JSA status")
async def transition_jsa(
    jsa_id: uuid.UUID,
    action: JSATransitionAction,
    payload: TransitionRequest | None = None,
    cu: CurrentUser = Depends(require_permission("hse_jsa", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_jsa(db, jsa_id, cu.tenant_id)

    if action in ("approve", "reject"):
        allowed = await check_permission(cu, "hse_jsa", "approve", db)
        if not allowed:
            raise HTTPException(status_code=403, detail="Permission denied: hse_jsa.approve")
    if action == "approve" and row.prepared_by == cu.user_id:
        raise HTTPException(
            status_code=403,
            detail="Segregation of duties: preparer cannot approve own JSA",
        )

    await transition(
        db, entity_kind="jsa", entity=row, to_status=_ACTIONS[action],
        tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        notes=payload.notes if payload else None,
    )
    if action == "approve":
        row.approved_by = cu.user_id  # server-stamped
        row.approved_at = date.today()
        await db.flush()
    await db.refresh(row)
    return JSARead.model_validate(row)


routers: list[APIRouter] = [router]
