"""Deterministic ruler, restricted policy DSL and action windows. No wall clock."""

from datetime import timedelta
from typing import Literal

from pydantic import Field, TypeAdapter

from .schema import Strict, Unit, stamp

STATES = ["normal", "watch", "alert", "critical"]


class Band(Strict):
    state: Literal["normal", "watch", "alert", "critical"]
    label: str
    value: float | None


class Mark(Strict):
    key: str
    label: str
    value: float
    meaning: str


class Action(Strict):
    text: str
    priority: int
    owner_hint: str


class Level(Strict):
    code: Literal["L1", "L2", "L3"]
    label: str
    rule_id: str = Field(min_length=1)
    condition: dict
    actions: list[Action]
    review_status: Literal["draft", "reviewed"] = "draft"


class Windows(Strict):
    validity_h: int = Field(ge=1, le=720)
    preparation_h: int = Field(ge=0, le=720)
    margin_min: int = Field(ge=0, le=1440)


class RulerTest(Strict):
    type: Literal["ruler_state_at_least"]
    metric_key: str
    state: Literal["normal", "watch", "alert", "critical"]


class Branch(Strict):
    type: Literal["trigger_branch_met"]
    branch_key: Literal["rain", "melt", "hard", "watch_src"]


class Risk(Strict):
    type: Literal["soft_risk_at_least"]
    metric_key: Literal["q_src", "percentile", "p_gully"]
    threshold: Unit


class Probability(Strict):
    type: Literal["forecast_probability_within"]
    horizon_h: int = Field(ge=1, le=120)
    threshold: Unit


class Reach(Strict):
    type: Literal["simulation_reach_confirmed"]
    target: Literal["port"]


LEAF = TypeAdapter(RulerTest | Branch | Risk | Probability | Reach)


def check_tree(node, depth=0):
    if depth > 8 or not isinstance(node, dict):
        raise ValueError("条件嵌套过深或结构错误")
    if "op" not in node:
        LEAF.validate_python(node)
    elif node["op"] == "not" and set(node) == {"op", "condition"}:
        check_tree(node["condition"], depth + 1)
    elif (
        node["op"] in ("all_of", "any_of")
        and set(node) == {"op", "conditions"}
        and isinstance(node["conditions"], list)
        and 1 <= len(node["conditions"]) <= 32
    ):
        for child in node["conditions"]:
            check_tree(child, depth + 1)
    else:
        raise ValueError("不支持的逻辑条件")


def validate_policy(policy):
    levels = TypeAdapter(list[Level]).validate_python(policy.levels)
    if (
        policy.policy_schema_version != "1.0"
        or [level.code for level in levels] != ["L1", "L2", "L3"]
        or len({level.rule_id for level in levels}) != 3
    ):
        raise ValueError("策略版本、等级或规则编号错误")
    for level in levels:
        check_tree(level.condition)
    Windows.model_validate(policy.window_rules)


def validate_rule(rule):
    bands = TypeAdapter(list[Band]).validate_python(rule.bands)
    TypeAdapter(list[Mark]).validate_python(rule.thresholds)
    if (
        [b.state for b in bands] != STATES
        or bands[0].value is not None
        or any(b.value is None for b in bands[1:])
    ):
        raise ValueError("需要正常档和三个入档边界")
    values = [b.value for b in bands[1:]]
    if sorted(set(values), reverse=rule.direction == "lower_worse") != values:
        raise ValueError("边界须沿风险方向严格递增或递减")


def rulers(payload, rules, version):
    modules = payload["modules"]
    items = modules["signals"]["items"]
    lookup = {
        s["key"]: (dict(value=s["current_value"], **s), f"modules.signals.items.{i}", s["window"])
        for i, s in enumerate(items)
    }
    for k, m in modules["trigger"]["metrics"].items():
        lookup[k] = (
            m,
            f"modules.trigger.metrics.{k}",
            k.split("_")[-1] if k.endswith("d") else "static" if k == "i_src" else "7d",
        )
    out = {}
    for rule in rules:
        k = rule.metric_key
        if k not in lookup:
            continue
        validate_rule(rule)
        metric, path, window = lookup[k]
        val = metric["value"]
        s = 1 if rule.direction == "higher_worse" else -1
        index = sum(s * (val - b["value"]) >= 0 for b in rule.bands[1:])
        nxt = rule.bands[index + 1] if index < 3 else None
        gap = (
            abs(nxt["value"] - val) / max(abs(nxt["value"]), 1e-12)
            if nxt and nxt["value"] != 0
            else None
        )
        out[k] = dict(
            metric_key=k,
            display_name=rule.display_name,
            plain_name=rule.plain_name,
            unit=rule.unit,
            direction=rule.direction,
            current_value=val,
            observed_at=payload["meta"]["evaluation_time"],
            window=window,
            bands=rule.bands,
            thresholds=[dict(t, operator=">=" if s == 1 else "<=") for t in rule.thresholds],
            state=STATES[index],
            state_label=rule.bands[index]["label"],
            trend=metric["trend"],
            history=metric["history"],
            distance=dict(
                to_next_threshold_ratio=gap, next_threshold_label=nxt["label"] if nxt else None
            ),
            plain_meaning=rule.plain_meaning_template.replace("{value}", f"{val:.4g}"),
            evidence=dict(
                snapshot_path=path,
                policy_version=version,
                technical=dict(
                    rule_id=str(rule.pk),
                    rule_version=rule.version,
                    calibration=metric.get("threshold"),
                    background=metric.get("background"),
                    **metric.get("evidence", {}),
                ),
            ),
        )
    return out


