"""
PHEHSE 360 — Findings + THE central action (CAPA) engine.

Every corrective/preventive action in the system lives here, whatever its
origin. Modules never implement their own action lists.

Polymorphic source: (source_type, source_id). Integrity is protected by the
action service, which validates the source row exists in the same tenant
before insert; a DB-level FK is impossible across ten source tables.
"""
import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin
from app.models.hse.common import AuditByMixin, SoftDeleteMixin, TenantMixin

# Canonical action/finding source types — shared by services and schemas.
ACTION_SOURCE_TYPES = [
    "incident",
    "inspection",
    "audit",
    "observation",
    "risk",
    "compliance",
    "management_review",
    "drill",
    "other",
]


class Finding(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Inspection/audit finding — classified before it becomes action(s)."""

    __tablename__ = "hse_findings"

    finding_number: Mapped[str] = mapped_column(String(30), nullable=False, comment="FND-0001")
    source_type: Mapped[str] = mapped_column(
        String(30), nullable=False, comment="inspection | audit"
    )
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    classification: Mapped[str] = mapped_column(
        String(20), nullable=False,
        comment="nc_major | nc_minor | observation | ofi",
    )
    severity: Mapped[str] = mapped_column(
        String(20), nullable=False, default="medium", comment="low | medium | high | critical"
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    requirement_ref: Mapped[str | None] = mapped_column(
        String(200), nullable=True, comment="Clause / checklist item reference"
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_locations.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open", comment="open | actioned | closed"
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "finding_number", name="uq_hse_findings_number"),
        Index("ix_hse_findings_tenant", "tenant_id", "id"),
        Index("ix_hse_findings_source", "tenant_id", "source_type", "source_id"),
        Index("ix_hse_findings_status", "tenant_id", "status"),
    )


class HSEAction(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Centralized corrective / preventive / improvement action."""

    __tablename__ = "hse_actions"

    action_number: Mapped[str] = mapped_column(String(30), nullable=False, comment="ACT-0001")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    source_type: Mapped[str] = mapped_column(
        String(30), nullable=False,
        comment="incident | inspection | audit | observation | risk | compliance | management_review | drill | other",
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, comment="Row id in the source module (validated in service)"
    )
    finding_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_findings.id", ondelete="SET NULL"), nullable=True
    )

    action_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="corrective",
        comment="corrective | preventive | improvement",
    )
    priority: Mapped[str] = mapped_column(
        String(20), nullable=False, default="medium", comment="low | medium | high | critical"
    )

    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, comment="Accountable user (gets notifications)"
    )
    owner_person_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="SET NULL"), nullable=True,
        comment="Responsible person when the owner is not a system user",
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )

    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open",
        comment="open | in_progress | completed | verified | closed | cancelled",
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completion_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "action_number", name="uq_hse_actions_number"),
        Index("ix_hse_actions_tenant", "tenant_id", "id"),
        Index("ix_hse_actions_status", "tenant_id", "status"),
        Index("ix_hse_actions_source", "tenant_id", "source_type", "source_id"),
        Index("ix_hse_actions_owner", "tenant_id", "owner_user_id"),
        Index("ix_hse_actions_due", "due_date"),
        Index("ix_hse_actions_site", "tenant_id", "site_id"),
    )
