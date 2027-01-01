"""The water beside a stage, in the game's own water material: rivers, lakes and ponds from the land cover's map.

The terrain models the providers give are filled over water: the ground there lies at the water's surface. That gives the
level, smoothed along a river so that it slopes with it. The ground is put down under it (WateredGround: the bed, which
the terrain mesh, the roadside rules and the scenery then stand on), and the surface is laid at the level as meshes of
SQUARE m, objects without a collider in one of the materials of LOOKS. Sandbanks and islands the terrain shows above the level stay
dry. A car that leaves the road drives on the bed: the game has no water to drive in."""

from __future__ import annotations

import numpy as np
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy.ndimage import binary_dilation, distance_transform_edt, gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

from ..core import manifest
from ..core.raster import Ground
from .ir_objects import template

# [water] look: the game's material, and m of one repeat of its pictures. The river is Saverne's, Unreal's water for a mesh
# without a water body (fixed depth, no swell); the sea is Loutraki's, with waves.
LOOKS = {
    "river": ("/Water/Materials/WaterSurface/Water_FarMesh", 16.0),
    "sea": ("/Game/Environments/GreeceS4Loutraki/TerrainMaterial/MI_LoutrakiOcean", 10.0),
}
TEMPLATE = "acrmg_water_"  # + its number
MAP_MATERIAL = "water"

CELL = 2.0  # m, of the map of where there is water
SQUARE = 256.0  # m, of one mesh
LEVEL_CELL = 16.0  # m, of the map of its level
LEVEL_EVEN = 60.0  # m over which the level is evened out
LEVEL_SHARE = 30  # the percentile of a cell's heights that is the water: boats, reeds and bridges are above
DRY = 0.4  # m above the level: ground that stays, a sandbank or an island
SHORE = 6.0  # m from the shore to the bed's full depth
BANK = (
    0.1,
    6.0,
    0.3,
)  # the ground beside it is above the level by this much per m from the shore, m from it, m at most
LEAST = 400.0  # m² of water in a square: less is a ditch or a garden pond
FAR = 50.0  # m from the shore, more than it is asked for
COARSEST = 32.0  # m, a triangle's side in the middle of the water
NOT_WATER = ("Marais", "Glacier, névé", "Ravine")  # of the map's sorts
LAYERS = ("surface_hydrographique",)  # the land cover providers' layers of water


def water_shapes(area) -> list[dict]:
    """The water's outlines on the land cover's map (GeoJSON geometries in the area's projection)."""
    from ..process.landuse import load_features

    index = manifest.layer_path(area, "landuse")
    if index is None or not index.exists():
        return []
    return [f["geometry"] for f in load_features(index) if f["layer"] in LAYERS and f["type"] not in NOT_WATER]


