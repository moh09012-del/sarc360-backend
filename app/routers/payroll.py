"""
SARC360 ERP - Payroll Router
GET    /api/v1/payroll
POST   /api/v1/payroll
GET    /api/v1/payroll/{id}
PATCH  /api/v1/payroll/{id}
POST   /api/v1/payroll/{id}/approve
POST   /api/v1/payroll/{id}/mark-paid
GET    /api/v1/payroll/wps-export
"""

import math
import uuid
from datetime import date

from fastapi import APIRouter, HTTPException, Query, status

from app.core.deps import AuthUser, DbSession
from app.crud.payroll import payroll_crud
from app.schemas.payroll import (
    PayrollApprove,
    PayrollCreate,
    PayrollListResponse,
    PayrollMarkPaid,
    PayrollRead,
    PayrollUpdate,
)
from app.services.audit import log_event

router = APIRouter(prefix="/payroll", tags=["Payroll"])

PAYROLL_WRITE_ROLES = ("super_admin", "finance_hr", "hr_manager")


@router.get("", response_model=PayrollListResponse, summary="List payroll runs")
async def list_payroll(
    cu: AuthUser,
    db: DbSession,
    employee_id: uuid.UUID | None = Query(None),
    status: str | None = Query(None, description="draft | approved | paid"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PayrollListResponse:
    items, total = await payroll_crud.list(
        db, tenant_id=cu.tenant_id, employee_id=employee_id, status=status,
        page=page, page_size=page_size,
    )
    pages = math.ceil(total / page_size) if total else 1
    return PayrollListResponse(
        items=[PayrollRead.model_validate(r) for r in items],
        total=total, page=page, page_size=page_size, pages=pages,
    )


@router.post("", response_model=PayrollRead, status_code=status.HTTP_201_CREATED, summary="Create payroll run")
async def create_payroll(
    payload: PayrollCreate,
    cu: AuthUser,
    db: DbSession,
) -> PayrollRead:
    cu.require_role(*PAYROLL_WRITE_ROLES)
    run = await payroll_crud.create(db, payload, tenant_id=cu.tenant_id, created_by=cu.user_id)
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="payroll_runs", entity_id=run.id,
                    after_data=payload.model_dump(mode="json"))
    return PayrollRead.model_validate(run)


@router.get("/wps-export", summary="Export approved payroll as WPS file")
async def wps_export(
    cu: AuthUser,
    db: DbSession,
    pay_period_start: date = Query(..., description="Start date of pay period e.g. 2026-03-01"),
) -> list[dict]:
    cu.require_role(*PAYROLL_WRITE_ROLES)
    return await payroll_crud.wps_export(db, str(pay_period_start), cu.tenant_id)


@router.get("/{run_id}", response_model=PayrollRead, summary="Get payroll run by ID")
async def get_payroll(
    run_id: uuid.UUID,
    cu: AuthUser,
    db: DbSession,
) -> PayrollRead:
    run = await payroll_crud.get(db, run_id, cu.tenant_id)
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found.")
    return PayrollRead.model_validate(run)


@router.patch("/{run_id}", response_model=PayrollRead, summary="Update payroll run (draft only)")
async def update_payroll(
    run_id: uuid.UUID,
    payload: PayrollUpdate,
    cu: AuthUser,
    db: DbSession,
) -> PayrollRead:
    cu.require_role(*PAYROLL_WRITE_ROLES)
    run = await payroll_crud.get(db, run_id, cu.tenant_id)
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found.")
    if run.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft payroll runs can be edited.")
    updated = await payroll_crud.update(db, run, payload)
    return PayrollRead.model_validate(updated)


@router.post("/{run_id}/approve", response_model=PayrollRead, summary="Approve payroll run")
async def approve_payroll(
    run_id: uuid.UUID,
    payload: PayrollApprove,
    cu: AuthUser,
    db: DbSession,
) -> PayrollRead:
    cu.require_role(*PAYROLL_WRITE_ROLES)
    run = await payroll_crud.get(db, run_id, cu.tenant_id)
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found.")
    if run.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft payroll runs can be approved.")
    updated = await payroll_crud.approve(db, run, cu.user_id)
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="approve", entity_type="payroll_runs", entity_id=run.id)
    return PayrollRead.model_validate(updated)


@router.post("/{run_id}/mark-paid", response_model=PayrollRead, summary="Mark payroll as paid (WPS)")
async def mark_payroll_paid(
    run_id: uuid.UUID,
    payload: PayrollMarkPaid,
    cu: AuthUser,
    db: DbSession,
) -> PayrollRead:
    cu.require_role(*PAYROLL_WRITE_ROLES)
    run = await payroll_crud.get(db, run_id, cu.tenant_id)
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found.")
    if run.status != "approved":
        raise HTTPException(status_code=409, detail="Only approved payroll runs can be marked as paid.")
    updated = await payroll_crud.mark_paid(
        db, run, payload.payment_date, payload.bank_transfer_ref, payload.wps_file_ref
    )
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="mark_paid", entity_type="payroll_runs", entity_id=run.id,
                    after_data={"payment_date": str(payload.payment_date),
                                "bank_transfer_ref": payload.bank_transfer_ref,
                                "wps_file_ref": payload.wps_file_ref})
    return PayrollRead.model_validate(updated)
