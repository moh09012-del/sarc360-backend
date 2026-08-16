"""
PHEHSE 360 — master data schemas.
Pattern: XBase (shared validated fields) → XCreate → XUpdate (all optional)
→ XRead (from_attributes + server fields).
"""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ── Sites ────────────────────────────────────────────────────────────────────
class SiteBase(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    site_type: Literal["plant", "project_site", "office", "camp", "warehouse"] | None = None
    city: str | None = Field(None, max_length=100)
    project_id: uuid.UUID | None = None
    manager_user_id: uuid.UUID | None = None


class SiteCreate(SiteBase):
    pass


class SiteUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    site_type: Literal["plant", "project_site", "office", "camp", "warehouse"] | None = None
    city: str | None = None
    project_id: uuid.UUID | None = None
    manager_user_id: uuid.UUID | None = None
    status: Literal["active", "inactive"] | None = None


class SiteRead(SiteBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime


# ── Locations ────────────────────────────────────────────────────────────────
class LocationBase(BaseModel):
    site_id: uuid.UUID
    parent_id: uuid.UUID | None = None
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    location_type: str | None = Field(None, max_length=40)
    description: str | None = None


class LocationCreate(LocationBase):
    pass


class LocationUpdate(BaseModel):
    parent_id: uuid.UUID | None = None
    name: str | None = None
    location_type: str | None = None
    description: str | None = None
    status: Literal["active", "inactive"] | None = None


class LocationRead(LocationBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime


# ── Departments ──────────────────────────────────────────────────────────────
class DepartmentBase(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    manager_user_id: uuid.UUID | None = None


class DepartmentCreate(DepartmentBase):
    pass


class DepartmentUpdate(BaseModel):
    name: str | None = None
    manager_user_id: uuid.UUID | None = None
    is_active: bool | None = None


class DepartmentRead(DepartmentBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ── Activities ───────────────────────────────────────────────────────────────
class ActivityBase(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    category: str | None = Field(None, max_length=60)
    description: str | None = None
    is_high_risk: bool = False
    requires_permit: bool = False
    default_permit_type_id: uuid.UUID | None = None


class ActivityCreate(ActivityBase):
    pass


class ActivityUpdate(BaseModel):
    name: str | None = None
    category: str | None = None
    description: str | None = None
    is_high_risk: bool | None = None
    requires_permit: bool | None = None
    default_permit_type_id: uuid.UUID | None = None
    status: Literal["active", "inactive"] | None = None


class ActivityRead(ActivityBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime


# ── Assets ───────────────────────────────────────────────────────────────────
class AssetBase(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    asset_type: str | None = Field(None, max_length=60)
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    serial_number: str | None = Field(None, max_length=100)
    certification_expiry: date | None = None
    next_inspection_date: date | None = None


class AssetCreate(AssetBase):
    pass


class AssetUpdate(BaseModel):
    name: str | None = None
    asset_type: str | None = None
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    serial_number: str | None = None
    certification_expiry: date | None = None
    next_inspection_date: date | None = None
    status: Literal["in_service", "out_of_service", "quarantined", "retired"] | None = None


class AssetRead(AssetBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime


# ── Contractors ──────────────────────────────────────────────────────────────
class ContractorBase(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=300)
    cr_number: str | None = Field(None, max_length=30)
    contact_name: str | None = Field(None, max_length=200)
    contact_phone: str | None = Field(None, max_length=30)
    contact_email: str | None = Field(None, max_length=200)
    scope_of_work: str | None = None
    prequalification_status: Literal["pending", "approved", "conditional", "rejected", "expired"] = "pending"
    prequalification_expiry: date | None = None
    insurance_expiry: date | None = None


class ContractorCreate(ContractorBase):
    pass


class ContractorUpdate(BaseModel):
    name: str | None = None
    cr_number: str | None = None
    contact_name: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    scope_of_work: str | None = None
    prequalification_status: Literal["pending", "approved", "conditional", "rejected", "expired"] | None = None
    prequalification_expiry: date | None = None
    insurance_expiry: date | None = None
    status: Literal["active", "suspended", "blacklisted", "inactive"] | None = None


class ContractorRead(ContractorBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    performance_score: Decimal | None
    status: str
    created_at: datetime
    updated_at: datetime


# ── Contractor evaluations ───────────────────────────────────────────────────
class ContractorEvaluationCreate(BaseModel):
    contractor_id: uuid.UUID
    period_year: int = Field(ge=2000, le=2100)
    period_quarter: int | None = Field(None, ge=1, le=4)
    safety_score: Decimal = Field(ge=0, le=100)
    quality_score: Decimal | None = Field(None, ge=0, le=100)
    documentation_score: Decimal | None = Field(None, ge=0, le=100)
    overall_score: Decimal = Field(ge=0, le=100)
    comments: str | None = None


class ContractorEvaluationRead(ContractorEvaluationCreate):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    evaluated_by: uuid.UUID | None
    created_at: datetime
