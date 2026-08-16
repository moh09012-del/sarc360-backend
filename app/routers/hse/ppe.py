"""
PHEHSE 360 — PPE router: catalogue/requirements (factory) + stock-aware
issue/return lifecycle. Issues are never deleted — status tells the story.
"""
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse.master import Activity
from app.models.hse.person import Person
from app.models.hse.ppe import PPEIssue, PPEItem, PPERequirement
from app.routers.hse.factory import build_crud_router
from app.routers.hse.training import add_months
from app.schemas.hse.ppe import (
    PPEIssueCreate, PPEIssueRead,
    PPEItemCreate, PPEItemRead, PPEItemUpdate,
    PPERequirementCreate, PPERequirementRead, PPERequirementUpdate,
)
from app.services.audit import log_event
from app.services.permissions import require_permission

items_router = build_crud_router(
    model=PPEItem, prefix="/hse/ppe-items", tag="HSE · PPE Items", module="hse_ppe",
    schema_create=PPEItemCreate, schema_update=PPEItemUpdate, schema_read=PPEItemRead,
    entity_type="hse_ppe_item", search_fields=["code", "name", "category"],
    default_sort="code",
)

requirements_router = build_crud_router(
    model=PPERequirement, prefix="/hse/ppe-requirements", tag="HSE · PPE Requirements",
    module="hse_ppe",
    schema_create=PPERequirementCreate, schema_update=PPERequirementUpdate,
    schema_read=PPERequirementRead,
    entity_type="hse_ppe_requirement",
    fk_checks={"ppe_item_id": PPEItem, "activity_id": Activity},
)


# ── Issues ───────────────────────────────────────────────────────────────────
issues_router = APIRouter(prefix="/hse/ppe-issues", tags=["HSE · PPE Issues"])


@issues_router.get("", response_model=Page[PPEIssueRead], summary="List PPE issues")
async def list_issues(
    params: ListParams = Depends(),
    person_id: uuid.UUID | None = Query(None),
    ppe_item_id: uuid.UUID | None = Query(None),
    due_for_replacement: bool = Query(False, description="replacement_due within 30 days"),
    cu: CurrentUser = Depends(require_permission("hse_ppe", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(PPEIssue).where(PPEIssue.tenant_id == cu.tenant_id)
    if person_id:
        q = q.where(PPEIssue.person_id == person_id)
    if ppe_item_id:
        q = q.where(PPEIssue.ppe_item_id == ppe_item_id)
    if params.status:
        q = q.where(PPEIssue.status == params.status)
    if due_for_replacement:
        q = q.where(PPEIssue.replacement_due.is_not(None),
                    PPEIssue.replacement_due <= date.today() + timedelta(days=30))

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(PPEIssue.issue_date.desc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([PPEIssueRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@issues_router.post("", response_model=PPEIssueRead, status_code=http_status.HTTP_201_CREATED,
                    summary="Issue PPE to a person")
async def create_issue(
    payload: PPEIssueCreate,
    cu: CurrentUser = Depends(require_permission("hse_ppe", "create")),
    db: AsyncSession = Depends(get_db),
):
    item = await ensure_tenant_owned(db, PPEItem, payload.ppe_item_id, cu.tenant_id, "ppe_item")
    await ensure_tenant_owned(db, Person, payload.person_id, cu.tenant_id, "person")

    issue_date = payload.issue_date or date.today()
    issue = PPEIssue(
        tenant_id=cu.tenant_id,
        ppe_item_id=payload.ppe_item_id,
        person_id=payload.person_id,
        issue_date=issue_date,
        quantity=payload.quantity,
        replacement_due=add_months(issue_date, item.lifespan_months)
        if item.lifespan_months else None,
        condition=payload.condition,
        notes=payload.notes,
    )
    item.stock_quantity = max(0, item.stock_quantity - payload.quantity)
    db.add(issue)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_ppe_issue", entity_id=issue.id,
                    after_data={"ppe_item": item.code, "person_id": str(payload.person_id),
                                "quantity": str(payload.quantity),
                                "stock_after": str(item.stock_quantity)})
    await db.refresh(issue)
    return PPEIssueRead.model_validate(issue)


@issues_router.post("/{issue_id}/return", response_model=PPEIssueRead, summary="Return issued PPE")
async def return_issue(
    issue_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_ppe", "edit")),
    db: AsyncSession = Depends(get_db),
):
    issue = (
        await db.execute(
            select(PPEIssue).where(PPEIssue.id == issue_id, PPEIssue.tenant_id == cu.tenant_id)
        )
    ).scalar_one_or_none()
    if issue is None:
        raise HTTPException(status_code=404, detail=f"PPE issue {issue_id} not found")
    if issue.status != "issued":
        raise HTTPException(status_code=409, detail=f"Cannot return from status {issue.status}")

    item = (
        await db.execute(select(PPEItem).where(PPEItem.id == issue.ppe_item_id))
    ).scalar_one()
    issue.returned_date = date.today()
    issue.status = "returned"
    item.stock_quantity += issue.quantity
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="return", entity_type="hse_ppe_issue", entity_id=issue.id,
                    after_data={"ppe_item": item.code, "quantity": str(issue.quantity),
                                "stock_after": str(item.stock_quantity)})
    await db.refresh(issue)
    return PPEIssueRead.model_validate(issue)


routers: list[APIRouter] = [items_router, requirements_router, issues_router]
