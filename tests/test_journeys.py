"""
PHEHSE 360 — end-to-end journey tests (the ERP integration proof).

Journey 1 (workforce): employee → auto person → training → permit eligibility
Journey 2 (permit):    activity → risk → JSA → permit → verify → issue → close
Journey 3 (incident):  report → investigate → action → verify → close → KPI
Journey 4 (audit):     audit → checklist → finding → action → close
"""
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.asyncio


async def _post(client, path, json, headers, expect=201):
    r = await client.post(path, json=json, headers=headers)
    assert r.status_code == expect, f"POST {path} → {r.status_code}: {r.text}"
    return r.json() if r.status_code != 204 else None


async def _get(client, path, headers, expect=200):
    r = await client.get(path, headers=headers)
    assert r.status_code == expect, f"GET {path} → {r.status_code}: {r.text}"
    return r.json()


@pytest.fixture(scope="module")
async def world(app_client, tenant_a):
    """Shared master data for the journeys."""
    h = tenant_a.headers("hse_manager")
    site = await _post(app_client, "/api/v1/hse/sites",
                       {"code": "J-SITE", "name": "Journey Site"}, h)
    location = await _post(app_client, "/api/v1/hse/locations",
                           {"code": "J-LOC", "name": "Journey Area", "site_id": site["id"]}, h)

    # find seeded hot work permit type + PTW/FIRE courses
    ptypes = await _get(app_client, "/api/v1/hse/permit-types?page_size=100", h)
    hot_work = next(p for p in ptypes["items"] if p["code"] == "PTW-HW")
    courses = await _get(app_client, "/api/v1/hse/training-courses?page_size=100", h)
    by_code = {c["code"]: c for c in courses["items"]}

    activity = await _post(app_client, "/api/v1/hse/activities",
                           {"code": "J-WELD", "name": "Journey Welding", "category": "hot_work",
                            "is_high_risk": True, "requires_permit": True,
                            "default_permit_type_id": hot_work["id"]}, h)
    return {"site": site, "location": location, "activity": activity,
            "hot_work": hot_work, "courses": by_code}


async def test_journey_workforce_to_permit_eligibility(app_client, tenant_a, world):
    h = tenant_a.headers("hse_manager")
    hr = tenant_a.headers("hr_manager")

    # 1. Create employee → person auto-created (ENTER ONCE)
    emp = await _post(app_client, "/api/v1/employees", {
        "full_name_en": "Journey Welder One",
        "nationality": "Indian",
        "job_title": "Welder",
        "hire_date": "2026-01-01",
        "basic_salary_sar": 4000,
    }, hr)

    persons = await _get(
        app_client, "/api/v1/hse/persons?search=Journey Welder One", h)
    assert persons["total"] == 1, "person projection was not auto-created"
    person = persons["items"][0]
    assert person["person_number"] == emp["employee_number"]

    # 2. No training yet → permit verification must fail
    permit = await _post(app_client, "/api/v1/hse/permits", {
        "permit_type_id": world["hot_work"]["id"],
        "title": "Journey hot work — eligibility check",
        "activity_id": world["activity"]["id"],
        "site_id": world["site"]["id"],
    }, h)
    r = await app_client.put(
        f"/api/v1/hse/permits/{permit['id']}/workers",
        json=[{"person_id": person["id"], "role_in_permit": "worker"}], headers=h)
    assert r.status_code == 200, r.text
    verify = await _get(app_client, f"/api/v1/hse/permits/{permit['id']}/verify-workers", h)
    assert verify[0]["passed"] is False
    assert verify[0]["missing_courses"], "expected missing PTW/FIRE courses"

    # 3. Record the required training → verification passes
    for code in ("TRN-PTW", "TRN-FIRE"):
        await _post(app_client, "/api/v1/hse/training-records", {
            "person_id": person["id"],
            "course_id": world["courses"][code]["id"],
            "completed_date": str(date.today()),
        }, h)
    verify = await _get(app_client, f"/api/v1/hse/permits/{permit['id']}/verify-workers", h)
    assert verify[0]["passed"] is True, verify


