# PHEHSE 360 — Architecture

## 1. System overview

```
Netlify (React SPA)  ──HTTPS──▶  Railway (FastAPI, Docker)  ──▶  PostgreSQL
       │                              │
  VITE_API_BASE_URL             UPLOAD_DIR volume (documents/evidence)
```

One FastAPI application serves both the legacy finance ERP (`/api/v1/...`)
and the HSE domain (`/api/v1/hse/...`). Auth is shared (`/auth/*`).

## 2. Core design decisions (Council-ratified)

| Decision | Rationale |
|---|---|
| Retain SARC360 platform, extend with HSE | Tenancy, JWT auth, RBAC templates, audit events already existed and are sound |
| `hse_persons` = unified identity projection | Employees stay the payroll source of truth; HSE tables FK to persons so contractors/visitors are first-class. Person rows auto-sync on employee create/update/import (`services/hse/person_sync.py`) |
| ONE central action engine (`hse_actions`) | Every module raises actions via `services/hse/action_engine.py`; polymorphic (source_type, source_id) validated against the source table in-tenant before insert |
| Computed, never stored | Training compliance, action overdue, risk levels, KPI values are derived at read time — a config change re-levels everything consistently |
| Code-level workflow engine | `services/hse/workflow.py` holds every state machine; transitions are endpoints (`POST .../transitions/{action}`), audited, and PATCH can never change status |
| Configurable matrix/categories/KPIs | risk matrix cells, incident categories, permit types (+gas limits), KPI definitions, notification rules, lookups are tenant data, not code |
| Near-miss = incident category | Single counting source for KPIs; observations cover positive/unsafe act/unsafe condition/improvement |

## 3. Data model (65 HSE tables, all tenant-scoped UUID PK)

- **Master**: hse_sites, hse_locations (hierarchical), hse_departments,
  hse_activities (the relationship hub), hse_assets, hse_contractors (+
  hse_contractor_evaluations feeding a cached performance score)
- **Identity**: hse_persons (person_type employee|contractor|visitor, CHECK
  constraint ties type to link column, partial-unique employee_id)
- **Training**: hse_training_courses (validity months), hse_training_requirements
  (by job_title | department | activity), hse_training_records (expiry stamped at
  write), competency trio (schema present, UI deferred — v1.1)
- **Risk**: hse_hazards, hse_risks (initial/residual L×S), hse_risk_controls
  (hierarchy of controls), hse_risk_ppe / hse_risk_training links, hse_jsas +
  steps, hse_risk_matrix_levels + hse_risk_matrix_cells (configurable 5×5)
- **Permits**: hse_permit_types (gas limits, retest interval, approval levels,
  required courses), hse_permits, workers (verification snapshot), approvals
  (sequential, server-stamped, SoD), gas tests (auto-evaluated), isolations
  (removal-verified before close)
- **Events**: hse_inspections (+templates/items/responses, weighted score),
  hse_observations, hse_incidents (+categories, persons w/ injury
  classification, investigations, causes at 3 levels)
- **CAPA**: hse_findings (inspection/audit), hse_actions (central engine)
- **Governance**: hse_audits (+checklist), hse_compliance_standards
  (is_verified flag — invented regulations are impossible),
  hse_compliance_requirements, hse_management_reviews (live data pack)
- **Emergency/Env**: plans, contacts, drills (+attendance), aspects, waste,
  monitoring (limit check)
- **Platform**: hse_documents (+links, polymorphic), hse_notifications
  (dedupe_key unique) + rules, hse_kpi_definitions (formula_key → registered
  calculator, configurable multiplier/target), hse_manhours_entries (TRIR
  denominator; sync-from-timesheets), hse_lookup_values, hse_number_counters
  (race-safe numbering), auth_refresh_tokens (rotation)

Legacy tables (tenants, users, roles, permission_templates, employees,
projects, timesheets, invoices, payroll, …) are unchanged except three new
permission flags and security fixes.

## 4. Security model

- JWT access tokens (15 min) + refresh tokens with jti rotation/revocation
  (`auth_refresh_tokens`); refresh tokens rejected as access tokens.
- RBAC: `permission_templates` (role × module × view/create/edit/approve/
  post/export/delete/close/admin) enforced via `require_permission()` on every
  HSE endpoint; super_admin bypasses. Time-bound user overrides supported.
- Tenant isolation: every query filters tenant_id; every client-supplied FK
  passes `ensure_tenant_owned` (404 on cross-tenant references).
- Approver/verifier identity is always server-stamped from the token.
  Segregation of duties: permit requester ≠ approver; JSA preparer ≠
  approver; action owner ≠ verifier.
- Audit trail: `audit_events` append-only (DB trigger rejects UPDATE/DELETE);
  every write and every transition logs before/after.
- Uploads: UUID-randomized paths under per-tenant dirs, content-type
  allowlist, size cap; downloads force `Content-Disposition: attachment`.
- Rate limiting on login (5 attempts / 15 min); production boot refuses the
  placeholder SECRET_KEY.

## 5. API conventions

- List envelope: `{items, total, page, page_size, pages}` (`Page[T]`).
- Shared `ListParams`: page, page_size, search, status, site_id, sort.
- Status changes: `POST /{entity}/{id}/transitions/{action}` only.
- Record 360: `GET /{entity}/{id}/full` returns the record + everything
  connected (used by detail screens).
- Simple config/master modules are generated by `routers/hse/factory.py`;
  permits/incidents/actions/inspections/risks/JSA/audits are hand-written on
  the same conventions.

## 6. Roles (seeded)

super_admin, hse_manager, hse_engineer, hse_supervisor, environmental_manager,
auditor, permit_issuer, permit_receiver, supervisor, employee, contractor,
executive, viewer (+ legacy finance roles). The full matrix is seeded by
`scripts/seed_hse.py` (~190 permission rows) and editable via the RBAC module.

## 7. Future AI layer

Every record is UUID-addressable with a typed entity registry, the audit
trail captures full before/after state, and KPI/summary endpoints already
aggregate operational data — an AI layer (incident analysis, root-cause
assistance, NL reporting) can be added as new consumers of the same APIs
without schema changes.

## 8. Deferred (explicitly, with rationale — Council R-items)

Competency-trio UI (training records cover permit verification), offline/PWA
sync, MOC module, SIMOPS detection, training sessions/bulk attendance,
env monitoring parameter config UI, contractor portal, bilingual RTL
(CSS logical properties used from day one), Postgres RLS as a second
isolation layer.
