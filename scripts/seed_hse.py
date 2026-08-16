"""
PHEHSE 360 — HSE configuration seed (idempotent).

Seeds per-tenant HSE configuration: roles, permission matrix, risk matrix,
incident categories, cause taxonomy, permit types (+ gas limits), training
catalogue, KPI definitions, notification rules, lookups and compliance
standards. With --demo it also creates sample operational master data.

Usage:
    python -m scripts.seed_hse [--tenant-slug sarc-001] [--demo]

Safe to re-run: every insert is check-before-insert.
"""
import argparse
import asyncio
import sys
import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

sys.path.insert(0, ".")

from app.core.database import AsyncSessionLocal  # noqa: E402
import app.models  # noqa: F401, E402
from app.models.tenant import Role, Tenant  # noqa: E402
from app.models.rbac import MODULES, PermissionTemplate  # noqa: E402
from app.models.hse import (  # noqa: E402
    Activity, ComplianceStandard, Contractor, Hazard, HSEDepartment,
    IncidentCategory, KPIDefinition, Location, LookupValue, NotificationRule,
    PermitType, Person, RiskMatrixCell, RiskMatrixLevel, Site, TrainingCourse,
    InspectionTemplate, InspectionTemplateItem,
)

# ── Roles ────────────────────────────────────────────────────────────────────
HSE_ROLES = [
    ("hse_manager", "HSE Manager"),
    ("hse_engineer", "HSE Engineer"),
    ("hse_supervisor", "HSE Supervisor"),
    ("environmental_manager", "Environmental Manager"),
    ("permit_issuer", "Permit Issuer"),
    ("permit_receiver", "Permit Receiver"),
    ("supervisor", "Supervisor"),
    ("executive", "Executive"),
    ("viewer", "Viewer"),
    ("contractor", "Contractor"),
]

# ── Permission matrix (role → module → actions) ──────────────────────────────
# Actions: v=view c=create e=edit a=approve x=export d=delete l=close m=admin
FULL = "vceaxdlm"
HSE_MODULES = [m for m in MODULES if m.startswith("hse_")]

ROLE_MATRIX: dict[str, dict[str, str]] = {
    "hse_manager": {m: FULL for m in HSE_MODULES},
    "hse_engineer": {
        **{m: "vcex" for m in HSE_MODULES},
        "hse_incidents": "vcexl", "hse_actions": "vcexl", "hse_risk": "vcea",
        "hse_inspections": "vcexl", "hse_observations": "vcexl", "hse_jsa": "vce",
        "hse_admin": "v",
    },
    "hse_supervisor": {
        **{m: "vc" for m in HSE_MODULES},
        "hse_observations": "vcl", "hse_inspections": "vce", "hse_actions": "vce",
        "hse_admin": "",
    },
    "environmental_manager": {
        **{m: "v" for m in HSE_MODULES},
        "hse_environment": FULL, "hse_incidents": "vce", "hse_actions": "vcexl",
        "hse_compliance": "vcea", "hse_inspections": "vcex", "hse_kpi": "vx",
    },
    "auditor": {
        **{m: "v" for m in HSE_MODULES},
        "hse_audits": "vceaxl", "hse_compliance": "vcex", "hse_actions": "vc",
    },
    "permit_issuer": {
        "hse_permits": "vcealx", "hse_persons": "v", "hse_training": "v",
        "hse_risk": "v", "hse_jsa": "v", "hse_master": "v", "hse_contractors": "v",
        "hse_documents": "vc",
    },
    "permit_receiver": {
        "hse_permits": "vc", "hse_persons": "v", "hse_jsa": "v",
        "hse_master": "v", "hse_documents": "vc",
    },
    "supervisor": {
        "hse_observations": "vc", "hse_incidents": "vc", "hse_actions": "vce",
        "hse_permits": "v", "hse_persons": "v", "hse_training": "v",
        "hse_inspections": "vc", "hse_master": "v", "hse_documents": "vc",
        "hse_ppe": "v", "hse_kpi": "v",
    },
    "employee": {
        "hse_observations": "vc", "hse_incidents": "vc", "hse_actions": "v",
        "hse_training": "v", "hse_ppe": "v", "hse_documents": "v",
    },
    "executive": {**{m: "vx" for m in HSE_MODULES}, "hse_admin": ""},
    "viewer": {**{m: "v" for m in HSE_MODULES}, "hse_admin": ""},
    "contractor": {
        "hse_observations": "vc", "hse_permits": "v", "hse_documents": "vc",
        "hse_actions": "v",
    },
    # legacy management roles get HSE visibility
    "general_manager": {**{m: "vax" for m in HSE_MODULES}},
    "hr_manager": {"hse_persons": "vcex", "hse_training": "vcex", "hse_ppe": "vcex"},
}

