"""
PHEHSE 360 — PPE / PBE management: catalogue, requirements, allocation.
"""
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin
from app.models.hse.common import AuditByMixin, SoftDeleteMixin, TenantMixin


class PPEItem(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """PPE catalogue item (helmet, harness, respirator...)."""

    __tablename__ = "hse_ppe_items"

    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(
        String(60), nullable=True, comment="head | eye | hand | foot | fall | respiratory | body | hearing"
    )
    standard: Mapped[str | None] = mapped_column(
        String(100), nullable=True, comment="e.g. EN 397, ANSI Z89.1"
    )
    lifespan_months: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="Replacement interval; NULL = condition-based"
    )
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    stock_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    min_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_ppe_items_code"),
        Index("ix_hse_ppe_items_tenant", "tenant_id", "id"),
    )


class PPERequirement(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """Which PPE is required for a job title or activity."""

    __tablename__ = "hse_ppe_requirements"

    ppe_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_ppe_items.id", ondelete="CASCADE"), nullable=False
    )
    requirement_type: Mapped[str] = mapped_column(
        String(20), nullable=False, comment="job_title | activity"
    )
    job_title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_activities.id", ondelete="CASCADE"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        Index("ix_hse_ppe_reqs_tenant", "tenant_id", "id"),
        Index("ix_hse_ppe_reqs_item", "tenant_id", "ppe_item_id"),
        Index("ix_hse_ppe_reqs_activity", "tenant_id", "activity_id"),
    )


class PPEIssue(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """PPE issued to a person."""

    __tablename__ = "hse_ppe_issues"

    ppe_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_ppe_items.id", ondelete="RESTRICT"), nullable=False
    )
    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="CASCADE"), nullable=False
    )
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    replacement_due: Mapped[date | None] = mapped_column(
        Date, nullable=True, comment="issue_date + item.lifespan_months"
    )
    returned_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    condition: Mapped[str | None] = mapped_column(
        String(20), nullable=True, comment="new | good | worn | damaged"
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="issued", comment="issued | returned | lost | replaced"
    )

    __table_args__ = (
        Index("ix_hse_ppe_issues_tenant", "tenant_id", "id"),
        Index("ix_hse_ppe_issues_person", "tenant_id", "person_id"),
        Index("ix_hse_ppe_issues_due", "replacement_due"),
    )
