"""
PHEHSE 360 — Training & competency management.

Compliance status (compliant / expiring / expired / not_trained) is always
COMPUTED from training_records + requirements — never stored manually.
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


class TrainingCourse(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Training catalogue entry."""

    __tablename__ = "hse_training_courses"

    code: Mapped[str] = mapped_column(String(30), nullable=False, comment="e.g. TRN-H2S")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(
        String(60), nullable=True, comment="induction | fire | first_aid | work_at_height | ..."
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    validity_months: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="NULL = never expires"
    )
    is_mandatory: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, comment="Mandatory for ALL active persons"
    )
    delivery_type: Mapped[str | None] = mapped_column(
        String(30), nullable=True, comment="classroom | online | toolbox | on_job"
    )
    default_provider: Mapped[str | None] = mapped_column(String(200), nullable=True)
    duration_hours: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_training_courses_code"),
        Index("ix_hse_training_courses_tenant", "tenant_id", "id"),
    )


class TrainingRequirement(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """
    Who must hold which course. Target dimensions: job_title, department code
    or activity (exactly one set per row; requirement_type says which).
    """

    __tablename__ = "hse_training_requirements"

    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_training_courses.id", ondelete="CASCADE"), nullable=False
    )
    requirement_type: Mapped[str] = mapped_column(
        String(20), nullable=False, comment="job_title | department | activity"
    )
    job_title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    department: Mapped[str | None] = mapped_column(String(100), nullable=True)
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_activities.id", ondelete="CASCADE"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        Index("ix_hse_training_reqs_tenant", "tenant_id", "id"),
        Index("ix_hse_training_reqs_course", "tenant_id", "course_id"),
        Index("ix_hse_training_reqs_activity", "tenant_id", "activity_id"),
    )


class TrainingRecord(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """A person completed a course. Expiry derives from course validity."""

    __tablename__ = "hse_training_records"

    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="CASCADE"), nullable=False
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_training_courses.id", ondelete="RESTRICT"), nullable=False
    )
    completed_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date | None] = mapped_column(
        Date, nullable=True, comment="completed_date + course.validity_months; NULL = no expiry"
    )
    result: Mapped[str] = mapped_column(
        String(20), nullable=False, default="passed", comment="passed | failed | attended"
    )
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    instructor: Mapped[str | None] = mapped_column(String(200), nullable=True)
    provider: Mapped[str | None] = mapped_column(String(200), nullable=True)
    certificate_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_documents.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_hse_training_records_tenant", "tenant_id", "id"),
        Index("ix_hse_training_records_person", "tenant_id", "person_id"),
        Index("ix_hse_training_records_course", "tenant_id", "course_id"),
        Index("ix_hse_training_records_expiry", "expiry_date"),
    )


class Competency(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Competency definition (e.g. Authorized Gas Tester, Rigger Level 2)."""

    __tablename__ = "hse_competencies"

    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    validity_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_competencies_code"),
        Index("ix_hse_competencies_tenant", "tenant_id", "id"),
    )


class CompetencyRequirement(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """Which competency is required for an activity or permit type."""

    __tablename__ = "hse_competency_requirements"

    competency_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_competencies.id", ondelete="CASCADE"), nullable=False
    )
    requirement_type: Mapped[str] = mapped_column(
        String(20), nullable=False, comment="activity | permit_type | job_title"
    )
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_activities.id", ondelete="CASCADE"), nullable=True
    )
    permit_type_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_permit_types.id", ondelete="CASCADE"), nullable=True
    )
    job_title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        Index("ix_hse_comp_reqs_tenant", "tenant_id", "id"),
        Index("ix_hse_comp_reqs_activity", "tenant_id", "activity_id"),
        Index("ix_hse_comp_reqs_permit_type", "tenant_id", "permit_type_id"),
    )


class PersonCompetency(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """A person holds a competency (assessed, possibly expiring)."""

    __tablename__ = "hse_person_competencies"

    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="CASCADE"), nullable=False
    )
    competency_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_competencies.id", ondelete="RESTRICT"), nullable=False
    )
    granted_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    assessed_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    certificate_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_documents.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "person_id", "competency_id", name="uq_hse_person_competency"),
        Index("ix_hse_person_comps_tenant", "tenant_id", "id"),
        Index("ix_hse_person_comps_person", "tenant_id", "person_id"),
        Index("ix_hse_person_comps_expiry", "expiry_date"),
    )
