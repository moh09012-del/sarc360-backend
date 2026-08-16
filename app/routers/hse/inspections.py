"""
PHEHSE 360 — Inspection engine routers: templates (factory CRUD + item
management) and inspection executions.

Lifecycle: scheduled → in_progress → completed → closed (cancel from
scheduled). /start snapshots the template checklist into responses,
/complete computes the weighted score; findings are raised explicitly
(never auto-created) and must all leave 'open' before close.
"""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse import (
    Activity, Asset, Contractor, Finding, Inspection, InspectionResponse,
    InspectionTemplate, InspectionTemplateItem, Location, Person, Site,
)
from app.routers.hse.factory import build_crud_router
from app.schemas.hse.action import FindingRead
from app.schemas.hse.inspection import (
    InspectionCreate, InspectionDetailRead, InspectionFindingIn, InspectionRead,
    InspectionResponseRead, InspectionTemplateCreate, InspectionTemplateRead,
    InspectionTemplateUpdate, InspectionTransitionAction, InspectionUpdate,
    ResponseAnswerIn, TemplateItemIn, TemplateItemRead, TransitionRequest,
)
from app.services.audit import log_event
from app.services.hse.action_engine import validate_source
from app.services.hse.numbering import next_number
from app.services.hse.workflow import transition
from app.services.permissions import require_permission

templates_router = build_crud_router(
    model=InspectionTemplate, prefix="/hse/inspection-templates",
    tag="HSE · Inspection templates", module="hse_inspections",
    schema_create=InspectionTemplateCreate, schema_update=InspectionTemplateUpdate,
    schema_read=InspectionTemplateRead, entity_type="hse_inspection_template",
    search_fields=["code", "name", "category"], default_sort="code",
)


