"""
PHEHSE 360 — Environmental management.

Environmental incidents reuse the incident engine (category=environmental);
environmental inspections reuse the inspection engine (template category).
This module holds what has no other home: aspects/impacts, waste, monitoring.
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


class EnvironmentalAspect(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Aspect/impact register entry (ISO 14001 6.1.2)."""

    __tablename__ = "hse_environmental_aspects"

    code: Mapped[str] = mapped_column(String(30), nullable=False)
    aspect: Mapped[str] = mapped_column(String(300), nullable=False, comment="e.g. Diesel storage")
    impact: Mapped[str] = mapped_column(String(300), nullable=False, comment="e.g. Soil contamination")
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_activities.id", ondelete="SET NULL"), nullable=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    condition: Mapped[str] = mapped_column(
        String(20), nullable=False, default="normal", comment="normal | abnormal | emergency"
    )
    significance_score: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="Computed/entered significance rating"
    )
    is_significant: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    controls: Mapped[str | None] = mapped_column(Text, nullable=True)
    legal_requirements: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_env_aspects_code"),
        Index("ix_hse_env_aspects_tenant", "tenant_id", "id"),
        Index("ix_hse_env_aspects_site", "tenant_id", "site_id"),
    )


class WasteRecord(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    __tablename__ = "hse_waste_records"

    record_date: Mapped[date] = mapped_column(Date, nullable=False)
    waste_type: Mapped[str] = mapped_column(
        String(60), nullable=False,
        comment="Configurable lookup (hse_lookup_values kind=waste_type): hazardous | non_hazardous | recyclable | ...",
    )
    waste_stream: Mapped[str | None] = mapped_column(
        String(100), nullable=True, comment="e.g. used oil, scrap metal, domestic"
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="kg", comment="kg | ton | m3 | drum")
    disposal_method: Mapped[str | None] = mapped_column(
        String(60), nullable=True, comment="landfill | recycling | incineration | treatment | reuse"
    )
    disposal_contractor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_contractors.id", ondelete="SET NULL"), nullable=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    manifest_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_documents.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_hse_waste_tenant", "tenant_id", "id"),
        Index("ix_hse_waste_site", "tenant_id", "site_id"),
        Index("ix_hse_waste_date", "record_date"),
    )


class EnvironmentalMonitoring(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """Periodic measurement (emissions, water, energy, noise...)."""

    __tablename__ = "hse_environmental_monitoring"

    parameter: Mapped[str] = mapped_column(
        String(60), nullable=False,
        comment="Configurable lookup (hse_lookup_values kind=env_parameter): stack_emission | water_consumption | energy | noise | ...",
    )
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(30), nullable=False)
    limit_value: Mapped[Decimal | None] = mapped_column(
        Numeric(16, 4), nullable=True, comment="Regulatory/internal limit for compliance check"
    )
    within_limit: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True, comment="Computed: value <= limit_value"
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_locations.id", ondelete="SET NULL"), nullable=True
    )
    measured_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_hse_env_monitoring_tenant", "tenant_id", "id"),
        Index("ix_hse_env_monitoring_param", "tenant_id", "parameter"),
        Index("ix_hse_env_monitoring_time", "measured_at"),
    )
