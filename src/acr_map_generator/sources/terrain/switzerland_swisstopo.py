"""swisstopo swissALTI3D (Switzerland), the terrain at 0.5 m: a COG per 1 km tile, read only over the window asked for.
Tiles, terms: sources/swisstopo.py.

swisstopo's data ends at the border (and Liechtenstein's): the ground beyond, of a stage near it and of the distance around
one, comes from the worldwide 30 m model. A file with some of that says so in a tag (BEYOND), and the distance's step
credits it (process/vista.py): the distance reaches further than any other terrain of a stage."""

from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np
import rasterio

from ...core import warp
from ...core.area import Area
from ...core.registry import SourceInfo, register
from ..swisstopo import ATTRIBUTION, ENVELOPE, LICENCE, TERRAIN, rasters
from .copernicus_dem import CopernicusDem

WORKERS = 8  # tiles read at once: the distance around a stage takes one or two hundred


class SwitzerlandTerrain:
    beyond = CopernicusDem()
    info = SourceInfo(
        id="ch_swissalti3d",
        kind="terrain",
        title="swisstopo swissALTI3D (Switzerland, 0.5 m)",
        res=0.5,
        coverage="Switzerland",
        licence=LICENCE,
        attribution=ATTRIBUTION,
        url="https://www.swisstopo.admin.ch/en/height-model-swissalti3d",
        country="CH",
        envelope=ENVELOPE,
    )

    def covers(self, area: Area) -> bool:
        return self.info.covers(area)

    def fetch(self, area: Area, out_dir: Path) -> Path:
        out = out_dir / f"{self.info.id}.tif"
        return self.fetch_bbox(area.projected_bbox(), area.resolution, out, area.crs, quiet=False)

    def fetch_bbox(
        self, bbox: tuple[float, float, float, float], res: float, out: Path, crs: str, quiet: bool = True
    ) -> Path:
        urls = rasters(TERRAIN, bbox, res, crs)
        if not quiet:
            print(f"swissALTI3D at {res} m in {crs}: {len(urls)} tiles")
        a = None
        if urls:
            try:
                warp.write_grid(urls, bbox, res, crs, out, workers=WORKERS)
            except RuntimeError as e:
                if not str(e).startswith("no data"):  # tiles of the border, with nothing here
                    raise
            else:
                with rasterio.open(out) as src:
                    a = src.read(1)
                if not (a == warp.NODATA).any():
                    return out
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            fill = self.beyond.fetch_bbox(bbox, res, Path(tmp) / "fill.tif", crs)
            with rasterio.open(fill) as src:
                b = src.read(1)
        empty = np.ones(b.shape, bool) if a is None else a == warp.NODATA
        print(f"  {empty.mean():.0%} of {out.name} is beyond swisstopo's data: the worldwide 30 m terrain there")
        warp._write(out, b if a is None else np.where(empty, b, a), bbox, res, crs)
        with rasterio.open(out, "r+") as dst:
            dst.update_tags(**{warp.BEYOND: self.beyond.info.id})
        return out


register(SwitzerlandTerrain())
