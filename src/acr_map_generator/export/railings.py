"""What stands at a bridge's edge: the game's nearest piece (pick, of game_assets.BRIDGE_GUARDS), else meshes of our own
in the colours of one small picture (a template's acr_texture): where a colour is asked for, or nothing is near.

A mesh of our own is 1 m high and SEG long, x along it, the road at -z; a piece is stretched to its height. The styles a run can
have (core.stage.RoadsideRun): `bars` and `rails` are meshes of their own; `guarded` is bars behind the game's
guardrail, `wall_bars` bars on a low wall (roadside.build_objects puts these together)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .dds import write_bc1_dds
from .game_assets import BRIDGE_GUARDS

SEG = 2.0  # m per piece, a post at both ends
THICK = 0.12  # m
HEIGHT = 1.0  # m above what it stands on: 1 to 1.1 m on most large bridges in the point cloud
LOW_WALL = 0.45  # m: the wall under `wall_bars`
STYLES = {"bars": "bars", "rails": "rails", "guarded": "bars", "wall_bars": "bars"}  # style -> its mesh
# sRGB, as the viewer's railing_<colour> (viewer3d.js)
COLOURS = {
    "grey": (139, 146, 152),
    "white": (226, 226, 220),
    "green": (62, 98, 78),
    "blue": (44, 92, 160),
    "turquoise": (52, 150, 160),
    "red": (158, 52, 46),
    "yellow": (206, 176, 78),
}
TEXTURE = "render/railings.dds"
STRETCH = (0.55, 1.5)  # how much a piece of the game's is stretched to the height, at most
SIZE, BAND = 256, 32  # px: the picture, a colour's band


def pick(style: str, height: float, colour: str | None = None) -> str | None:
    """The game's piece (its name in BRIDGE_GUARDS) a guard is drawn with: of the style's, the nearest in height; None
    when none is near, or when a colour is asked for (the game's pieces have their own)."""
    if colour is not None:
        return None
    near = [
        (abs(np.log(height / m.top)), name)
        for name, m in BRIDGE_GUARDS.items()
        if style in m.styles and STRETCH[0] <= height / m.top <= STRETCH[1]
    ]
    return min(near)[1] if near else None


def game_piece(name: str) -> dict:
    """How the builder draws that piece in a template's frame (acr_render): from 0 to its seg along x, 1 m high, the
    middle of its depth at z = 0, the road at -z."""
    m = BRIDGE_GUARDS[name]
    across = m.squeeze * sum(m.depth) / 2
    quarter = float(np.sqrt(0.5))
    rotation = [0.0, quarter, 0.0, quarter] if m.along_y else [0.0, 0.0, 0.0, 1.0]
    size = [m.squeeze, 1 / m.top, 1.0] if m.along_y else [1.0, 1 / m.top, m.squeeze]
    x, z = -m.start, across if m.along_y else -across
    return {
        "mesh": m.path,
        "material": None,
        "lod": 0,
        "transform": {
            "position": [round(x, 4), 0.0, round(z, 4)],
            "rotation": [round(q, 6) for q in rotation],
            "scale": [round(v, 5) for v in size],
            "matrix": None,
        },
    }


def depth(name: str) -> float:
    """m across the road, as that piece of the game's is drawn."""
    m = BRIDGE_GUARDS[name]
    return round((m.depth[1] - m.depth[0]) * m.squeeze, 3)


def stand_in(name: str) -> tuple[list[tuple], str]:
    """That piece for the previews without the game's files: boxes as `boxes`, over its own length, and a material."""
    m = BRIDGE_GUARDS[name]
    d = depth(name) / 2
    if "wall" in m.styles:
        return [(0, m.seg, 0.0, 1.0, -d, d)], "parapet_stone"
    if "wall_bars" in m.styles:
        bars = np.arange(0.1, m.seg, 0.13)
        return [
            (0, m.seg, 0.0, 0.4, -d, d),
            (0, m.seg, 0.95, 1.0, -0.03, 0.03),
            *((x - 0.01, x + 0.01, 0.4, 0.96, -0.01, 0.01) for x in bars),
        ], "parapet_stone"
    wires = np.arange(0.088, m.seg - 0.05, 0.088)  # every other one of the panel's
    return [
        *((x - 0.02, x + 0.02, 0.0, 1.0, -d, d) for x in (0.02, m.seg / 2, m.seg - 0.02)),
        *((0, m.seg, y - 0.012, y + 0.012, -d, d) for y in (0.03, 0.985)),
        *((0, m.seg, y - 0.003, y + 0.003, -0.003, 0.003) for y in np.arange(0.11, 0.95, 0.077)),
        *((x - 0.004, x + 0.004, 0.0, 1.0, -0.004, 0.004) for x in wires),
    ], "railing_dark"


def template(style: str | None, colour: str | None) -> str:
    """The name of the pieces of a railing, after roadside.RAILING_TEMPLATE."""
    return f"{STYLES[style or 'bars']}_{colour or 'grey'}"


def templates() -> list[str]:
    return [f"{m}_{c}" for m in ("bars", "rails") for c in COLOURS]


def boxes(mesh: str) -> list[tuple]:
    """(x0, x1, y0, y1, z0, z1) of a mesh's parts."""
    if mesh == "bars":  # upright bars between two rails, a flat handrail on top
        bars = np.linspace(0, SEG, 17)[1:-1]
        return [
            (0, SEG, 0.95, 1.0, -0.045, 0.045),
            (0, SEG, 0.10, 0.14, -0.02, 0.02),
            *((x - 0.01, x + 0.01, 0.12, 0.96, -0.01, 0.01) for x in bars),
            *((x - 0.035, x + 0.035, -0.05, 0.96, -0.035, 0.035) for x in (0.0, SEG)),
        ]
    return [  # a heavy bridge barrier: three rails on the road's side of strong posts
        *((0, SEG, y - 0.055, y + 0.055, -0.12, -0.02) for y in (0.36, 0.65, 0.945)),
        *((x - 0.06, x + 0.06, -0.05, 0.97, -0.02, 0.12) for x in (0.0, SEG)),
    ]


def uv(colour: str, n: int) -> np.ndarray:
    """The middle of a colour's band, for n vertices."""
    return np.tile([0.5, (list(COLOURS).index(colour) + 0.5) * BAND / SIZE], (n, 1))


def write_texture(ir_dir: Path) -> int:
    """TEXTURE in the Stage IR folder; its size in bytes."""
    img = np.zeros((SIZE, SIZE, 3), np.uint8)
    for k, rgb in enumerate(COLOURS.values()):
        img[k * BAND : (k + 1) * BAND] = rgb
    path = Path(ir_dir) / TEXTURE
    path.parent.mkdir(parents=True, exist_ok=True)
    return write_bc1_dds(path, img)
