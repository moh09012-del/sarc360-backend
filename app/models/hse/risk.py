"""
PHEHSE 360 — Risk register, controls, and JSA.

Risk level names/thresholds come from the configurable matrix
(hse_risk_matrix_levels in platform.py). Scores are stored; levels are
derived at read time so a matrix re-configuration re-levels every risk.
"""
import uuid
from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin
from app.models.hse.common import AuditByMixin, SoftDeleteMixin, TenantMixin


class Hazard(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Hazard library entry."""

    __tablename__ = "hse_hazards"

    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(
        String(40), nullable=True,
        comment="physical | chemical | biological | ergonomic | psychosocial | environmental",
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_hse_hazards_code"),
        Index("ix_hse_hazards_tenant", "tenant_id", "id"),
    )


class Risk(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Risk register entry: hazard × activity × location."""

    __tablename__ = "hse_risks"

    risk_number: Mapped[str] = mapped_column(String(30), nullable=False, comment="RSK-0001")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    hazard_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_hazards.id", ondelete="SET NULL"), nullable=True
    )
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_activities.id", ondelete="SET NULL"), nullable=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_locations.id", ondelete="SET NULL"), nullable=True
    )

    cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    consequence: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Initial (inherent) risk
    initial_likelihood: Mapped[int] = mapped_column(Integer, nullable=False, comment="1-5")
    initial_severity: Mapped[int] = mapped_column(Integer, nullable=False, comment="1-5")
    initial_score: Mapped[int] = mapped_column(Integer, nullable=False, comment="L × S")

    # Residual risk (after additional controls; NULL until evaluated)
    residual_likelihood: Mapped[int | None] = mapped_column(Integer, nullable=True)
    residual_severity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    residual_score: Mapped[int | None] = mapped_column(Integer, nullable=True)

    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    review_date: Mapped[date | None] = mapped_column(Date, nullable=True, comment="Next review due")
    last_reviewed_at: Mapped[date | None] = mapped_column(Date, nullable=True)

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open",
        comment="open | under_review | accepted | closed",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "risk_number", name="uq_hse_risks_number"),
        Index("ix_hse_risks_tenant", "tenant_id", "id"),
        Index("ix_hse_risks_activity", "tenant_id", "activity_id"),
        Index("ix_hse_risks_site", "tenant_id", "site_id"),
        Index("ix_hse_risks_review", "review_date"),
        Index("ix_hse_risks_status", "tenant_id", "status"),
    )


class RiskControl(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, Base):
    """Control measure on a risk — hierarchy of controls enforced by field."""

    __tablename__ = "hse_risk_controls"

    risk_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_risks.id", ondelete="CASCADE"), nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    hierarchy_level: Mapped[str] = mapped_column(
        String(20), nullable=False,
        comment="elimination | substitution | engineering | administrative | ppe",
    )
    control_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="existing", comment="existing | additional"
    )
    responsible_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="in_place",
        comment="in_place | planned | implemented | ineffective",
    )

    __table_args__ = (
        Index("ix_hse_risk_controls_tenant", "tenant_id", "id"),
        Index("ix_hse_risk_controls_risk", "tenant_id", "risk_id"),
    )


class RiskPPELink(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """PPE required to control a risk."""

    __tablename__ = "hse_risk_ppe"

    risk_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_risks.id", ondelete="CASCADE"), nullable=False
    )
    ppe_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_ppe_items.id", ondelete="CASCADE"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "risk_id", "ppe_item_id", name="uq_hse_risk_ppe"),
        Index("ix_hse_risk_ppe_risk", "tenant_id", "risk_id"),
    )


class RiskTrainingLink(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """Training required to control a risk."""

    __tablename__ = "hse_risk_training"

    risk_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_risks.id", ondelete="CASCADE"), nullable=False
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_training_courses.id", ondelete="CASCADE"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "risk_id", "course_id", name="uq_hse_risk_training"),
        Index("ix_hse_risk_training_risk", "tenant_id", "risk_id"),
    )


class JSA(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    """Job Safety Analysis — integrated with activity, risks and permits."""

    __tablename__ = "hse_jsas"

    jsa_number: Mapped[str] = mapped_column(String(30), nullable=False, comment="JSA-0001")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_activities.id", ondelete="SET NULL"), nullable=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_locations.id", ondelete="SET NULL"), nullable=True
    )
    prepared_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    approved_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    review_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft",
        comment="draft | pending_approval | approved | expired | archived",
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "jsa_number", name="uq_hse_jsas_number"),
        Index("ix_hse_jsas_tenant", "tenant_id", "id"),
        Index("ix_hse_jsas_activity", "tenant_id", "activity_id"),
    )


class JSAStep(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """One step of a JSA: what is done, its hazards, its controls."""

    __tablename__ = "hse_jsa_steps"

    jsa_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_jsas.id", ondelete="CASCADE"), nullable=False
    )
    step_no: Mapped[int] = mapped_column(Integer, nullable=False)
    task_description: Mapped[str] = mapped_column(Text, nullable=False)
    hazards: Mapped[str | None] = mapped_column(Text, nullable=True)
    hazard_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_hazards.id", ondelete="SET NULL"), nullable=True
    )
    risk_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_risks.id", ondelete="SET NULL"), nullable=True,
        comment="Link to a register risk when the step maps to one",
    )
    controls: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "jsa_id", "step_no", name="uq_hse_jsa_steps_no"),
        Index("ix_hse_jsa_steps_jsa", "tenant_id", "jsa_id"),
    )
