"""Reference tracks, georeferenced frames and explicit 60 m reruns."""

import io
import json

import numpy as np
import pandas as pd
from PIL import Image
from rasterio import Affine
from rasterio.transform import array_bounds
from rasterio.warp import calculate_default_transform, reproject, transform

from .solver import simulate_2d

PARAMS = {"mu": [0.05, 0.20], "xi": [100, 500], "E_w": [0.00001, 0.001], "E_s": [0.0001, 0.001]}
HEAVY = {"mu": [0.03, 0.3], "xi": [80, 700], "E_w": [0, 0.0015], "E_s": [0, 0.002]}


def phase(cv):
    return "冰岩碎屑流" if cv > 0.6 else "山洪" if cv < 0.15 else "泥石流"


def rerun(grid, files, params):
    if not params or any(
        k not in HEAVY or not HEAVY[k][0] <= v <= HEAVY[k][1] for k, v in params.items()
    ):
        raise ValueError("超出仿真参数范围")
    df = pd.read_csv(files["q4_params.csv"])
    p = df[df.track == "fluidized"].set_index("param").value.to_dict()
    p.update(e_w_max=0.5, h_min=0.001, h_front=0.5)
    for k, v in params.items():
        if k == "xi":
            p["xi_hi"] = p["xi_lo"] = v
        else:
            p["mu_hi" if k == "mu" else k] = v
    return simulate_2d(
        grid["z"],
        grid["channel"],
        60,
        p,
        grid["distance"],
        float(grid["s_port_m"]),
        int(grid["src_row"]),
        int(grid["src_col"]),
        float(grid["dir_row"]),
        float(grid["dir_col"]),
        out_dt=10,
        snap_times=[30, 60, 120, 180, 300, 660],
    )


def track(key, summary, series):
    timeline = []
    for row in series.to_dict("records"):
        t = {k: row[k] for k in ("time_s", "front_km", "max_depth_m", "cv_mean")}
        mass = [row[k + "_mass_kg"] for k in ("rock", "ice", "water")]
        t.update(phase=phase(t["cv_mean"]), mass_shares=[v / sum(mass) for v in mass])
        timeline.append(t)
    arrival = summary["arrival_s"]
    reached = bool(pd.notna(arrival))
    return dict(
        key=key,
        runout_km=summary["runout_km"],
        final_cv=summary["final_cv"],
        phase=phase(summary["final_cv"]),
        arrival_s=float(arrival) if reached else None,
        reached=reached,
        timeline=timeline,
        mass_residual=summary["mass_resid_rel"],
    )


def layers(grid, frames, tracks, emit):
    src = Affine(*grid["transform"])
    h, w = grid["z"].shape
    dst, width, height = calculate_default_transform(
        "EPSG:32645", "EPSG:4326", w, h, *array_bounds(h, w, src)
    )
    bounds = list(array_bounds(height, width, dst))

    def frame(name, arr, **metadata):
        mapped = np.zeros((height, width), dtype=np.float32)
        reproject(
            arr,
            mapped,
            src_transform=src,
            dst_transform=dst,
            src_crs="EPSG:32645",
            dst_crs="EPSG:4326",
        )
        if name == "hillshade":
            rgba = np.dstack([mapped, mapped, mapped, np.full_like(mapped, 255)])
        else:
            c = np.clip(mapped / 80, 0, 1)
            rgba = np.dstack(
                [40 + 210 * c, 180 - 100 * c, 230 - 180 * c, np.where(mapped >= 0.5, 205, 0)]
            )
        buf = io.BytesIO()
        Image.fromarray(rgba.astype("uint8")).save(buf, "PNG")
        emit("map_frame", name + ".png", buf.getvalue(), bounds, metadata)

    y, x = np.gradient(grid["z"], 60)
    frame(
        "hillshade",
        np.clip(165 * (1 + x - y) / np.sqrt(1 + x * x + y * y), 0, 255),
        layer="terrain",
    )
    for sec, arr in frames.items():
        frame(
            f"depth-{sec}",
            arr,
            time_s=int(sec),
            layer="depth",
            unit="m",
            track="fluidized",
            min_depth=0.5,
        )
    rows, cols, dist = grid["path"].T
    xx = src.c + (cols + 0.5) * src.a + (rows + 0.5) * src.b
    yy = src.f + (cols + 0.5) * src.d + (rows + 0.5) * src.e
    lon, lat = transform("EPSG:32645", "EPSG:4326", xx, yy)
    features = []
    for name, limit in [("channel", dist[-1])] + [
        (t["key"], t["runout_km"] * 1000) for t in tracks
    ]:
        coords = [[a, b] for a, b, s in zip(lon, lat, dist) if s <= limit + 0.001]
        features.append(
            dict(
                type="Feature",
                properties={"key": name, "method": "D8 沿程投影"},
                geometry=dict(type="LineString", coordinates=coords),
            )
        )
    emit(
        "geojson",
        "tracks.geojson",
        json.dumps(dict(type="FeatureCollection", features=features)).encode(),
        bounds,
        {"crs": "EPSG:4326"},
    )


def simulation(files, emit, params=None):
    series = pd.read_csv(files["q4_track_timeseries.csv"])
    tracks = []
    for row in pd.read_csv(files["q4_track_summary.csv"]).to_dict("records"):
        key = row["track"]
        tracks.append(track(key, row, series[series.track == key]))
    with np.load(files["corridor.npz"]) as data:
        grid = dict(data)
    if params:
        result = rerun(grid, files, params)
        tracks[1] = track("fluidized", result["summary"], pd.DataFrame(result["timeseries"]))
        frames = {str(int(s["time_s"])): s["h_m"] for s in result["snaps"]}
    else:
        with np.load(files["frames.npz"]) as data:
            frames = dict(data)
    layers(grid, frames, tracks, emit)
    lhs = pd.read_csv(files["q4_lhs_sensitivity.csv"])
    return dict(
        tracks=tracks,
        target="port",
        target_km=float(grid["s_port_m"]) / 1000,
        reach_confirmed=any(t["reached"] for t in tracks),
        scenario_params=PARAMS,
        overrides=params or {},
        sensitivity=lhs.astype(object).where(lhs.notna(), None).to_dict("records"),
        scope="参考轨与重算采用 60 m 走廊。敏感性表为 120 m 粗网格，仅供情景对照。",
    )
