"""
PHEHSE 360 — inspection engine schemas: templates, items, executions, responses.
Pattern: XBase (shared validated fields) → XCreate → XUpdate (all optional)
→ XRead (from_attributes + server fields).

Status fields never appear on Update schemas — inspections change status only
via /start, /complete and /transitions/{action}.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AnswerValue = Literal["ok", "not_ok", "na"]
InspectionTransitionAction = Literal["close", "cancel"]


# ── Templates ────────────────────────────────────────────────────────────────
class InspectionTemplateBase(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    category: str | None = Field(None, max_length=60)
    description: str | None = None
    frequency_days: int | None = Field(None, ge=1)


class InspectionTemplateCreate(InspectionTemplateBase):
    pass


class InspectionTemplateUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    category: str | None = Field(None, max_length=60)
    description: str | None = None
    frequency_days: int | None = Field(None, ge=1)
    status: Literal["active", "inactive"] | None = None


class InspectionTemplateRead(InspectionTemplateBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime


# ── Template items ───────────────────────────────────────────────────────────
class TemplateItemIn(BaseModel):
    item_no: int = Field(ge=1)
    question: str = Field(min_length=1)
    category: str | None = Field(None, max_length=100)
    weight: int = Field(1, ge=1)


class TemplateItemRead(TemplateItemIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    template_id: uuid.UUID


# ── Inspections ──────────────────────────────────────────────────────────────
class InspectionBase(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    template_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    asset_id: uuid.UUID | None = None
    contractor_id: uuid.UUID | None = None
    activity_id: uuid.UUID | None = None
    inspector_user_id: uuid.UUID | None = None
    inspector_person_id: uuid.UUID | None = None
    scheduled_date: date | None = None
    notes: str | None = None


class InspectionCreate(InspectionBase):
    pass


class InspectionUpdate(BaseModel):
    """Scheduling fields only — no status, no template swap after creation."""

    title: str | None = Field(None, min_length=1, max_length=300)
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    asset_id: uuid.UUID | None = None
    contractor_id: uuid.UUID | None = None
    activity_id: uuid.UUID | None = None
    inspector_user_id: uuid.UUID | None = None
    inspector_person_id: uuid.UUID | None = None
    scheduled_date: date | None = None
    notes: str | None = None


class InspectionRead(InspectionBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    inspection_number: str
    performed_at: datetime | None
    score_pct: Decimal | None
    status: str
    created_at: datetime
    updated_at: datetime


# ── Responses ────────────────────────────────────────────────────────────────
class InspectionResponseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    inspection_id: uuid.UUID
    template_item_id: uuid.UUID | None
    question: str
    answer: str
    notes: str | None
    photo_document_id: uuid.UUID | None


class InspectionDetailRead(InspectionRead):
    responses: list[InspectionResponseRead] = []


class ResponseAnswerIn(BaseModel):
    response_id: uuid.UUID
    answer: AnswerValue
    notes: str | None = None


# ── Findings ─────────────────────────────────────────────────────────────────
class InspectionFindingIn(BaseModel):
    """Finding raised on an inspection — the source comes from the URL."""

    classification: Literal["nc_major", "nc_minor", "observation", "ofi"]
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    description: str = Field(min_length=3)
    requirement_ref: str | None = Field(None, max_length=200)
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None


# ── Transitions ──────────────────────────────────────────────────────────────
class TransitionRequest(BaseModel):
    notes: str | None = None
