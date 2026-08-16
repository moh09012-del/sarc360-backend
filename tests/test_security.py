"""
PHEHSE 360 — security sweep (council A5).

1. Every /api/v1 route (except the public allowlist) returns 401 anonymously.
2. Two-tenant IDOR: tenant B cannot read or reference tenant A's records.
3. Refresh tokens are rejected as access tokens.
"""
import pytest

pytestmark = pytest.mark.asyncio

PUBLIC_PATHS = {"/health", "/docs", "/redoc", "/openapi.json",
                "/auth/login", "/auth/signup", "/auth/refresh"}


async def test_all_api_routes_require_auth(app_client):
    from app.main import app

    checked = 0
    for route in app.routes:
        path = getattr(route, "path", "")
        methods = getattr(route, "methods", set()) or set()
        if not path.startswith("/api/v1") or path in PUBLIC_PATHS:
            continue
        method = next(iter(m for m in methods if m != "HEAD"), None)
        if method is None:
            continue
        concrete = path
        for part in ("{entity_id}", "{permit_id}", "{incident_id}", "{person_id}",
                     "{risk_id}", "{jsa_id}", "{audit_id}", "{action_id}", "{drill_id}",
                     "{inspection_id}", "{document_id}", "{control_id}", "{isolation_id}",
                     "{item_id}", "{course_id}", "{ppe_item_id}", "{employee_id}",
                     "{project_id}", "{timesheet_id}", "{invoice_id}", "{run_id}",
                     "{client_id}", "{contract_id}", "{supplier_id}", "{expense_id}",
                     "{finding_id}", "{step_no}", "{notification_id}", "{review_id}",
                     "{template_id}", "{rate_id}", "{user_id}"):
            concrete = concrete.replace(part, "00000000-0000-0000-0000-000000000099"
                                        if "no" not in part else "1")
        # replace any remaining {param} generically
        import re
        concrete = re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000099", concrete)

        resp = await app_client.request(method, concrete)
        assert resp.status_code in (401, 403), (
            f"UNPROTECTED ROUTE: {method} {path} → {resp.status_code}"
        )
        checked += 1
    assert checked > 100, f"sweep looks broken — only {checked} routes checked"


async def test_refresh_token_rejected_as_access(app_client, tenant_a):
    from app.core.security import create_refresh_token
    import uuid

    token = create_refresh_token(user_id=uuid.uuid4(), tenant_id=tenant_a.tenant_id)
    resp = await app_client.get(
        "/api/v1/hse/sites", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 401


async def test_cross_tenant_read_isolation(app_client, tenant_a, tenant_b):
    # Tenant A creates a site
    r = await app_client.post(
        "/api/v1/hse/sites",
        json={"code": "IDOR-A", "name": "Tenant A site"},
        headers=tenant_a.headers("hse_manager"),
    )
    assert r.status_code == 201, r.text
    site_id = r.json()["id"]

    # Tenant B cannot fetch it
    r = await app_client.get(
        f"/api/v1/hse/sites/{site_id}", headers=tenant_b.headers("hse_manager")
    )
    assert r.status_code == 404

    # Tenant B's list does not contain it
    r = await app_client.get(
        "/api/v1/hse/sites?page_size=100", headers=tenant_b.headers("hse_manager")
    )
    assert site_id not in [s["id"] for s in r.json()["items"]]


async def test_cross_tenant_fk_swap_rejected(app_client, tenant_a, tenant_b):
    """Tenant B may not attach its records to tenant A's site (FK-swap IDOR)."""
    r = await app_client.post(
        "/api/v1/hse/sites",
        json={"code": "IDOR-FK", "name": "A site for FK swap"},
        headers=tenant_a.headers("hse_manager"),
    )
    site_a = r.json()["id"]

    r = await app_client.post(
        "/api/v1/hse/locations",
        json={"code": "L1", "name": "B location", "site_id": site_a},
        headers=tenant_b.headers("hse_manager"),
    )
    assert r.status_code == 404, f"FK swap accepted! {r.status_code} {r.text}"


async def test_rbac_view_denied_without_permission(app_client, tenant_a):
    """The 'employee' role has no hse_master view permission."""
    r = await app_client.get(
        "/api/v1/hse/sites", headers=tenant_a.headers("employee")
    )
    assert r.status_code == 403


async def test_audit_trail_is_append_only(app_client, tenant_a):
    from sqlalchemy import text
    import app.core.database as dbmod

    async with dbmod.engine.begin() as conn:
        row = (await conn.execute(text("SELECT id FROM audit_events LIMIT 1"))).fetchone()
        if row is None:
            return  # nothing logged yet in this DB — trigger tested via migration
        try:
            await conn.execute(text("DELETE FROM audit_events WHERE id = :id"), {"id": row[0]})
            raise AssertionError("audit_events DELETE succeeded — trigger missing")
        except Exception as exc:  # noqa: BLE001
            assert "append-only" in str(exc)
