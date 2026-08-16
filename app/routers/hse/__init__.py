"""
PHEHSE 360 — HSE router registry.

Each module file exports `routers: list[APIRouter]`. all_hse_routers()
collects them; a module that fails to import raises at startup (fail loud —
a silently missing module would look like a working system with holes).
"""
from fastapi import APIRouter


def all_hse_routers() -> list[APIRouter]:
    from app.routers.hse import (
        actions,
        admin_config,
        audits,
        compliance,
        documents,
        emergency,
        environment,
        hse_dashboard,
        hse_imports,
        incidents,
        inspections,
        jsa,
        management_review,
        master_data,
        notifications,
        observations,
        permits,
        persons,
        ppe,
        risk,
        search,
        training,
    )

    modules = [
        master_data, persons, training, ppe, risk, jsa, permits,
        inspections, observations, incidents, actions, audits, compliance,
        emergency, environment, documents, notifications, search,
        hse_dashboard, management_review, admin_config, hse_imports,
    ]
    out: list[APIRouter] = []
    for m in modules:
        out.extend(m.routers)
    return out
