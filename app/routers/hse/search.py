"""
PHEHSE 360 — global search endpoint. Results are filtered by the caller's
module view permissions (one query over permission templates, not N checks).
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import CurrentUser, get_current_user
from app.models.rbac import PermissionTemplate
from app.services.hse.search_engine import global_search

router = APIRouter(prefix="/hse/search", tags=["HSE · Search"])

ENTITY_MODULE = {
    "person": "hse_persons", "employee": "hse_persons",
    "contractor": "hse_contractors",
    "permit": "hse_permits",
    "incident": "hse_incidents",
    "risk": "hse_risk", "jsa": "hse_risk",
    "action": "hse_actions",
    "inspection": "hse_inspections",
    "observation": "hse_observations",
    "audit": "hse_audits",
    "training_course": "hse_training",
    "compliance_requirement": "hse_compliance",
    "document": "hse_documents",
    "site": "hse_master", "location": "hse_master", "activity": "hse_master",
}


@router.get("", summary="Global search")
async def search(
    q: str = Query(..., min_length=2, max_length=100),
    cu: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    hits = await global_search(db, cu.tenant_id, q)

    if "super_admin" in cu.roles:
        return {"query": q, "hits": hits}

    viewable = set(
        (
            await db.execute(
                select(PermissionTemplate.module).where(
                    PermissionTemplate.role_code.in_(cu.roles),
                    PermissionTemplate.can_view.is_(True),
                )
            )
        ).scalars()
    )
    filtered = [h for h in hits if ENTITY_MODULE.get(h["entity_type"]) in viewable]
    return {"query": q, "hits": filtered}


routers: list[APIRouter] = [router]
