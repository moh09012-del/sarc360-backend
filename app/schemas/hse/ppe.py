"""PHEHSE 360 — PPE schemas."""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ── Items ────────────────────────────────────────────────────────────────────
class PPEItemBase(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    category: Literal["head", "eye", "hand", "foot", "fall", "respiratory", "body", "hearing"] | None = None
    standard: str | None = Field(None, max_length=100)
    lifespan_months: int | None = Field(None, ge=1, le=240)
    unit_cost: Decimal | None = Field(None, ge=0)
    stock_quantity: int = Field(0, ge=0)
    min_stock: int = Field(0, ge=0)


class PPEItemCreate(PPEItemBase):
    pass


class PPEItemUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    category: Literal["head", "eye", "hand", "foot", "fall", "respiratory", "body", "hearing"] | None = None
    standard: str | None = None
    lifespan_months: int | None = Field(None, ge=1, le=240)
    unit_cost: Decimal | None = Field(None, ge=0)
    stock_quantity: int | None = Field(None, ge=0)
    min_stock: int | None = Field(None, ge=0)
    status: Literal["active", "inactive"] | None = None


class PPEItemRead(PPEItemBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime


# ── Requirements ─────────────────────────────────────────────────────────────
class PPERequirementBase(BaseModel):
    ppe_item_id: uuid.UUID
    requirement_type: Literal["job_title", "activity"]
    job_title: str | None = Field(None, max_length=100)
    activity_id: uuid.UUID | None = None
    is_active: bool = True


class PPERequirementCreate(PPERequirementBase):
    pass


class PPERequirementUpdate(BaseModel):
    requirement_type: Literal["job_title", "activity"] | None = None
    job_title: str | None = Field(None, max_length=100)
    activity_id: uuid.UUID | None = None
    is_active: bool | None = None


class PPERequirementRead(PPERequirementBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


# ── Issues ───────────────────────────────────────────────────────────────────
class PPEIssueCreate(BaseModel):
    ppe_item_id: uuid.UUID
    person_id: uuid.UUID
    issue_date: date | None = None  # defaults to today server-side
    quantity: int = Field(1, ge=1)
    condition: Literal["new", "good", "worn", "damaged"] | None = None
    notes: str | None = None


class PPEIssueRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    ppe_item_id: uuid.UUID
    person_id: uuid.UUID
    issue_date: date
    quantity: int
    replacement_due: date | None
    returned_date: date | None
    condition: str | None
    notes: str | None
    status: str
    created_at: datetime
    updated_at: datetime
