"""
PHEHSE 360 — person schemas.

PersonCreate only accepts contractor/visitor: employee persons are projected
from `employees` by the person-sync service, never created through the API.
"""
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PersonCreate(BaseModel):
    person_type: Literal["contractor", "visitor"]
    contractor_id: uuid.UUID | None = None
    person_number: str | None = Field(None, min_length=1, max_length=30)
    full_name: str = Field(min_length=1, max_length=200)
    job_title: str | None = Field(None, max_length=100)
    department: str | None = Field(None, max_length=100)
    id_number: str | None = Field(None, max_length=30)
    phone: str | None = Field(None, max_length=20)
    email: str | None = Field(None, max_length=200)
    site_id: uuid.UUID | None = None
    supervisor_person_id: uuid.UUID | None = None
    medical_fitness_expiry: date | None = None


class PersonUpdate(BaseModel):
    contractor_id: uuid.UUID | None = None
    full_name: str | None = Field(None, min_length=1, max_length=200)
    job_title: str | None = Field(None, max_length=100)
    department: str | None = Field(None, max_length=100)
    id_number: str | None = Field(None, max_length=30)
    phone: str | None = Field(None, max_length=20)
    email: str | None = Field(None, max_length=200)
    site_id: uuid.UUID | None = None
    supervisor_person_id: uuid.UUID | None = None
    medical_fitness_expiry: date | None = None
    is_active: bool | None = None


class PersonRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    person_type: str
    employee_id: uuid.UUID | None
    contractor_id: uuid.UUID | None
    person_number: str
    full_name: str
    job_title: str | None
    department: str | None
    id_number: str | None
    phone: str | None
    email: str | None
    site_id: uuid.UUID | None
    supervisor_person_id: uuid.UUID | None
    medical_fitness_expiry: date | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
