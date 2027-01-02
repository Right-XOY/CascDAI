FROM ghcr.io/astral-sh/uv:0.11.29 AS uv
FROM python:3.12-slim AS dependencies
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/srv/backend:/srv/ai-service:/srv/ml-platform:/srv/data-platform
WORKDIR /srv
COPY backend/pyproject.toml backend/
COPY ai-service/pyproject.toml ai-service/
COPY ml-platform/pyproject.toml ml-platform/
RUN --mount=from=uv,source=/uv,target=/bin/uv --mount=type=cache,target=/root/.cache/uv \
    uv pip install --system --link-mode=copy ./backend ./ai-service ./ml-platform
FROM dependencies AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 fonts-wqy-zenhei && rm -rf /var/lib/apt/lists/*
RUN python -c "import rasterio"
COPY backend backend
COPY contracts contracts
COPY data-platform data-platform
COPY ai-service ai-service
COPY ml-platform ml-platform
RUN groupadd --gid 10001 artifacts && useradd --uid 10001 --gid artifacts --create-home casc \
    && install -d -o casc -g artifacts -m 0750 /artifacts
ENV ARTIFACTS_ROOT=/artifacts NUMBA_CACHE_DIR=/tmp/numba
WORKDIR /srv/backend
CMD ["gunicorn", "config.wsgi", "--bind=0.0.0.0:8000", "--workers=3", "--timeout=60"]

FROM runtime AS development
RUN --mount=from=uv,source=/uv,target=/bin/uv --mount=type=cache,target=/root/.cache/uv \
    uv pip install --system --link-mode=copy "/srv/backend[dev]"
COPY scripts/smoke.py /srv/scripts/smoke.py
ENV DJANGO_SETTINGS_MODULE=config.settings.development
# Existing development volumes contain root-only seed data and .dev-key.
USER 0:10001

FROM runtime AS production
ENV DJANGO_SETTINGS_MODULE=config.settings.production
USER 10001:10001