_FLAG = {
    "v": "can_view", "c": "can_create", "e": "can_edit", "a": "can_approve",
    "x": "can_export", "d": "can_delete", "l": "can_close", "m": "can_admin",
}

# ── Risk matrix (5×5) ────────────────────────────────────────────────────────
MATRIX_LEVELS = [
    ("low", 1, 4, "green", False, 1),
    ("medium", 5, 9, "yellow", False, 2),
    ("high", 10, 15, "orange", True, 3),
    ("critical", 16, 25, "red", True, 4),
]

def _cell_level(l: int, s: int) -> str:
    score = l * s
    if score >= 16 or s == 5 and l >= 3:
        return "critical"
    if score >= 10:
        return "high"
    if score >= 5:
        return "medium"
    return "low"

# ── Incident categories ──────────────────────────────────────────────────────
INCIDENT_CATEGORIES = [
    # code, name, recordable, near_miss, lost_time, weight
    ("near_miss", "Near Miss", False, True, False, 1),
    ("first_aid", "First Aid Case (FAC)", False, False, False, 2),
    ("medical_treatment", "Medical Treatment Case (MTC)", True, False, False, 3),
    ("restricted_work", "Restricted Work Case (RWC)", True, False, False, 4),
    ("lost_time", "Lost Time Injury (LTI)", True, False, True, 5),
    ("fatality", "Fatality", True, False, True, 10),
    ("property_damage", "Property Damage", False, False, False, 2),
    ("environmental", "Environmental Incident", False, False, False, 3),
    ("fire", "Fire / Explosion", False, False, False, 4),
    ("security", "Security Incident", False, False, False, 2),
    ("other", "Other", False, False, False, 1),
]

# ── Permit types ─────────────────────────────────────────────────────────────
# code, name, gas, isolation, jsa, validity_h, gas_interval_h, o2min, o2max, lel, h2s, co, levels, color
PERMIT_TYPES = [
    ("PTW-HW", "Hot Work", True, False, True, 8, 2, "19.5", "23.5", "0", "5", "25", 2, "red"),
    ("PTW-CW", "Cold Work", False, False, True, 12, None, None, None, None, None, None, 1, "blue"),
    ("PTW-CS", "Confined Space Entry", True, True, True, 8, 2, "19.5", "23.5", "0", "5", "25", 2, "orange"),
    ("PTW-EL", "Electrical Work", False, True, True, 12, None, None, None, None, None, None, 2, "yellow"),
    ("PTW-EX", "Excavation", False, False, True, 24, None, None, None, None, None, None, 1, "brown"),
    ("PTW-WH", "Work at Height", False, False, True, 12, None, None, None, None, None, None, 1, "purple"),
    ("PTW-LF", "Lifting Operation", False, False, True, 12, None, None, None, None, None, None, 1, "teal"),
    ("PTW-LB", "Line Breaking", True, True, True, 8, 4, "19.5", "23.5", "0", "5", "25", 2, "red"),
    ("PTW-EI", "Energy Isolation (LOTO)", False, True, True, 24, None, None, None, None, None, None, 2, "gray"),
]

# ── Training catalogue ───────────────────────────────────────────────────────
# code, title, category, validity_months, mandatory
COURSES = [
    ("TRN-IND", "HSE Induction", "induction", 24, True),
    ("TRN-FIRE", "Fire Safety & Extinguisher Use", "fire", 24, True),
    ("TRN-FA", "First Aid", "first_aid", 24, False),
    ("TRN-WAH", "Work at Height", "work_at_height", 24, False),
    ("TRN-CSE", "Confined Space Entry", "confined_space", 12, False),
    ("TRN-H2S", "H2S Awareness", "gas_safety", 24, False),
    ("TRN-LOTO", "Lockout / Tagout (LOTO)", "energy_isolation", 24, False),
    ("TRN-PTW", "Permit to Work Awareness", "ptw", 36, False),
    ("TRN-DDR", "Defensive Driving", "driving", 36, False),
    ("TRN-RIG", "Rigging & Slinging", "lifting", 24, False),
    ("TRN-SCF", "Scaffolding Safety", "scaffolding", 24, False),
    ("TRN-HAZ", "Hazard Identification & Risk Assessment", "risk", 36, False),
    ("TRN-ENV", "Environmental Awareness", "environment", 36, False),
    ("TRN-HEAT", "Heat Stress Awareness", "occupational_health", 12, False),
]

