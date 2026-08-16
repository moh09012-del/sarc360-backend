"""
PHEHSE 360 — risk scoring & levelling.

Scores are stored on the risk; level NAMES are always derived here so a
matrix re-configuration re-levels every risk. Resolution order:
  1. exact matrix cell (hse_risk_matrix_cells) for (likelihood, severity)
  2. score band (hse_risk_matrix_levels: min_score <= L×S <= max_score)
  3. 'medium'
"""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.hse.platform import RiskMatrixCell, RiskMatrixLevel

DEFAULT_LEVEL = "medium"


def score(likelihood: int, severity: int) -> int:
    return likelihood * severity


async def level_for(
    db: AsyncSession, tenant_id: uuid.UUID, likelihood: int, severity: int
) -> str:
    """Resolve the configured level name for a (likelihood, severity) pair."""
    cell = (
        await db.execute(
            select(RiskMatrixCell.level_name).where(
                RiskMatrixCell.tenant_id == tenant_id,
                RiskMatrixCell.likelihood == likelihood,
                RiskMatrixCell.severity == severity,
            )
        )
    ).scalar_one_or_none()
    if cell is not None:
        return cell

    s = score(likelihood, severity)
    band = (
        await db.execute(
            select(RiskMatrixLevel.name)
            .where(
                RiskMatrixLevel.tenant_id == tenant_id,
                RiskMatrixLevel.min_score <= s,
                RiskMatrixLevel.max_score >= s,
            )
            .order_by(RiskMatrixLevel.display_order)
            .limit(1)
        )
    ).scalar_one_or_none()
    return band if band is not None else DEFAULT_LEVEL
