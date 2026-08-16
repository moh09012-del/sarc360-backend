"""
PHEHSE 360 — Audit management: checklist, transitions, findings.
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse.action import Finding, HSEAction
from app.models.hse.audit_compliance import AuditChecklistItem, ComplianceStandard, HSEAudit
from app.models.hse.master import Contractor, Site
from app.schemas.hse.audit_compliance import (
    AuditChecklistItemIn, AuditChecklistItemRead, AuditChecklistResultIn,
    AuditCreate, AuditDetailRead, AuditFindingIn, AuditRead, AuditUpdate,
    TransitionRequest,
)
from app.services.audit import log_event
from app.services.hse.numbering import next_number
from app.services.hse.workflow import transition as wf_transition
from app.services.permissions import check_permission, require_permission

router = APIRouter(prefix="/hse/audits", tags=["HSE · Audits"])

_FKS = {"standard_id": ComplianceStandard, "site_id": Site, "contractor_id": Contractor}


async def _get_audit(db: AsyncSession, audit_id: uuid.UUID, tenant_id: uuid.UUID) -> HSEAudit:
    row = (
        await db.execute(
            select(HSEAudit).where(
                HSEAudit.id == audit_id, HSEAudit.tenant_id == tenant_id,
                HSEAudit.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Audit {audit_id} not found")
    return row


async def _items(db: AsyncSession, audit: HSEAudit) -> list[AuditChecklistItem]:
    return list(
        (
            await db.execute(
                select(AuditChecklistItem)
                .where(AuditChecklistItem.tenant_id == audit.tenant_id,
                       AuditChecklistItem.audit_id == audit.id)
                .order_by(AuditChecklistItem.item_no)
            )
        ).scalars()
    )


@router.get("", response_model=Page[AuditRead], summary="List audits")
async def list_audits(
    params: ListParams = Depends(),
    audit_type: str | None = Query(None),
    contractor_id: uuid.UUID | None = Query(None),
    standard_id: uuid.UUID | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_audits", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(HSEAudit).where(HSEAudit.tenant_id == cu.tenant_id, HSEAudit.is_deleted.is_(False))
    if params.status:
        q = q.where(HSEAudit.status == params.status)
    if params.site_id:
        q = q.where(HSEAudit.site_id == params.site_id)
    if audit_type:
        q = q.where(HSEAudit.audit_type == audit_type)
    if contractor_id:
        q = q.where(HSEAudit.contractor_id == contractor_id)
    if standard_id:
        q = q.where(HSEAudit.standard_id == standard_id)
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(HSEAudit.title.ilike(like), HSEAudit.audit_number.ilike(like)))
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(HSEAudit.created_at.desc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([AuditRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@router.post("", response_model=AuditRead, status_code=http_status.HTTP_201_CREATED,
             summary="Create audit")
async def create_audit(
    payload: AuditCreate,
    cu: CurrentUser = Depends(require_permission("hse_audits", "create")),
    db: AsyncSession = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    for f, m in _FKS.items():
        if data.get(f) is not None:
            await ensure_tenant_owned(db, m, data[f], cu.tenant_id, f)
    audit = HSEAudit(**data, tenant_id=cu.tenant_id,
                     audit_number=await next_number(db, cu.tenant_id, "AUD"),
                     created_by=cu.user_id)
    db.add(audit)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_audit", entity_id=audit.id,
                    after_data={"audit_number": audit.audit_number})
    await db.refresh(audit)
    return AuditRead.model_validate(audit)


@router.get("/{audit_id}", response_model=AuditDetailRead, summary="Get audit + checklist")
async def get_audit(
    audit_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_audits", "view")),
    db: AsyncSession = Depends(get_db),
):
    audit = await _get_audit(db, audit_id, cu.tenant_id)
    items = await _items(db, audit)
    out = AuditDetailRead.model_validate(audit)
    out.checklist = [AuditChecklistItemRead.model_validate(i) for i in items]
    return out


@router.patch("/{audit_id}", response_model=AuditRead, summary="Update audit")
async def update_audit(
    audit_id: uuid.UUID,
    payload: AuditUpdate,
    cu: CurrentUser = Depends(require_permission("hse_audits", "edit")),
    db: AsyncSession = Depends(get_db),
):
    audit = await _get_audit(db, audit_id, cu.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    for f, m in _FKS.items():
        if data.get(f) is not None:
            await ensure_tenant_owned(db, m, data[f], cu.tenant_id, f)
    before = {k: str(getattr(audit, k)) for k in data}
    for k, v in data.items():
        setattr(audit, k, v)
    audit.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="update", entity_type="hse_audit", entity_id=audit.id,
                    before_data=before, after_data={k: str(v) for k, v in data.items()})
    await db.refresh(audit)
    return AuditRead.model_validate(audit)


@router.put("/{audit_id}/checklist", response_model=list[AuditChecklistItemRead],
            summary="Replace checklist (planning only)")
async def replace_checklist(
    audit_id: uuid.UUID,
    payload: list[AuditChecklistItemIn],
    cu: CurrentUser = Depends(require_permission("hse_audits", "edit")),
    db: AsyncSession = Depends(get_db),
):
    audit = await _get_audit(db, audit_id, cu.tenant_id)
    if audit.status != "planned":
        raise HTTPException(status_code=409, detail="Checklist is locked after planning")
    nos = [i.item_no for i in payload]
    if len(nos) != len(set(nos)):
        raise HTTPException(status_code=422, detail="Duplicate item_no")
    for old in await _items(db, audit):
        await db.delete(old)
    await db.flush()
    rows = [
        AuditChecklistItem(tenant_id=cu.tenant_id, audit_id=audit.id,
                           item_no=i.item_no, requirement=i.requirement,
                           clause_ref=i.clause_ref)
        for i in payload
    ]
    db.add_all(rows)
    await db.flush()
    return [AuditChecklistItemRead.model_validate(r) for r in rows]


@router.patch("/{audit_id}/checklist/{item_id}", response_model=AuditChecklistItemRead,
              summary="Record checklist result (fieldwork only)")
async def set_checklist_result(
    audit_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: AuditChecklistResultIn,
    cu: CurrentUser = Depends(require_permission("hse_audits", "edit")),
    db: AsyncSession = Depends(get_db),
):
    audit = await _get_audit(db, audit_id, cu.tenant_id)
    if audit.status != "in_progress":
        raise HTTPException(status_code=409, detail="Results can only be recorded during fieldwork")
    item = (
        await db.execute(
            select(AuditChecklistItem).where(
                AuditChecklistItem.id == item_id,
                AuditChecklistItem.tenant_id == cu.tenant_id,
                AuditChecklistItem.audit_id == audit.id,
            )
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Checklist item not found")
    item.result = payload.result
    item.notes = payload.notes
    await db.flush()
    await db.refresh(item)
    return AuditChecklistItemRead.model_validate(item)


@router.post("/{audit_id}/findings", status_code=http_status.HTTP_201_CREATED,
             summary="Raise audit finding")
async def raise_finding(
    audit_id: uuid.UUID,
    payload: AuditFindingIn,
    cu: CurrentUser = Depends(require_permission("hse_audits", "edit")),
    db: AsyncSession = Depends(get_db),
):
    audit = await _get_audit(db, audit_id, cu.tenant_id)
    finding = Finding(
        tenant_id=cu.tenant_id,
        finding_number=await next_number(db, cu.tenant_id, "FND"),
        source_type="audit", source_id=audit.id,
        classification=payload.classification, severity=payload.severity,
        description=payload.description, requirement_ref=payload.requirement_ref,
        site_id=payload.site_id or audit.site_id, location_id=payload.location_id,
        created_by=cu.user_id,
    )
    db.add(finding)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_finding", entity_id=finding.id,
                    after_data={"finding_number": finding.finding_number,
                                "audit": audit.audit_number})
    return {"id": str(finding.id), "finding_number": finding.finding_number,
            "classification": finding.classification, "status": finding.status}


@router.post("/{audit_id}/transitions/{action}", summary="Audit lifecycle transition")
async def audit_transition(
    audit_id: uuid.UUID,
    action: str,
    payload: TransitionRequest | None = None,
    cu: CurrentUser = Depends(require_permission("hse_audits", "edit")),
    db: AsyncSession = Depends(get_db),
):
    audit = await _get_audit(db, audit_id, cu.tenant_id)

    if action == "start":
        await wf_transition(db, entity_kind="audit", entity=audit, to_status="in_progress",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_audit")
    elif action == "report":
        items = await _items(db, audit)
        evaluated = [i for i in items if i.result in ("conform", "nc_major", "nc_minor", "observation")]
        if evaluated:
            conform = sum(1 for i in evaluated if i.result == "conform")
            audit.score_pct = round(conform / len(evaluated) * 100, 2)
        audit.performed_date = audit.performed_date or datetime.now(tz=timezone.utc).date()
        await wf_transition(db, entity_kind="audit", entity=audit, to_status="reporting",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_audit")
    elif action == "close":
        allowed = await check_permission(cu, "hse_audits", "close", db)
        if not allowed:
            raise HTTPException(status_code=403, detail="Permission denied: hse_audits.close")
        open_findings = (
            await db.execute(
                select(Finding.finding_number).where(
                    Finding.tenant_id == cu.tenant_id,
                    Finding.source_type == "audit",
                    Finding.source_id == audit.id,
                    Finding.status == "open",
                    Finding.is_deleted.is_(False),
                )
            )
        ).scalars().all()
        if open_findings:
            raise HTTPException(
                status_code=422,
                detail="Open findings must be actioned/closed first: " + ", ".join(open_findings),
            )
        await wf_transition(db, entity_kind="audit", entity=audit, to_status="closed",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_audit")
    elif action == "cancel":
        await wf_transition(db, entity_kind="audit", entity=audit, to_status="cancelled",
                            tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                            entity_type="hse_audit",
                            notes=payload.notes if payload else None)
    else:
        raise HTTPException(status_code=404, detail=f"Unknown transition '{action}'")

    await db.refresh(audit)
    return {"status": audit.status, "score_pct": float(audit.score_pct) if audit.score_pct else None}


routers: list[APIRouter] = [router]
