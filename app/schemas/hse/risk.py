"""
PHEHSE 360 — risk register + JSA schemas.
Pattern: XBase (shared validated fields) → XCreate → XUpdate (all optional)
→ XRead (from_attributes + server fields).

Status fields never appear on Update schemas — workflow entities change
status only via /transitions/{action}.
"""
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

HierarchyLevel = Literal["elimination", "substitution", "engineering", "administrative", "ppe"]
ControlType = Literal["existing", "additional"]
ControlStatus = Literal["in_place", "planned", "implemented", "ineffective"]

RiskTransitionAction = Literal["under_review", "accepted", "closed", "open"]
JSATransitionAction = Literal["submit", "approve", "reject", "archive", "expire"]


# ── Hazards ──────────────────────────────────────────────────────────────────
class HazardBase(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    category: Literal[
        "physical", "chemical", "biological", "ergonomic", "psychosocial", "environmental"
    ] | None = None
    description: str | None = None


class HazardCreate(HazardBase):
    pass


class HazardUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    category: Literal[
        "physical", "chemical", "biological", "ergonomic", "psychosocial", "environmental"
    ] | None = None
    description: str | None = None
    status: Literal["active", "inactive"] | None = None


class HazardRead(HazardBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime


# ── Risks ────────────────────────────────────────────────────────────────────
class RiskBase(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = None
    hazard_id: uuid.UUID | None = None
    activity_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    cause: str | None = None
    consequence: str | None = None
    initial_likelihood: int = Field(ge=1, le=5)
    initial_severity: int = Field(ge=1, le=5)
    residual_likelihood: int | None = Field(None, ge=1, le=5)
    residual_severity: int | None = Field(None, ge=1, le=5)
    owner_user_id: uuid.UUID | None = None
    review_date: date | None = None


class RiskCreate(RiskBase):
    pass


class RiskUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    description: str | None = None
    hazard_id: uuid.UUID | None = None
    activity_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    cause: str | None = None
    consequence: str | None = None
    initial_likelihood: int | None = Field(None, ge=1, le=5)
    initial_severity: int | None = Field(None, ge=1, le=5)
    residual_likelihood: int | None = Field(None, ge=1, le=5)
    residual_severity: int | None = Field(None, ge=1, le=5)
    owner_user_id: uuid.UUID | None = None
    review_date: date | None = None
    last_reviewed_at: date | None = None


class RiskRead(RiskBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    risk_number: str
    initial_score: int
    residual_score: int | None
    initial_level: str | None = None
    residual_level: str | None = None
    last_reviewed_at: date | None
    status: str
    created_at: datetime
    updated_at: datetime


# ── Risk controls ────────────────────────────────────────────────────────────
class RiskControlCreate(BaseModel):
    description: str = Field(min_length=1)
    hierarchy_level: HierarchyLevel
    control_type: ControlType = "existing"
    responsible_user_id: uuid.UUID | None = None
    status: ControlStatus = "in_place"


class RiskControlUpdate(BaseModel):
    description: str | None = Field(None, min_length=1)
    hierarchy_level: HierarchyLevel | None = None
    control_type: ControlType | None = None
    responsible_user_id: uuid.UUID | None = None
    status: ControlStatus | None = None


class RiskControlRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    risk_id: uuid.UUID
    description: str
    hierarchy_level: str
    control_type: str
    responsible_user_id: uuid.UUID | None
    status: str
    created_at: datetime
    updated_at: datetime


# ── Risk links ───────────────────────────────────────────────────────────────
class RiskPPELinkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    risk_id: uuid.UUID
    ppe_item_id: uuid.UUID
    created_at: datetime


class RiskTrainingLinkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    risk_id: uuid.UUID
    course_id: uuid.UUID
    created_at: datetime


# ── Risk 360° view ───────────────────────────────────────────────────────────
class PPEItemSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    name: str
    category: str | None


class CourseSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    title: str
    category: str | None


class ActionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    action_number: str
    title: str
    action_type: str
    priority: str
    status: str
    due_date: date
    owner_user_id: uuid.UUID | None


class IncidentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    incident_number: str
    title: str
    severity: int
    status: str
    occurred_at: datetime


class RiskFullRead(RiskRead):
    hazard_name: str | None = None
    activity_name: str | None = None
    site_name: str | None = None
    location_name: str | None = None
    controls: list[RiskControlRead] = []
    ppe_items: list[PPEItemSummary] = []
    training_courses: list[CourseSummary] = []
    open_actions: list[ActionSummary] = []
    incidents: list[IncidentSummary] = []


# ── Transitions ──────────────────────────────────────────────────────────────
class TransitionRequest(BaseModel):
    notes: str | None = None


# ── JSA ──────────────────────────────────────────────────────────────────────
class JSABase(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    activity_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    review_date: date | None = None


class JSACreate(JSABase):
    pass


class JSAUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    activity_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    review_date: date | None = None


class JSARead(JSABase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    jsa_number: str
    prepared_by: uuid.UUID | None
    approved_by: uuid.UUID | None
    approved_at: date | None
    status: str
    created_at: datetime
    updated_at: datetime


class JSAStepIn(BaseModel):
    step_no: int = Field(ge=1)
    task_description: str = Field(min_length=1)
    hazards: str | None = None
    hazard_id: uuid.UUID | None = None
    risk_id: uuid.UUID | None = None
    controls: str | None = None


class JSAStepRead(JSAStepIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    jsa_id: uuid.UUID


class JSADetailRead(JSARead):
    steps: list[JSAStepRead] = []


# ── JSA prefill ──────────────────────────────────────────────────────────────
class JSAPrefillSuggestion(BaseModel):
    risk_id: uuid.UUID
    risk_number: str
    title: str
    hazard_name: str | None
    controls: list[str]


class JSAPrefillRead(BaseModel):
    activity_id: uuid.UUID
    activity_name: str
    suggestions: list[JSAPrefillSuggestion]
