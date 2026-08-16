"""PHEHSE 360 — admin/config schemas: lookups, notification rules, KPI
definitions, risk matrix, manhours."""
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

NotificationRuleType = Literal[
    "training_expiring", "certification_expiring", "competency_expiring",
    "action_due_soon", "action_overdue", "permit_pending_approval",
    "risk_review_due", "document_expiring", "inspection_due",
    "compliance_review_due", "contractor_prequal_expiring",
]


# ── Lookup values ────────────────────────────────────────────────────────────
class LookupValueCreate(BaseModel):
    kind: str = Field(min_length=1, max_length=50)
    code: str = Field(min_length=1, max_length=60)
    label: str = Field(min_length=1, max_length=200)
    display_order: int = 100
    is_active: bool = True


class LookupValueUpdate(BaseModel):
    label: str | None = Field(None, min_length=1, max_length=200)
    display_order: int | None = None
    is_active: bool | None = None


class LookupValueRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    code: str
    label: str
    display_order: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ── Notification rules ───────────────────────────────────────────────────────
class NotificationRuleCreate(BaseModel):
    rule_type: NotificationRuleType
    days_before: int = Field(30, ge=0)
    notify_roles: str = Field("hse_manager", min_length=1, max_length=300)
    notify_owner: bool = True
    is_enabled: bool = True


class NotificationRuleUpdate(BaseModel):
    days_before: int | None = Field(None, ge=0)
    notify_roles: str | None = Field(None, min_length=1, max_length=300)
    notify_owner: bool | None = None
    is_enabled: bool | None = None


class NotificationRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    rule_type: str
    days_before: int
    notify_roles: str
    notify_owner: bool
    is_enabled: bool
    created_at: datetime
    updated_at: datetime


# ── KPI definitions ──────────────────────────────────────────────────────────
class KPIDefinitionBase(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    formula_key: str = Field(min_length=1, max_length=60)
    unit: str | None = Field(None, max_length=30)
    category: Literal["leading", "lagging"] = "lagging"
    direction: Literal["lower_better", "higher_better"] = "lower_better"
    target_value: Decimal | None = None
    threshold_warning: Decimal | None = None
    multiplier: Decimal | None = None
    owner_user_id: uuid.UUID | None = None
    is_enabled: bool = True
    display_order: int = 100


class KPIDefinitionCreate(KPIDefinitionBase):
    pass


class KPIDefinitionUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = None
    formula_key: str | None = Field(None, min_length=1, max_length=60)
    unit: str | None = None
    category: Literal["leading", "lagging"] | None = None
    direction: Literal["lower_better", "higher_better"] | None = None
    target_value: Decimal | None = None
    threshold_warning: Decimal | None = None
    multiplier: Decimal | None = None
    owner_user_id: uuid.UUID | None = None
    is_enabled: bool | None = None
    display_order: int | None = None


class KPIDefinitionRead(KPIDefinitionBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


# ── Risk matrix ──────────────────────────────────────────────────────────────
class RiskMatrixLevelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    min_score: int
    max_score: int
    color: str | None
    requires_approval: bool
    display_order: int


class RiskMatrixLevelUpdate(BaseModel):
    color: str | None = Field(None, max_length=20)
    requires_approval: bool | None = None
    min_score: int | None = Field(None, ge=1)
    max_score: int | None = Field(None, ge=1)


class RiskMatrixCellIn(BaseModel):
    likelihood: int = Field(ge=1, le=5)
    severity: int = Field(ge=1, le=5)
    level_name: str = Field(min_length=1, max_length=40)


class RiskMatrixCellOut(BaseModel):
    likelihood: int
    severity: int
    level_name: str | None


class RiskMatrixRead(BaseModel):
    levels: list[RiskMatrixLevelRead]
    cells: list[list[RiskMatrixCellOut]]


# ── Manhours ─────────────────────────────────────────────────────────────────
class ManhoursUpsert(BaseModel):
    site_id: uuid.UUID | None = None
    period_year: int = Field(ge=2000, le=2100)
    period_month: int = Field(ge=1, le=12)
    employee_hours: Decimal = Field(Decimal("0"), ge=0)
    contractor_hours: Decimal = Field(Decimal("0"), ge=0)


class ManhoursRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    site_id: uuid.UUID | None
    period_year: int
    period_month: int
    employee_hours: Decimal
    contractor_hours: Decimal
    source: str
    created_at: datetime
    updated_at: datetime
