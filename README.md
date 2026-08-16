# PHEHSE 360 — Integrated HSE Management ERP

Enterprise Health, Safety, Environment & Compliance management system built on
the SARC360 ERP platform (FastAPI + PostgreSQL + React).

**Principle: ENTER ONCE → LINK EVERYWHERE.** One identity model, one action
engine, one document engine, one notification engine, one KPI engine, one
audit trail — every module is a view over the same relational core.

## Stack

| Layer      | Technology                                                    |
|------------|---------------------------------------------------------------|
| Backend    | FastAPI · SQLAlchemy 2 (async) · PostgreSQL 16 · Alembic      |
| Frontend   | React 19 · TypeScript · Vite · Mantine · TanStack Query · Recharts |
| Auth       | JWT (15-min access + rotating refresh tokens) · RBAC permission templates |
| Deploy     | Backend: Railway (Docker) · Frontend: Netlify · DB: Supabase/Railway Postgres |

## Modules

Master data (sites, locations, activities, assets) · Persons (unified
employee/contractor identity) · Training & competency (matrix, expiry,
permit eligibility) · Risk register & JSA (configurable 5×5 matrix) ·
Permit to Work (gas testing, isolations, approvals, competency gates) ·
Inspections (templated, scored) · Observations · Incidents & investigations
(injury classification, cause taxonomy) · Central CAPA actions · Audits &
findings · Compliance register · Contractors (prequalification, evaluations)
· Emergency (plans, drills) · Environment (aspects, waste, monitoring) ·
Documents · Notifications · KPI engine & dashboards · Management review ·
Global search — plus the legacy finance ERP (employees, projects, timesheets,
invoicing, payroll).

## Local development

```bash
# 1. PostgreSQL (any 16.x) and a database, then configure .env:
cp .env.example .env          # edit DATABASE_URL

# 2. Backend
python3.12 -m venv .venv
.venv/bin/pip install fastapi 'uvicorn[standard]' 'sqlalchemy[asyncio]' asyncpg \
  alembic pydantic pydantic-settings 'python-jose[cryptography]' 'passlib[bcrypt]' \
  bcrypt python-multipart httpx openpyxl pytest pytest-asyncio psycopg2-binary greenlet
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m scripts.seed_hse --tenant-slug sarc-001 --demo
.venv/bin/uvicorn app.main:app --reload --port 8000

# 3. Frontend (proxies /api + /auth to :8000)
cd frontend && npm install && npm run dev
```

API docs: http://localhost:8000/docs

## Tests

```bash
TEST_DATABASE_URL=postgresql+asyncpg://postgres@127.0.0.1:5433/phehse360_test \
  .venv/bin/python -m pytest tests/ -x -q
```

Covers: anonymous-401 sweep over every route, two-tenant IDOR + FK-swap
isolation, RBAC denial, refresh-token rejection, audit append-only trigger,
and four end-to-end journeys (workforce→permit eligibility, permit lifecycle,
incident→CAPA→KPI, audit→finding→action).

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — system, data model, engines, RBAC
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — production deployment + runbooks
- [docs/MASTER_PROMPT_DELIVERABLE.md](docs/MASTER_PROMPT_DELIVERABLE.md) — legacy finance ERP docs