async def _get_template(
    db: AsyncSession, template_id: uuid.UUID, tenant_id: uuid.UUID
) -> InspectionTemplate:
    row = (
        await db.execute(
            select(InspectionTemplate).where(
                InspectionTemplate.id == template_id,
                InspectionTemplate.tenant_id == tenant_id,
                InspectionTemplate.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"hse_inspection_template {template_id} not found")
    return row


async def _items_of(
    db: AsyncSession, template_id: uuid.UUID, tenant_id: uuid.UUID
) -> list[InspectionTemplateItem]:
    return (
        await db.execute(
            select(InspectionTemplateItem)
            .where(
                InspectionTemplateItem.tenant_id == tenant_id,
                InspectionTemplateItem.template_id == template_id,
            )
            .order_by(InspectionTemplateItem.item_no)
        )
    ).scalars().all()


# ── Template items (atomic replace) ──────────────────────────────────────────
@templates_router.put("/{entity_id}/items", response_model=list[TemplateItemRead],
                      summary="Replace all template items")
async def set_template_items(
    entity_id: uuid.UUID,
    payload: list[TemplateItemIn],
    cu: CurrentUser = Depends(require_permission("hse_inspections", "edit")),
    db: AsyncSession = Depends(get_db),
):
    template = await _get_template(db, entity_id, cu.tenant_id)

    seen: set[int] = set()
    for item in payload:
        if item.item_no in seen:
            raise HTTPException(status_code=422, detail=f"Duplicate item_no {item.item_no}")
        seen.add(item.item_no)

    for existing in await _items_of(db, entity_id, cu.tenant_id):
        await db.delete(existing)
    await db.flush()

    rows = [
        InspectionTemplateItem(**item.model_dump(), template_id=entity_id, tenant_id=cu.tenant_id)
        for item in sorted(payload, key=lambda i: i.item_no)
    ]
    db.add_all(rows)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="update", entity_type="hse_inspection_template", entity_id=template.id,
        after_data={"items": [r.item_no for r in rows]},
    )
    return [TemplateItemRead.model_validate(r) for r in rows]


@templates_router.get("/{entity_id}/items", response_model=list[TemplateItemRead],
                      summary="List template items")
async def list_template_items(
    entity_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_inspections", "view")),
    db: AsyncSession = Depends(get_db),
):
    await _get_template(db, entity_id, cu.tenant_id)
    rows = await _items_of(db, entity_id, cu.tenant_id)
    return [TemplateItemRead.model_validate(r) for r in rows]


# ── Inspections ──────────────────────────────────────────────────────────────
inspections_router = APIRouter(prefix="/hse/inspections", tags=["HSE · Inspections"])

_INSPECTION_FKS: dict[str, type] = {
    "template_id": InspectionTemplate, "site_id": Site, "location_id": Location,
    "asset_id": Asset, "contractor_id": Contractor, "activity_id": Activity,
    "inspector_person_id": Person,
}

# action → target status (the workflow map validates the source status)
_ACTIONS: dict[str, str] = {"close": "closed", "cancel": "cancelled"}


async def _ensure_live(db: AsyncSession, model, entity_id, tenant_id, label: str):
    row = await ensure_tenant_owned(db, model, entity_id, tenant_id, label)
    if row is not None and getattr(row, "is_deleted", False):
        raise HTTPException(status_code=404, detail=f"{label} {entity_id} not found")
    return row


async def _get_inspection(
    db: AsyncSession, inspection_id: uuid.UUID, tenant_id: uuid.UUID
) -> Inspection:
    row = (
        await db.execute(
            select(Inspection).where(
                Inspection.id == inspection_id,
                Inspection.tenant_id == tenant_id,
                Inspection.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"hse_inspection {inspection_id} not found")
    return row


async def _validate_inspection_fks(db: AsyncSession, data: dict, tenant_id: uuid.UUID) -> None:
    for field, fk_model in _INSPECTION_FKS.items():
        if data.get(field) is not None:
            await _ensure_live(db, fk_model, data[field], tenant_id, field)


async def _responses_of(
    db: AsyncSession, inspection_id: uuid.UUID, tenant_id: uuid.UUID
) -> list[InspectionResponse]:
    return (
        await db.execute(
            select(InspectionResponse)
            .where(
                InspectionResponse.tenant_id == tenant_id,
                InspectionResponse.inspection_id == inspection_id,
            )
            .order_by(InspectionResponse.created_at)
        )
    ).scalars().all()


async def _detail(db: AsyncSession, tenant_id: uuid.UUID, row: Inspection) -> InspectionDetailRead:
    responses = await _responses_of(db, row.id, tenant_id)
    return InspectionDetailRead(
        **InspectionRead.model_validate(row).model_dump(),
        responses=[InspectionResponseRead.model_validate(r) for r in responses],
    )


@inspections_router.get("", response_model=Page[InspectionRead], summary="List inspections")
async def list_inspections(
    params: ListParams = Depends(),
    template_id: uuid.UUID | None = Query(None),
    location_id: uuid.UUID | None = Query(None),
    contractor_id: uuid.UUID | None = Query(None),
    scheduled_from: date | None = Query(None),
    scheduled_to: date | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_inspections", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(Inspection).where(
        Inspection.tenant_id == cu.tenant_id, Inspection.is_deleted.is_(False)
    )
    if params.status:
        q = q.where(Inspection.status == params.status)
    if params.site_id:
        q = q.where(Inspection.site_id == params.site_id)
    if template_id:
        q = q.where(Inspection.template_id == template_id)
    if location_id:
        q = q.where(Inspection.location_id == location_id)
    if contractor_id:
        q = q.where(Inspection.contractor_id == contractor_id)
    if scheduled_from:
        q = q.where(Inspection.scheduled_date >= scheduled_from)
    if scheduled_to:
        q = q.where(Inspection.scheduled_date <= scheduled_to)
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(Inspection.title.ilike(like), Inspection.inspection_number.ilike(like)))

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()

    if params.sort:
        desc = params.sort.startswith("-")
        col = getattr(Inspection, params.sort.lstrip("-"), None)
        q = q.order_by(col.desc() if desc else col.asc()) if col is not None else q
    else:
        q = q.order_by(Inspection.created_at.desc())

    rows = (await db.execute(q.offset(params.offset).limit(params.page_size))).scalars().all()
    return Page.build([InspectionRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@inspections_router.post("", response_model=InspectionRead,
                         status_code=http_status.HTTP_201_CREATED,
                         summary="Create inspection (scheduled)")
async def create_inspection(
    payload: InspectionCreate,
    cu: CurrentUser = Depends(require_permission("hse_inspections", "create")),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    await _validate_inspection_fks(db, data, cu.tenant_id)
    data["inspection_number"] = await next_number(db, cu.tenant_id, "INS")
    row = Inspection(**data, tenant_id=cu.tenant_id, created_by=cu.user_id)
    db.add(row)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="create", entity_type="hse_inspection", entity_id=row.id,
        after_data={k: str(v) for k, v in data.items() if v is not None},
    )
    await db.refresh(row)
    return InspectionRead.model_validate(row)


@inspections_router.get("/{inspection_id}", response_model=InspectionDetailRead,
                        summary="Get inspection with responses")
async def get_inspection(
    inspection_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_inspections", "view")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_inspection(db, inspection_id, cu.tenant_id)
    return await _detail(db, cu.tenant_id, row)


@inspections_router.patch("/{inspection_id}", response_model=InspectionRead,
                          summary="Update inspection scheduling fields")
async def update_inspection(
    inspection_id: uuid.UUID,
    payload: InspectionUpdate,
    cu: CurrentUser = Depends(require_permission("hse_inspections", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_inspection(db, inspection_id, cu.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    await _validate_inspection_fks(db, data, cu.tenant_id)
    before = {k: str(getattr(row, k)) for k in data if hasattr(row, k)}
    for k, v in data.items():
        setattr(row, k, v)
    row.updated_by = cu.user_id
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="update", entity_type="hse_inspection", entity_id=row.id,
        before_data=before, after_data={k: str(v) for k, v in data.items()},
    )
    await db.refresh(row)
    return InspectionRead.model_validate(row)


@inspections_router.post("/{inspection_id}/start", response_model=InspectionDetailRead,
                         summary="Start inspection (scheduled → in_progress)")
async def start_inspection(
    inspection_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_inspections", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_inspection(db, inspection_id, cu.tenant_id)
    await transition(
        db, entity_kind="inspection", entity=row, to_status="in_progress",
        tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
    )
    # Snapshot the checklist once — idempotent if responses already exist.
    existing = await _responses_of(db, inspection_id, cu.tenant_id)
    if not existing and row.template_id is not None:
        items = await _items_of(db, row.template_id, cu.tenant_id)
        db.add_all(
            InspectionResponse(
                tenant_id=cu.tenant_id, inspection_id=row.id,
                template_item_id=item.id, question=item.question, answer="na",
            )
            for item in items
        )
        await db.flush()
    await db.refresh(row)
    return await _detail(db, cu.tenant_id, row)


@inspections_router.put("/{inspection_id}/responses",
                        response_model=list[InspectionResponseRead],
                        summary="Bulk update inspection answers")
async def set_responses(
    inspection_id: uuid.UUID,
    payload: list[ResponseAnswerIn],
    cu: CurrentUser = Depends(require_permission("hse_inspections", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_inspection(db, inspection_id, cu.tenant_id)
    if row.status != "in_progress":
        raise HTTPException(
            status_code=409,
            detail="Responses can only be answered while the inspection is in progress",
        )
    responses = await _responses_of(db, inspection_id, cu.tenant_id)
    by_id = {r.id: r for r in responses}
    for entry in payload:
        resp = by_id.get(entry.response_id)
        if resp is None:
            raise HTTPException(
                status_code=404,
                detail=f"hse_inspection_response {entry.response_id} not found",
            )
        resp.answer = entry.answer
        data = entry.model_dump(exclude_unset=True)
        if "notes" in data:
            resp.notes = data["notes"]
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="update", entity_type="hse_inspection", entity_id=row.id,
        after_data={"responses_answered": [str(e.response_id) for e in payload]},
    )
    return [InspectionResponseRead.model_validate(r) for r in responses]


@inspections_router.post("/{inspection_id}/complete", response_model=InspectionRead,
                         summary="Complete inspection (in_progress → completed)")
async def complete_inspection(
    inspection_id: uuid.UUID,
    payload: TransitionRequest | None = None,
    cu: CurrentUser = Depends(require_permission("hse_inspections", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_inspection(db, inspection_id, cu.tenant_id)
    responses = await _responses_of(db, inspection_id, cu.tenant_id)

    # Weighted score: OK / (OK + NOT_OK), NA excluded; snapshot weight 1 when
    # the response has no surviving template item.
    item_ids = [r.template_item_id for r in responses if r.template_item_id is not None]
    weights: dict[uuid.UUID, int] = {}
    if item_ids:
        weights = dict(
            (
                await db.execute(
                    select(InspectionTemplateItem.id, InspectionTemplateItem.weight).where(
                        InspectionTemplateItem.tenant_id == cu.tenant_id,
                        InspectionTemplateItem.id.in_(item_ids),
                    )
                )
            ).all()
        )
    ok = sum(weights.get(r.template_item_id, 1) for r in responses if r.answer == "ok")
    not_ok = sum(weights.get(r.template_item_id, 1) for r in responses if r.answer == "not_ok")
    denom = ok + not_ok
    score = (Decimal(ok * 100) / Decimal(denom)).quantize(Decimal("0.01")) if denom else None

    notes = payload.notes if payload else None
    await transition(
        db, entity_kind="inspection", entity=row, to_status="completed",
        tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        notes=notes or (f"score_pct={score}" if score is not None else None),
    )
    row.score_pct = score
    row.performed_at = datetime.now(timezone.utc)
    row.updated_by = cu.user_id
    await db.flush()
    await db.refresh(row)
    return InspectionRead.model_validate(row)


@inspections_router.post("/{inspection_id}/findings", response_model=FindingRead,
                         status_code=http_status.HTTP_201_CREATED,
                         summary="Raise finding from inspection")
async def create_inspection_finding(
    inspection_id: uuid.UUID,
    payload: InspectionFindingIn,
    cu: CurrentUser = Depends(require_permission("hse_inspections", "edit")),
    db: AsyncSession = Depends(get_db),
):
    await _get_inspection(db, inspection_id, cu.tenant_id)
    await validate_source(db, cu.tenant_id, "inspection", inspection_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("site_id") is not None:
        await _ensure_live(db, Site, data["site_id"], cu.tenant_id, "site_id")
    if data.get("location_id") is not None:
        await _ensure_live(db, Location, data["location_id"], cu.tenant_id, "location_id")
    row = Finding(
        **data, tenant_id=cu.tenant_id,
        finding_number=await next_number(db, cu.tenant_id, "FND"),
        source_type="inspection", source_id=inspection_id, created_by=cu.user_id,
    )
    db.add(row)
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="create", entity_type="hse_finding", entity_id=row.id,
        after_data={"finding_number": row.finding_number, "source_type": "inspection",
                    "source_id": str(inspection_id), "classification": payload.classification},
    )
    await db.refresh(row)
    return FindingRead.model_validate(row)


@inspections_router.post("/{inspection_id}/transitions/{action}",
                         response_model=InspectionRead,
                         summary="Transition inspection status")
async def transition_inspection(
    inspection_id: uuid.UUID,
    action: InspectionTransitionAction,
    payload: TransitionRequest | None = None,
    cu: CurrentUser = Depends(require_permission("hse_inspections", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_inspection(db, inspection_id, cu.tenant_id)
    if action == "close":
        open_findings = (
            await db.execute(
                select(func.count()).select_from(Finding).where(
                    Finding.tenant_id == cu.tenant_id,
                    Finding.source_type == "inspection",
                    Finding.source_id == inspection_id,
                    Finding.is_deleted.is_(False),
                    Finding.status == "open",
                )
            )
        ).scalar_one()
        if open_findings:
            raise HTTPException(
                status_code=422,
                detail=f"{open_findings} open finding(s) must be actioned or closed "
                       "before the inspection can be closed",
            )
    await transition(
        db, entity_kind="inspection", entity=row, to_status=_ACTIONS[action],
        tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        notes=payload.notes if payload else None,
    )
    await db.refresh(row)
    return InspectionRead.model_validate(row)


routers: list[APIRouter] = [templates_router, inspections_router]
