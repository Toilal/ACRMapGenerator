"""What stands at a bridge's edge: the game's nearest piece (pick, of game_assets.BRIDGE_GUARDS), else meshes of our own,
in a material of the game's (METAL, WALLS: a template's acr_material) or in the colours of one small picture (its
acr_texture). The game has no upright bars, heavy barrier nor stone wall that repeat along a bridge: those are always our own.

A mesh of our own is 1 m high and SEG long, x along it, the road at -z; a piece is stretched to its height. The styles a run can
have (core.stage.RoadsideRun): `bars` and `rails` are meshes of their own; `guarded` is bars behind the game's
guardrail, `wall_bars` bars on a low wall (roadside.build_objects puts these together)."""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

import numpy as np

from .dds import write_bc1_dds
from .game_assets import BRIDGE_GUARDS
from .ir_objects import box

SEG = 2.0  # m per piece, a post at both ends
THICK = 0.12  # m
HEIGHT = 1.0  # m above what it stands on: 1 to 1.1 m on most large bridges in the point cloud
LOW_WALL = 0.45  # m: the wall under `wall_bars`, when its run does not say
LEAST_BARS = 0.25  # m of bars over it, at least
STYLES = {"bars": "bars", "rails": "rails", "guarded": "bars", "wall_bars": "bars"}  # style -> its mesh
METAL = "/Game/Props/AlsaceProps/SaverneCityGuardrailA/MI_SaverneCityGuardrailA"  # a town railing's light grey
METAL_SCALE = 1 / 4.41  # of its UV0 per m, as on the game's railing; its cleanest strip: u 0.01 to 0.14, v from 0.2
# sRGB, as the viewer's railing_<colour> (viewer3d.js); without a colour: METAL
COLOURS = {
    "white": (226, 226, 220),
    "green": (62, 98, 78),
    "blue": (44, 92, 160),
    "turquoise": (52, 150, 160),
    "red": (158, 52, 46),
    "yellow": (206, 176, 78),
}
TEXTURE = "render/railings.dds"


class Masonry(NamedTuple):
    """What a parapet is built of: a material of the game's whose own pieces have no vertex colours either."""

    material: str
    scale: float  # of its UV0 per m: a whole number of repeats of its picture along a piece
    body: float  # v at the top of the wall's faces
    top: float  # v at the top of its coping


