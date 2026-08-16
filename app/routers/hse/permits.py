"""
PHEHSE 360 — Permit to Work router.

Lifecycle: draft → submitted → approved → issued → active ⇄ suspended
         → closed | cancelled | rejected

Safety gates enforced server-side:
  submit  — workers listed, receiver set, validity window set, JSA approved
            when the type requires one; approval steps created
  approve — sequential steps, server-stamped, SoD (approver ≠ requester)
  issue   — every worker competency-verified (admin override audited);
            passing gas test when required; isolations applied when required
  activate— inside validity window + fresh gas test when interval configured
  resume  — fresh gas test after suspension (revalidation)
  close   — receiver sign-off first, all isolations removed & verified,
            issuer/closer stamped
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse.master import Activity, Contractor, Location, Site
from app.models.hse.permit import (
    Permit, PermitApproval, PermitGasTest, PermitIsolation, PermitType, PermitWorker,
)
from app.models.hse.person import Person
from app.models.hse.risk import JSA, Risk
from app.models.project import Project
from app.routers.hse.factory import build_crud_router
from app.schemas.hse.permit import (
    ApprovalDecision, GasTestCreate, GasTestRead, IsolationCreate, IsolationRead,
    IsolationUpdate, PermitCreate, PermitRead, PermitTypeCreate, PermitTypeRead,
    PermitTypeUpdate, PermitUpdate, PermitWorkerIn, PermitWorkerRead, TransitionBody,
)
from app.services.audit import log_event
from app.services.hse.numbering import next_number
from app.services.hse.permit_service import (
    evaluate_gas_test, has_valid_gas_test, required_course_ids, verify_workers,
)
from app.services.hse.workflow import transition as wf_transition
from app.services.permissions import check_permission, require_permission

permit_types_router = build_crud_router(
    model=PermitType, prefix="/hse/permit-types", tag="HSE · Permit Types", module="hse_permits",
    schema_create=PermitTypeCreate, schema_update=PermitTypeUpdate, schema_read=PermitTypeRead,
    entity_type="hse_permit_type", search_fields=["name", "code"], default_sort="code",
)

router = APIRouter(prefix="/hse/permits", tags=["HSE · Permits"])

_FK_MODELS = {
    "activity_id": Activity,
    "site_id": Site,
    "location_id": Location,
    "project_id": Project,
    "contractor_id": Contractor,
    "jsa_id": JSA,
    "risk_id": Risk,
    "receiver_person_id": Person,
}


async def _get_permit(db: AsyncSession, permit_id: uuid.UUID, tenant_id: uuid.UUID) -> Permit:
    row = (
        await db.execute(
            select(Permit).where(
                Permit.id == permit_id,
                Permit.tenant_id == tenant_id,
                Permit.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Permit {permit_id} not found")
    return row


async def _get_type(db: AsyncSession, permit: Permit) -> PermitType:
    return (
        await db.execute(select(PermitType).where(PermitType.id == permit.permit_type_id))
    ).scalar_one()


async def _validate_fks(db: AsyncSession, data: dict, tenant_id: uuid.UUID) -> None:
    for field, model in _FK_MODELS.items():
        if data.get(field) is not None:
            await ensure_tenant_owned(db, model, data[field], tenant_id, label=field)


# ── Prefill (smart form) ─────────────────────────────────────────────────────
@router.get("/prefill", summary="Prefill data for a new permit from an activity")
async def prefill(
    activity_id: uuid.UUID = Query(...),
    cu: CurrentUser = Depends(require_permission("hse_permits", "view")),
    db: AsyncSession = Depends(get_db),
):
    activity = await ensure_tenant_owned(db, Activity, activity_id, cu.tenant_id, "activity")

    ptype = None
    if activity.default_permit_type_id:
        ptype = (
            await db.execute(
                select(PermitType).where(
                    PermitType.id == activity.default_permit_type_id,
                    PermitType.tenant_id == cu.tenant_id,
                )
            )
        ).scalar_one_or_none()

    risks = (
        await db.execute(
            select(Risk).where(
                Risk.tenant_id == cu.tenant_id,
                Risk.activity_id == activity_id,
                Risk.is_deleted.is_(False),
                Risk.status != "closed",
            ).order_by(Risk.initial_score.desc()).limit(10)
        )
    ).scalars().all()

    jsas = (
        await db.execute(
            select(JSA).where(
                JSA.tenant_id == cu.tenant_id,
                JSA.activity_id == activity_id,
                JSA.status == "approved",
                JSA.is_deleted.is_(False),
            ).order_by(JSA.created_at.desc()).limit(5)
        )
    ).scalars().all()

    courses = {}
    if ptype:
        courses = await required_course_ids(db, cu.tenant_id, ptype.id, activity_id)

    return {
        "activity": {"id": str(activity.id), "code": activity.code, "name": activity.name,
                     "is_high_risk": activity.is_high_risk},
        "default_permit_type": PermitTypeRead.model_validate(ptype) if ptype else None,
        "risks": [
            {"id": str(r.id), "risk_number": r.risk_number, "title": r.title,
             "initial_score": r.initial_score, "residual_score": r.residual_score}
            for r in risks
        ],
        "approved_jsas": [
            {"id": str(j.id), "jsa_number": j.jsa_number, "title": j.title} for j in jsas
        ],
        "required_courses": [{"id": str(k), "code": v} for k, v in courses.items()],
    }


# ── CRUD ─────────────────────────────────────────────────────────────────────
@router.get("", response_model=Page[PermitRead], summary="List permits")
async def list_permits(
    params: ListParams = Depends(),
    permit_type_id: uuid.UUID | None = Query(None),
    contractor_id: uuid.UUID | None = Query(None),
    activity_id: uuid.UUID | None = Query(None),
    active_only: bool = Query(False, description="issued/active/suspended only"),
    cu: CurrentUser = Depends(require_permission("hse_permits", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(Permit).where(Permit.tenant_id == cu.tenant_id, Permit.is_deleted.is_(False))
    if params.status:
        q = q.where(Permit.status == params.status)
    if params.site_id:
        q = q.where(Permit.site_id == params.site_id)
    if permit_type_id:
        q = q.where(Permit.permit_type_id == permit_type_id)
    if contractor_id:
        q = q.where(Permit.contractor_id == contractor_id)
    if activity_id:
        q = q.where(Permit.activity_id == activity_id)
    if active_only:
        q = q.where(Permit.status.in_(["issued", "active", "suspended"]))
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(Permit.title.ilike(like), Permit.permit_number.ilike(like)))

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(Permit.created_at.desc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([PermitRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@router.post("", response_model=PermitRead, status_code=http_status.HTTP_201_CREATED,
             summary="Create permit (draft)")
async def create_permit(
    payload: PermitCreate,
    cu: CurrentUser = Depends(require_permission("hse_permits", "create")),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    await _validate_fks(db, data, cu.tenant_id)
    ptype = await ensure_tenant_owned(db, PermitType, payload.permit_type_id, cu.tenant_id, "permit_type")

    permit = Permit(
        **data,
        tenant_id=cu.tenant_id,
        permit_number=await next_number(db, cu.tenant_id, "PTW"),
        requested_by=cu.user_id,
        gas_test_required=ptype.requires_gas_test,
        created_by=cu.user_id,
    )
    db.add(permit)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_permit", entity_id=permit.id,
                    after_data={"permit_number": permit.permit_number, "type": ptype.code})
    await db.refresh(permit)
    return PermitRead.model_validate(permit)


@router.get("/{permit_id}", response_model=PermitRead, summary="Get permit")
async def get_permit(
    permit_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_permits", "view")),
    db: AsyncSession = Depends(get_db),
):
    return PermitRead.model_validate(await _get_permit(db, permit_id, cu.tenant_id))


@router.get("/{permit_id}/full", summary="Permit 360 view")
async def get_permit_full(
    permit_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_permits", "view")),
    db: AsyncSession = Depends(get_db),
):
    permit = await _get_permit(db, permit_id, cu.tenant_id)
    ptype = await _get_type(db, permit)

    async def _name(model, id_, attr="name"):
        if id_ is None:
            return None
        row = (await db.execute(select(model).where(model.id == id_))).scalar_one_or_none()
        return getattr(row, attr, None) if row else None

    workers = (
        await db.execute(
            select(PermitWorker, Person.full_name, Person.person_number)
            .join(Person, Person.id == PermitWorker.person_id)
            .where(PermitWorker.tenant_id == cu.tenant_id, PermitWorker.permit_id == permit.id)
        )
    ).all()
    approvals = (
        await db.execute(
            select(PermitApproval)
            .where(PermitApproval.tenant_id == cu.tenant_id, PermitApproval.permit_id == permit.id)
            .order_by(PermitApproval.step_no)
        )
    ).scalars().all()
    gas_tests = (
        await db.execute(
            select(PermitGasTest)
            .where(PermitGasTest.tenant_id == cu.tenant_id, PermitGasTest.permit_id == permit.id)
            .order_by(PermitGasTest.tested_at.desc())
        )
    ).scalars().all()
    isolations = (
        await db.execute(
            select(PermitIsolation)
            .where(PermitIsolation.tenant_id == cu.tenant_id, PermitIsolation.permit_id == permit.id)
        )
    ).scalars().all()

    jsa = None
    if permit.jsa_id:
        j = (await db.execute(select(JSA).where(JSA.id == permit.jsa_id))).scalar_one_or_none()
        if j:
            jsa = {"id": str(j.id), "jsa_number": j.jsa_number, "title": j.title, "status": j.status}
    risk = None
    if permit.risk_id:
        r = (await db.execute(select(Risk).where(Risk.id == permit.risk_id))).scalar_one_or_none()
        if r:
            risk = {"id": str(r.id), "risk_number": r.risk_number, "title": r.title,
                    "initial_score": r.initial_score, "residual_score": r.residual_score}

    return {
        "permit": PermitRead.model_validate(permit),
        "permit_type": PermitTypeRead.model_validate(ptype),
        "activity_name": await _name(Activity, permit.activity_id),
        "site_name": await _name(Site, permit.site_id),
        "location_name": await _name(Location, permit.location_id),
        "contractor_name": await _name(Contractor, permit.contractor_id),
        "receiver_name": await _name(Person, permit.receiver_person_id, "full_name"),
        "jsa": jsa,
        "risk": risk,
        "workers": [
            {**PermitWorkerRead.model_validate(pw).model_dump(),
             "full_name": name, "person_number": num}
            for pw, name, num in workers
        ],
        "approvals": [
            {"step_no": a.step_no, "role_required": a.role_required,
             "approver_user_id": str(a.approver_user_id) if a.approver_user_id else None,
             "decision": a.decision, "decided_at": a.decided_at, "comments": a.comments}
            for a in approvals
        ],
        "gas_tests": [GasTestRead.model_validate(g) for g in gas_tests],
        "isolations": [IsolationRead.model_validate(i) for i in isolations],
        "allowed_transitions": _allowed_transitions(permit),
    }


def _allowed_transitions(permit: Permit) -> list[str]:
    from app.services.hse.workflow import TRANSITIONS

    return sorted(TRANSITIONS["permit"].get(permit.status, set()))


@router.patch("/{permit_id}", response_model=PermitRead, summary="Update permit (draft only)")
async def update_permit(
    permit_id: uuid.UUID,
    payload: PermitUpdate,
    cu: CurrentUser = Depends(require_permission("hse_permits", "edit")),
    db: AsyncSession = Depends(get_db),
):
    permit = await _get_permit(db, permit_id, cu.tenant_id)
    if permit.status not in ("draft", "rejected"):
        raise HTTPException(status_code=409, detail="Only draft permits can be edited")
    data = payload.model_dump(exclude_unset=True)
    await _validate_fks(db, data, cu.tenant_id)
    before = {k: str(getattr(permit, k)) for k in data}
    for k, v in data.items():
        setattr(permit, k, v)
    permit.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="update", entity_type="hse_permit", entity_id=permit.id,
                    before_data=before, after_data={k: str(v) for k, v in data.items()})
    await db.refresh(permit)
    return PermitRead.model_validate(permit)


# ── Workers ──────────────────────────────────────────────────────────────────
@router.put("/{permit_id}/workers", response_model=list[PermitWorkerRead],
            summary="Replace permit workers")
async def set_workers(
    permit_id: uuid.UUID,
    payload: list[PermitWorkerIn],
    cu: CurrentUser = Depends(require_permission("hse_permits", "edit")),
    db: AsyncSession = Depends(get_db),
):
    permit = await _get_permit(db, permit_id, cu.tenant_id)
    if permit.status not in ("draft", "submitted", "rejected"):
        raise HTTPException(status_code=409, detail="Workers locked after approval")
    seen: set[uuid.UUID] = set()
    for w in payload:
        if w.person_id in seen:
            raise HTTPException(status_code=422, detail=f"Duplicate person {w.person_id}")
        seen.add(w.person_id)
        await ensure_tenant_owned(db, Person, w.person_id, cu.tenant_id, "person")

    existing = (
        await db.execute(
            select(PermitWorker).where(
                PermitWorker.tenant_id == cu.tenant_id, PermitWorker.permit_id == permit.id
            )
        )
    ).scalars().all()
    for e in existing:
        await db.delete(e)
    await db.flush()
    rows = [
        PermitWorker(tenant_id=cu.tenant_id, permit_id=permit.id,
                     person_id=w.person_id, role_in_permit=w.role_in_permit)
        for w in payload
    ]
    db.add_all(rows)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="update", entity_type="hse_permit", entity_id=permit.id,
                    after_data={"workers": [str(w.person_id) for w in payload]})
    return [PermitWorkerRead.model_validate(r) for r in rows]


@router.get("/{permit_id}/verify-workers", summary="Run competency verification")
async def verify_permit_workers(
    permit_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_permits", "view")),
    db: AsyncSession = Depends(get_db),
):
    permit = await _get_permit(db, permit_id, cu.tenant_id)
    results = await verify_workers(db, permit, snapshot=True)
    return [
        {"person_id": str(r.person_id), "person_number": r.person_number,
         "full_name": r.full_name, "passed": r.passed,
         "missing_courses": r.missing_courses, "expiring_courses": r.expiring_courses}
        for r in results
    ]


# ── Gas tests ────────────────────────────────────────────────────────────────
@router.post("/{permit_id}/gas-tests", response_model=GasTestRead,
             status_code=http_status.HTTP_201_CREATED, summary="Record gas test")
async def add_gas_test(
    permit_id: uuid.UUID,
    payload: GasTestCreate,
    cu: CurrentUser = Depends(require_permission("hse_permits", "edit")),
    db: AsyncSession = Depends(get_db),
):
    permit = await _get_permit(db, permit_id, cu.tenant_id)
    ptype = await _get_type(db, permit)
    if payload.tested_by_person_id:
        await ensure_tenant_owned(db, Person, payload.tested_by_person_id, cu.tenant_id, "person")

    result, failures = evaluate_gas_test(
        ptype,
        oxygen_pct=payload.oxygen_pct, lel_pct=payload.lel_pct,
        h2s_ppm=payload.h2s_ppm, co_ppm=payload.co_ppm,
    )
    test = PermitGasTest(
        tenant_id=cu.tenant_id, permit_id=permit.id,
        tested_at=payload.tested_at or datetime.now(tz=timezone.utc),
        tested_by_person_id=payload.tested_by_person_id,
        oxygen_pct=payload.oxygen_pct, lel_pct=payload.lel_pct,
        h2s_ppm=payload.h2s_ppm, co_ppm=payload.co_ppm,
        other_readings=payload.other_readings,
        result=result,
    )
    db.add(test)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_permit_gas_test", entity_id=test.id,
                    after_data={"permit": permit.permit_number, "result": result,
                                "failures": failures})
    await db.refresh(test)
    return GasTestRead.model_validate(test)


# ── Isolations ───────────────────────────────────────────────────────────────
@router.post("/{permit_id}/isolations", response_model=IsolationRead,
             status_code=http_status.HTTP_201_CREATED, summary="Add isolation point")
async def add_isolation(
    permit_id: uuid.UUID,
    payload: IsolationCreate,
    cu: CurrentUser = Depends(require_permission("hse_permits", "edit")),
    db: AsyncSession = Depends(get_db),
):
    permit = await _get_permit(db, permit_id, cu.tenant_id)
    if payload.applied_by_person_id:
        await ensure_tenant_owned(db, Person, payload.applied_by_person_id, cu.tenant_id, "person")
    iso = PermitIsolation(
        tenant_id=cu.tenant_id, permit_id=permit.id,
        isolation_point=payload.isolation_point, isolation_type=payload.isolation_type,
        applied_by_person_id=payload.applied_by_person_id, notes=payload.notes,
    )
    db.add(iso)
    await db.flush()
    await db.refresh(iso)
    return IsolationRead.model_validate(iso)


@router.patch("/{permit_id}/isolations/{isolation_id}", response_model=IsolationRead,
              summary="Apply or remove isolation")
async def update_isolation(
    permit_id: uuid.UUID,
    isolation_id: uuid.UUID,
    payload: IsolationUpdate,
    cu: CurrentUser = Depends(require_permission("hse_permits", "edit")),
    db: AsyncSession = Depends(get_db),
):
    permit = await _get_permit(db, permit_id, cu.tenant_id)
    iso = (
        await db.execute(
            select(PermitIsolation).where(
                PermitIsolation.id == isolation_id,
                PermitIsolation.tenant_id == cu.tenant_id,
                PermitIsolation.permit_id == permit.id,
            )
        )
    ).scalar_one_or_none()
    if iso is None:
        raise HTTPException(status_code=404, detail="Isolation not found")

    now = datetime.now(tz=timezone.utc)
    if payload.action == "apply":
        iso.applied_at = now
    else:
        if iso.applied_at is None:
            raise HTTPException(status_code=409, detail="Isolation was never applied")
        iso.removed_at = now
        iso.removal_verified_by = cu.user_id
    if payload.notes:
        iso.notes = payload.notes
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action=f"isolation:{payload.action}", entity_type="hse_permit",
                    entity_id=permit.id, after_data={"isolation_point": iso.isolation_point})
    await db.refresh(iso)
    return IsolationRead.model_validate(iso)


# ── Approvals ────────────────────────────────────────────────────────────────
@router.post("/{permit_id}/approvals/{step_no}/decide", summary="Decide an approval step")
async def decide_approval(
    permit_id: uuid.UUID,
    step_no: int,
    payload: ApprovalDecision,
    cu: CurrentUser = Depends(require_permission("hse_permits", "approve")),
    db: AsyncSession = Depends(get_db),
):
    permit = await _get_permit(db, permit_id, cu.tenant_id)
    if permit.status != "submitted":
        raise HTTPException(status_code=409, detail="Permit is not awaiting approval")
    if permit.requested_by == cu.user_id:
        raise HTTPException(status_code=403,
                            detail="Segregation of duties: requester cannot approve own permit")

    steps = (
        await db.execute(
            select(PermitApproval)
            .where(PermitApproval.tenant_id == cu.tenant_id,
                   PermitApproval.permit_id == permit.id)
            .order_by(PermitApproval.step_no)
        )
    ).scalars().all()
    step = next((s for s in steps if s.step_no == step_no), None)
    if step is None:
        raise HTTPException(status_code=404, detail=f"Approval step {step_no} not found")
    if step.decision != "pending":
        raise HTTPException(status_code=409, detail="Step already decided")
    prior_pending = [s for s in steps if s.step_no < step_no and s.decision != "approved"]
    if prior_pending:
        raise HTTPException(status_code=409,
                            detail=f"Step {prior_pending[0].step_no} must be decided first")

    step.approver_user_id = cu.user_id  # server-stamped
    step.decision = payload.decision
    step.decided_at = datetime.now(tz=timezone.utc)
    step.comments = payload.comments
    await db.flush()

    if payload.decision == "rejected":
        await wf_transition(db, entity_kind="permit", entity=permit, to_status="rejected",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_permit", notes=payload.comments)
    elif all(s.decision == "approved" for s in steps):
        await wf_transition(db, entity_kind="permit", entity=permit, to_status="approved",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_permit")
    return {"status": permit.status,
            "steps": [{"step_no": s.step_no, "decision": s.decision} for s in steps]}


# ── Lifecycle transitions ────────────────────────────────────────────────────
@router.post("/{permit_id}/transitions/{action}", summary="Permit lifecycle transition")
async def permit_transition(
    permit_id: uuid.UUID,
    action: str,
    payload: TransitionBody,
    cu: CurrentUser = Depends(require_permission("hse_permits", "edit")),
    db: AsyncSession = Depends(get_db),
):
    permit = await _get_permit(db, permit_id, cu.tenant_id)
    ptype = await _get_type(db, permit)
    now = datetime.now(tz=timezone.utc)

    if action == "submit":
        workers = (
            await db.execute(
                select(func.count(PermitWorker.id)).where(
                    PermitWorker.tenant_id == cu.tenant_id,
                    PermitWorker.permit_id == permit.id,
                )
            )
        ).scalar_one()
        problems = []
        if workers == 0:
            problems.append("at least one worker is required")
        if permit.receiver_person_id is None:
            problems.append("receiver (performing authority) is required")
        if permit.valid_from is None or permit.valid_to is None:
            problems.append("validity window (valid_from/valid_to) is required")
        elif permit.valid_to <= permit.valid_from:
            problems.append("valid_to must be after valid_from")
        if ptype.requires_jsa:
            if permit.jsa_id is None:
                problems.append(f"permit type {ptype.code} requires an approved JSA")
            else:
                jsa = (await db.execute(select(JSA).where(JSA.id == permit.jsa_id))).scalar_one()
                if jsa.status != "approved":
                    problems.append(f"JSA {jsa.jsa_number} is not approved (status: {jsa.status})")
        if problems:
            raise HTTPException(status_code=422, detail="; ".join(problems))

        await wf_transition(db, entity_kind="permit", entity=permit, to_status="submitted",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_permit")
        # create approval steps if missing
        existing = (
            await db.execute(
                select(func.count(PermitApproval.id)).where(
                    PermitApproval.tenant_id == cu.tenant_id,
                    PermitApproval.permit_id == permit.id,
                )
            )
        ).scalar_one()
        if existing == 0:
            for i in range(1, ptype.approval_levels + 1):
                db.add(PermitApproval(tenant_id=cu.tenant_id, permit_id=permit.id, step_no=i))
            await db.flush()

    elif action == "issue":
        if permit.status != "approved":
            raise HTTPException(status_code=409, detail=f"Cannot issue from {permit.status}")
        results = await verify_workers(db, permit, snapshot=True)
        failed = [r for r in results if not r.passed]
        if failed and not payload.override:
            raise HTTPException(
                status_code=422,
                detail="Competency verification failed: " + "; ".join(
                    f"{r.full_name} ({', '.join(r.missing_courses + r.expiring_courses)})"
                    for r in failed
                ),
            )
        if failed and payload.override:
            allowed = await check_permission(cu, "hse_permits", "admin", db)
            if not allowed:
                raise HTTPException(status_code=403,
                                    detail="Competency override requires hse_permits.admin")
            await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            action="competency_override", entity_type="hse_permit",
                            entity_id=permit.id,
                            after_data={"failed_workers": [r.full_name for r in failed],
                                        "reason": payload.reason})
        if ptype.requires_gas_test and not await has_valid_gas_test(db, permit, ptype, now):
            raise HTTPException(status_code=422,
                                detail="A passing gas test within the retest interval is required")
        if ptype.requires_isolation:
            applied = (
                await db.execute(
                    select(func.count(PermitIsolation.id)).where(
                        PermitIsolation.tenant_id == cu.tenant_id,
                        PermitIsolation.permit_id == permit.id,
                        PermitIsolation.applied_at.is_not(None),
                    )
                )
            ).scalar_one()
            if applied == 0:
                raise HTTPException(status_code=422,
                                    detail="At least one applied isolation is required")
        permit.issuer_user_id = cu.user_id
        await wf_transition(db, entity_kind="permit", entity=permit, to_status="issued",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_permit")

    elif action == "activate":
        if permit.valid_from and now < permit.valid_from:
            raise HTTPException(status_code=422, detail="Validity window has not started")
        if permit.valid_to and now > permit.valid_to:
            raise HTTPException(status_code=422, detail="Permit validity has expired")
        if ptype.requires_gas_test and not await has_valid_gas_test(db, permit, ptype, now):
            raise HTTPException(status_code=422, detail="Fresh passing gas test required")
        await wf_transition(db, entity_kind="permit", entity=permit, to_status="active",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_permit")

    elif action == "suspend":
        if not payload.reason:
            raise HTTPException(status_code=422, detail="Suspension reason is required")
        permit.suspension_reason = payload.reason
        await wf_transition(db, entity_kind="permit", entity=permit, to_status="suspended",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_permit", notes=payload.reason)

    elif action == "resume":
        if permit.status != "suspended":
            raise HTTPException(status_code=409, detail="Permit is not suspended")
        if permit.valid_to and now > permit.valid_to:
            raise HTTPException(status_code=422, detail="Permit validity has expired")
        if ptype.requires_gas_test and not await has_valid_gas_test(db, permit, ptype, now):
            raise HTTPException(status_code=422,
                                detail="Revalidation gas test required before resuming")
        await wf_transition(db, entity_kind="permit", entity=permit, to_status="active",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_permit")

    elif action == "receiver-signoff":
        if permit.status not in ("active", "suspended"):
            raise HTTPException(status_code=409, detail="Permit is not in a closable state")
        permit.receiver_signed_at = now
        await db.flush()
        await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                        action="receiver_signoff", entity_type="hse_permit",
                        entity_id=permit.id)

    elif action == "close":
        allowed = await check_permission(cu, "hse_permits", "close", db)
        if not allowed:
            raise HTTPException(status_code=403, detail="Permission denied: hse_permits.close")
        if permit.receiver_signed_at is None:
            raise HTTPException(status_code=422,
                                detail="Receiver sign-off required before closure")
        open_isolations = (
            await db.execute(
                select(PermitIsolation.isolation_point).where(
                    PermitIsolation.tenant_id == cu.tenant_id,
                    PermitIsolation.permit_id == permit.id,
                    PermitIsolation.applied_at.is_not(None),
                    PermitIsolation.removed_at.is_(None),
                )
            )
        ).scalars().all()
        if open_isolations:
            raise HTTPException(
                status_code=422,
                detail="Isolations not removed/verified: " + ", ".join(open_isolations),
            )
        permit.closed_at = now
        permit.closed_by = cu.user_id
        permit.closure_notes = payload.notes
        await wf_transition(db, entity_kind="permit", entity=permit, to_status="closed",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_permit", notes=payload.notes)

    elif action == "cancel":
        await wf_transition(db, entity_kind="permit", entity=permit, to_status="cancelled",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_permit", notes=payload.reason)

    else:
        raise HTTPException(status_code=404, detail=f"Unknown transition '{action}'")

    await db.refresh(permit)
    return {"status": permit.status, "permit_number": permit.permit_number}


routers: list[APIRouter] = [permit_types_router, router]
