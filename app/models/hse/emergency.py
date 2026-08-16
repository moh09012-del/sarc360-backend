"""
PHEHSE 360 — Emergency management: plans, contacts, drills.
Drill findings feed the central action engine (source_type='drill').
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


class EmergencyPlan(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    __tablename__ = "hse_emergency_plans"

    code: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    scenario_type: Mapped[str | None] = mapped_column(
        String(60), nullable=True, comment="fire | medical | spill | evacuation | gas_release | ..."
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_documents.id", ondelete="SET NULL"), nullable=True
    )
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    review_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_emergency_plans_code"),
        Index("ix_hse_emergency_plans_tenant", "tenant_id", "id"),
    )


class EmergencyContact(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    __tablename__ = "hse_emergency_contacts"

    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="CASCADE"), nullable=True,
        comment="NULL = tenant-wide contact",
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str | None] = mapped_column(String(100), nullable=True, comment="e.g. Civil Defense, Site Nurse")
    phone: Mapped[str] = mapped_column(String(30), nullable=False)
    alternate_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        Index("ix_hse_emergency_contacts_tenant", "tenant_id", "id"),
        Index("ix_hse_emergency_contacts_site", "tenant_id", "site_id"),
    )


class EmergencyDrill(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    __tablename__ = "hse_emergency_drills"

    drill_number: Mapped[str] = mapped_column(String(30), nullable=False, comment="DRL-0001")
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_emergency_plans.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    scenario: Mapped[str | None] = mapped_column(Text, nullable=True)
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    scheduled_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    performed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evaluation_score: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 2), nullable=True, comment="0-100 evaluator score"
    )
    evaluation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    lessons_learned: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="planned",
        comment="planned | completed | evaluated | closed | cancelled",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "drill_number", name="uq_hse_drills_number"),
        Index("ix_hse_drills_tenant", "tenant_id", "id"),
        Index("ix_hse_drills_site", "tenant_id", "site_id"),
    )


class DrillAttendance(UUIDMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "hse_drill_attendance"

    drill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_emergency_drills.id", ondelete="CASCADE"), nullable=False
    )
    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="RESTRICT"), nullable=False
    )
    attended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "drill_id", "person_id", name="uq_hse_drill_attendance"),
        Index("ix_hse_drill_attendance_drill", "tenant_id", "drill_id"),
    )
