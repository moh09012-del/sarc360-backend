"""
PHEHSE 360 — API conventions shared by every HSE router.

  Page[T]      — the single list envelope (matches the legacy shape)
  ListParams   — shared pagination/search dependency
  ensure_tenant_owned — 404 guard for client-supplied FK references
  Transitions  — POST /{entity}/{id}/transitions/{action} (see factory)
"""
import math
import uuid
from typing import Generic, TypeVar

from fastapi import HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int

    @classmethod
    def build(cls, items: list[T], total: int, page: int, page_size: int) -> "Page[T]":
        return cls(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            pages=math.ceil(total / page_size) if total else 1,
        )


class ListParams:
    """Common list query parameters."""

    def __init__(
        self,
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        search: str | None = Query(None, description="Free-text search"),
        status: str | None = Query(None, alias="status"),
        site_id: uuid.UUID | None = Query(None),
        sort: str | None = Query(None, description="column or -column"),
    ):
        self.page = page
        self.page_size = page_size
        self.search = search
        self.status = status
        self.site_id = site_id
        self.sort = sort

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


async def ensure_tenant_owned(
    db: AsyncSession,
    model,
    entity_id: uuid.UUID | None,
    tenant_id: uuid.UUID,
    label: str | None = None,
):
    """
    Validate a client-supplied FK belongs to the caller's tenant.
    Returns the row, or None when entity_id is None; raises 404 otherwise.
    """
    if entity_id is None:
        return None
    row = (
        await db.execute(
            select(model).where(model.id == entity_id, model.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"{label or model.__tablename__} {entity_id} not found",
        )
    return row
