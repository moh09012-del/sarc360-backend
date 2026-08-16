"""
PHEHSE 360 — shared model mixins for the HSE domain.

Conventions (match the existing SARC360 models):
  - UUID primary keys (UUIDMixin) + created_at/updated_at (TimestampMixin)
  - tenant_id on every row, composite (tenant_id, id) index
  - created_by / updated_by user UUIDs (no FK to keep writes cheap)
  - status/enum values stored as short strings, validated in Pydantic schemas
  - soft deletion via is_deleted flag where records must never disappear
"""
import uuid

from sqlalchemy import Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, declared_attr, mapped_column


class TenantMixin:
    """tenant_id column + FK. Every HSE row is tenant-scoped."""

    @declared_attr
    def tenant_id(cls) -> Mapped[uuid.UUID]:
        return mapped_column(
            UUID(as_uuid=True),
            ForeignKey("tenants.id", ondelete="RESTRICT"),
            nullable=False,
        )


class AuditByMixin:
    """Who created / last changed the row (user UUIDs)."""

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)


class SoftDeleteMixin:
    """Soft deletion — rows are excluded from queries, never destroyed."""

    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
