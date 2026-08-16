"""
PHEHSE 360 — ONE document/evidence engine: upload, link, download.
"""
import uuid
from datetime import date, timedelta

from fastapi import (
    APIRouter, Depends, File, Form, HTTPException, Query, UploadFile,
    status as http_status,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse.action import HSEAction
from app.models.hse.audit_compliance import HSEAudit
from app.models.hse.emergency import EmergencyPlan
from app.models.hse.environment import WasteRecord
from app.models.hse.incident import Incident
from app.models.hse.inspection import Inspection
from app.models.hse.master import Contractor
from app.models.hse.permit import Permit
from app.models.hse.person import Person
from app.models.hse.platform import Document, DocumentLink
from app.models.hse.risk import Risk
from app.models.hse.training import TrainingRecord
from app.schemas.hse.platform import DocumentLinkIn, DocumentRead, DocumentUpdate
from app.services.audit import log_event
from app.services.hse.storage import resolve_file, save_file
from app.services.permissions import require_permission

router = APIRouter(prefix="/hse/documents", tags=["HSE · Documents"])

# entity_type → model (the linkable-entity registry)
ENTITY_MODELS = {
    "person": Person,
    "incident": Incident,
    "permit": Permit,
    "inspection": Inspection,
    "audit": HSEAudit,
    "action": HSEAction,
    "risk": Risk,
    "contractor": Contractor,
    "training_record": TrainingRecord,
    "emergency_plan": EmergencyPlan,
    "waste_record": WasteRecord,
}


async def _validate_entity(db: AsyncSession, tenant_id: uuid.UUID,
                           entity_type: str, entity_id: uuid.UUID) -> None:
    model = ENTITY_MODELS.get(entity_type)
    if model is None:
        raise HTTPException(status_code=422,
                            detail=f"Unknown entity_type; allowed: {sorted(ENTITY_MODELS)}")
    row = (
        await db.execute(
            select(model.id).where(model.id == entity_id, model.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"{entity_type} {entity_id} not found")


async def _get_doc(db: AsyncSession, doc_id: uuid.UUID, tenant_id: uuid.UUID) -> Document:
    row = (
        await db.execute(
            select(Document).where(Document.id == doc_id, Document.tenant_id == tenant_id,
                                   Document.is_deleted.is_(False))
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return row


@router.get("", response_model=Page[DocumentRead], summary="List documents")
async def list_documents(
    params: ListParams = Depends(),
    category: str | None = Query(None),
    entity_type: str | None = Query(None),
    entity_id: uuid.UUID | None = Query(None),
    expiring_within_days: int | None = Query(None, ge=1, le=365),
    cu: CurrentUser = Depends(require_permission("hse_documents", "view")),
    db: AsyncSession = Depends(get_db),
):
    q = select(Document).where(Document.tenant_id == cu.tenant_id,
                               Document.is_deleted.is_(False))
    if category:
        q = q.where(Document.category == category)
    if entity_type and entity_id:
        q = q.join(DocumentLink, DocumentLink.document_id == Document.id).where(
            DocumentLink.tenant_id == cu.tenant_id,
            DocumentLink.entity_type == entity_type,
            DocumentLink.entity_id == entity_id,
        )
    if expiring_within_days:
        horizon = date.today() + timedelta(days=expiring_within_days)
        q = q.where(Document.expiry_date.is_not(None), Document.expiry_date <= horizon)
    if params.search:
        like = f"%{params.search}%"
        q = q.where(or_(Document.title.ilike(like), Document.file_name.ilike(like)))
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(Document.created_at.desc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([DocumentRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@router.post("", response_model=DocumentRead, status_code=http_status.HTTP_201_CREATED,
             summary="Upload document")
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(...),
    category: str | None = Form(None),
    expiry_date: date | None = Form(None),
    review_date: date | None = Form(None),
    entity_type: str | None = Form(None),
    entity_id: uuid.UUID | None = Form(None),
    cu: CurrentUser = Depends(require_permission("hse_documents", "create")),
    db: AsyncSession = Depends(get_db),
):
    if entity_type and entity_id:
        await _validate_entity(db, cu.tenant_id, entity_type, entity_id)

    storage_path, content_type, size = await save_file(cu.tenant_id, file)
    doc = Document(
        tenant_id=cu.tenant_id, title=title, category=category,
        file_name=file.filename or "upload", storage_path=storage_path,
        content_type=content_type, size_bytes=size,
        owner_user_id=cu.user_id, expiry_date=expiry_date, review_date=review_date,
        created_by=cu.user_id,
    )
    db.add(doc)
    await db.flush()
    if entity_type and entity_id:
        db.add(DocumentLink(tenant_id=cu.tenant_id, document_id=doc.id,
                            entity_type=entity_type, entity_id=entity_id))
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_document", entity_id=doc.id,
                    after_data={"title": title, "file": doc.file_name, "size": size})
    await db.refresh(doc)
    return DocumentRead.model_validate(doc)


@router.get("/{doc_id}/download", summary="Download document")
async def download_document(
    doc_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_documents", "view")),
    db: AsyncSession = Depends(get_db),
):
    doc = await _get_doc(db, doc_id, cu.tenant_id)
    path = resolve_file(doc.storage_path)
    return FileResponse(
        path,
        media_type=doc.content_type or "application/octet-stream",
        filename=doc.file_name,
        headers={
            "Content-Disposition": f'attachment; filename="{doc.file_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch("/{doc_id}", response_model=DocumentRead, summary="Update document metadata")
async def update_document(
    doc_id: uuid.UUID,
    payload: DocumentUpdate,
    cu: CurrentUser = Depends(require_permission("hse_documents", "edit")),
    db: AsyncSession = Depends(get_db),
):
    doc = await _get_doc(db, doc_id, cu.tenant_id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(doc, k, v)
    doc.updated_by = cu.user_id
    await db.flush()
    await db.refresh(doc)
    return DocumentRead.model_validate(doc)


@router.post("/{doc_id}/links", status_code=http_status.HTTP_201_CREATED,
             summary="Link document to an entity")
async def add_link(
    doc_id: uuid.UUID,
    payload: DocumentLinkIn,
    cu: CurrentUser = Depends(require_permission("hse_documents", "edit")),
    db: AsyncSession = Depends(get_db),
):
    doc = await _get_doc(db, doc_id, cu.tenant_id)
    await _validate_entity(db, cu.tenant_id, payload.entity_type, payload.entity_id)
    exists = (
        await db.execute(
            select(DocumentLink).where(
                DocumentLink.tenant_id == cu.tenant_id,
                DocumentLink.document_id == doc.id,
                DocumentLink.entity_type == payload.entity_type,
                DocumentLink.entity_id == payload.entity_id,
            )
        )
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail="Already linked")
    link = DocumentLink(tenant_id=cu.tenant_id, document_id=doc.id,
                        entity_type=payload.entity_type, entity_id=payload.entity_id)
    db.add(link)
    await db.flush()
    return {"id": str(link.id)}


@router.delete("/{doc_id}", status_code=http_status.HTTP_204_NO_CONTENT,
               summary="Delete document (soft)")
async def delete_document(
    doc_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_documents", "delete")),
    db: AsyncSession = Depends(get_db),
):
    doc = await _get_doc(db, doc_id, cu.tenant_id)
    doc.is_deleted = True
    doc.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="delete", entity_type="hse_document", entity_id=doc.id)


routers: list[APIRouter] = [router]