# course codes required per permit type
PERMIT_TYPE_COURSES = {
    "PTW-HW": ["TRN-PTW", "TRN-FIRE"],
    "PTW-CS": ["TRN-PTW", "TRN-CSE", "TRN-H2S"],
    "PTW-EL": ["TRN-PTW", "TRN-LOTO"],
    "PTW-WH": ["TRN-PTW", "TRN-WAH"],
    "PTW-LF": ["TRN-PTW", "TRN-RIG"],
    "PTW-LB": ["TRN-PTW", "TRN-H2S"],
    "PTW-EI": ["TRN-PTW", "TRN-LOTO"],
    "PTW-CW": ["TRN-PTW"],
    "PTW-EX": ["TRN-PTW"],
}

# ── KPI definitions ──────────────────────────────────────────────────────────
# code, name, formula_key, unit, category, direction, target, multiplier, order
KPI_DEFS = [
    ("TRIR", "Total Recordable Incident Rate", "trir", "per 200k hrs", "lagging", "lower_better", "0.5", "200000", 10),
    ("LTIFR", "Lost Time Injury Frequency Rate", "ltifr", "per 1M hrs", "lagging", "lower_better", "0.2", "1000000", 20),
    ("INC", "Incidents", "incident_count", "count", "lagging", "lower_better", None, None, 30),
    ("NM", "Near Misses Reported", "near_miss_count", "count", "leading", "higher_better", None, None, 40),
    ("LDAYS", "Lost Days", "lost_days", "days", "lagging", "lower_better", None, None, 50),
    ("ACT-OPEN", "Open Actions", "open_actions", "count", "leading", "lower_better", None, None, 60),
    ("ACT-OD", "Overdue Actions", "overdue_actions", "count", "leading", "lower_better", "0", None, 70),
    ("ACT-CR", "Action Closure Rate", "action_closure_rate", "%", "leading", "higher_better", "90", None, 80),
    ("TRN-C", "Training Compliance", "training_compliance_pct", "%", "leading", "higher_better", "95", None, 90),
    ("PTW-A", "Active Permits", "permit_active_count", "count", "leading", "higher_better", None, None, 100),
    ("INS-C", "Inspection Completion", "inspection_completion_rate", "%", "leading", "higher_better", "90", None, 110),
    ("OBS", "Safety Observations", "observation_count", "count", "leading", "higher_better", None, None, 120),
    ("AUD-O", "Open Audits", "open_audit_count", "count", "leading", "lower_better", None, None, 130),
    ("CMP", "Compliance Rate", "compliance_pct", "%", "leading", "higher_better", "100", None, 140),
    ("RSK-H", "Open High/Critical Risks", "high_risk_open", "count", "leading", "lower_better", None, None, 150),
]

NOTIFICATION_RULES = [
    ("training_expiring", 30, "hse_manager,hr_manager"),
    ("competency_expiring", 30, "hse_manager"),
    ("action_due_soon", 7, "hse_manager"),
    ("action_overdue", 0, "hse_manager"),
    ("permit_pending_approval", 0, "hse_manager,permit_issuer"),
    ("risk_review_due", 14, "hse_manager"),
    ("document_expiring", 30, "hse_manager"),
    ("compliance_review_due", 30, "hse_manager,environmental_manager"),
    ("contractor_prequal_expiring", 30, "hse_manager"),
]

