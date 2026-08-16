"""
PHEHSE 360 — Permit to Work.

Lifecycle (enforced by the workflow service):
  draft → submitted → approved → issued → active → (suspended ↔ active)
        → closed | cancelled | rejected

Issuance pulls competency/training verification for each worker; the
verification result is snapshotted on permit_workers at issue time so the
permit remains auditable even after records change.
"""
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin
from app.models.hse.common import AuditByMixin, SoftDeleteMixin, TenantMixin


class PermitType(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Configurable permit type (hot work, confined space, ...)."""

    __tablename__ = "hse_permit_types"

    code: Mapped[str] = mapped_column(String(30), nullable=False, comment="e.g. PTW-HW")
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    requires_gas_test: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_isolation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_jsa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    default_validity_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    gas_test_interval_hours: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="Retest interval while active; NULL = single pre-work test"
    )
    # Acceptable gas limits used to auto-evaluate readings (NULL = not checked)
    o2_min_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    o2_max_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    lel_max_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    h2s_max_ppm: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    co_max_ppm: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    approval_levels: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, comment="Number of sequential approvals before issue"
    )
    color: Mapped[str | None] = mapped_column(
        String(20), nullable=True, comment="UI color token, e.g. red for hot work"
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_permit_types_code"),
        Index("ix_hse_permit_types_tenant", "tenant_id", "id"),
    )


class Permit(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    __tablename__ = "hse_permits"

    permit_number: Mapped[str] = mapped_column(String(30), nullable=False, comment="PTW-0001")
    permit_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_permit_types.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_activities.id", ondelete="SET NULL"), nullable=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_locations.id", ondelete="SET NULL"), nullable=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    contractor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_contractors.id", ondelete="SET NULL"), nullable=True
    )
    jsa_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_jsas.id", ondelete="SET NULL"), nullable=True
    )
    risk_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_risks.id", ondelete="SET NULL"), nullable=True,
        comment="Primary risk assessment backing this permit",
    )

    requested_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    receiver_person_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="SET NULL"), nullable=True,
        comment="Permit receiver (performing authority)",
    )
    issuer_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    precautions: Mapped[str | None] = mapped_column(Text, nullable=True)
    isolation_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    gas_test_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft",
        comment="draft | submitted | approved | issued | active | suspended | closed | cancelled | rejected",
    )
    suspension_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Dual close-out sign-off: receiver confirms work complete/area safe,
    # then the issuer closes the permit.
    receiver_signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    closure_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "permit_number", name="uq_hse_permits_number"),
        Index("ix_hse_permits_tenant", "tenant_id", "id"),
        Index("ix_hse_permits_status", "tenant_id", "status"),
        Index("ix_hse_permits_type", "tenant_id", "permit_type_id"),
        Index("ix_hse_permits_site", "tenant_id", "site_id"),
        Index("ix_hse_permits_contractor", "tenant_id", "contractor_id"),
        Index("ix_hse_permits_validity", "valid_from", "valid_to"),
    )


class PermitWorker(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """Worker on a permit + competency/training verification snapshot."""

    __tablename__ = "hse_permit_workers"

    permit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_permits.id", ondelete="CASCADE"), nullable=False
    )
    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="RESTRICT"), nullable=False
    )
    role_in_permit: Mapped[str | None] = mapped_column(
        String(60), nullable=True, comment="worker | fire_watch | standby | gas_tester | supervisor"
    )
    competency_verified: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True, comment="Snapshot at issuance; NULL = not yet verified"
    )
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "permit_id", "person_id", name="uq_hse_permit_workers"),
        Index("ix_hse_permit_workers_permit", "tenant_id", "permit_id"),
        Index("ix_hse_permit_workers_person", "tenant_id", "person_id"),
    )


class PermitApproval(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """Sequential approval steps for a permit."""

    __tablename__ = "hse_permit_approvals"

    permit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_permits.id", ondelete="CASCADE"), nullable=False
    )
    step_no: Mapped[int] = mapped_column(Integer, nullable=False)
    role_required: Mapped[str | None] = mapped_column(
        String(50), nullable=True, comment="Role code expected to approve this step"
    )
    approver_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    decision: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", comment="pending | approved | rejected"
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "permit_id", "step_no", name="uq_hse_permit_approvals_step"),
        Index("ix_hse_permit_approvals_permit", "tenant_id", "permit_id"),
        Index("ix_hse_permit_approvals_pending", "tenant_id", "decision"),
    )


class PermitGasTest(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """Gas test reading attached to a permit."""

    __tablename__ = "hse_permit_gas_tests"

    permit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_permits.id", ondelete="CASCADE"), nullable=False
    )
    tested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    tested_by_person_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="SET NULL"), nullable=True
    )
    oxygen_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    lel_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True, comment="% LEL")
    h2s_ppm: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    co_ppm: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    other_readings: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pass", comment="pass | fail (auto-evaluated against type limits)"
    )

    __table_args__ = (
        Index("ix_hse_gas_tests_permit", "tenant_id", "permit_id"),
    )


class PermitIsolation(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """Energy isolation applied for a permit — removal verified before close."""

    __tablename__ = "hse_permit_isolations"

    permit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_permits.id", ondelete="CASCADE"), nullable=False
    )
    isolation_point: Mapped[str] = mapped_column(String(200), nullable=False, comment="Tag / breaker / valve id")
    isolation_type: Mapped[str | None] = mapped_column(
        String(40), nullable=True, comment="electrical | mechanical | process | instrument"
    )
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    applied_by_person_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="SET NULL"), nullable=True
    )
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removal_verified_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, comment="User verifying safe removal"
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_hse_permit_isolations_permit", "tenant_id", "permit_id"),
    )


class PermitTypeCourse(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """Training course mandated for every worker on permits of this type."""

    __tablename__ = "hse_permit_type_courses"

    permit_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_permit_types.id", ondelete="CASCADE"), nullable=False
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_training_courses.id", ondelete="CASCADE"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "permit_type_id", "course_id", name="uq_hse_permit_type_courses"),
        Index("ix_hse_permit_type_courses_type", "tenant_id", "permit_type_id"),
    )
