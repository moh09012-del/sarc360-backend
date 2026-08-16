"""
PHEHSE 360 — training router: courses/requirements (factory), records and
the computed Training Matrix.

Matrix matching mirrors kpi_engine.calc_training_compliance_pct exactly:
mandatory-for-all courses + job_title/department requirements; a pair is
covered by a passed/attended record with no expiry or expiry >= today.
"""
import calendar
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_conventions import ListParams, Page, ensure_tenant_owned
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse.master import Activity
from app.models.hse.person import Person
from app.models.hse.platform import Document
from app.models.hse.training import TrainingCourse, TrainingRecord, TrainingRequirement
from app.schemas.hse.training import (
    TrainingCourseCreate, TrainingCourseRead, TrainingCourseUpdate,
    TrainingRecordCreate, TrainingRecordRead, TrainingRecordUpdate,
    TrainingRequirementCreate, TrainingRequirementRead, TrainingRequirementUpdate,
)
from app.routers.hse.factory import build_crud_router
from app.services.audit import log_event
from app.services.permissions import require_permission

EXPIRING_WINDOW_DAYS = 60


def add_months(d: date, months: int) -> date:
    """d + months, clamping the day to the target month's length."""
    total = d.month - 1 + months
    year, month = d.year + total // 12, total % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


courses_router = build_crud_router(
    model=TrainingCourse, prefix="/hse/training-courses", tag="HSE · Training Courses",
    module="hse_training",
    schema_create=TrainingCourseCreate, schema_update=TrainingCourseUpdate,
    schema_read=TrainingCourseRead,
    entity_type="hse_training_course", search_fields=["code", "title", "category"],
    default_sort="code",
)

requirements_router = build_crud_router(
    model=TrainingRequirement, prefix="/hse/training-requirements",
    tag="HSE · Training Requirements", module="hse_training",
    schema_create=TrainingRequirementCreate, schema_update=TrainingRequirementUpdate,
    schema_read=TrainingRequirementRead,
    entity_type="hse_training_requirement",
    fk_checks={"course_id": TrainingCourse, "activity_id": Activity},
)


# ── Records (hand-written: expiry derivation) ────────────────────────────────
records_router = APIRouter(prefix="/hse/training-records", tags=["HSE · Training Records"])


async def _get_record(db: AsyncSession, record_id: uuid.UUID, tenant_id: uuid.UUID) -> TrainingRecord:
    row = (
        await db.execute(
            select(TrainingRecord).where(
                TrainingRecord.id == record_id,
                TrainingRecord.tenant_id == tenant_id,
                TrainingRecord.is_deleted.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Training record {record_id} not found")
    return row


@records_router.get("", response_model=Page[TrainingRecordRead], summary="List training records")
async def list_records(
    params: ListParams = Depends(),
    person_id: uuid.UUID | None = Query(None),
    course_id: uuid.UUID | None = Query(None),
    expiring_within_days: int | None = Query(None, ge=1),
    expired: bool = Query(False),
    cu: CurrentUser = Depends(require_permission("hse_training", "view")),
    db: AsyncSession = Depends(get_db),
):
    today = date.today()
    q = select(TrainingRecord).where(TrainingRecord.tenant_id == cu.tenant_id,
                                     TrainingRecord.is_deleted.is_(False))
    if person_id:
        q = q.where(TrainingRecord.person_id == person_id)
    if course_id:
        q = q.where(TrainingRecord.course_id == course_id)
    if expiring_within_days is not None:
        q = q.where(TrainingRecord.expiry_date.is_not(None),
                    TrainingRecord.expiry_date >= today,
                    TrainingRecord.expiry_date <= today + timedelta(days=expiring_within_days))
    if expired:
        q = q.where(TrainingRecord.expiry_date.is_not(None),
                    TrainingRecord.expiry_date < today)

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await db.execute(q.order_by(TrainingRecord.completed_date.desc())
                         .offset(params.offset).limit(params.page_size))
    ).scalars().all()
    return Page.build([TrainingRecordRead.model_validate(r) for r in rows],
                      total, params.page, params.page_size)


@records_router.post("", response_model=TrainingRecordRead,
                     status_code=http_status.HTTP_201_CREATED, summary="Record completed training")
async def create_record(
    payload: TrainingRecordCreate,
    cu: CurrentUser = Depends(require_permission("hse_training", "create")),
    db: AsyncSession = Depends(get_db),
):
    await ensure_tenant_owned(db, Person, payload.person_id, cu.tenant_id, "person")
    course = await ensure_tenant_owned(db, TrainingCourse, payload.course_id, cu.tenant_id, "course")
    await ensure_tenant_owned(db, Document, payload.certificate_document_id,
                              cu.tenant_id, "certificate_document")

    data = payload.model_dump(exclude_unset=True)
    if data.get("expiry_date") is None and course.validity_months:
        data["expiry_date"] = add_months(payload.completed_date, course.validity_months)

    record = TrainingRecord(**data, tenant_id=cu.tenant_id, created_by=cu.user_id)
    db.add(record)
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="create", entity_type="hse_training_record", entity_id=record.id,
                    after_data={k: str(v) for k, v in data.items() if v is not None})
    await db.refresh(record)
    return TrainingRecordRead.model_validate(record)


@records_router.patch("/{record_id}", response_model=TrainingRecordRead,
                      summary="Update training record")
async def update_record(
    record_id: uuid.UUID,
    payload: TrainingRecordUpdate,
    cu: CurrentUser = Depends(require_permission("hse_training", "edit")),
    db: AsyncSession = Depends(get_db),
):
    record = await _get_record(db, record_id, cu.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    if "certificate_document_id" in data:
        await ensure_tenant_owned(db, Document, data["certificate_document_id"],
                                  cu.tenant_id, "certificate_document")
    if "completed_date" in data and "expiry_date" not in data:
        course = (
            await db.execute(select(TrainingCourse).where(TrainingCourse.id == record.course_id))
        ).scalar_one()
        if course.validity_months:
            data["expiry_date"] = add_months(data["completed_date"], course.validity_months)

    before = {k: str(getattr(record, k)) for k in data if hasattr(record, k)}
    for k, v in data.items():
        setattr(record, k, v)
    record.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="update", entity_type="hse_training_record", entity_id=record.id,
                    before_data=before, after_data={k: str(v) for k, v in data.items()})
    await db.refresh(record)
    return TrainingRecordRead.model_validate(record)


@records_router.delete("/{record_id}", status_code=http_status.HTTP_204_NO_CONTENT,
                       summary="Delete training record (soft)")
async def delete_record(
    record_id: uuid.UUID,
    cu: CurrentUser = Depends(require_permission("hse_training", "delete")),
    db: AsyncSession = Depends(get_db),
):
    record = await _get_record(db, record_id, cu.tenant_id)
    record.is_deleted = True
    record.updated_by = cu.user_id
    await db.flush()
    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="delete", entity_type="hse_training_record", entity_id=record.id)


