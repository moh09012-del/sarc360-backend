# ══════════════════════════════════════════════════════════════════════════
# PHEHSE 360 — single-service image: FastAPI backend + built React SPA.
# One container serves the whole product (API, auth, documents, frontend).
# ══════════════════════════════════════════════════════════════════════════

# ── Stage 1: Frontend build ──────────────────────────────────────────────────
FROM node:22-alpine AS webbuilder

WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Same-origin API (VITE_API_BASE_URL empty) — the backend serves the SPA.
RUN npm run build

# ── Stage 2: Python dependencies ─────────────────────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir -r requirements.txt

# ── Stage 3: Runtime ─────────────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

LABEL org.opencontainers.image.title="PHEHSE 360"
LABEL org.opencontainers.image.description="Integrated HSE Management ERP (FastAPI + React)"

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 1001 appgroup && \
    useradd --uid 1001 --gid appgroup --shell /bin/bash --create-home appuser

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY --chown=appuser:appgroup . .
COPY --from=webbuilder --chown=appuser:appgroup /web/dist ./frontend/dist

USER appuser

EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8001}/health || exit 1

# Migrations first, then bind to the platform-injected $PORT (8001 locally).
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8001} --workers 2 --log-level info"]
