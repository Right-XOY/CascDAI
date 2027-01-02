from secrets import token_urlsafe

import pytest
from apps.disaster.models import DisasterEvent
from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient


@pytest.fixture(scope="session")
def passwords():
    with pytest.MonkeyPatch.context() as patch:
        values = {name: token_urlsafe(24) for name in ("admin", "expert", "officer")}
        for name, value in values.items():
            patch.setenv(f"SEED_{name.upper()}_PASSWORD", value)
        yield values


@pytest.fixture(scope="session")
def seed(django_db_setup, django_db_blocker, tmp_path_factory, passwords):
    with override_settings(ARTIFACTS_ROOT=tmp_path_factory.mktemp("artifacts")):
        with django_db_blocker.unblock():
            call_command("seed_demo")
        yield


@pytest.fixture(autouse=True)
def isolated(seed, db, monkeypatch):
    cache.clear()
    # TestCase rolls back at teardown. Run post-commit hooks after each view instead.
    from django.db import transaction

    monkeypatch.setattr(transaction, "on_commit", lambda callback, **kw: callback())


@pytest.fixture
def event():
    return DisasterEvent.objects.get()


@pytest.fixture
def snapshot(event):
    return event.snapshots.get(is_active=True)


@pytest.fixture
def api(passwords):
    def make(username="officer"):
        c = APIClient()

        login = c.post(
            "/api/v1/auth/login",
            {
                "username": username,
                "password": passwords[username],
            },
            format="json",
        )
        assert login.status_code == 200, login.content
        c.credentials(HTTP_AUTHORIZATION="Bearer " + login.json()["access"])
        return c

    return make


@pytest.fixture
def submit():
    def do(client, url, body=None, **headers):
        r = client.post("/api/v1/" + url, body or {}, format="json", **headers)
        assert r.status_code == 202, r.content
        status = client.get(r.json()["status_url"]).json()
        assert status["status"] == "succeeded", status
        return status

    return do
