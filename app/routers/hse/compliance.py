"""
PHEHSE 360 — Compliance register: standards (factory) + requirements.
compliance_status changes ONLY via /evaluate (audited with before/after).
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse.audit_compliance import ComplianceRequirement, ComplianceStandard
from app.models.hse.master import Site
from app.routers.hse.factory import build_crud_router
from app.schemas.hse.audit_compliance import (
    ComplianceActionCreate, ComplianceEvaluationIn, ComplianceRequirementCreate,
    ComplianceRequirementRead, ComplianceRequirementUpdate, ComplianceStandardCreate,
    ComplianceStandardRead, ComplianceStandardUpdate,
)
from app.services.audit import log_event
from app.services.hse.action_engine import create_action
from app.services.permissions import require_permission

standards_router = build_crud_router(
    model=ComplianceStandard, prefix="/hse/compliance-standards",
    tag="HSE · Compliance Standards", module="hse_compliance",
    schema_create=ComplianceStandardCreate, schema_update=ComplianceStandardUpdate,
    schema_read=ComplianceStandardRead, entity_type="hse_compliance_standard",
    search_fields=["name", "code"], default_sort="code",
)

router = APIRouter(prefix="/hse/compliance-requirements", tags=["HSE · Compliance"])


async def _get_req(db: AsyncSession, req_id: uuid.UUID, tenant_id: uuid.UUID) -> ComplianceRequirement:
    row = (
        await db.execute(
            select(ComplianceRequirement).where(
                ComplianceRequirement.id == req_id,
                ComplianceRequirement.tenant_id == tenant_id,
                ComplianceRequirement.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Requirement {req_id} not found")
    return row


@router.get("", response_model=Page[ComplianceRequirementRead], summary="List requirements")
async def list_requirements(
    params: ListParams = Depends(),
    standard_id: uuid.UUID | None = Query(None),
    compliance_status: str | None = Query(None),
    review_overdue: bool = Query(False),
    cu: CurrentUser = Depends(require_permission("hse_compliance", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(ComplianceRequirement).where(
        ComplianceRequirement.tenant_id == cu.tenant_id,
        ComplianceRequirement.is_deleted.is_(False),
    )
    if standard_id:
        q = q.where(ComplianceRequirement.standard_id == standard_id)
    if compliance_status:
        q = q.where(ComplianceRequirement.compliance_status == compliance_status)
    if params.site_id:
        q = q.where(or_(ComplianceRequirement.site_id == params.site_id,
                        ComplianceRequirement.site_id.is_(None)))
    if review_overdue:
        q = q.where(ComplianceRequirement.review_date.is_not(None),
                    ComplianceRequirement.review_date < datetime.now(tz=timezone.utc).date())
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(ComplianceRequirement.title.ilike(like),
                        ComplianceRequirement.clause_ref.ilike(like)))
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(ComplianceRequirement.clause_ref.asc().nullslast())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([ComplianceRequirementRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@router.post("", response_model=ComplianceRequirementRead,
             status_code=http_status.HTTP_201_CREATED, summary="Create requirement")
async def create_requirement(
    payload: ComplianceRequirementCreate,
    cu: CurrentUser = Depends(require_permission("hse_compliance", "create")),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    await ensure_tenant_owned(db, ComplianceStandard, data.get("standard_id"), cu.tenant_id, "standard_id")
    if data.get("site_id"):
        await ensure_tenant_owned(db, Site, data["site_id"], cu.tenant_id, "site_id")
    req = ComplianceRequirement(**data, tenant_id=cu.tenant_id, created_by=cu.user_id)
    db.add(req)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_compliance_requirement",
                    entity_id=req.id, after_data={"title": req.title})
    await db.refresh(req)
    return ComplianceRequirementRead.model_validate(req)


@router.get("/{req_id}", response_model=ComplianceRequirementRead, summary="Get requirement")
async def get_requirement(
    req_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_compliance", "view")),
    db: AsyncSession = Depends(get_db),
):
    return ComplianceRequirementRead.model_validate(await _get_req(db, req_id, cu.tenant_id))


@router.patch("/{req_id}", response_model=ComplianceRequirementRead, summary="Update requirement")
async def update_requirement(
    req_id: uuid.UUID,
    payload: ComplianceRequirementUpdate,
    cu: CurrentUser = Depends(require_permission("hse_compliance", "edit")),
    db: AsyncSession = Depends(get_db),
):
    req = await _get_req(db, req_id, cu.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    data.pop("compliance_status", None)  # /evaluate only
    if data.get("site_id"):
        await ensure_tenant_owned(db, Site, data["site_id"], cu.tenant_id, "site_id")
    before = {k: str(getattr(req, k)) for k in data}
    for k, v in data.items():
        setattr(req, k, v)
    req.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="update", entity_type="hse_compliance_requirement",
                    entity_id=req.id, before_data=before,
                    after_data={k: str(v) for k, v in data.items()})
    await db.refresh(req)
    return ComplianceRequirementRead.model_validate(req)


@router.post("/{req_id}/evaluate", summary="Evaluate compliance status")
async def evaluate_requirement(
    req_id: uuid.UUID,
    payload: ComplianceEvaluationIn,
    cu: CurrentUser = Depends(require_permission("hse_compliance", "approve")),
    db: AsyncSession = Depends(get_db),
):
    req = await _get_req(db, req_id, cu.tenant_id)
    before = {"compliance_status": req.compliance_status, "gap_description": req.gap_description}
    req.compliance_status = payload.compliance_status
    req.gap_description = payload.gap_description
    if payload.review_date:
        req.review_date = payload.review_date
    req.last_evaluated_at = datetime.now(tz=timezone.utc).date()
    req.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="evaluate", entity_type="hse_compliance_requirement",
                    entity_id=req.id, before_data=before,
                    after_data={"compliance_status": payload.compliance_status,
                                "gap_description": payload.gap_description})
    hint = None
    if payload.compliance_status in ("non_compliant", "partial"):
        hint = "Raise a corrective action via POST /actions on this requirement"
    return {**ComplianceRequirementRead.model_validate(req).model_dump(mode="json"),
            "action_hint": hint}


@router.post("/{req_id}/actions", status_code=http_status.HTTP_201_CREATED,
             summary="Raise corrective action from requirement")
async def raise_action(
    req_id: uuid.UUID,
    payload: ComplianceActionCreate,
    cu: CurrentUser = Depends(require_permission("hse_actions", "create")),
    db: AsyncSession = Depends(get_db),
):
    req = await _get_req(db, req_id, cu.tenant_id)
    action = await create_action(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        title=payload.title, description=payload.description,
        due_date=payload.due_date, source_type="compliance", source_id=req.id,
        action_type=payload.action_type, priority=payload.priority,
        owner_user_id=payload.owner_user_id, owner_person_id=payload.owner_person_id,
        site_id=payload.site_id or req.site_id,
    )
    return {"id": str(action.id), "action_number": action.action_number}


routers: list[APIRouter] = [standards_router, router]
