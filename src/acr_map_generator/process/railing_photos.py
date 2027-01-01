"""What a bridge's railing looks like, read in street photos: where it is in a photo, what it is made of, its colour.

The point cloud gives how far from the camera the railing stands and how high it is (process/bridge_guards.py). The
upright plane it stands in is drawn flat from the 360° photo (`upright`): there its handrail is a straight line and
its bars are evenly spaced, at a known scale. The camera's height above the road is not known, but one pass has one
height: `settle` takes the one its photos agree on."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

# the upright plane, in distances from the camera to it: along the bridge, and down from eye level
ALONG = np.linspace(-3.0, 3.0, 1001)
DOWN = np.arange(-0.15, 1.6, 0.005)
STEP = DOWN[1] - DOWN[0]
NEAR = np.abs(ALONG) <= 2.2  # where the handrail is looked for
SLOPES = np.arange(-0.24, 0.241, 0.03)  # of the handrail in the picture: the camera leans, or its heading is off
CAMERA = np.arange(1.35, 3.6, 0.05)  # m above the road
USUAL_CAMERA, FREE_CAMERA = 2.1, 0.4  # m: a car's roof, and how far from it costs nothing
NEARER = (0.8, 0.9, 1.0, 1.1, 1.25)  # the real distance, in the one worked out: positions are some metres off
HANDRAIL = 0.07  # m thick
FOUND = 4.0  # score from which a railing is taken as found
PX = 2 * math.pi / 2048  # rad per pixel of the photos

SLICES = np.arange(0.025, 1.0, 0.05)  # of the railing's height, from its foot
OVER = np.arange(1.1, 1.36, 0.05)  # the same, above it: the bars behind a guardrail taken for the railing
WINDOW, SAMPLES = 2.0, 128  # m along the railing looked at at a time
SPACED = (9, 25)  # bars per WINDOW: 8 to 22 cm apart


@dataclass
class Reading:
    """A railing in one photo."""

    picture: np.ndarray  # the upright plane (DOWN, ALONG, RGB)
    away: float  # m from the camera to the railing
    high: float  # m, the railing's top over the road
    scores: np.ndarray = field(
        repr=False
    )  # per CAMERA: score, handrail's row, slope, height and handrail in rows, NEARER
    score: float = 0.0
    line: tuple = ()  # the handrail's row, slope, the railing's and the handrail's height in rows, NEARER
    camera: float = 0.0

    @property
    def found(self) -> bool:
        return self.score > FOUND


def lab(rgb: np.ndarray) -> np.ndarray:
    c = np.asarray(rgb, float) / 255
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])
    xyz = xyz / [0.9505, 1.0, 1.089]
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def upright(photo: np.ndarray, turn: float, side: int) -> np.ndarray:
    """The upright plane 1 away on a side (-1 left, 1 right), from an equirectangular photo; turn: degrees from the
    photo's middle to the bridge's direction."""
    h, w = photo.shape[:2]
    t, r = np.meshgrid(ALONG, DOWN)
    x = (((math.radians(turn) + np.arctan2(side, t)) / (2 * np.pi) + 0.5) % 1) * w - 0.5
    y = np.clip((0.5 + np.arctan2(r, np.hypot(1, t)) / np.pi) * h - 0.5, 0, h - 1.01)
    i, j = np.floor(x).astype(int), y.astype(int)
    fx, fy = (x - i)[..., None], (y - j)[..., None]
    a = photo.astype(np.float32)
    top = a[j, i % w] * (1 - fx) + a[j, (i + 1) % w] * fx
    return top * (1 - fy) + (a[j + 1, i % w] * (1 - fx) + a[j + 1, (i + 1) % w] * fx) * fy


def look_for(picture: np.ndarray, away: float, high: float) -> Reading:
    """Something busy, as high as the railing, under a plain handrail and over a plain foot: how well it is there for
    each height of the camera."""
    seen = lab(picture) * [0.6, 1, 1]
    use = np.flatnonzero(NEAR)[::2]
    t, n = ALONG[use], len(DOWN)
    across = np.zeros(seen.shape[:2])
    across[:, 1:-1] = np.abs(seen[:, 2:] - seen[:, :-2]).sum(-1)
    down = np.zeros(seen.shape[:2])
    down[1:-1] = np.abs(seen[2:] - seen[:-2]).sum(-1)
    across, down = np.minimum(across, 45)[:, use], np.minimum(down, 45)[:, use]
    out = np.full((len(CAMERA), 6), -99.0)
    col = np.arange(len(t))
    for k in SLOPES:
        rows = np.clip(np.round(np.arange(n)[:, None] + k * t / STEP).astype(int), 0, n - 1)
        a, v = np.median(across[rows, col], axis=1), np.median(down[rows, col], axis=1)
        total = np.r_[0, np.cumsum(a)]
        for q in NEARER:
            d = away * q
            tall, rail = high / d / STEP, max(2.0, HANDRAIL / d / STEP)
            r = ((CAMERA - high) / d - DOWN[0]) / STEP
            top, foot = np.round(r).astype(int), np.round(r + tall).astype(int)
            b0, b1 = np.round(r + rail * 1.6).astype(int), np.round(r + tall * 0.82).astype(int)
            ok = np.flatnonzero((foot + 9 < n) & (b1 - b0 >= 2) & (top >= 2))
            if not len(ok):
                continue
            top, foot, b0, b1 = top[ok], foot[ok], b0[ok], b1[ok]
            score = (
                (total[b1] - total[b0]) / (b1 - b0)
                - 0.8 * a[np.round(r[ok] + rail * 0.5).astype(int)]
                - 0.4 * (total[foot + 9] - total[foot + 3]) / 6
                + 0.5 * np.maximum(np.maximum(v[top - 1], v[top]), v[top + 1])
                - 4 * abs(math.log(q))
                - 10 * abs(k)
            )
            better = score > out[ok, 0]
            i = ok[better]
            out[i] = np.column_stack([score[better], r[i], *(np.full(len(i), x) for x in (k, tall, rail, q))])
    return Reading(picture, away, high, out)


def settle(photos: list[dict[int, Reading]]) -> None:
    """The camera's height of a pass (its photos, each with the sides seen in it), and with it the railings' places."""
    one_pass = [x for photo in photos for x in photo.values()]
    if not one_pass:
        return
    total = sum(np.clip(x.scores[:, 0], 0, 25) for x in one_pass)
    total = np.convolve(total, [0.5, 1, 0.5], "same")
    total -= len(one_pass) * 16 * np.maximum(0, np.abs(CAMERA - USUAL_CAMERA) - FREE_CAMERA)
    m = int(total.argmax())
    for x in one_pass:
        k = max(0, m - 2)
        k += int(x.scores[k : m + 3, 0].argmax())
        x.score, x.line, x.camera = float(x.scores[k, 0]), tuple(x.scores[k, 1:]), float(CAMERA[k])
    camera = _between(photos)
    for x in one_pass:
        x.camera = camera or x.camera
        drop = _handrail(x)
        if drop > 0.03 and x.camera > x.high + 0.1:
            d = (x.camera - x.high) / drop
            x.line = (*x.line[:2], x.high / d / STEP, max(2.0, HANDRAIL / d / STEP), d / x.away)


def _handrail(x: Reading) -> float:
    """How far under eye level the handrail is, in distances to it."""
    return DOWN[0] + x.line[0] * STEP


def _between(photos: list[dict[int, Reading]]) -> float | None:
    """The camera's height from the photos that show both railings: how far apart they stand is measured, whatever the
    photo's position is off."""
    made = []
    for photo in photos:
        if len(photo) < 2 or not all(x.found and _handrail(x) > 0.03 for x in photo.values()):
            continue
        a, b = photo.values()
        r, q = _handrail(a), _handrail(b)
        made.append((a.away + b.away + a.high / r + b.high / q) / (1 / r + 1 / q))
    camera = float(np.median(made)) if len(made) > 1 else None
    return camera if camera and CAMERA[0] < camera < CAMERA[-1] else None


