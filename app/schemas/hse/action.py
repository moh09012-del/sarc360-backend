"""PHEHSE 360 — central CAPA engine schemas: actions + findings."""
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ActionSourceType = Literal[
    "incident", "inspection", "audit", "observation", "risk",
    "compliance", "management_review", "drill", "other",
]
ActionPriority = Literal["low", "medium", "high", "critical"]
ActionType = Literal["corrective", "preventive", "improvement"]


# ── Actions ──────────────────────────────────────────────────────────────────
class ActionCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    description: str | None = None
    source_type: ActionSourceType = "other"
    source_id: uuid.UUID | None = None
    finding_id: uuid.UUID | None = None
    action_type: ActionType = "corrective"
    priority: ActionPriority = "medium"
    owner_user_id: uuid.UUID | None = None
    owner_person_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    due_date: date


class ActionUpdate(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=300)
    description: str | None = None
    priority: ActionPriority | None = None
    due_date: date | None = None
    owner_user_id: uuid.UUID | None = None
    owner_person_id: uuid.UUID | None = None


class ActionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    action_number: str
    title: str
    description: str | None
    source_type: str
    source_id: uuid.UUID | None
    finding_id: uuid.UUID | None
    action_type: str
    priority: str
    owner_user_id: uuid.UUID | None
    owner_person_id: uuid.UUID | None
    site_id: uuid.UUID | None
    due_date: date
    status: str
    completed_at: datetime | None
    completion_notes: str | None
    verified_by: uuid.UUID | None
    verified_at: datetime | None
    verification_notes: str | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    is_overdue: bool = False  # computed, never stored


class ActionTransitionBody(BaseModel):
    completion_notes: str | None = None
    verification_notes: str | None = None
    notes: str | None = None
    reason: str | None = None


# ── Findings ─────────────────────────────────────────────────────────────────
class FindingCreate(BaseModel):
    source_type: Literal["inspection", "audit"]
    source_id: uuid.UUID
    classification: Literal["nc_major", "nc_minor", "observation", "ofi"]
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    description: str = Field(min_length=3)
    requirement_ref: str | None = Field(None, max_length=200)
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None


class FindingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    finding_number: str
    source_type: str
    source_id: uuid.UUID
    classification: str
    severity: str
    description: str
    requirement_ref: str | None
    site_id: uuid.UUID | None
    location_id: uuid.UUID | None
    status: str
    created_at: datetime
    updated_at: datetime


class FindingActionCreate(BaseModel):
    """Action raised against a finding — source is inherited from the finding."""

    title: str = Field(min_length=3, max_length=300)
    description: str | None = None
    action_type: ActionType = "corrective"
    priority: ActionPriority = "medium"
    owner_user_id: uuid.UUID | None = None
    owner_person_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    due_date: date


class FindingTransitionBody(BaseModel):
    verification_notes: str | None = None
    notes: str | None = None
