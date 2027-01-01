"""How high what stands at a bridge's edges is, and whether it is a wall, measured in the point cloud.

Per bridge and side, along the deck: its outer edge is the last strip with points at the road's height; near it, the
strip where points stand up most of the way is the guard. Its height is over what is just inside it, a pavement or the
road. A wall gives back far more points from its top than an open railing does, and over a wider top."""

from __future__ import annotations

import hashlib
import json
from typing import NamedTuple

import numpy as np

from ..core import manifest
from ..core.files import read_feature

CELL = 2.0  # m along the bridge: the pieces that are counted
SHORTEST_M = 10.0  # a bridge
DECK = (-0.35, 0.45)  # m from the road's height: a deck's points, its pavement included
STANDS = (0.4, 2.2)  # m above the road: a guard's points
INSIDE = (0.3, 1.0)  # m inside the guard: what it stands on
EDGE_SHARE, GUARD_SHARE = 0.55, 0.5  # of the bridge's length where the deck's edge, and the guard, are seen
EVEN_M = 0.12  # m between the quarter points of its height along the bridge: more is not one guard
HEIGHTS = (0.5, 1.5)  # m: others are a screen, a girder, or not the guard
# a wall: points on its top per m of bridge, against those per m² of the deck beside it, how wide the top is, and how high
WALL_TOP, WALL_WIDE_M, WALL_MOST_M = 0.37, 0.33, 1.0
# past a bridge's ends its guard is followed as far as it goes on: FOLLOW_M at most, in pieces of FOLLOW_CELL m, each with
# this share of the bridge's points at its top, no more than that share of them over it (a hedge, trees), its height within
# FOLLOW_EVEN_M and its middle within FOLLOW_ASIDE_M of the piece before; over one piece without, as a gap
FOLLOW_M, FOLLOW_CELL, FOLLOW_SHARE, FOLLOW_OVER = 100.0, 4.0, 0.4, 0.5
FOLLOW_EVEN_M, FOLLOW_ASIDE_M = 0.15, 0.25


class Guard(NamedTuple):
    from_m: float
    to_m: float
    height_m: float
    wall: bool
    out_m: float = 0.0  # from the middle of the road to the middle of it
    stands_m: float = 0.0  # what it stands on, over the road
    # as the street photos show it (process/bridge_photos.py); None: not told
    style: str | None = None  # core.stage.RoadsideRun's
    color: str | None = None  # "#rrggbb"
    wall_m: float | None = None  # the low wall of `wall_bars`


