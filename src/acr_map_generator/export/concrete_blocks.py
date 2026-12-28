"""Concrete blocks beside a mountain road (malecones; [roadside] concrete_block, #601): the block's shape and its texture.

A block is LENGTH x HEIGHT x THICK m, painted white and worn: bevelled edges, a few of them broken off, the paint peeling
down to the concrete, rain streaks, soil at the foot. No standard for them was found. The height and the thickness follow a
2022 project of the Cabildo de Gran Canaria that removes old ones (0.55 m high, 0.36 m wide in its volumes, 75 % of a run's
length solid); the length and the gap are read off photos of the CA-9104 (Puerto de las Palomas).

Everything is made here from fixed seeds: VARIANTS meshes of about 50 triangles and one atlas (TEXTURE), a band per variant:
its walls on the left half (both long sides and both ends read the same picture), its top and a patch of bare concrete, for
where an edge broke off, on the right half. export/roadside.py places them; the builder draws the mesh with its own UVs in
that texture (a template's acr_texture)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, zoom

from .dds import write_bc1_dds

LENGTH, HEIGHT, THICK = 1.5, 0.55, 0.4  # m
GAP = 0.5  # m between two blocks
FOOTING = 0.8  # m the block goes on below its foot: no gap where the ground falls away behind it
TEXTURE = "render/concrete_block.dds"  # in the Stage IR folder
SIZE = 1024  # px, square
# (share of the blocks, share of the paint gone, how many corners are broken off, cracks, seed)
VARIANTS = ((0.38, 0.04, 1, 0, 11), (0.34, 0.09, 1, 1, 23), (0.22, 0.20, 2, 1, 37), (0.06, 0.93, 2, 1, 53))
SHARES = np.array([v[0] for v in VARIANTS])
MATERIALS = ("concrete_block", "concrete_block", "concrete_block", "concrete_block_bare")  # the 3D view's colours

BAND = SIZE // len(VARIANTS)  # px: a variant's height in the atlas
HALF = SIZE // 2
CAP = 136  # px: the top's height in its band, the bare concrete below it
INSET = 4  # px kept clear at a picture's border (the smaller mips blend neighbours)


def _noise(rng, h: int, w: int, cell: float) -> np.ndarray:
    """Smooth noise 0..1 over h x w px, its bumps about `cell` px across."""
    grid = rng.random((int(np.ceil(h / cell)) + 3, int(np.ceil(w / cell)) + 3))
    big = zoom(grid, (cell, cell), order=1 if cell < 3 else 3)
    y, x = int(cell), int(cell)
    return np.clip(big[y : y + h, x : x + w], 0.0, 1.0)


def _fractal(rng, h: int, w: int, cells=(48, 24, 12, 6, 3)) -> np.ndarray:
    """Noise of several sizes together, evened out to 0..1 by rank: a share p of it lies under p."""
    v = sum(_noise(rng, h, w, c) * c**0.6 for c in cells)
    rank = np.empty(v.size)
    rank[np.argsort(v, axis=None)] = np.linspace(0.0, 1.0, v.size)
    return rank.reshape(v.shape)


def _bare(rng, h: int, w: int) -> np.ndarray:
    """Old concrete, sRGB floats: grey, blotched, with pits and pebbles showing."""
    tone = 146 + 26 * (_fractal(rng, h, w) - 0.5) + 10 * (rng.random((h, w)) - 0.5)
    img = tone[..., None] * np.array([1.0, 0.975, 0.925])
    spots = _noise(rng, h, w, 4)
    img[spots > 0.86] *= 0.74  # pits
    img[spots < 0.10] *= 1.13  # pebbles
    return img


def _crack(rng, h: int, w: int) -> np.ndarray:
    """A crack from the top edge down, 0..1."""
    line = np.zeros((h, w))
    x, dx = rng.uniform(0.2, 0.8) * w, 0.0
    for y in range(int(h * rng.uniform(0.45, 0.9))):
        dx = 0.8 * dx + rng.normal(0.0, 0.7)
        x = float(np.clip(x + dx, 1, w - 2))
        line[y, int(x) : int(x) + 2] = 1.0
    return np.clip(gaussian_filter(line, 0.6) * 1.6, 0.0, 1.0)


def _painted(rng, h: int, w: int, gone: float, edge: np.ndarray) -> np.ndarray:
    """White paint over old concrete, `gone` of it peeled off, sooner where `edge` (0..1) is high."""
    bare = _bare(rng, h, w)
    white = 219 + 12 * (_fractal(rng, h, w, (96, 40, 16)) - 0.5) + 5 * (rng.random((h, w)) - 0.5)
    white = white[..., None] * np.array([1.0, 0.99, 0.955])
    keep = _fractal(rng, h, w) - 0.55 * edge
    level = np.quantile(keep, gone)
    paint = np.clip((keep - level) / 0.02, 0.0, 1.0)[..., None]
    rim = np.exp(-(((keep - level) / 0.035) ** 2))[..., None]  # dirt along the paint's broken edge
    return (bare * (1 - paint) + white * paint) * (1 - 0.16 * rim)


def _wall(rng, gone: float, cracks: int) -> np.ndarray:
    """A variant's side, BAND x HALF px: from the top edge down to the footing's lower end."""
    h, w = BAND, HALF
    foot = int(round(h * HEIGHT / (HEIGHT + FOOTING)))  # the ground's row
    y, x = np.mgrid[0:h, 0:w].astype(float)
    m = (y / foot, np.minimum(x, w - 1 - x) / w * LENGTH)  # 0 top .. 1 ground; m to the nearer end
    edge = np.maximum.reduce([np.exp(-m[0] / 0.10), np.exp(-m[1] / 0.05), np.exp(-np.abs(1 - m[0]) / 0.14)])
    img = _painted(rng, h, w, gone, edge)
    # rain streaks: narrow columns running down from the top, fading
    col = gaussian_filter(rng.random(w), 2.5)
    col = np.clip((col - np.quantile(col, 0.72)) / (np.ptp(col) + 1e-9) * 2.5, 0.0, 1.0)
    reach = np.interp(np.arange(w), np.linspace(0, w - 1, 24), rng.uniform(0.3, 1.0, 24))
    streak = col[None, :] * np.clip(1 - m[0] / reach[None, :], 0.0, 1.0)
    img *= 1 - 0.24 * streak[..., None] * np.array([0.85, 1.0, 1.2])
    for _ in range(cracks):
        img *= 1 - 0.45 * _crack(rng, h, w)[..., None]
    # soil splashed up from the ground, solid below it
    up = 0.10 + 0.16 * _noise(rng, 1, w, 30)[0]
    soil = np.clip((m[0] - (1 - up[None, :])) / up[None, :], 0.0, 1.0) ** 1.6
    soil = np.clip(soil * (0.55 + 0.7 * _fractal(rng, h, w)), 0.0, 0.85)[..., None]
    return img * (1 - soil) + np.array([112.0, 96.0, 74.0]) * soil


def _top(rng, gone: float) -> np.ndarray:
    """A variant's top, CAP x HALF px: the paint worn along its edges, dust and lichen on it."""
    h, w = CAP, HALF
    y, x = np.mgrid[0:h, 0:w].astype(float)
    near = np.minimum(np.minimum(y, h - 1 - y) / h * THICK, np.minimum(x, w - 1 - x) / w * LENGTH)
    img = _painted(rng, h, w, min(gone * 1.25, 0.97), np.exp(-near / 0.04))
    dust = np.clip(_fractal(rng, h, w, (64, 28, 10)) - 0.55, 0.0, 1.0)[..., None]
    return img * (1 - 0.5 * dust) + np.array([120.0, 114.0, 92.0]) * 0.5 * dust


