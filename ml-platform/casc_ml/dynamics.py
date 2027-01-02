"""MathorCup Q2/Q3 kernels, operating on already aligned hourly station and ERA5 data."""

from datetime import timedelta

import numpy as np
import pandas as pd
from scipy.signal import lfilter

BASE_SEED = 42
ISSUE_TIME_SEED_MULTIPLIER = 1_000_003
ENVELOPE_SEED_OFFSET = 3001


def rain_processes(r):

    wet = r >= 0.1
    idx = r.index[wet]
    if len(idx) == 0:
        return pd.DataFrame(columns=["start", "end", "duration_h", "total_mm", "peak"])
    gap = np.diff(idx.asi8) / 3.6e12
    ids = np.cumsum(np.r_[0, gap > 6])
    pk = r
    rows = []
    for g in np.unique(ids):
        seg = r.loc[idx[ids == g][0] : idx[ids == g][-1]]
        dur = (seg.index[-1] - seg.index[0]).total_seconds() / 3600.0 + 1.0
        total = float(seg.sum())
        if dur >= 1 and total >= 5.0:
            rows.append(
                {
                    "start": seg.index[0],
                    "end": seg.index[-1],
                    "duration_h": dur,
                    "total_mm": total,
                    "peak": float(pk.loc[seg.index].max()),
                }
            )
    return pd.DataFrame(rows)


def id_fit(proc, alpha_r):
    d = proc[proc["duration_h"] >= 1].copy()
    x = np.log10(d["duration_h"].to_numpy())
    y = np.log10(np.clip(d["peak"].to_numpy(), 1e-3, None))
    slope, intercept = np.polyfit(x, y, 1)
    b_raw, b, c, truncated = -float(slope), -float(slope), float(intercept), False
    if b <= 0:
        keep = d["peak"] >= np.quantile(d["peak"], 0.25)
        x, y = x[keep], y[keep]
        slope, intercept = np.polyfit(x, y, 1)
        b, c, truncated = -float(slope), float(intercept), True
        if b <= 0:
            b = 0.05
    resid = y - (c - b * x)
    a_alpha = float(10 ** (c + np.quantile(resid, 1 - alpha_r)))
    return {
        "b_raw": b_raw,
        "b": b,
        "a": float(10**c),
        "a_alpha": a_alpha,
        "alpha_r": alpha_r,
        "n_process": int(len(d)),
        "truncated": truncated,
        "duration_range": (float(d["duration_h"].min()), float(d["duration_h"].max())),
    }


def joint_melt_threshold(api_bg, pdd_bg, target=0.05, tol=1e-4):
    lo, hi = 0.0, 1.0
    while hi - lo >= tol:
        beta = (lo + hi) / 2.0
        a_c = float(np.nanquantile(api_bg, 1.0 - beta))
        m_c = float(np.nanquantile(pdd_bg, 1.0 - beta))
        r = float(np.mean((api_bg >= a_c) & (pdd_bg >= m_c)))
        if r <= target:
            lo = beta
        else:
            hi = beta
    beta = (lo + hi) / 2.0
    a_c = float(np.nanquantile(api_bg, 1.0 - beta))
    m_c = float(np.nanquantile(pdd_bg, 1.0 - beta))
    r = float(np.mean((api_bg >= a_c) & (pdd_bg >= m_c)))
    return a_c, m_c, beta, r


def _ess(pmf_matrix):
    x = np.asarray(pmf_matrix, dtype=float)
    n = len(x)
    if n < 2:
        return float(n)
    c = np.corrcoef(x)
    rho = (np.nansum(c) - n) / (n * (n - 1))
    rho = float(np.clip(rho, 0.0, 1.0))
    return float(n / (1.0 + (n - 1.0) * rho))


