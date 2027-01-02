import json

import pytest
from apps.accounts.models import UserProfile
from apps.disaster.models import (
    AnalysisSnapshot,
    BatchJob,
    Dataset,
    ThresholdRule,
    WarningAssessment,
    WarningPolicy,
)
from apps.knowledge.models import DRAFT, KnowledgeCard
from apps.llm.contract import fallback
from apps.llm.models import LLMInvocation
from apps.report.models import InterpretationReport
from casc_data.registry import safe
from django.contrib.auth.models import User
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient


def test_seed_idempotent(snapshot):
    user = User.objects.get(username="admin")
    user.set_password("modified")
    user.save()
    ThresholdRule.objects.filter(metric_key="i_src").update(plain_meaning_template="人工")
    call_command("seed_demo")
    assert User.objects.get(username="admin").check_password("modified")
    assert ThresholdRule.objects.get(metric_key="i_src").plain_meaning_template == "人工"
    assert AnalysisSnapshot.objects.count() == 1 and Dataset.objects.count() == 16
    assert {p.role for p in UserProfile.objects.all()} == {"admin", "expert", "field_officer"}


def test_identity(api, event):
    anon = APIClient()
    resp = anon.get("/api/v1/events", HTTP_X_TRACE_ID="trace-1")
    assert resp.status_code == 401 and set(resp.json()) == {"code", "message", "detail", "trace_id"}
    assert resp.json()["trace_id"] == "trace-1"
    officer = api()
    assert officer.get("/api/v1/users/me").json()["role"] == "field_officer"
    assert officer.get("/api/v1/users").status_code == 403
    assert (
        officer.post(f"/api/v1/events/{event.pk}/analysis-jobs", {}, format="json").status_code
        == 403
    )
    assert officer.get("/api/v1/prompt-templates").status_code == 403
    anon.force_authenticate(User.objects.create_user(username="noprof"))
    assert anon.get("/api/v1/events").status_code == 403
    admin = api("admin")
    resp = admin.post(
        "/api/v1/users",
        {"username": "someone", "password": "longtestpassword", "role": "expert"},
        format="json",
    )
    assert resp.status_code == 201 and "password" not in resp.json()
    assert (
        admin.patch(
            "/api/v1/users/" + str(resp.json()["id"]),
            {"expected_version": 1, "role": "field_officer"},
            format="json",
        ).status_code
        == 200
    )


def test_event_scope(api, event, snapshot):
    c = api("admin")
    payload = dict(
        region=str(event.region_id),
        name="test",
        location={"lat": 10, "lon": 150},
        event_time=timezone.now().isoformat(),
    )
    r = c.post("/api/v1/events", payload, format="json")
    assert r.status_code == 201, r.content
    url = "/api/v1/events/" + r.json()["id"]
    assert c.get(url + "/overview").json()["state"] == "empty"
    assert c.get(url + "/overview?snapshot_id=" + str(snapshot.pk)).status_code == 404
    assert c.post(url + "/analysis-jobs", {}, format="json").status_code == 409
    assert c.patch(url, {"expected_version": 1, "name": "修改"}, format="json").status_code == 200
    assert c.delete(url, HTTP_IF_MATCH="1").status_code == 409
    assert c.delete(url, HTTP_IF_MATCH="2").status_code == 204


def test_read_models(api, event, snapshot):
    c = api()
    url = f"/api/v1/events/{event.pk}/"
    for kind in ["overview", "signals", "rulers", "warning", "warning/windows", "simulation"]:
        r = c.get(url + kind)
        assert r.status_code == 200, r.content
        info = r.json()
        assert info["snapshot_id"] == str(snapshot.pk)
        assert info["evaluation_time"] == "2026-08-26T09:00:00+08:00"
        assert "历史回放" in info["notice"]
    warning = c.get(url + "warning").json()
    assert warning["plain"]["level"] == "L2"
    assert warning["plain"]["windows"][1]["start"] == warning["evaluation_time"]
    assert not warning["plain"]["windows"][2]["active"]
    assert WarningAssessment.objects.count() == 1
    assert len(c.get(url + "rulers?metric_key=q_src").json()["plain"]["items"]) == 1
    path = "/media/" + snapshot.artifacts.filter(format="png").first().storage_uri
    assert c.get(path).status_code == 200
    assert APIClient().get(path).status_code == 401
    assert c.get("/media/" + Dataset.objects.first().storage_uri).status_code == 404
    with pytest.raises(ValueError):
        safe(__import__("pathlib").Path.cwd(), "../x")


