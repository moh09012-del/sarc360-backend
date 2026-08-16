"""PHEHSE 360 — training schemas."""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ── Courses ──────────────────────────────────────────────────────────────────
class TrainingCourseBase(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    title: str = Field(min_length=1, max_length=200)
    category: str | None = Field(None, max_length=60)
    description: str | None = None
    validity_months: int | None = Field(None, ge=1, le=240)
    is_mandatory: bool = False
    delivery_type: Literal["classroom", "online", "toolbox", "on_job"] | None = None
    default_provider: str | None = Field(None, max_length=200)
    duration_hours: Decimal | None = Field(None, ge=0)


class TrainingCourseCreate(TrainingCourseBase):
    pass


class TrainingCourseUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    category: str | None = None
    description: str | None = None
    validity_months: int | None = Field(None, ge=1, le=240)
    is_mandatory: bool | None = None
    delivery_type: Literal["classroom", "online", "toolbox", "on_job"] | None = None
    default_provider: str | None = None
    duration_hours: Decimal | None = Field(None, ge=0)
    status: Literal["active", "inactive"] | None = None


class TrainingCourseRead(TrainingCourseBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime


# ── Requirements ─────────────────────────────────────────────────────────────
class TrainingRequirementBase(BaseModel):
    course_id: uuid.UUID
    requirement_type: Literal["job_title", "department", "activity"]
    job_title: str | None = Field(None, max_length=100)
    department: str | None = Field(None, max_length=100)
    activity_id: uuid.UUID | None = None
    is_active: bool = True


class TrainingRequirementCreate(TrainingRequirementBase):
    pass


class TrainingRequirementUpdate(BaseModel):
    requirement_type: Literal["job_title", "department", "activity"] | None = None
    job_title: str | None = Field(None, max_length=100)
    department: str | None = Field(None, max_length=100)
    activity_id: uuid.UUID | None = None
    is_active: bool | None = None


class TrainingRequirementRead(TrainingRequirementBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


# ── Records ──────────────────────────────────────────────────────────────────
class TrainingRecordCreate(BaseModel):
    person_id: uuid.UUID
    course_id: uuid.UUID
    completed_date: date
    expiry_date: date | None = None  # override; default = completed + validity
    result: Literal["passed", "failed", "attended"] = "passed"
    score: Decimal | None = Field(None, ge=0, le=100)
    instructor: str | None = Field(None, max_length=200)
    provider: str | None = Field(None, max_length=200)
    certificate_document_id: uuid.UUID | None = None
    notes: str | None = None


class TrainingRecordUpdate(BaseModel):
    completed_date: date | None = None
    expiry_date: date | None = None
    result: Literal["passed", "failed", "attended"] | None = None
    score: Decimal | None = Field(None, ge=0, le=100)
    instructor: str | None = Field(None, max_length=200)
    provider: str | None = Field(None, max_length=200)
    certificate_document_id: uuid.UUID | None = None
    notes: str | None = None


class TrainingRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    person_id: uuid.UUID
    course_id: uuid.UUID
    completed_date: date
    expiry_date: date | None
    result: str
    score: Decimal | None
    instructor: str | None
    provider: str | None
    certificate_document_id: uuid.UUID | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
