"""
PHEHSE 360 — Platform engines (shared infrastructure):

  documents + links   — ONE document/evidence engine
  notifications/rules — ONE notification engine
  kpi_definitions     — ONE KPI engine (calculators registered in code)
  manhours_entries    — single source for TRIR denominators
  management_reviews  — executive consolidation
  risk_matrix_levels  — configurable risk level thresholds
  lookup_values       — generic configurable lookups (root cause categories,
                        waste types, env parameters, statuses ...)
  number_counters     — race-safe per-tenant document numbering
"""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin
from app.models.hse.common import AuditByMixin, SoftDeleteMixin, TenantMixin


# ── Documents ────────────────────────────────────────────────────────────────
class Document(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Stored file + metadata. Reused by every module via DocumentLink."""

    __tablename__ = "hse_documents"

    title: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[str | None] = mapped_column(
        String(60), nullable=True,
        comment="certificate | procedure | policy | evidence | photo | permit | report | other",
    )
    file_name: Mapped[str] = mapped_column(String(300), nullable=False)
    storage_path: Mapped[str] = mapped_column(
        String(500), nullable=False, comment="Path under UPLOAD_DIR (or object key)"
    )
    content_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    review_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", comment="active | superseded | archived"
    )

    __table_args__ = (
        Index("ix_hse_documents_tenant", "tenant_id", "id"),
        Index("ix_hse_documents_category", "tenant_id", "category"),
        Index("ix_hse_documents_expiry", "expiry_date"),
    )


class DocumentLink(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """Attach a document to any entity (many-to-many, polymorphic)."""

    __tablename__ = "hse_document_links"

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_documents.id", ondelete="CASCADE"), nullable=False
    )
    entity_type: Mapped[str] = mapped_column(
        String(40), nullable=False,
        comment="incident | permit | inspection | audit | action | person | risk | ...",
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)

    __table_args__ = (
        UniqueConstraint("tenant_id", "document_id", "entity_type", "entity_id",
                         name="uq_hse_document_links"),
        Index("ix_hse_document_links_entity", "tenant_id", "entity_type", "entity_id"),
    )


# ── Notifications ────────────────────────────────────────────────────────────
class HSENotification(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """In-app notification for a user."""

    __tablename__ = "hse_notifications"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    notification_type: Mapped[str] = mapped_column(
        String(50), nullable=False,
        comment="training_expiring | action_overdue | permit_pending_approval | ... (rule_type)",
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    entity_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dedupe_key: Mapped[str | None] = mapped_column(
        String(200), nullable=True,
        comment="rule:entity:user:date bucket — sweep idempotency (unique when set)",
    )

    __table_args__ = (
        Index("ix_hse_notifications_user", "tenant_id", "user_id", "is_read"),
        Index("ix_hse_notifications_entity", "tenant_id", "entity_type", "entity_id"),
        Index("ux_hse_notifications_dedupe", "tenant_id", "dedupe_key", unique=True,
              postgresql_where=text("dedupe_key IS NOT NULL")),
    )


class NotificationRule(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """Configurable rule evaluated by the notification sweep."""

    __tablename__ = "hse_notification_rules"

    rule_type: Mapped[str] = mapped_column(
        String(50), nullable=False,
        comment="training_expiring | certification_expiring | competency_expiring | action_due_soon | "
                "action_overdue | permit_pending_approval | risk_review_due | document_expiring | "
                "inspection_due | compliance_review_due | contractor_prequal_expiring",
    )
    days_before: Mapped[int] = mapped_column(
        Integer, nullable=False, default=30, comment="Look-ahead window where applicable"
    )
    notify_roles: Mapped[str] = mapped_column(
        String(300), nullable=False, default="hse_manager",
        comment="Comma-separated role codes to notify",
    )
    notify_owner: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, comment="Also notify the record owner user"
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "rule_type", name="uq_hse_notification_rules_type"),
        Index("ix_hse_notification_rules_tenant", "tenant_id", "id"),
    )


# ── KPI engine ───────────────────────────────────────────────────────────────
class KPIDefinition(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """Configurable KPI. formula_key selects a registered calculator."""

    __tablename__ = "hse_kpi_definitions"

    code: Mapped[str] = mapped_column(String(40), nullable=False, comment="e.g. TRIR")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    formula_key: Mapped[str] = mapped_column(
        String(60), nullable=False,
        comment="Registered calculator id, e.g. trir | ltifr | training_compliance_pct",
    )
    unit: Mapped[str | None] = mapped_column(String(30), nullable=True)
    category: Mapped[str] = mapped_column(
        String(20), nullable=False, default="lagging", comment="leading | lagging"
    )
    direction: Mapped[str] = mapped_column(
        String(20), nullable=False, default="lower_better", comment="lower_better | higher_better"
    )
    target_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    threshold_warning: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    multiplier: Mapped[Decimal | None] = mapped_column(
        Numeric(16, 4), nullable=True,
        comment="Rate multiplier for frequency KPIs (TRIR 200,000 / LTIFR 1,000,000)",
    )
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=100)

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_kpi_definitions_code"),
        Index("ix_hse_kpi_definitions_tenant", "tenant_id", "id"),
    )


class ManhoursEntry(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """
    Monthly manhours per site — THE denominator source for TRIR/LTIFR.
    Can be auto-populated from approved timesheets or entered for
    contractors; source records provenance.
    """

    __tablename__ = "hse_manhours_entries"

    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="CASCADE"), nullable=True,
        comment="NULL = tenant-wide entry",
    )
    period_year: Mapped[int] = mapped_column(Integer, nullable=False)
    period_month: Mapped[int] = mapped_column(Integer, nullable=False, comment="1-12")
    employee_hours: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    contractor_hours: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    source: Mapped[str] = mapped_column(
        String(20), nullable=False, default="manual", comment="manual | timesheet_sync"
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "site_id", "period_year", "period_month",
                         name="uq_hse_manhours_period"),
        Index("ix_hse_manhours_tenant", "tenant_id", "period_year", "period_month"),
    )


# ── Management review ────────────────────────────────────────────────────────
class ManagementReview(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Periodic management review meeting. Its data pack is generated live."""

    __tablename__ = "hse_management_reviews"

    review_number: Mapped[str] = mapped_column(String(30), nullable=False, comment="MRV-0001")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    meeting_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    attendees: Mapped[str | None] = mapped_column(Text, nullable=True)
    inputs_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    decisions: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft", comment="draft | held | closed"
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "review_number", name="uq_hse_mgmt_reviews_number"),
        Index("ix_hse_mgmt_reviews_tenant", "tenant_id", "id"),
    )


