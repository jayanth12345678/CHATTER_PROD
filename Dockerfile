# syntax=docker/dockerfile:1

# ---------- Stage 1: build the React SPA ----------
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---------- Stage 2: Python runtime with the SPA baked in ----------
FROM python:3.13-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FRONTEND_DIST_DIR=/app/static

RUN groupadd --system app && useradd --system --gid app --home-dir /app app
WORKDIR /app

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
COPY --from=web /web/dist ./static
RUN chown -R app:app /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health/live')"

CMD ["sh", "-c", "alembic upgrade head && python -m scripts.seed_legal --if-missing && uvicorn app.main:app --host 0.0.0.0 --port 8000 --ws-max-size 16384 --proxy-headers"]