def matches(node, states, modules, now, facts):
    op = node.get("op")
    if op == "not":
        return not matches(node["condition"], states, modules, now, facts)
    if op:
        values = [matches(c, states, modules, now, facts) for c in node["conditions"]]
        return (all if op == "all_of" else any)(values)
    kind = node["type"]
    key = node.get("metric_key")
    if kind == "ruler_state_at_least":
        if key not in states:
            raise ValueError(f"缺少标尺 {key}")
        value = states[key]["state"]
        hit = STATES.index(value) >= STATES.index(node["state"])
    elif kind == "trigger_branch_met":
        hit = value = modules["trigger"]["branches"][node["branch_key"]]
    elif kind == "soft_risk_at_least":
        value = modules["trigger"]["soft_risk"][key]
        hit = value >= node["threshold"]
    elif kind == "forecast_probability_within":
        end = now + timedelta(hours=node["horizon_h"])
        value = sum(
            p["probability"] for p in modules["forecast"]["series"] if now < stamp(p["time"]) <= end
        )
        hit = value >= node["threshold"]
    elif kind == "simulation_reach_confirmed":
        sim = modules["simulation"]
        hit = value = sim["target"] == node["target"] and sim["reach_confirmed"]
    else:
        raise ValueError("未知条件")
    facts.append(dict(condition=node, value=value, matched=hit))
    return hit


def warning(payload, policy, states):
    validate_policy(policy)
    m = payload["modules"]
    sim, f = m["simulation"], m["forecast"]
    now = stamp(payload["meta"]["evaluation_time"])
    cfg = Windows.model_validate(policy.window_rules)
    lo, hi = map(stamp, f["conditional_interval"])
    crossing = stamp(f["earliest_crossing"]) if f["earliest_crossing"] else None
    prepare = (
        now
        if m["trigger"]["branches"]["hard"]
        else max(now, min(crossing or lo, lo - timedelta(hours=cfg.preparation_h)))
    )
    ranges = [
        (
            min(now, crossing or now),
            now + timedelta(hours=cfg.validity_h),
            "评估时刻或首次预警至有效期末",
        ),
        (prepare, hi, "结合首次预警与条件时段准备"),
    ]
    arrivals = [
        timedelta(seconds=t["arrival_s"])
        for t in sim["tracks"]
        if t["reached"] and t["arrival_s"] is not None
    ]
    margin = timedelta(minutes=cfg.margin_min)
    ranges.append(
        (
            max(now, lo + min(arrivals) - margin),
            hi + max(arrivals) + margin,
            "条件时段叠加仿真传播时间",
        )
        if arrivals
        else (prepare, hi, "按准备时段")
    )
    windows = []
    highest = 0
    basis = []
    for i, level in enumerate(policy.levels):
        facts = []
        enabled = matches(level["condition"], states, m, now, facts)
        if i == 2:
            enabled = enabled and windows[1]["active"] and sim["reach_confirmed"]
        start, end, reason = ranges[i]
        if i == 2 and not sim["reach_confirmed"]:
            reason = "参考轨未确认可达，需情景确认"
        if enabled:
            highest = i + 1
        actions = sorted(level["actions"], key=lambda a: a["priority"])
        windows.append(
            dict(
                code=level["code"],
                label=level["label"],
                active=enabled,
                start=start.isoformat() if enabled else None,
                end=end.isoformat() if enabled else None,
                basis=reason,
                actions=actions,
                notice="示例内容，待专家审核"
                if level.get("review_status", "draft") == "draft"
                else "",
            )
        )
        basis.append(
            dict(code=level["code"], rule_ids=[level["rule_id"]] if enabled else [], inputs=facts)
        )
    label = windows[highest - 1]["label"] if highest else "正常"
    return dict(
        max_level=highest,
        level=f"L{highest}",
        label=label,
        windows=windows,
        plain_summary=f"历史回放评估为{label}。"
        + ("仿真情景可达口岸。" if sim["reach_confirmed"] else "参考轨未确认到达口岸。"),
        strength="依据有限"
        if f["width_h"] >= 0.8 * len(f["series"])
        or f["effective_members"] < 2
        or m["trigger"]["missing_fraction"] > 0.2
        else "依据较充分",
    ), basis
