"""
PHEHSE 360 — Audit management + compliance register.

Compliance standards/requirements are configurable. Requirements can be
marked needs_verification — the system never presents an invented
regulation as fact.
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


class ComplianceStandard(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Standard / regulation register entry (ISO 45001, ISO 14001, ...)."""

    __tablename__ = "hse_compliance_standards"

    code: Mapped[str] = mapped_column(String(40), nullable=False, comment="e.g. ISO45001")
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[str | None] = mapped_column(
        String(40), nullable=True, comment="iso | regulatory | environmental | company | site"
    )
    issuing_body: Mapped[str | None] = mapped_column(String(200), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False,
        comment="False = configured placeholder, requirements need legal verification",
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_compliance_standards_code"),
        Index("ix_hse_compliance_standards_tenant", "tenant_id", "id"),
    )


class ComplianceRequirement(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    __tablename__ = "hse_compliance_requirements"

    standard_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_compliance_standards.id", ondelete="CASCADE"), nullable=False
    )
    clause_ref: Mapped[str | None] = mapped_column(String(60), nullable=True, comment="e.g. 8.1.2")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    applicability: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Where/when this requirement applies"
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True,
        comment="NULL = applies tenant-wide",
    )
    responsible_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    compliance_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="not_evaluated",
        comment="compliant | partial | non_compliant | not_evaluated | needs_verification | not_applicable",
    )
    gap_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_date: Mapped[date | None] = mapped_column(Date, nullable=True, comment="Next review due")
    last_evaluated_at: Mapped[date | None] = mapped_column(Date, nullable=True)

    __table_args__ = (
        Index("ix_hse_compliance_reqs_tenant", "tenant_id", "id"),
        Index("ix_hse_compliance_reqs_standard", "tenant_id", "standard_id"),
        Index("ix_hse_compliance_reqs_status", "tenant_id", "compliance_status"),
        Index("ix_hse_compliance_reqs_review", "review_date"),
    )


class HSEAudit(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """HSE audit (internal / external / contractor)."""

    __tablename__ = "hse_audits"

    audit_number: Mapped[str] = mapped_column(String(30), nullable=False, comment="AUD-0001")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    audit_type: Mapped[str] = mapped_column(
        String(30), nullable=False, default="internal",
        comment="internal | external | contractor | system",
    )
    standard_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_compliance_standards.id", ondelete="SET NULL"), nullable=True
    )
    scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    contractor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_contractors.id", ondelete="SET NULL"), nullable=True
    )
    lead_auditor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    auditors: Mapped[str | None] = mapped_column(Text, nullable=True, comment="Audit team names")
    planned_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    performed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    score_pct: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 2), nullable=True, comment="Computed from checklist conformity"
    )
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="planned",
        comment="planned | in_progress | reporting | closed | cancelled",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "audit_number", name="uq_hse_audits_number"),
        Index("ix_hse_audits_tenant", "tenant_id", "id"),
        Index("ix_hse_audits_status", "tenant_id", "status"),
        Index("ix_hse_audits_site", "tenant_id", "site_id"),
        Index("ix_hse_audits_contractor", "tenant_id", "contractor_id"),
    )


class AuditChecklistItem(UUIDMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "hse_audit_checklist_items"

    audit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_audits.id", ondelete="CASCADE"), nullable=False
    )
    item_no: Mapped[int] = mapped_column(Integer, nullable=False)
    requirement: Mapped[str] = mapped_column(Text, nullable=False)
    clause_ref: Mapped[str | None] = mapped_column(String(60), nullable=True)
    result: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending",
        comment="pending | conform | nc_major | nc_minor | observation | na",
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "audit_id", "item_no", name="uq_hse_audit_items_no"),
        Index("ix_hse_audit_items_audit", "tenant_id", "audit_id"),
    )
