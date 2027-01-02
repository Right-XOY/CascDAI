from apps.accounts.views import Login, Logout, Refresh, Users
from apps.disaster import configuration as c
from apps.disaster import views as v
from apps.disaster.models import SnapshotArtifact
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.shortcuts import get_object_or_404
from django.urls import include, path
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.routers import SimpleRouter


@api_view(["GET"])
def artifact(request, uri):
    item = get_object_or_404(SnapshotArtifact, storage_uri=uri, snapshot__status="succeeded")
    return v.media(item.storage_uri)


@api_view(["GET"])
@permission_classes([AllowAny])
@authentication_classes([])
def health(request):
    checks = {}

    def check(key, fn):
        try:
            checks[key] = bool(fn())
        except Exception:
            checks[key] = False

    def database():
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone()

    check("database", database)
    check("cache", lambda: cache.set("casc_health", True, 10) or cache.get("casc_health"))
    if settings.AI_SERVICE_URL:
        import httpx

        check(
            "inference",
            lambda: (
                httpx.get(
                    settings.AI_SERVICE_URL + "/internal/v1/healthz",
                    timeout=3,
                    trust_env=False,
                    headers={"X-Service-Token": settings.AI_SERVICE_TOKEN},
                ).is_success
            ),
        )
    if not settings.CELERY_TASK_ALWAYS_EAGER:
        from config.celery import app

        def broker():
            with app.connection_for_read() as conn:
                conn.ensure_connection(max_retries=0)
                return conn.connected

        check("broker", broker)
        if checks["broker"]:
            check("workers", lambda: app.control.inspect(timeout=1).ping())
    ok = all(checks.values())
    data = {"status": "ok" if ok else "degraded"}
    if settings.HEALTH_DETAILS:
        data["checks"] = checks
    return Response(data, status=200 if ok else 503)


router = SimpleRouter()
router.trailing_slash = "/?"
for name, view in {
    "users": Users,
    "regions": v.Regions,
    "events": v.Events,
    "data-sources": v.Sources,
    "datasets": v.Datasets,
    "snapshots": v.Snapshots,
    "warning-assessments": v.Assessments,
    "reports": v.Reports,
    "jobs": v.Jobs,
    "threshold-rules": c.Thresholds,
    "warning-policies": c.Policies,
    "knowledge-cards": c.Cards,
    "prompt-templates": c.Templates,
    "audit-logs": c.Audit,
    "llm-invocations": c.Invocations,
}.items():
    router.register(name, view, basename=name)

urlpatterns = [
    path("api/v1/", include(router.urls)),
    path("api/v1/auth/login", Login.as_view()),
    path("api/v1/auth/refresh", Refresh.as_view()),
    path("api/v1/auth/logout", Logout.as_view()),
    path("api/v1/healthz", health),
    path("healthz", health),
    path("media/<path:uri>", artifact),
]
