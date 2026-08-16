"""
PHEHSE 360 — bulk imports (.xlsx / .csv by header name, case-insensitive).

Both endpoints share the pattern: dry_run=true returns a validation preview,
dry_run=false commits valid rows one-by-one under savepoints so a bad row
rolls back alone and the rest of the batch survives.
"""
import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import CurrentUser
from app.models.hse.master import Contractor, Site
from app.models.hse.person import Person
from app.models.hse.training import TrainingCourse, TrainingRecord
from app.routers.hse.training import add_months
from app.services.audit import log_event
from app.services.hse.numbering import next_number
from app.services.permissions import require_permission

router = APIRouter(prefix="/hse/import", tags=["HSE · Imports"])


def _cell(value) -> str | date | None:
    """Normalize a parsed cell: strip strings, unwrap dates, empty → None."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    s = str(value).strip()
    return s or None


async def _parse_upload(file: UploadFile, required: list[str]) -> list[tuple[int, dict]]:
    """Return [(row_number, {header: value})] — header row is row 1."""
    content = await file.read()
    name = (file.filename or "").lower()
    if name.endswith(".xlsx"):
        ws = load_workbook(io.BytesIO(content), read_only=True, data_only=True).active
        raw = [tuple(r) for r in ws.iter_rows(values_only=True)]
    elif name.endswith(".csv"):
        raw = [tuple(r) for r in csv.reader(io.StringIO(content.decode("utf-8-sig")))]
    else:
        raise HTTPException(status_code=422, detail="Only .xlsx or .csv files are supported")

    if not raw:
        raise HTTPException(status_code=422, detail="File is empty")
    headers = [str(h).strip().lower() if h is not None else "" for h in raw[0]]
    missing = [c for c in required if c not in headers]
    if missing:
        raise HTTPException(status_code=422, detail=f"Missing required columns: {', '.join(missing)}")

    rows: list[tuple[int, dict]] = []
    for i, values in enumerate(raw[1:], start=2):
        parsed = {h: _cell(v) for h, v in zip(headers, values) if h}
        if any(v is not None for v in parsed.values()):
            rows.append((i, parsed))
    return rows


def _as_str(value) -> str | None:
    return str(value) if value is not None else None


# ── Contractor workers ───────────────────────────────────────────────────────
@router.post("/contractor-workers", summary="Import contractor workers")
async def import_contractor_workers(
    file: UploadFile = File(...),
    dry_run: bool = Query(True),
    cu: CurrentUser = Depends(require_permission("hse_persons", "create")),
    db: AsyncSession = Depends(get_db),
):
    rows = await _parse_upload(file, required=["full_name", "contractor_code"])

    contractors = {
        code.lower(): cid
        for cid, code in (
            await db.execute(
                select(Contractor.id, Contractor.code).where(
                    Contractor.tenant_id == cu.tenant_id, Contractor.is_deleted.is_(False)
                )
            )
        ).all()
    }
    sites = {
        code.lower(): sid
        for sid, code in (
            await db.execute(
                select(Site.id, Site.code).where(
                    Site.tenant_id == cu.tenant_id, Site.is_deleted.is_(False)
                )
            )
        ).all()
    }
    # includes soft-deleted rows: the unique constraint spans them too
    existing_numbers = {
        n for (n,) in (
            await db.execute(select(Person.person_number).where(Person.tenant_id == cu.tenant_id))
        ).all()
    }

    errors: list[dict] = []
    duplicates = 0
    valid_rows: list[tuple[int, dict]] = []
    seen_numbers: set[str] = set()
    sample: list[dict] = []

    for row_no, r in rows:
        parsed = {
            "person_number": _as_str(r.get("person_number")),
            "full_name": _as_str(r.get("full_name")),
            "job_title": _as_str(r.get("job_title")),
            "id_number": _as_str(r.get("id_number")),
            "contractor_code": _as_str(r.get("contractor_code")),
            "site_code": _as_str(r.get("site_code")),
            "phone": _as_str(r.get("phone")),
            "email": _as_str(r.get("email")),
        }
        if len(sample) < 10:
            sample.append({"row": row_no, **parsed})

        problems = []
        if not parsed["full_name"]:
            problems.append("full_name is required")
        if not parsed["contractor_code"]:
            problems.append("contractor_code is required")
        elif parsed["contractor_code"].lower() not in contractors:
            problems.append(f"unknown contractor_code '{parsed['contractor_code']}'")
        if parsed["site_code"] and parsed["site_code"].lower() not in sites:
            problems.append(f"unknown site_code '{parsed['site_code']}'")

        pn = parsed["person_number"]
        if pn and (pn in existing_numbers or pn in seen_numbers):
            duplicates += 1
            problems.append("duplicate")
        if pn:
            seen_numbers.add(pn)

        if problems:
            errors.append({"row": row_no, "error": "; ".join(problems)})
        else:
            valid_rows.append((row_no, parsed))

    preview = {
        "total": len(rows),
        "valid": len(valid_rows),
        "invalid": len(errors),
        "duplicates": duplicates,
        "errors": errors,
        "sample": sample,
    }
    if dry_run:
        return preview

    inserted = 0
    for row_no, parsed in valid_rows:
        try:
            async with db.begin_nested():
                number = parsed["person_number"] or await next_number(db, cu.tenant_id, "CW")
                person = Person(
                    tenant_id=cu.tenant_id,
                    person_type="contractor",
                    contractor_id=contractors[parsed["contractor_code"].lower()],
                    person_number=number,
                    full_name=parsed["full_name"],
                    job_title=parsed["job_title"],
                    id_number=parsed["id_number"],
                    site_id=sites[parsed["site_code"].lower()] if parsed["site_code"] else None,
                    phone=parsed["phone"],
                    email=parsed["email"],
                    created_by=cu.user_id,
                )
                db.add(person)
                await db.flush()
                await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                                action="create", entity_type="hse_person", entity_id=person.id,
                                after_data={"person_number": number,
                                            "full_name": parsed["full_name"],
                                            "source": "import"})
            inserted += 1
        except Exception as exc:
            errors.append({"row": row_no, "error": f"insert failed: {str(exc)[:200]}"})

    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="import", entity_type="hse_person",
                    after_data={"file": file.filename or "", "total": str(len(rows)),
                                "inserted": str(inserted), "failed": str(len(errors))})
    return {**preview, "invalid": len(errors), "errors": errors, "inserted": inserted}


# ── Training records ─────────────────────────────────────────────────────────
_RESULTS = {"passed", "failed", "attended"}


@router.post("/training-records", summary="Import training records")
async def import_training_records(
    file: UploadFile = File(...),
    dry_run: bool = Query(True),
    cu: CurrentUser = Depends(require_permission("hse_training", "create")),
    db: AsyncSession = Depends(get_db),
):
    rows = await _parse_upload(file, required=["person_number", "course_code", "completed_date"])

    persons = {
        number: pid
        for pid, number in (
            await db.execute(
                select(Person.id, Person.person_number).where(
                    Person.tenant_id == cu.tenant_id, Person.is_deleted.is_(False)
                )
            )
        ).all()
    }
    courses = {
        c.code.lower(): c
        for c in (
            await db.execute(
                select(TrainingCourse).where(
                    TrainingCourse.tenant_id == cu.tenant_id,
                    TrainingCourse.is_deleted.is_(False),
                )
            )
        ).scalars()
    }

    errors: list[dict] = []
    valid_rows: list[tuple[int, dict]] = []
    sample: list[dict] = []

    for row_no, r in rows:
        person_number = _as_str(r.get("person_number"))
        course_code = _as_str(r.get("course_code"))
        raw_completed = r.get("completed_date")
        result = (_as_str(r.get("result")) or "passed").lower()
        raw_score = r.get("score")
        provider = _as_str(r.get("provider"))
        if len(sample) < 10:
            sample.append({"row": row_no, "person_number": person_number,
                           "course_code": course_code, "completed_date": _as_str(raw_completed),
                           "score": _as_str(raw_score), "result": result, "provider": provider})

        problems = []
        if not person_number:
            problems.append("person_number is required")
        elif person_number not in persons:
            problems.append(f"unknown person_number '{person_number}'")
        course = courses.get(course_code.lower()) if course_code else None
        if not course_code:
            problems.append("course_code is required")
        elif course is None:
            problems.append(f"unknown course_code '{course_code}'")

        completed: date | None = None
        if raw_completed is None:
            problems.append("completed_date is required")
        elif isinstance(raw_completed, date):
            completed = raw_completed
        else:
            try:
                completed = date.fromisoformat(str(raw_completed))
            except ValueError:
                problems.append(f"invalid completed_date '{raw_completed}' (expected YYYY-MM-DD)")

        if result not in _RESULTS:
            problems.append(f"invalid result '{result}'")

        score: Decimal | None = None
        if raw_score is not None:
            try:
                score = Decimal(str(raw_score))
            except InvalidOperation:
                problems.append(f"invalid score '{raw_score}'")

        if problems:
            errors.append({"row": row_no, "error": "; ".join(problems)})
        else:
            valid_rows.append((row_no, {
                "person_id": persons[person_number],
                "course": course,
                "completed_date": completed,
                "result": result,
                "score": score,
                "provider": provider,
            }))

    preview = {
        "total": len(rows),
        "valid": len(valid_rows),
        "invalid": len(errors),
        "errors": errors,
        "sample": sample,
    }
    if dry_run:
        return preview

    inserted = 0
    for row_no, v in valid_rows:
        course: TrainingCourse = v["course"]
        try:
            async with db.begin_nested():
                record = TrainingRecord(
                    tenant_id=cu.tenant_id,
                    person_id=v["person_id"],
                    course_id=course.id,
                    completed_date=v["completed_date"],
                    expiry_date=add_months(v["completed_date"], course.validity_months)
                    if course.validity_months else None,
                    result=v["result"],
                    score=v["score"],
                    provider=v["provider"],
                    created_by=cu.user_id,
                )
                db.add(record)
                await db.flush()
                await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                                action="create", entity_type="hse_training_record",
                                entity_id=record.id,
                                after_data={"person_id": str(v["person_id"]),
                                            "course": course.code, "source": "import"})
            inserted += 1
        except Exception as exc:
            errors.append({"row": row_no, "error": f"insert failed: {str(exc)[:200]}"})

    await log_event(db, tenant_id=cu.tenant_id, actor_user_id=cu.user_id,
                    action="import", entity_type="hse_training_record",
                    after_data={"file": file.filename or "", "total": str(len(rows)),
                                "inserted": str(inserted), "failed": str(len(errors))})
    return {**preview, "invalid": len(errors), "errors": errors, "inserted": inserted}


routers: list[APIRouter] = [router]