STONES = "/Game/Props/MonteCarloProps/"
WALLS = {  # RoadsideRun.style of a parapet
    "light_stone": Masonry(
        STONES + "MonBolTownStairsA/MI_StoneWall3", 1 / 3, 0.0, 0.5
    ),  # the material repeats it 1.5 times
    "dark_stone": Masonry(
        STONES + "MonBolBridges/MI_BridgeStonesA12", 0.5, 0.24, 0.02
    ),  # its slabs: the top 0.23 of it
    "concrete": Masonry(
        STONES + "MonBolBridges/MI_BridgeConcreteA12", 0.5, 0.05, 0.6
    ),  # its foot, from 0.9, is stained
}
COPING, OVER = 0.1, 0.03  # of the wall's height; m it stands out on both sides
OWN_TEXTURE = "render/railing_{}.dds"  # of a colour that is none of them: its "rrggbb"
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
    return {
        "mesh": m.path,
        "material": None,
        "lod": 0,
        "transform": {
            "position": [round(-m.start, 4), 0.0, round(-across, 4)],
            "rotation": [0.0, 0.0, 0.0, 1.0],
            "scale": [1.0, round(1 / m.top, 5), m.squeeze],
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
    bars = np.arange(0.1, m.seg, 0.13)
    return [
        (0, m.seg, 0.0, 0.4, -d, d),
        (0, m.seg, 0.95, 1.0, -0.03, 0.03),
        *((x - 0.01, x + 0.01, 0.4, 0.96, -0.01, 0.01) for x in bars),
    ], "parapet_stone"


def template(style: str | None, colour: str | None) -> str:
    """The name of the pieces of a railing, after roadside.RAILING_TEMPLATE."""
    return f"{STYLES[style or 'bars']}_{(colour or 'metal').lstrip('#')}"


def templates() -> list[str]:
    return [f"{m}_{c}" for m in ("bars", "rails") for c in ("metal", *COLOURS)]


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


def dress(name: str) -> dict:
    """What the builder draws that template's mesh in."""
    colour = name.split("_")[1]
    if colour == "metal":
        return {"acr_material": METAL}
    return {"acr_texture": TEXTURE if colour in COLOURS else OWN_TEXTURE.format(colour)}


def uv(mesh: str, colour: str, pos: np.ndarray, nrm: np.ndarray) -> np.ndarray:
    """Of `boxes(mesh)` as one mesh: the middle of the colour's band; the metal at the game's own scale, along each part's
    length, each from another place of the picture's cleanest strip."""
    if colour != "metal" and colour not in COLOURS:
        return np.full((len(pos), 2), 0.5)
    if colour != "metal":
        return np.tile([0.5, (list(COLOURS).index(colour) + 0.5) * BAND / SIZE], (len(pos), 1))
    parts = pos.reshape(len(boxes(mesh)), -1, 3)
    low, size = parts.min(axis=1, keepdims=True), np.ptp(parts, axis=1)
    along = np.repeat(size.argmax(axis=1), parts.shape[1])
    out = np.abs(nrm).argmax(axis=1)
    across = np.where(out == along, (along + 2) % 3, 3 - along - out)  # an end's: either of its sides
    at = ((parts - low) * METAL_SCALE).reshape(-1, 3)
    row = np.arange(len(pos))
    shift = np.repeat(np.arange(len(parts)) * 0.618 % 1, parts.shape[1])
    return np.column_stack([0.015 + 0.09 * shift + at[row, across], 0.25 + 0.25 * shift + at[row, along]])


def wall_mesh(name: str, length: float, thick: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(positions, normals, triangles, UVs) of a piece of parapet, 1 m high with its coping, its face at z = 0, the wall
    behind it: the stones lie along it, and go on from one piece to the next."""
    m = WALLS[name]
    out = []
    for (x0, x1, y0, y1, z0, z1), v in (
        ((0.0, length, 0.0, 1 - COPING, 0.0, thick), m.body),
        ((0.0, length, 1 - COPING, 1.0, -OVER, thick + OVER), m.top),
    ):
        pos, nrm, tri = box(x0, x1, y0, y1, z0, z1, bottom=True)
        x, y, z = pos.T
        flat, end = np.abs(nrm[:, 1]) > 0.5, np.abs(nrm[:, 0]) > 0.5
        uv = np.column_stack([np.where(end, z, x), np.where(flat, z - z0, y1 - y)]) * m.scale + (0.0, v)
        out.append((pos, nrm, tri, uv))
    (p, n, t, uv), (p2, n2, t2, uv2) = out
    return np.vstack([p, p2]), np.vstack([n, n2]), np.vstack([t, t2 + len(p)]), np.vstack([uv, uv2])


def write_texture(ir_dir: Path) -> int:
    """TEXTURE in the Stage IR folder; its size in bytes."""
    img = np.zeros((SIZE, SIZE, 3), np.uint8)
    for k, rgb in enumerate(COLOURS.values()):
        img[k * BAND : (k + 1) * BAND] = rgb
    path = Path(ir_dir) / TEXTURE
    path.parent.mkdir(parents=True, exist_ok=True)
    return write_bc1_dds(path, img)


def write_own_colours(ir_dir: Path, textures) -> None:
    """The pictures, one colour each, of those of the templates' acr_texture that are OWN_TEXTURE's."""
    before, after = OWN_TEXTURE.split("{}")
    for name in textures:
        if name and name.startswith(before):
            rgb = bytes.fromhex(name.removeprefix(before).removesuffix(after))
            path = Path(ir_dir) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            write_bc1_dds(path, np.tile(np.frombuffer(rgb, np.uint8), (16, 16, 1)))
