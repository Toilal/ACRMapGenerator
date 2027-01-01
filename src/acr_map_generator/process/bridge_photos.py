"""What the railings of the road's bridges look like, read in the street photos taken on them: their style, the height of
the low wall under them, their colour (process/railing_photos.py). Where they stand and how high they are is the point
cloud's (process/bridge_guards.py): a side it gives no guard for is not looked at.

Photos are kept under <stage>/build/bridge_photos/<provider>/. A server that fails stops nothing: the bridges it gave no
photos of go by the point cloud alone, and the next Fetch asks again. Of the photos only what is measured goes into
a stage."""

from __future__ import annotations

import io
import json
import math
import re
from dataclasses import asdict
from pathlib import Path

import numpy as np

from ..core import manifest, registry
from ..core.curve import left_normals
from ..core.files import write_atomic
from ..core.registry import StreetPhoto
from ..core.stage import Stage
from ..job import check_cancelled
from . import railing_photos
from .bridge_guards import Guard, line_print, measured_guards

MOST = 12  # photos read per bridge
DRIVES = 5  # of that many drives, the newest
INSIDE_M = 4.0  # m from the bridge's ends
ON_ROAD_M = 9.0  # m from the middle of the road
ALONG_DEG = 25.0  # a heading along the road, either way
AWAY = (1.0, 12.0)  # m from the camera to a railing that can be read
GIVE_UP = 3  # photos failed in a row: the server is down
LAYER = "bridge_photos"
METAL_GREY, LIKE_IT = (178, 176, 173), 10.0  # the railings' own metal (export/railings.METAL), and how near in Lab
DARK_STONE = 48.0  # L: a parapet darker than that is of dark stone (half-way between the two pictures: 61 and 41)


def source(area):
    try:
        return registry.select("streetphoto", area)
    except LookupError:
        return None


class _Road:
    """The centre line, to place photos along it."""

    def __init__(self, area, cl: np.ndarray, s: np.ndarray) -> None:
        from pyproj import Transformer

        self.s = np.arange(s[0], s[-1], 0.25)
        self.xy = np.column_stack([np.interp(self.s, s, cl[:, k]) for k in (0, 1)])
        self.left = left_normals(self.xy)
        self._in = Transformer.from_crs("EPSG:4326", area.crs, always_xy=True)
        self._out = Transformer.from_crs(area.crs, "EPSG:4326", always_xy=True)

    def _lonlat(self, m) -> np.ndarray:
        x, y = (np.interp(m, self.s, self.xy[:, k]) for k in (0, 1))
        return np.column_stack(self._out.transform(x, y))

    def box(self, a: float, b: float) -> tuple[float, float, float, float]:
        p = self._lonlat(np.linspace(a, b, max(2, int((b - a) / 5))))
        half = ON_ROAD_M / 111_320
        wide = half / math.cos(math.radians(p[0, 1]))
        return (*(p.min(0) - [wide, half]).tolist(), *(p.max(0) + [wide, half]).tolist())

    def place(self, photo: StreetPhoto) -> tuple[float, float, float]:
        """(metres along the road, metres to the left of its middle, degrees from the photo's heading to the road's)."""
        p = np.array(self._in.transform(photo.lon, photo.lat))
        k = int(((self.xy - p) ** 2).sum(axis=1).argmin())
        m = float(self.s[k])
        return m, float((p - self.xy[k]) @ self.left[k]), self._heading(m) - photo.heading

    def _heading(self, m: float) -> float:
        """Degrees from north, clockwise, the road goes there."""
        (lon0, lat0), (lon1, lat1) = self._lonlat(np.array([m - 3.0, m + 3.0]))
        return math.degrees(math.atan2((lon1 - lon0) * math.cos(math.radians(lat0)), lat1 - lat0))


