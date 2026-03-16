# ── Stage 1: Build ────────────────────────────────────────────
FROM python:3.11-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    gdal-bin libgdal-dev libproj-dev gcc g++ libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ── Stage 2: propai-backend production image ──────────────────
FROM python:3.11-slim AS production

LABEL org.opencontainers.image.title="propai-backend"
LABEL org.opencontainers.image.description="PropAI API + Celery workers — Madhya Pradesh"

RUN apt-get update && apt-get install -y --no-install-recommends \
    gdal-bin libgdal32 libproj25 libpq5 curl tini \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -r propai \
    && useradd  -r -g propai -s /sbin/nologin propai

COPY --from=builder /install /usr/local

WORKDIR /app
COPY --chown=propai:propai . .

RUN mkdir -p data/satellite data/models data/reports logs \
    && chown -R propai:propai /app

USER propai
EXPOSE 8000

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
