"""The water beside a stage, in the game's own water material: rivers, lakes and ponds from the land
cover's map, and the sea (salt lagoons, harbours and estuaries with it) from its shore lines.

The terrain models the providers give are filled over water: the ground there lies at the water's surface. That gives the
level, smoothed along a river so that it slopes with it. The ground is put down under it (WateredGround: the bed, which
the terrain mesh, the roadside rules and the scenery then stand on), and the surface is laid at the level as meshes of
SQUARE m, objects without a collider in one of the materials of LOOKS. The sea is flat: its level is the height most of
the ground there has, as the terrain model shows the water on the day it was flown. Sandbanks and islands the terrain shows above the level stay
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
BLOCK = np.ones((int(LEVEL_CELL / CELL),) * 2, dtype=bool)
COARSEST = 32.0  # m, a triangle's side in the middle of the water
NOT_WATER = ("Marais", "Glacier, névé", "Ravine")  # of the map's sorts
LAYERS = ("surface_hydrographique",)  # the land cover providers' layers of water
SHORE_LINES = ("limite_terre_mer", "Plus hautes eaux")  # the layer and sort of the shore's lines
STEP = 0.1  # m, of the heights the sea's level is looked for among
FLAT = 0.1  # the least share of the ground there that is at its level; less is a beach, and the level SEA_LEVEL
BASIN = 10_000.0  # m², the least piece of the sea with a level of its own (a harbour's basin behind its lock)
SEA_LEVEL = 0.3  # m, about the mean sea level in the country's heights


def water_shapes(area) -> tuple[list[dict], list[dict]]:
    """The water's outlines on the land cover's map and the sea's shore lines, the sea on their left (GeoJSON geometries
    in the area's projection)."""
    from ..process.landuse import load_features

    index = manifest.layer_path(area, "landuse")
    if index is None or not index.exists():
        return [], []
    found = load_features(index)
    return (
        [f["geometry"] for f in found if f["layer"] in LAYERS and f["type"] not in NOT_WATER],
        [f["geometry"] for f in found if (f["layer"], f["type"]) == SHORE_LINES],
    )


def _shore_points(lines: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    """Points every CELL m or less along the shore lines, and the way the sea is from each."""
    at, sea = [np.zeros((0, 2))], [np.zeros((0, 2))]
    for g in lines:
        for part in g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]:
            p = np.array([c[:2] for c in part], float)
            d = np.diff(p, axis=0)
            length = np.hypot(*d.T)
            p, d, length = p[:-1][length > 0.01], d[length > 0.01], length[length > 0.01]
            n = np.ceil(length / CELL).astype(int)
            k = np.repeat(np.arange(len(n)), n)
            t = (np.arange(len(k)) - np.repeat(np.cumsum(n) - n, n) + 0.5) / n[k]
            at.append(p[k] + t[:, None] * d[k])
            sea.append(np.column_stack([-d[:, 1], d[:, 0]])[k] / length[k, None])
    return np.vstack(at), np.vstack(sea)