# ── Configuration ────────────────────────────────────────────────────────────
class RiskMatrixLevel(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """Risk level catalogue: name/color/approval rule (+ score fallback bands)."""

    __tablename__ = "hse_risk_matrix_levels"

    name: Mapped[str] = mapped_column(String(40), nullable=False, comment="low | medium | high | critical")
    min_score: Mapped[int] = mapped_column(Integer, nullable=False)
    max_score: Mapped[int] = mapped_column(Integer, nullable=False)
    color: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="UI token: green | amber | red ...")
    requires_approval: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, comment="Work at this level needs management approval"
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_hse_risk_matrix_name"),
        Index("ix_hse_risk_matrix_tenant", "tenant_id", "id"),
    )


class RiskMatrixCell(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """
    Configurable matrix cell: (likelihood, severity) → level name.
    Real matrices are calibrated per cell, not a pure L×S product; the level
    service consults cells first and falls back to score bands.
    """

    __tablename__ = "hse_risk_matrix_cells"

    likelihood: Mapped[int] = mapped_column(Integer, nullable=False, comment="1-5")
    severity: Mapped[int] = mapped_column(Integer, nullable=False, comment="1-5")
    level_name: Mapped[str] = mapped_column(String(40), nullable=False, comment="FK-by-name to matrix levels")

    __table_args__ = (
        UniqueConstraint("tenant_id", "likelihood", "severity", name="uq_hse_risk_matrix_cell"),
        Index("ix_hse_risk_matrix_cells_tenant", "tenant_id", "id"),
    )


class LookupValue(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """Generic configurable lookup (kind + code + label)."""

    __tablename__ = "hse_lookup_values"

    kind: Mapped[str] = mapped_column(
        String(50), nullable=False,
        comment="root_cause_category | waste_type | env_parameter | observation_category | injury_type | ...",
    )
    code: Mapped[str] = mapped_column(String(60), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "kind", "code", name="uq_hse_lookup_values"),
        Index("ix_hse_lookup_values_kind", "tenant_id", "kind"),
    )


class NumberCounter(Base):
    """Race-safe per-tenant, per-prefix document numbering (SELECT ... FOR UPDATE)."""

    __tablename__ = "hse_number_counters"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True
    )
    prefix: Mapped[str] = mapped_column(String(20), primary_key=True, comment="e.g. INC, PTW, ACT")
    last_value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
