"""
PHEHSE 360 — permit service: competency verification + gas evaluation.

verify_workers() is the safety gate for issuance (council A21): required
courses come from permit-type mandates + activity-matched training
requirements; a worker passes iff every required course has a valid record
whose expiry covers the permit validity end. Results are snapshotted on
permit_workers so the permit remains auditable after records change.
"""
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.hse.permit import Permit, PermitType, PermitTypeCourse, PermitWorker
from app.models.hse.person import Person
from app.models.hse.training import TrainingCourse, TrainingRecord, TrainingRequirement


@dataclass
class WorkerVerification:
    person_id: uuid.UUID
    person_number: str
    full_name: str
    passed: bool
    missing_courses: list[str] = field(default_factory=list)
    expiring_courses: list[str] = field(default_factory=list)


async def required_course_ids(
    db: AsyncSession, tenant_id: uuid.UUID, permit_type_id: uuid.UUID,
    activity_id: uuid.UUID | None,
) -> dict[uuid.UUID, str]:
    """Course id → code required for this permit. Type mandates + activity requirements."""
    out: dict[uuid.UUID, str] = {}
    rows = (
        await db.execute(
            select(TrainingCourse.id, TrainingCourse.code)
            .join(PermitTypeCourse, PermitTypeCourse.course_id == TrainingCourse.id)
            .where(
                PermitTypeCourse.tenant_id == tenant_id,
                PermitTypeCourse.permit_type_id == permit_type_id,
                TrainingCourse.is_deleted.is_(False),
            )
        )
    ).all()
    out.update({r[0]: r[1] for r in rows})

    if activity_id is not None:
        rows = (
            await db.execute(
                select(TrainingCourse.id, TrainingCourse.code)
                .join(TrainingRequirement, TrainingRequirement.course_id == TrainingCourse.id)
                .where(
                    TrainingRequirement.tenant_id == tenant_id,
                    TrainingRequirement.requirement_type == "activity",
                    TrainingRequirement.activity_id == activity_id,
                    TrainingRequirement.is_active.is_(True),
                    TrainingCourse.is_deleted.is_(False),
                )
            )
        ).all()
        out.update({r[0]: r[1] for r in rows})
    return out


async def verify_workers(
    db: AsyncSession,
    permit: Permit,
    *,
    snapshot: bool = True,
) -> list[WorkerVerification]:
    """
    Verify every worker on the permit against required courses.
    Validity horizon = permit.valid_to date (fallback: today).
    When snapshot=True the result is written to permit_workers.
    """
    horizon: date = permit.valid_to.date() if permit.valid_to else datetime.now(tz=timezone.utc).date()
    required = await required_course_ids(
        db, permit.tenant_id, permit.permit_type_id, permit.activity_id
    )

    workers = (
        await db.execute(
            select(PermitWorker, Person)
            .join(Person, Person.id == PermitWorker.person_id)
            .where(
                PermitWorker.tenant_id == permit.tenant_id,
                PermitWorker.permit_id == permit.id,
            )
        )
    ).all()

    results: list[WorkerVerification] = []
    for pw, person in workers:
        if not required:
            v = WorkerVerification(person.id, person.person_number, person.full_name, True)
        else:
            recs = (
                await db.execute(
                    select(TrainingRecord.course_id, TrainingRecord.expiry_date)
                    .where(
                        TrainingRecord.tenant_id == permit.tenant_id,
                        TrainingRecord.person_id == person.id,
                        TrainingRecord.course_id.in_(required.keys()),
                        TrainingRecord.result.in_(["passed", "attended"]),
                        TrainingRecord.is_deleted.is_(False),
                    )
                )
            ).all()
            # best record per course (latest expiry; None = never expires)
            best: dict[uuid.UUID, date | None] = {}
            for cid, exp in recs:
                if cid not in best:
                    best[cid] = exp
                elif exp is None or (best[cid] is not None and exp > best[cid]):
                    best[cid] = exp

            missing, expiring = [], []
            for cid, code in required.items():
                if cid not in best:
                    missing.append(code)
                else:
                    exp = best[cid]
                    if exp is not None and exp < horizon:
                        expiring.append(f"{code} (expires {exp})")
            v = WorkerVerification(
                person.id, person.person_number, person.full_name,
                passed=not missing and not expiring,
                missing_courses=missing, expiring_courses=expiring,
            )

        if snapshot:
            pw.competency_verified = v.passed
            notes = []
            if v.missing_courses:
                notes.append("missing: " + ", ".join(v.missing_courses))
            if v.expiring_courses:
                notes.append("insufficient validity: " + ", ".join(v.expiring_courses))
            pw.verification_notes = "; ".join(notes) or None
        results.append(v)

    if snapshot:
        await db.flush()
    return results


def evaluate_gas_test(
    ptype: PermitType,
    *,
    oxygen_pct,
    lel_pct,
    h2s_ppm,
    co_ppm,
) -> tuple[str, list[str]]:
    """Evaluate readings against the permit type limits. Returns (result, failures)."""
    failures: list[str] = []
    if ptype.o2_min_pct is not None and oxygen_pct is not None and oxygen_pct < ptype.o2_min_pct:
        failures.append(f"O2 {oxygen_pct}% < min {ptype.o2_min_pct}%")
    if ptype.o2_max_pct is not None and oxygen_pct is not None and oxygen_pct > ptype.o2_max_pct:
        failures.append(f"O2 {oxygen_pct}% > max {ptype.o2_max_pct}%")
    if ptype.o2_min_pct is not None and oxygen_pct is None:
        failures.append("O2 reading required")
    if ptype.lel_max_pct is not None:
        if lel_pct is None:
            failures.append("LEL reading required")
        elif lel_pct > ptype.lel_max_pct:
            failures.append(f"LEL {lel_pct}% > max {ptype.lel_max_pct}%")
    if ptype.h2s_max_ppm is not None:
        if h2s_ppm is None:
            failures.append("H2S reading required")
        elif h2s_ppm > ptype.h2s_max_ppm:
            failures.append(f"H2S {h2s_ppm}ppm > max {ptype.h2s_max_ppm}ppm")
    if ptype.co_max_ppm is not None:
        if co_ppm is None:
            failures.append("CO reading required")
        elif co_ppm > ptype.co_max_ppm:
            failures.append(f"CO {co_ppm}ppm > max {ptype.co_max_ppm}ppm")
    return ("fail" if failures else "pass"), failures


async def has_valid_gas_test(
    db: AsyncSession, permit: Permit, ptype: PermitType, at: datetime | None = None
) -> bool:
    """A passing gas test exists and is fresh (within the retest interval)."""
    from app.models.hse.permit import PermitGasTest

    at = at or datetime.now(tz=timezone.utc)
    q = (
        select(PermitGasTest)
        .where(
            PermitGasTest.tenant_id == permit.tenant_id,
            PermitGasTest.permit_id == permit.id,
            PermitGasTest.result == "pass",
        )
        .order_by(PermitGasTest.tested_at.desc())
        .limit(1)
    )
    latest = (await db.execute(q)).scalar_one_or_none()
    if latest is None:
        return False
    if ptype.gas_test_interval_hours is None:
        return True
    age_hours = (at - latest.tested_at).total_seconds() / 3600
    return age_hours <= ptype.gas_test_interval_hours
