"""
PHEHSE 360 — race-safe per-tenant document numbering.

Replaces the legacy COUNT(*)+1 pattern (which races and collides after
deletes) with an upserted counter row locked FOR UPDATE.
"""
import uuid

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.hse.platform import NumberCounter

# prefix → zero padding
_PAD = 4


async def next_number(db: AsyncSession, tenant_id: uuid.UUID, prefix: str) -> str:
    """
    Return the next document number for (tenant, prefix), e.g. 'INC-0007'.
    Safe under concurrency: the counter row is locked for the transaction.
    """
    # Upsert the counter row if missing, then lock and increment.
    await db.execute(
        text(
            "INSERT INTO hse_number_counters (tenant_id, prefix, last_value) "
            "VALUES (:tid, :prefix, 0) ON CONFLICT (tenant_id, prefix) DO NOTHING"
        ),
        {"tid": str(tenant_id), "prefix": prefix},
    )
    row = (
        await db.execute(
            select(NumberCounter)
            .where(NumberCounter.tenant_id == tenant_id, NumberCounter.prefix == prefix)
            .with_for_update()
        )
    ).scalar_one()
    row.last_value += 1
    await db.flush()
    return f"{prefix}-{row.last_value:0{_PAD}d}"
