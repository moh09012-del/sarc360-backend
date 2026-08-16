"""
SARC360 / PHEHSE 360 - Employees Router (hardened)

GET    /api/v1/employees
POST   /api/v1/employees
GET    /api/v1/employees/{id}
PATCH  /api/v1/employees/{id}
DELETE /api/v1/employees/{id}      (soft — sets status=terminated)
GET    /api/v1/employees/alerts/expiring-documents

Every endpoint requires authentication and is tenant-scoped. Creating or
updating an employee automatically syncs its HSE person projection
(ENTER ONCE → USE EVERYWHERE).
"""

import math
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.deps import AuthUser, DbSession
from app.crud.employee import employee_crud
from app.schemas.employee import (
    EmployeeCreate,
    EmployeeListResponse,
    EmployeeRead,
    EmployeeUpdate,
)
from app.services.audit import log_event
from app.services.hse.person_sync import sync_person_for_employee
from app.services.permissions import require_permission

router = APIRouter(prefix="/employees", tags=["Employees"])

_WRITE_ROLES = ("super_admin", "hr_manager", "finance_hr", "hse_manager")


# ── GET /employees ─────────────────────────────────────────────────────────────
@router.get(
    "",
    response_model=EmployeeListResponse,
    summary="List employees",
    description="Returns a paginated, tenant-scoped list of employees with optional filters.",
)
async def list_employees(
    cu: AuthUser,
    db: DbSession,
    status: str | None = Query(None, description="active | on_leave | terminated"),
    department: str | None = Query(None),
    nationality: str | None = Query(None),
    search: str | None = Query(None, description="Search by name, employee #, or iqama"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> EmployeeListResponse:
    employees, total = await employee_crud.list(
        db,
        tenant_id=cu.tenant_id,
        status=status,
        department=department,
        nationality=nationality,
        search=search,
        page=page,
        page_size=page_size,
    )
    pages = math.ceil(total / page_size) if total else 1
    return EmployeeListResponse(
        items=[EmployeeRead.model_validate(e) for e in employees],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


# ── POST /employees ────────────────────────────────────────────────────────────
@router.post(
    "",
    response_model=EmployeeRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create employee",
)
async def create_employee(
    payload: EmployeeCreate,
    cu: AuthUser,
    db: DbSession,
) -> EmployeeRead:
    cu.require_role(*_WRITE_ROLES)
    # Duplicate Iqama check
    if payload.iqama_number:
        existing = await employee_crud.get_by_iqama(db, payload.iqama_number, cu.tenant_id)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Employee with Iqama {payload.iqama_number} already exists.",
            )
    employee = await employee_crud.create(
        db, payload, tenant_id=cu.tenant_id, created_by=cu.user_id
    )
    await sync_person_for_employee(db, employee)
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="create", entity_type="employees", entity_id=employee.id,
        after_data={"employee_number": employee.employee_number},
    )
    return EmployeeRead.model_validate(employee)


# ── GET /employees/{id} ────────────────────────────────────────────────────────
@router.get(
    "/{employee_id}",
    response_model=EmployeeRead,
    summary="Get employee by ID",
)
async def get_employee(
    employee_id: uuid.UUID,
    cu: AuthUser,
    db: DbSession,
) -> EmployeeRead:
    employee = await employee_crud.get(db, employee_id, cu.tenant_id)
    if not employee:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Employee {employee_id} not found.",
        )
    return EmployeeRead.model_validate(employee)


# ── PATCH /employees/{id} ──────────────────────────────────────────────────────
@router.patch(
    "/{employee_id}",
    response_model=EmployeeRead,
    summary="Update employee",
)
async def update_employee(
    employee_id: uuid.UUID,
    payload: EmployeeUpdate,
    cu: AuthUser,
    db: DbSession,
) -> EmployeeRead:
    cu.require_role(*_WRITE_ROLES)
    employee = await employee_crud.get(db, employee_id, cu.tenant_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found.")

    # Duplicate Iqama check if changing iqama
    if payload.iqama_number and payload.iqama_number != employee.iqama_number:
        existing = await employee_crud.get_by_iqama(db, payload.iqama_number, cu.tenant_id)
        if existing:
            raise HTTPException(
                status_code=409,
                detail=f"Iqama {payload.iqama_number} already assigned to another employee.",
            )

    updated = await employee_crud.update(db, employee, payload, updated_by=cu.user_id)
    await sync_person_for_employee(db, updated)
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="update", entity_type="employees", entity_id=updated.id,
        after_data=payload.model_dump(exclude_unset=True, mode="json"),
    )
    return EmployeeRead.model_validate(updated)


# ── DELETE /employees/{id} (soft) ─────────────────────────────────────────────
@router.delete(
    "/{employee_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Terminate employee (soft delete)",
)
async def terminate_employee(
    employee_id: uuid.UUID,
    cu: AuthUser,
    db: DbSession,
    termination_date: date = Query(default=None),
    reason: str | None = Query(None),
) -> None:
    cu.require_role(*_WRITE_ROLES)
    employee = await employee_crud.get(db, employee_id, cu.tenant_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found.")
    if employee.status == "terminated":
        raise HTTPException(status_code=409, detail="Employee is already terminated.")

    t_date = termination_date or date.today()
    await employee_crud.terminate(db, employee, t_date, reason)
    await sync_person_for_employee(db, employee)
    await log_event(
        db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
        action="delete", entity_type="employees", entity_id=employee.id,
        after_data={"status": "terminated", "reason": reason},
    )


# ── GET /employees/alerts/expiring-documents ──────────────────────────────────
@router.get(
    "/alerts/expiring-documents",
    response_model=list[EmployeeRead],
    summary="Employees with Iqama expiring soon",
    description="Returns active employees whose Iqama expires within `days` days (default 60).",
)
async def expiring_documents_alert(
    cu: AuthUser,
    db: DbSession,
    days: int = Query(60, ge=1, le=365, description="Look-ahead window in days"),
) -> list[EmployeeRead]:
    employees = await employee_crud.list_expiring_iqama(db, cu.tenant_id, within_days=days)
    return [EmployeeRead.model_validate(e) for e in employees]
