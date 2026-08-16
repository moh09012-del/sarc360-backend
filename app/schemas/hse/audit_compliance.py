"""
PHEHSE 360 — audit management + compliance register schemas.
Pattern: XBase (shared validated fields) → XCreate → XUpdate (all optional)
→ XRead (from_attributes + server fields).

Audit status moves only via /transitions/{action}; a requirement's
compliance_status is set only via /evaluate.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AuditType = Literal["internal", "external", "contractor", "system"]
AuditTransitionAction = Literal["start", "report", "close", "cancel"]
ChecklistResult = Literal["pending", "conform", "nc_major", "nc_minor", "observation", "na"]
ComplianceEvaluationStatus = Literal[
    "compliant", "partial", "non_compliant", "not_applicable", "needs_verification"
]


# ── Audits ───────────────────────────────────────────────────────────────────
class AuditBase(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    audit_type: AuditType = "internal"
    standard_id: uuid.UUID | None = None
    scope: str | None = None
    site_id: uuid.UUID | None = None
    contractor_id: uuid.UUID | None = None
    lead_auditor_user_id: uuid.UUID | None = None
    auditors: str | None = None
    planned_date: date | None = None


class AuditCreate(AuditBase):
    pass


class AuditUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    audit_type: AuditType | None = None
    standard_id: uuid.UUID | None = None
    scope: str | None = None
    site_id: uuid.UUID | None = None
    contractor_id: uuid.UUID | None = None
    lead_auditor_user_id: uuid.UUID | None = None
    auditors: str | None = None
    planned_date: date | None = None
    performed_date: date | None = None
    summary: str | None = None


class AuditRead(AuditBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    audit_number: str
    performed_date: date | None
    score_pct: Decimal | None
    summary: str | None
    status: str
    created_at: datetime
    updated_at: datetime


# ── Audit checklist ──────────────────────────────────────────────────────────
class AuditChecklistItemIn(BaseModel):
    item_no: int = Field(ge=1)
    requirement: str = Field(min_length=1)
    clause_ref: str | None = Field(None, max_length=60)


class AuditChecklistItemRead(AuditChecklistItemIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    audit_id: uuid.UUID
    result: str
    notes: str | None


class AuditChecklistResultIn(BaseModel):
    result: ChecklistResult
    notes: str | None = None


class AuditDetailRead(AuditRead):
    checklist: list[AuditChecklistItemRead] = []


class AuditFindingIn(BaseModel):
    """Finding raised on an audit — the source comes from the URL."""

    classification: Literal["nc_major", "nc_minor", "observation", "ofi"]
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    description: str = Field(min_length=3)
    requirement_ref: str | None = Field(
        None, max_length=200, description="Clause / checklist item reference"
    )
    site_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None


# ── Compliance standards ─────────────────────────────────────────────────────
class ComplianceStandardBase(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=300)
    category: Literal["iso", "regulatory", "environmental", "company", "site"] | None = None
    issuing_body: str | None = Field(None, max_length=200)
    description: str | None = None
    is_verified: bool = False


class ComplianceStandardCreate(ComplianceStandardBase):
    pass


class ComplianceStandardUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=300)
    category: Literal["iso", "regulatory", "environmental", "company", "site"] | None = None
    issuing_body: str | None = Field(None, max_length=200)
    description: str | None = None
    is_verified: bool | None = None
    status: Literal["active", "inactive"] | None = None


class ComplianceStandardRead(ComplianceStandardBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime


# ── Compliance requirements ──────────────────────────────────────────────────
class ComplianceRequirementBase(BaseModel):
    standard_id: uuid.UUID
    clause_ref: str | None = Field(None, max_length=60)
    title: str = Field(min_length=1, max_length=300)
    description: str | None = None
    applicability: str | None = None
    site_id: uuid.UUID | None = None
    responsible_user_id: uuid.UUID | None = None
    gap_description: str | None = None
    review_date: date | None = None


class ComplianceRequirementCreate(ComplianceRequirementBase):
    pass


class ComplianceRequirementUpdate(BaseModel):
    """All fields except compliance_status — that moves only via /evaluate."""

    standard_id: uuid.UUID | None = None
    clause_ref: str | None = Field(None, max_length=60)
    title: str | None = Field(None, min_length=1, max_length=300)
    description: str | None = None
    applicability: str | None = None
    site_id: uuid.UUID | None = None
    responsible_user_id: uuid.UUID | None = None
    gap_description: str | None = None
    review_date: date | None = None


class ComplianceRequirementRead(ComplianceRequirementBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    compliance_status: str
    last_evaluated_at: date | None
    created_at: datetime
    updated_at: datetime


class ComplianceEvaluationIn(BaseModel):
    compliance_status: ComplianceEvaluationStatus
    gap_description: str | None = None
    review_date: date | None = None


class ComplianceEvaluationRead(ComplianceRequirementRead):
    action_hint: str | None = None


class ComplianceActionCreate(BaseModel):
    """Corrective action raised from a requirement — the source comes from the URL."""

    title: str = Field(min_length=3, max_length=300)
    description: str | None = None
    action_type: Literal["corrective", "preventive", "improvement"] = "corrective"
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    owner_user_id: uuid.UUID | None = None
    owner_person_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    due_date: date


# ── Transitions ──────────────────────────────────────────────────────────────
class TransitionRequest(BaseModel):
    notes: str | None = None
