"""Stop and give-way lines read in the aerial photo, anywhere on a junction's surface.

Both are 0.5 m wide and lie across an arm of the junction; a give-way line is broken every 0.5 m. The strongest ridge in the
picture is walked along both ways, then taken out, and so on (candidates). Those that are wide paint across an arm are kept
(across_arms), without what looks like one: kerbs, the edge of the road, the marks of a speed hump, the stage's own centre
line (believed).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.ndimage import gaussian_filter1d, uniform_filter1d

from ..core.curve import resample
from .paint_crossings import ANGLES, Filters
from .paint_lines import STEP, WIDTH, wear_of
from .paint_road import Junction

AROUND = 26.0  # m around the junction
WIDE = 0.5  # m across a stop or give-way line
BROKEN = 0.17  # share of its paint that beats every metre: over it, a give-way line
SURE_BEAT = 0.22  # a beat nothing but a give-way line has
LEAST = 9.0  # brightness over both sides (0-255) worth a look


@dataclass
class Bar:
    a: np.ndarray
    b: np.ndarray
    over: float  # its paint over the ground beside it (0-255): the mean, and `top` its clear parts
    top: float
    dark: float  # the ground beside
    differ: float  # between both sides
    uneven: float
    beat: float  # every metre
    filled: float
    arms: list[tuple]  # [(m from its end to the arm, how much it runs along it, 0-1; the arm's number)], nearest first
    arm: tuple | None = None  # the one it lies across: the last two
    stub: bool = False  # a centre line starts from it
    edge: bool = False  # it lies along the edge of the stage's road
    wide: float = 0.0
    way: np.ndarray = field(init=False)

    def __post_init__(self) -> None:
        self.long = float(np.hypot(*(self.b - self.a)))
        self.way = (self.b - self.a) / self.long
        self.across = np.array([-self.way[1], self.way[0]])

    @property
    def middle(self) -> np.ndarray:
        return (self.a + self.b) / 2

    @property
    def wear(self) -> int:
        return wear_of(self.top / max(self.dark, 40))

    def like(self, o: Bar) -> bool:
        """Whether it is the other one, seen again."""
        m = self.middle - o.a
        same_way = abs((self.b - self.a) @ o.way) / self.long > 0.93
        return abs(m @ o.across) < 0.9 and -0.8 < m @ o.way < o.long + 0.8 and same_way


def bar_filters() -> Filters:
    r = np.arange(-12, 13) * STEP
    x, y = np.meshgrid(r, -r)
    out = []
    for t in ANGLES:
        u, v = x * np.cos(t) + y * np.sin(t), -x * np.sin(t) + y * np.cos(t)
        for off, wide in ((0.0, 0.17), (0.85, 0.2), (-0.85, 0.2)):
            q = np.exp(-((u / 1.1) ** 2) / 2 - ((v - off) / wide) ** 2 / 2)
            out.append(q / q.sum())
    return Filters(np.array(out))


def _profile(photos, p, d, t) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The brightness along a line through p, and 0.85 m to both sides of it."""
    n = np.array([-d[1], d[0]])
    v = np.nan_to_num(photos.white(p + t[:, None, None] * d + np.array([-0.15, 0, 0.15, 0.85, -0.85])[:, None] * n))
    return v[:, :3].max(1), v[:, 3], v[:, 4]


def _grow(on: np.ndarray, start: int, way: int) -> int:
    """The last place `on` from start, over gaps of 9 at most."""
    end, gap, i = start, 0, start
    while 0 <= i < len(on) and gap <= 9:
        end, gap = (i, 0) if on[i] else (end, gap + 1)
        i += way
    return end


def candidates(j: Junction, points, white, on, photos, filters: Filters) -> list[Bar]:
    """Every painted ridge of 2.2 to 18 m on the junction. points, white: a picture of it (Photos.grid); on: its pixels
    on the road."""
    g = np.nan_to_num(white)
    best, which = np.zeros(g.shape), np.zeros(g.shape, int)
    answers = filters(g)
    for k in range(len(ANGLES)):
        middle, left, right = next(answers), next(answers), next(answers)
        s = middle - np.maximum(left, right)
        w = s > best
        best[w], which[w] = s[w], k
    left = best * on
    arms = [resample(a.line, 0.5)[1] for a in j.arms]
    out: list[Bar] = []
    for _ in range(70):
        y, x = np.unravel_index(left.argmax(), left.shape)
        if left[y, x] < LEAST:
            break
        p, d = _straighten(points[y, x], ANGLES[which[y, x]], photos)
        t = np.arange(-15, 15.01, 0.1)
        ridge, s1, s2 = _profile(photos, p, d, t)
        over = gaussian_filter1d(ridge - np.maximum(s1, s2), 1)
        on_line = over > 0.4 * np.percentile(over[130:171], 85)
        lo, hi = _grow(on_line, 150, -1), _grow(on_line, 150, 1)
        # its strength over all of it; its weak ends go
        strong = uniform_filter1d((over > 0.4 * np.percentile(over[lo : hi + 1], 80)).astype(float), 11) > 0.35
        strong = np.flatnonzero(strong[lo : hi + 1]) + lo
        if len(strong) < 10:
            left[max(y - 4, 0) : y + 5, max(x - 4, 0) : x + 5] = 0
            continue
        strong = max(np.split(strong, np.flatnonzero(np.diff(strong) > 9) + 1), key=len)
        lo, hi = int(strong[0]), int(strong[-1])
        a, b, long = p + d * t[lo], p + d * t[hi], (hi - lo) * 0.1
        q = points - a
        u, v = q @ d, q @ np.array([-d[1], d[0]])
        left[(np.abs(v) < 0.8) & (u > -0.6) & (u < long + 0.6)] = 0
        left[max(y - 2, 0) : y + 3, max(x - 2, 0) : x + 3] = 0
        if 2.2 <= long <= 18:
            k = slice(lo, hi + 1)
            out.append(_bar(a, b, over[k], s1[k], s2[k], arms))
    return out


