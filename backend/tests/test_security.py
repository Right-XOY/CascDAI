import json
from secrets import token_urlsafe

import pytest
from apps.audit.models import AuditLog
from apps.disaster.models import WarningAssessment
from apps.disaster.views import MAX_POINTS, MAX_POLYGONS, MAX_RINGS
from apps.knowledge.models import KnowledgeCard
from apps.llm.models import PromptTemplate
from casc_ai.rules import STATES
from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework.test import APIClient


def login(client, password):
    return client.post(
        "/api/v1/auth/login", {"username": "officer", "password": password}, format="json"
    )


def test_rotation_revokes_pair_and_logout_is_session_scoped(passwords):
    client = APIClient()
    first = login(client, passwords["officer"]).json()
    other = login(client, passwords["officer"]).json()

    def me(pair):
        return client.get(
            "/api/v1/users/me", HTTP_AUTHORIZATION="Bearer " + pair["access"]
        ).status_code

    def consume(action, pair):
        return client.post("/api/v1/auth/" + action, {"refresh": pair["refresh"]}, format="json")

    assert me(first) == 200
    second = consume("refresh", first).json()
    assert second["refresh"] != first["refresh"] and me(second) == 200
    assert consume("refresh", first).status_code == me(first) == 401
    assert consume("logout", second).status_code == 200
    assert consume("refresh", second).status_code == me(second) == 401
    assert me(other) == 200
    user = User.objects.get(username="officer")
    user.set_password(token_urlsafe(20))
    user.save()
    assert me(other) == consume("refresh", other).status_code == 401


def test_failed_logins_lock_and_audit_without_passwords(passwords):
    client = APIClient()
    wrong = token_urlsafe(24)
    for _ in range(5):
        assert login(client, wrong).status_code == 401
    assert login(client, passwords["officer"]).status_code == 401
    failures = AuditLog.objects.filter(action="login.failed")
    assert failures.count() == 6 and failures.filter(detail__locked=True).exists()
    cache.clear()
    assert login(client, passwords["officer"]).status_code == 200
    assert AuditLog.objects.filter(action="login.success", actor__username="officer").exists()
    details = json.dumps(list(AuditLog.objects.values()), default=str)
    assert wrong not in details and passwords["officer"] not in details


def test_unknown_fields_and_write_limits(api, event, snapshot):
    admin = api("admin")
    assert (
        admin.post(
            "/api/v1/auth/login", {"username": "x", "password": "x", "extra": 1}, format="json"
        ).status_code
        == 400
    )
    assert (
        admin.post(
            "/api/v1/regions", {"code": "ABC", "name": "a", "extra": 1}, format="json"
        ).status_code
        == 400
    )
    assert (
        admin.post(
            f"/api/v1/snapshots/{snapshot.id}/activate",
            {"expected_version": 1, "extra": 1},
            format="json",
        ).status_code
        == 400
    )

    def patch(path, data):
        return admin.patch(
            "/api/v1/" + path, {"expected_version": 1, **data}, format="json"
        ).status_code

    for data in ({"version": 7}, {"unknown": True}, {"chain_stages": ["x"] * 33}):
        assert patch(f"events/{event.id}", data) == 400
    card = KnowledgeCard.objects.first()
    for key in ("tags", "metric_keys"):
        assert patch(f"knowledge-cards/{card.id}", {key: ["tag"] * 65}) == 400
    assert (
        patch(f"prompt-templates/{PromptTemplate.objects.get().id}", {"system_prompt": "x" * 16001})
        == 400
    )
    ring = [[0, 0], [1, 0], [1, 1], [0, 0]]
    path = f"regions/{event.region_id}"
    for coordinates in (
        [],
        [[]],
        [[ring]] * (MAX_POLYGONS + 1),
        [[ring] * (MAX_RINGS + 1)],
        [[[[1, 1]] * (MAX_POINTS + 1)]],
        [[[[True, 2]] * 4]],
    ):
        assert (
            patch(path, {"boundary": {"type": "MultiPolygon", "coordinates": coordinates}}) == 400
        )
    assert patch(path, {"boundary": {"type": "MultiPolygon", "coordinates": [[ring]]}}) == 200


@pytest.mark.parametrize("accel", [False, True])
def test_download_sandbox(settings, tmp_path, accel):
    from apps.disaster.views import media

    settings.NGINX_MEDIA = accel
    settings.ARTIFACTS_ROOT = tmp_path
    (tmp_path / "report.html").write_bytes(b"<h1>Test</h1>")
    response = media("report.html")
    try:
        assert response["Content-Security-Policy"] == "default-src 'none'; sandbox"
        assert response["Content-Disposition"].startswith("attachment")
        assert response.has_header("X-Accel-Redirect") == accel
    finally:
        response.close()


@pytest.mark.parametrize("level", [1, 3])
def test_warning_state_is_canonical(snapshot, monkeypatch, level):
    from apps.disaster import reading

    original = reading.fetch

    def fetch(*args, **kwargs):
        data = original(*args, **kwargs)
        data["plain"]["max_level"] = level
        return data

    monkeypatch.setattr(reading, "fetch", fetch)
    result = reading.reading(snapshot, "warning", "test")
    assessment = WarningAssessment.objects.get(pk=result["assessment_id"])
    assert assessment.state == STATES[level]
    assessment.state = {1: "attention", 3: "emergency"}[level]
    from apps.disaster.views import Assessments

    view = Assessments()
    view.action = "retrieve"
    assert view.get_serializer_class()(assessment).data["state"] == STATES[level]


def test_internal_service_auth_and_health(settings):
    import asyncio

    import httpx
    from casc_ai.main import app

    settings.HEALTH_DETAILS = False
    assert APIClient().get("/api/v1/healthz").json() == {"status": "ok"}
    url = "/internal/v1/snapshots/not-a-uuid/warning"

    async def check():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            assert (await client.get("/openapi.json")).status_code == 404
            assert (await client.get("/internal/v1/healthz")).status_code == 401
            assert (await client.get(url, headers={"X-Service-Token": "wrong"})).status_code == 401
            assert (
                await client.get(url, headers={"X-Service-Token": settings.AI_SERVICE_TOKEN})
            ).status_code == 422
            settings.AI_SERVICE_TOKEN = ""
            assert (await client.get(url)).status_code == 401

    asyncio.run(check())
