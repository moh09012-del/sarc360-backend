"""PHEHSE 360 — environmental schemas: aspects/impacts, waste, monitoring."""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.api_conventions import Page


# ── Aspects / impacts ────────────────────────────────────────────────────────
class EnvironmentalAspectBase(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    aspect: str = Field(min_length=1, max_length=300)
    impact: str = Field(min_length=1, max_length=300)
    activity_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    condition: Literal["normal", "abnormal", "emergency"] = "normal"
    significance_score: int | None = None
    is_significant: bool = False
    controls: str | None = None
    legal_requirements: str | None = None


class EnvironmentalAspectCreate(EnvironmentalAspectBase):
    pass


class EnvironmentalAspectUpdate(BaseModel):
    aspect: str | None = Field(None, min_length=1, max_length=300)
    impact: str | None = Field(None, min_length=1, max_length=300)
    activity_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    condition: Literal["normal", "abnormal", "emergency"] | None = None
    significance_score: int | None = None
    is_significant: bool | None = None
    controls: str | None = None
    legal_requirements: str | None = None
    status: Literal["active", "inactive"] | None = None


class EnvironmentalAspectRead(EnvironmentalAspectBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime


# ── Waste records ────────────────────────────────────────────────────────────
class WasteRecordBase(BaseModel):
    record_date: date
    waste_type: str = Field(min_length=1, max_length=60)
    waste_stream: str | None = Field(None, max_length=100)
    quantity: Decimal = Field(ge=0)
    unit: Literal["kg", "ton", "m3", "drum"] = "kg"
    disposal_method: Literal["landfill", "recycling", "incineration", "treatment", "reuse"] | None = None
    disposal_contractor_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    manifest_document_id: uuid.UUID | None = None
    notes: str | None = None


class WasteRecordCreate(WasteRecordBase):
    pass


class WasteRecordUpdate(BaseModel):
    record_date: date | None = None
    waste_type: str | None = Field(None, min_length=1, max_length=60)
    waste_stream: str | None = None
    quantity: Decimal | None = Field(None, ge=0)
    unit: Literal["kg", "ton", "m3", "drum"] | None = None
    disposal_method: Literal["landfill", "recycling", "incineration", "treatment", "reuse"] | None = None
    disposal_contractor_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    manifest_document_id: uuid.UUID | None = None
    notes: str | None = None


class WasteRecordRead(WasteRecordBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class WasteTotalRow(BaseModel):
    waste_type: str
    total_quantity: Decimal


class WasteRecordPage(Page[WasteRecordRead]):
    """Standard page envelope + per-waste_type quantity totals for the filtered set."""

    totals: list[WasteTotalRow] = []


# ── Environmental monitoring ─────────────────────────────────────────────────
class MonitoringBase(BaseModel):
    parameter: str = Field(min_length=1, max_length=60)
    measured_at: datetime
    value: Decimal
    unit: str = Field(min_length=1, max_length=30)
    limit_value: Decimal | None = None
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    measured_by: str | None = Field(None, max_length=200)
    notes: str | None = None


class MonitoringCreate(MonitoringBase):
    pass


class MonitoringUpdate(BaseModel):
    parameter: str | None = Field(None, min_length=1, max_length=60)
    measured_at: datetime | None = None
    value: Decimal | None = None
    unit: str | None = Field(None, min_length=1, max_length=30)
    limit_value: Decimal | None = None
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    measured_by: str | None = None
    notes: str | None = None


class MonitoringRead(MonitoringBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    within_limit: bool | None
    created_at: datetime
    updated_at: datetime
