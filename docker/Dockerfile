# Build from the repo root:  docker build -f docker/Dockerfile -t printhub .
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-trixie
# print client tools only (no CUPS daemon, no SANE in the container)
RUN apt-get update && apt-get install -y --no-install-recommends cups-client cups-ipp-utils poppler-utils tzdata \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv/app
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/app backend/app
COPY --from=web /web/dist frontend/dist
RUN useradd -u 1000 -M -s /usr/sbin/nologin printhub 2>/dev/null; mkdir -p /data && chown 1000:100 /data
ENV DATA_DIR=/data APP_PORT=8088 HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 1000:100
WORKDIR /srv/app/backend
HEALTHCHECK --interval=60s --timeout=10s --start-period=20s CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"APP_PORT\"]}/healthz', timeout=8)"
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${APP_PORT}"]
