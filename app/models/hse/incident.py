"""
PHEHSE 360 — Incident management: notification → investigation → closure.

Categories are configurable (hse_incident_categories) and drive KPI
classification (is_recordable, is_near_miss, is_lost_time).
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


class IncidentCategory(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """Configurable incident classification."""

    __tablename__ = "hse_incident_categories"

    code: Mapped[str] = mapped_column(
        String(30), nullable=False,
        comment="near_miss | first_aid | medical_treatment | restricted_work | lost_time | fatality | property_damage | environmental | fire | security | other",
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    is_recordable: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, comment="Counts toward TRIR"
    )
    is_near_miss: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_lost_time: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    severity_weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_incident_categories_code"),
        Index("ix_hse_incident_categories_tenant", "tenant_id", "id"),
    )


class Incident(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    __tablename__ = "hse_incidents"

    incident_number: Mapped[str] = mapped_column(String(30), nullable=False, comment="INC-0001")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_incident_categories.id", ondelete="RESTRICT"), nullable=False
    )
    severity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="1 (minor) – 5 (catastrophic)")

    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reported_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_locations.id", ondelete="SET NULL"), nullable=True
    )
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_activities.id", ondelete="SET NULL"), nullable=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    contractor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_contractors.id", ondelete="SET NULL"), nullable=True
    )
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_assets.id", ondelete="SET NULL"), nullable=True
    )
    permit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_permits.id", ondelete="SET NULL"), nullable=True,
        comment="Permit under which the work was being executed, if any",
    )
    risk_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_risks.id", ondelete="SET NULL"), nullable=True,
        comment="Register risk that materialized, if identified",
    )

    immediate_actions: Mapped[str | None] = mapped_column(Text, nullable=True)
    lost_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    restricted_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Derived from the worst injury_classification on incident_persons at
    # investigation time; falls back to the category flag when no persons.
    is_recordable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    potential_severity: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="Worst credible outcome, 1-5 (risk matrix severity axis)"
    )
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    lessons_learned: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="reported",
        comment="reported | under_investigation | pending_approval | closed",
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "incident_number", name="uq_hse_incidents_number"),
        Index("ix_hse_incidents_tenant", "tenant_id", "id"),
        Index("ix_hse_incidents_status", "tenant_id", "status"),
        Index("ix_hse_incidents_category", "tenant_id", "category_id"),
        Index("ix_hse_incidents_site", "tenant_id", "site_id"),
        Index("ix_hse_incidents_occurred", "occurred_at"),
        Index("ix_hse_incidents_contractor", "tenant_id", "contractor_id"),
    )


class IncidentPerson(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """Person involved in an incident."""

    __tablename__ = "hse_incident_persons"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_incidents.id", ondelete="CASCADE"), nullable=False
    )
    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="RESTRICT"), nullable=False
    )
    role: Mapped[str] = mapped_column(
        String(20), nullable=False, default="involved", comment="injured | witness | involved | first_aider"
    )
    injury_classification: Mapped[str | None] = mapped_column(
        String(20), nullable=True,
        comment="fatality | lti | rwc | mtc | fac | none (injured persons only)",
    )
    injury_type: Mapped[str | None] = mapped_column(
        String(100), nullable=True, comment="cut | fracture | burn | ... (injured only)"
    )
    body_part: Mapped[str | None] = mapped_column(String(100), nullable=True)
    return_to_work_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    statement: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "incident_id", "person_id", "role", name="uq_hse_incident_persons"),
        Index("ix_hse_incident_persons_incident", "tenant_id", "incident_id"),
        Index("ix_hse_incident_persons_person", "tenant_id", "person_id"),
    )


class Investigation(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """Incident investigation (one per incident)."""

    __tablename__ = "hse_investigations"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_incidents.id", ondelete="CASCADE"), nullable=False
    )
    lead_investigator_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    team: Mapped[str | None] = mapped_column(Text, nullable=True, comment="Investigation team members")
    methodology: Mapped[str | None] = mapped_column(
        String(50), nullable=True, comment="5_whys | fishbone | taproot | other"
    )
    root_cause_category: Mapped[str | None] = mapped_column(
        String(60), nullable=True,
        comment="Configurable lookup (hse_lookup_values kind=root_cause_category)",
    )
    root_causes: Mapped[str | None] = mapped_column(Text, nullable=True)
    contributing_factors: Mapped[str | None] = mapped_column(Text, nullable=True)
    findings: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open", comment="open | completed"
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "incident_id", name="uq_hse_investigations_incident"),
        Index("ix_hse_investigations_tenant", "tenant_id", "id"),
    )


class InvestigationCause(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """Cause identified by an investigation, at one of three levels."""

    __tablename__ = "hse_investigation_causes"

    investigation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_investigations.id", ondelete="CASCADE"), nullable=False
    )
    level: Mapped[str] = mapped_column(
        String(20), nullable=False, comment="immediate | underlying | root"
    )
    category_code: Mapped[str | None] = mapped_column(
        String(60), nullable=True,
        comment="hse_lookup_values kind=cause_category (configurable taxonomy)",
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        Index("ix_hse_inv_causes_investigation", "tenant_id", "investigation_id"),
    )