# ── Training matrix ──────────────────────────────────────────────────────────
matrix_router = APIRouter(prefix="/hse/training", tags=["HSE · Training Matrix"])


@matrix_router.get("/matrix", summary="Training matrix (required vs held)")
async def training_matrix(
    person_id: uuid.UUID | None = Query(None),
    site_id: uuid.UUID | None = Query(None),
    department: str | None = Query(None),
    cu: CurrentUser = Depends(require_permission("hse_training", "view")),
    db: AsyncSession = Depends(get_db),
):
    today = date.today()

    persons_q = select(Person).where(
        Person.tenant_id == cu.tenant_id, Person.is_active.is_(True), Person.is_deleted.is_(False)
    )
    if person_id is not None:
        persons_q = persons_q.where(Person.id == person_id)
    if site_id is not None:
        persons_q = persons_q.where(Person.site_id == site_id)
    if department is not None:
        persons_q = persons_q.where(Person.department == department)
    persons = (await db.execute(persons_q.order_by(Person.full_name.asc()))).scalars().all()

    reqs = (
        await db.execute(
            select(TrainingRequirement).where(
                TrainingRequirement.tenant_id == cu.tenant_id,
                TrainingRequirement.is_active.is_(True),
            )
        )
    ).scalars().all()
    mandatory_courses = {
        c.id
        for c in (
            await db.execute(
                select(TrainingCourse).where(
                    TrainingCourse.tenant_id == cu.tenant_id,
                    TrainingCourse.is_mandatory.is_(True),
                    TrainingCourse.is_deleted.is_(False),
                )
            )
        ).scalars()
    }
    courses = {
        c.id: c
        for c in (
            await db.execute(select(TrainingCourse).where(TrainingCourse.tenant_id == cu.tenant_id))
        ).scalars()
    }

    # best passed/attended record per (person, course): no-expiry beats any date
    recs = (
        await db.execute(
            select(TrainingRecord.person_id, TrainingRecord.course_id, TrainingRecord.expiry_date)
            .where(
                TrainingRecord.tenant_id == cu.tenant_id,
                TrainingRecord.is_deleted.is_(False),
                TrainingRecord.result.in_(["passed", "attended"]),
            )
        )
    ).all()
    best: dict[tuple[uuid.UUID, uuid.UUID], date | None] = {}
    for pid, cid, expiry in recs:
        key = (pid, cid)
        if key in best and (best[key] is None or (expiry is not None and expiry <= best[key])):
            continue
        best[key] = expiry

    summary = {"compliant": 0, "expiring": 0, "expired": 0, "not_trained": 0}
    rows = []
    for p in persons:
        needed: set[uuid.UUID] = set(mandatory_courses)
        for r in reqs:
            if r.requirement_type == "job_title" and r.job_title and p.job_title == r.job_title:
                needed.add(r.course_id)
            elif r.requirement_type == "department" and r.department and p.department == r.department:
                needed.add(r.course_id)

        course_rows = []
        covered = 0
        for cid in sorted(needed, key=lambda c: courses[c].code if c in courses else ""):
            key = (p.id, cid)
            if key not in best:
                status = "not_trained"
                expiry = None
            else:
                expiry = best[key]
                if expiry is None or expiry >= today:
                    covered += 1
                    status = (
                        "expiring"
                        if expiry is not None and expiry < today + timedelta(days=EXPIRING_WINDOW_DAYS)
                        else "compliant"
                    )
                else:
                    status = "expired"
            summary[status] += 1
            course = courses.get(cid)
            course_rows.append({
                "course_id": cid,
                "code": course.code if course else None,
                "title": course.title if course else None,
                "status": status,
                "expiry_date": expiry,
            })

        rows.append({
            "person_id": p.id,
            "person_number": p.person_number,
            "full_name": p.full_name,
            "job_title": p.job_title,
            "courses": course_rows,
            "compliance_pct": round(covered / len(needed) * 100, 1) if needed else None,
        })

    total_pairs = sum(summary.values())
    covered_pairs = summary["compliant"] + summary["expiring"]
    return {
        "rows": rows,
        "summary": {
            **summary,
            "compliance_pct": round(covered_pairs / total_pairs * 100, 1) if total_pairs else None,
        },
    }


routers: list[APIRouter] = [courses_router, requirements_router, records_router, matrix_router]
