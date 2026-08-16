"""
PHEHSE 360 — safety observation schemas (mobile-first single screen).
Pattern: XCreate → XRead (from_attributes + server fields).

Status changes only via /transitions/{action}; raising an action moves the
observation open → actioned server-side.
"""
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ObservationType = Literal["positive", "unsafe_act", "unsafe_condition", "improvement"]
ObservationTransitionAction = Literal["close"]


class ObservationCreate(BaseModel):
    observation_type: ObservationType
    category: str | None = Field(
        None, max_length=60, description="hse_lookup_values kind=observation_category code"
    )
    description: str = Field(min_length=1)
    observed_at: datetime | None = None  # server default: now
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    activity_id: uuid.UUID | None = None
    contractor_id: uuid.UUID | None = None
    observed_person_id: uuid.UUID | None = None
    risk_id: uuid.UUID | None = None
    immediate_action: str | None = None
    photo_document_id: uuid.UUID | None = None


class ObservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    observation_number: str
    observation_type: str
    category: str | None
    description: str
    observed_at: datetime
    site_id: uuid.UUID | None
    location_id: uuid.UUID | None
    activity_id: uuid.UUID | None
    contractor_id: uuid.UUID | None
    observed_person_id: uuid.UUID | None
    risk_id: uuid.UUID | None
    reported_by: uuid.UUID | None
    immediate_action: str | None
    photo_document_id: uuid.UUID | None
    status: str
    created_at: datetime
    updated_at: datetime


class ObservationActionCreate(BaseModel):
    """Corrective action raised from an observation — the source comes from the URL."""

    title: str = Field(min_length=3, max_length=300)
    description: str | None = None
    action_type: Literal["corrective", "preventive", "improvement"] = "corrective"
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    owner_user_id: uuid.UUID | None = None
    owner_person_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    due_date: date


class TransitionRequest(BaseModel):
    notes: str | None = None
