from secrets import token_urlsafe

from .base import *  # noqa: F403

CELERY_TASK_ALWAYS_EAGER = True
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
AI_SERVICE_URL = LLM_BASE_URL = LLM_API_KEY = LLM_MODEL = ""
NGINX_MEDIA = False
SECRET_KEY = token_urlsafe(48)
