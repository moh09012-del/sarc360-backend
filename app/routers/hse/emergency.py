"""
PHEHSE 360 — emergency router: plans/contacts (factory) and drills.

Drills have no workflow-engine entry: the only status move is
planned → completed via POST /complete (re-completable to amend evaluation
data); PATCH never touches status. Drill findings raise centralized actions
(source_type='drill').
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
    Document, DrillAttendance, EmergencyContact, EmergencyDrill, EmergencyPlan, Person, Site,
)
from app.routers.hse.factory import build_crud_router
from app.schemas.hse.action import ActionRead
from app.schemas.hse.emergency import (
    DrillActionCreate, DrillAttendanceIn, DrillAttendanceRead, DrillCompleteBody,
    DrillCreate, DrillDetailRead, DrillRead, DrillUpdate,
    EmergencyContactCreate, EmergencyContactRead, EmergencyContactUpdate,
    EmergencyPlanCreate, EmergencyPlanRead, EmergencyPlanUpdate,
)
from app.services.audit import log_event
from app.services.hse.action_engine import create_action, is_overdue
from app.services.hse.numbering import next_number
from app.services.permissions import require_permission

plans_router = build_crud_router(
    model=EmergencyPlan, prefix="/hse/emergency-plans", tag="HSE · Emergency Plans",
    module="hse_emergency",
    schema_create=EmergencyPlanCreate, schema_update=EmergencyPlanUpdate,
    schema_read=EmergencyPlanRead,
    entity_type="hse_emergency_plan", search_fields=["code", "title", "scenario_type"],
    fk_checks={"site_id": Site, "document_id": Document}, default_sort="code",
)

contacts_router = build_crud_router(
    model=EmergencyContact, prefix="/hse/emergency-contacts", tag="HSE · Emergency Contacts",
    module="hse_emergency",
    schema_create=EmergencyContactCreate, schema_update=EmergencyContactUpdate,
    schema_read=EmergencyContactRead,
    entity_type="hse_emergency_contact", search_fields=["name", "role", "phone"],
    fk_checks={"site_id": Site}, soft_delete=False, default_sort="priority",
)


# ── Drills ───────────────────────────────────────────────────────────────────
drills_router = APIRouter(prefix="/hse/drills", tags=["HSE · Emergency Drills"])

_DRILL_FKS: dict[str, type] = {"plan_id": EmergencyPlan, "site_id": Site}


async def _get_drill(db: AsyncSession, drill_id: uuid.UUID, tenant_id: uuid.UUID) -> EmergencyDrill:
    row = (
        await db.execute(
            select(EmergencyDrill).where(
                EmergencyDrill.id == drill_id,
                EmergencyDrill.tenant_id == tenant_id,
                EmergencyDrill.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Drill {drill_id} not found")
    return row


async def _validate_drill_fks(db: AsyncSession, data: dict, tenant_id: uuid.UUID) -> None:
    for field, fk_model in _DRILL_FKS.items():
        if data.get(field) is not None:
            await ensure_tenant_owned(db, fk_model, data[field], tenant_id, label=field)


async def _attendance_rows(db: AsyncSession, drill_id: uuid.UUID, tenant_id: uuid.UUID):
    return (
        await db.execute(
            select(DrillAttendance.person_id, DrillAttendance.attended,
                   Person.person_number, Person.full_name)
            .join(Person, Person.id == DrillAttendance.person_id)
            .where(DrillAttendance.tenant_id == tenant_id,
                   DrillAttendance.drill_id == drill_id)
            .order_by(Person.full_name.asc())
        )
    ).all()


@drills_router.get("", response_model=Page[DrillRead], summary="List drills")
async def list_drills(
    params: ListParams = Depends(),
    scheduled_from: date | None = Query(None),
    scheduled_to: date | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_emergency", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(EmergencyDrill).where(EmergencyDrill.tenant_id == cu.tenant_id,
                                     EmergencyDrill.is_deleted.is_(False))
    if params.status:
        q = q.where(EmergencyDrill.status == params.status)
    if params.site_id:
        q = q.where(EmergencyDrill.site_id == params.site_id)
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(EmergencyDrill.drill_number.ilike(like),
                        EmergencyDrill.title.ilike(like)))
    if scheduled_from is not None:
        q = q.where(EmergencyDrill.scheduled_date >= scheduled_from)
    if scheduled_to is not None:
        q = q.where(EmergencyDrill.scheduled_date <= scheduled_to)

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(EmergencyDrill.created_at.desc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([DrillRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@drills_router.post("", response_model=DrillRead,
                    status_code=http_status.HTTP_201_CREATED, summary="Schedule drill")
async def create_drill(
    payload: DrillCreate,
    cu: CurrentUser = Depends(require_permission("hse_emergency", "create")),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    await _validate_drill_fks(db, data, cu.tenant_id)
    data["drill_number"] = await next_number(db, cu.tenant_id, "DRL")
    drill = EmergencyDrill(**data, tenant_id=cu.tenant_id, created_by=cu.user_id)
    db.add(drill)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_emergency_drill", entity_id=drill.id,
                    after_data={k: str(v) for k, v in data.items() if v is not None})
    await db.refresh(drill)
    return DrillRead.model_validate(drill)


@drills_router.get("/{drill_id}", response_model=DrillDetailRead, summary="Get drill")
async def get_drill(
    drill_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_emergency", "view")),
    db: AsyncSession = Depends(get_db),
):
    drill = await _get_drill(db, drill_id, cu.tenant_id)
    out = DrillDetailRead.model_validate(drill)
    out.attendance = [
        DrillAttendanceRead(person_id=pid, attended=attended,
                            person_number=number, full_name=name)
        for pid, attended, number, name in await _attendance_rows(db, drill.id, cu.tenant_id)
    ]
    return out


@drills_router.patch("/{drill_id}", response_model=DrillRead, summary="Update drill")
async def update_drill(
    drill_id: uuid.UUID,
    payload: DrillUpdate,
    cu: CurrentUser = Depends(require_permission("hse_emergency", "edit")),
    db: AsyncSession = Depends(get_db),
):
    drill = await _get_drill(db, drill_id, cu.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    await _validate_drill_fks(db, data, cu.tenant_id)
    before = {k: str(getattr(drill, k)) for k in data if hasattr(drill, k)}
    for k, v in data.items():
        setattr(drill, k, v)
    drill.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="update", entity_type="hse_emergency_drill", entity_id=drill.id,
                    before_data=before, after_data={k: str(v) for k, v in data.items()})
    await db.refresh(drill)
    return DrillRead.model_validate(drill)


@drills_router.put("/{drill_id}/attendance", response_model=list[DrillAttendanceRead],
                   summary="Replace drill attendance")
async def set_attendance(
    drill_id: uuid.UUID,
    payload: list[DrillAttendanceIn],
    cu: CurrentUser = Depends(require_permission("hse_emergency", "edit")),
    db: AsyncSession = Depends(get_db),
):
    drill = await _get_drill(db, drill_id, cu.tenant_id)

    seen: set[uuid.UUID] = set()
    for entry in payload:
        if entry.person_id in seen:
            raise HTTPException(status_code=422, detail=f"Duplicate person_id {entry.person_id}")
        seen.add(entry.person_id)
        person = await ensure_tenant_owned(db, Person, entry.person_id, cu.tenant_id, "person")
        if person.is_deleted:
            raise HTTPException(status_code=404, detail=f"person {entry.person_id} not found")

    for existing in (
        await db.execute(
            select(DrillAttendance).where(DrillAttendance.tenant_id == cu.tenant_id,
                                          DrillAttendance.drill_id == drill.id)
        )
    ).scalars().all():
        await db.delete(existing)
    await db.flush()

    db.add_all([
        DrillAttendance(drill_id=drill.id, person_id=entry.person_id,
                        attended=entry.attended, tenant_id=cu.tenant_id)
        for entry in payload
    ])
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="set_attendance", entity_type="hse_emergency_drill",
                    entity_id=drill.id, after_data={"count": str(len(payload))})
    return [
        DrillAttendanceRead(person_id=pid, attended=attended,
                            person_number=number, full_name=name)
        for pid, attended, number, name in await _attendance_rows(db, drill.id, cu.tenant_id)
    ]


@drills_router.post("/{drill_id}/complete", response_model=DrillRead, summary="Complete drill")
async def complete_drill(
    drill_id: uuid.UUID,
    payload: DrillCompleteBody,
    cu: CurrentUser = Depends(require_permission("hse_emergency", "edit")),
    db: AsyncSession = Depends(get_db),
):
    drill = await _get_drill(db, drill_id, cu.tenant_id)
    # No workflow-engine entry for drills — the single legal move is guarded here.
    if drill.status not in ("planned", "completed"):
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail=f"Illegal drill transition: {drill.status} → completed",
        )
    before_status = drill.status
    drill.performed_at = payload.performed_at or datetime.now(tz=timezone.utc)
    drill.duration_minutes = payload.duration_minutes
    drill.evaluation_score = payload.evaluation_score
    drill.evaluation_notes = payload.evaluation_notes
    drill.lessons_learned = payload.lessons_learned
    drill.status = "completed"
    drill.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="transition:completed", entity_type="hse_emergency_drill",
                    entity_id=drill.id,
                    before_data={"status": before_status},
                    after_data={"status": "completed",
                                "performed_at": str(drill.performed_at)})
    await db.refresh(drill)
    return DrillRead.model_validate(drill)


@drills_router.post("/{drill_id}/actions", response_model=ActionRead,
                    status_code=http_status.HTTP_201_CREATED,
                    summary="Raise action from drill")
async def create_drill_action(
    drill_id: uuid.UUID,
    payload: DrillActionCreate,
    cu: CurrentUser = Depends(require_permission("hse_actions", "create")),
    db: AsyncSession = Depends(get_db),
):
    drill = await _get_drill(db, drill_id, cu.tenant_id)
    await ensure_tenant_owned(db, Person, payload.owner_person_id, cu.tenant_id, "owner_person_id")
    await ensure_tenant_owned(db, Site, payload.site_id, cu.tenant_id, "site_id")
    action = await create_action(
        db,
        tenant_id=cu.tenant_id,
        actor_user_id=cu.user_id,
        title=payload.title,
        due_date=payload.due_date,
        source_type="drill",
        source_id=drill.id,
        description=payload.description,
        action_type=payload.action_type,
        priority=payload.priority,
        owner_user_id=payload.owner_user_id,
        owner_person_id=payload.owner_person_id,
        site_id=payload.site_id or drill.site_id,
    )
    await db.refresh(action)
    out = ActionRead.model_validate(action)
    out.is_overdue = is_overdue(action)
    return out


routers: list[APIRouter] = [plans_router, contacts_router, drills_router]
