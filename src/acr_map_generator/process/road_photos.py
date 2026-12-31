"""The aerial photos the painted lines are read in (process/road_paint.py): the source's own RES m per pixel, along the
route and its side roads, where a source that sharp covers the stage.

The ground's imagery (process/imagery.py) is 25 cm per pixel and hundreds of metres wide; a painted line is 10 to 15 cm
across, less than one pixel of the photo itself, and shows only at that size. Tiles are kept as JPEG under
<stage>/build/road_photos/<provider>/, index.json lists them. A server that fails stops nothing: what is there is used, and
the next build asks again.
"""

from __future__ import annotations

import io
import json
import math
from collections import OrderedDict
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

from ..core import manifest, registry
from ..core.stage import Stage
from .imagery import Tier, squares_near

RES = 0.2  # m per pixel asked for: what the search's thresholds are set on
MAX_RES = 0.25  # m per pixel of the source: lines do not show in a coarser one
ROUTE_BAND = 40.0  # m either side of the route
SIDE_BAND = 12.0  # m either side of a side road
TIER = Tier("road", RES, 1024, 4, ROUTE_BAND)
HELD = 24  # decoded tiles kept in memory


def source(stage: Stage):
    """The imagery provider of the stage when its photos are sharp enough, else None."""
    try:
        provider = registry.select("imagery", stage.area)
    except LookupError:
        return None
    return provider if 0 < provider.info.res <= MAX_RES else None


def wanted(stage: Stage) -> bool:
    """Whether the stage's painted lines are read in photos ([road_lines] from_photos, a source sharp enough)."""
    lines = stage.config.road_lines
    return lines.enabled and lines.from_photos and source(stage) is not None


def fetch(stage: Stage) -> Path:
    from .junctions import _guide, side_road_lines

    area, provider = stage.area, source(stage)
    out = area.kind_dir("road_photos") / provider.info.id
    out.mkdir(parents=True, exist_ok=True)
    squares = squares_near(_guide(area)[:, :2], TIER, ROUTE_BAND)
    for line in side_road_lines(stage):
        squares |= squares_near(line, TIER, SIDE_BAND)
    todo = [k for k in sorted(squares) if not (out / TIER.file(*k)).exists()]
    print(f"  road photos: {len(squares)} tiles ({len(todo)} to download) from {provider.info.id}")
    failed = None
    for n, (i, j) in enumerate(todo, 1):
        name = TIER.file(i, j)
        part = out / (name + ".part")
        try:
            part.write_bytes(provider.fetch_jpeg(TIER.bounds(i, j), TIER.px, area.crs))
        except Exception as e:  # noqa: BLE001 - whatever the server's failure, the build goes on
            failed = str(e)
            print(
                f"  road photos: WARNING: {provider.info.id} failed ({e}); the lines are read in the tiles that are there"
            )
            break
        part.replace(out / name)
        if n % 20 == 0 or n == len(todo):
            print(f"    {n}/{len(todo)}")
    tiles = [[i, j] for i, j in sorted(squares) if (out / TIER.file(i, j)).exists()]
    index = out / "index.json"
    index.write_text(json.dumps({"crs": area.crs, "tiles": tiles, "failed": failed}), encoding="utf-8")
    manifest.record(area, provider, index, kind="road_photos")
    return index


def complete(stage: Stage) -> Path | None:
    """The index when every tile is there; None: the step is to run (again)."""
    index = manifest.layer_path(stage.area, "road_photos")
    if index is None or not index.exists():
        return index
    return index if not json.loads(index.read_text(encoding="utf-8")).get("failed") else None


class Photos:
    """The tiles as one picture, read at any point (E, N); NaN where there is none."""

    def __init__(self, folder: Path, tiles) -> None:
        self._files = {(i, j): folder / TIER.file(i, j) for i, j in tiles}
        self._held: OrderedDict = OrderedDict()

    @classmethod
    def of(cls, stage: Stage) -> Photos | None:
        index = manifest.layer_path(stage.area, "road_photos")
        if index is None or not index.exists():
            return None
        tiles = json.loads(index.read_text(encoding="utf-8"))["tiles"]
        return cls(index.parent, tiles) if tiles else None

    def _tile(self, key) -> np.ndarray | None:
        got = self._held.get(key)
        if got is None:
            file = self._files.get(key)
            if file is None:
                return None
            got = np.asarray(Image.open(io.BytesIO(file.read_bytes())).convert("RGB"))
            self._held[key] = got
            while len(self._held) > HELD:
                self._held.popitem(last=False)
        return got

    def rgb(self, p: np.ndarray) -> np.ndarray:
        """(..., 3) at the points p (..., 2), bilinear."""
        p = np.asarray(p, float)
        out = np.full((*p.shape[:-1], 3), np.nan, np.float32)
        square = np.floor(p / TIER.step).astype(np.int64)
        lo, hi = square.reshape(-1, 2).min(0), square.reshape(-1, 2).max(0)
        for i in range(lo[0], hi[0] + 1):
            for j in range(lo[1], hi[1] + 1):
                here = (square[..., 0] == i) & (square[..., 1] == j)
                if not here.any() or (tile := self._tile((i, j))) is None:
                    continue
                x0, _, _, y1 = TIER.bounds(i, j)
                q = p[here]
                at = [(y1 - q[:, 1]) / RES - 0.5, (q[:, 0] - x0) / RES - 0.5]
                out[here] = np.stack(
                    [map_coordinates(tile[..., b], at, np.float32, order=1, mode="nearest") for b in range(3)], axis=1
                )
        return out

    def white(self, p: np.ndarray) -> np.ndarray:
        """The darkest of the three bands: high only on what is white."""
        return self.rgb(p).min(axis=-1)

    def grid(self, middle: np.ndarray, reach: float) -> tuple[np.ndarray, np.ndarray]:
        """(points (n, n, 2), white (n, n)) on the photo's own pixels within `reach` m of `middle`, north up."""
        n = math.ceil(reach / RES)
        c = (np.floor(np.asarray(middle) / RES) + 0.5) * RES
        r = np.arange(-n, n) * RES
        p = c + np.stack(np.broadcast_arrays(r[None, :], -r[:, None]), axis=-1)
        return p, self.white(p)
