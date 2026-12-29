import hashlib
from copy import deepcopy

from .rules import STATES, rulers, warning
from .schema import Reading, Snapshot


def rule_digest(rules):
    return hashlib.sha256(
        "|".join(sorted(f"{r.metric_key}:{r.version}:{r.pk}" for r in rules)).encode()
    ).hexdigest()


def scenario(modules, params):
    sim = modules["simulation"]
    ranges = sim["scenario_params"]
    if not params or any(
        k not in ranges or not ranges[k][0] <= v <= ranges[k][1] for k, v in params.items()
    ):
        raise ValueError("超出快速试算范围，请由专家提交重仿真")

    def distance(row):
        return sum(((row[k] - v) / (ranges[k][1] - ranges[k][0])) ** 2 for k, v in params.items())

    row = min(sim["sensitivity"], key=distance)
    # The LHS uses a coarser corridor. Its own arrival flag is authoritative.
    reached = row["arrival_s"] is not None
    sim.update(reach_confirmed=reached, tracks=[dict(row, reached=reached)])
    return dict(
        row,
        reached=reached,
        params=params,
        method="120 m 敏感性样本按指定参数归一化最近邻查表",
        phase="冰岩碎屑流"
        if row["final_cv"] > 0.6
        else "山洪"
        if row["final_cv"] < 0.15
        else "泥石流",
    )


def read(snapshot, policy, rules, kind, params=None, metric_key=None):
    p = snapshot.payload
    Snapshot.model_validate(p)
    states = rulers(p, rules, policy.version)
    result, basis = warning(p, policy, states)
    m = p["modules"]
    meta = p["meta"]
    is_scenario = meta["is_scenario"] or kind == "scenarios"
    common = dict(
        snapshot_id=str(snapshot.pk),
        snapshot_version=snapshot.version,
        contract_version=p["contract_version"],
        policy_version=policy.version,
        threshold_digest=rule_digest(rules),
        evaluation_time=meta["evaluation_time"],
        data_until=meta["data_until"],
        limitations=p["limitations"],
        is_scenario=is_scenario,
        notice="情景推演不等于预报，历史回放。" if is_scenario else "历史回放，数据可能已过期。",
    )
    sim = m["simulation"]
    technical = dict(policy_id=str(policy.pk))
    ranked = sorted(
        states.values(),
        key=lambda r: (
            -(r["trend"]["direction"] == "up" and r["state"] != "normal"),
            -STATES.index(r["state"]),
            r["metric_key"],
        ),
    )
    cards = [{k: v for k, v in r.items() if k not in ("evidence", "history")} for r in ranked]
    if kind == "scenarios":
        altered = deepcopy(p)
        estimate = scenario(altered["modules"], params)
        plain, basis = warning(altered, policy, states)
        plain.update(previous_level=result["level"], estimate=estimate)
        technical.update(rules=basis, scope=sim["scope"])
    elif kind == "warning":
        plain = result
        technical.update(
            schema_version="1.0",
            rules=basis,
            forecast=m["forecast"],
            trigger=m["trigger"],
            rulers=states,
            reach_confirmed=sim["reach_confirmed"],
        )
    elif kind in ("rulers", "signals"):
        plain = dict(items=[r for r in cards if not metric_key or r["metric_key"] == metric_key])
        technical.update(
            rulers={k: v for k, v in states.items() if not metric_key or k == metric_key}
        )
        if kind == "signals":
            technical.update(signals=m["signals"], trigger=m["trigger"])
    elif kind == "simulation":
        plain = dict(
            target_km=sim["target_km"],
            tracks=sim["tracks"],
            scenario_params=sim["scenario_params"],
            artifacts=p["artifacts"],
        )
        technical.update(simulation=sim)
    elif kind == "overview":
        plain = dict(
            **result,
            event=p["event"],
            signals=cards[:5],
            artifacts=p["artifacts"],
            phases=[t["phase"] for t in sim["tracks"]],
            envelope_km=m["forecast"]["envelope_km"],
        )
        technical.update(rules=basis, reach_confirmed=sim["reach_confirmed"])
    else:
        raise ValueError("未知读模型")
    return Reading(**common, plain=plain, technical=technical).model_dump()
