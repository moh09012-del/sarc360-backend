"""
PHEHSE 360 — notifications: user inbox + admin sweep trigger.
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import AuthUser, CurrentUser, get_current_user
from app.models.hse.platform import HSENotification
from app.schemas.hse.platform import NotificationRead
from app.services.hse.notification_engine import run_sweep
from app.services.permissions import require_permission

router = APIRouter(prefix="/hse/notifications", tags=["HSE · Notifications"])


@router.get("", response_model=list[NotificationRead], summary="My notifications")
async def list_notifications(
    is_read: bool | None = Query(None),
    cu: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = select(HSENotification).where(
        HSENotification.tenant_id == cu.tenant_id,
        HSENotification.user_id == cu.user_id,
    )
    if is_read is not None:
        q = q.where(HSENotification.is_read.is_(is_read))
    rows = (
        await db.execute(q.order_by(HSENotification.created_at.desc()).limit(100))
    ).scalars().all()
    return [NotificationRead.model_validate(r) for r in rows]


@router.get("/unread-count", summary="Unread count")
async def unread_count(
    cu: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    count = (
        await db.execute(
            select(func.count(HSENotification.id)).where(
                HSENotification.tenant_id == cu.tenant_id,
                HSENotification.user_id == cu.user_id,
                HSENotification.is_read.is_(False),
            )
        )
    ).scalar_one()
    return {"count": count}


@router.post("/{notification_id}/read", summary="Mark one as read")
async def mark_read(
    notification_id: uuid.UUID,
    cu: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(HSENotification).where(
                HSENotification.id == notification_id,
                HSENotification.tenant_id == cu.tenant_id,
                HSENotification.user_id == cu.user_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    row.is_read = True
    row.read_at = datetime.now(tz=timezone.utc)
    await db.flush()
    return {"ok": True}


@router.post("/read-all", summary="Mark all as read")
async def mark_all_read(
    cu: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        update(HSENotification)
        .where(HSENotification.tenant_id == cu.tenant_id,
               HSENotification.user_id == cu.user_id,
               HSENotification.is_read.is_(False))
        .values(is_read=True, read_at=datetime.now(tz=timezone.utc))
    )
    return {"ok": True}


@router.post("/sweep", summary="Run the notification rule sweep now (admin)")
async def trigger_sweep(
    cu: CurrentUser = Depends(require_permission("hse_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    counts = await run_sweep(db, cu.tenant_id)
    return {"fired": counts}


routers: list[APIRouter] = [router]
