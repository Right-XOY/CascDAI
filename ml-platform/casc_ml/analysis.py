"""Q1–Q3. Reuse the calibrated terrain model and reconstruct time-varying estimates."""

from datetime import timedelta

import numpy as np
import pandas as pd

from .association import analyze
from .dynamics import _ess, calibrate, ensemble, envelope

SOURCE_LOGISTIC_SCALE = 0.03
WATCH_PDD_MIN = 5  # ℃·d

FEATURES = {
    "Precip": ("累计降水", "mm", "前期降水累积"),
    "Ta_2m": ("近地气温", "℃", "反映近地热量"),
    "Rsd": ("短波辐射", "W/m²", "反映日照供能"),
    "RH_2m": ("相对湿度", "%", "反映空气湿润程度"),
    "WS_10m": ("风速", "m/s", "影响近地层混合"),
    "VWC_0.1m": ("土壤含水量", "m³/m³", "反映地表蓄水"),
    "H": ("感热通量", "W/m²", "反映地表向空气传热"),
    "LE": ("潜热通量", "W/m²", "反映水分蒸发耗热"),
    "Ri_b": ("整体理查森数", "", "反映近地层稳定度"),
}


def instant(t):
    return pd.Timestamp(t).tz_localize("Asia/Shanghai").isoformat()


def trend(values):
    previous, current = values[-2:]
    diff = current - previous
    return dict(
        direction="up" if diff > 0 else "down" if diff < 0 else "flat",
        change_rate=float(diff / abs(previous)) if previous else None,
        period="24h",
    )


def signals(files):
    df = pd.read_csv(files["windows.csv"], index_col=0, parse_dates=True)
    result = analyze(df)
    boot = result["boot"].set_index("feature")
    order = result["top5"].feature.tolist()
    order.extend(f for f in boot.index if f not in order)
    details = result["detail"]
    items = []
    for rank, f in enumerate(order, 1):
        row = result["rank"].set_index("feature").loc[f]
        name, unit, meaning = FEATURES[f]
        days = int(row.k_best)
        col = df[f"{f}/{days}"]
        history = col.tail(14)
        windows = details[details.feature == f].drop(columns=["feature"]).to_dict("records")
        items.append(
            dict(
                key=f.lower() + f"_{days}d",
                plain_name=name,
                category="met",
                window=f"{days}d",
                current_value=float(row.event),
                unit=unit,
                rank=rank,
                consensus=float(boot.loc[f, "f_j"]),
                background=float(col.iloc[:-14].median()),
                direction=row.direction,
                trend=trend(history.to_numpy()),
                plain_meaning=f"{meaning}，近{days}天相对夏季背景{row.direction}。",
                history=[{"time": instant(t), "value": v} for t, v in history.dropna().items()],
                evidence=dict(
                    bh_q=float(row.bh_q), z=float(row.z), q=float(row.q_best), windows=windows
                ),
            )
        )
    return {"items": items, "method": "双侧经验超越、BH 校正、500 次三日分块重采样、冗余控制"}


def summary(path):
    return pd.read_csv(path).set_index("item").value.to_dict()


def membership(x, limit):
    return x**4 / (x**4 + limit**4)


def trigger(files, obs):
    info = summary(files["q2_summary.csv"])
    ev = pd.read_csv(files["q2_event_assessment.csv"]).iloc[0]
    api_series, pdd_series, background, ac, mc, fit, process = calibrate(obs, info)
    api, pdd, i = api_series.iloc[-1], pdd_series.iloc[-1], ev.i_src
    a, b = fit["a_alpha"], fit["b"]
    rain_limit = a * process.duration_h ** (-b) if process is not None else None
    rain = rain_limit is not None and process.peak >= rain_limit
    melt = api >= ac and pdd >= mc
    source = 1 / (1 + np.exp(-(i - ev.ic_src) / SOURCE_LOGISTIC_SCALE))
    q_series = source * membership(pdd_series, mc) * float(info["c_conn_event"])
    q = q_series.iloc[-1]
    bg = q_series[background]
    hist = (
        pd.DataFrame(dict(api30=api_series, pdd7=pdd_series, q_src=q_series))
        .iloc[-121::24]
        .rename_axis("time")
        .reset_index()
    )
    metrics = {}
    for key, value, limit, col in [
        ("api_30d", api, ac, "api30"),
        ("pdd_7d", pdd, mc, "pdd7"),
        ("i_src", i, ev.ic_src, None),
        ("q_src", q, bg.quantile(0.9), "q_src"),
    ]:
        metrics[key] = {
            "value": value,
            "threshold": limit,
            "trend": trend(hist[col].to_numpy())
            if col
            else dict(direction="static", period="static", change_rate=None),
            "history": [dict(time=instant(r.time), value=r[col]) for _, r in hist.iterrows()]
            if col
            else [],
        }
    return dict(
        metrics=metrics,
        branches=dict(
            rain=bool(rain),
            melt=bool(melt),
            hard=bool(ev.g_static and (rain or melt)),
            watch_src=bool(i >= ev.ic_src and pdd >= WATCH_PDD_MIN),
        ),
        rain={
            "a": a,
            "b": b,
            "threshold": rain_limit,
            "peak": None if rain_limit is None else process.peak,
            "n_processes": fit["n_process"],
        },
        static=dict(
            susceptibility=ev.s_gully,
            terrain=bool(ev.g_static),
            supply=ev.m_supply,
            connectivity=float(info["c_conn_event"]),
            same_channel=bool(int(info["same_channel"])),
            potential=bool(int(info["gully_potential"])),
            rf_auc=float(info["gully_auc_rf_block"]),
        ),
        soft_risk={
            "q_src": q,
            "percentile": float((bg < q).mean()),
            "p_gully": float(ev.p_gully_soft),
        },
        missing_fraction=obs.missing.tail(720).mean(),
    )


def forecast(files, trigger, obs):
    info = summary(files["q3_summary.csv"])
    now = obs.index[-1].to_pydatetime()
    theta = float(info["theta_warn"])
    publications = pd.date_range(now - timedelta(hours=120), now, freq="3h")
    crossings = []
    for published in publications:
        weights = membership(
            ensemble(obs.temp, published), trigger["metrics"]["pdd_7d"]["threshold"]
        )
        members = weights / weights.sum(axis=1, keepdims=True)
        pmf = members.mean(axis=0)
        if pmf[:24].sum() >= theta:
            crossings.append(published)
    cdf = pmf.cumsum()
    times = [instant(now + timedelta(hours=h)) for h in range(1, len(pmf) + 1)]
    lo = max(int(cdf.searchsorted(0.025, side="right")) - 1, 0)
    hi = min(int(cdf.searchsorted(0.975)), len(times) - 1)
    event = pd.Timestamp("2026-08-26 10:30")
    return dict(
        conditional_interval=[times[lo], times[hi]],
        width_h=hi - lo,
        series=[dict(time=t, probability=p, cdf=c) for t, p, c in zip(times, pmf, cdf)],
        pi24=float(pmf[:24].sum()),
        threshold=theta,
        earliest_crossing=instant(crossings[0]) if crossings else None,
        lead_lower_bound_h=(event - crossings[0]).total_seconds() / 3600 if crossings else None,
        coverage=float(info["coverage_gt_24h"]),
        effective_members=_ess(members),
        warning_fraction=len(crossings) / len(publications),
        envelope_km=envelope(info, summary(files["q3_geometry_reference.csv"])),
        limitations=[
            "时间分布以窗口内首达为条件，区间过宽，持续预警比例高。",
            "距离双端包络为跨机制外推与历史类比，不能确认到达口岸。",
        ],
    )
