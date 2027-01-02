"""Isolated, offline Django server for browser tests. No changes to local.sqlite3."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.test"
os.environ.pop("POSTGRES_HOST", None)
for role in ("ADMIN", "EXPERT", "OFFICER"):
    os.environ[f"SEED_{role}_PASSWORD"] = os.environ[f"E2E_{role}"]

import django  # noqa: E402
from django.conf import settings  # noqa: E402
from django.core.management import call_command  # noqa: E402

with TemporaryDirectory(prefix="casc-e2e-") as folder:
    settings.DATABASES["default"] = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": Path(folder) / "test.sqlite3",
    }
    settings.ARTIFACTS_ROOT = Path(folder) / "artifacts"
    settings.ARTIFACTS_ROOT.mkdir()
    django.setup()
    call_command("migrate", interactive=False, verbosity=0)
    call_command("seed_demo")
    call_command("runserver", "127.0.0.1:8018", use_reloader=False)