LOOKUPS = {
    "cause_category": [
        ("procedure", "Inadequate procedure"), ("training", "Inadequate training / competency"),
        ("supervision", "Inadequate supervision"), ("equipment", "Equipment / tool failure"),
        ("ppe", "PPE not used / inadequate"), ("housekeeping", "Poor housekeeping"),
        ("communication", "Communication failure"), ("planning", "Inadequate planning / risk assessment"),
        ("behavior", "At-risk behaviour"), ("maintenance", "Inadequate maintenance"),
        ("design", "Design / engineering deficiency"), ("management", "Management system gap"),
    ],
    "observation_category": [
        ("ppe", "PPE"), ("housekeeping", "Housekeeping"), ("tools", "Tools & Equipment"),
        ("behavior", "Behaviour"), ("procedure", "Procedure Compliance"),
        ("environment", "Environmental"), ("ergonomics", "Ergonomics"),
        ("fire", "Fire Safety"), ("electrical", "Electrical"), ("access", "Access / Egress"),
    ],
    "injury_type": [
        ("cut", "Cut / Laceration"), ("fracture", "Fracture"), ("burn", "Burn"),
        ("sprain", "Sprain / Strain"), ("bruise", "Bruise / Contusion"),
        ("foreign_body", "Foreign Body (eye)"), ("heat", "Heat-related illness"),
        ("chemical", "Chemical exposure"), ("crush", "Crush injury"), ("other", "Other"),
    ],
    "waste_type": [
        ("hazardous", "Hazardous"), ("non_hazardous", "Non-hazardous"),
        ("recyclable", "Recyclable"), ("domestic", "Domestic"), ("medical", "Medical"),
    ],
    "env_parameter": [
        ("water_consumption", "Water Consumption"), ("energy", "Energy Consumption"),
        ("diesel", "Diesel Consumption"), ("noise", "Noise Level"),
        ("stack_emission", "Stack Emissions"), ("dust", "Dust / PM10"),
    ],
}

COMPLIANCE_STANDARDS = [
    ("ISO45001", "ISO 45001:2018 — Occupational Health & Safety Management", "iso", "ISO", True),
    ("ISO14001", "ISO 14001:2015 — Environmental Management", "iso", "ISO", True),
    ("ISO9001", "ISO 9001:2015 — Quality Management", "iso", "ISO", True),
    # Regulatory placeholders — clauses must be verified against current law
    ("KSA-LABOR", "Saudi Labor Law — OSH provisions (NEEDS VERIFICATION)", "regulatory", "MHRSD", False),
    ("KSA-ENV", "Saudi Environmental Regulations (NEEDS VERIFICATION)", "regulatory", "NCEC", False),
    ("COMPANY", "Company HSE Requirements", "company", None, True),
]

INSPECTION_TEMPLATES = [
    ("ITP-GEN", "General Site HSE Inspection", "general", 7, [
        "Access and egress routes clear and safe",
        "Housekeeping acceptable in work areas",
        "Workers wearing required PPE",
        "Fire extinguishers available and in date",
        "First aid box available and stocked",
        "Welfare facilities clean and adequate",
        "Signage and barricading in place",
        "Waste segregated and removed",
        "Electrical cables and tools in good condition",
        "Permits displayed for permit-controlled work",
    ]),
    ("ITP-SCF", "Scaffold Inspection", "scaffold", 7, [
        "Scaffold tagged and tag current",
        "Base plates / sole boards adequate",
        "Bracing and ties complete",
        "Guardrails and toe boards fitted",
        "Access ladder secured",
        "Platform fully boarded, no gaps",
    ]),
    ("ITP-ENV", "Environmental Inspection", "environmental", 30, [
        "Waste storage areas properly managed",
        "No visible spills or soil contamination",
        "Chemical storage bunded and labelled",
        "Dust suppression measures effective",
        "Drainage protected from site runoff",
        "Hazardous waste manifested correctly",
    ]),
    ("ITP-FIRE", "Fire Safety Inspection", "fire", 30, [
        "Extinguishers in place, inspected, accessible",
        "Escape routes and exits unobstructed",
        "Flammable materials stored correctly",
        "Hot work areas free of combustibles",
        "Emergency assembly point signage visible",
    ]),
]