async def test_journey_permit_lifecycle(app_client, tenant_a, world):
    h = tenant_a.headers("hse_manager")
    issuer = tenant_a.headers("permit_issuer")

    # competent worker
    worker = await _post(app_client, "/api/v1/hse/persons", {
        "person_type": "visitor", "full_name": "Journey PTW Worker",
        "job_title": "Welder",
    }, h)
    for code in ("TRN-PTW", "TRN-FIRE"):
        await _post(app_client, "/api/v1/hse/training-records", {
            "person_id": worker["id"],
            "course_id": world["courses"][code]["id"],
            "completed_date": str(date.today()),
        }, h)

    # JSA approved for the activity (SoD: engineer prepares, manager approves)
    eng = tenant_a.headers("hse_engineer")
    jsa = await _post(app_client, "/api/v1/hse/jsas", {
        "title": "Journey JSA", "activity_id": world["activity"]["id"],
        "site_id": world["site"]["id"],
    }, eng)
    r = await app_client.put(f"/api/v1/hse/jsas/{jsa['id']}/steps", json=[
        {"step_no": 1, "task_description": "Prepare area", "hazards": "sparks",
         "controls": "fire blanket"},
    ], headers=eng)
    assert r.status_code in (200, 201), r.text
    for action in ("submit", "approve"):
        actor = eng if action == "submit" else h
        r = await app_client.post(
            f"/api/v1/hse/jsas/{jsa['id']}/transitions/{action}", json={}, headers=actor)
        assert r.status_code == 200, f"jsa {action}: {r.text}"

    now = datetime.now(tz=timezone.utc)
    permit = await _post(app_client, "/api/v1/hse/permits", {
        "permit_type_id": world["hot_work"]["id"],
        "title": "Journey hot work full lifecycle",
        "activity_id": world["activity"]["id"],
        "site_id": world["site"]["id"],
        "location_id": world["location"]["id"],
        "jsa_id": jsa["id"],
        "receiver_person_id": worker["id"],
        "valid_from": now.isoformat(),
        "valid_to": (now + timedelta(hours=8)).isoformat(),
    }, h)
    pid = permit["id"]
    r = await app_client.put(f"/api/v1/hse/permits/{pid}/workers",
                             json=[{"person_id": worker["id"], "role_in_permit": "worker"}],
                             headers=h)
    assert r.status_code == 200

    # submit (creates approval steps)
    r = await app_client.post(f"/api/v1/hse/permits/{pid}/transitions/submit",
                              json={}, headers=h)
    assert r.status_code == 200, r.text

    # requester cannot approve own permit (SoD)
    r = await app_client.post(f"/api/v1/hse/permits/{pid}/approvals/1/decide",
                              json={"decision": "approved"}, headers=h)
    assert r.status_code == 403

    # issuer approves both steps (hot work has 2 approval levels)
    for step in (1, 2):
        r = await app_client.post(f"/api/v1/hse/permits/{pid}/approvals/{step}/decide",
                                  json={"decision": "approved"}, headers=issuer)
        assert r.status_code == 200, r.text

    # issue blocked without gas test
    r = await app_client.post(f"/api/v1/hse/permits/{pid}/transitions/issue",
                              json={}, headers=issuer)
    assert r.status_code == 422 and "gas test" in r.text.lower()

    # failing gas test (LEL too high) is auto-evaluated
    r = await app_client.post(f"/api/v1/hse/permits/{pid}/gas-tests",
                              json={"oxygen_pct": 20.9, "lel_pct": 10, "h2s_ppm": 0, "co_ppm": 0},
                              headers=issuer)
    assert r.json()["result"] == "fail"

    # passing gas test → issue → activate
    r = await app_client.post(f"/api/v1/hse/permits/{pid}/gas-tests",
                              json={"oxygen_pct": 20.9, "lel_pct": 0, "h2s_ppm": 0, "co_ppm": 2},
                              headers=issuer)
    assert r.json()["result"] == "pass"
    for action in ("issue", "activate"):
        r = await app_client.post(f"/api/v1/hse/permits/{pid}/transitions/{action}",
                                  json={}, headers=issuer)
        assert r.status_code == 200, f"{action}: {r.text}"

    # close requires receiver sign-off first
    r = await app_client.post(f"/api/v1/hse/permits/{pid}/transitions/close",
                              json={}, headers=h)
    assert r.status_code == 422
    r = await app_client.post(f"/api/v1/hse/permits/{pid}/transitions/receiver-signoff",
                              json={}, headers=h)
    assert r.status_code == 200
    r = await app_client.post(f"/api/v1/hse/permits/{pid}/transitions/close",
                              json={"notes": "work complete"}, headers=h)
    assert r.status_code == 200
    full = await _get(app_client, f"/api/v1/hse/permits/{pid}/full", h)
    assert full["permit"]["status"] == "closed"


