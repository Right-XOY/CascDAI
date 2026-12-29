"""Build a portable, preprocessed case from the competition pipeline and paper results."""

import argparse
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import terrain as t


def prepare_weather(processed, results, dest):
    station = pd.read_csv(
        processed / "q1_hourly_clean.csv",
        usecols=["Timestamp", "Precip(mm)"],
        index_col="Timestamp",
        parse_dates=True,
    )
    era = pd.read_csv(
        processed / "era5/q2_era5_hourly.csv",
        usecols=["time", "Ta_src"],
        index_col="time",
        parse_dates=True,
    )
    index = pd.date_range("2021-01-01", "2026-08-26 09:00", freq="h")
    rain = station["Precip(mm)"].reindex(index).clip(lower=0)
    temp = era["Ta_src"].reindex(index)
    if temp.isna().any():
        raise ValueError("ERA5 未覆盖分析时段")
    np.savez_compressed(
        dest / "forcing.npz",
        precip=rain.fillna(0).to_numpy(),
        missing=rain.isna().to_numpy(),
        temp=temp.to_numpy(),
        start_ns=index[0].value,
    )
    shutil.copyfile(
        results / "q3_space/q3_geometry_reference.csv", dest / "q3_geometry_reference.csv"
    )


def prepare(processed, results, dest):
    dest.mkdir(exist_ok=True, parents=True)
    prepare_weather(processed, results, dest)
    with rasterio.open(processed / "q2_dem_utm30_ext.tif") as src:
        z = src.read(1).astype(float)
        z[z == src.nodata] = np.nan
        z, valid = t._coarsen(z, np.isfinite(z), 2)
        z = np.where(valid, z, np.nanmin(z))
        filled = t.priority_flood_eps(z, valid)
        tr = src.transform * t.Affine.scale(2)
        grid = t.load_2d_grid(
            (
                z,
                valid,
                filled,
                t.d8_accum(filled, valid, np.ones_like(z)),
                t.d8_flowdir(filled, valid),
                {"transform": tr},
            ),
            dict(lon=85.53, lat=28.29, gully_lon=85.37778, gully_lat=28.27972),
        )
    assert abs(grid["s_port_m"] - 22884.978) < 0.01
    np.savez_compressed(dest / "corridor.npz", **grid)
    frames = {}
    for sec in (30, 60, 120, 180, 300, 660):
        with rasterio.open(results / f"q4_sim/q4_fluidized_snap_{sec}s_maxdepth.tif") as f:
            assert np.allclose(grid["transform"], list(f.transform)[:6])
            frames[str(sec)] = f.read(1)
    np.savez_compressed(dest / "frames.npz", **frames)
    features = "Precip Ta_2m Rsd RH_2m WS_10m VWC_0.1m H LE Ri_b".split()
    df = pd.read_csv(
        processed / "q1_features.csv",
        parse_dates=["Timestamp"],
        index_col="Timestamp",
        usecols=["Timestamp", *features],
    )
    idx = df.index
    mask = (idx.year < 2026) & (idx.month >= 6) & (idx.month <= 9) & (idx.hour == 9)
    bg = idx[mask]
    recent = pd.date_range(end="2026-08-26 09:00", periods=14, freq="D")
    series = {}
    for col in features:
        for k in (1, 3, 7, 15, 30):
            r = df[col].rolling(k * 24, min_periods=int(np.ceil(0.8 * k * 24)))
            series[f"{col}/{k}"] = (r.sum() if col == "Precip" else r.mean()).reindex(
                bg.append(recent)
            )
    pd.DataFrame(series).to_csv(dest / "windows.csv", index_label="time")
    for filename in (
        "q2_summary",
        "q2_dynamic/q2_event_assessment",
        "q2_dynamic/q2_softgate_background",
        "q3_summary",
        "q3_time/q3_event_forecast_pdd",
        "q3_time/q3_event_warning",
        "q4_sim/q4_track_timeseries",
        "q4_sim/q4_track_summary",
        "q4_sim/q4_lhs_sensitivity",
        "q4_sim/q4_params",
    ):
        shutil.copyfile(results / (filename + ".csv"), dest / (Path(filename).name + ".csv"))
    observed = pd.read_csv(results / "q3_time/q3_trajectory_observed.csv", index_col="time")
    observed.loc[:"2026-08-26 09:00:00", ["pdd7", "api30", "q_src"]].to_csv(dest / "trend.csv")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("pipeline", type=Path)
    p.add_argument("paper", type=Path)
    args = p.parse_args()
    prepare(
        args.pipeline / "data/processed",
        args.paper / "results",
        Path(__file__).resolve().parents[2] / "data-platform/gyirong",
    )