async def seed(tenant_slug: str, demo: bool) -> None:
    async with AsyncSessionLocal() as db:
        tenant = (
            await db.execute(select(Tenant).where(Tenant.slug == tenant_slug))
        ).scalar_one_or_none()
        if tenant is None:
            print(f"ERROR: tenant '{tenant_slug}' not found")
            return
        tid = tenant.id
        print(f"Seeding HSE config for tenant {tenant.slug} ({tid})")

        # 1. Roles
        for code, name in HSE_ROLES:
            exists = (await db.execute(select(Role).where(Role.code == code))).scalar_one_or_none()
            if not exists:
                db.add(Role(id=uuid.uuid4(), code=code, name=name))
        await db.flush()

        # 2. Permission matrix
        added = 0
        for role_code, mods in ROLE_MATRIX.items():
            for module, actions in mods.items():
                exists = (
                    await db.execute(
                        select(PermissionTemplate).where(
                            PermissionTemplate.role_code == role_code,
                            PermissionTemplate.module == module,
                        )
                    )
                ).scalar_one_or_none()
                if exists:
                    continue
                row = PermissionTemplate(id=uuid.uuid4(), role_code=role_code, module=module)
                for ch in actions:
                    setattr(row, _FLAG[ch], True)
                db.add(row)
                added += 1
        # super_admin bypasses templates in code; no rows needed
        print(f"  permission templates: +{added}")

        # 3. Risk matrix
        for name, mn, mx, color, appr, order in MATRIX_LEVELS:
            exists = (
                await db.execute(
                    select(RiskMatrixLevel).where(
                        RiskMatrixLevel.tenant_id == tid, RiskMatrixLevel.name == name
                    )
                )
            ).scalar_one_or_none()
            if not exists:
                db.add(RiskMatrixLevel(tenant_id=tid, name=name, min_score=mn, max_score=mx,
                                       color=color, requires_approval=appr, display_order=order))
        for l in range(1, 6):
            for s in range(1, 6):
                exists = (
                    await db.execute(
                        select(RiskMatrixCell).where(
                            RiskMatrixCell.tenant_id == tid,
                            RiskMatrixCell.likelihood == l,
                            RiskMatrixCell.severity == s,
                        )
                    )
                ).scalar_one_or_none()
                if not exists:
                    db.add(RiskMatrixCell(tenant_id=tid, likelihood=l, severity=s,
                                          level_name=_cell_level(l, s)))

        # 4. Incident categories
        for code, name, rec, nm, lt, w in INCIDENT_CATEGORIES:
            exists = (
                await db.execute(
                    select(IncidentCategory).where(
                        IncidentCategory.tenant_id == tid, IncidentCategory.code == code
                    )
                )
            ).scalar_one_or_none()
            if not exists:
                db.add(IncidentCategory(tenant_id=tid, code=code, name=name, is_recordable=rec,
                                        is_near_miss=nm, is_lost_time=lt, severity_weight=w))

        # 5. Permit types
        pt_by_code: dict[str, PermitType] = {}
        for (code, name, gas, iso, jsa, vh, gih, o2mn, o2mx, lel, h2s, co, lvls, color) in PERMIT_TYPES:
            pt = (
                await db.execute(
                    select(PermitType).where(PermitType.tenant_id == tid, PermitType.code == code)
                )
            ).scalar_one_or_none()
            if not pt:
                pt = PermitType(
                    tenant_id=tid, code=code, name=name, requires_gas_test=gas,
                    requires_isolation=iso, requires_jsa=jsa, default_validity_hours=vh,
                    gas_test_interval_hours=gih,
                    o2_min_pct=Decimal(o2mn) if o2mn else None,
                    o2_max_pct=Decimal(o2mx) if o2mx else None,
                    lel_max_pct=Decimal(lel) if lel else None,
                    h2s_max_ppm=Decimal(h2s) if h2s else None,
                    co_max_ppm=Decimal(co) if co else None,
                    approval_levels=lvls, color=color,
                )
                db.add(pt)
                await db.flush()
            pt_by_code[code] = pt

        # 6. Training catalogue + permit-type course mandates
        course_by_code: dict[str, TrainingCourse] = {}
        for code, title, cat, months, mand in COURSES:
            c = (
                await db.execute(
                    select(TrainingCourse).where(
                        TrainingCourse.tenant_id == tid, TrainingCourse.code == code
                    )
                )
            ).scalar_one_or_none()
            if not c:
                c = TrainingCourse(tenant_id=tid, code=code, title=title, category=cat,
                                   validity_months=months, is_mandatory=mand)
                db.add(c)
                await db.flush()
            course_by_code[code] = c

        from app.models.hse import PermitTypeCourse
        for pt_code, course_codes in PERMIT_TYPE_COURSES.items():
            for cc in course_codes:
                exists = (
                    await db.execute(
                        select(PermitTypeCourse).where(
                            PermitTypeCourse.tenant_id == tid,
                            PermitTypeCourse.permit_type_id == pt_by_code[pt_code].id,
                            PermitTypeCourse.course_id == course_by_code[cc].id,
                        )
                    )
                ).scalar_one_or_none()
                if not exists:
                    db.add(PermitTypeCourse(tenant_id=tid,
                                            permit_type_id=pt_by_code[pt_code].id,
                                            course_id=course_by_code[cc].id))

        # 7. KPI definitions
        for code, name, fk, unit, cat, direction, target, mult, order in KPI_DEFS:
            exists = (
                await db.execute(
                    select(KPIDefinition).where(
                        KPIDefinition.tenant_id == tid, KPIDefinition.code == code
                    )
                )
            ).scalar_one_or_none()
            if not exists:
                db.add(KPIDefinition(
                    tenant_id=tid, code=code, name=name, formula_key=fk, unit=unit,
                    category=cat, direction=direction,
                    target_value=Decimal(target) if target else None,
                    multiplier=Decimal(mult) if mult else None,
                    display_order=order,
                ))

        # 8. Notification rules
        for rule_type, days, roles in NOTIFICATION_RULES:
            exists = (
                await db.execute(
                    select(NotificationRule).where(
                        NotificationRule.tenant_id == tid,
                        NotificationRule.rule_type == rule_type,
                    )
                )
            ).scalar_one_or_none()
            if not exists:
                db.add(NotificationRule(tenant_id=tid, rule_type=rule_type,
                                        days_before=days, notify_roles=roles))

        # 9. Lookups
        for kind, values in LOOKUPS.items():
            for i, (code, label) in enumerate(values):
                exists = (
                    await db.execute(
                        select(LookupValue).where(
                            LookupValue.tenant_id == tid,
                            LookupValue.kind == kind,
                            LookupValue.code == code,
                        )
                    )
                ).scalar_one_or_none()
                if not exists:
                    db.add(LookupValue(tenant_id=tid, kind=kind, code=code, label=label,
                                       display_order=(i + 1) * 10))

        # 10. Compliance standards
        for code, name, cat, body, verified in COMPLIANCE_STANDARDS:
            exists = (
                await db.execute(
                    select(ComplianceStandard).where(
                        ComplianceStandard.tenant_id == tid, ComplianceStandard.code == code
                    )
                )
            ).scalar_one_or_none()
            if not exists:
                db.add(ComplianceStandard(tenant_id=tid, code=code, name=name, category=cat,
                                          issuing_body=body, is_verified=verified))

        # 11. Inspection templates
        for code, name, cat, freq, items in INSPECTION_TEMPLATES:
            tmpl = (
                await db.execute(
                    select(InspectionTemplate).where(
                        InspectionTemplate.tenant_id == tid, InspectionTemplate.code == code
                    )
                )
            ).scalar_one_or_none()
            if not tmpl:
                tmpl = InspectionTemplate(tenant_id=tid, code=code, name=name,
                                          category=cat, frequency_days=freq)
                db.add(tmpl)
                await db.flush()
                for no, q in enumerate(items, start=1):
                    db.add(InspectionTemplateItem(tenant_id=tid, template_id=tmpl.id,
                                                  item_no=no, question=q))

        await db.commit()
        print("  config seed complete")

        if demo:
            await seed_demo(db, tid)