async def test_journey_incident_to_kpi(app_client, tenant_a, world):
    h = tenant_a.headers("hse_manager")
    sup = tenant_a.headers("supervisor")

    cats = await _get(app_client, "/api/v1/hse/incident-categories?page_size=100", h)
    lti = next(c for c in cats["items"] if c["code"] == "lost_time")

    # supervisor reports via mobile quick endpoint
    inc = await _post(app_client, "/api/v1/hse/incidents/quick", {
        "title": "Journey LTI incident",
        "description": "Worker slipped during journey test",
        "category_id": lti["id"],
        "occurred_at": datetime.now(tz=timezone.utc).isoformat(),
        "site_id": world["site"]["id"],
    }, sup)
    iid = inc["id"]

    # manhours so TRIR has a denominator
    now = datetime.now(tz=timezone.utc)
    r = await app_client.post("/api/v1/hse/manhours", json={
        "site_id": world["site"]["id"], "period_year": now.year,
        "period_month": now.month, "employee_hours": 200000, "contractor_hours": 0,
    }, headers=h)
    assert r.status_code in (200, 201), r.text

    # investigate
    r = await app_client.post(f"/api/v1/hse/incidents/{iid}/transitions/start_investigation",
                              json={}, headers=h)
    assert r.status_code == 200, r.text
    r = await app_client.patch(f"/api/v1/hse/incidents/{iid}/investigation",
                               json={"methodology": "5_whys",
                                     "root_causes": "No barrier on walkway",
                                     "status": "completed"}, headers=h)
    assert r.status_code == 200, r.text
    r = await app_client.post(f"/api/v1/hse/incidents/{iid}/investigation/causes",
                              json={"level": "root", "description": "Missing barrier standard"},
                              headers=h)
    assert r.status_code == 201, r.text

    # action through the CENTRAL engine
    act = await _post(app_client, "/api/v1/hse/actions", {
        "title": "Install walkway barriers", "due_date": str(date.today()),
        "source_type": "incident", "source_id": iid, "priority": "high",
    }, h)

    # incident cannot close with the action open
    r = await app_client.post(f"/api/v1/hse/incidents/{iid}/transitions/submit_for_approval",
                              json={}, headers=h)
    assert r.status_code == 200, r.text
    r = await app_client.post(f"/api/v1/hse/incidents/{iid}/transitions/close",
                              json={}, headers=h)
    assert r.status_code == 422, "incident closed with open action!"

    # engineer completes; manager verifies (SoD engine-level) and closes
    eng = tenant_a.headers("hse_engineer")
    aid = act["id"]
    for action, actor, body in (
        ("start", eng, {}),
        ("complete", eng, {"completion_notes": "Barriers installed"}),
        ("verify", h, {"verification_notes": "Verified on site"}),
        ("close", h, {}),
    ):
        r = await app_client.post(f"/api/v1/hse/actions/{aid}/transitions/{action}",
                                  json=body, headers=actor)
        assert r.status_code == 200, f"action {action}: {r.text}"

    r = await app_client.post(f"/api/v1/hse/incidents/{iid}/transitions/close",
                              json={}, headers=h)
    assert r.status_code == 200, r.text

    # KPI engine sees it: TRIR = 1 × 200000 / 200000 = 1.0
    dash = await _get(
        app_client,
        f"/api/v1/hse/dashboard?site_id={world['site']['id']}", h)
    kpis = {k["code"]: k for k in dash["kpis"]}
    assert kpis["TRIR"]["value"] == 1.0, kpis["TRIR"]
    assert kpis["INC"]["value"] >= 1


async def test_journey_audit_to_action(app_client, tenant_a, world):
    h = tenant_a.headers("hse_manager")
    auditor = tenant_a.headers("hse_manager")

    stds = await _get(app_client, "/api/v1/hse/compliance-standards?page_size=50", h)
    iso45001 = next(s for s in stds["items"] if s["code"] == "ISO45001")

    audit = await _post(app_client, "/api/v1/hse/audits", {
        "title": "Journey internal audit", "audit_type": "internal",
        "standard_id": iso45001["id"], "site_id": world["site"]["id"],
        "planned_date": str(date.today()),
    }, auditor)
    aid = audit["id"]

    r = await app_client.put(f"/api/v1/hse/audits/{aid}/checklist", json=[
        {"item_no": 1, "requirement": "Hazard identification process exists", "clause_ref": "6.1.2"},
        {"item_no": 2, "requirement": "Incident investigation records maintained", "clause_ref": "10.2"},
    ], headers=auditor)
    assert r.status_code in (200, 201), r.text

    r = await app_client.post(f"/api/v1/hse/audits/{aid}/transitions/start",
                              json={}, headers=auditor)
    assert r.status_code == 200, r.text

    detail = await _get(app_client, f"/api/v1/hse/audits/{aid}", h)
    items = detail.get("checklist") or detail.get("checklist_items") or detail.get("items")
    assert items and len(items) == 2
    r = await app_client.patch(f"/api/v1/hse/audits/{aid}/checklist/{items[0]['id']}",
                               json={"result": "conform"}, headers=auditor)
    assert r.status_code == 200, r.text
    r = await app_client.patch(f"/api/v1/hse/audits/{aid}/checklist/{items[1]['id']}",
                               json={"result": "nc_minor", "notes": "Two files missing"},
                               headers=auditor)
    assert r.status_code == 200

    finding = await _post(app_client, f"/api/v1/hse/audits/{aid}/findings", {
        "classification": "nc_minor", "severity": "medium",
        "description": "Investigation records incomplete", "requirement_ref": "10.2",
    }, auditor)

    act = await _post(app_client, "/api/v1/hse/findings/" + finding["id"] + "/actions", {
        "title": "Complete investigation records", "due_date": str(date.today()),
        "priority": "medium",
    }, h)
    assert act["source_type"] == "audit" or act["finding_id"] == finding["id"]

    # report transition computes score: 1 conform / 2 evaluated = 50%
    r = await app_client.post(f"/api/v1/hse/audits/{aid}/transitions/report",
                              json={}, headers=auditor)
    assert r.status_code == 200, r.text
    detail = await _get(app_client, f"/api/v1/hse/audits/{aid}", h)
    audit_row = detail.get("audit") or detail
    assert float(audit_row["score_pct"]) == 50.0
