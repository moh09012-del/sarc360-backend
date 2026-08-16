"""
PHEHSE 360 — Incident management router.

Lifecycle: reported → under_investigation → pending_approval → closed
(reported → closed directly for trivial cases — workflow engine decides).

Gates enforced server-side:
  start_investigation — auto-creates the Investigation (lead = actor)
  submit_for_approval — investigation completed + at least one cause recorded
  close               — hse_incidents.close + every linked action finished

is_recordable is recomputed after every involved-persons change:
category flag OR any injury classification in (fatality, lti, rwc, mtc).
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse import (
    Activity, Asset, Contractor, Document, DocumentLink, HSEAction, Incident,
    IncidentCategory, IncidentPerson, Investigation, InvestigationCause,
    Location, LookupValue, Permit, Person, Risk, Site,
)
from app.models.project import Project
from app.routers.hse.factory import build_crud_router
from app.schemas.hse.action import ActionRead
from app.schemas.hse.incident import (
    IncidentCategoryCreate, IncidentCategoryRead, IncidentCategoryUpdate,
    IncidentCreate, IncidentPersonCreate, IncidentPersonRead,
    IncidentQuickCreate, IncidentRead, IncidentTransitionBody, IncidentUpdate,
    InvestigationCauseCreate, InvestigationCauseRead, InvestigationRead,
    InvestigationUpdate,
)
from app.services.audit import log_event
from app.services.hse.action_engine import is_overdue
from app.services.hse.numbering import next_number
from app.services.hse.workflow import TRANSITIONS, transition as wf_transition
from app.services.permissions import check_permission, require_permission

RECORDABLE_CLASSIFICATIONS = {"fatality", "lti", "rwc", "mtc"}
FINISHED_ACTION_STATUSES = ("verified", "closed", "cancelled")

categories_router = build_crud_router(
    model=IncidentCategory, prefix="/hse/incident-categories",
    tag="HSE · Incident Categories", module="hse_incidents",
    schema_create=IncidentCategoryCreate, schema_update=IncidentCategoryUpdate,
    schema_read=IncidentCategoryRead, entity_type="hse_incident_category",
    search_fields=["name", "code"], soft_delete=False, default_sort="code",
)

router = APIRouter(prefix="/hse/incidents", tags=["HSE · Incidents"])

_FK_MODELS = {
    "site_id": Site,
    "location_id": Location,
    "activity_id": Activity,
    "project_id": Project,
    "contractor_id": Contractor,
    "asset_id": Asset,
    "permit_id": Permit,
    "risk_id": Risk,
}


async def _ensure_live(db: AsyncSession, model, entity_id, tenant_id, label: str):
    row = await ensure_tenant_owned(db, model, entity_id, tenant_id, label)
    if row is not None and getattr(row, "is_deleted", False):
        raise HTTPException(status_code=404, detail=f"{label} {entity_id} not found")
    return row


async def _validate_fks(db: AsyncSession, data: dict, tenant_id: uuid.UUID) -> None:
    for field, fk_model in _FK_MODELS.items():
        if data.get(field) is not None:
            await _ensure_live(db, fk_model, data[field], tenant_id, field)


async def _get_incident(db: AsyncSession, incident_id: uuid.UUID, tenant_id: uuid.UUID) -> Incident:
    row = (
        await db.execute(
            select(Incident).where(
                Incident.id == incident_id,
                Incident.tenant_id == tenant_id,
                Incident.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")
    return row


async def _get_category(db: AsyncSession, category_id: uuid.UUID, tenant_id: uuid.UUID) -> IncidentCategory:
    return await ensure_tenant_owned(db, IncidentCategory, category_id, tenant_id, "incident_category")


async def _get_investigation(
    db: AsyncSession, incident_id: uuid.UUID, tenant_id: uuid.UUID
) -> Investigation | None:
    return (
        await db.execute(
            select(Investigation).where(
                Investigation.tenant_id == tenant_id,
                Investigation.incident_id == incident_id,
            )
        )
    ).scalar_one_or_none()


async def _recompute_recordable(db: AsyncSession, incident: Incident) -> None:
    """category flag OR any person classification in (fatality, lti, rwc, mtc)."""
    category = await _get_category(db, incident.category_id, incident.tenant_id)
    classifications = (
        await db.execute(
            select(IncidentPerson.injury_classification).where(
                IncidentPerson.tenant_id == incident.tenant_id,
                IncidentPerson.incident_id == incident.id,
                IncidentPerson.injury_classification.is_not(None),
            )
        )
    ).scalars().all()
    incident.is_recordable = category.is_recordable or any(
        c in RECORDABLE_CLASSIFICATIONS for c in classifications
    )
    await db.flush()


# ── CRUD ─────────────────────────────────────────────────────────────────────
@router.get("", response_model=Page[IncidentRead], summary="List incidents")
async def list_incidents(
    params: ListParams = Depends(),
    category_id: uuid.UUID | None = Query(None),
    contractor_id: uuid.UUID | None = Query(None),
    occurred_from: datetime | None = Query(None),
    occurred_to: datetime | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_incidents", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(Incident).where(Incident.tenant_id == cu.tenant_id, Incident.is_deleted.is_(False))
    if params.status:
        q = q.where(Incident.status == params.status)
    if params.site_id:
        q = q.where(Incident.site_id == params.site_id)
    if category_id:
        q = q.where(Incident.category_id == category_id)
    if contractor_id:
        q = q.where(Incident.contractor_id == contractor_id)
    if occurred_from:
        q = q.where(Incident.occurred_at >= occurred_from)
    if occurred_to:
        q = q.where(Incident.occurred_at <= occurred_to)
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(Incident.title.ilike(like), Incident.incident_number.ilike(like)))

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(Incident.created_at.desc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([IncidentRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@router.post("", response_model=IncidentRead, status_code=http_status.HTTP_201_CREATED,
             summary="Report incident")
async def create_incident(
    payload: IncidentCreate,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "create")),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    category = await _get_category(db, payload.category_id, cu.tenant_id)
    await _validate_fks(db, data, cu.tenant_id)

    incident = Incident(
        **data,
        tenant_id=cu.tenant_id,
        incident_number=await next_number(db, cu.tenant_id, "INC"),
        reported_at=datetime.now(tz=timezone.utc),
        reported_by=cu.user_id,
        is_recordable=category.is_recordable,
        created_by=cu.user_id,
    )
    db.add(incident)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_incident", entity_id=incident.id,
                    after_data={"incident_number": incident.incident_number,
                                "category": category.code})
    await db.refresh(incident)
    return IncidentRead.model_validate(incident)


@router.post("/quick", response_model=IncidentRead, status_code=http_status.HTTP_201_CREATED,
             summary="Quick report (mobile 2-step)")
async def quick_create_incident(
    payload: IncidentQuickCreate,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "create")),
    db: AsyncSession = Depends(get_db),
):
    category = await _get_category(db, payload.category_id, cu.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    await _validate_fks(db, data, cu.tenant_id)

    incident = Incident(
        **data,
        tenant_id=cu.tenant_id,
        incident_number=await next_number(db, cu.tenant_id, "INC"),
        reported_at=datetime.now(tz=timezone.utc),
        reported_by=cu.user_id,
        is_recordable=category.is_recordable,
        created_by=cu.user_id,
    )
    db.add(incident)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_incident", entity_id=incident.id,
                    after_data={"incident_number": incident.incident_number,
                                "category": category.code, "quick": "true"})
    await db.refresh(incident)
    return IncidentRead.model_validate(incident)


@router.get("/{incident_id}", response_model=IncidentRead, summary="Get incident")
async def get_incident(
    incident_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "view")),
    db: AsyncSession = Depends(get_db),
):
    return IncidentRead.model_validate(await _get_incident(db, incident_id, cu.tenant_id))


@router.patch("/{incident_id}", response_model=IncidentRead, summary="Update incident")
async def update_incident(
    incident_id: uuid.UUID,
    payload: IncidentUpdate,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "edit")),
    db: AsyncSession = Depends(get_db),
):
    incident = await _get_incident(db, incident_id, cu.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("category_id") is not None:
        await _get_category(db, data["category_id"], cu.tenant_id)
    await _validate_fks(db, data, cu.tenant_id)
    before = {k: str(getattr(incident, k)) for k in data}
    for k, v in data.items():
        setattr(incident, k, v)
    incident.updated_by = cu.user_id
    await db.flush()
    if "category_id" in data:
        await _recompute_recordable(db, incident)
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="update", entity_type="hse_incident", entity_id=incident.id,
                    before_data=before, after_data={k: str(v) for k, v in data.items()})
    await db.refresh(incident)
    return IncidentRead.model_validate(incident)


# ── 360° view ────────────────────────────────────────────────────────────────
@router.get("/{incident_id}/full", summary="Incident 360 view")
async def get_incident_full(
    incident_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "view")),
    db: AsyncSession = Depends(get_db),
):
    incident = await _get_incident(db, incident_id, cu.tenant_id)
    category = await _get_category(db, incident.category_id, cu.tenant_id)

    async def _name(model, id_, attr="name"):
        if id_ is None:
            return None
        row = (await db.execute(select(model).where(model.id == id_))).scalar_one_or_none()
        return getattr(row, attr, None) if row else None

    persons = (
        await db.execute(
            select(IncidentPerson, Person.full_name, Person.person_number)
            .join(Person, Person.id == IncidentPerson.person_id)
            .where(IncidentPerson.tenant_id == cu.tenant_id,
                   IncidentPerson.incident_id == incident.id)
        )
    ).all()

    investigation = await _get_investigation(db, incident.id, cu.tenant_id)
    causes = []
    if investigation:
        causes = (
            await db.execute(
                select(InvestigationCause)
                .where(InvestigationCause.tenant_id == cu.tenant_id,
                       InvestigationCause.investigation_id == investigation.id)
                .order_by(InvestigationCause.created_at)
            )
        ).scalars().all()

    actions = (
        await db.execute(
            select(HSEAction).where(
                HSEAction.tenant_id == cu.tenant_id,
                HSEAction.source_type == "incident",
                HSEAction.source_id == incident.id,
                HSEAction.is_deleted.is_(False),
            ).order_by(HSEAction.created_at)
        )
    ).scalars().all()

    documents = (
        await db.execute(
            select(Document)
            .join(DocumentLink, DocumentLink.document_id == Document.id)
            .where(DocumentLink.tenant_id == cu.tenant_id,
                   DocumentLink.entity_type == "incident",
                   DocumentLink.entity_id == incident.id,
                   Document.is_deleted.is_(False))
        )
    ).scalars().all()

    permit = None
    if incident.permit_id:
        p = (await db.execute(select(Permit).where(Permit.id == incident.permit_id))).scalar_one_or_none()
        if p:
            permit = {"id": str(p.id), "permit_number": p.permit_number,
                      "title": p.title, "status": p.status}
    risk = None
    if incident.risk_id:
        r = (await db.execute(select(Risk).where(Risk.id == incident.risk_id))).scalar_one_or_none()
        if r:
            risk = {"id": str(r.id), "risk_number": r.risk_number,
                    "title": r.title, "status": r.status}

    def _action_read(a: HSEAction) -> ActionRead:
        out = ActionRead.model_validate(a)
        out.is_overdue = is_overdue(a)
        return out

    def _person_read(link: IncidentPerson, full_name: str, person_number: str) -> IncidentPersonRead:
        out = IncidentPersonRead.model_validate(link)
        out.full_name = full_name
        out.person_number = person_number
        return out

    return {
        "incident": IncidentRead.model_validate(incident),
        "category": IncidentCategoryRead.model_validate(category),
        "site_name": await _name(Site, incident.site_id),
        "location_name": await _name(Location, incident.location_id),
        "activity_name": await _name(Activity, incident.activity_id),
        "project_name": await _name(Project, incident.project_id, "name_en"),
        "contractor_name": await _name(Contractor, incident.contractor_id),
        "asset_name": await _name(Asset, incident.asset_id),
        "reporter_user_id": str(incident.reported_by) if incident.reported_by else None,
        "permit": permit,
        "risk": risk,
        "persons": [_person_read(link, name, num) for link, name, num in persons],
        "investigation": InvestigationRead.model_validate(investigation) if investigation else None,
        "causes": [InvestigationCauseRead.model_validate(c) for c in causes],
        "actions": [_action_read(a) for a in actions],
        "documents": [
            {"id": str(d.id), "title": d.title, "category": d.category,
             "file_name": d.file_name, "content_type": d.content_type,
             "size_bytes": d.size_bytes, "status": d.status}
            for d in documents
        ],
        "allowed_transitions": sorted(TRANSITIONS["incident"].get(incident.status, set())),
    }


# ── Lifecycle transitions ────────────────────────────────────────────────────
@router.post("/{incident_id}/transitions/{action}", summary="Incident lifecycle transition")
async def incident_transition(
    incident_id: uuid.UUID,
    action: str,
    payload: IncidentTransitionBody,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "edit")),
    db: AsyncSession = Depends(get_db),
):
    incident = await _get_incident(db, incident_id, cu.tenant_id)
    now = datetime.now(tz=timezone.utc)

    if action == "start_investigation":
        await wf_transition(db, entity_kind="incident", entity=incident,
                            to_status="under_investigation", tenant_id=cu.tenant_id,
                            actor_user_id=cu.user_id, entity_type="hse_incident")
        investigation = await _get_investigation(db, incident.id, cu.tenant_id)
        if investigation is None:
            investigation = Investigation(
                tenant_id=cu.tenant_id, incident_id=incident.id,
                lead_investigator_user_id=cu.user_id, started_at=now,
                created_by=cu.user_id,
            )
            db.add(investigation)
            await db.flush()
            await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            action="create", entity_type="hse_investigation",
                            entity_id=investigation.id,
                            after_data={"incident_number": incident.incident_number})

    elif action == "submit_for_approval":
        investigation = await _get_investigation(db, incident.id, cu.tenant_id)
        problems = []
        if investigation is None or investigation.completed_at is None:
            problems.append("investigation must be completed first")
        if investigation is not None:
            cause_count = (
                await db.execute(
                    select(func.count(InvestigationCause.id)).where(
                        InvestigationCause.tenant_id == cu.tenant_id,
                        InvestigationCause.investigation_id == investigation.id,
                    )
                )
            ).scalar_one()
            if cause_count == 0:
                problems.append("at least one cause must be recorded")
        if problems:
            raise HTTPException(status_code=422, detail="; ".join(problems))
        await wf_transition(db, entity_kind="incident", entity=incident,
                            to_status="pending_approval", tenant_id=cu.tenant_id,
                            actor_user_id=cu.user_id, entity_type="hse_incident")

    elif action == "close":
        allowed = await check_permission(cu, "hse_incidents", "close", db)
        if not allowed:
            raise HTTPException(status_code=403, detail="Permission denied: hse_incidents.close")
        open_actions = (
            await db.execute(
                select(HSEAction.action_number).where(
                    HSEAction.tenant_id == cu.tenant_id,
                    HSEAction.source_type == "incident",
                    HSEAction.source_id == incident.id,
                    HSEAction.is_deleted.is_(False),
                    HSEAction.status.not_in(FINISHED_ACTION_STATUSES),
                )
            )
        ).scalars().all()
        if open_actions:
            raise HTTPException(
                status_code=422,
                detail="Actions not verified/closed/cancelled: " + ", ".join(open_actions),
            )
        incident.closed_at = now
        incident.closed_by = cu.user_id
        await wf_transition(db, entity_kind="incident", entity=incident, to_status="closed",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_incident", notes=payload.notes)

    else:
        raise HTTPException(status_code=404, detail=f"Unknown transition '{action}'")

    await db.refresh(incident)
    return {"status": incident.status, "incident_number": incident.incident_number}


# ── Involved persons ─────────────────────────────────────────────────────────
@router.post("/{incident_id}/persons", response_model=IncidentPersonRead,
             status_code=http_status.HTTP_201_CREATED, summary="Add involved person")
async def add_incident_person(
    incident_id: uuid.UUID,
    payload: IncidentPersonCreate,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "edit")),
    db: AsyncSession = Depends(get_db),
):
    incident = await _get_incident(db, incident_id, cu.tenant_id)
    person = await _ensure_live(db, Person, payload.person_id, cu.tenant_id, "person")

    duplicate = (
        await db.execute(
            select(IncidentPerson.id).where(
                IncidentPerson.tenant_id == cu.tenant_id,
                IncidentPerson.incident_id == incident.id,
                IncidentPerson.person_id == payload.person_id,
                IncidentPerson.role == payload.role,
            )
        )
    ).scalar_one_or_none()
    if duplicate:
        raise HTTPException(status_code=409,
                            detail=f"Person already recorded with role '{payload.role}'")

    row = IncidentPerson(**payload.model_dump(), tenant_id=cu.tenant_id, incident_id=incident.id)
    db.add(row)
    await db.flush()
    await _recompute_recordable(db, incident)
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_incident_person", entity_id=row.id,
                    after_data={"incident_number": incident.incident_number,
                                "person": person.person_number, "role": payload.role,
                                "injury_classification": payload.injury_classification})
    await db.refresh(row)
    out = IncidentPersonRead.model_validate(row)
    out.full_name = person.full_name
    out.person_number = person.person_number
    return out


@router.get("/{incident_id}/persons", response_model=list[IncidentPersonRead],
            summary="List involved persons")
async def list_incident_persons(
    incident_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "view")),
    db: AsyncSession = Depends(get_db),
):
    incident = await _get_incident(db, incident_id, cu.tenant_id)
    rows = (
        await db.execute(
            select(IncidentPerson, Person.full_name, Person.person_number)
            .join(Person, Person.id == IncidentPerson.person_id)
            .where(IncidentPerson.tenant_id == cu.tenant_id,
                   IncidentPerson.incident_id == incident.id)
            .order_by(IncidentPerson.created_at)
        )
    ).all()
    out = []
    for link, full_name, person_number in rows:
        item = IncidentPersonRead.model_validate(link)
        item.full_name = full_name
        item.person_number = person_number
        out.append(item)
    return out


@router.delete("/{incident_id}/persons/{person_row_id}",
               status_code=http_status.HTTP_204_NO_CONTENT, summary="Remove involved person")
async def delete_incident_person(
    incident_id: uuid.UUID,
    person_row_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "edit")),
    db: AsyncSession = Depends(get_db),
):
    incident = await _get_incident(db, incident_id, cu.tenant_id)
    row = (
        await db.execute(
            select(IncidentPerson).where(
                IncidentPerson.id == person_row_id,
                IncidentPerson.tenant_id == cu.tenant_id,
                IncidentPerson.incident_id == incident.id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Involved person not found")
    before = {"incident_number": incident.incident_number,
              "person_id": str(row.person_id), "role": row.role}
    await db.delete(row)
    await db.flush()
    await _recompute_recordable(db, incident)
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="delete", entity_type="hse_incident_person", entity_id=person_row_id,
                    before_data=before)


# ── Investigation ────────────────────────────────────────────────────────────
@router.get("/{incident_id}/investigation", response_model=InvestigationRead,
            summary="Get investigation")
async def get_investigation(
    incident_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "view")),
    db: AsyncSession = Depends(get_db),
):
    await _get_incident(db, incident_id, cu.tenant_id)
    investigation = await _get_investigation(db, incident_id, cu.tenant_id)
    if investigation is None:
        raise HTTPException(status_code=404, detail="Investigation not started")
    return InvestigationRead.model_validate(investigation)


@router.patch("/{incident_id}/investigation", response_model=InvestigationRead,
              summary="Update investigation")
async def update_investigation(
    incident_id: uuid.UUID,
    payload: InvestigationUpdate,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "edit")),
    db: AsyncSession = Depends(get_db),
):
    await _get_incident(db, incident_id, cu.tenant_id)
    investigation = await _get_investigation(db, incident_id, cu.tenant_id)
    if investigation is None:
        raise HTTPException(status_code=404, detail="Investigation not started")

    data = payload.model_dump(exclude_unset=True)
    before = {k: str(getattr(investigation, k)) for k in data}
    for k, v in data.items():
        setattr(investigation, k, v)
    if data.get("status") == "completed" and investigation.completed_at is None:
        investigation.completed_at = datetime.now(tz=timezone.utc)
    elif data.get("status") == "open":
        investigation.completed_at = None
    investigation.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="update", entity_type="hse_investigation",
                    entity_id=investigation.id, before_data=before,
                    after_data={k: str(v) for k, v in data.items()})
    await db.refresh(investigation)
    return InvestigationRead.model_validate(investigation)


# ── Investigation causes ─────────────────────────────────────────────────────
@router.post("/{incident_id}/investigation/causes", response_model=InvestigationCauseRead,
             status_code=http_status.HTTP_201_CREATED, summary="Record cause")
async def add_cause(
    incident_id: uuid.UUID,
    payload: InvestigationCauseCreate,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "edit")),
    db: AsyncSession = Depends(get_db),
):
    incident = await _get_incident(db, incident_id, cu.tenant_id)
    investigation = await _get_investigation(db, incident_id, cu.tenant_id)
    if investigation is None:
        raise HTTPException(status_code=404, detail="Investigation not started")

    if payload.category_code:
        known = (
            await db.execute(
                select(LookupValue.id).where(
                    LookupValue.tenant_id == cu.tenant_id,
                    LookupValue.kind == "cause_category",
                    LookupValue.code == payload.category_code,
                    LookupValue.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if known is None:
            raise HTTPException(
                status_code=422,
                detail=f"Unknown cause category '{payload.category_code}' "
                       "(hse_lookup_values kind=cause_category)",
            )

    row = InvestigationCause(**payload.model_dump(), tenant_id=cu.tenant_id,
                             investigation_id=investigation.id)
    db.add(row)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_investigation_cause", entity_id=row.id,
                    after_data={"incident_number": incident.incident_number,
                                "level": payload.level, "category_code": payload.category_code})
    await db.refresh(row)
    return InvestigationCauseRead.model_validate(row)


@router.get("/{incident_id}/investigation/causes", response_model=list[InvestigationCauseRead],
            summary="List causes")
async def list_causes(
    incident_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "view")),
    db: AsyncSession = Depends(get_db),
):
    await _get_incident(db, incident_id, cu.tenant_id)
    investigation = await _get_investigation(db, incident_id, cu.tenant_id)
    if investigation is None:
        return []
    rows = (
        await db.execute(
            select(InvestigationCause)
            .where(InvestigationCause.tenant_id == cu.tenant_id,
                   InvestigationCause.investigation_id == investigation.id)
            .order_by(InvestigationCause.created_at)
        )
    ).scalars().all()
    return [InvestigationCauseRead.model_validate(r) for r in rows]


@router.delete("/{incident_id}/investigation/causes/{cause_id}",
               status_code=http_status.HTTP_204_NO_CONTENT, summary="Delete cause")
async def delete_cause(
    incident_id: uuid.UUID,
    cause_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_incidents", "edit")),
    db: AsyncSession = Depends(get_db),
):
    await _get_incident(db, incident_id, cu.tenant_id)
    investigation = await _get_investigation(db, incident_id, cu.tenant_id)
    if investigation is None:
        raise HTTPException(status_code=404, detail="Investigation not started")
    row = (
        await db.execute(
            select(InvestigationCause).where(
                InvestigationCause.id == cause_id,
                InvestigationCause.tenant_id == cu.tenant_id,
                InvestigationCause.investigation_id == investigation.id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Cause not found")
    before = {"level": row.level, "description": row.description}
    await db.delete(row)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="delete", entity_type="hse_investigation_cause", entity_id=cause_id,
                    before_data=before)


routers: list[APIRouter] = [categories_router, router]
