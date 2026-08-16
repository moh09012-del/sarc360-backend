"""
PHEHSE 360 — Environmental management: aspects (factory), waste, monitoring.
"""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse.environment import EnvironmentalAspect, EnvironmentalMonitoring, WasteRecord
from app.models.hse.master import Activity, Contractor, Site
from app.models.hse.platform import Document, LookupValue
from app.routers.hse.factory import build_crud_router
from app.schemas.hse.environment import (
    EnvironmentalAspectCreate, EnvironmentalAspectRead, EnvironmentalAspectUpdate,
    MonitoringCreate, MonitoringRead, MonitoringUpdate,
    WasteRecordCreate, WasteRecordPage, WasteRecordRead, WasteRecordUpdate, WasteTotalRow,
)
from app.services.audit import log_event
from app.services.permissions import require_permission

aspects_router = build_crud_router(
    model=EnvironmentalAspect, prefix="/hse/environmental-aspects",
    tag="HSE · Environmental Aspects", module="hse_environment",
    schema_create=EnvironmentalAspectCreate, schema_update=EnvironmentalAspectUpdate,
    schema_read=EnvironmentalAspectRead, entity_type="hse_environmental_aspect",
    search_fields=["code", "aspect", "impact"],
    fk_checks={"activity_id": Activity, "site_id": Site}, default_sort="code",
)

waste_router = APIRouter(prefix="/hse/waste-records", tags=["HSE · Waste"])
monitoring_router = APIRouter(prefix="/hse/environmental-monitoring", tags=["HSE · Monitoring"])


async def _validate_waste_type(db: AsyncSession, tenant_id: uuid.UUID, waste_type: str) -> None:
    known = (
        await db.execute(
            select(LookupValue.code).where(
                LookupValue.tenant_id == tenant_id,
                LookupValue.kind == "waste_type",
                LookupValue.is_active.is_(True),
            )
        )
    ).scalars().all()
    if known and waste_type not in known:
        raise HTTPException(status_code=422,
                            detail=f"Unknown waste_type '{waste_type}' (configure in lookups)")


