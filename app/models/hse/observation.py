"""
PHEHSE 360 — Safety observations (positive, unsafe act/condition, improvement).

Near-miss events are INCIDENT category records (single counting source for
KPIs) — observation types deliberately exclude near_miss.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin
from app.models.hse.common import AuditByMixin, SoftDeleteMixin, TenantMixin


class Observation(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    __tablename__ = "hse_observations"

    observation_number: Mapped[str] = mapped_column(String(30), nullable=False, comment="OBS-0001")
    observation_type: Mapped[str] = mapped_column(
        String(30), nullable=False,
        comment="positive | unsafe_act | unsafe_condition | improvement",
    )
    category: Mapped[str | None] = mapped_column(
        String(60), nullable=True, comment="ppe | housekeeping | tools | behavior | procedure | ..."
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_locations.id", ondelete="SET NULL"), nullable=True
    )
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_activities.id", ondelete="SET NULL"), nullable=True
    )
    contractor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_contractors.id", ondelete="SET NULL"), nullable=True
    )
    observed_person_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="SET NULL"), nullable=True,
        comment="Person observed (for behavioural observations)",
    )
    risk_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_risks.id", ondelete="SET NULL"), nullable=True
    )
    reported_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, comment="User who reported"
    )
    immediate_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    photo_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_documents.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open", comment="open | actioned | closed"
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "observation_number", name="uq_hse_observations_number"),
        Index("ix_hse_observations_tenant", "tenant_id", "id"),
        Index("ix_hse_observations_type", "tenant_id", "observation_type"),
        Index("ix_hse_observations_site", "tenant_id", "site_id"),
        Index("ix_hse_observations_observed_at", "observed_at"),
    )