def _straighten(p, angle, photos) -> tuple[np.ndarray, np.ndarray]:
    """The line near p with the most paint: a point of it and its direction."""
    a = angle + np.radians(np.arange(-9, 9.1, 1.5))
    t, aside = np.arange(-3, 3.01, 0.1), np.arange(-0.3, 0.31, 0.1)
    d = np.stack([np.cos(a), np.sin(a)], axis=1)
    n = np.stack([-d[:, 1], d[:, 0]], axis=1)
    # (line, place along it, angle, the ridge and both its sides): read once, 0.05 m apart across
    off = np.arange(-1.15, 1.151, 0.05)
    v = np.nan_to_num(photos.white(p + t[:, None, None, None] * d[:, None] + off[:, None] * n[:, None]))
    at = lambda o: v[:, :, int(round((o + 1.15) / 0.05))]  # noqa: E731
    over = [
        np.maximum.reduce([at(o - 0.15), at(o), at(o + 0.15)]) - np.maximum(at(o - 0.85), at(o + 0.85)) for o in aside
    ]
    score = np.clip(over, 0, 60).mean(axis=1)
    o, k = np.unravel_index(score.argmax(), score.shape)
    return p + aside[o] * n[k], d[k]


def _bar(a, b, over, s1, s2, arms) -> Bar:
    long = np.hypot(*(b - a))
    d, mid = (b - a) / long, (a + b) / 2
    lies = []
    for k, line in enumerate(arms):
        far = np.hypot(*(line - mid).T)
        i = int(far.argmin())
        way = line[min(i + 2, len(line) - 1)] - line[max(i - 2, 0)]
        lies.append((float(far[i] - long / 2), float(abs(d @ way) / max(np.hypot(*way), 1e-9)), k))
    wave = over - gaussian_filter1d(over, 6)
    x = np.arange(len(over)) * 0.1
    beat = max(abs((wave * np.exp(2j * np.pi * x / p)).mean()) * 2 for p in (0.9, 0.95, 1.0, 1.05, 1.1))
    top, sides = float(np.percentile(over, 80)), np.r_[s1, s2]
    return Bar(
        a, b, float(over.mean()), top, float(np.median(sides)), float(abs(np.median(s1) - np.median(s2))),
        float(sides.std()), float(beat / max(over.mean(), 1)), float((over > 0.35 * top).mean()),
        sorted(lies),
    )  # fmt: skip


def _paint_width(bar: Bar, photos) -> float:
    """m of full paint across it."""
    t, v = np.arange(0.3, bar.long - 0.2, 0.1), np.arange(-1.2, 1.21, 0.1)
    p = np.nanmean(photos.white(bar.a + t[:, None, None] * bar.way + v[None, :, None] * bar.across), 0)
    ground = np.interp(v, [-1.2, 1.2], [p[:4].mean(), p[-4:].mean()])
    return float(np.clip((p - ground)[np.abs(v) < 0.75], 0, None).sum() * 0.1 / max(ground.mean(), 40))


def _crossed_arm(bar: Bar) -> tuple | None:
    """The arm the line lies across. One along the stage's edge may meet its side road at a slant, or a give-way line be
    seen in part only."""
    slack, slant = 2.5, 0.8
    if bar.edge:
        slack, slant = (5.0 if bar.beat >= SURE_BEAT else 2.5), 0.95
    return next(((along, k) for far, along, k in bar.arms if far < slack and along < slant), None)


def _clean(bar: Bar) -> bool:
    """Whether the ground beside is asphalt on both sides; along the stage's edge clear paint may have a verge or a shadow
    beside it, and a give-way line's beat tells it from anything else."""
    if bar.edge and (bar.over >= 40 or bar.beat >= SURE_BEAT):
        return bar.uneven <= 30 and bar.differ <= 36
    return bar.uneven <= 16 and bar.differ <= 22


