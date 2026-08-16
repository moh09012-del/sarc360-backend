"""
PHEHSE 360 — person sync: keep hse_persons in step with employees.

ENTER ONCE → USE EVERYWHERE: creating/updating an employee automatically
creates/updates its HSE person projection. Called from the employees router
after create/update; also exposed as a bulk backfill for existing data.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.employee import Employee
from app.models.hse.person import Person


async def sync_person_for_employee(db: AsyncSession, employee: Employee) -> Person:
    """Create or refresh the Person row mirroring an Employee. Flushes; does not commit."""
    person = (
        await db.execute(select(Person).where(Person.employee_id == employee.id))
    ).scalar_one_or_none()

    if person is None:
        person = Person(
            tenant_id=employee.tenant_id,
            person_type="employee",
            employee_id=employee.id,
            person_number=employee.employee_number,
            full_name=employee.full_name_en,
        )
        db.add(person)

    # Refresh the projection snapshot
    person.person_number = employee.employee_number
    person.full_name = employee.full_name_en
    person.job_title = employee.job_title
    person.department = employee.department
    person.id_number = employee.iqama_number
    person.phone = employee.phone
    person.email = employee.email
    person.is_active = employee.status == "active"

    await db.flush()
    return person


async def backfill_persons(db: AsyncSession, tenant_id: uuid.UUID) -> int:
    """Create Person rows for every employee that lacks one. Returns count created."""
    employees = (
        await db.execute(select(Employee).where(Employee.tenant_id == tenant_id))
    ).scalars().all()
    existing = {
        p.employee_id
        for p in (
            await db.execute(
                select(Person).where(Person.tenant_id == tenant_id, Person.employee_id.is_not(None))
            )
        ).scalars()
    }
    created = 0
    for emp in employees:
        if emp.id not in existing:
            await sync_person_for_employee(db, emp)
            created += 1
    return created
