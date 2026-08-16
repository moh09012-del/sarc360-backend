"""
PHEHSE 360 — unified person registry router.

Contractor workers and visitors are created here; employee persons are
projected from `employees` by app.services.hse.person_sync (see /resync).
"""
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse.action import HSEAction
from app.models.hse.incident import Incident, IncidentPerson
from app.models.hse.master import Contractor, Site
from app.models.hse.permit import Permit, PermitWorker
from app.models.hse.person import Person
from app.models.hse.platform import Document, DocumentLink
from app.models.hse.ppe import PPEIssue, PPEItem
from app.models.hse.training import TrainingCourse, TrainingRecord
from app.schemas.hse.person import PersonCreate, PersonRead, PersonUpdate
from app.services.audit import log_event
from app.services.hse.numbering import next_number
from app.services.hse.person_sync import backfill_persons
from app.services.permissions import require_permission

EXPIRING_WINDOW_DAYS = 60

router = APIRouter(prefix="/hse/persons", tags=["HSE · Persons"])


async def _get_person(db: AsyncSession, person_id: uuid.UUID, tenant_id: uuid.UUID) -> Person:
    row = (
        await db.execute(
            select(Person).where(
                Person.id == person_id,
                Person.tenant_id == tenant_id,
                Person.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Person {person_id} not found")
    return row


def _training_status(expiry: date | None, today: date) -> str:
    if expiry is None:
        return "valid"
    if expiry < today:
        return "expired"
    if expiry < today + timedelta(days=EXPIRING_WINDOW_DAYS):
        return "expiring"
    return "valid"


# ── CRUD ─────────────────────────────────────────────────────────────────────
@router.get("", response_model=Page[PersonRead], summary="List persons")
async def list_persons(
    params: ListParams = Depends(),
    person_type: str | None = Query(None, description="employee | contractor | visitor"),
    contractor_id: uuid.UUID | None = Query(None),
    is_active: bool | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_persons", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(Person).where(Person.tenant_id == cu.tenant_id, Person.is_deleted.is_(False))
    if person_type:
        q = q.where(Person.person_type == person_type)
    if contractor_id:
        q = q.where(Person.contractor_id == contractor_id)
    if params.site_id:
        q = q.where(Person.site_id == params.site_id)
    if is_active is not None:
        q = q.where(Person.is_active.is_(is_active))
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(Person.full_name.ilike(like),
                        Person.person_number.ilike(like),
                        Person.id_number.ilike(like)))

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(Person.full_name.asc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([PersonRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@router.post("", response_model=PersonRead, status_code=http_status.HTTP_201_CREATED,
             summary="Create person (contractor worker / visitor)")
async def create_person(
    payload: PersonCreate,
    cu: CurrentUser = Depends(require_permission("hse_persons", "create")),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    if payload.person_type == "contractor" and payload.contractor_id is None:
        raise HTTPException(status_code=422, detail="contractor_id is required for contractor persons")
    await ensure_tenant_owned(db, Contractor, payload.contractor_id, cu.tenant_id, "contractor")
    await ensure_tenant_owned(db, Site, payload.site_id, cu.tenant_id, "site")
    await ensure_tenant_owned(db, Person, payload.supervisor_person_id, cu.tenant_id, "supervisor_person")

    if data.get("person_number"):
        exists = (
            await db.execute(
                select(Person.id).where(Person.tenant_id == cu.tenant_id,
                                        Person.person_number == data["person_number"])
            )
        ).scalar_one_or_none()
        if exists:
            raise HTTPException(status_code=409,
                                detail=f"person_number {data['person_number']} already exists")
    else:
        data["person_number"] = await next_number(db, cu.tenant_id, "CW")

    person = Person(**data, tenant_id=cu.tenant_id, created_by=cu.user_id)
    db.add(person)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_person", entity_id=person.id,
                    after_data={k: str(v) for k, v in data.items() if v is not None})
    await db.refresh(person)
    return PersonRead.model_validate(person)


# ── Resync (employee projection backfill) ────────────────────────────────────
@router.post("/resync", summary="Backfill person rows for employees")
async def resync_persons(
    cu: CurrentUser = Depends(require_permission("hse_persons", "admin")),
    db: AsyncSession = Depends(get_db),
):
    created = await backfill_persons(db, cu.tenant_id)
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="resync", entity_type="hse_person",
                    after_data={"created": str(created)})
    return {"created": created}


@router.get("/{person_id}", response_model=PersonRead, summary="Get person")
async def get_person(
    person_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_persons", "view")),
    db: AsyncSession = Depends(get_db),
):
    return PersonRead.model_validate(await _get_person(db, person_id, cu.tenant_id))


@router.get("/{person_id}/full", summary="Person 360 view")
async def get_person_full(
    person_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_persons", "view")),
    db: AsyncSession = Depends(get_db),
):
    person = await _get_person(db, person_id, cu.tenant_id)
    today = date.today()

    training = (
        await db.execute(
            select(TrainingRecord, TrainingCourse.code, TrainingCourse.title)
            .join(TrainingCourse, TrainingCourse.id == TrainingRecord.course_id)
            .where(TrainingRecord.tenant_id == cu.tenant_id,
                   TrainingRecord.person_id == person.id,
                   TrainingRecord.is_deleted.is_(False))
            .order_by(TrainingRecord.completed_date.desc())
        )
    ).all()

    ppe = (
        await db.execute(
            select(PPEIssue, PPEItem.name)
            .join(PPEItem, PPEItem.id == PPEIssue.ppe_item_id)
            .where(PPEIssue.tenant_id == cu.tenant_id, PPEIssue.person_id == person.id)
            .order_by(PPEIssue.issue_date.desc())
        )
    ).all()

    permits = (
        await db.execute(
            select(Permit.id, Permit.permit_number, Permit.title, Permit.status,
                   PermitWorker.role_in_permit)
            .join(PermitWorker, PermitWorker.permit_id == Permit.id)
            .where(PermitWorker.tenant_id == cu.tenant_id,
                   PermitWorker.person_id == person.id,
                   Permit.is_deleted.is_(False))
            .order_by(Permit.created_at.desc())
        )
    ).all()

    incidents = (
        await db.execute(
            select(Incident.id, Incident.incident_number, Incident.title, Incident.status,
                   Incident.occurred_at, IncidentPerson.role, IncidentPerson.injury_classification)
            .join(IncidentPerson, IncidentPerson.incident_id == Incident.id)
            .where(IncidentPerson.tenant_id == cu.tenant_id,
                   IncidentPerson.person_id == person.id,
                   Incident.is_deleted.is_(False))
            .order_by(Incident.occurred_at.desc())
        )
    ).all()

    open_actions = (
        await db.execute(
            select(HSEAction)
            .where(HSEAction.tenant_id == cu.tenant_id,
                   HSEAction.owner_person_id == person.id,
                   HSEAction.is_deleted.is_(False),
                   HSEAction.status.in_(["open", "in_progress"]))
            .order_by(HSEAction.due_date.asc())
        )
    ).scalars().all()

    documents = (
        await db.execute(
            select(Document)
            .join(DocumentLink, DocumentLink.document_id == Document.id)
            .where(DocumentLink.tenant_id == cu.tenant_id,
                   DocumentLink.entity_type == "person",
                   DocumentLink.entity_id == person.id,
                   Document.is_deleted.is_(False))
            .order_by(Document.created_at.desc())
        )
    ).scalars().all()

    return {
        "person": PersonRead.model_validate(person),
        "training_records": [
            {"id": r.id, "course_id": r.course_id, "course_code": code, "course_title": title,
             "completed_date": r.completed_date, "expiry_date": r.expiry_date,
             "result": r.result, "status": _training_status(r.expiry_date, today)}
            for r, code, title in training
        ],
        "ppe_issues": [
            {"id": i.id, "ppe_item_id": i.ppe_item_id, "item_name": name,
             "issue_date": i.issue_date, "quantity": i.quantity,
             "replacement_due": i.replacement_due, "returned_date": i.returned_date,
             "status": i.status}
            for i, name in ppe
        ],
        "permits": [
            {"id": pid, "permit_number": num, "title": title, "status": status, "role": role}
            for pid, num, title, status, role in permits
        ],
        "incidents": [
            {"id": iid, "incident_number": num, "title": title, "status": status,
             "occurred_at": occurred_at, "role": role, "injury_classification": injury}
            for iid, num, title, status, occurred_at, role, injury in incidents
        ],
        "open_actions": [
            {"id": a.id, "action_number": a.action_number, "title": a.title,
             "status": a.status, "priority": a.priority, "due_date": a.due_date}
            for a in open_actions
        ],
        "documents": [
            {"id": d.id, "title": d.title, "category": d.category, "file_name": d.file_name,
             "expiry_date": d.expiry_date, "status": d.status}
            for d in documents
        ],
    }


@router.patch("/{person_id}", response_model=PersonRead, summary="Update person")
async def update_person(
    person_id: uuid.UUID,
    payload: PersonUpdate,
    cu: CurrentUser = Depends(require_permission("hse_persons", "edit")),
    db: AsyncSession = Depends(get_db),
):
    person = await _get_person(db, person_id, cu.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    if "contractor_id" in data:
        await ensure_tenant_owned(db, Contractor, data["contractor_id"], cu.tenant_id, "contractor")
    if "site_id" in data:
        await ensure_tenant_owned(db, Site, data["site_id"], cu.tenant_id, "site")
    if "supervisor_person_id" in data:
        await ensure_tenant_owned(db, Person, data["supervisor_person_id"],
                                  cu.tenant_id, "supervisor_person")
    before = {k: str(getattr(person, k)) for k in data}
    for k, v in data.items():
        setattr(person, k, v)
    person.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="update", entity_type="hse_person", entity_id=person.id,
                    before_data=before, after_data={k: str(v) for k, v in data.items()})
    await db.refresh(person)
    return PersonRead.model_validate(person)


@router.delete("/{person_id}", status_code=http_status.HTTP_204_NO_CONTENT,
               summary="Delete person (soft)")
async def delete_person(
    person_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_persons", "delete")),
    db: AsyncSession = Depends(get_db),
):
    person = await _get_person(db, person_id, cu.tenant_id)
    person.is_deleted = True
    person.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="delete", entity_type="hse_person", entity_id=person.id)


routers: list[APIRouter] = [router]
