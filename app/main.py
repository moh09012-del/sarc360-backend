"""
PHEHSE 360 / SARC360 — FastAPI application entry point.

Run with:
    uvicorn app.main:app --reload --port 8000
"""

import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
import app.models  # noqa: F401 — registers all models with Base.metadata
from app.routers import (
    auth,
    clients,
    contracts,
    cost_engine,
    dashboard,
    employees,
    expenses,
    imports,
    invoices,
    payroll,
    projects,
    rbac,
    suppliers,
    timesheets,
)
from app.routers.hse import all_hse_routers

logger = logging.getLogger("phehse360")

_SWEEP_INTERVAL_SECONDS = 6 * 3600


async def _notification_sweep_loop() -> None:
    """Periodic notification rule evaluation for every active tenant."""
    from sqlalchemy import select

    from app.core.database import AsyncSessionLocal
    from app.models.tenant import Tenant
    from app.services.hse.notification_engine import run_sweep

    while True:
        try:
            async with AsyncSessionLocal() as db:
                tenants = (
                    await db.execute(select(Tenant.id).where(Tenant.is_active.is_(True)))
                ).scalars().all()
                for tid in tenants:
                    counts = await run_sweep(db, tid)
                    await db.commit()
                    fired = {k: v for k, v in counts.items() if v}
                    if fired:
                        logger.info("notification sweep tenant=%s fired=%s", tid, fired)
        except Exception:  # noqa: BLE001 — the loop must survive transient DB errors
            logger.exception("notification sweep failed")
        await asyncio.sleep(_SWEEP_INTERVAL_SECONDS)


async def _bootstrap() -> None:
    """Idempotent first-boot setup driven by env vars (see .env.example)."""
    from sqlalchemy import select

    from app.core.database import AsyncSessionLocal
    from app.core.security import hash_password
    from app.models.tenant import Role, Tenant, UserRole
    from app.models.user import User

    if settings.AUTO_SEED_TENANT:
        try:
            from scripts.seed_hse import seed as hse_seed

            await hse_seed(settings.AUTO_SEED_TENANT, demo=settings.AUTO_SEED_DEMO)
        except Exception:  # noqa: BLE001
            logger.exception("auto-seed failed")

    if settings.ADMIN_EMAIL and settings.ADMIN_PASSWORD:
        try:
            async with AsyncSessionLocal() as db:
                slug = settings.AUTO_SEED_TENANT or "sarc-001"
                tenant = (
                    await db.execute(select(Tenant).where(Tenant.slug == slug))
                ).scalar_one_or_none()
                if tenant is None:
                    tenant = (await db.execute(select(Tenant).limit(1))).scalar_one_or_none()
                if tenant is None:
                    logger.error("bootstrap: no tenant exists — cannot create admin")
                    return
                user = (
                    await db.execute(
                        select(User).where(User.tenant_id == tenant.id,
                                           User.email == settings.ADMIN_EMAIL)
                    )
                ).scalar_one_or_none()
                if user is None:
                    user = User(
                        tenant_id=tenant.id,
                        email=settings.ADMIN_EMAIL,
                        password_hash=hash_password(settings.ADMIN_PASSWORD),
                        full_name="Administrator",
                    )
                    db.add(user)
                    await db.flush()
                role = (
                    await db.execute(select(Role).where(Role.code == "super_admin"))
                ).scalar_one_or_none()
                if role is not None:
                    link = (
                        await db.execute(
                            select(UserRole).where(UserRole.user_id == user.id,
                                                   UserRole.role_id == role.id)
                        )
                    ).scalar_one_or_none()
                    if link is None:
                        db.add(UserRole(tenant_id=tenant.id, user_id=user.id, role_id=role.id))
                await db.commit()
                logger.info("bootstrap: admin %s ready (tenant %s)",
                            settings.ADMIN_EMAIL, tenant.slug)
        except Exception:  # noqa: BLE001
            logger.exception("bootstrap admin failed")


# ── Lifespan ──────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    await _bootstrap()
    task = asyncio.create_task(_notification_sweep_loop())
    yield
    task.cancel()


# ── App factory ───────────────────────────────────────────────────────────────
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "PHEHSE 360 — Integrated Enterprise Health, Safety, Environment & "
        "Compliance Management System, built on the SARC360 ERP platform "
        "(Sama Al Rawabi Contracting Co., Al-Khobar).\n\n"
        "HSE: master data · persons · training · risk/JSA · permits · "
        "inspections · observations · incidents · CAPA · audits · compliance · "
        "contractors · emergency · environment · documents · notifications · "
        "KPI/dashboards.\n"
        "ERP: employees · projects · timesheets · invoicing · payroll."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)


# ── Request-id + timing log ───────────────────────────────────────────────────
@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    if request.url.path not in ("/health",):
        logger.info(
            "%s %s %s %.0fms rid=%s",
            request.method, request.url.path, response.status_code,
            (time.perf_counter() - start) * 1000, request_id,
        )
    return response


# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Routers ───────────────────────────────────────────────────────────────────
API_V1 = "/api/v1"

app.include_router(employees.router,     prefix=API_V1)
app.include_router(projects.router,      prefix=API_V1)
app.include_router(timesheets.router,    prefix=API_V1)
app.include_router(invoices.router,      prefix=API_V1)
app.include_router(payroll.router,       prefix=API_V1)
app.include_router(clients.router,       prefix=API_V1)
app.include_router(contracts.router,     prefix=API_V1)
app.include_router(suppliers.router,     prefix=API_V1)
app.include_router(expenses.router,      prefix=API_V1)
app.include_router(cost_engine.router,   prefix=API_V1)
app.include_router(dashboard.router,     prefix=API_V1)
app.include_router(imports.router,       prefix=API_V1)
app.include_router(rbac.router,          prefix=API_V1)
app.include_router(auth.router)

# PHEHSE 360 — all HSE module routers (see app/routers/hse/__init__.py)
for hse_router in all_hse_routers():
    app.include_router(hse_router, prefix=API_V1)


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health", tags=["System"])
async def health_check():
    from sqlalchemy import text
    from app.core.database import engine

    db_status = "ok"
    db_error = None
    migration_version = None

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            try:
                result = await conn.execute(
                    text("SELECT version_num FROM alembic_version LIMIT 1")
                )
                row = result.fetchone()
                migration_version = row[0] if row else "unknown"
            except Exception:
                migration_version = "unknown"
    except Exception as exc:
        db_status = "error"
        db_error = str(exc)

    response = {
        "status": "ok" if db_status == "ok" else "degraded",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "db": db_status,
        "migration": migration_version,
    }
    if db_error and settings.ENVIRONMENT != "production":
        response["db_error"] = db_error
    return response

# ── Frontend SPA (single-service deployment) ─────────────────────────────────
# When frontend/dist exists (built SPA), serve it from this same process so a
# single service exposes the whole product. Registered LAST so every API,
# auth, docs and health route keeps priority over the catch-all.
from pathlib import Path

_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if _DIST.is_dir():
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="spa-assets")

    @app.get("/{spa_path:path}", include_in_schema=False)
    async def spa_fallback(spa_path: str):
        # API-shaped paths must stay real 404s — only page routes fall back.
        if spa_path.startswith(("api/", "auth/")):
            from fastapi import HTTPException

            raise HTTPException(status_code=404)
        candidate = _DIST / spa_path
        if spa_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_DIST / "index.html")
