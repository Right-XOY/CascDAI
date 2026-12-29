FROM python:3.12-slim AS dependencies
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/srv/backend:/srv/ai-service:/srv/ml-platform:/srv/data-platform
WORKDIR /srv
COPY backend/pyproject.toml backend/
COPY ai-service/pyproject.toml ai-service/
COPY ml-platform/pyproject.toml ml-platform/
RUN pip install --no-cache-dir "./backend[dev]" ./ai-service ./ml-platform
FROM dependencies
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 fonts-wqy-zenhei && rm -rf /var/lib/apt/lists/*
RUN python -c "import rasterio"
COPY backend backend
COPY contracts contracts
COPY data-platform data-platform
COPY ai-service ai-service
COPY ml-platform ml-platform
COPY scripts/smoke.py scripts/smoke.py
WORKDIR /srv/backend
CMD ["gunicorn", "config.wsgi", "--bind=0.0.0.0:8000", "--workers=3", "--timeout=60"]
