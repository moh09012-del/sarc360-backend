"""
PHEHSE 360 — administration & configuration:
lookups, notification rules, KPI definitions, risk matrix, manhours.
"""
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse.master import Site
from app.models.hse.platform import (
    KPIDefinition, LookupValue, ManhoursEntry, NotificationRule,
    RiskMatrixCell, RiskMatrixLevel,
)
from app.models.timesheet import Timesheet
from app.schemas.hse.admin import (
    KPIDefinitionCreate, KPIDefinitionRead, KPIDefinitionUpdate,
    LookupValueCreate, LookupValueRead, LookupValueUpdate,
    ManhoursRead, ManhoursUpsert,
    NotificationRuleCreate, NotificationRuleRead, NotificationRuleUpdate,
    RiskMatrixCellIn, RiskMatrixCellOut, RiskMatrixLevelRead,
    RiskMatrixLevelUpdate, RiskMatrixRead,
)
from app.services.audit import log_event
from app.services.permissions import require_permission

lookups_router = APIRouter(prefix="/hse/lookup-values", tags=["HSE · Admin"])
rules_router = APIRouter(prefix="/hse/notification-rules", tags=["HSE · Admin"])
kpi_router = APIRouter(prefix="/hse/kpi-definitions", tags=["HSE · Admin"])
matrix_router = APIRouter(prefix="/hse/risk-matrix", tags=["HSE · Admin"])
manhours_router = APIRouter(prefix="/hse/manhours", tags=["HSE · Admin"])


