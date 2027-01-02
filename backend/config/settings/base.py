from datetime import timedelta
from os import getenv
from pathlib import Path

from config import ROOT


def secret(name, default=""):
    path = getenv(name + "_FILE")
    if path:
        return Path(path).read_text(encoding="utf-8").rstrip("\r\n")
    return getenv(name, default)


BASE_DIR = ROOT / "backend"
SECRET_KEY = secret("DJANGO_SECRET_KEY")
HEALTH_DETAILS = True
DEBUG = False
ALLOWED_HOSTS = getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,backend").split(",")
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "apps.accounts",
    "apps.audit",
    "apps.disaster",
    "apps.knowledge",
    "apps.llm",
    "apps.report",
]
MIDDLEWARE = [
    "common.api.TraceMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "Asia/Shanghai"
LANGUAGE_CODE = "zh-hans"
APPEND_SLASH = False
POSTGRES = bool(getenv("POSTGRES_HOST"))
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": getenv("POSTGRES_DB", "cascdai"),
        "USER": getenv("POSTGRES_USER"),
        "PASSWORD": secret("POSTGRES_PASSWORD"),
        "HOST": getenv("POSTGRES_HOST"),
        "PORT": getenv("POSTGRES_PORT", "5432"),
    }
    if POSTGRES
    else {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "local.sqlite3"}
}
REDIS_URL = secret("REDIS_URL")
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.accounts.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["common.api.HasRole"],
    "DEFAULT_PAGINATION_CLASS": "common.api.Page",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "common.api.handle_error",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "login": "10/min",
        "tokens": "30/min",
        "reports": "12/min",
        "scenario": "60/min",
    },
}
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "CHECK_REVOKE_TOKEN": True,
}
CELERY_BROKER_URL = secret("CELERY_BROKER_URL", "memory://")
CELERY_RESULT_BACKEND = secret("CELERY_RESULT_BACKEND", "cache+memory://")
CELERY_TASK_ALWAYS_EAGER = CELERY_BROKER_URL == "memory://"
CELERY_TASK_DEFAULT_QUEUE = "default"
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_PUBLISH_RETRY_POLICY = {"max_retries": 2}
CELERY_BROKER_CONNECTION_TIMEOUT = 4
CELERY_BEAT_SCHEDULE = {
    "expire-stalled-jobs": {"task": "apps.disaster.tasks.expire_stalled", "schedule": 60.0},
    "expire-tokens": {"task": "apps.accounts.tasks.expire_tokens", "schedule": 86400.0},
}
ARTIFACTS_ROOT = Path(getenv("ARTIFACTS_ROOT", ROOT / "artifacts"))
DATA_ROOT = Path(getenv("DATA_ROOT", ROOT / "data-platform"))
SNAPSHOT_CONTRACT_PATH = Path(
    getenv("SNAPSHOT_CONTRACT_PATH", ROOT / "contracts/snapshot.schema.json")
)
AI_SERVICE_URL = getenv("AI_SERVICE_URL", "").rstrip("/")
AI_SERVICE_TOKEN = secret("AI_SERVICE_TOKEN")
LLM_BASE_URL = getenv("LLM_BASE_URL", "").rstrip("/")
LLM_API_KEY = secret("LLM_API_KEY")
LLM_CREDENTIAL_KEY = secret("LLM_CREDENTIAL_KEY")
LLM_MODEL = getenv("LLM_MODEL", "")
LLM_TIMEOUT = float(getenv("LLM_TIMEOUT", "25"))
NGINX_MEDIA = getenv("NGINX_MEDIA") == "1"
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"cascdai": {"handlers": ["console"], "level": "INFO", "propagate": False}},
}
