"""
PHEHSE 360 — risk module routers: hazard library (factory CRUD) + risk
register with controls, PPE/training links, transitions and the 360° view.

Levels are never stored — they are derived from the configurable matrix via
app.services.hse.risk_service on every read.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse import (
    Activity, Hazard, HSEAction, Incident, Location, PPEItem, Risk, RiskControl,
    RiskMatrixLevel, RiskPPELink, RiskTrainingLink, Site, TrainingCourse,
)
from app.routers.hse.factory import build_crud_router
from app.schemas.hse.risk import (
    ActionSummary, CourseSummary, HazardCreate, HazardRead, HazardUpdate,
    IncidentSummary, PPEItemSummary, RiskControlCreate, RiskControlRead,
    RiskControlUpdate, RiskCreate, RiskFullRead, RiskPPELinkRead, RiskRead,
    RiskTrainingLinkRead, RiskTransitionAction, RiskUpdate, TransitionRequest,
)
from app.services.audit import log_event
from app.services.hse.numbering import next_number
from app.services.hse.risk_service import level_for, score
from app.services.hse.workflow import transition
from app.services.permissions import require_permission

hazards_router = build_crud_router(
    model=Hazard, prefix="/hse/hazards", tag="HSE · Hazards", module="hse_risk",
    schema_create=HazardCreate, schema_update=HazardUpdate, schema_read=HazardRead,
    entity_type="hse_hazard", search_fields=["code", "name", "category"],
    default_sort="code",
)


risks_router = APIRouter(prefix="/hse/risks", tags=["HSE · Risk register"])

_RISK_FKS: dict[str, type] = {
    "hazard_id": Hazard, "activity_id": Activity, "site_id": Site, "location_id": Location,
}


async def _ensure_live(db: AsyncSession, model, entity_id, tenant_id, label: str):
    row = await ensure_tenant_owned(db, model, entity_id, tenant_id, label)
    if row is not None and getattr(row, "is_deleted", False):
        raise HTTPException(status_code=404, detail=f"{label} {entity_id} not found")
    return row


async def _get_risk(db: AsyncSession, risk_id: uuid.UUID, tenant_id: uuid.UUID) -> Risk:
    row = (
        await db.execute(
            select(Risk).where(
                Risk.id == risk_id, Risk.tenant_id == tenant_id, Risk.is_deleted.is_(False)
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"hse_risk {risk_id} not found")
    return row


async def _validate_risk_fks(db: AsyncSession, data: dict, tenant_id: uuid.UUID) -> None:
    for field, fk_model in _RISK_FKS.items():
        if data.get(field) is not None:
            await _ensure_live(db, fk_model, data[field], tenant_id, field)


def _check_residual_pair(likelihood: int | None, severity: int | None) -> None:
    if (likelihood is None) != (severity is None):
        raise HTTPException(
            status_code=422,
            detail="residual_likelihood and residual_severity must be set together",
        )


async def _risk_read(db: AsyncSession, tenant_id: uuid.UUID, row: Risk) -> RiskRead:
    out = RiskRead.model_validate(row)
    out.initial_level = await level_for(db, tenant_id, row.initial_likelihood, row.initial_severity)
    if row.residual_likelihood is not None and row.residual_severity is not None:
        out.residual_level = await level_for(
            db, tenant_id, row.residual_likelihood, row.residual_severity
        )
    return out


# ── Risks ────────────────────────────────────────────────────────────────────
@risks_router.get("", response_model=Page[RiskRead], summary="List risks")
async def list_risks(
    params: ListParams = Depends(),
    activity_id: uuid.UUID | None = Query(None),
    location_id: uuid.UUID | None = Query(None),
    hazard_id: uuid.UUID | None = Query(None),
    level: str | None = Query(
        None, description="Configured level name; matches the effective (residual, else initial) score band"
    ),
    cu: CurrentUser = Depends(require_permission("hse_risk", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(Risk).where(Risk.tenant_id == cu.tenant_id, Risk.is_deleted.is_(False))
    if params.status:
        q = q.where(Risk.status == params.status)
    if params.site_id:
        q = q.where(Risk.site_id == params.site_id)
    if activity_id:
        q = q.where(Risk.activity_id == activity_id)
    if location_id:
        q = q.where(Risk.location_id == location_id)
    if hazard_id:
        q = q.where(Risk.hazard_id == hazard_id)
    if level:
        band = (
            await db.execute(
                select(RiskMatrixLevel).where(
                    RiskMatrixLevel.tenant_id == cu.tenant_id, RiskMatrixLevel.name == level
                )
            )
        ).scalar_one_or_none()
        if band is None:
            raise HTTPException(status_code=422, detail=f"Risk level '{level}' is not configured")
        q = q.where(
            func.coalesce(Risk.residual_score, Risk.initial_score).between(
                band.min_score, band.max_score
            )
        )
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(Risk.title.ilike(like), Risk.risk_number.ilike(like)))

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()

    if params.sort:
        desc = params.sort.startswith("-")
        col = getattr(Risk, params.sort.lstrip("-"), None)
        q = q.order_by(col.desc() if desc else col.asc()) if col is not None else q
    else:
        q = q.order_by(Risk.created_at.desc())

    rows = (await db.execute(q.offset(params.offset).limit(params.page_size))).scalars().all()

    # Matrix has at most 25 cells — memoize per (L, S) pair for the page.
    memo: dict[tuple[int, int], str] = {}

    async def _lvl(likelihood: int, severity: int) -> str:
        if (likelihood, severity) not in memo:
            memo[(likelihood, severity)] = await level_for(db, cu.tenant_id, likelihood, severity)
        return memo[(likelihood, severity)]

    items: list[RiskRead] = []
    for r in rows:
        out = RiskRead.model_validate(r)
        out.initial_level = await _lvl(r.initial_likelihood, r.initial_severity)
        if r.residual_likelihood is not None and r.residual_severity is not None:
            out.residual_level = await _lvl(r.residual_likelihood, r.residual_severity)
        items.append(out)
    return Page.build(items, total, params.page, params.page_size)


@risks_router.post(
    "", response_model=RiskRead, status_code=http_status.HTTP_201_CREATED, summary="Create risk"
)
async def create_risk(
    payload: RiskCreate,
    cu: CurrentUser = Depends(require_permission("hse_risk", "create")),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    await _validate_risk_fks(db, data, cu.tenant_id)
    _check_residual_pair(payload.residual_likelihood, payload.residual_severity)
    data["initial_score"] = score(payload.initial_likelihood, payload.initial_severity)
    if payload.residual_likelihood is not None and payload.residual_severity is not None:
        data["residual_score"] = score(payload.residual_likelihood, payload.residual_severity)
    data["risk_number"] = await next_number(db, cu.tenant_id, "RSK")
    row = Risk(**data, tenant_id=cu.tenant_id, created_by=cu.user_id)
    db.add(row)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="create", entity_type="hse_risk", entity_id=row.id,
        after_data={k: str(v) for k, v in data.items() if v is not None},
    )
    await db.refresh(row)
    return await _risk_read(db, cu.tenant_id, row)


@risks_router.get("/{risk_id}", response_model=RiskRead, summary="Get risk")
async def get_risk(
    risk_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_risk", "view")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_risk(db, risk_id, cu.tenant_id)
    return await _risk_read(db, cu.tenant_id, row)


@risks_router.patch("/{risk_id}", response_model=RiskRead, summary="Update risk")
async def update_risk(
    risk_id: uuid.UUID,
    payload: RiskUpdate,
    cu: CurrentUser = Depends(require_permission("hse_risk", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_risk(db, risk_id, cu.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    await _validate_risk_fks(db, data, cu.tenant_id)

    if "initial_likelihood" in data or "initial_severity" in data:
        data["initial_score"] = score(
            data.get("initial_likelihood", row.initial_likelihood),
            data.get("initial_severity", row.initial_severity),
        )
    if "residual_likelihood" in data or "residual_severity" in data:
        res_l = data.get("residual_likelihood", row.residual_likelihood)
        res_s = data.get("residual_severity", row.residual_severity)
        _check_residual_pair(res_l, res_s)
        data["residual_score"] = score(res_l, res_s) if res_l is not None else None

    before = {k: str(getattr(row, k)) for k in data if hasattr(row, k)}
    for k, v in data.items():
        setattr(row, k, v)
    row.updated_by = cu.user_id
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="update", entity_type="hse_risk", entity_id=row.id,
        before_data=before, after_data={k: str(v) for k, v in data.items()},
    )
    await db.refresh(row)
    return await _risk_read(db, cu.tenant_id, row)


@risks_router.post(
    "/{risk_id}/transitions/{action}", response_model=RiskRead, summary="Transition risk status"
)
async def transition_risk(
    risk_id: uuid.UUID,
    action: RiskTransitionAction,
    payload: TransitionRequest | None = None,
    cu: CurrentUser = Depends(require_permission("hse_risk", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_risk(db, risk_id, cu.tenant_id)
    await transition(
        db, entity_kind="risk", entity=row, to_status=action,
        tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        notes=payload.notes if payload else None,
    )
    await db.refresh(row)
    return await _risk_read(db, cu.tenant_id, row)


# ── Controls ─────────────────────────────────────────────────────────────────
@risks_router.post(
    "/{risk_id}/controls", response_model=RiskControlRead,
    status_code=http_status.HTTP_201_CREATED, summary="Add risk control",
)
async def create_control(
    risk_id: uuid.UUID,
    payload: RiskControlCreate,
    cu: CurrentUser = Depends(require_permission("hse_risk", "edit")),
    db: AsyncSession = Depends(get_db),
):
    await _get_risk(db, risk_id, cu.tenant_id)
    row = RiskControl(
        **payload.model_dump(), risk_id=risk_id, tenant_id=cu.tenant_id, created_by=cu.user_id
    )
    db.add(row)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="create", entity_type="hse_risk_control", entity_id=row.id,
        after_data={"risk_id": str(risk_id), "hierarchy_level": payload.hierarchy_level,
                    "control_type": payload.control_type},
    )
    await db.refresh(row)
    return RiskControlRead.model_validate(row)


@risks_router.get(
    "/{risk_id}/controls", response_model=list[RiskControlRead], summary="List risk controls"
)
async def list_controls(
    risk_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_risk", "view")),
    db: AsyncSession = Depends(get_db),
):
    await _get_risk(db, risk_id, cu.tenant_id)
    rows = (
        await db.execute(
            select(RiskControl)
            .where(RiskControl.tenant_id == cu.tenant_id, RiskControl.risk_id == risk_id)
            .order_by(RiskControl.created_at)
        )
    ).scalars().all()
    return [RiskControlRead.model_validate(r) for r in rows]


async def _get_control(
    db: AsyncSession, risk_id: uuid.UUID, control_id: uuid.UUID, tenant_id: uuid.UUID
) -> RiskControl:
    row = (
        await db.execute(
            select(RiskControl).where(
                RiskControl.id == control_id,
                RiskControl.risk_id == risk_id,
                RiskControl.tenant_id == tenant_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"hse_risk_control {control_id} not found")
    return row


@risks_router.patch(
    "/{risk_id}/controls/{control_id}", response_model=RiskControlRead,
    summary="Update risk control",
)
async def update_control(
    risk_id: uuid.UUID,
    control_id: uuid.UUID,
    payload: RiskControlUpdate,
    cu: CurrentUser = Depends(require_permission("hse_risk", "edit")),
    db: AsyncSession = Depends(get_db),
):
    await _get_risk(db, risk_id, cu.tenant_id)
    row = await _get_control(db, risk_id, control_id, cu.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    before = {k: str(getattr(row, k)) for k in data if hasattr(row, k)}
    for k, v in data.items():
        setattr(row, k, v)
    row.updated_by = cu.user_id
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="update", entity_type="hse_risk_control", entity_id=row.id,
        before_data=before, after_data={k: str(v) for k, v in data.items()},
    )
    await db.refresh(row)
    return RiskControlRead.model_validate(row)


@risks_router.delete(
    "/{risk_id}/controls/{control_id}", status_code=http_status.HTTP_204_NO_CONTENT,
    summary="Delete risk control",
)
async def delete_control(
    risk_id: uuid.UUID,
    control_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_risk", "edit")),
    db: AsyncSession = Depends(get_db),
):
    await _get_risk(db, risk_id, cu.tenant_id)
    row = await _get_control(db, risk_id, control_id, cu.tenant_id)
    await db.delete(row)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="delete", entity_type="hse_risk_control", entity_id=control_id,
        before_data={"risk_id": str(risk_id)},
    )


# ── PPE / training links ─────────────────────────────────────────────────────
@risks_router.post(
    "/{risk_id}/ppe/{ppe_item_id}", response_model=RiskPPELinkRead,
    status_code=http_status.HTTP_201_CREATED, summary="Link PPE item to risk",
)
async def link_ppe(
    risk_id: uuid.UUID,
    ppe_item_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_risk", "edit")),
    db: AsyncSession = Depends(get_db),
):
    await _get_risk(db, risk_id, cu.tenant_id)
    await _ensure_live(db, PPEItem, ppe_item_id, cu.tenant_id, "ppe_item")
    existing = (
        await db.execute(
            select(RiskPPELink).where(
                RiskPPELink.tenant_id == cu.tenant_id,
                RiskPPELink.risk_id == risk_id,
                RiskPPELink.ppe_item_id == ppe_item_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="PPE item already linked to this risk")
    row = RiskPPELink(tenant_id=cu.tenant_id, risk_id=risk_id, ppe_item_id=ppe_item_id)
    db.add(row)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="create", entity_type="hse_risk_ppe", entity_id=row.id,
        after_data={"risk_id": str(risk_id), "ppe_item_id": str(ppe_item_id)},
    )
    await db.refresh(row)
    return RiskPPELinkRead.model_validate(row)


@risks_router.delete(
    "/{risk_id}/ppe/{ppe_item_id}", status_code=http_status.HTTP_204_NO_CONTENT,
    summary="Unlink PPE item from risk",
)
async def unlink_ppe(
    risk_id: uuid.UUID,
    ppe_item_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_risk", "edit")),
    db: AsyncSession = Depends(get_db),
):
    await _get_risk(db, risk_id, cu.tenant_id)
    row = (
        await db.execute(
            select(RiskPPELink).where(
                RiskPPELink.tenant_id == cu.tenant_id,
                RiskPPELink.risk_id == risk_id,
                RiskPPELink.ppe_item_id == ppe_item_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="PPE link not found")
    await db.delete(row)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="delete", entity_type="hse_risk_ppe", entity_id=row.id,
        before_data={"risk_id": str(risk_id), "ppe_item_id": str(ppe_item_id)},
    )


@risks_router.post(
    "/{risk_id}/training/{course_id}", response_model=RiskTrainingLinkRead,
    status_code=http_status.HTTP_201_CREATED, summary="Link training course to risk",
)
async def link_training(
    risk_id: uuid.UUID,
    course_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_risk", "edit")),
    db: AsyncSession = Depends(get_db),
):
    await _get_risk(db, risk_id, cu.tenant_id)
    await _ensure_live(db, TrainingCourse, course_id, cu.tenant_id, "training_course")
    existing = (
        await db.execute(
            select(RiskTrainingLink).where(
                RiskTrainingLink.tenant_id == cu.tenant_id,
                RiskTrainingLink.risk_id == risk_id,
                RiskTrainingLink.course_id == course_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Course already linked to this risk")
    row = RiskTrainingLink(tenant_id=cu.tenant_id, risk_id=risk_id, course_id=course_id)
    db.add(row)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="create", entity_type="hse_risk_training", entity_id=row.id,
        after_data={"risk_id": str(risk_id), "course_id": str(course_id)},
    )
    await db.refresh(row)
    return RiskTrainingLinkRead.model_validate(row)


@risks_router.delete(
    "/{risk_id}/training/{course_id}", status_code=http_status.HTTP_204_NO_CONTENT,
    summary="Unlink training course from risk",
)
async def unlink_training(
    risk_id: uuid.UUID,
    course_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_risk", "edit")),
    db: AsyncSession = Depends(get_db),
):
    await _get_risk(db, risk_id, cu.tenant_id)
    row = (
        await db.execute(
            select(RiskTrainingLink).where(
                RiskTrainingLink.tenant_id == cu.tenant_id,
                RiskTrainingLink.risk_id == risk_id,
                RiskTrainingLink.course_id == course_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Training link not found")
    await db.delete(row)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="delete", entity_type="hse_risk_training", entity_id=row.id,
        before_data={"risk_id": str(risk_id), "course_id": str(course_id)},
    )


# ── 360° view ────────────────────────────────────────────────────────────────
async def _name_of(db: AsyncSession, model, entity_id, tenant_id, col: str = "name"):
    if entity_id is None:
        return None
    return (
        await db.execute(
            select(getattr(model, col)).where(model.id == entity_id, model.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()


@risks_router.get("/{risk_id}/full", response_model=RiskFullRead, summary="Risk 360° view")
async def get_risk_full(
    risk_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_risk", "view")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_risk(db, risk_id, cu.tenant_id)
    base = await _risk_read(db, cu.tenant_id, row)

    controls = (
        await db.execute(
            select(RiskControl)
            .where(RiskControl.tenant_id == cu.tenant_id, RiskControl.risk_id == risk_id)
            .order_by(RiskControl.created_at)
        )
    ).scalars().all()
    ppe_items = (
        await db.execute(
            select(PPEItem)
            .join(RiskPPELink, RiskPPELink.ppe_item_id == PPEItem.id)
            .where(
                RiskPPELink.tenant_id == cu.tenant_id,
                RiskPPELink.risk_id == risk_id,
                PPEItem.is_deleted.is_(False),
            )
            .order_by(PPEItem.code)
        )
    ).scalars().all()
    courses = (
        await db.execute(
            select(TrainingCourse)
            .join(RiskTrainingLink, RiskTrainingLink.course_id == TrainingCourse.id)
            .where(
                RiskTrainingLink.tenant_id == cu.tenant_id,
                RiskTrainingLink.risk_id == risk_id,
                TrainingCourse.is_deleted.is_(False),
            )
            .order_by(TrainingCourse.code)
        )
    ).scalars().all()
    open_actions = (
        await db.execute(
            select(HSEAction)
            .where(
                HSEAction.tenant_id == cu.tenant_id,
                HSEAction.source_type == "risk",
                HSEAction.source_id == risk_id,
                HSEAction.is_deleted.is_(False),
                HSEAction.status.in_(["open", "in_progress"]),
            )
            .order_by(HSEAction.due_date)
        )
    ).scalars().all()
    incidents = (
        await db.execute(
            select(Incident)
            .where(
                Incident.tenant_id == cu.tenant_id,
                Incident.risk_id == risk_id,
                Incident.is_deleted.is_(False),
            )
            .order_by(Incident.occurred_at.desc())
        )
    ).scalars().all()

    return RiskFullRead(
        **base.model_dump(),
        hazard_name=await _name_of(db, Hazard, row.hazard_id, cu.tenant_id),
        activity_name=await _name_of(db, Activity, row.activity_id, cu.tenant_id),
        site_name=await _name_of(db, Site, row.site_id, cu.tenant_id),
        location_name=await _name_of(db, Location, row.location_id, cu.tenant_id),
        controls=[RiskControlRead.model_validate(c) for c in controls],
        ppe_items=[PPEItemSummary.model_validate(p) for p in ppe_items],
        training_courses=[CourseSummary.model_validate(c) for c in courses],
        open_actions=[ActionSummary.model_validate(a) for a in open_actions],
        incidents=[IncidentSummary.model_validate(i) for i in incidents],
    )


routers: list[APIRouter] = [hazards_router, risks_router]