def choose(photos: list[tuple], a: float, b: float) -> list[tuple]:
    """Of the photos (each followed by its place, _Road.place) those to read on the bridge from a to b: some of each of the
    newest drives over it. One that only crosses it, above or below, is no drive over it: a photo alone counts when it
    was taken heading along the road."""
    drives: dict[str, list] = {}
    for p in photos:
        if a + INSIDE_M <= p[1] <= b - INSIDE_M and abs(p[2]) <= ON_ROAD_M:
            drives.setdefault(p[0].drive, []).append(p)
    over = []
    for d in drives.values():
        d.sort(key=lambda p: p[1])
        if len(d) > 1:
            over_it = d[-1][1] - d[0][1] > 1.5 * np.ptp([p[2] for p in d])
        else:
            over_it = abs((d[0][3] + 90) % 180 - 90) < ALONG_DEG
        if over_it:
            over.append(d)
    over.sort(key=lambda d: d[0][0].taken, reverse=True)
    each = max(2, math.ceil(MOST / max(1, len(over[:DRIVES]))))
    out = []
    for d in over[:DRIVES]:
        out += [d[int(k)] for k in np.unique(np.linspace(0, len(d) - 1, min(each, len(d))).round())]
    return out[:MOST]


def _read(shots, guards: dict[str, Guard]) -> dict[str, railing_photos.Look]:
    """shots: [(photo, *its place, picture)] of one bridge; guards: what stands at its sides."""
    drives: dict[str, list[dict]] = {}
    for photo, _, left, turn, picture in shots:
        seen = {}
        for side, g in guards.items():
            away = g.out_m + (-left if side == "left" else left)
            if AWAY[0] < away < AWAY[1]:
                plane = railing_photos.upright(picture, turn, -1 if side == "left" else 1)
                seen[side] = railing_photos.look_for(plane, away, g.height_m + g.stands_m)
        if seen:
            drives.setdefault(photo.drive, []).append(seen)
        check_cancelled()
    for d in drives.values():
        railing_photos.settle(d)
    readings = {k: [x[k] for d in drives.values() for x in d if k in x and x[k].found] for k in guards}
    return railing_photos.looks(readings, {k: g.wall for k, g in guards.items()})


def _bridges(measured: dict[str, list[Guard]]) -> list[tuple[float, float, dict[str, Guard]]]:
    """(from, to, guard per side) of each bridge: where it has both its guards, when they are not equally long."""
    out = []
    for side, found in measured.items():
        for g in found:
            for i, (a, b, guards) in enumerate(out):
                if side not in guards and min(b, g.to_m) > max(a, g.from_m):
                    out[i] = (max(a, g.from_m), min(b, g.to_m), {**guards, side: g})
                    break
            else:
                out.append((g.from_m, g.to_m, {side: g}))
    return sorted(out, key=lambda x: x[:2])


