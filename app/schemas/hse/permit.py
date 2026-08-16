"""PHEHSE 360 — permit schemas."""
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ── Permit types (config) ────────────────────────────────────────────────────
class PermitTypeBase(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    requires_gas_test: bool = False
    requires_isolation: bool = False
    requires_jsa: bool = True
    default_validity_hours: int = Field(12, ge=1, le=720)
    gas_test_interval_hours: int | None = Field(None, ge=1, le=168)
    o2_min_pct: Decimal | None = None
    o2_max_pct: Decimal | None = None
    lel_max_pct: Decimal | None = None
    h2s_max_ppm: Decimal | None = None
    co_max_ppm: Decimal | None = None
    approval_levels: int = Field(1, ge=1, le=5)
    color: str | None = Field(None, max_length=20)


class PermitTypeCreate(PermitTypeBase):
    pass


class PermitTypeUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    requires_gas_test: bool | None = None
    requires_isolation: bool | None = None
    requires_jsa: bool | None = None
    default_validity_hours: int | None = Field(None, ge=1, le=720)
    gas_test_interval_hours: int | None = Field(None, ge=1, le=168)
    o2_min_pct: Decimal | None = None
    o2_max_pct: Decimal | None = None
    lel_max_pct: Decimal | None = None
    h2s_max_ppm: Decimal | None = None
    co_max_ppm: Decimal | None = None
    approval_levels: int | None = Field(None, ge=1, le=5)
    color: str | None = None
    status: Literal["active", "inactive"] | None = None


class PermitTypeRead(PermitTypeBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime


# ── Permits ──────────────────────────────────────────────────────────────────
class PermitCreate(BaseModel):
    permit_type_id: uuid.UUID
    title: str = Field(min_length=3, max_length=300)
    description: str | None = None
    activity_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    contractor_id: uuid.UUID | None = None
    jsa_id: uuid.UUID | None = None
    risk_id: uuid.UUID | None = None
    receiver_person_id: uuid.UUID | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    precautions: str | None = None
    isolation_details: str | None = None


class PermitUpdate(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=300)
    description: str | None = None
    activity_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    contractor_id: uuid.UUID | None = None
    jsa_id: uuid.UUID | None = None
    risk_id: uuid.UUID | None = None
    receiver_person_id: uuid.UUID | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    precautions: str | None = None
    isolation_details: str | None = None


class PermitRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    permit_number: str
    permit_type_id: uuid.UUID
    title: str
    description: str | None
    activity_id: uuid.UUID | None
    site_id: uuid.UUID | None
    location_id: uuid.UUID | None
    project_id: uuid.UUID | None
    contractor_id: uuid.UUID | None
    jsa_id: uuid.UUID | None
    risk_id: uuid.UUID | None
    requested_by: uuid.UUID | None
    receiver_person_id: uuid.UUID | None
    issuer_user_id: uuid.UUID | None
    valid_from: datetime | None
    valid_to: datetime | None
    precautions: str | None
    isolation_details: str | None
    gas_test_required: bool
    status: str
    suspension_reason: str | None
    receiver_signed_at: datetime | None
    closed_at: datetime | None
    closure_notes: str | None
    created_at: datetime
    updated_at: datetime


class PermitWorkerIn(BaseModel):
    person_id: uuid.UUID
    role_in_permit: Literal["worker", "fire_watch", "standby", "gas_tester", "supervisor"] = "worker"


class PermitWorkerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    person_id: uuid.UUID
    role_in_permit: str | None
    competency_verified: bool | None
    verification_notes: str | None


class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    comments: str | None = None


class GasTestCreate(BaseModel):
    tested_at: datetime | None = None
    tested_by_person_id: uuid.UUID | None = None
    oxygen_pct: Decimal | None = Field(None, ge=0, le=100)
    lel_pct: Decimal | None = Field(None, ge=0, le=100)
    h2s_ppm: Decimal | None = Field(None, ge=0)
    co_ppm: Decimal | None = Field(None, ge=0)
    other_readings: str | None = None


class GasTestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    tested_at: datetime
    tested_by_person_id: uuid.UUID | None
    oxygen_pct: Decimal | None
    lel_pct: Decimal | None
    h2s_ppm: Decimal | None
    co_ppm: Decimal | None
    other_readings: str | None
    result: str


class IsolationCreate(BaseModel):
    isolation_point: str = Field(min_length=1, max_length=200)
    isolation_type: Literal["electrical", "mechanical", "process", "instrument"] | None = None
    applied_by_person_id: uuid.UUID | None = None
    notes: str | None = None


class IsolationUpdate(BaseModel):
    action: Literal["apply", "remove"]
    notes: str | None = None


class IsolationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    isolation_point: str
    isolation_type: str | None
    applied_at: datetime | None
    applied_by_person_id: uuid.UUID | None
    removed_at: datetime | None
    removal_verified_by: uuid.UUID | None
    notes: str | None


class TransitionBody(BaseModel):
    notes: str | None = None
    reason: str | None = None
    override: bool = False