class Water:
    """Where there is water within `reach` m of the line (cl), `clear` m from it at least where it is on no bridge
    (bridged, per point of cl), and its level."""

    def __init__(
        self, shapes: list[dict], ground: Ground, cl: np.ndarray, bridged: np.ndarray, reach: float, clear: float
    ):
        lo = np.floor((cl[:, :2].min(axis=0) - reach) / SQUARE) * SQUARE
        hi = np.ceil((cl[:, :2].max(axis=0) + reach) / SQUARE) * SQUARE
        self.x0, self.y1 = float(lo[0]), float(hi[1])
        self.shape = tuple(int(round(v / CELL)) for v in (hi - lo)[::-1])
        self.mask = np.zeros(self.shape, dtype=bool)
        self.level = np.zeros((1, 1))
        if not shapes:
            return
        place = from_origin(self.x0, self.y1, CELL, CELL)
        self.mask = rasterize(shapes, out_shape=self.shape, transform=place, dtype="uint8").astype(bool)
        r, c = np.nonzero(self.mask)
        near, k = cKDTree(cl[:, :2]).query(np.column_stack(self._at(r, c)), distance_upper_bound=reach, workers=-1)
        keep = np.isfinite(near)
        keep[keep] &= (near[keep] >= clear) | bridged[k[keep]]
        self.mask[r[~keep], c[~keep]] = False
        self._small_out()
        self._find_level(ground)

    def _at(self, r, c) -> tuple[np.ndarray, np.ndarray]:
        return self.x0 + (np.asarray(c) + 0.5) * CELL, self.y1 - (np.asarray(r) + 0.5) * CELL

    def _small_out(self) -> None:
        from scipy.ndimage import label

        bodies, n = label(self.mask)
        size = np.bincount(bodies.ravel(), minlength=n + 1) * CELL**2
        size[0] = 0
        self.mask = size[bodies] >= LEAST

    def _find_level(self, ground: Ground) -> None:
        k = int(LEVEL_CELL / CELL)
        h, w = self.shape[0] // k, self.shape[1] // k
        r, c = np.nonzero(self.mask)
        if not len(r):
            return
        z = ground.sample(*self._at(r, c))
        ok = np.isfinite(z)
        cell, z = (r[ok] // k) * w + c[ok] // k, z[ok]
        order = np.lexsort((z, cell))
        cell, z = cell[order], z[order]
        at, first, count = np.unique(cell, return_index=True, return_counts=True)
        low = np.zeros(h * w)
        low[at] = z[first + (count * LEVEL_SHARE) // 100]
        weight = np.zeros(h * w)
        weight[at] = count
        low, weight = low.reshape(h, w), weight.reshape(h, w)
        even = LEVEL_EVEN / LEVEL_CELL
        total = gaussian_filter(weight, even)
        with np.errstate(invalid="ignore", divide="ignore"):
            level = gaussian_filter(low * weight, even) / total
        far = total < 1e-6
        if far.any():
            level = level[tuple(distance_transform_edt(far, return_distances=False, return_indices=True))]
        self.level = level

    def level_at(self, x, y) -> np.ndarray:
        rows, cols = (self.y1 - np.asarray(y)) / LEVEL_CELL - 0.5, (np.asarray(x) - self.x0) / LEVEL_CELL - 0.5
        return map_coordinates(self.level, [rows, cols], order=1, mode="nearest")

    def covers(self, x, y, z) -> np.ndarray:
        """Whether there is water there, and the ground (z) is no island's."""
        x, y = np.asarray(x, float), np.asarray(y, float)
        r = ((self.y1 - y) // CELL).astype(int).clip(0, self.shape[0] - 1)
        c = ((x - self.x0) // CELL).astype(int).clip(0, self.shape[1] - 1)
        return self.mask[r, c] & (np.asarray(z, float) - self.level_at(x, y) < DRY)

    @property
    def area_m2(self) -> float:
        return float(self.mask.sum()) * CELL**2


class WateredGround:
    """The ground with the water's bed, depth_m under its level from SHORE m off the shore."""

    def __init__(self, ground: Ground, water: Water, depth_m: float):
        self.ground, self.water = ground, water
        wide = int((SHORE + BANK[1]) / CELL) + 2
        self._off = np.full(water.shape, -FAR, dtype=np.float32)  # m from the shore, < 0 on land
        rows, cols = np.nonzero(water.mask.any(axis=1))[0], np.nonzero(water.mask.any(axis=0))[0]
        if len(rows):
            step = 1024
            for a in range(max(0, rows[0] - wide), min(water.shape[0], rows[-1] + 1 + wide), step):
                for b in range(max(0, cols[0] - wide), min(water.shape[1], cols[-1] + 1 + wide), step):
                    ra, ca = max(0, a - wide), max(0, b - wide)
                    part = water.mask[ra : a + step + wide, ca : b + step + wide]
                    if part.any():
                        off = _shore_distance(part)
                        self._off[a : a + step, b : b + step] = off[a - ra :, b - ca :][:step, :step]
        self.depth = depth_m

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        return self.ground.bounds

    @property
    def res(self) -> float:
        return self.ground.res

    def sample(self, x, y) -> np.ndarray:
        z = np.array(self.ground.sample(x, y), dtype=float)
        x, y = np.broadcast_to(np.asarray(x, float), z.shape), np.broadcast_to(np.asarray(y, float), z.shape)
        rows, cols = (self.water.y1 - y) / CELL - 0.5, (x - self.water.x0) / CELL - 0.5
        off = map_coordinates(self._off, [rows, cols], order=1, mode="constant", cval=-FAR)
        on = off > -BANK[1]
        if on.any():
            level, d = self.water.level_at(x[on], y[on]), off[on]
            t = np.clip(d / SHORE, 0.0, 1.0)
            bed = level - self.depth * t * (2 - t)
            under = z[on] - level < DRY
            bank = np.maximum(z[on], level + np.minimum(-d * BANK[0], BANK[2]))
            z[on] = np.where(d < 0, bank, np.where(under, np.minimum(z[on], bed), z[on]))
        return z


def _shore_distance(mask: np.ndarray) -> np.ndarray:
    """m from the shore, above 0 on water and below it on land, even along a shore the cells make steps of."""
    if mask.all():
        return np.full(mask.shape, FAR)
    d = np.where(mask, distance_transform_edt(mask) - 0.5, 0.5 - distance_transform_edt(~mask)) * CELL
    return gaussian_filter(np.clip(d, -FAR, FAR), 1.5)


def _squares(mask: np.ndarray) -> list[tuple[int, int, int]]:
    """A square map covered by squares as large as they fit, COARSEST at most: (row, column, size) in cells."""
    out, left = [], mask.copy()
    size = int(COARSEST / CELL)
    while size >= 1:
        n = mask.shape[0] // size
        blocks = left.reshape(n, size, n, size)
        for r, c in np.argwhere(blocks.all(axis=(1, 3))):
            out.append((r * size, c * size, size))
            left[r * size : (r + 1) * size, c * size : (c + 1) * size] = False
        size //= 2
    return out


def build_objects(water: Water, origin: tuple[float, float], look: str) -> tuple[dict | None, dict]:
    """The IR `objects` block of the water's surface, and its meshes (ir_objects' frame); (None, {}) without any. It goes
    on under the shore, as far as the ground beside it is raised."""
    material, repeat = LOOKS[look]
    under = binary_dilation(water.mask, iterations=int(BANK[1] / CELL)) if water.mask.any() else water.mask
    k = int(SQUARE / CELL)
    templates, meshes, instances = {}, {}, []
    for r0 in range(0, water.shape[0], k):
        for c0 in range(0, water.shape[1], k):
            part = under[r0 : r0 + k, c0 : c0 + k]
            if not part.any():
                continue
            q = np.array(_squares(part))
            corners = q[:, None, :2] + q[:, 2, None, None] * np.array([(0, 0), (1, 0), (1, 1), (0, 1)])
            grid, tri = np.unique(corners.reshape(-1, 2), axis=0, return_inverse=True)
            tri = tri.reshape(-1, 4)
            x, y = water.x0 + (c0 + grid[:, 1]) * CELL, water.y1 - (r0 + grid[:, 0]) * CELL
            z = water.level_at(x, y)
            at = (water.x0 + (c0 + k / 2) * CELL, float(z.mean()), water.y1 - (r0 + k / 2) * CELL)
            name = f"{TEMPLATE}{len(meshes)}"
            pos = np.column_stack([x - at[0], z - at[1], at[2] - y])
            up = np.tile([0.0, 1.0, 0.0], (len(pos), 1))
            uv = np.column_stack([x - water.x0, water.y1 - y]) / repeat
            meshes[name] = (pos, up, np.vstack([tri[:, [0, 1, 2]], tri[:, [0, 2, 3]]]), MAP_MATERIAL, uv)
            templates[name] = {**template(name, "acr-map-generator water", [], decor=True), "acr_material": material}
            place = [round(at[0] - origin[0], 3), round(at[1], 3), round(origin[1] - at[2], 3)]
            instances.append(
                {
                    "id": name,
                    "template": name,
                    "kind": "basic",
                    "tag": None,
                    "transform": {"position": place, "rotation": [0, 0, 0, 1], "scale": [1.0] * 3, "matrix": None},
                }
            )
    if not meshes:
        return None, {}
    n = sum(len(m[2]) for m in meshes.values())
    return {
        "templates": templates,
        "instances": instances,
        "instances_total": len(instances),
        "instances_in_corridor": len(instances),
        "sources": {"producer": "acr-map-generator water"},
        "render": {"file": "render/objects.glb", "prototypes": len(meshes), "triangles": n},
    }, meshes
