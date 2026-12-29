from copy import deepcopy

import pytest
from apps.disaster.contracts import validate_snapshot
from apps.disaster.models import AnalysisSnapshot, ThresholdRule, WarningAssessment, WarningPolicy
from apps.disaster.reading import reading
from apps.llm.contract import SCHEMA, fallback, packet, validate_output
from django.core.cache import cache
from django.db import IntegrityError, connection, transaction


@pytest.mark.parametrize("kind", ["future", "cdf", "arrivals", "unsafe_path"])
def test_malformed_snapshot(snapshot, kind):
    obj = deepcopy(snapshot.payload)
    if kind == "future":
        obj["modules"]["signals"]["items"][0]["history"][-1]["time"] = "2026-08-26T11:30:00+08:00"
    elif kind == "cdf":
        obj["modules"]["forecast"]["series"][3]["cdf"] = 0.30
    elif kind == "arrivals":
        obj["modules"]["simulation"]["tracks"][0]["arrival_s"] = 10.0
    else:
        obj["artifacts"][0]["storage_uri"] = "../not-allowed.png"
    with pytest.raises(ValueError):
        validate_snapshot(obj)


def test_threshold_versions_and_assessments(snapshot, api):
    admin = api("admin")
    obj = ThresholdRule.objects.get(metric_key="api_30d")
    quick = f"/api/v1/events/{snapshot.event_id}/warning"
    old = admin.get(quick).json()
    path = "/api/v1/threshold-rules/"
    invalid = admin.patch(
        path + str(obj.pk),
        {"bands": list(reversed(obj.bands)), "expected_version": 1},
        format="json",
    )
    assert invalid.status_code == 422
    new = admin.patch(
        path + str(obj.pk),
        {"plain_meaning_template": "第二版", "expected_version": 1},
        format="json",
    )
    assert new.status_code == 201
    uid = new.json()["id"]
    policy = WarningPolicy.objects.get()
    view = admin.post(
        f"/api/v1/warning-policies/{policy.pk}/preview",
        {"snapshot_id": str(snapshot.pk), "threshold_ids": [uid]},
        format="json",
    )
    assert (
        view.json()["threshold_digest"] != old["threshold_digest"]
        and WarningAssessment.objects.count() == 1
    )
    assert (
        admin.post(path + uid + "/activate", {"expected_version": 1}, format="json").status_code
        == 200
    )
    new = admin.get(quick).json()
    assert (
        new["assessment_id"] != old["assessment_id"]
        and new["threshold_digest"] == view.json()["threshold_digest"]
    )
    assert new["technical"]["rulers"]["api_30d"]["plain_meaning"] == "第二版"
    assert WarningAssessment.objects.count() == 2
    old_detail = admin.get("/api/v1/warning-assessments/" + old["assessment_id"])
    assert old_detail.json()["response"]["threshold_digest"] == old["threshold_digest"]


def test_existing_assessment_available_offline(settings, snapshot):
    before = reading(snapshot, "warning", "test")
    cache.clear()
    settings.AI_SERVICE_URL = "http://invalid.invalid"
    assert reading(snapshot, "warning", "test") == before


@pytest.mark.parametrize("bad", ["references", "summary", "actions", "warning", "numeric"])
def test_output_guard(snapshot, bad):
    reading(snapshot, "warning", "test")
    data = packet(WarningAssessment.objects.get(), [])
    out = fallback(deepcopy(data))
    out.update(summary="历史复盘", signals={k: "信号解读" for k in data["metrics"]})
    validate_output(out, data, SCHEMA)
    if bad == "references":
        out["references"].append("card:unknown")
    elif bad == "summary":
        out[bad] = "这次预测了事件"
    elif bad == "actions":
        out["actions"].append("编造的动作")
    elif bad == "warning":
        out["warning"] = "篡改评估结果"
    else:
        out["summary"] = "X99999.9"
    with pytest.raises(ValueError):
        validate_output(out, data, SCHEMA)


def test_database_history_and_geometry(snapshot):
    if connection.vendor != "postgresql":
        return
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT ST_X(location_geom), ST_SRID(gully_location_geom) FROM disaster_events WHERE id=%s",
            [snapshot.event_id],
        )
        assert cursor.fetchone() == (85.53, 4326)
    with pytest.raises(IntegrityError), transaction.atomic():
        AnalysisSnapshot.objects.filter(pk=snapshot.pk).update(payload={})


def test_user_refresh(api):
    c = api()
    assert c.get("/api/v1/users/me").status_code == 200
    from django.contrib.auth.models import User
    from rest_framework_simplejwt.tokens import RefreshToken

    token = RefreshToken.for_user(User.objects.get(username="officer"))
    assert "access" in c.post("/api/v1/auth/refresh", {"refresh": str(token)}, format="json").json()
