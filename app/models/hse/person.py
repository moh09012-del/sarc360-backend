"""
PHEHSE 360 — unified person identity (ONE identity model).

Every human referenced anywhere in the HSE domain — training records, permit
workers, incident involvement, PPE issues, drill attendance — is a row here.

  - Internal employees: person_type='employee', employee_id set (unique).
    A person row is auto-created/updated by the person-sync service whenever
    an employee is created or updated (single source of truth: `employees`
    remains the payroll master; `hse_persons` is its HSE projection).
  - Contractor personnel: person_type='contractor', contractor_id set.

Hard FKs from HSE tables point at hse_persons.id — never at employees
directly — so contractor and internal staff are interchangeable everywhere.
"""
import uuid
from datetime import date

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin
from app.models.hse.common import AuditByMixin, SoftDeleteMixin, TenantMixin


class Person(UUIDMixin, TimestampMixin, TenantMixin, AuditByMixin, SoftDeleteMixin, Base):
    __tablename__ = "hse_persons"

    person_type: Mapped[str] = mapped_column(
        String(20), nullable=False, comment="employee | contractor | visitor"
    )
    employee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"),
        nullable=True, comment="Set iff person_type=employee",
    )
    contractor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_contractors.id", ondelete="RESTRICT"),
        nullable=True, comment="Set iff person_type=contractor",
    )

    # Identity snapshot (synced from employees for internal staff)
    person_number: Mapped[str] = mapped_column(
        String(30), nullable=False, comment="EMP-001 for employees / CW-001 for contractor workers"
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    job_title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    department: Mapped[str | None] = mapped_column(String(100), nullable=True)
    id_number: Mapped[str | None] = mapped_column(
        String(30), nullable=True, comment="Iqama / national ID (contractor workers)"
    )
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    email: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # HSE context
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_sites.id", ondelete="SET NULL"), nullable=True,
        comment="Primary work site",
    )
    supervisor_person_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hse_persons.id", ondelete="SET NULL"), nullable=True
    )
    medical_fitness_expiry: Mapped[date | None] = mapped_column(
        Date, nullable=True, comment="Fitness-to-work certificate expiry (where applicable)"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "person_number", name="uq_hse_persons_number"),
        # person_type must match the populated link column
        CheckConstraint(
            "(person_type = 'employee' AND employee_id IS NOT NULL) OR "
            "(person_type = 'contractor' AND contractor_id IS NOT NULL) OR "
            "(person_type = 'visitor')",
            name="ck_hse_persons_type_link",
        ),
        # one person row per employee (partial unique — NULLs excluded)
        Index("ux_hse_persons_employee", "employee_id", unique=True,
              postgresql_where=text("employee_id IS NOT NULL")),
        Index("ix_hse_persons_tenant", "tenant_id", "id"),
        Index("ix_hse_persons_contractor", "tenant_id", "contractor_id"),
        Index("ix_hse_persons_name", "tenant_id", "full_name"),
    )

    def __repr__(self) -> str:
        return f"<Person {self.person_number} – {self.full_name}>"