@waste_router.get("", response_model=WasteRecordPage, summary="List waste records + totals")
async def list_waste(
    params: ListParams = Depends(),
    waste_type: str | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_environment", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(WasteRecord).where(WasteRecord.tenant_id == cu.tenant_id,
                                  WasteRecord.is_deleted.is_(False))
    if params.site_id:
        q = q.where(WasteRecord.site_id == params.site_id)
    if waste_type:
        q = q.where(WasteRecord.waste_type == waste_type)
    if date_from:
        q = q.where(WasteRecord.record_date >= date_from)
    if date_to:
        q = q.where(WasteRecord.record_date <= date_to)

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(WasteRecord.record_date.desc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    # totals aggregate over the same filtered set
    totals_q = select(WasteRecord.waste_type, func.sum(WasteRecord.quantity)).where(
        WasteRecord.tenant_id == cu.tenant_id, WasteRecord.is_deleted.is_(False)
    )
    if params.site_id:
        totals_q = totals_q.where(WasteRecord.site_id == params.site_id)
    if waste_type:
        totals_q = totals_q.where(WasteRecord.waste_type == waste_type)
    if date_from:
        totals_q = totals_q.where(WasteRecord.record_date >= date_from)
    if date_to:
        totals_q = totals_q.where(WasteRecord.record_date <= date_to)
    totals = (await db.execute(totals_q.group_by(WasteRecord.waste_type))).all()

    page = WasteRecordPage(
        items=[WasteRecordRead.model_validate(r) for r in rows],
        total=total, page=params.page, page_size=params.page_size,
        pages=(total + params.page_size - 1) // params.page_size if total else 1,
        totals=[WasteTotalRow(waste_type=t, total_quantity=s) for t, s in totals],
    )
    return page


@waste_router.post("", response_model=WasteRecordRead,
                   status_code=http_status.HTTP_201_CREATED, summary="Record waste")
async def create_waste(
    payload: WasteRecordCreate,
    cu: CurrentUser = Depends(require_permission("hse_environment", "create")),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    await _validate_waste_type(db, cu.tenant_id, data["waste_type"])
    for f, m in (("disposal_contractor_id", Contractor), ("site_id", Site),
                 ("manifest_document_id", Document)):
        if data.get(f) is not None:
            await ensure_tenant_owned(db, m, data[f], cu.tenant_id, f)
    row = WasteRecord(**data, tenant_id=cu.tenant_id, created_by=cu.user_id)
    db.add(row)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_waste_record", entity_id=row.id,
                    after_data={"waste_type": row.waste_type, "quantity": str(row.quantity)})
    await db.refresh(row)
    return WasteRecordRead.model_validate(row)


@waste_router.patch("/{record_id}", response_model=WasteRecordRead, summary="Update waste record")
async def update_waste(
    record_id: uuid.UUID,
    payload: WasteRecordUpdate,
    cu: CurrentUser = Depends(require_permission("hse_environment", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(WasteRecord).where(WasteRecord.id == record_id,
                                      WasteRecord.tenant_id == cu.tenant_id,
                                      WasteRecord.is_deleted.is_(False))
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Waste record not found")
    data = payload.model_dump(exclude_unset=True)
    if "waste_type" in data:
        await _validate_waste_type(db, cu.tenant_id, data["waste_type"])
    for k, v in data.items():
        setattr(row, k, v)
    row.updated_by = cu.user_id
    await db.flush()
    await db.refresh(row)
    return WasteRecordRead.model_validate(row)


@waste_router.delete("/{record_id}", status_code=http_status.HTTP_204_NO_CONTENT,
                     summary="Delete waste record (soft)")
async def delete_waste(
    record_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_environment", "delete")),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(WasteRecord).where(WasteRecord.id == record_id,
                                      WasteRecord.tenant_id == cu.tenant_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Waste record not found")
    row.is_deleted = True
    await db.flush()


@monitoring_router.get("", response_model=Page[MonitoringRead], summary="List measurements")
async def list_monitoring(
    params: ListParams = Depends(),
    parameter: str | None = Query(None),
    within_limit: bool | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_environment", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(EnvironmentalMonitoring).where(EnvironmentalMonitoring.tenant_id == cu.tenant_id)
    if parameter:
        q = q.where(EnvironmentalMonitoring.parameter == parameter)
    if params.site_id:
        q = q.where(EnvironmentalMonitoring.site_id == params.site_id)
    if within_limit is not None:
        q = q.where(EnvironmentalMonitoring.within_limit.is_(within_limit))
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(EnvironmentalMonitoring.measured_at.desc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([MonitoringRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@monitoring_router.post("", response_model=MonitoringRead,
                        status_code=http_status.HTTP_201_CREATED, summary="Record measurement")
async def create_monitoring(
    payload: MonitoringCreate,
    cu: CurrentUser = Depends(require_permission("hse_environment", "create")),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    if data.get("site_id"):
        await ensure_tenant_owned(db, Site, data["site_id"], cu.tenant_id, "site_id")
    row = EnvironmentalMonitoring(**data, tenant_id=cu.tenant_id, created_by=cu.user_id)
    if row.limit_value is not None:
        row.within_limit = row.value <= row.limit_value
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return MonitoringRead.model_validate(row)


@monitoring_router.patch("/{entry_id}", response_model=MonitoringRead, summary="Update measurement")
async def update_monitoring(
    entry_id: uuid.UUID,
    payload: MonitoringUpdate,
    cu: CurrentUser = Depends(require_permission("hse_environment", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(EnvironmentalMonitoring).where(
                EnvironmentalMonitoring.id == entry_id,
                EnvironmentalMonitoring.tenant_id == cu.tenant_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Measurement not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    row.within_limit = (row.value <= row.limit_value) if row.limit_value is not None else None
    row.updated_by = cu.user_id
    await db.flush()
    await db.refresh(row)
    return MonitoringRead.model_validate(row)


routers: list[APIRouter] = [aspects_router, waste_router, monitoring_router]