class Water:
    """Where there is water within `reach` m of the line (cl), `clear` m from it at least where it is on no bridge
    (bridged, per point of cl), and its level."""

    def __init__(
        self,
        shapes: list[dict],
        ground: Ground,
        cl: np.ndarray,
        bridged: np.ndarray,
        reach: float,
        clear: float,
        shore: list[dict] = (),
    ):
        lo = np.floor((cl[:, :2].min(axis=0) - reach) / SQUARE) * SQUARE
        hi = np.ceil((cl[:, :2].max(axis=0) + reach) / SQUARE) * SQUARE
        self.x0, self.y1 = float(lo[0]), float(hi[1])
        self.middle = tuple(float(v) for v in cl[len(cl) // 2, :2])  # of the line
        self.shape = tuple(int(round(v / CELL)) for v in (hi - lo)[::-1])
        self.mask = np.zeros(self.shape, dtype=bool)
        self.sea = np.zeros(self.shape, dtype=bool)  # which of it is the sea
        self.blocks = np.zeros([int(n * CELL / LEVEL_CELL) for n in self.shape], dtype=bool)  # where it was looked for
        self.shore = _shore_points(shore)
        self.sea_level = SEA_LEVEL
        self.level = np.zeros((1, 1))
        if shapes:
            place = from_origin(self.x0, self.y1, CELL, CELL)
            self.mask = rasterize(shapes, out_shape=self.shape, transform=place, dtype="uint8").astype(bool)
        if len(self.shore[0]):
            self._find_sea(cl, reach)
        r, c = np.nonzero(self.mask)
        if not len(r):
            return
        near, k = cKDTree(cl[:, :2]).query(np.column_stack(self._at(r, c)), distance_upper_bound=reach, workers=-1)
        keep = np.isfinite(near)
        beyond = ~keep & self.sea[r, c]  # as far as its blocks go: export/far_sea.py goes on from there
        keep[keep] &= (near[keep] >= clear) | bridged[k[keep]]
        keep |= beyond
        self.mask[r[~keep], c[~keep]] = False
        self._small_out()
        self.sea &= self.mask
        self._find_level(ground)
        self._find_sea_level(ground)

    def _at(self, r, c) -> tuple[np.ndarray, np.ndarray]:
        return self.x0 + (np.asarray(c) + 0.5) * CELL, self.y1 - (np.asarray(r) + 0.5) * CELL

    def _find_sea(self, cl: np.ndarray, reach: float) -> None:
        """The cells on the sea's side of the shore line nearest to them."""
        k = int(LEVEL_CELL / CELL)
        at, sea = self.shore
        h, w = self.blocks.shape
        r, c = (v.ravel() for v in np.mgrid[0:h, 0:w])
        near, _ = cKDTree(cl[:, :2]).query(
            np.column_stack(self._at((r + 0.5) * k - 0.5, (c + 0.5) * k - 0.5)),
            distance_upper_bound=reach + LEVEL_CELL,
            workers=-1,
        )
        r, c = r[np.isfinite(near)], c[np.isfinite(near)]
        self.blocks[r, c] = True
        dr, dc = (v.ravel() for v in np.mgrid[0:k, 0:k])
        r, c = (r[:, None] * k + dr).ravel(), (c[:, None] * k + dc).ravel()
        p = np.column_stack(self._at(r, c))
        _, n = cKDTree(at).query(p, workers=-1)
        on = ((p - at[n]) * sea[n]).sum(axis=1) > 0
        self.sea[r[on], c[on]] = True
        self.mask |= self.sea

    def _find_sea_level(self, ground: Ground) -> None:
        """One level for each piece of the sea, put in the map of levels."""
        from scipy.ndimage import label

        if not self.sea.any():
            return
        bodies, n = label(self.sea)
        r, c = np.nonzero(self.sea)
        body, z = bodies[r, c] - 1, ground.sample(*self._at(r, c))
        whole = self.sea_level = flat_level(z)
        large = np.bincount(body, minlength=n) * CELL**2 >= BASIN
        levels = np.array([flat_level(z[body == i], whole) if large[i] else whole for i in range(n)])
        k = int(LEVEL_CELL / CELL)
        h, w = self.shape[0] // k, self.shape[1] // k
        kind = np.where(self.mask, 0, -1)  # -1 dry, 0 a river or lake, 1... a piece of the sea
        kind[r, c] = body + 1
        wet = kind.reshape(h, k, w, k).max(axis=(1, 3))
        near = distance_transform_edt(wet < 0, return_distances=False, return_indices=True)
        wet = wet[tuple(near)]
        self.level = np.where(wet > 0, levels[np.maximum(wet - 1, 0)], self.level)

    def _small_out(self) -> None:
        from scipy.ndimage import label

        bodies, n = label(self.mask)
        size = np.bincount(bodies.ravel(), minlength=n + 1) * CELL**2
        size[0] = 0
        self.mask = size[bodies] >= LEAST

    def _find_level(self, ground: Ground) -> None:
        k = int(LEVEL_CELL / CELL)
        h, w = self.shape[0] // k, self.shape[1] // k
        r, c = np.nonzero(self.mask & ~self.sea)
        self.level = np.zeros((h, w))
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
        return self.mask[r, c] & _under(np.asarray(z, float), self.level_at(x, y))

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
            under = _under(z[on], level)
            bank = np.maximum(z[on], level + np.minimum(-d * BANK[0], BANK[2]))
            z[on] = np.where(d < 0, bank, np.where(under, np.fmin(z[on], bed), z[on]))
        return z


def _under(z: np.ndarray, level: np.ndarray) -> np.ndarray:
    """Whether the ground is under the water: no island or sandbank; so where the terrain model has nothing."""
    return ~(z - level >= DRY)


def flat_level(z: np.ndarray, other: float = SEA_LEVEL) -> float:
    """The height (m) that most of the ground has, `other` where no height stands out (FLAT)."""
    z = z[np.isfinite(z)]
    if not len(z):
        return other
    step, n = np.unique(np.round(z / STEP), return_counts=True)
    return float(step[n.argmax()] * STEP) if n.max() >= FLAT * len(z) else other


def _shore_distance(mask: np.ndarray) -> np.ndarray:
    """m from the shore, above 0 on water and below it on land, even along a shore the cells make steps of."""
    if mask.all():
        return np.full(mask.shape, FAR)
    d = np.where(mask, distance_transform_edt(mask) - 0.5, 0.5 - distance_transform_edt(~mask)) * CELL
    return gaussian_filter(np.clip(d, -FAR, FAR), 1.5)


def _squares(mask: np.ndarray, size: int) -> list[tuple[int, int, int]]:
    """A square map covered by squares as large as they fit, `size` cells at most: (row, column, size) in cells."""
    out, left = [], mask.copy()
    while size >= 1:
        n = mask.shape[0] // size
        blocks = left.reshape(n, size, n, size)
        for r, c in np.argwhere(blocks.all(axis=(1, 3))):
            out.append((r * size, c * size, size))
            left[r * size : (r + 1) * size, c * size : (c + 1) * size] = False
        size //= 2
    return out


def build_objects(water: Water, origin: tuple[float, float], look: str, far=None) -> tuple[dict | None, dict]:
    """The IR `objects` block of the water's surface, and its meshes (ir_objects' frame); (None, {}) without any. It goes
    on under the shore, as far as the ground beside it is raised. far: far_sea.FarSea, drawn as one more mesh, or None."""
    wide = int(BANK[1] / CELL)
    sea, inland = water.sea, water.mask & ~water.sea
    if sea.any():
        sea = binary_dilation(sea, iterations=wide) & ~inland & np.kron(water.blocks, BLOCK)
    if inland.any():
        inland = binary_dilation(inland, iterations=wide) & ~sea
    parts = {"river": inland, "sea": sea} if look == "auto" else {look: inland | sea}
    k = int(SQUARE / CELL)
    templates, meshes, instances = {}, {}, []

    def add(kind: str, part: np.ndarray, x0: float, y1: float, cell: float, largest: int, level_at, at=None) -> None:
        """The part's surface, its corner at x0, y1; placed at its middle, or at `at`."""
        material, repeat = LOOKS[kind]
        q = np.array(_squares(part, largest))
        corners = q[:, None, :2] + q[:, 2, None, None] * np.array([(0, 0), (1, 0), (1, 1), (0, 1)])
        grid, tri = np.unique(corners.reshape(-1, 2), axis=0, return_inverse=True)
        tri = tri.reshape(-1, 4)
        x, y = x0 + grid[:, 1] * cell, y1 - grid[:, 0] * cell
        z = level_at(x, y)
        e, n = at or (x0 + len(part) * cell / 2, y1 - len(part) * cell / 2)
        h = float(z.mean())
        name = f"{TEMPLATE}{len(meshes)}"
        pos = np.column_stack([x - e, z - h, n - y])
        up = np.tile([0.0, 1.0, 0.0], (len(pos), 1))
        uv = np.column_stack([x - water.x0, water.y1 - y]) / repeat
        meshes[name] = (pos, up, np.vstack([tri[:, [0, 1, 2]], tri[:, [0, 2, 3]]]), MAP_MATERIAL, uv)
        templates[name] = {**template(name, "acr-map-generator water", [], decor=True), "acr_material": material}
        place = [round(e - origin[0], 3), round(h, 3), round(origin[1] - n, 3)]
        instances.append(
            {
                "id": name,
                "template": name,
                "kind": "basic",
                "tag": None,
                "transform": {"position": place, "rotation": [0, 0, 0, 1], "scale": [1.0] * 3, "matrix": None},
            }
        )

    for kind, where in parts.items():
        for r0 in range(0, water.shape[0], k):
            for c0 in range(0, water.shape[1], k):
                part = where[r0 : r0 + k, c0 : c0 + k]
                if part.any():
                    corner = water.x0 + c0 * CELL, water.y1 - r0 * CELL
                    add(kind, part, *corner, CELL, int(COARSEST / CELL), water.level_at)
    if far is not None and far.surface.any():
        # placed by the road: the builder leaves out what is placed outside the level it builds in
        kind = "sea" if look == "auto" else look
        add(kind, far.surface, far.x0, far.y1, LEVEL_CELL, 32, lambda x, y: np.full(len(x), far.level), water.middle)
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