# ── Lookups ──────────────────────────────────────────────────────────────────
@lookups_router.get("", response_model=list[LookupValueRead], summary="List lookup values")
async def list_lookups(
    kind: str | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_admin", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(LookupValue).where(LookupValue.tenant_id == cu.tenant_id)
    if kind:
        q = q.where(LookupValue.kind == kind)
    rows = (await db.execute(q.order_by(LookupValue.kind, LookupValue.display_order))).scalars().all()
    return [LookupValueRead.model_validate(r) for r in rows]


@lookups_router.post("", response_model=LookupValueRead,
                     status_code=http_status.HTTP_201_CREATED, summary="Add lookup value")
async def create_lookup(
    payload: LookupValueCreate,
    cu: CurrentUser = Depends(require_permission("hse_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    exists = (
        await db.execute(
            select(LookupValue).where(LookupValue.tenant_id == cu.tenant_id,
                                      LookupValue.kind == payload.kind,
                                      LookupValue.code == payload.code)
        )
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail="Lookup code already exists for this kind")
    row = LookupValue(**payload.model_dump(), tenant_id=cu.tenant_id, created_by=cu.user_id)
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return LookupValueRead.model_validate(row)


@lookups_router.patch("/{value_id}", response_model=LookupValueRead, summary="Update lookup value")
async def update_lookup(
    value_id: uuid.UUID,
    payload: LookupValueUpdate,
    cu: CurrentUser = Depends(require_permission("hse_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(LookupValue).where(LookupValue.id == value_id,
                                      LookupValue.tenant_id == cu.tenant_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Lookup value not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    await db.flush()
    await db.refresh(row)
    return LookupValueRead.model_validate(row)


# ── Notification rules ───────────────────────────────────────────────────────
@rules_router.get("", response_model=list[NotificationRuleRead], summary="List rules")
async def list_rules(
    cu: CurrentUser = Depends(require_permission("hse_admin", "view")),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(NotificationRule).where(NotificationRule.tenant_id == cu.tenant_id)
            .order_by(NotificationRule.rule_type)
        )
    ).scalars().all()
    return [NotificationRuleRead.model_validate(r) for r in rows]


@rules_router.post("", response_model=NotificationRuleRead,
                   status_code=http_status.HTTP_201_CREATED, summary="Add rule")
async def create_rule(
    payload: NotificationRuleCreate,
    cu: CurrentUser = Depends(require_permission("hse_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    row = NotificationRule(**payload.model_dump(), tenant_id=cu.tenant_id, created_by=cu.user_id)
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return NotificationRuleRead.model_validate(row)


@rules_router.patch("/{rule_id}", response_model=NotificationRuleRead, summary="Update rule")
async def update_rule(
    rule_id: uuid.UUID,
    payload: NotificationRuleUpdate,
    cu: CurrentUser = Depends(require_permission("hse_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(NotificationRule).where(NotificationRule.id == rule_id,
                                           NotificationRule.tenant_id == cu.tenant_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    await db.flush()
    await db.refresh(row)
    return NotificationRuleRead.model_validate(row)


# ── KPI definitions ──────────────────────────────────────────────────────────
@kpi_router.get("", summary="List KPI definitions")
async def list_kpis(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    cu: CurrentUser = Depends(require_permission("hse_kpi", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(KPIDefinition).where(KPIDefinition.tenant_id == cu.tenant_id)
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(KPIDefinition.display_order)
                         .offset((page - 1) * page_size).limit(page_size))
    ).scalars().all()
    return {"items": [KPIDefinitionRead.model_validate(r) for r in rows],
            "total": total, "page": page, "page_size": page_size,
            "pages": (total + page_size - 1) // page_size if total else 1}


@kpi_router.post("", response_model=KPIDefinitionRead,
                 status_code=http_status.HTTP_201_CREATED, summary="Add KPI definition")
async def create_kpi(
    payload: KPIDefinitionCreate,
    cu: CurrentUser = Depends(require_permission("hse_kpi", "admin")),
    db: AsyncSession = Depends(get_db),
):
    from app.services.hse.kpi_engine import CALCULATORS

    if payload.formula_key not in CALCULATORS:
        raise HTTPException(status_code=422,
                            detail=f"Unknown formula_key; available: {sorted(CALCULATORS)}")
    row = KPIDefinition(**payload.model_dump(), tenant_id=cu.tenant_id, created_by=cu.user_id)
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return KPIDefinitionRead.model_validate(row)


@kpi_router.patch("/{kpi_id}", response_model=KPIDefinitionRead, summary="Update KPI definition")
async def update_kpi(
    kpi_id: uuid.UUID,
    payload: KPIDefinitionUpdate,
    cu: CurrentUser = Depends(require_permission("hse_kpi", "admin")),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(KPIDefinition).where(KPIDefinition.id == kpi_id,
                                        KPIDefinition.tenant_id == cu.tenant_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="KPI definition not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    await db.flush()
    await db.refresh(row)
    return KPIDefinitionRead.model_validate(row)


# ── Risk matrix ──────────────────────────────────────────────────────────────
@matrix_router.get("", response_model=RiskMatrixRead, summary="Get the risk matrix")
async def get_matrix(
    cu: CurrentUser = Depends(require_permission("hse_risk", "view")),
    db: AsyncSession = Depends(get_db),
):
    levels = (
        await db.execute(
            select(RiskMatrixLevel).where(RiskMatrixLevel.tenant_id == cu.tenant_id)
            .order_by(RiskMatrixLevel.display_order)
        )
    ).scalars().all()
    cells = (
        await db.execute(
            select(RiskMatrixCell).where(RiskMatrixCell.tenant_id == cu.tenant_id)
        )
    ).scalars().all()
    by_pos = {(c.likelihood, c.severity): c.level_name for c in cells}
    grid = [
        [RiskMatrixCellOut(likelihood=l, severity=s, level_name=by_pos.get((l, s)))
         for s in range(1, 6)]
        for l in range(1, 6)
    ]
    return RiskMatrixRead(
        levels=[RiskMatrixLevelRead.model_validate(x) for x in levels], cells=grid
    )


@matrix_router.put("/cells", summary="Replace matrix cells")
async def replace_cells(
    payload: list[RiskMatrixCellIn],
    cu: CurrentUser = Depends(require_permission("hse_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    level_names = {
        x.name
        for x in (
            await db.execute(
                select(RiskMatrixLevel).where(RiskMatrixLevel.tenant_id == cu.tenant_id)
            )
        ).scalars()
    }
    for c in payload:
        if c.level_name not in level_names:
            raise HTTPException(status_code=422, detail=f"Unknown level '{c.level_name}'")
    existing = (
        await db.execute(select(RiskMatrixCell).where(RiskMatrixCell.tenant_id == cu.tenant_id))
    ).scalars().all()
    for e in existing:
        await db.delete(e)
    await db.flush()
    db.add_all([
        RiskMatrixCell(tenant_id=cu.tenant_id, likelihood=c.likelihood,
                       severity=c.severity, level_name=c.level_name, created_by=cu.user_id)
        for c in payload
    ])
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="update", entity_type="hse_risk_matrix", entity_id=None,
                    after_data={"cells": len(payload)})
    return {"cells": len(payload)}


@matrix_router.patch("/levels/{level_id}", response_model=RiskMatrixLevelRead,
                     summary="Update a matrix level")
async def update_level(
    level_id: uuid.UUID,
    payload: RiskMatrixLevelUpdate,
    cu: CurrentUser = Depends(require_permission("hse_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(RiskMatrixLevel).where(RiskMatrixLevel.id == level_id,
                                          RiskMatrixLevel.tenant_id == cu.tenant_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Level not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    await db.flush()
    await db.refresh(row)
    return RiskMatrixLevelRead.model_validate(row)


# ── Manhours ─────────────────────────────────────────────────────────────────
@manhours_router.get("", response_model=list[ManhoursRead], summary="List manhours entries")
async def list_manhours(
    site_id: uuid.UUID | None = Query(None),
    year: int | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_kpi", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(ManhoursEntry).where(ManhoursEntry.tenant_id == cu.tenant_id)
    if site_id:
        q = q.where(ManhoursEntry.site_id == site_id)
    if year:
        q = q.where(ManhoursEntry.period_year == year)
    rows = (
        await db.execute(q.order_by(ManhoursEntry.period_year.desc(),
                                    ManhoursEntry.period_month.desc()))
    ).scalars().all()
    return [ManhoursRead.model_validate(r) for r in rows]


@manhours_router.post("", response_model=ManhoursRead, summary="Upsert manhours entry")
async def upsert_manhours(
    payload: ManhoursUpsert,
    cu: CurrentUser = Depends(require_permission("hse_kpi", "edit")),
    db: AsyncSession = Depends(get_db),
):
    if payload.site_id:
        await ensure_tenant_owned(db, Site, payload.site_id, cu.tenant_id, "site_id")
    row = (
        await db.execute(
            select(ManhoursEntry).where(
                ManhoursEntry.tenant_id == cu.tenant_id,
                ManhoursEntry.site_id == payload.site_id,
                ManhoursEntry.period_year == payload.period_year,
                ManhoursEntry.period_month == payload.period_month,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = ManhoursEntry(**payload.model_dump(), tenant_id=cu.tenant_id,
                            source="manual", created_by=cu.user_id)
        db.add(row)
    else:
        row.employee_hours = payload.employee_hours
        row.contractor_hours = payload.contractor_hours
        row.source = "manual"
        row.updated_by = cu.user_id
    await db.flush()
    await db.refresh(row)
    return ManhoursRead.model_validate(row)


@manhours_router.post("/sync-timesheets", response_model=ManhoursRead,
                      summary="Populate a month from approved timesheets (idempotent)")
async def sync_timesheets(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    cu: CurrentUser = Depends(require_permission("hse_kpi", "edit")),
    db: AsyncSession = Depends(get_db),
):
    from datetime import date as d

    start = d(year, month, 1)
    end = d(year + 1, 1, 1) if month == 12 else d(year, month + 1, 1)
    week_hours = (
        Timesheet.hours_sun + Timesheet.hours_mon + Timesheet.hours_tue
        + Timesheet.hours_wed + Timesheet.hours_thu + Timesheet.hours_fri
        + Timesheet.hours_sat
    )
    total = (
        await db.execute(
            select(func.coalesce(func.sum(week_hours), 0)).where(
                Timesheet.tenant_id == cu.tenant_id,
                Timesheet.status == "approved",
                Timesheet.week_start_date >= start,
                Timesheet.week_start_date < end,
            )
        )
    ).scalar_one()

    row = (
        await db.execute(
            select(ManhoursEntry).where(
                ManhoursEntry.tenant_id == cu.tenant_id,
                ManhoursEntry.site_id.is_(None),
                ManhoursEntry.period_year == year,
                ManhoursEntry.period_month == month,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = ManhoursEntry(tenant_id=cu.tenant_id, site_id=None, period_year=year,
                            period_month=month, employee_hours=Decimal(total),
                            contractor_hours=Decimal("0"), source="timesheet_sync",
                            created_by=cu.user_id)
        db.add(row)
    else:
        row.employee_hours = Decimal(total)
        row.source = "timesheet_sync"
        row.updated_by = cu.user_id
    await db.flush()
    await db.refresh(row)
    return ManhoursRead.model_validate(row)


routers: list[APIRouter] = [lookups_router, rules_router, kpi_router,
                            matrix_router, manhours_router]
