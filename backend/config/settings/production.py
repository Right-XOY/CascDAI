from os import getenv

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

if (
    len(getenv("DJANGO_SECRET_KEY", "")) < 40
    or not all(
        getenv(k)
        for k in (
            "POSTGRES_HOST",
            "POSTGRES_PASSWORD",
            "REDIS_URL",
            "CELERY_BROKER_URL",
            "AI_SERVICE_URL",
        )
    )
    or getenv("POSTGRES_PASSWORD") == "change-me"
):
    raise ImproperlyConfigured("请设置生产密钥、数据库口令和服务地址")
SECURE_CONTENT_TYPE_NOSNIFF = True