def _rows(x: Reading, at, cols: np.ndarray) -> np.ndarray:
    """The picture's rows that lie `at` (rows under the handrail's top) in some columns, along the railing's slope."""
    r, slope = x.line[:2]
    rows = np.round(r + np.atleast_1d(at)[:, None] + slope * ALONG[cols] / STEP).astype(int)
    return rows.clip(0, len(DOWN) - 1)


def make(x: Reading, slices: np.ndarray = SLICES) -> tuple[np.ndarray, np.ndarray]:
    """Per slice of the railing's height: how much of what changes along it is evenly spaced as bars are (0 to 1),
    and how strong a straight line along it is there (in the picture's contrast)."""
    _, _, tall, _, q = x.line
    d = x.away * q
    light = lab(x.picture)[..., 0]
    contrast = max(10.0, float(np.subtract(*np.percentile(light, [90, 10]))))
    sharp = min(2.5, math.sqrt(max(0.15, 0.045 / (d * PX) - 1)))  # where three pixels still tell two bars apart
    sharp = max(sharp, 0.55 * WINDOW / d)
    half = WINDOW / d / 2
    hann = np.hanning(SAMPLES)
    bars, lines = [], []
    windows = np.arange(-sharp + half, sharp - half + 1e-6, half) if sharp > half else np.array([0.0])
    wide = np.flatnonzero(np.abs(ALONG) <= min(2.2, max(sharp, 1.0)))
    for z in slices:
        under = (1 - z) * tall
        rows = np.linspace(under - 0.02 * tall, under + 0.02 * tall, 3)
        tone = []
        for c in windows:
            at = np.linspace(c - half, c + half, SAMPLES)
            cols = np.clip(np.round((at - ALONG[0]) / (ALONG[1] - ALONG[0])).astype(int), 0, len(ALONG) - 1)
            signal = light[_rows(x, rows, cols), cols].mean(axis=0)
            power = np.abs(np.fft.rfft((signal - signal.mean()) * hann)) ** 2
            p = SPACED[0] + int(power[SPACED[0] : SPACED[1] + 1].argmax())
            strong = math.sqrt(2 * power[p - 1 : p + 2].sum()) / hann.sum() * 2 / contrast
            tone.append(power[p - 1 : p + 2].sum() / max(power[4:45].sum(), 1e-9) * min(1.0, strong / 0.04))
        bars.append(np.median(tone))
        r = _rows(x, [under - 2, under + 2], wide)
        lines.append(abs(np.median(light[r[1], wide] - light[r[0], wide])) / contrast)
    return np.array(bars), np.array(lines)


