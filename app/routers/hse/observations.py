"""
PHEHSE 360 — Safety observations router (mobile-first single screen).

Lifecycle: open → actioned → closed (or open → closed directly). Raising a
corrective action goes through the central action engine and moves an open
observation to actioned automatically.
"""
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse import (
    Activity, Contractor, Document, Location, LookupValue, Observation, Person, Risk, Site,
)
from app.schemas.hse.action import ActionRead
from app.schemas.hse.observation import (
    ObservationActionCreate, ObservationCreate, ObservationRead,
    ObservationTransitionAction, ObservationType, TransitionRequest,
)
from app.services.audit import log_event
from app.services.hse.action_engine import create_action
from app.services.hse.numbering import next_number
from app.services.hse.workflow import transition
from app.services.permissions import require_permission

router = APIRouter(prefix="/hse/observations", tags=["HSE · Observations"])

_OBSERVATION_FKS: dict[str, type] = {
    "site_id": Site, "location_id": Location, "activity_id": Activity,
    "contractor_id": Contractor, "observed_person_id": Person, "risk_id": Risk,
    "photo_document_id": Document,
}

# action → target status (the workflow map validates the source status)
_ACTIONS: dict[str, str] = {"close": "closed"}


async def _ensure_live(db: AsyncSession, model, entity_id, tenant_id, label: str):
    row = await ensure_tenant_owned(db, model, entity_id, tenant_id, label)
    if row is not None and getattr(row, "is_deleted", False):
        raise HTTPException(status_code=404, detail=f"{label} {entity_id} not found")
    return row


async def _get_observation(
    db: AsyncSession, observation_id: uuid.UUID, tenant_id: uuid.UUID
) -> Observation:
    row = (
        await db.execute(
            select(Observation).where(
                Observation.id == observation_id,
                Observation.tenant_id == tenant_id,
                Observation.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"hse_observation {observation_id} not found")
    return row


async def _validate_category(db: AsyncSession, category: str, tenant_id: uuid.UUID) -> None:
    row = (
        await db.execute(
            select(LookupValue.id).where(
                LookupValue.tenant_id == tenant_id,
                LookupValue.kind == "observation_category",
                LookupValue.code == category,
                LookupValue.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown observation category '{category}' "
                   "(hse_lookup_values kind=observation_category)",
        )


@router.post("", response_model=ObservationRead, status_code=http_status.HTTP_201_CREATED,
             summary="Report observation")
async def create_observation(
    payload: ObservationCreate,
    cu: CurrentUser = Depends(require_permission("hse_observations", "create")),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    for field, fk_model in _OBSERVATION_FKS.items():
        if data.get(field) is not None:
            await _ensure_live(db, fk_model, data[field], cu.tenant_id, field)
    if data.get("category"):
        await _validate_category(db, data["category"], cu.tenant_id)
    if data.get("observed_at") is None:
        data["observed_at"] = datetime.now(timezone.utc)
    data["observation_number"] = await next_number(db, cu.tenant_id, "OBS")
    row = Observation(
        **data, tenant_id=cu.tenant_id, reported_by=cu.user_id, created_by=cu.user_id
    )
    db.add(row)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="create", entity_type="hse_observation", entity_id=row.id,
        after_data={k: str(v) for k, v in data.items() if v is not None},
    )
    await db.refresh(row)
    return ObservationRead.model_validate(row)


@router.get("", response_model=Page[ObservationRead], summary="List observations")
async def list_observations(
    params: ListParams = Depends(),
    observation_type: ObservationType | None = Query(None),
    category: str | None = Query(None),
    contractor_id: uuid.UUID | None = Query(None),
    observed_from: date | None = Query(None),
    observed_to: date | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_observations", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(Observation).where(
        Observation.tenant_id == cu.tenant_id, Observation.is_deleted.is_(False)
    )
    if params.status:
        q = q.where(Observation.status == params.status)
    if params.site_id:
        q = q.where(Observation.site_id == params.site_id)
    if observation_type:
        q = q.where(Observation.observation_type == observation_type)
    if category:
        q = q.where(Observation.category == category)
    if contractor_id:
        q = q.where(Observation.contractor_id == contractor_id)
    if observed_from:
        q = q.where(Observation.observed_at >= datetime.combine(
            observed_from, datetime.min.time(), tzinfo=timezone.utc))
    if observed_to:
        q = q.where(Observation.observed_at < datetime.combine(
            observed_to, datetime.max.time(), tzinfo=timezone.utc))
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(
            Observation.description.ilike(like), Observation.observation_number.ilike(like)
        ))

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()

    if params.sort:
        desc = params.sort.startswith("-")
        col = getattr(Observation, params.sort.lstrip("-"), None)
        q = q.order_by(col.desc() if desc else col.asc()) if col is not None else q
    else:
        q = q.order_by(Observation.observed_at.desc())

    rows = (await db.execute(q.offset(params.offset).limit(params.page_size))).scalars().all()
    return Page.build([ObservationRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@router.get("/{observation_id}", response_model=ObservationRead, summary="Get observation")
async def get_observation(
    observation_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_observations", "view")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_observation(db, observation_id, cu.tenant_id)
    return ObservationRead.model_validate(row)


@router.post("/{observation_id}/actions", response_model=ActionRead,
             status_code=http_status.HTTP_201_CREATED,
             summary="Raise corrective action from observation")
async def create_observation_action(
    observation_id: uuid.UUID,
    payload: ObservationActionCreate,
    cu: CurrentUser = Depends(require_permission("hse_observations", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_observation(db, observation_id, cu.tenant_id)
    if row.status == "closed":
        raise HTTPException(
            status_code=409, detail="Cannot raise an action on a closed observation"
        )
    if payload.owner_person_id is not None:
        await _ensure_live(db, Person, payload.owner_person_id, cu.tenant_id, "owner_person_id")
    if payload.site_id is not None:
        await _ensure_live(db, Site, payload.site_id, cu.tenant_id, "site_id")
    action = await create_action(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        title=payload.title, description=payload.description,
        due_date=payload.due_date, source_type="observation", source_id=observation_id,
        action_type=payload.action_type, priority=payload.priority,
        owner_user_id=payload.owner_user_id, owner_person_id=payload.owner_person_id,
        site_id=payload.site_id if payload.site_id is not None else row.site_id,
    )
    if row.status == "open":
        await transition(
            db, entity_kind="observation", entity=row, to_status="actioned",
            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
            notes=f"action {action.action_number}",
        )
    await db.refresh(action)
    return ActionRead.model_validate(action)


@router.post("/{observation_id}/transitions/{action}", response_model=ObservationRead,
             summary="Transition observation status")
async def transition_observation(
    observation_id: uuid.UUID,
    action: ObservationTransitionAction,
    payload: TransitionRequest | None = None,
    cu: CurrentUser = Depends(require_permission("hse_observations", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_observation(db, observation_id, cu.tenant_id)
    await transition(
        db, entity_kind="observation", entity=row, to_status=_ACTIONS[action],
        tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        notes=payload.notes if payload else None,
    )
    await db.refresh(row)
    return ObservationRead.model_validate(row)


routers: list[APIRouter] = [router]