def test_scenarios(api, event):
    c = api()
    url = f"/api/v1/events/{event.pk}/scenarios"
    body = {"params": {"E_w": 0.0007246, "mu": 0.08}}
    r = c.post(url, body, format="json")
    assert r.status_code == 200
    assert r.json()["is_scenario"] and r.json()["plain"]["level"] == "L3"
    assert r.json()["plain"]["previous_level"] == "L2"
    assert c.post(url, dict(body, mode="heavy"), format="json").status_code == 403
    for params in ({"x": 1}, {"mu": 0}, {"mu": "bad"}):
        assert c.post(url, {"params": params}, format="json").status_code in (400, 422)
    assert not WarningAssessment.objects.exists() and AnalysisSnapshot.objects.count() == 1


def test_revisions(api, snapshot):
    c = api("admin")
    policy = WarningPolicy.objects.get()
    path = "/api/v1/warning-policies/"
    values = policy.levels
    values[1]["condition"] = {"type": "trigger_branch_met", "branch_key": "hard"}
    body = dict(levels=values, expected_version=1)
    r = c.patch(path + str(policy.pk), body, format="json")
    assert r.status_code == 201, r.content
    assert not r.json()["is_active"] and r.json()["version"] == 2
    new = path + r.json()["id"]
    assert c.patch(path + str(policy.pk), body, format="json").status_code == 409
    r = c.post(new + "/preview", {"snapshot_id": str(snapshot.pk)}, format="json")
    assert r.status_code == 200 and r.json()["plain"]["level"] == "L1"
    assert not WarningAssessment.objects.exists()
    assert c.post(new + "/activate", {"expected_version": 1}, format="json").status_code == 200
    assert c.get(f"/api/v1/events/{snapshot.event_id}/warning").json()["policy_version"] == 2
    card = KnowledgeCard.objects.filter(category="action_plan").first()
    path = "/api/v1/knowledge-cards/" + str(card.pk)
    assert c.get(path).json()["notice"] == DRAFT
    r = api("expert").patch(path, {"content": "修改", "expected_version": 1}, format="json")
    assert r.status_code == 201 and r.json()["is_active"]


def test_jobs(api, event, snapshot, submit):
    expert = api("expert")
    path = f"events/{event.pk}/"
    job = submit(expert, path + "ingest-jobs")
    assert len(job["result"]["dataset_ids"]) == 16
    job = submit(expert, path + "analysis-jobs")
    assert job["result"]["snapshot_id"] == str(snapshot.pk)
    assert submit(expert, path + "analysis-jobs")["id"] == job["id"]
    new = submit(expert, path + "analysis-jobs", {"force": True}, HTTP_IDEMPOTENCY_KEY="force")
    assert new["result"]["version"] == 2
    assert (
        expert.post(
            f"/api/v1/snapshots/{snapshot.pk}/activate", {"expected_version": 2}, format="json"
        ).status_code
        == 200
    )
    assert (
        BatchJob.objects.count() == 3 and AnalysisSnapshot.objects.get(is_active=True) == snapshot
    )


def test_exports(api, submit, event):
    c = api()
    result = submit(c, f"events/{event.pk}/reports")["result"]
    assert result["generated_by"] == "template"
    report = InterpretationReport.objects.get()
    assert DRAFT in report.sections["notice"]
    for fmt, prefix in [("md", b"##"), ("html", b"<!doctype"), ("pdf", b"%PDF")]:
        export = submit(c, f"reports/{report.pk}/export", {"format": fmt})
        stream = c.get(export["result"]["download_url"])
        assert stream.status_code == 200
        assert b"".join(stream.streaming_content).startswith(prefix)


@pytest.mark.parametrize("good", [True, False])
def test_llm_guard(monkeypatch, settings, event, submit, api, good):
    settings.LLM_MODEL = "test"
    settings.LLM_API_KEY = "unused"
    settings.LLM_BASE_URL = "https://unused.invalid"

    def provider(template, data, connection, *, feedback=""):
        assert connection.key == settings.LLM_API_KEY
        assert "series" not in data["forecast"] and "timeline" not in data["tracks"][0]
        output = fallback(data)
        output["summary"] = "历史回放" if good else "额外降水 123789 mm"
        output["signals"] = {k: "相对背景变化" for k in data["metrics"]}
        return json.dumps(output), {"prompt_tokens": 123}

    monkeypatch.setattr("apps.llm.services.call_provider", provider)
    result = submit(api(), f"events/{event.pk}/reports")["result"]
    assert result["generated_by"] == ("llm" if good else "template")
    assert LLMInvocation.objects.filter(report_id=result["report_id"]).count() == (1 if good else 2)
    assert "123789" not in InterpretationReport.objects.get().sections["summary"]