# ---- a side of a bridge, from all its readings ----------------------------------------------------------------------

BARS, SURE_BARS, NO_BARS = 0.25, 0.45, 0.20  # of what changes along the railing, evenly spaced as bars
LINES, STRONG_LINES = 0.15, 0.20  # of the picture's contrast: rails, or a guardrail's beam
# bars behind a guardrail: seen over the line taken for the railing's top, or in its upper part and not its lower
BEHIND, UPPER = 0.30, 0.40
MANY = 4  # readings without bars: there are none
BARRED = ("bars", "guarded", "wall_bars")
LOW_WALL = (0.35, 0.75)  # m: bars that start this high stand on a wall


@dataclass
class Look:
    """What a side of a bridge is seen to have: a style of the stage file's railings, "wall", or None (not told)."""

    style: str | None = None
    wall_m: float | None = None  # the low wall under `wall_bars`
    color: str | None = None  # "#rrggbb"
    photos: int = 0


def looks(sides: dict[str, list[Reading]], walls: dict[str, bool]) -> dict[str, Look]:
    """Per side of a bridge, what its readings show. A side whose photos do not tell, or show rails where the other has
    bars, looks as the other, where the point
    cloud has both as walls or neither; the colour is read on both together. walls: the point cloud shows a wall."""
    styles = {k: style_of(v, walls[k]) for k, v in sides.items()}
    solid = all(style == "wall" for (style, _), v in zip(styles.values(), sides.values()) if v)
    color = colour_of(list(sides.values()), solid) if sides else None
    out = {}
    for k in sides:
        alike = next((styles[j] for j in sides if j != k and walls[j] == walls[k]), (None, None))
        weak = styles[k][0] is None or styles[k][0] == "rails" and alike[0] in BARRED  # a kerb looks like a rail too
        style, wall_m = alike if weak else styles[k]
        out[k] = Look(style, wall_m, color, sum(map(len, sides.values())))
    return out


def _low_wall(readings: list[Reading], bars: np.ndarray, lines: np.ndarray) -> float | None:
    """The height of the wall the bars start from; None where they start lower, or from a guardrail: its beam has a line
    under it too, a wall only its top's."""
    starts = [
        SLICES[np.flatnonzero(b > np.median(np.sort(b)[-8:]) / 2)[0]] * x.high
        for x, b in zip(readings, bars)
        if np.median(np.sort(b)[-8:]) > BARS
    ]
    low = float(np.median(starts)) if len(starts) >= 3 else 0.0
    if low < LOW_WALL[0]:
        return None
    z = SLICES[:17] * readings[0].high
    away = lines[:17][(np.abs(z - low) > 0.11) & (z > 0.1)]
    return round(min(low, LOW_WALL[1]), 2) if np.sort(away)[-2:].mean() < LINES else None


def style_of(readings: list[Reading], wall: bool) -> tuple[str | None, float | None]:
    """(style, height of its low wall); wall: the point cloud shows a wall."""
    if not readings:
        return None, None
    made = [make(x) for x in readings]
    bars = np.array([b for b, _ in made])
    lines = np.median([a for _, a in made], axis=0)
    each = np.median(bars[:, 8:17], axis=1)
    even, across = float(np.percentile(each, 75)), float(np.sort(lines[6:17])[-3:].mean())
    behind = np.percentile([np.median(make(x, OVER)[0]) for x in readings], 75)
    if behind >= BEHIND:
        return "guarded", None
    upper, lower = (np.percentile(np.median(bars[:, a:b], axis=1), 75) for a, b in ((13, 18), (2, 9)))
    barred = even >= (BARS if len(readings) > 1 else SURE_BARS) and not (wall and even < SURE_BARS)
    if barred or upper >= UPPER and lower < NO_BARS:
        low = _low_wall(readings, bars, lines)
        if low is not None:
            return "wall_bars", low
        if across >= LINES:
            return ("guarded" if even >= SURE_BARS or upper >= UPPER and lower < NO_BARS else "rails"), None
    if barred:
        return "bars", None
    if wall:
        return "wall", None
    if len(readings) > 1 and across >= STRONG_LINES or len(readings) >= MANY and even < NO_BARS:
        return "rails", None
    return None, None


