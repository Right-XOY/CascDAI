import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for package in ("ai-service", "ml-platform", "data-platform"):
    sys.path.insert(0, str(ROOT / package))
from .celery import app as celery_app  # noqa: E402

__all__ = ["celery_app"]