def build_bridge_photos(stage: Stage) -> Path:
    from .centreline import centreline_inputs

    area, provider = stage.area, source(stage.area)
    out = area.kind_dir(LAYER) / provider.info.id
    out.mkdir(parents=True, exist_ok=True)
    c = centreline_inputs(stage)
    if c is None:
        raise FileNotFoundError(f"needs a centreline; run: build {stage.name}")
    road = _Road(area, c["cl"], c["s"])
    sides, used, missing, in_a_row = {"left": [], "right": []}, {}, 0, 0
    for a, b, guards in _bridges(measured_guards(area)):
        shots = []
        try:
            if in_a_row >= GIVE_UP:
                raise OSError("given up")
            near = [(p, *road.place(p)) for p in _searched(provider, road.box(a, b), out)]
            in_a_row = 0
        except (OSError, KeyError, TypeError, ValueError) as e:
            if in_a_row < GIVE_UP:
                print(
                    f"  bridge photos: WARNING: {provider.info.id} failed ({e}): the point cloud alone tells the railings"
                )
            missing, in_a_row = missing + 1, in_a_row + 1
            continue
        chosen = choose(near, a, b)
        for photo, *place in chosen:
            check_cancelled()
            try:
                if in_a_row >= GIVE_UP:
                    break
                shots.append((photo, *place, _picture(provider, photo, out)))
                in_a_row = 0
            except (OSError, ValueError) as e:
                print(f"  bridge photos: WARNING: a photo failed ({e})")
                in_a_row += 1
        missing += len(shots) < len(chosen)
        seen = _read(shots, guards) if shots else {}
        for side, look in seen.items():
            if look.photos:
                sides[side].append({"from_m": guards[side].from_m, "to_m": guards[side].to_m, **asdict(look)})
                used |= {p.id: p.licence for p, *_ in shots}
        what = ", ".join(f"{k} {v.style or 'not told'} {v.color or ''}".strip() for k, v in seen.items())
        print(f"  bridge at {a:.0f} m: {len(shots)} street photos{': ' + what if what else ''}")
    file = out / "bridges.json"
    found = {"line": line_print(area), "sides": sides, "photos": used, "missing": missing}
    write_atomic(file, json.dumps(found))
    if used:
        manifest.record(area, provider, file, kind=LAYER)
    else:
        manifest.record_derived(area, LAYER, file, inputs=["pavements", "centreline"], osm_derived=False)
    return file


def _searched(provider, box, folder: Path) -> list[StreetPhoto]:
    """The photos in the box, as first found: the step runs again in a build, which needs no network for it."""
    file, key = folder / "found.json", ",".join(f"{v:.6f}" for v in box)
    try:
        held = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        held = {}
    if key not in held:
        held[key] = [asdict(p) for p in provider.photos(box)]
        write_atomic(file, json.dumps(held))
    return [StreetPhoto(**p) for p in held[key]]


def _picture(provider, photo: StreetPhoto, folder: Path) -> np.ndarray:
    from PIL import Image

    file = folder / (re.sub(r"[^\w-]", "_", photo.id) + ".jpg")
    got = file.read_bytes() if file.exists() else provider.fetch_photo(photo)
    with Image.open(io.BytesIO(got)) as im:
        picture = np.asarray(im.convert("RGB"))
    if not file.exists():
        part = file.with_suffix(".part")
        part.write_bytes(got)
        part.replace(file)
    return picture


def _load(area) -> dict:
    path = manifest.layer_path(area, LAYER)
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path is not None else {}
    except (OSError, ValueError):
        return {}


def failed(area) -> str | None:
    """The provider whose server failed for some of the bridges: what the next Fetch asks for again; else None."""
    if not _load(area).get("missing"):
        return None
    provider = source(area)
    return provider and provider.info.id


def load_guards(area) -> dict[str, list[Guard]]:
    """What stands at the edges of the road's bridges, per side: as the point cloud has it, with what the photos show."""

    measured, found = measured_guards(area), _load(area)
    if not found or found.get("line") != line_print(area):
        return measured
    seen = {(side, x["from_m"], x["to_m"]): x for side, v in found["sides"].items() for x in v}
    return {side: [_dressed(g, seen.get((side, g.from_m, g.to_m))) for g in v] for side, v in measured.items()}


def _light(color: str) -> float:
    return float(railing_photos.lab(np.array([list(bytes.fromhex(color[1:]))]))[0, 0])


def _dressed(g: Guard, look: dict | None) -> Guard:
    if look and g.wall and look["style"] in ("wall", None):
        return g._replace(style="dark_stone" if look["color"] and _light(look["color"]) < DARK_STONE else "light_stone")
    if not look or look["style"] == "wall":
        return g
    color = look["color"]
    if color:
        rgb = np.array([list(bytes.fromhex(color[1:])), METAL_GREY])
        color = None if np.linalg.norm(np.subtract(*railing_photos.lab(rgb))) < LIKE_IT else color
    return g._replace(wall=False, style=look["style"], color=color, wall_m=look["wall_m"])
