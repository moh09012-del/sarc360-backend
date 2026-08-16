"""
PHEHSE 360 — CRUD router factory.

Generates the standard list/create/get/patch/delete endpoints for a
tenant-scoped model with RBAC (permission_templates via require_permission),
audit logging, optional auto-numbering and soft delete.

Hand-written routers (permits, incidents, actions, inspections, risks/JSA,
training records) build on the same conventions but add domain endpoints —
they must NOT reimplement the basics differently.

NOTE: no `from __future__ import annotations` here — FastAPI must see real
classes in the generated signatures.
"""
import uuid
from typing import Any, Callable, Type

from fastapi import APIRouter, Depends, HTTPException, status as http_status
from pydantic import BaseModel
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser, get_current_user
from app.services.audit import log_event
from app.services.hse.numbering import next_number
from app.services.permissions import require_permission


def build_crud_router(
    *,
    model: Type[Any],
    prefix: str,
    tag: str,
    module: str,
    schema_create: Type[BaseModel],
    schema_update: Type[BaseModel],
    schema_read: Type[BaseModel],
    entity_type: str,
    search_fields: list[str] | None = None,
    filter_fields: list[str] | None = None,
    number_field: str | None = None,
    number_prefix: str | None = None,
    fk_checks: dict[str, Type[Any]] | None = None,
    soft_delete: bool = True,
    default_sort: str | None = None,
    extra_list_filters: Callable[[Select, ListParams], Select] | None = None,
) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=[tag])
    has_deleted = hasattr(model, "is_deleted")
    fk_checks = fk_checks or {}
    filter_fields = filter_fields or []
    search_fields = search_fields or []

    def _base_query(tenant_id: uuid.UUID) -> Select:
        q = select(model).where(model.tenant_id == tenant_id)
        if has_deleted:
            q = q.where(model.is_deleted.is_(False))
        return q

    async def _get_or_404(db: AsyncSession, entity_id: uuid.UUID, tenant_id: uuid.UUID):
        q = _base_query(tenant_id).where(model.id == entity_id)
        row = (await db.execute(q)).scalar_one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail=f"{entity_type} {entity_id} not found")
        return row

    async def _validate_fks(db: AsyncSession, data: dict, tenant_id: uuid.UUID) -> None:
        for field, fk_model in fk_checks.items():
            if data.get(field) is not None:
                await ensure_tenant_owned(db, fk_model, data[field], tenant_id, label=field)

    # ── LIST ────────────────────────────────────────────────────────────────
    @router.get("", response_model=Page[schema_read], summary=f"List {tag}")
    async def list_items(
        params: ListParams = Depends(),
        cu: CurrentUser = Depends(require_permission(module, "view")),
        db: AsyncSession = Depends(get_db),
        # dynamic equality filters arrive as query params handled below
    ):
        q = _base_query(cu.tenant_id)
        if params.status and hasattr(model, "status"):
            q = q.where(model.status == params.status)
        if params.site_id and hasattr(model, "site_id"):
            q = q.where(model.site_id == params.site_id)
        if params.search and search_fields:
            like = f"%{params.search}%"
            q = q.where(or_(*[getattr(model, f).ilike(like) for f in search_fields]))
        if extra_list_filters is not None:
            q = extra_list_filters(q, params)

        total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()

        sort = params.sort or default_sort
        if sort:
            desc = sort.startswith("-")
            col_name = sort.lstrip("-")
            col = getattr(model, col_name, None)
            if col is not None:
                q = q.order_by(col.desc() if desc else col.asc())
        else:
            q = q.order_by(model.created_at.desc())

        rows = (await db.execute(q.offset(params.offset).limit(params.page_size))).scalars().all()
        return Page.build(
            [schema_read.model_validate(r) for r in rows], total, params.page, params.page_size
        )

    # ── CREATE ──────────────────────────────────────────────────────────────
    @router.post(
        "", response_model=schema_read, status_code=http_status.HTTP_201_CREATED,
        summary=f"Create {entity_type}",
    )
    async def create_item(
        payload: schema_create,  # type: ignore[valid-type]
        cu: CurrentUser = Depends(require_permission(module, "create")),
        db: AsyncSession = Depends(get_db),
    ):
        data = payload.model_dump(exclude_unset=True)
        await _validate_fks(db, data, cu.tenant_id)
        if number_field and number_prefix:
            data[number_field] = await next_number(db, cu.tenant_id, number_prefix)
        row = model(**data, tenant_id=cu.tenant_id, created_by=cu.user_id)
        db.add(row)
        await db.flush()
        await log_event(
            db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
            action="create", entity_type=entity_type, entity_id=row.id,
            after_data={k: str(v) for k, v in data.items() if v is not None},
        )
        await db.refresh(row)
        return schema_read.model_validate(row)

    # ── GET ONE ─────────────────────────────────────────────────────────────
    @router.get("/{entity_id}", response_model=schema_read, summary=f"Get {entity_type}")
    async def get_item(
        entity_id: uuid.UUID,
        cu: CurrentUser = Depends(require_permission(module, "view")),
        db: AsyncSession = Depends(get_db),
    ):
        row = await _get_or_404(db, entity_id, cu.tenant_id)
        return schema_read.model_validate(row)

    # ── PATCH ───────────────────────────────────────────────────────────────
    @router.patch("/{entity_id}", response_model=schema_read, summary=f"Update {entity_type}")
    async def update_item(
        entity_id: uuid.UUID,
        payload: schema_update,  # type: ignore[valid-type]
        cu: CurrentUser = Depends(require_permission(module, "edit")),
        db: AsyncSession = Depends(get_db),
    ):
        row = await _get_or_404(db, entity_id, cu.tenant_id)
        data = payload.model_dump(exclude_unset=True)
        await _validate_fks(db, data, cu.tenant_id)
        before = {k: str(getattr(row, k)) for k in data if hasattr(row, k)}
        for k, v in data.items():
            setattr(row, k, v)
        if hasattr(row, "updated_by"):
            row.updated_by = cu.user_id
        await db.flush()
        await log_event(
            db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
            action="update", entity_type=entity_type, entity_id=row.id,
            before_data=before,
            after_data={k: str(v) for k, v in data.items()},
        )
        await db.refresh(row)
        return schema_read.model_validate(row)

    # ── DELETE (soft) ───────────────────────────────────────────────────────
    if soft_delete and has_deleted:

        @router.delete(
            "/{entity_id}", status_code=http_status.HTTP_204_NO_CONTENT,
            summary=f"Delete {entity_type} (soft)",
        )
        async def delete_item(
            entity_id: uuid.UUID,
            cu: CurrentUser = Depends(require_permission(module, "delete")),
            db: AsyncSession = Depends(get_db),
        ):
            row = await _get_or_404(db, entity_id, cu.tenant_id)
            row.is_deleted = True
            if hasattr(row, "updated_by"):
                row.updated_by = cu.user_id
            await db.flush()
            await log_event(
                db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                action="delete", entity_type=entity_type, entity_id=row.id,
            )

    return router
