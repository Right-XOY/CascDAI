import json
from copy import deepcopy

import pytest
from apps.disaster.contracts import validate_snapshot
from apps.disaster.models import AnalysisSnapshot, ThresholdRule, WarningPolicy
from casc_ai.rules import check_tree, validate_rule
from casc_ai.schema import Snapshot
from casc_ml.solver import run_checks_2d
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction


def test_paper(snapshot):
    modules = snapshot.payload["modules"]
    signals = modules["signals"]["items"]
    assert [s["key"] for s in signals[:5]] == [
        "precip_30d",
        "h_30d",
        "ri_b_3d",
        "ws_10m_30d",
        "le_30d",
    ]
    assert [s["consensus"] for s in signals[:5]] == pytest.approx(
        [0.976, 0.938, 0.722, 0.696, 0.672]
    )
    t = modules["trigger"]
    assert not any(t["branches"].values())
    assert t["rain"]["a"] == pytest.approx(7.30769179856)
    assert t["rain"]["b"] == pytest.approx(0.26719810069)
    assert t["metrics"]["api_30d"]["value"] == pytest.approx(23.71811332)
    assert t["metrics"]["api_30d"]["threshold"] == pytest.approx(23.05921213)
    assert t["metrics"]["pdd_7d"]["value"] == pytest.approx(35.97760433)
    assert t["metrics"]["pdd_7d"]["threshold"] == pytest.approx(37.23171721)
    assert t["soft_risk"]["q_src"] == pytest.approx(0.07263504288)
    assert t["soft_risk"]["percentile"] == pytest.approx(0.80163934)
    f = modules["forecast"]
    assert f["conditional_interval"] == ["2026-08-26T11:00:00+08:00", "2026-08-31T05:00:00+08:00"]
    assert f["pi24"] == pytest.approx(0.2450088458)
    assert f["effective_members"] == pytest.approx(1.52820285)
    assert f["lead_lower_bound_h"] == pytest.approx(121.5)
    assert f["warning_fraction"] == pytest.approx(40 / 41)
    assert f["envelope_km"] == pytest.approx([7.0172024, 42.1861977])
    sim = modules["simulation"]
    assert [t["runout_km"] for t in sim["tracks"]] == pytest.approx([15.679251, 20.728511])
    assert not sim["reach_confirmed"] and len(sim["sensitivity"]) == 50
    assert snapshot.artifacts.count() == 8
    assert [t["phase"] for t in sim["tracks"]] == ["冰岩碎屑流", "泥石流"]


def test_solver():
    checks = run_checks_2d()
    assert checks["hydrostatic_max_u_ms"] < 1e-7
    assert abs(checks["mass_resid_rel"]) < 0.001
    assert abs(checks["inclined_ratio"] - 1) < 0.1


def test_schema_and_immutable(snapshot):
    assert Snapshot.model_json_schema() == json.loads(
        settings.SNAPSHOT_CONTRACT_PATH.read_text(encoding="utf8")
    )
    validate_snapshot(snapshot.payload)
    p = deepcopy(snapshot.payload)
    p["contract_version"] = "unknown"
    with pytest.raises(ValueError, match="contract_version"):
        validate_snapshot(p)
    p = deepcopy(snapshot.payload)
    del p["meta"]["evaluation_time"]
    with pytest.raises(ValueError, match="evaluation_time"):
        validate_snapshot(p)
    with pytest.raises(ValidationError):
        snapshot.save()
    with pytest.raises(IntegrityError), transaction.atomic():
        AnalysisSnapshot.objects.create(
            event=snapshot.event,
            is_active=True,
            version=10,
            payload={},
            evaluation_time=snapshot.evaluation_time,
            generated_at=snapshot.generated_at,
            data_until=snapshot.data_until,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        WarningPolicy.objects.create(
            event_type="chain", version=2, is_active=True, levels=[], window_rules={}
        )


def test_restricted_dsl():
    for tree in (
        {"op": "all_of", "conditions": []},
        {"type": "eval", "code": "foo"},
        {"op": "not", "condition": {"type": "simulation_reach_confirmed", "target": "other"}},
    ):
        with pytest.raises(ValueError):
            check_tree(tree)
    rule = ThresholdRule.objects.get(metric_key="ws_10m_30d")
    assert rule.direction == "lower_worse"
    rule.bands[1]["value"] = rule.bands[-1]["value"]
    with pytest.raises(ValueError):
        validate_rule(rule)
