"""
PHEHSE 360 — master data routers (factory-generated + contractor extras).
"""
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, status as http_status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse import (
    Activity, Asset, Contractor, ContractorEvaluation, HSEDepartment, Location, Site,
)
from app.models.project import Project
from app.routers.hse.factory import build_crud_router
from app.schemas.hse.master import (
    ActivityCreate, ActivityRead, ActivityUpdate,
    AssetCreate, AssetRead, AssetUpdate,
    ContractorCreate, ContractorEvaluationCreate, ContractorEvaluationRead,
    ContractorRead, ContractorUpdate,
    DepartmentCreate, DepartmentRead, DepartmentUpdate,
    LocationCreate, LocationRead, LocationUpdate,
    SiteCreate, SiteRead, SiteUpdate,
)
from app.services.audit import log_event
from app.services.permissions import require_permission

sites_router = build_crud_router(
    model=Site, prefix="/hse/sites", tag="HSE · Sites", module="hse_master",
    schema_create=SiteCreate, schema_update=SiteUpdate, schema_read=SiteRead,
    entity_type="hse_site", search_fields=["name", "code", "city"],
    fk_checks={"project_id": Project}, default_sort="code",
)

locations_router = build_crud_router(
    model=Location, prefix="/hse/locations", tag="HSE · Locations", module="hse_master",
    schema_create=LocationCreate, schema_update=LocationUpdate, schema_read=LocationRead,
    entity_type="hse_location", search_fields=["name", "code"],
    fk_checks={"site_id": Site, "parent_id": Location}, default_sort="code",
)

departments_router = build_crud_router(
    model=HSEDepartment, prefix="/hse/departments", tag="HSE · Departments", module="hse_master",
    schema_create=DepartmentCreate, schema_update=DepartmentUpdate, schema_read=DepartmentRead,
    entity_type="hse_department", search_fields=["name", "code"],
    soft_delete=False, default_sort="code",
)

activities_router = build_crud_router(
    model=Activity, prefix="/hse/activities", tag="HSE · Activities", module="hse_master",
    schema_create=ActivityCreate, schema_update=ActivityUpdate, schema_read=ActivityRead,
    entity_type="hse_activity", search_fields=["name", "code", "category"],
    default_sort="code",
)

assets_router = build_crud_router(
    model=Asset, prefix="/hse/assets", tag="HSE · Assets", module="hse_master",
    schema_create=AssetCreate, schema_update=AssetUpdate, schema_read=AssetRead,
    entity_type="hse_asset", search_fields=["name", "code", "serial_number"],
    fk_checks={"site_id": Site, "location_id": Location}, default_sort="code",
)

contractors_router = build_crud_router(
    model=Contractor, prefix="/hse/contractors", tag="HSE · Contractors", module="hse_contractors",
    schema_create=ContractorCreate, schema_update=ContractorUpdate, schema_read=ContractorRead,
    entity_type="hse_contractor", search_fields=["name", "code", "cr_number"],
    default_sort="code",
)


# ── Contractor evaluations (feeds the cached performance score) ──────────────
@contractors_router.post(
    "/{entity_id}/evaluations",
    response_model=ContractorEvaluationRead,
    status_code=http_status.HTTP_201_CREATED,
    summary="Record contractor evaluation",
)
async def create_evaluation(
    entity_id: uuid.UUID,
    payload: ContractorEvaluationCreate,
    cu: CurrentUser = Depends(require_permission("hse_contractors", "edit")),
    db: AsyncSession = Depends(get_db),
):
    contractor = await ensure_tenant_owned(db, Contractor, entity_id, cu.tenant_id, "contractor")
    data = payload.model_dump()
    data["contractor_id"] = entity_id
    row = ContractorEvaluation(**data, tenant_id=cu.tenant_id,
                               evaluated_by=cu.user_id, created_by=cu.user_id)
    db.add(row)
    await db.flush()
    # refresh cached score = average of overall scores
    avg = (
        await db.execute(
            select(func.avg(ContractorEvaluation.overall_score)).where(
                ContractorEvaluation.tenant_id == cu.tenant_id,
                ContractorEvaluation.contractor_id == entity_id,
            )
        )
    ).scalar_one()
    contractor.performance_score = Decimal(avg).quantize(Decimal("0.01")) if avg is not None else None
    await db.flush()
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="create", entity_type="hse_contractor_evaluation", entity_id=row.id,
        after_data={"contractor_id": str(entity_id), "overall_score": str(payload.overall_score)},
    )
    await db.refresh(row)
    return ContractorEvaluationRead.model_validate(row)


@contractors_router.get(
    "/{entity_id}/evaluations",
    response_model=list[ContractorEvaluationRead],
    summary="List contractor evaluations",
)
async def list_evaluations(
    entity_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_contractors", "view")),
    db: AsyncSession = Depends(get_db),
):
    await ensure_tenant_owned(db, Contractor, entity_id, cu.tenant_id, "contractor")
    rows = (
        await db.execute(
            select(ContractorEvaluation)
            .where(ContractorEvaluation.tenant_id == cu.tenant_id,
                   ContractorEvaluation.contractor_id == entity_id)
            .order_by(ContractorEvaluation.period_year.desc(),
                      ContractorEvaluation.period_quarter.desc().nullslast())
        )
    ).scalars().all()
    return [ContractorEvaluationRead.model_validate(r) for r in rows]


routers: list[APIRouter] = [
    sites_router, locations_router, departments_router,
    activities_router, assets_router, contractors_router,
]
