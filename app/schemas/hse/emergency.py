"""PHEHSE 360 — emergency management schemas: plans, contacts, drills."""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.hse.action import ActionPriority, ActionType


# ── Emergency plans ──────────────────────────────────────────────────────────
class EmergencyPlanBase(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    title: str = Field(min_length=1, max_length=300)
    scenario_type: str | None = Field(None, max_length=60)
    site_id: uuid.UUID | None = None
    description: str | None = None
    document_id: uuid.UUID | None = None
    owner_user_id: uuid.UUID | None = None
    review_date: date | None = None


class EmergencyPlanCreate(EmergencyPlanBase):
    pass


class EmergencyPlanUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    scenario_type: str | None = None
    site_id: uuid.UUID | None = None
    description: str | None = None
    document_id: uuid.UUID | None = None
    owner_user_id: uuid.UUID | None = None
    review_date: date | None = None
    status: Literal["active", "inactive"] | None = None


class EmergencyPlanRead(EmergencyPlanBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime


# ── Emergency contacts ───────────────────────────────────────────────────────
class EmergencyContactBase(BaseModel):
    site_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=200)
    role: str | None = Field(None, max_length=100)
    phone: str = Field(min_length=1, max_length=30)
    alternate_phone: str | None = Field(None, max_length=30)
    priority: int = Field(1, ge=1)
    is_active: bool = True


class EmergencyContactCreate(EmergencyContactBase):
    pass


class EmergencyContactUpdate(BaseModel):
    site_id: uuid.UUID | None = None
    name: str | None = Field(None, min_length=1, max_length=200)
    role: str | None = None
    phone: str | None = Field(None, min_length=1, max_length=30)
    alternate_phone: str | None = None
    priority: int | None = Field(None, ge=1)
    is_active: bool | None = None


class EmergencyContactRead(EmergencyContactBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


# ── Drills ───────────────────────────────────────────────────────────────────
class DrillCreate(BaseModel):
    plan_id: uuid.UUID | None = None
    title: str = Field(min_length=1, max_length=300)
    scenario: str | None = None
    site_id: uuid.UUID | None = None
    scheduled_date: date | None = None


class DrillUpdate(BaseModel):
    plan_id: uuid.UUID | None = None
    title: str | None = Field(None, min_length=1, max_length=300)
    scenario: str | None = None
    site_id: uuid.UUID | None = None
    scheduled_date: date | None = None


class DrillRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    drill_number: str
    plan_id: uuid.UUID | None
    title: str
    scenario: str | None
    site_id: uuid.UUID | None
    scheduled_date: date | None
    performed_at: datetime | None
    duration_minutes: int | None
    evaluation_score: Decimal | None
    evaluation_notes: str | None
    lessons_learned: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class DrillAttendanceIn(BaseModel):
    person_id: uuid.UUID
    attended: bool = True


class DrillAttendanceRead(BaseModel):
    person_id: uuid.UUID
    attended: bool
    person_number: str | None = None
    full_name: str | None = None


class DrillDetailRead(DrillRead):
    attendance: list[DrillAttendanceRead] = []


class DrillCompleteBody(BaseModel):
    performed_at: datetime | None = None
    duration_minutes: int | None = Field(None, ge=0)
    evaluation_score: Decimal | None = Field(None, ge=0, le=100)
    evaluation_notes: str | None = None
    lessons_learned: str | None = None


class DrillActionCreate(BaseModel):
    """Action raised from a drill — source is stamped server-side."""

    title: str = Field(min_length=3, max_length=300)
    description: str | None = None
    action_type: ActionType = "corrective"
    priority: ActionPriority = "medium"
    owner_user_id: uuid.UUID | None = None
    owner_person_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    due_date: date
