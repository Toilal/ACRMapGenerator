"""Where the stage's line is on, or under, a bridge or a tunnel of the map (OpenStreetMap): the sign that a long straight
line across a dip, or one that goes under the terrain, is right (process/centreline.py). Its height is never the map's."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..core import manifest
from ..core.area import Area
from ..core.curve import resample

NEAR = 10.0  # m from the line, which may be drawn beside the map's road


def along(path: Path | None, xy: np.ndarray) -> np.ndarray:
    """For each point of the line, whether a bridge or a tunnel of the file is within NEAR."""
    from scipy.spatial import cKDTree

    features = json.loads(path.read_text(encoding="utf-8"))["features"] if path else []
    lines = [np.array(f["geometry"]["coordinates"], dtype=float)[:, :2] for f in features]
    points = [resample(line, 1.0)[1] for line in lines if np.ptp(line, axis=0).any()]
    if not points:
        return np.zeros(len(xy), dtype=bool)
    return cKDTree(np.vstack(points)).query(xy, distance_upper_bound=NEAR)[0] <= NEAR


def fetch_structures(area: Area) -> Path:
    from ..core import registry

    p = registry.select("roads", area)
    out = p.fetch_structures(area, area.kind_dir("structures"))
    manifest.record(area, p, out, kind="structures")
    return out
