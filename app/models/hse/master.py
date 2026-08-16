"""
PHEHSE 360 — Organization & master data.

Site → Location (hierarchical) → where work happens.
Activity → what work is done (drives risk, JSA, permits, training).
Asset → equipment subject to inspection / permits.
Contractor → external company whose personnel appear in `persons`.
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


class Site(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Business unit / physical site (plant, camp, project site, office)."""

    __tablename__ = "hse_sites"

    code: Mapped[str] = mapped_column(String(30), nullable=False, comment="e.g. SITE-KHB")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    site_type: Mapped[str | None] = mapped_column(
        String(40), nullable=True, comment="plant | project_site | office | camp | warehouse"
    )
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True,
        comment="Optional link to the commercial project this site serves",
    )
    manager_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_sites_code"),
        Index("ix_hse_sites_tenant", "tenant_id", "id"),
    )


class Location(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Physical location inside a site. Hierarchical (area → zone → unit)."""

    __tablename__ = "hse_locations"

    site_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="CASCADE"), nullable=False
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_locations.id", ondelete="SET NULL"), nullable=True
    )
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    location_type: Mapped[str | None] = mapped_column(
        String(40), nullable=True, comment="area | building | unit | zone | confined_space | height"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("tenant_id", "site_id", "code", name="uq_hse_locations_code"),
        Index("ix_hse_locations_tenant", "tenant_id", "id"),
        Index("ix_hse_locations_site", "tenant_id", "site_id"),
    )


class HSEDepartment(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """Configurable department register (employees.department stores the code)."""

    __tablename__ = "hse_departments"

    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    manager_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_departments_code"),
        Index("ix_hse_departments_tenant", "tenant_id", "id"),
    )


class Activity(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """
    Work activity — the hub of the relationship engine:
    risk assessments, JSAs, permits, training requirements and inspections
    all hang off an activity.
    """

    __tablename__ = "hse_activities"

    code: Mapped[str] = mapped_column(String(30), nullable=False, comment="e.g. ACT-WELD")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(
        String(60), nullable=True, comment="hot_work | lifting | excavation | electrical | ..."
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_high_risk: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_permit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_permit_type_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_permit_types.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_activities_code"),
        Index("ix_hse_activities_tenant", "tenant_id", "id"),
    )


class Asset(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Equipment / asset subject to inspection, permits and incidents."""

    __tablename__ = "hse_assets"

    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    asset_type: Mapped[str | None] = mapped_column(
        String(60), nullable=True, comment="crane | scaffold | vehicle | tool | fire_equipment | ..."
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_locations.id", ondelete="SET NULL"), nullable=True
    )
    serial_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    certification_expiry: Mapped[date | None] = mapped_column(
        Date, nullable=True, comment="e.g. third-party crane certificate"
    )
    next_inspection_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="in_service",
        comment="in_service | out_of_service | quarantined | retired",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_assets_code"),
        Index("ix_hse_assets_tenant", "tenant_id", "id"),
        Index("ix_hse_assets_site", "tenant_id", "site_id"),
    )


class Contractor(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """External contractor company. Its people live in `hse_persons`."""

    __tablename__ = "hse_contractors"

    code: Mapped[str] = mapped_column(String(30), nullable=False, comment="e.g. CON-001")
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    cr_number: Mapped[str | None] = mapped_column(
        String(30), nullable=True, comment="Commercial registration number"
    )
    contact_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    scope_of_work: Mapped[str | None] = mapped_column(Text, nullable=True)

    prequalification_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending",
        comment="pending | approved | conditional | rejected | expired",
    )
    prequalification_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    insurance_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)

    performance_score: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 2), nullable=True,
        comment="0-100, cached average of contractor evaluations — never entered manually",
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active",
        comment="active | suspended | blacklisted | inactive",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_contractors_code"),
        Index("ix_hse_contractors_tenant", "tenant_id", "id"),
        Index("ix_hse_contractors_status", "tenant_id", "status"),
    )


class ContractorEvaluation(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """Periodic HSE evaluation of a contractor; feeds the cached score."""

    __tablename__ = "hse_contractor_evaluations"

    contractor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_contractors.id", ondelete="CASCADE"), nullable=False
    )
    period_year: Mapped[int] = mapped_column(Integer, nullable=False)
    period_quarter: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="1-4; NULL = annual")
    safety_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, comment="0-100")
    quality_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    documentation_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    overall_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    evaluated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "contractor_id", "period_year", "period_quarter",
                         name="uq_hse_contractor_evals_period"),
        Index("ix_hse_contractor_evals_contractor", "tenant_id", "contractor_id"),
    )
