"""
PHEHSE 360 — Inspection engine: configurable templates + executions.

Environmental inspections are ordinary inspections whose template has
category='environmental' — one engine, no duplicate module.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin
from app.models.hse.common import AuditByMixin, SoftDeleteMixin, TenantMixin


class InspectionTemplate(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    __tablename__ = "hse_inspection_templates"

    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(
        String(60), nullable=True,
        comment="general | housekeeping | electrical | scaffold | environmental | fire | vehicle | ...",
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    frequency_days: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="Recurring interval; NULL = ad-hoc only"
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_insp_templates_code"),
        Index("ix_hse_insp_templates_tenant", "tenant_id", "id"),
    )


class InspectionTemplateItem(UUIDMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "hse_inspection_template_items"

    template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_inspection_templates.id", ondelete="CASCADE"), nullable=False
    )
    item_no: Mapped[int] = mapped_column(Integer, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True, comment="Section heading")
    weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="Scoring weight")

    __table_args__ = (
        UniqueConstraint("tenant_id", "template_id", "item_no", name="uq_hse_insp_tmpl_items_no"),
        Index("ix_hse_insp_tmpl_items_template", "tenant_id", "template_id"),
    )


class Inspection(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    __tablename__ = "hse_inspections"

    inspection_number: Mapped[str] = mapped_column(String(30), nullable=False, comment="INS-0001")
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_inspection_templates.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_locations.id", ondelete="SET NULL"), nullable=True
    )
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_assets.id", ondelete="SET NULL"), nullable=True
    )
    contractor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_contractors.id", ondelete="SET NULL"), nullable=True
    )
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_activities.id", ondelete="SET NULL"), nullable=True
    )
    inspector_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    inspector_person_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="SET NULL"), nullable=True
    )
    scheduled_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    performed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    score_pct: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 2), nullable=True, comment="Computed: weighted OK / applicable items"
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="scheduled",
        comment="scheduled | in_progress | completed | closed | cancelled",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "inspection_number", name="uq_hse_inspections_number"),
        Index("ix_hse_inspections_tenant", "tenant_id", "id"),
        Index("ix_hse_inspections_status", "tenant_id", "status"),
        Index("ix_hse_inspections_site", "tenant_id", "site_id"),
        Index("ix_hse_inspections_scheduled", "scheduled_date"),
    )


class InspectionResponse(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """Answer to one checklist item during an inspection."""

    __tablename__ = "hse_inspection_responses"

    inspection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_inspections.id", ondelete="CASCADE"), nullable=False
    )
    template_item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_inspection_template_items.id", ondelete="SET NULL"), nullable=True
    )
    question: Mapped[str] = mapped_column(Text, nullable=False, comment="Snapshot of the question text")
    answer: Mapped[str] = mapped_column(
        String(10), nullable=False, comment="ok | not_ok | na"
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    photo_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_documents.id", ondelete="SET NULL"), nullable=True
    )

    __table_args__ = (
        Index("ix_hse_insp_responses_inspection", "tenant_id", "inspection_id"),
    )
