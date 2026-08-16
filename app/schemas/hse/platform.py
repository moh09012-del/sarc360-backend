"""PHEHSE 360 — platform schemas: documents, notifications, management review."""
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    category: str | None
    file_name: str
    content_type: str | None
    size_bytes: int | None
    version: int
    owner_user_id: uuid.UUID | None
    expiry_date: date | None
    review_date: date | None
    status: str
    created_at: datetime


class DocumentUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    category: str | None = None
    expiry_date: date | None = None
    review_date: date | None = None
    status: Literal["active", "superseded", "archived"] | None = None


class DocumentLinkIn(BaseModel):
    entity_type: str = Field(min_length=1, max_length=40)
    entity_id: uuid.UUID


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    notification_type: str
    title: str
    message: str | None
    entity_type: str | None
    entity_id: uuid.UUID | None
    is_read: bool
    created_at: datetime


class ManagementReviewCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    period_start: date
    period_end: date
    meeting_date: date | None = None
    attendees: str | None = None


class ManagementReviewUpdate(BaseModel):
    title: str | None = None
    meeting_date: date | None = None
    attendees: str | None = None
    inputs_summary: str | None = None
    decisions: str | None = None


class ManagementReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    review_number: str
    title: str
    period_start: date
    period_end: date
    meeting_date: date | None
    attendees: str | None
    inputs_summary: str | None
    decisions: str | None
    status: str
    created_at: datetime
