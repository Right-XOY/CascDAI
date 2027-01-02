from secrets import token_urlsafe

from cryptography.fernet import Fernet

from .base import *  # noqa: F403

CELERY_TASK_ALWAYS_EAGER = True
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
AI_SERVICE_URL = LLM_BASE_URL = LLM_API_KEY = LLM_MODEL = ""
AI_SERVICE_TOKEN = token_urlsafe(32)
LLM_CREDENTIAL_KEY = Fernet.generate_key().decode("ascii")
NGINX_MEDIA = False
SECRET_KEY = token_urlsafe(48)
