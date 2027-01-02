import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")
if os.getenv("CASC_PROCESS", "api") != "api":
    raise RuntimeError("WSGI 必须以 API 服务配置启动")
application = get_wsgi_application()
