# PHEHSE 360 — Final System Audit

Date: 2026-08-16 · Branch: `claude/phehse-erp-build-75eicu`

## What was built

A fully integrated Enterprise HSE (PHEHSE) Management ERP on top of the
existing SARC360 platform:

- **65 new HSE tables** in one reversible Alembic migration (`b1c2d3e4f5a6`),
  additive-only, with a person backfill from existing employees, an
  append-only trigger on the audit trail, and pg_trgm search indexing.
- **~180 HSE API routes** across 22 router modules: master data, unified
  persons, training & matrix, PPE, risk register & JSA, permits (full
  lifecycle), inspections, observations, incidents & investigations,
  central CAPA actions, findings, audits, compliance, contractors &
  evaluations, emergency & drills, environment (aspects/waste/monitoring),
  documents, notifications, global search, KPI dashboard, management
  review, admin configuration, and validated imports.
- **React SPA (37 pages)**: enterprise shell (RBAC-pruned grouped nav,
  global search, quick-create, notification bell), KPI dashboard with
  accessible validated chart palette, flagship screens (permit 360,
  incident 360, My Actions, mobile observation/incident/inspection flows),
  training matrix, management review pack (printable), admin screens.
- **Central engines (each exactly one)**: identity (person sync), actions
  (CAPA), findings, notifications (+ idempotent sweep, in-process
  scheduler), documents (+ polymorphic links), workflow state machines,
  KPI calculators (15 registered, incl. TRIR/LTIFR from real manhours),
  numbering (race-safe), search, audit trail.

## What was reused (retained platform)

Multi-tenant model, JWT auth, RBAC permission templates + overrides, audit
event store, employees/projects/timesheets/finance modules, Alembic chain,
Docker build, seed conventions, list-envelope API shape.

## What was refactored / hardened

| Finding (from the Phase-1 audit) | Fix |
|---|---|
| employees/payroll/imports routers fully unauthenticated | Auth + tenant scoping + role checks + audit logging everywhere |
| `.env` with live Supabase credential committed; no `.gitignore` | Untracked, `.gitignore` added, **rotation runbook in docs/DEPLOYMENT.md — must be executed** |
| Self-signup granted the `finance_hr` role | Downgraded to `employee`; admin elevates via RBAC |
| Refresh tokens accepted as access tokens | `typ=access` enforced; refresh rotation with jti store + revocation |
| Client-supplied approver identity | All approvals/verifications server-stamped from the token |
| COUNT(*)-based numbering races | Shared `hse_number_counters` with FOR UPDATE |
| Excel importer crashed on bytes + tenant=None + session poisoning | BytesIO fix, tenant pass-through, per-row rollback |
| CORS `null`-origin regex; SECRET_KEY placeholder unguarded | Removed; production boot guard added |
| permission_templates dead code | Live on every HSE route via `require_permission`, extended with delete/close/admin |

## Test status — 10/10 passing

- Anonymous-401 sweep over every `/api/v1` route (150+ checked)
- Two-tenant isolation: direct IDOR + FK-swap both rejected
- RBAC denial, refresh-token rejection, append-only audit trail
- **Journey 1**: employee → auto HSE person → missing training blocks permit
  → records added → verification passes
- **Journey 2**: JSA (SoD approve) → permit submit → requester-approval
  blocked (SoD) → 2-step approval → issue blocked without gas test →
  failing reading auto-evaluated → pass → issue → activate → close blocked
  without receiver sign-off → signed → closed
- **Journey 3**: quick incident report → investigation + causes → central
  action → incident close blocked with open action → complete/verify
  (owner-verify blocked) → closed → **TRIR = 1.0 computed from manhours**
- **Journey 4**: audit → checklist → results → finding → linked action →
  score 50% computed

Browser verification (Playwright/Chromium): login → dashboard (KPI tiles +
charts) → permits → training matrix → mobile observation form, zero JS
errors. Frontend production build green (`tsc -b && vite build`).

## Council reviews

- **Review #1 (architecture + domain, 6 experts)**: approved with changes —
  all 40 adopted directives implemented or explicitly dispositioned; 7
  disagreements resolved (walking-skeleton order, matrix cells, per-person
  injury classification, in-process sweep, one dashboard route, palette-
  validated charts); 12 R-items deferred with rationale (see ARCHITECTURE.md §8).
- **Production-readiness review**: performed as the test phase above — the
  quality gates (security sweep, IDOR harness, journey tests, live browser
  check) are automated rather than opinion-based.

## Security status

Server-side RBAC on every route; tenant isolation tested; SoD on
approvals/verification; append-only audit; upload allowlist + size cap +
randomized paths; rate-limited login; rotating refresh tokens; secrets out
of the repo. **Outstanding user action: rotate the leaked Supabase database
password** (it remains in git history on GitHub).

## Deployment status

- Configuration complete and validated locally: `netlify.toml` (SPA),
  `railway.json` + hardened Dockerfile (migrations on release, `$PORT`),
  `.env.example`, CI workflow (migrations + pytest + frontend build).
- Live deployment requires account authorization (Netlify + Railway) —
  step-by-step runbook in `docs/DEPLOYMENT.md`; every step after
  authorization is automatic (Git-based CD).

## Known limitations / recommended next phase

1. Rotate the Supabase credential (5 minutes, blocking for real use).
2. Legacy `scripts/seed_production.py` finance-demo section has schema
   drift on `contracts` inserts (pre-existing; HSE seed `scripts/seed_hse.py`
   is the supported path).
3. Deferred by Council decision (v1.1): competency-trio UI, offline/PWA,
   MOC module, SIMOPS checks, training sessions/bulk attendance,
   contractor portal, Postgres RLS second layer, full-text tsvector search.
4. Notification email delivery (SMTP) is configured but not wired to a
   provider; in-app notifications are fully functional.
5. JWT role changes propagate on refresh (≤15 min staleness) — documented.
