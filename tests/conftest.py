"""
PHEHSE 360 — test infrastructure.

A dedicated Postgres database (phehse360_test) is migrated once per session;
per-test isolation comes from a fresh seed of tenant/user fixtures with
unique identifiers. Requires TEST_DATABASE_URL (defaults to the local dev
cluster on port 5433).
"""
import asyncio
import os
import uuid

import pytest

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres@127.0.0.1:5433/phehse360_test",
)
os.environ["DATABASE_URL"] = TEST_DB_URL

from app.core.config import settings  # noqa: E402

settings.DATABASE_URL = TEST_DB_URL


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    """Create + migrate the test database once per session."""
    import subprocess

    admin_url = TEST_DB_URL.rsplit("/", 1)[0] + "/postgres"
    sync_admin = admin_url.replace("postgresql+asyncpg://", "postgresql://")
    db_name = TEST_DB_URL.rsplit("/", 1)[1]

    import psycopg2  # type: ignore

    conn = psycopg2.connect(sync_admin)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s",
            (db_name,),
        )
        cur.execute(f'DROP DATABASE IF EXISTS "{db_name}"')
        cur.execute(f'CREATE DATABASE "{db_name}"')
    conn.close()

    env = {**os.environ, "DATABASE_URL": TEST_DB_URL}
    subprocess.run(
        [".venv/bin/python", "-m", "alembic", "upgrade", "head"],
        check=True, env=env, capture_output=True,
    )
    yield


@pytest.fixture(scope="session")
async def app_client(migrated_db):
    """httpx AsyncClient wired straight to the ASGI app."""
    import httpx

    # Recreate the engine against the test DB (config was patched above).
    import app.core.database as dbmod
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    dbmod.engine = create_async_engine(TEST_DB_URL, pool_size=5)
    dbmod.AsyncSessionLocal = async_sessionmaker(
        bind=dbmod.engine, expire_on_commit=False, autoflush=False
    )

    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


class TenantContext:
    """A seeded tenant with users per role and their tokens."""

    def __init__(self, tenant_id, slug, tokens: dict[str, str], user_ids: dict[str, str]):
        self.tenant_id = tenant_id
        self.slug = slug
        self.tokens = tokens          # role → bearer token
        self.user_ids = user_ids      # role → user id

    def headers(self, role: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.tokens[role]}"}


async def _seed_tenant(slug_prefix: str) -> TenantContext:
    """Create tenant + roles + one user per role + HSE config seed."""
    from sqlalchemy import select

    import app.core.database as dbmod
    from app.core.security import create_access_token, hash_password
    from app.models.tenant import Role, Tenant, UserRole
    from app.models.user import User
    from scripts.seed_hse import seed as hse_seed

    slug = f"{slug_prefix}-{uuid.uuid4().hex[:6]}"
    roles_needed = ["super_admin", "hse_manager", "hse_engineer", "employee",
                    "permit_issuer", "supervisor", "viewer", "hr_manager"]

    async with dbmod.AsyncSessionLocal() as db:
        tenant = Tenant(slug=slug, legal_name=f"Test Co {slug}", max_users=50)
        db.add(tenant)
        await db.flush()

        tokens, user_ids = {}, {}
        for role_code in roles_needed:
            role = (
                await db.execute(select(Role).where(Role.code == role_code))
            ).scalar_one_or_none()
            if role is None:
                role = Role(id=uuid.uuid4(), code=role_code, name=role_code)
                db.add(role)
                await db.flush()
            user = User(
                tenant_id=tenant.id,
                email=f"{role_code}@{slug}.test",
                password_hash=hash_password("Passw0rd!"),
                full_name=f"{role_code} user",
            )
            db.add(user)
            await db.flush()
            db.add(UserRole(tenant_id=tenant.id, user_id=user.id, role_id=role.id))
            tokens[role_code] = create_access_token(
                user_id=user.id, tenant_id=tenant.id, roles=[role_code]
            )
            user_ids[role_code] = str(user.id)
        await db.commit()
        tenant_id = tenant.id

    await hse_seed(slug, demo=False)
    return TenantContext(tenant_id, slug, tokens, user_ids)


@pytest.fixture(scope="session")
async def tenant_a(app_client):
    return await _seed_tenant("ten-a")


@pytest.fixture(scope="session")
async def tenant_b(app_client):
    return await _seed_tenant("ten-b")
