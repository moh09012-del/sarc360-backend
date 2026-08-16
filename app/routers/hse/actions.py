"""
PHEHSE 360 — central CAPA engine router: actions + findings.

Every action is created through app.services.hse.action_engine.create_action,
whatever its origin. Lifecycle: open → in_progress → completed → verified
→ closed (cancel from open/in_progress).

Gates enforced server-side:
  complete — completion_notes required
  verify   — hse_actions.approve, verifier ≠ owner (SoD), server-stamped
  close    — hse_actions.close
Findings (FND-) classify inspection/audit issues before they become actions;
a finding closes only when every linked action is finished, and nc_major
additionally requires an effectiveness verification note.
"""
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse import Finding, HSEAction, Location, Person, Site
from app.schemas.hse.action import (
    ActionCreate, ActionRead, ActionTransitionBody, ActionUpdate,
    FindingActionCreate, FindingCreate, FindingRead, FindingTransitionBody,
)
from app.services.audit import log_event
from app.services.hse.action_engine import create_action, is_overdue, validate_source
from app.services.hse.numbering import next_number
from app.services.hse.workflow import transition as wf_transition
from app.services.permissions import check_permission, require_permission

FINISHED_ACTION_STATUSES = ("verified", "closed", "cancelled")

actions_router = APIRouter(prefix="/hse/actions", tags=["HSE · Actions"])
findings_router = APIRouter(prefix="/hse/findings", tags=["HSE · Findings"])


async def _ensure_live(db: AsyncSession, model, entity_id, tenant_id, label: str):
    row = await ensure_tenant_owned(db, model, entity_id, tenant_id, label)
    if row is not None and getattr(row, "is_deleted", False):
        raise HTTPException(status_code=404, detail=f"{label} {entity_id} not found")
    return row


