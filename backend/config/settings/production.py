"""Production and staging share the same transport and credential requirements."""

import re
import ssl
from os import getenv
from secrets import token_urlsafe
from urllib.parse import unquote, urlsplit

from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured

from . import base
from .base import *  # noqa: F403


def require(ok, name):
    if not ok:
        raise ImproperlyConfigured(f"请检查生产配置 {name}")


def credential(value, name, minimum=12):
    normalized = (value or "").strip().lower()
    require(
        len(normalized) >= minimum
        and len(set(normalized)) >= 6
        and not normalized.startswith(
            ("change-me", "changeme", "dev-", "django-insecure-", "example", "password")
        ),
        name,
    )


def endpoint(url, name, scheme):
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        raise ImproperlyConfigured(f"请检查生产配置 {name}") from None
    require(
        parsed.scheme == scheme
        and parsed.hostname
        and port != 0
        and not parsed.query
        and not parsed.fragment
        and ";" not in url,
        name,
    )
    credential(unquote(parsed.password or ""), name)
    if scheme == "amqps":
        require(parsed.username and unquote(parsed.username) != "guest", name)
    return parsed


PROCESS = getenv("CASC_PROCESS", "api")
require(PROCESS in {"api", "worker", "beat", "migrate", "inference"}, "CASC_PROCESS")
require(getenv("DJANGO_DEBUG", "false").lower() in ("false", "0"), "DJANGO_DEBUG")
require(
    base.POSTGRES and getenv("POSTGRES_USER") and getenv("POSTGRES_DB"), "POSTGRES_HOST/USER/DB"
)
credential(base.DATABASES["default"]["PASSWORD"], "POSTGRES_PASSWORD")
base.DATABASES["default"]["OPTIONS"] = {
    "sslmode": "verify-full",
    "sslrootcert": getenv("PGSSLROOTCERT", "/etc/ssl/certs/ca-certificates.crt"),
    "connect_timeout": 5,
}
if PROCESS == "api":
    credential(base.SECRET_KEY, "DJANGO_SECRET_KEY", 50)
    ALLOWED_HOSTS = [h.strip() for h in getenv("DJANGO_ALLOWED_HOSTS", "").split(",")]
    require(
        all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", h) for h in ALLOWED_HOSTS),
        "DJANGO_ALLOWED_HOSTS",
    )
    require(
        base.AI_SERVICE_URL == "http://ai-service:8100"
        or base.AI_SERVICE_URL.startswith("https://"),
        "AI_SERVICE_URL",
    )
    REST_FRAMEWORK = {**base.REST_FRAMEWORK, "NUM_PROXIES": 1}
else:
    # These processes never sign JWTs. Keep the API signing key out of their containers.
    SECRET_KEY = token_urlsafe(48)
    ALLOWED_HOSTS = []

if PROCESS == "api" or base.LLM_CREDENTIAL_KEY:
    try:
        Fernet(base.LLM_CREDENTIAL_KEY)
    except (ValueError, TypeError):
        raise ImproperlyConfigured("请检查生产配置 LLM_CREDENTIAL_KEY") from None

if PROCESS in {"api", "inference"}:
    credential(base.AI_SERVICE_TOKEN, "AI_SERVICE_TOKEN", 32)
    require(
        base.AI_SERVICE_TOKEN.isascii() and base.AI_SERVICE_TOKEN.isprintable(), "AI_SERVICE_TOKEN"
    )
if PROCESS in {"api", "worker", "beat"}:
    endpoint(base.CELERY_BROKER_URL, "CELERY_BROKER_URL", "amqps")
    CELERY_BROKER_USE_SSL = {"cert_reqs": ssl.CERT_REQUIRED, "server_hostname": None}
    if getenv("RABBITMQ_DEFAULT_PASS") is not None:
        credential(getenv("RABBITMQ_DEFAULT_PASS"), "RABBITMQ_DEFAULT_PASS")
    # Job status and results are persisted in PostgreSQL, so no extra result store is needed.
    CELERY_TASK_IGNORE_RESULT = True
    CELERY_RESULT_BACKEND = None
    require(not getenv("CELERY_RESULT_BACKEND"), "CELERY_RESULT_BACKEND")
if PROCESS == "api":
    endpoint(base.REDIS_URL, "REDIS_URL", "rediss")
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": base.REDIS_URL,
            "OPTIONS": {
                "ssl_cert_reqs": "required",
                "ssl_check_hostname": True,
                "socket_connect_timeout": 3,
                "socket_timeout": 3,
            },
        }
    }
if base.LLM_BASE_URL:
    require(base.LLM_BASE_URL.startswith("https://"), "LLM_BASE_URL")

HEALTH_DETAILS = False
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 31536000
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