async def seed_demo(db, tid: uuid.UUID) -> None:
    """Sample master data so the system is demonstrable immediately."""
    async def get_or_create(model, defaults=None, **filters):
        row = (
            await db.execute(
                select(model).filter_by(tenant_id=tid, **filters)
            )
        ).scalar_one_or_none()
        if row:
            return row, False
        row = model(tenant_id=tid, **filters, **(defaults or {}))
        db.add(row)
        await db.flush()
        return row, True

    site1, _ = await get_or_create(Site, code="SITE-KHB",
                                   defaults={"name": "Al-Khobar Main Site", "site_type": "project_site",
                                             "city": "Al-Khobar"})
    site2, _ = await get_or_create(Site, code="SITE-JUB",
                                   defaults={"name": "Jubail Plant Project", "site_type": "plant",
                                             "city": "Jubail"})
    for code, name, ltype, site in [
        ("LOC-A", "Laydown Area A", "area", site1),
        ("LOC-WS", "Welding Workshop", "building", site1),
        ("LOC-T01", "Tank Farm T-01", "confined_space", site2),
        ("LOC-PR", "Process Rack Area", "zone", site2),
    ]:
        await get_or_create(Location, code=code, site_id=site.id,
                            defaults={"name": name, "location_type": ltype})

    for code, name in [("HSE", "HSE"), ("OPS", "Operations"), ("ENG", "Engineering"),
                       ("MNT", "Maintenance"), ("ADM", "Administration")]:
        await get_or_create(HSEDepartment, code=code, defaults={"name": name})

    activities = {}
    for code, name, cat, hr, permit in [
        ("ACT-WELD", "Welding & Cutting", "hot_work", True, "PTW-HW"),
        ("ACT-SCAF", "Scaffolding Erection", "work_at_height", True, "PTW-WH"),
        ("ACT-EXC", "Excavation Works", "excavation", True, "PTW-EX"),
        ("ACT-LIFT", "Crane Lifting", "lifting", True, "PTW-LF"),
        ("ACT-CSE", "Tank Cleaning (Confined Space)", "confined_space", True, "PTW-CS"),
        ("ACT-PAINT", "Painting & Coating", "general", False, None),
        ("ACT-ELEC", "Electrical Installation", "electrical", True, "PTW-EL"),
    ]:
        pt_id = None
        if permit:
            pt = (
                await db.execute(select(PermitType).where(
                    PermitType.tenant_id == tid, PermitType.code == permit))
            ).scalar_one_or_none()
            pt_id = pt.id if pt else None
        act, _ = await get_or_create(
            Activity, code=code,
            defaults={"name": name, "category": cat, "is_high_risk": hr,
                      "requires_permit": permit is not None, "default_permit_type_id": pt_id})
        activities[code] = act

    for code, name, cat in [
        ("HAZ-FIRE", "Fire / Explosion", "physical"),
        ("HAZ-FALL", "Fall from Height", "physical"),
        ("HAZ-STRUCK", "Struck by Object", "physical"),
        ("HAZ-ELEC", "Electric Shock", "physical"),
        ("HAZ-TOX", "Toxic Gas Exposure", "chemical"),
        ("HAZ-CAVE", "Excavation Collapse", "physical"),
        ("HAZ-HEAT", "Heat Stress", "physical"),
        ("HAZ-NOISE", "Noise", "physical"),
        ("HAZ-SPILL", "Chemical Spill", "environmental"),
    ]:
        await get_or_create(Hazard, code=code, defaults={"name": name, "category": cat})

    con1, _ = await get_or_create(
        Contractor, code="CON-001",
        defaults={"name": "Gulf Industrial Services Co.", "prequalification_status": "approved",
                  "prequalification_expiry": date.today() + timedelta(days=365),
                  "scope_of_work": "Scaffolding and insulation"})
    con2, _ = await get_or_create(
        Contractor, code="CON-002",
        defaults={"name": "Eastern Maintenance Est.", "prequalification_status": "approved",
                  "prequalification_expiry": date.today() + timedelta(days=200),
                  "scope_of_work": "Mechanical maintenance"})

    # contractor workers as persons
    for num, name, jt, con in [
        ("CW-001", "Rashid Al-Amri", "Scaffolder", con1),
        ("CW-002", "Imran Khan", "Scaffolder", con1),
        ("CW-003", "Suresh Kumar", "Welder", con2),
        ("CW-004", "Jomar Santos", "Rigger", con2),
    ]:
        exists = (
            await db.execute(select(Person).where(
                Person.tenant_id == tid, Person.person_number == num))
        ).scalar_one_or_none()
        if not exists:
            db.add(Person(tenant_id=tid, person_type="contractor", contractor_id=con.id,
                          person_number=num, full_name=name, job_title=jt, site_id=site1.id))

    await db.commit()
    print("  demo master data complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant-slug", default="sarc-001")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    asyncio.run(seed(args.tenant_slug, args.demo))
