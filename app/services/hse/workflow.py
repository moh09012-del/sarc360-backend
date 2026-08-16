"""
PHEHSE 360 — ONE workflow engine.

State machines for every workflow entity live here. A transition:
  1. validates the move is allowed from the current status,
  2. applies it (+ side-effect timestamps via the caller),
  3. writes an audit event,
  4. returns the notification hint the router/service can fan out.

Modules never hand-roll their own if-status checks.
"""
import uuid
from typing import Any

from fastapi import HTTPException, status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.audit import log_event

# entity_kind → {from_status: {allowed to_status, ...}}
TRANSITIONS: dict[str, dict[str, set[str]]] = {
    "permit": {
        "draft": {"submitted", "cancelled"},
        "submitted": {"approved", "rejected", "cancelled"},
        "approved": {"issued", "cancelled"},
        "issued": {"active", "cancelled"},
        "active": {"suspended", "closed"},
        "suspended": {"active", "closed", "cancelled"},
        "rejected": {"draft"},
    },
    "incident": {
        "reported": {"under_investigation", "closed"},
        "under_investigation": {"pending_approval"},
        "pending_approval": {"closed", "under_investigation"},
    },
    "action": {
        "open": {"in_progress", "cancelled"},
        "in_progress": {"completed", "open", "cancelled"},
        "completed": {"verified", "in_progress"},
        "verified": {"closed"},
    },
    "audit": {
        "planned": {"in_progress", "cancelled"},
        "in_progress": {"reporting"},
        "reporting": {"closed"},
    },
    "inspection": {
        "scheduled": {"in_progress", "cancelled"},
        "in_progress": {"completed"},
        "completed": {"closed"},
    },
    "jsa": {
        "draft": {"pending_approval", "archived"},
        "pending_approval": {"approved", "draft"},
        "approved": {"expired", "archived"},
        "expired": {"draft", "archived"},
    },
    "observation": {
        "open": {"actioned", "closed"},
        "actioned": {"closed"},
    },
    "risk": {
        "open": {"under_review", "accepted", "closed"},
        "under_review": {"open", "accepted", "closed"},
        "accepted": {"under_review", "closed"},
    },
}


def can_transition(entity_kind: str, from_status: str, to_status: str) -> bool:
    return to_status in TRANSITIONS.get(entity_kind, {}).get(from_status, set())


async def transition(
    db: AsyncSession,
    *,
    entity_kind: str,
    entity: Any,
    to_status: str,
    tenant_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    entity_type: str | None = None,
    notes: str | None = None,
) -> None:
    """Validate + apply a status transition on `entity.status`, audit-logged."""
    from_status = entity.status
    if not can_transition(entity_kind, from_status, to_status):
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail=f"Illegal {entity_kind} transition: {from_status} → {to_status}",
        )
    entity.status = to_status
    await db.flush()
    await log_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        action=f"transition:{to_status}",
        entity_type=entity_type or f"hse_{entity_kind}",
        entity_id=entity.id,
        before_data={"status": from_status},
        after_data={"status": to_status, "notes": notes} if notes else {"status": to_status},
    )