def measure(s: np.ndarray, out: np.ndarray, z: np.ndarray, from_m: float, to_m: float) -> Guard | None:
    """The guard of one side of a bridge. Points: s m along the road, out m from its middle towards that side, z m above
    the road's height there. None where none is made out."""
    k = (s >= from_m) & (s <= to_m) & (out > 0)
    s, out, z = s[k], out[k], z[k]
    at = ((s - from_m) // CELL).astype(int)
    pieces = len(np.unique(at))
    if to_m - from_m < SHORTEST_M or pieces < 0.6 * (to_m - from_m) / CELL:
        return None

    def share(m: np.ndarray) -> float:
        return len(np.unique(at[m])) / pieces

    deck = (z > DECK[0]) & (z < DECK[1])
    edge, missing = None, 0
    for a in np.arange(1.5, 13.0, 0.25):
        if share(deck & (out >= a) & (out < a + 0.25)) >= EDGE_SHARE:
            edge, missing = a + 0.25, 0
        elif edge is not None and (missing := missing + 1) == 3:
            break
    if edge is None:
        return None
    up = (z > STANDS[0]) & (z < STANDS[1])
    strips = [(up & (out >= a) & (out < a + 0.3), a + 0.15) for a in np.arange(edge - 1.6, edge + 0.6, 0.1)]
    seen, middle = max(strips, key=lambda x: share(x[0]))
    beside = (out > middle - INSIDE[1]) & (out < middle - INSIDE[0]) & (np.abs(z) < 0.5)
    if share(seen) < GUARD_SHARE or beside.sum() < 10:
        return None
    foot = np.median(z[beside])
    tops = np.array([z[seen & (at == i)].max() for i in np.unique(at[seen])]) - foot
    low, height, high = np.percentile(tops, [25, 60, 75])
    if high - low > EVEN_M or not HEIGHTS[0] <= height <= HEIGHTS[1]:
        return None
    length = pieces * CELL
    density = (beside & (np.abs(z - foot) < 0.15)).sum() / ((INSIDE[1] - INSIDE[0]) * length)
    top = (np.abs(out - middle) < 0.45) & (z - foot > height - 0.15) & (z - foot < height + 0.1)
    wide = np.ptp(np.percentile(out[top], [10, 90])) if top.sum() > 5 else 0.0
    wall = top.sum() / length >= WALL_TOP * density and wide >= WALL_WIDE_M and height < WALL_MOST_M
    return Guard(
        float(from_m),
        float(to_m),
        round(float(height), 2),
        bool(wall),
        round(float(middle), 2),
        round(max(0.0, float(foot)), 2),
    )


def followed(g: Guard, s: np.ndarray, out: np.ndarray, z: np.ndarray) -> Guard:
    """The guard with what goes on of it past both ends of the bridge (points as measure's, FOLLOW_M further)."""
    top, near = g.stands_m + g.height_m, np.abs(out - g.out_m) < 2.0
    s, out, z = s[near], out[near], z[near]

    def at(a: float, b: float, middle: float, high: float) -> tuple[np.ndarray, int]:
        k = (s >= a) & (s < b) & (np.abs(out - middle) < 0.4)
        return np.flatnonzero(k & (np.abs(z - high) < FOLLOW_EVEN_M)), int((k & (z > high + 0.3)).sum())

    usual = len(at(g.from_m, g.to_m, g.out_m, top)[0]) / (g.to_m - g.from_m) * FOLLOW_CELL
    ends = []
    for end, way in ((g.from_m, -1), (g.to_m, 1)):
        reached, middle, high = end, g.out_m, top
        for n in range(int(FOLLOW_M / FOLLOW_CELL)):
            a = end + way * n * FOLLOW_CELL
            if abs(a - reached) > FOLLOW_CELL:
                break
            k, over = at(min(a, a + way * FOLLOW_CELL), max(a, a + way * FOLLOW_CELL), middle, high)
            if len(k) < max(3, FOLLOW_SHARE * usual) or over > FOLLOW_OVER * len(k):
                continue
            middle += float(np.clip(np.median(out[k]) - middle, -FOLLOW_ASIDE_M, FOLLOW_ASIDE_M))
            high += float(np.median(z[k]) - high) / 2
            reached = a + way * FOLLOW_CELL
        ends.append(round(float(np.clip(reached, s.min(), s.max())), 1) if reached != end else end)
    return g._replace(from_m=ends[0], to_m=ends[1])


def line_print(area) -> str | None:
    """What tells the centre line there is from another one: where it goes, whatever its heights and edges."""
    path = manifest.layer_path(area, "centreline")
    if path is None or not path.exists():
        return None
    plan = [p[:2] for p in read_feature(path)["geometry"]["coordinates"]]
    return hashlib.sha256(json.dumps(plan).encode()).hexdigest()[:16]


def measured_guards(area) -> dict[str, list[Guard]]:
    """What the point cloud shows at the edges of the road's bridges, per side; nothing before the step ran along this line."""
    path = manifest.layer_path(area, "pavements")
    if path is None or not path.exists():
        return {}
    found = json.loads(path.read_text(encoding="utf-8"))
    if found.get("line") != line_print(area):
        return {}
    return {side: [Guard(**g) for g in v] for side, v in found.get("guards", {}).items()}
