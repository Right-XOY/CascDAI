"""Shared write/read contract. Generate JSON schema with python -m casc_ai.schema."""

from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


Unit = Annotated[float, Field(ge=0, le=1)]


class Point(Strict):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Event(Strict):
    id: str
    name: str
    disaster_type: str
    event_time: str
    location: Point
    gully: Point | None
    chain_stages: list[str]


class Meta(Strict):
    algorithm_version: str
    config_hash: str
    evaluation_time: str
    data_until: str
    generated_at: str
    dataset_ids: list[str]
    is_scenario: bool


class Trend(Strict):
    direction: Literal["up", "down", "flat", "static"]
    period: str
    change_rate: float | None


class Sample(Strict):
    time: str
    value: float


class Signal(Strict):
    key: str
    plain_name: str
    category: str
    window: str
    current_value: float
    unit: str
    rank: int
    consensus: Unit
    background: float
    direction: str
    trend: Trend
    plain_meaning: str
    history: list[Sample]
    evidence: dict


class Signals(Strict):
    items: list[Signal] = Field(min_length=1)
    method: str


class Metric(Strict):
    value: float
    threshold: float
    trend: Trend
    history: list[Sample]


class Trigger(Strict):
    metrics: dict[str, Metric]
    branches: dict[str, bool]
    rain: dict
    static: dict
    soft_risk: dict[str, Unit]
    missing_fraction: Unit


class Probability(Strict):
    time: str
    probability: Unit
    cdf: float = Field(ge=0, le=1.00000001)


class Forecast(Strict):
    conditional_interval: list[str] = Field(min_length=2, max_length=2)
    width_h: int
    series: list[Probability] = Field(min_length=1)
    pi24: Unit
    threshold: Unit
    earliest_crossing: str | None
    lead_lower_bound_h: float | None
    coverage: Unit
    effective_members: float
    warning_fraction: Unit
    envelope_km: list[float] = Field(min_length=2, max_length=2)
    limitations: list[str]


class Frame(Strict):
    time_s: float = Field(ge=0)
    front_km: float = Field(ge=0)
    max_depth_m: float = Field(ge=0)
    cv_mean: Unit
    phase: str
    mass_shares: list[Unit] = Field(min_length=3, max_length=3)


class Sensitivity(Strict):
    sample: int
    mu: float
    xi: float
    E_s: float
    E_w: float
    runout_km: float = Field(ge=0)
    arrival_s: float | None = Field(ge=0)
    final_cv: Unit


class Track(Strict):
    key: str
    runout_km: float
    final_cv: Unit
    phase: str
    arrival_s: float | None = Field(ge=0)
    reached: bool
    timeline: list[Frame] = Field(min_length=1)
    mass_residual: float


class Simulation(Strict):
    tracks: list[Track] = Field(min_length=2)
    target: str
    target_km: float
    reach_confirmed: bool
    scenario_params: dict[str, list[float]]
    overrides: dict[str, float]
    sensitivity: list[Sensitivity] = Field(min_length=1)
    scope: str


class Modules(Strict):
    signals: Signals
    trigger: Trigger
    forecast: Forecast
    simulation: Simulation


class Artifact(Strict):
    kind: str
    name: str
    format: str
    storage_uri: str = Field(pattern=r"^[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)*\.[a-z]+$")
    checksum: str
    size_bytes: int
    metadata: dict
    bounds: list[float] | None


def stamp(value):
    date = datetime.fromisoformat(value)
    if date.tzinfo is None:
        raise ValueError("时间必须带时区")
    return date


class Snapshot(Strict):
    contract_version: Literal["1.0"]
    event: Event
    meta: Meta
    modules: Modules
    artifacts: list[Artifact]
    limitations: list[str]

    @model_validator(mode="after")
    def consistency(self):
        m = self.meta
        t = stamp(m.evaluation_time)
        stamp(self.event.event_time)
        stamp(m.generated_at)
        if stamp(m.data_until) > t:
            raise ValueError("评估不可使用未来观测")
        all_metrics = [*self.modules.signals.items, *self.modules.trigger.metrics.values()]
        if any(
            stamp(p.time) > stamp(m.data_until) for metric in all_metrics for p in metric.history
        ):
            raise ValueError("信号历史超出观测截止时间")
        tr = self.modules.trigger
        if (
            not {"hard", "rain", "melt", "watch_src"} <= tr.branches.keys()
            or not {"q_src", "percentile", "p_gully"} <= tr.soft_risk.keys()
        ):
            raise ValueError("缺少触发判据")
        f = self.modules.forecast
        lo, hi = map(stamp, f.conditional_interval)
        if (
            not t <= lo <= hi <= stamp(f.series[-1].time)
            or abs(sum(p.probability for p in f.series) - 1) > 1e-6
        ):
            raise ValueError("条件区间或概率质量异常")
        cumulative = 0.0
        for i, p in enumerate(f.series, 1):
            cumulative += p.probability
            if stamp(p.time) != t + timedelta(hours=i) or abs(p.cdf - cumulative) > 1e-6:
                raise ValueError("预报时间或累计概率异常")
        if abs(f.pi24 - sum(p.probability for p in f.series[:24])) > 1e-6:
            raise ValueError("24 小时概率与曲线不符")
        if f.earliest_crossing and stamp(f.earliest_crossing) > t:
            raise ValueError("发布历史包含未来时刻")
        sim = self.modules.simulation
        if any(
            len(v) != 2 or v[0] >= v[1] or k not in ("mu", "xi", "E_s", "E_w")
            for k, v in sim.scenario_params.items()
        ):
            raise ValueError("敏感性参数范围无效")
        if any(s.arrival_s is not None and not s.reached for s in sim.tracks):
            raise ValueError("未达情景不应含到达时刻")
        if sim.reach_confirmed != any(s.reached for s in sim.tracks):
            raise ValueError("可达性冲突")
        return self


class Scenario(Strict):
    params: dict[str, float] = Field(min_length=1, max_length=4)


class Preview(Strict):
    snapshot_id: str
    threshold_ids: list[str] = Field(default_factory=list, max_length=100)


class Reading(Strict):
    contract_version: Literal["1.0"]
    snapshot_id: str
    snapshot_version: int
    policy_version: int
    threshold_digest: str
    evaluation_time: str
    data_until: str
    limitations: list[str]
    is_scenario: bool
    notice: str
    plain: dict
    technical: dict


if __name__ == "__main__":
    import json
    from pathlib import Path

    dest = Path(__file__).resolve().parents[2] / "contracts/snapshot.schema.json"
    dest.write_text(
        json.dumps(Snapshot.model_json_schema(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
