"""PHEHSE 360 — incident management schemas."""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


# ── Incident categories (config) ─────────────────────────────────────────────
class IncidentCategoryBase(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=150)
    is_recordable: bool = False
    is_near_miss: bool = False
    is_lost_time: bool = False
    severity_weight: int = Field(1, ge=1)
    is_active: bool = True


class IncidentCategoryCreate(IncidentCategoryBase):
    pass


class IncidentCategoryUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=150)
    is_recordable: bool | None = None
    is_near_miss: bool | None = None
    is_lost_time: bool | None = None
    severity_weight: int | None = Field(None, ge=1)
    is_active: bool | None = None


class IncidentCategoryRead(IncidentCategoryBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


# ── Incidents ────────────────────────────────────────────────────────────────
class IncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    description: str = Field(min_length=3)
    category_id: uuid.UUID
    severity: int = Field(1, ge=1, le=5)
    occurred_at: datetime
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    activity_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    contractor_id: uuid.UUID | None = None
    asset_id: uuid.UUID | None = None
    permit_id: uuid.UUID | None = None
    risk_id: uuid.UUID | None = None
    immediate_actions: str | None = None
    lost_days: int = Field(0, ge=0)
    restricted_days: int = Field(0, ge=0)
    potential_severity: int | None = Field(None, ge=1, le=5)
    estimated_cost: Decimal | None = Field(None, ge=0)
    lessons_learned: str | None = None


class IncidentQuickCreate(BaseModel):
    """Mobile 2-step quick report — the bare minimum, rest defaults."""

    title: str = Field(min_length=3, max_length=300)
    description: str = Field(min_length=3)
    category_id: uuid.UUID
    occurred_at: datetime
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None


class IncidentUpdate(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=300)
    description: str | None = Field(None, min_length=3)
    category_id: uuid.UUID | None = None
    severity: int | None = Field(None, ge=1, le=5)
    occurred_at: datetime | None = None
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    activity_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    contractor_id: uuid.UUID | None = None
    asset_id: uuid.UUID | None = None
    permit_id: uuid.UUID | None = None
    risk_id: uuid.UUID | None = None
    immediate_actions: str | None = None
    lost_days: int | None = Field(None, ge=0)
    restricted_days: int | None = Field(None, ge=0)
    potential_severity: int | None = Field(None, ge=1, le=5)
    estimated_cost: Decimal | None = Field(None, ge=0)
    lessons_learned: str | None = None


class IncidentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    incident_number: str
    title: str
    description: str
    category_id: uuid.UUID
    severity: int
    occurred_at: datetime
    reported_at: datetime | None
    reported_by: uuid.UUID | None
    site_id: uuid.UUID | None
    location_id: uuid.UUID | None
    activity_id: uuid.UUID | None
    project_id: uuid.UUID | None
    contractor_id: uuid.UUID | None
    asset_id: uuid.UUID | None
    permit_id: uuid.UUID | None
    risk_id: uuid.UUID | None
    immediate_actions: str | None
    lost_days: int
    restricted_days: int
    is_recordable: bool
    potential_severity: int | None
    estimated_cost: Decimal | None
    lessons_learned: str | None
    status: str
    closed_at: datetime | None
    closed_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


# ── Involved persons ─────────────────────────────────────────────────────────
class IncidentPersonCreate(BaseModel):
    person_id: uuid.UUID
    role: Literal["injured", "witness", "involved", "first_aider"] = "involved"
    injury_classification: Literal["fatality", "lti", "rwc", "mtc", "fac", "none"] | None = None
    injury_type: str | None = Field(None, max_length=100)
    body_part: str | None = Field(None, max_length=100)
    return_to_work_date: date | None = None
    statement: str | None = None

    @model_validator(mode="after")
    def _injury_fields_for_injured_only(self) -> "IncidentPersonCreate":
        if self.role == "injured" and self.injury_classification is None:
            raise ValueError("injury_classification is required when role=injured")
        if self.role != "injured" and self.injury_classification is not None:
            raise ValueError("injury_classification applies to role=injured only")
        return self


class IncidentPersonRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    incident_id: uuid.UUID
    person_id: uuid.UUID
    role: str
    injury_classification: str | None
    injury_type: str | None
    body_part: str | None
    return_to_work_date: date | None
    statement: str | None
    created_at: datetime
    # joined identity snapshot (populated by the router)
    person_number: str | None = None
    full_name: str | None = None


# ── Investigation ────────────────────────────────────────────────────────────
class InvestigationUpdate(BaseModel):
    lead_investigator_user_id: uuid.UUID | None = None
    team: str | None = None
    methodology: Literal["5_whys", "fishbone", "taproot", "other"] | None = None
    root_cause_category: str | None = Field(None, max_length=60)
    root_causes: str | None = None
    contributing_factors: str | None = None
    findings: str | None = None
    status: Literal["open", "completed"] | None = None


class InvestigationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    incident_id: uuid.UUID
    lead_investigator_user_id: uuid.UUID | None
    team: str | None
    methodology: str | None
    root_cause_category: str | None
    root_causes: str | None
    contributing_factors: str | None
    findings: str | None
    started_at: datetime | None
    completed_at: datetime | None
    status: str
    created_at: datetime
    updated_at: datetime


class InvestigationCauseCreate(BaseModel):
    level: Literal["immediate", "underlying", "root"]
    category_code: str | None = Field(None, max_length=60)
    description: str = Field(min_length=3)


class InvestigationCauseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    investigation_id: uuid.UUID
    level: str
    category_code: str | None
    description: str
    created_at: datetime


class IncidentTransitionBody(BaseModel):
    notes: str | None = None
    reason: str | None = None