async def _get_action(db: AsyncSession, action_id: uuid.UUID, tenant_id: uuid.UUID) -> HSEAction:
    row = (
        await db.execute(
            select(HSEAction).where(
                HSEAction.id == action_id,
                HSEAction.tenant_id == tenant_id,
                HSEAction.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Action {action_id} not found")
    return row


def _action_read(row: HSEAction, today: date | None = None) -> ActionRead:
    out = ActionRead.model_validate(row)
    out.is_overdue = is_overdue(row, today)
    return out


def _apply_action_filters(
    q: Select,
    params: ListParams,
    *,
    source_type: str | None,
    source_id: uuid.UUID | None,
    owner_user_id: uuid.UUID | None,
    priority: str | None,
    overdue: bool,
    due_within_days: int | None,
    today: date,
) -> Select:
    if params.status:
        q = q.where(HSEAction.status == params.status)
    if params.site_id:
        q = q.where(HSEAction.site_id == params.site_id)
    if source_type:
        q = q.where(HSEAction.source_type == source_type)
    if source_id:
        q = q.where(HSEAction.source_id == source_id)
    if owner_user_id:
        q = q.where(HSEAction.owner_user_id == owner_user_id)
    if priority:
        q = q.where(HSEAction.priority == priority)
    if overdue:
        q = q.where(HSEAction.due_date < today,
                    HSEAction.status.in_(["open", "in_progress"]))
    if due_within_days is not None:
        q = q.where(HSEAction.due_date <= today + timedelta(days=due_within_days),
                    HSEAction.status.in_(["open", "in_progress"]))
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(HSEAction.title.ilike(like), HSEAction.action_number.ilike(like)))
    return q


async def _paged_actions(db: AsyncSession, q: Select, params: ListParams, today: date) -> Page[ActionRead]:
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(HSEAction.created_at.desc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([_action_read(r, today) for r in rows],
                      total, params.page, params.page_size)


# ── Actions ──────────────────────────────────────────────────────────────────
@actions_router.get("", response_model=Page[ActionRead], summary="List actions")
async def list_actions(
    params: ListParams = Depends(),
    source_type: str | None = Query(None),
    source_id: uuid.UUID | None = Query(None),
    owner_user_id: uuid.UUID | None = Query(None),
    priority: Literal["low", "medium", "high", "critical"] | None = Query(None),
    overdue: bool = Query(False, description="due_date past and still open/in_progress"),
    due_within_days: int | None = Query(None, ge=0, description="pending and due within N days"),
    cu: CurrentUser = Depends(require_permission("hse_actions", "view")),
    db: AsyncSession = Depends(get_db),
):
    today = datetime.now(tz=timezone.utc).date()
    q = select(HSEAction).where(HSEAction.tenant_id == cu.tenant_id,
                                HSEAction.is_deleted.is_(False))
    q = _apply_action_filters(q, params, source_type=source_type, source_id=source_id,
                              owner_user_id=owner_user_id, priority=priority,
                              overdue=overdue, due_within_days=due_within_days, today=today)
    return await _paged_actions(db, q, params, today)


@actions_router.get("/my", response_model=Page[ActionRead], summary="My actions")
async def list_my_actions(
    params: ListParams = Depends(),
    source_type: str | None = Query(None),
    source_id: uuid.UUID | None = Query(None),
    priority: Literal["low", "medium", "high", "critical"] | None = Query(None),
    overdue: bool = Query(False),
    due_within_days: int | None = Query(None, ge=0),
    cu: CurrentUser = Depends(require_permission("hse_actions", "view")),
    db: AsyncSession = Depends(get_db),
):
    today = datetime.now(tz=timezone.utc).date()
    q = select(HSEAction).where(HSEAction.tenant_id == cu.tenant_id,
                                HSEAction.is_deleted.is_(False),
                                HSEAction.owner_user_id == cu.user_id)
    q = _apply_action_filters(q, params, source_type=source_type, source_id=source_id,
                              owner_user_id=None, priority=priority,
                              overdue=overdue, due_within_days=due_within_days, today=today)
    return await _paged_actions(db, q, params, today)


@actions_router.post("", response_model=ActionRead, status_code=http_status.HTTP_201_CREATED,
                     summary="Create action")
async def create_action_endpoint(
    payload: ActionCreate,
    cu: CurrentUser = Depends(require_permission("hse_actions", "create")),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_live(db, Person, payload.owner_person_id, cu.tenant_id, "owner_person_id")
    await _ensure_live(db, Site, payload.site_id, cu.tenant_id, "site_id")
    action = await create_action(
        db,
        tenant_id=cu.tenant_id,
        actor_user_id=cu.user_id,
        title=payload.title,
        due_date=payload.due_date,
        source_type=payload.source_type,
        source_id=payload.source_id,
        finding_id=payload.finding_id,
        description=payload.description,
        action_type=payload.action_type,
        priority=payload.priority,
        owner_user_id=payload.owner_user_id,
        owner_person_id=payload.owner_person_id,
        site_id=payload.site_id,
    )
    await db.refresh(action)
    return _action_read(action)


@actions_router.get("/{action_id}", response_model=ActionRead, summary="Get action")
async def get_action(
    action_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_actions", "view")),
    db: AsyncSession = Depends(get_db),
):
    return _action_read(await _get_action(db, action_id, cu.tenant_id))


@actions_router.patch("/{action_id}", response_model=ActionRead, summary="Update action")
async def update_action(
    action_id: uuid.UUID,
    payload: ActionUpdate,
    cu: CurrentUser = Depends(require_permission("hse_actions", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_action(db, action_id, cu.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("owner_person_id") is not None:
        await _ensure_live(db, Person, data["owner_person_id"], cu.tenant_id, "owner_person_id")
    before = {k: str(getattr(row, k)) for k in data}
    for k, v in data.items():
        setattr(row, k, v)
    row.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="update", entity_type="hse_actions", entity_id=row.id,
                    before_data=before, after_data={k: str(v) for k, v in data.items()})
    await db.refresh(row)
    return _action_read(row)


@actions_router.post("/{action_id}/transitions/{action}", summary="Action lifecycle transition")
async def action_transition(
    action_id: uuid.UUID,
    action: str,
    payload: ActionTransitionBody,
    cu: CurrentUser = Depends(require_permission("hse_actions", "edit")),
    db: AsyncSession = Depends(get_db),
):
    row = await _get_action(db, action_id, cu.tenant_id)
    now = datetime.now(tz=timezone.utc)

    if action == "start":
        await wf_transition(db, entity_kind="action", entity=row, to_status="in_progress",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_actions")

    elif action == "complete":
        if not payload.completion_notes:
            raise HTTPException(status_code=422, detail="completion_notes is required")
        row.completed_at = now
        row.completion_notes = payload.completion_notes
        await wf_transition(db, entity_kind="action", entity=row, to_status="completed",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_actions")

    elif action == "verify":
        allowed = await check_permission(cu, "hse_actions", "approve", db)
        if not allowed:
            raise HTTPException(status_code=403, detail="Permission denied: hse_actions.approve")
        if row.owner_user_id == cu.user_id:
            raise HTTPException(status_code=403, detail="Owner cannot verify own action")
        row.verified_by = cu.user_id  # server-stamped
        row.verified_at = now
        row.verification_notes = payload.verification_notes
        await wf_transition(db, entity_kind="action", entity=row, to_status="verified",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_actions", notes=payload.verification_notes)

    elif action == "close":
        allowed = await check_permission(cu, "hse_actions", "close", db)
        if not allowed:
            raise HTTPException(status_code=403, detail="Permission denied: hse_actions.close")
        row.closed_at = now
        await wf_transition(db, entity_kind="action", entity=row, to_status="closed",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_actions", notes=payload.notes)

    elif action == "cancel":
        allowed = await check_permission(cu, "hse_actions", "close", db)
        if not allowed:
            raise HTTPException(status_code=403, detail="Permission denied: hse_actions.close")
        await wf_transition(db, entity_kind="action", entity=row, to_status="cancelled",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_actions", notes=payload.reason)

    else:
        raise HTTPException(status_code=404, detail=f"Unknown transition '{action}'")

    await db.refresh(row)
    return {"status": row.status, "action_number": row.action_number}


# ── Findings ─────────────────────────────────────────────────────────────────
async def _get_finding(db: AsyncSession, finding_id: uuid.UUID, tenant_id: uuid.UUID) -> Finding:
    row = (
        await db.execute(
            select(Finding).where(
                Finding.id == finding_id,
                Finding.tenant_id == tenant_id,
                Finding.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Finding {finding_id} not found")
    return row


@findings_router.get("", response_model=Page[FindingRead], summary="List findings")
async def list_findings(
    params: ListParams = Depends(),
    source_type: Literal["inspection", "audit"] | None = Query(None),
    source_id: uuid.UUID | None = Query(None),
    classification: Literal["nc_major", "nc_minor", "observation", "ofi"] | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_actions", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(Finding).where(Finding.tenant_id == cu.tenant_id, Finding.is_deleted.is_(False))
    if params.status:
        q = q.where(Finding.status == params.status)
    if params.site_id:
        q = q.where(Finding.site_id == params.site_id)
    if source_type:
        q = q.where(Finding.source_type == source_type)
    if source_id:
        q = q.where(Finding.source_id == source_id)
    if classification:
        q = q.where(Finding.classification == classification)
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(Finding.finding_number.ilike(like), Finding.description.ilike(like)))

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(Finding.created_at.desc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([FindingRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@findings_router.post("", response_model=FindingRead, status_code=http_status.HTTP_201_CREATED,
                      summary="Record finding")
async def create_finding(
    payload: FindingCreate,
    cu: CurrentUser = Depends(require_permission("hse_actions", "create")),
    db: AsyncSession = Depends(get_db),
):
    await validate_source(db, cu.tenant_id, payload.source_type, payload.source_id)
    await _ensure_live(db, Site, payload.site_id, cu.tenant_id, "site_id")
    await _ensure_live(db, Location, payload.location_id, cu.tenant_id, "location_id")

    row = Finding(
        **payload.model_dump(exclude_unset=True),
        tenant_id=cu.tenant_id,
        finding_number=await next_number(db, cu.tenant_id, "FND"),
        created_by=cu.user_id,
    )
    db.add(row)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_finding", entity_id=row.id,
                    after_data={"finding_number": row.finding_number,
                                "source_type": payload.source_type,
                                "source_id": str(payload.source_id),
                                "classification": payload.classification})
    await db.refresh(row)
    return FindingRead.model_validate(row)


@findings_router.get("/{finding_id}", response_model=FindingRead, summary="Get finding")
async def get_finding(
    finding_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_actions", "view")),
    db: AsyncSession = Depends(get_db),
):
    return FindingRead.model_validate(await _get_finding(db, finding_id, cu.tenant_id))


@findings_router.post("/{finding_id}/actions", response_model=ActionRead,
                      status_code=http_status.HTTP_201_CREATED,
                      summary="Raise action from finding")
async def create_finding_action(
    finding_id: uuid.UUID,
    payload: FindingActionCreate,
    cu: CurrentUser = Depends(require_permission("hse_actions", "create")),
    db: AsyncSession = Depends(get_db),
):
    finding = await _get_finding(db, finding_id, cu.tenant_id)
    await _ensure_live(db, Person, payload.owner_person_id, cu.tenant_id, "owner_person_id")
    await _ensure_live(db, Site, payload.site_id, cu.tenant_id, "site_id")
    action = await create_action(
        db,
        tenant_id=cu.tenant_id,
        actor_user_id=cu.user_id,
        title=payload.title,
        due_date=payload.due_date,
        source_type=finding.source_type,
        source_id=finding.source_id,
        finding_id=finding.id,
        description=payload.description,
        action_type=payload.action_type,
        priority=payload.priority,
        owner_user_id=payload.owner_user_id,
        owner_person_id=payload.owner_person_id,
        site_id=payload.site_id,
    )
    await db.refresh(action)
    return _action_read(action)


@findings_router.post("/{finding_id}/transitions/{action}", summary="Finding lifecycle transition")
async def finding_transition(
    finding_id: uuid.UUID,
    action: str,
    payload: FindingTransitionBody,
    cu: CurrentUser = Depends(require_permission("hse_actions", "edit")),
    db: AsyncSession = Depends(get_db),
):
    finding = await _get_finding(db, finding_id, cu.tenant_id)

    if action != "close":
        raise HTTPException(status_code=404, detail=f"Unknown transition '{action}'")
    if finding.status == "closed":
        raise HTTPException(status_code=409, detail="Finding is already closed")

    allowed = await check_permission(cu, "hse_actions", "close", db)
    if not allowed:
        raise HTTPException(status_code=403, detail="Permission denied: hse_actions.close")

    open_actions = (
        await db.execute(
            select(HSEAction.action_number).where(
                HSEAction.tenant_id == cu.tenant_id,
                HSEAction.finding_id == finding.id,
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
    if finding.classification == "nc_major" and not payload.verification_notes:
        raise HTTPException(
            status_code=422,
            detail="nc_major findings require an effectiveness verification note "
                   "(verification_notes)",
        )

    # Findings are not a workflow-engine kind; the only move is → closed.
    from_status = finding.status
    finding.status = "closed"
    finding.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="transition:closed", entity_type="hse_finding",
                    entity_id=finding.id, before_data={"status": from_status},
                    after_data={"status": "closed",
                                "verification_notes": payload.verification_notes,
                                "notes": payload.notes})
    await db.refresh(finding)
    return {"status": finding.status, "finding_number": finding.finding_number}


routers: list[APIRouter] = [actions_router, findings_router]