@lru_cache(maxsize=1)
def atlas() -> np.ndarray:
    """The blocks' texture, SIZE x SIZE x 3 sRGB uint8."""
    img = np.zeros((SIZE, SIZE, 3))
    for k, (_, gone, _, cracks, seed) in enumerate(VARIANTS):
        rng = np.random.default_rng(seed)
        y = k * BAND
        img[y : y + BAND, :HALF] = _wall(rng, gone, cracks)
        img[y : y + CAP, HALF:] = _top(rng, gone)
        img[y + CAP : y + BAND, HALF:] = _bare(rng, BAND - CAP, HALF)
    return np.clip(np.rint(img), 0, 255).astype(np.uint8)


def write_texture(ir_dir: Path) -> int:
    """TEXTURE in the Stage IR folder; its size in bytes."""
    path = Path(ir_dir) / TEXTURE
    path.parent.mkdir(parents=True, exist_ok=True)
    return write_bc1_dds(path, atlas())


def _uv(rect: tuple[float, float, float, float], u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """u, v (0..1) in a picture of the atlas (x0, y0, x1, y1 px), INSET px clear of its border."""
    x0, y0, x1, y1 = rect
    x = x0 + INSET + np.clip(u, 0, 1) * (x1 - x0 - 2 * INSET)
    y = y0 + INSET + np.clip(v, 0, 1) * (y1 - y0 - 2 * INSET)
    return np.column_stack([x, y]) / SIZE


def block_mesh(variant: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(positions, normals, triangles, UVs) of a variant, flat shaded: x along the road, y up from its foot, z across, its
    middle at the origin, open below. Its outline (ten points: each corner cut, a point on each long side) stands up from
    the footing to a bevel, which is deep where an edge broke off, and is closed by the top."""
    _, _, broken, _, seed = VARIANTS[variant]
    rng = np.random.default_rng(1000 + seed)
    hx, hz = LENGTH / 2, THICK / 2
    cut = rng.uniform(0.012, 0.022, 4)
    chip = rng.permutation(4)[:broken]
    cut[chip] = rng.uniform(0.04, 0.08, broken)
    outline, drop = [], []
    signs = ((1, -1), (1, 1), (-1, 1), (-1, -1))  # corners, round the block
    for k, (sx, sz) in enumerate(signs):
        c = cut[k]
        along, across = (sx * (hx - c * 1.4), sz * hz), (sx * hx, sz * (hz - c))
        outline += [along, across] if k % 2 == 0 else [across, along]
        d = c * rng.uniform(0.9, 1.6) if k in chip else c
        drop += [d, d]
        if k % 2:  # half way along this long side (k 1: +z, k 3: -z)
            outline.append((rng.uniform(-0.45, 0.45) * hx, sz * hz))
            drop.append(rng.uniform(0.012, 0.03))
    broken_at = {2 * k + (k >= 2) for k in chip} | {2 * k + (k >= 2) + 1 for k in chip}
    ring = np.array(outline)
    n = len(ring)
    drop = np.array(drop)
    bare = [i in broken_at and (i + 1) % n in broken_at for i in range(n)]  # the side between two of a corner's points
    inner = ring - np.sign(ring) * np.minimum(drop, 0.09)[:, None] * [1.0, 0.8]
    y_band = variant * BAND
    wall = (0, y_band, HALF, y_band + BAND)
    top = (HALF, y_band, SIZE, y_band + CAP)
    raw = (HALF, y_band + CAP, SIZE, y_band + BAND)

    def flat(p: np.ndarray, rect) -> np.ndarray:  # as laid on the block from above
        if rect is raw:  # to scale, m -> the patch's own
            return _uv(raw, (p[:, 0] + hx) / LENGTH, (hz - np.abs(p[:, 2]) + HEIGHT - p[:, 1]) / 0.35)
        return _uv(top, (p[:, 0] + hx) / LENGTH, (p[:, 2] + hz) / THICK)

    pos, nrm, uvs, tri = [], [], [], []

    def face(p: np.ndarray, uv: np.ndarray) -> None:
        """A convex polygon, turned to face out of the block."""
        normal = np.zeros(3)
        for i in range(1, len(p) - 1):
            normal += np.cross(p[i] - p[0], p[i + 1] - p[0])
        normal /= np.linalg.norm(normal)
        if normal @ (p.mean(axis=0) - [0.0, HEIGHT / 2, 0.0]) < 0:
            p, uv, normal = p[::-1], uv[::-1], -normal
        b = sum(len(q) for q in pos)
        pos.append(p)
        uvs.append(uv)
        nrm.append(np.tile(normal, (len(p), 1)))
        tri.extend([b, b + i, b + i + 1] for i in range(1, len(p) - 1))

    v_of = lambda y: (HEIGHT - y) / (HEIGHT + FOOTING)  # noqa: E731
    for i in range(n):
        j = (i + 1) % n
        (xa, za), (xb, zb) = ring[i], ring[j]
        ya, yb = HEIGHT - drop[i], HEIGHT - drop[j]
        p = np.array([(xa, -FOOTING, za), (xb, -FOOTING, zb), (xb, yb, zb), (xa, ya, za)])
        end = abs(xb - xa) < abs(zb - za)  # an end: its picture is the first THICK m of the side's
        u = (p[:, 2] + hz) / LENGTH if end else (p[:, 0] + hx) / LENGTH
        face(p, _uv(wall, u, v_of(p[:, 1])))
        (xc, zc), (xd, zd) = inner[i], inner[j]
        p = np.array([(xa, ya, za), (xb, yb, zb), (xd, HEIGHT, zd), (xc, HEIGHT, zc)])
        face(p, flat(p, raw if bare[i] else top))
    lid = np.column_stack([inner[:, 0], np.full(n, HEIGHT), inner[:, 1]])
    face(lid, flat(lid, top))
    return np.vstack(pos), np.vstack(nrm), np.array(tri, dtype=np.int64), np.vstack(uvs)


def pick(rng, n: int) -> np.ndarray:
    """The variant of each of n blocks in a row, by their shares, never the same twice running."""
    out: list[int] = []
    for _ in range(n):
        p = SHARES.copy()
        if out:
            p[out[-1]] = 0.0
        out.append(int(rng.choice(len(p), p=p / p.sum())))
    return np.array(out, dtype=int)
