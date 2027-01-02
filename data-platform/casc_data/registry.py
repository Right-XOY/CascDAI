"""Local, allowlisted processed data. All paths are relative to trusted mount points."""

import csv
import hashlib
import io
import os
import tempfile
from pathlib import Path

CASE = "gyirong"
LOCATION = {"lon": 85.53, "lat": 28.29}
PORT = {"lon": 85.37778, "lat": 28.27972}
EVENT_TIME = "2026-08-26T10:30:00+08:00"
STAMP = "2026-08-26T09:00:00+08:00"
FILES = {
    "forcing.npz": "reanalysis",
    "q3_geometry_reference.csv": "dem",
    "windows.csv": "met",
    "trend.csv": "reanalysis",
    "q2_summary.csv": "static",
    "q2_event_assessment.csv": "trigger",
    "q2_softgate_background.csv": "historical",
    "q3_summary.csv": "forecast",
    "q3_event_forecast_pdd.csv": "forecast",
    "q3_event_warning.csv": "forecast",
    "q4_lhs_sensitivity.csv": "sensitivity",
    "q4_params.csv": "simulation",
    "q4_track_summary.csv": "simulation",
    "q4_track_timeseries.csv": "simulation",
    "corridor.npz": "dem",
    "frames.npz": "simulation",
}


def safe(root, uri):
    path = (root / uri).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("路径不在数据目录中")
    return path


def write(root, uri, content):
    path = safe(root, uri)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(content)
    # Nginx workers read only registered artifacts through an internal location.
    if not uri.startswith("inputs/"):
        os.chmod(stream.name, 0o640)
    os.replace(stream.name, path)
    return dict(
        storage_uri=uri,
        checksum=hashlib.sha256(content).hexdigest(),
        size_bytes=len(content),
        format=path.suffix[1:],
    )


def register(source, root, event_id):
    for name, category in FILES.items():
        data = safe(source, CASE + "/" + name).read_bytes()
        if not data:
            raise ValueError(f"{name} 为空")
        qc = {}
        if name.endswith(".csv"):
            head, *rows = csv.reader(io.StringIO(data.decode("utf-8-sig")))
            if not rows or not head or any(len(row) != len(head) for row in rows):
                raise ValueError(f"{name} 行列不完整")
            qc = {
                "rows": len(rows),
                "columns": len(head),
                "missing_fraction": sum(r.count("") for r in rows) / (len(head) * len(rows)),
            }
        else:
            import numpy as np

            with np.load(io.BytesIO(data), allow_pickle=False) as obj:
                if not obj.files or any(not np.isfinite(obj[key]).all() for key in obj.files):
                    raise ValueError(f"{name} 栅格异常")
                qc = {"arrays": obj.files}
        uri = f"inputs/{event_id}/{hashlib.sha256(data).hexdigest()}{Path(name).suffix}"
        yield dict(
            name=name,
            category=category,
            quality_summary=qc,
            crs="EPSG:32645" if name in ("frames.npz", "corridor.npz") else "",
            temporal_start="2021-01-01T00:00:00+08:00"
            if name == "forcing.npz"
            else "2021-06-01T09:00:00+08:00"
            if name in ("windows.csv", "q2_softgate_background.csv")
            else None,
            temporal_end="2025-09-30T09:00:00+08:00"
            if name == "q2_softgate_background.csv"
            else STAMP,
            metadata={
                "case": CASE,
                "basis": "论文离线标定与回放",
                "time_basis": "评估输入截止时间",
            },
            **write(root, uri, data),
        )


def verified_files(root, datasets):
    paths = {}
    for d in datasets:
        path = safe(root, d.storage_uri)
        if hashlib.sha256(path.read_bytes()).hexdigest() != d.checksum:
            raise ValueError(f"{d.name} 校验和不一致")
        paths[d.name] = path
    if set(paths) != set(FILES):
        raise ValueError("分析输入不完整")
    return paths