HUES = np.arange(0, 360, 10)
GROWS = (HUES >= 40) & (HUES <= 130)  # earth and leaves, which are behind most railings
NEEDS = np.where(GROWS, 0.30, 0.07)  # how much more of a hue the railing has than what is around it
TINTED = 11.0  # of Lab's a and b at a lightness of 50: less is grey
PAVED = 45.0  # the lightness of a pavement in even light: a railing beside a darker one is in the shade
MOST_LIGHT = 1.8


def _tint(c: np.ndarray) -> np.ndarray:
    return c[:, 1:] / np.maximum(c[:, :1], 20) * 50


def _hues(c: np.ndarray) -> np.ndarray:
    """The share of the pixels within 35 degrees of each of HUES."""
    u = _tint(c)
    hue, tinted = np.degrees(np.arctan2(u[:, 1], u[:, 0])), np.hypot(*u.T) > TINTED
    return np.array([(tinted & (np.abs((hue - h + 180) % 360 - 180) < 35)).mean() for h in HUES])


def _linear(rgb):
    c = np.asarray(rgb, float) / 255
    return np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)


def _brighter(rgb: np.ndarray, by: float) -> np.ndarray:
    c = np.clip(_linear(rgb) * by, 0, 1)
    return 255 * np.where(c > 0.0031308, 1.055 * c ** (1 / 2.4) - 0.055, 12.92 * c)


def _strips(x: Reading, solid: bool) -> tuple:
    """(weight, the railing's pixels, Lab of them, of what is above and of what is below, the plain part's, how much
    brighter even light is)."""
    _, _, tall, rail, _ = x.line
    cols = np.flatnonzero(NEAR)

    def strip(a, b):
        return x.picture[_rows(x, np.arange(a, max(b, a + 1)), cols), cols].reshape(-1, 3)

    parts = [strip(-rail / 2, tall * 0.9), strip(-tall, -1.5 * rail), strip(tall * 1.05, tall * 1.6)]
    plain = strip(tall * 0.2, tall * 0.8) if solid else strip(rail * 0.2, rail * 0.9)
    tints = [lab(p) for p in parts]
    light = np.clip(((PAVED + 16) / (np.median(tints[2][:, 0]) + 16)) ** 3, 1.0, MOST_LIGHT)
    return min(x.score, 20.0), parts[0], tints, plain, light


def _of_hue(seen: list[tuple], hue: float) -> list[np.ndarray]:
    """Per reading that has it, the railing's colour of that hue."""
    way, out = np.array([math.cos(hue), math.sin(hue)]), []
    for _, rgb, c, _, light in seen:
        u = _tint(c[0])
        size = np.hypot(*u.T)
        own = (u @ way > math.cos(math.radians(50)) * size) & (size > TINTED)
        if own.mean() > 0.08:
            strong = np.hypot(*c[0][:, 1:].T)
            out.append(_brighter(np.median(rgb[own & (strong >= np.percentile(strong[own], 70))], axis=0), light))
    return out


def colour_of(sides: list[list[Reading]], solid: bool = False) -> str | None:
    """The colour of a bridge's railings, as in even light: the hue they have and their surroundings have not, or the
    grey of the handrail (solid: of the wall). sides: each side's readings; one side can be in the sun and show it better
    than both together."""
    seen = [_strips(x, solid) for side in sides for x in side]
    if len(seen) < 2:
        return None
    first = len(sides[0])
    found, sure = [], 0.0
    for some, more in ((seen, 1.0), (seen[:first], 1.5), (seen[first:], 1.5)):
        if solid or len(some) < 2:
            continue
        total = sum(
            w * np.clip(_hues(c[0]) - np.maximum(_hues(c[1]), _hues(c[2])), -0.5, 0.5) for w, _, c, _, _ in some
        )
        over = total / sum(w for w, *_ in some) / NEEDS / more
        best = int(over.argmax())
        if over[best] > max(1.0, sure):
            hued = _of_hue(some, math.radians(HUES[best]))
            if len(hued) > 1:
                found, sure = hued, over[best]
    if len(found) < 2:
        found = [_brighter(np.median(plain, axis=0), light) for *_, plain, light in seen]
    found = np.array(found)
    bright = lab(found)[:, 0]
    rgb = np.median(found[bright >= np.percentile(bright, 50)], axis=0).round().astype(int)
    return "#{:02x}{:02x}{:02x}".format(*rgb)
