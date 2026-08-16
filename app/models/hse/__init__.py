"""
PHEHSE 360 — HSE domain models.

Import order matters only for readability; SQLAlchemy resolves FKs by table
name at mapper-configuration time.
"""
from app.models.hse.master import (
    Site,
    Location,
    HSEDepartment,
    Activity,
    Asset,
    Contractor,
    ContractorEvaluation,
)
from app.models.hse.person import Person
from app.models.hse.training import (
    TrainingCourse,
    TrainingRequirement,
    TrainingRecord,
    Competency,
    CompetencyRequirement,
    PersonCompetency,
)
from app.models.hse.risk import (
    Hazard,
    Risk,
    RiskControl,
    RiskPPELink,
    RiskTrainingLink,
    JSA,
    JSAStep,
)
from app.models.hse.ppe import PPEItem, PPERequirement, PPEIssue
from app.models.hse.permit import (
    PermitType,
    Permit,
    PermitWorker,
    PermitApproval,
    PermitGasTest,
    PermitIsolation,
    PermitTypeCourse,
)
from app.models.hse.inspection import (
    InspectionTemplate,
    InspectionTemplateItem,
    Inspection,
    InspectionResponse,
)
from app.models.hse.observation import Observation
from app.models.hse.incident import (
    IncidentCategory,
    Incident,
    IncidentPerson,
    Investigation,
    InvestigationCause,
)
from app.models.hse.action import Finding, HSEAction
from app.models.hse.audit_compliance import (
    HSEAudit,
    AuditChecklistItem,
    ComplianceStandard,
    ComplianceRequirement,
)
from app.models.hse.emergency import (
    EmergencyPlan,
    EmergencyContact,
    EmergencyDrill,
    DrillAttendance,
)
from app.models.hse.environment import (
    EnvironmentalAspect,
    WasteRecord,
    EnvironmentalMonitoring,
)
from app.models.hse.platform import (
    Document,
    DocumentLink,
    HSENotification,
    NotificationRule,
    KPIDefinition,
    ManhoursEntry,
    ManagementReview,
    RiskMatrixLevel,
    RiskMatrixCell,
    LookupValue,
    NumberCounter,
)

__all__ = [
    "Site", "Location", "HSEDepartment", "Activity", "Asset", "Contractor",
    "ContractorEvaluation",
    "Person",
    "TrainingCourse", "TrainingRequirement", "TrainingRecord",
    "Competency", "CompetencyRequirement", "PersonCompetency",
    "Hazard", "Risk", "RiskControl", "RiskPPELink", "RiskTrainingLink",
    "JSA", "JSAStep",
    "PPEItem", "PPERequirement", "PPEIssue",
    "PermitType", "Permit", "PermitWorker", "PermitApproval", "PermitGasTest",
    "PermitIsolation", "PermitTypeCourse",
    "InspectionTemplate", "InspectionTemplateItem", "Inspection", "InspectionResponse",
    "Observation",
    "IncidentCategory", "Incident", "IncidentPerson", "Investigation", "InvestigationCause",
    "Finding", "HSEAction",
    "HSEAudit", "AuditChecklistItem", "ComplianceStandard", "ComplianceRequirement",
    "EmergencyPlan", "EmergencyContact", "EmergencyDrill", "DrillAttendance",
    "EnvironmentalAspect", "WasteRecord", "EnvironmentalMonitoring",
    "Document", "DocumentLink", "HSENotification", "NotificationRule",
    "KPIDefinition", "ManhoursEntry", "ManagementReview",
    "RiskMatrixLevel", "RiskMatrixCell", "LookupValue", "NumberCounter",
]
