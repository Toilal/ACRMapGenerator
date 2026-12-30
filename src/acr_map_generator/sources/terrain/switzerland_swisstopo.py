"""swisstopo swissALTI3D (Switzerland), the terrain at 0.5 m: a COG per 1 km tile, read only over the window asked for.
Tiles, terms: sources/swisstopo.py."""

from __future__ import annotations

from pathlib import Path

from ...core import warp
from ...core.area import Area
from ...core.registry import SourceInfo, register
from ..swisstopo import ATTRIBUTION, ENVELOPE, LICENCE, TERRAIN, rasters

WORKERS = 8  # tiles read at once: the distance around a stage takes one or two hundred


class SwitzerlandTerrain:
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
        if not urls:
            raise RuntimeError(f"no swissALTI3D tile over {bbox} ({crs}): outside Switzerland?")
        if not quiet:
            print(f"swissALTI3D at {res} m in {crs}: {len(urls)} tiles")
        return warp.write_grid(urls, bbox, res, crs, out, workers=WORKERS)


register(SwitzerlandTerrain())
