"""
PHEHSE 360 — ONE global search engine.

Typed, tenant-scoped ILIKE search across every major entity. Returns
uniform hits {entity_type, id, ref, title, subtitle, status} so the
frontend command palette can route to the right record page.
"""
import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.employee import Employee
from app.models.hse.action import HSEAction
from app.models.hse.audit_compliance import ComplianceRequirement, HSEAudit
from app.models.hse.incident import Incident
from app.models.hse.inspection import Inspection
from app.models.hse.master import Activity, Contractor, Location, Site
from app.models.hse.observation import Observation
from app.models.hse.permit import Permit
from app.models.hse.person import Person
from app.models.hse.platform import Document
from app.models.hse.risk import JSA, Risk
from app.models.hse.training import TrainingCourse


async def global_search(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    q: str,
    limit_per_type: int = 5,
) -> list[dict]:
    like = f"%{q}%"
    hits: list[dict] = []

    async def _collect(entity_type, stmt, mapper):
        rows = (await db.execute(stmt.limit(limit_per_type))).all()
        for row in rows:
            hit = mapper(*row)
            hit["entity_type"] = entity_type
            hits.append(hit)

    await _collect(
        "person",
        select(Person.id, Person.person_number, Person.full_name, Person.job_title).where(
            Person.tenant_id == tenant_id, Person.is_deleted.is_(False),
            or_(Person.full_name.ilike(like), Person.person_number.ilike(like),
                Person.id_number.ilike(like)),
        ),
        lambda id, ref, name, jt: {"id": str(id), "ref": ref, "title": name, "subtitle": jt, "status": None},
    )
    await _collect(
        "contractor",
        select(Contractor.id, Contractor.code, Contractor.name, Contractor.status).where(
            Contractor.tenant_id == tenant_id, Contractor.is_deleted.is_(False),
            or_(Contractor.name.ilike(like), Contractor.code.ilike(like)),
        ),
        lambda id, ref, name, st: {"id": str(id), "ref": ref, "title": name, "subtitle": None, "status": st},
    )
    await _collect(
        "permit",
        select(Permit.id, Permit.permit_number, Permit.title, Permit.status).where(
            Permit.tenant_id == tenant_id, Permit.is_deleted.is_(False),
            or_(Permit.title.ilike(like), Permit.permit_number.ilike(like)),
        ),
        lambda id, ref, t, st: {"id": str(id), "ref": ref, "title": t, "subtitle": None, "status": st},
    )
    await _collect(
        "incident",
        select(Incident.id, Incident.incident_number, Incident.title, Incident.status).where(
            Incident.tenant_id == tenant_id, Incident.is_deleted.is_(False),
            or_(Incident.title.ilike(like), Incident.incident_number.ilike(like)),
        ),
        lambda id, ref, t, st: {"id": str(id), "ref": ref, "title": t, "subtitle": None, "status": st},
    )
    await _collect(
        "risk",
        select(Risk.id, Risk.risk_number, Risk.title, Risk.status).where(
            Risk.tenant_id == tenant_id, Risk.is_deleted.is_(False),
            or_(Risk.title.ilike(like), Risk.risk_number.ilike(like)),
        ),
        lambda id, ref, t, st: {"id": str(id), "ref": ref, "title": t, "subtitle": None, "status": st},
    )
    await _collect(
        "action",
        select(HSEAction.id, HSEAction.action_number, HSEAction.title, HSEAction.status).where(
            HSEAction.tenant_id == tenant_id, HSEAction.is_deleted.is_(False),
            or_(HSEAction.title.ilike(like), HSEAction.action_number.ilike(like)),
        ),
        lambda id, ref, t, st: {"id": str(id), "ref": ref, "title": t, "subtitle": None, "status": st},
    )
    await _collect(
        "inspection",
        select(Inspection.id, Inspection.inspection_number, Inspection.title, Inspection.status).where(
            Inspection.tenant_id == tenant_id, Inspection.is_deleted.is_(False),
            or_(Inspection.title.ilike(like), Inspection.inspection_number.ilike(like)),
        ),
        lambda id, ref, t, st: {"id": str(id), "ref": ref, "title": t, "subtitle": None, "status": st},
    )
    await _collect(
        "observation",
        select(Observation.id, Observation.observation_number, Observation.description,
               Observation.status).where(
            Observation.tenant_id == tenant_id, Observation.is_deleted.is_(False),
            or_(Observation.description.ilike(like), Observation.observation_number.ilike(like)),
        ),
        lambda id, ref, t, st: {"id": str(id), "ref": ref, "title": t[:120], "subtitle": None, "status": st},
    )
    await _collect(
        "audit",
        select(HSEAudit.id, HSEAudit.audit_number, HSEAudit.title, HSEAudit.status).where(
            HSEAudit.tenant_id == tenant_id, HSEAudit.is_deleted.is_(False),
            or_(HSEAudit.title.ilike(like), HSEAudit.audit_number.ilike(like)),
        ),
        lambda id, ref, t, st: {"id": str(id), "ref": ref, "title": t, "subtitle": None, "status": st},
    )
    await _collect(
        "jsa",
        select(JSA.id, JSA.jsa_number, JSA.title, JSA.status).where(
            JSA.tenant_id == tenant_id, JSA.is_deleted.is_(False),
            or_(JSA.title.ilike(like), JSA.jsa_number.ilike(like)),
        ),
        lambda id, ref, t, st: {"id": str(id), "ref": ref, "title": t, "subtitle": None, "status": st},
    )
    await _collect(
        "training_course",
        select(TrainingCourse.id, TrainingCourse.code, TrainingCourse.title, TrainingCourse.status).where(
            TrainingCourse.tenant_id == tenant_id, TrainingCourse.is_deleted.is_(False),
            or_(TrainingCourse.title.ilike(like), TrainingCourse.code.ilike(like)),
        ),
        lambda id, ref, t, st: {"id": str(id), "ref": ref, "title": t, "subtitle": None, "status": st},
    )
    await _collect(
        "compliance_requirement",
        select(ComplianceRequirement.id, ComplianceRequirement.clause_ref,
               ComplianceRequirement.title, ComplianceRequirement.compliance_status).where(
            ComplianceRequirement.tenant_id == tenant_id, ComplianceRequirement.is_deleted.is_(False),
            or_(ComplianceRequirement.title.ilike(like), ComplianceRequirement.clause_ref.ilike(like)),
        ),
        lambda id, ref, t, st: {"id": str(id), "ref": ref or "", "title": t, "subtitle": None, "status": st},
    )
    await _collect(
        "document",
        select(Document.id, Document.file_name, Document.title, Document.status).where(
            Document.tenant_id == tenant_id, Document.is_deleted.is_(False),
            or_(Document.title.ilike(like), Document.file_name.ilike(like)),
        ),
        lambda id, ref, t, st: {"id": str(id), "ref": ref, "title": t, "subtitle": None, "status": st},
    )
    await _collect(
        "site",
        select(Site.id, Site.code, Site.name, Site.status).where(
            Site.tenant_id == tenant_id, Site.is_deleted.is_(False),
            or_(Site.name.ilike(like), Site.code.ilike(like)),
        ),
        lambda id, ref, n, st: {"id": str(id), "ref": ref, "title": n, "subtitle": None, "status": st},
    )
    await _collect(
        "location",
        select(Location.id, Location.code, Location.name, Location.status).where(
            Location.tenant_id == tenant_id, Location.is_deleted.is_(False),
            or_(Location.name.ilike(like), Location.code.ilike(like)),
        ),
        lambda id, ref, n, st: {"id": str(id), "ref": ref, "title": n, "subtitle": None, "status": st},
    )
    await _collect(
        "activity",
        select(Activity.id, Activity.code, Activity.name, Activity.status).where(
            Activity.tenant_id == tenant_id, Activity.is_deleted.is_(False),
            or_(Activity.name.ilike(like), Activity.code.ilike(like)),
        ),
        lambda id, ref, n, st: {"id": str(id), "ref": ref, "title": n, "subtitle": None, "status": st},
    )
    await _collect(
        "employee",
        select(Employee.id, Employee.employee_number, Employee.full_name_en, Employee.status).where(
            Employee.tenant_id == tenant_id,
            or_(Employee.full_name_en.ilike(like), Employee.employee_number.ilike(like)),
        ),
        lambda id, ref, n, st: {"id": str(id), "ref": ref, "title": n, "subtitle": None, "status": st},
    )

    return hits