def _donor_starts(t_pub, donor_years, half_window_d):
    out = []
    for y in donor_years:
        for off in range(-int(half_window_d), int(half_window_d) + 1):
            try:
                d = t_pub.to_pydatetime() + timedelta(days=off)
                s = pd.Timestamp(year=int(y), month=d.month, day=d.day, hour=t_pub.hour)
            except ValueError:
                continue
            out.append(s)
    return pd.DatetimeIndex(sorted(set(out)))


def _member_pdd(pre, fut):
    series = np.concatenate([np.broadcast_to(pre, (len(fut), len(pre))), fut], axis=1)
    x = np.clip(series, 0.0, None)
    cum = np.concatenate([np.zeros((len(x), 1)), np.cumsum(x, axis=1)], axis=1)
    n, h = pre.shape[0], fut.shape[1]
    return (cum[:, n + 1 : n + 1 + h] - cum[:, 1 : 1 + h]) / 24.0


def _pub_rng(t):
    return np.random.default_rng(
        (BASE_SEED * ISSUE_TIME_SEED_MULTIPLIER + int(pd.Timestamp(t).value)) % (2**63 - 1)
    )


def observations(path):
    with np.load(path, allow_pickle=False) as a:
        index = pd.date_range(pd.Timestamp(int(a["start_ns"])), periods=len(a["temp"]), freq="h")
        return pd.DataFrame(
            {"rain": a["precip"], "missing": a["missing"], "temp": a["temp"]}, index=index
        )


def calibrate(df, info):
    # Follow the competition's two height conventions: Q2 adjusts temperature to
    # the source pixel, while Q3 donor forecasts use the downloaded series.
    temp = df.temp - 6.5 * (float(info["z_src_event"]) - float(info["z_src_download"])) / 1000
    pdd = temp.clip(lower=0).rolling(168).sum() / 24
    weights = (0.9 ** (1 / 24)) ** np.arange(720)
    api = pd.Series(lfilter(weights, [1.0], df.rain), index=df.index)
    idx = df.index
    bg = (idx.year < 2026) & (idx.month >= 6) & (idx.month <= 9) & (idx.hour == 9)
    api_c, pdd_c, _, _ = joint_melt_threshold(api[bg].to_numpy(), pdd[bg].to_numpy())
    proc = rain_processes(df.rain)
    summer = proc[(proc.start.dt.year < 2026) & proc.start.dt.month.between(6, 9)]
    active_days = set(summer.start.dt.normalize()) | set(summer.end.dt.normalize())
    fit = id_fit(summer, min(0.05 * bg.sum() / max(1, len(active_days)), 0.5))
    active = proc[proc.end == idx[-1]]
    rain = active.iloc[-1] if len(active) else None
    return api, pdd, bg, api_c, pdd_c, fit, rain


def ensemble(temp, published):
    starts = _donor_starts(published, range(2021, 2026), 15)
    pos = temp.index.get_indexer(starts)
    if (pos < 0).any():
        raise ValueError("历史供体序列不完整")
    future = temp.to_numpy()[pos[:, None] + np.arange(1, 121)]
    pre = temp.loc[:published].tail(168).to_numpy()
    pdd = _member_pdd(pre, future)
    selected = _pub_rng(published).choice(len(pdd), size=30, replace=False)
    return pdd[selected]


def envelope(info, geo):
    """Q3 lower analogue and Monte Carlo upper bound, in along-path kilometres."""
    rng = np.random.default_rng(BASE_SEED + ENVELOPE_SEED_OFFSET)
    n = int(float(info["n_mc"]))
    source = float(geo["z_src_m"])
    port = float(geo["z_port_m"])
    z = rng.normal(source, float(info["rick_z_sigma_m"]), n)
    volume = np.exp(rng.normal(np.log(float(info["rick_volume_m3"])), 0.25, n))
    eps = np.exp(rng.normal(0.0, float(info["rick_eps_sigma"]), n))
    distance = 1.9 * volume**0.16 * np.maximum(z - port, 0.0) ** 0.83 * eps / 1000
    return [
        (source - port) / float(info["hist_slope_p95"]) / 1000,
        float(np.quantile(distance, 0.975)),
    ]
