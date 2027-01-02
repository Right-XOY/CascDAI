"""Load separate Django settings in fresh processes without touching real services."""

import os
import subprocess
import sys
from pathlib import Path
from secrets import token_urlsafe

import pytest
from cryptography.fernet import Fernet


def run_settings(tmp_path, module="production", **overrides):
    key = tmp_path / "django_key"
    key.write_text(token_urlsafe(56), encoding="ascii")
    env = {
        name: os.environ[name]
        for name in ("SystemRoot", "PATH", "TEMP", "TMP")
        if name in os.environ
    }
    env.update(
        DJANGO_SETTINGS_MODULE="config.settings." + module,
        DJANGO_ALLOWED_HOSTS="casc.example.org",
        DJANGO_SECRET_KEY_FILE=str(key),
        LLM_CREDENTIAL_KEY=Fernet.generate_key().decode("ascii"),
        POSTGRES_HOST="db.example.org",
        POSTGRES_DB="casc",
        POSTGRES_USER="app",
        POSTGRES_PASSWORD=token_urlsafe(24),
        CELERY_BROKER_URL=f"amqps://worker:{token_urlsafe(24)}@queue.example.org//",
        REDIS_URL=f"rediss://:{token_urlsafe(24)}@cache.example.org/0",
        AI_SERVICE_URL="http://ai-service:8100",
        AI_SERVICE_TOKEN=token_urlsafe(36),
        ARTIFACTS_ROOT=str(tmp_path),
        PYTHONUTF8="1",
    )
    env.update(overrides)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            """
from django.conf import settings as s
assert s.SECURE_SSL_REDIRECT and s.SECURE_HSTS_SECONDS and s.SECURE_PROXY_SSL_HEADER
assert not s.DEBUG and not s.HEALTH_DETAILS and s.SESSION_COOKIE_SECURE and s.CSRF_COOKIE_SECURE
assert s.DATABASES["default"]["OPTIONS"]["sslmode"] == "verify-full"
assert s.CACHES["default"]["OPTIONS"]["ssl_check_hostname"]
assert s.CELERY_BROKER_USE_SSL["cert_reqs"]
assert not s.CELERY_TASK_ALWAYS_EAGER
""",
        ],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        check=False,
        capture_output=True,
        encoding="utf-8",
    )
    assert not (tmp_path / ".dev-key").exists()
    return result


@pytest.mark.parametrize("module", ["production", "staging"])
def test_deployed_settings(tmp_path, module):
    result = run_settings(tmp_path, module)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "name,value",
    [
        ("DJANGO_SECRET_KEY_FILE", ""),
        ("LLM_CREDENTIAL_KEY", ""),
        ("DJANGO_ALLOWED_HOSTS", "*"),
        ("DJANGO_ALLOWED_HOSTS", ""),
        ("DJANGO_DEBUG", "true"),
        ("POSTGRES_PASSWORD", "change-me"),
        ("RABBITMQ_DEFAULT_PASS", "guest"),
        ("CELERY_BROKER_URL", "amqps://app:change%2Dme@queue//"),
        ("CELERY_BROKER_URL", "amqp://app:disabled@queue//"),
        ("REDIS_URL", "redis://redis/0"),
        ("AI_SERVICE_TOKEN", ""),
        ("AI_SERVICE_URL", "http://external.example.org"),
    ],
)
def test_production_rejects_unsafe_env(tmp_path, name, value):
    result = run_settings(tmp_path, **{name: value})
    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
    assert name.removesuffix("_FILE") in result.stderr
