FROM node:24-bookworm-slim AS frontend

WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
COPY static/analytics/analyzer-model.js static/analytics/analyzer.css /build/static/analytics/
ARG VITE_CHECKSTOCK_LEGACY_ORIGIN
RUN npm run lint && npm run build

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright

WORKDIR /app

RUN groupadd --system --gid 10001 checkstock && useradd --system --uid 10001 --gid checkstock --home-dir /app checkstock

COPY requirements.txt requirements-parser.txt ./
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements-parser.txt \
    && python -m playwright install --with-deps chromium \
    && apt-get update && apt-get install -y --no-install-recommends xvfb xauth postgresql-client \
    && rm -rf /var/lib/apt/lists/*

COPY app ./app
COPY scripts ./scripts
COPY static ./static
COPY --from=frontend /build/frontend/dist ./static/checkstock-ui
COPY templates ./templates

RUN mkdir -p /app/data/ozon-advertising /app/data/yandex-storefront /app/data/wb-storefront /app/data/backups/database /app/data/logs /app/secrets /app/agent-credentials \
    && chmod 700 /app/agent-credentials && chown -R checkstock:checkstock /app

USER checkstock

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=3)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