def across_arms(found: list[Bar], photos, road, crossings) -> tuple[list[Bar], list[tuple]]:
    """(the wide lines across an arm, the thin centre lines that start at one: [(a, b, wear)])."""
    clean = []
    for bar in found:
        p = np.linspace(bar.a, bar.b, 20)
        filled = bar.filled >= (0.65 if bar.beat >= SURE_BEAT else 0.8)
        if filled and bar.dark < 190 and not any(c.holds(p, 0.6).mean() > 0.3 for c in crossings):
            bar.wide, bar.edge = _paint_width(bar, photos), road.beside_edge(bar.a, bar.b)
            bar.arm = _crossed_arm(bar)
            if _clean(bar):
                clean.append(bar)
    wide = []
    for bar in sorted(clean, key=lambda q: -q.wide * min(q.long, 8)):
        enough = bar.wide >= (0.11 if bar.beat >= BROKEN else 0.17) and bar.over >= 26 and bar.long >= 2.6
        if bar.arm and enough and not any(bar.like(o) or o.like(bar) for o in wide):
            wide.append(bar)
    thin: list[Bar] = []
    for bar in sorted(clean, key=lambda q: -q.long * q.over):
        if not 0.04 <= bar.wide <= 0.2 or bar.over < 16 or bar.long < 2.4 or bar.beat >= 0.3:
            continue
        for o in wide:
            end = min((bar.a, bar.b), key=lambda p: abs((p - o.a) @ o.across)) - o.a  # noqa: B023
            touches = abs(end @ o.across) < 1.3 and -1.2 < end @ o.way < o.long + 1.2
            if touches and abs(bar.way @ o.way) <= 0.72 and not any(bar.like(t) or t.like(bar) for t in thin):
                o.stub = True
                thin.append(bar)
                break
    return wide, [(bar.a, bar.b, bar.wear) for bar in thin]


def believed(bar: Bar, j: Junction, road, centre, crossings) -> bool:
    """Whether a wide line across an arm is a stop or give-way line. centre: a tree over the stage's centre line as read
    and its points."""
    t = bar.a + np.linspace(0.1, 0.9, 9)[:, None] * bar.long * bar.way
    inside = min(road.on(t + s * bar.across, 0.2).mean() for s in (-1.0, 1.0))
    give_way = bar.beat >= BROKEN and bar.long > 4.7
    if inside < (0.6 if give_way else 0.5 if bar.over >= 60 else 0.7) or bar.wide > 0.6:
        return False  # the road's edge
    tree, line = centre
    far, i = tree.query(bar.middle)
    way = line[min(i + 3, len(line) - 1)] - line[max(i - 3, 0)]
    along = abs(way @ bar.way) / max(np.hypot(*way), 1e-9)
    if far < 1.1 and along > 0.94 and bar.beat < SURE_BEAT:
        return False  # the stage's centre line
    if (
        not give_way
        and not bar.stub
        and (bar.wide > (0.5 if bar.over >= 50 else 0.45) or bar.wide > 0.42 and bar.long > 8.5)
    ):
        return False  # a kerb
    over_centre = far < bar.long / 2 + 0.3 and along < 0.6
    through = bar.arm[1] in j.through
    crossing = min((float(np.hypot(*(c.bands.reshape(-1, 2) - bar.middle).T).min()) for c in crossings), default=99.0)
    if not bar.stub:  # the marks of a speed hump
        if over_centre and not give_way and not j.arms[bar.arm[1]].route:
            return False
        if over_centre and (crossing < 3.6 or through):
            return False
        if not give_way and (crossing < 2.5 or through and crossing < 9):
            return False
    if give_way:
        return True
    clear = bar.stub or bar.over >= 40
    if bar.over < (30 if bar.stub else 38) or bar.wide < (0.22 if clear else 0.25 if bar.long > 8 else 0.235):
        return False
    if not bar.edge and bar.arm[0] > (0.72 if bar.stub else 0.5):
        return False
    return bar.long >= (2.6 if bar.stub or bar.over >= 60 else 3.3) and (bar.long >= 3.3 or bar.beat <= 0.14)


def draw(bar: Bar, photos) -> list[tuple]:
    """The line as marks: one bar, or the give-way line's blocks where the photo has them."""
    if bar.beat < BROKEN:
        return [("stop", np.array([bar.a, bar.b]), WIDE, bar.wear)]
    t = np.arange(0, bar.long, 0.05)
    y = photos.white(bar.a + t[:, None, None] * bar.way + np.array([-0.1, 0.1])[:, None] * bar.across).max(1)
    y = np.nan_to_num(y)
    y = y - gaussian_filter1d(y, 12)
    lit = lambda h: ((t - h) % 1) < WIDE  # noqa: E731
    phase = max(np.arange(0, 1, 0.05), key=lambda h: y[lit(h)].mean() - y[~lit(h)].mean())
    at = [w for w in np.arange(phase - 1, bar.long, 1.0) if w > -0.2 and w + WIDE < bar.long + 0.25]
    return [("give way", bar.a + np.array([[w], [w + WIDE]]) * bar.way, WIDE, bar.wear) for w in at]


def draw_thin(stubs: list[tuple]) -> list[tuple]:
    return [("side centre", np.array([a, b]), WIDTH, wear) for a, b, wear in stubs]
