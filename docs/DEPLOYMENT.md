# PHEHSE 360 — Production deployment

## Fastest path: ONE Railway service (~5 minutes)

The Docker image now builds the React SPA and serves it from the FastAPI
process, so a single Railway service is the complete website — no Netlify
required. On boot the container migrates the database, seeds the HSE
configuration and creates the admin login, all idempotently.

1. https://railway.app → **New Project → Deploy from GitHub repo** →
   `moh09012-del/sarc360-backend`, branch `claude/phehse-erp-build-75eicu`
   (or `main` after merging).
2. Service → **Variables** → paste:

   ```
   DATABASE_URL      = <your Postgres URL — Supabase, or add Railway Postgres>
   SECRET_KEY        = <output of: openssl rand -hex 32>
   ENVIRONMENT       = production
   AUTO_SEED_TENANT  = sarc-001
   AUTO_SEED_DEMO    = true
   ADMIN_EMAIL       = <your email>
   ADMIN_PASSWORD    = <a strong password>
   UPLOAD_DIR        = /data/uploads
   ```

3. Service → **Settings → Networking → Generate Domain**, and attach a
   **Volume** mounted at `/data`.
4. Open `https://<your-domain>.up.railway.app` and sign in with
   ADMIN_EMAIL / ADMIN_PASSWORD.

Every later `git push` redeploys automatically.

## Topology (split option)

- **Frontend** — optionally Netlify, builds `frontend/` (config: `netlify.toml`)
  with `VITE_API_BASE_URL` pointing at the backend.
- **Backend** — Railway, builds the root `Dockerfile` (config: `railway.json`).
  The container runs `alembic upgrade head` then binds uvicorn to `$PORT`.
- **Database** — the existing PostgreSQL instance (Supabase project already
  in use by this repo, or a Railway Postgres). Migrations are additive; the
  HSE migration `b1c2d3e4f5a6` creates 65 new tables and touches no legacy data.

## ⚠️ SECURITY FIRST — credential rotation (do this before anything else)

The previous repository history committed `.env` with a live Supabase
database password (host `db.qpfbyqiazmdtyufyfdos.supabase.co`). The file is
untracked now, but **git history still contains it and the repo is on GitHub**.

1. Supabase dashboard → Project Settings → Database → **Reset database password**.
2. Update `DATABASE_URL` wherever it is configured (Railway variables).
3. Optional: rewrite git history (BFG/filter-repo) — rotation makes this
   optional; rotation is NOT optional.

## Backend on Railway

1. Railway → New Project → **Deploy from GitHub repo** → select this repo,
   branch `main` (or the feature branch for a preview).
2. Variables (Service → Variables):

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | postgres connection string (postgres:// scheme is auto-converted) |
   | `SECRET_KEY` | `openssl rand -hex 32` output |
   | `ENVIRONMENT` | `production` |
   | `CORS_ORIGINS` | `["https://<your-site>.netlify.app"]` |
   | `UPLOAD_DIR` | `/data/uploads` |

3. Attach a **Volume** mounted at `/data` (document/evidence storage).
4. Deploy. The release command runs migrations automatically; `/health`
   reports `{status: ok, migration: b1c2d3e4f5a6}` when healthy.
5. One-time seed (Railway shell or locally against the prod DB):

   ```bash
   python -m scripts.seed_hse --tenant-slug sarc-001          # config only
   python -m scripts.seed_hse --tenant-slug sarc-001 --demo   # + sample data
   ```

## Frontend on Netlify

1. Netlify → **Add new site → Import an existing project** → this GitHub repo.
   `netlify.toml` supplies base/command/publish and the SPA redirect.
2. Environment variables (Site settings → Environment):

   | Variable | Value |
   |---|---|
   | `VITE_API_BASE_URL` | `https://<railway-service>.up.railway.app` |
   | `VITE_DEFAULT_TENANT_ID` | `00000001-0000-0000-0000-000000000001` |

3. Deploy, then add the final Netlify URL to the backend's `CORS_ORIGINS`.

Continuous deployment: pushes to the connected branch trigger Netlify and
Railway builds; `.github/workflows/ci.yml` runs migrations + the pytest suite
+ the frontend build on every push/PR.

## Post-deploy verification checklist

```
[ ] GET /health → status ok, migration b1c2d3e4f5a6
[ ] Login via the Netlify URL (seeded admin or a created user)
[ ] Dashboard renders KPIs (no-data states are expected before data entry)
[ ] Create site → activity → risk → permit draft (numbering works)
[ ] Upload a document (volume writable)
[ ] POST /api/v1/hse/notifications/sweep (as admin) returns rule counts
```

## Backup / recovery

- Supabase: automated daily backups (dashboard → Backups); take a manual
  `pg_dump` before the first HSE deploy.
- Railway Postgres: enable backups in the plugin settings.
- Documents volume: Railway volume snapshots, or periodic sync to object
  storage.

## Known operational limits

- In-process notification sweep runs every 6 h per instance (idempotent via
  dedupe keys); `POST /api/v1/hse/notifications/sweep` triggers it on demand.
- JWT role changes take effect on token refresh (≤15 min staleness).
- Single-instance rate limiting (DB-backed, no Redis required).
