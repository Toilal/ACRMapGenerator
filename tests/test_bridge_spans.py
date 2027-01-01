"""process/bridge_spans.py and export/bridge_under.py: what carries a bridge, from points made up here."""

import numpy as np
import pytest

from acr_map_generator.export import bridge_under as bu
from acr_map_generator.process import bridge_spans as bs

DEPTH, FACE = 8.0, 5.0
RNG = np.random.default_rng


def _depth(s):
    """m down to the river, the banks rising to the road over the last 10 m of a bridge from 0 to 100 m."""
    return np.interp(s, [0, 10, 90, 100], [0.0, DEPTH, DEPTH, 0.0])


def _pier(at, wide=1.5, n=30, sides=(1, -1), top=2.0):
    r = RNG(int(at))
    s, z = r.uniform(at - wide / 2, at + wide / 2, n), -r.uniform(top, DEPTH - 1, n)
    return s, np.resize(sides, n) * (FACE + r.normal(0, 0.05, n)), z


def _arched(a, b, crown=1.5, foot=6.5, seen=lambda t: np.abs(t) > 0.3):
    """The wall over an arch, hit down to its edge."""
    r = RNG(int(a))
    t = r.uniform(-1, 1, 500)
    t = t[seen(t)]
    edge = crown + (foot - crown) * np.abs(t) ** 2
    down = np.where(r.random(len(t)) < 0.5, edge, r.uniform(1.2, np.maximum(edge, 1.3)))
    return (a + b) / 2 + t * (b - a) / 2, np.resize((1, -1), len(t)) * FACE, -down


def _bush(at):
    r = RNG(int(at))
    return r.uniform(at - 4, at + 4, 150), r.uniform(3, 10, 150), -r.uniform(4, DEPTH - 1, 150)


def _tree(at):
    r = RNG(int(at))
    return r.uniform(at - 1, at + 1, 200), r.uniform(4, 9, 200), -r.uniform(1.3, DEPTH - 1, 200)


def _measured(*parts, guards=(5.0, 5.0)):
    return bs.measure(*(np.concatenate(p) for p in zip(*parts, strict=True)), _depth, guards, 0.0, 100.0)


def test_piers_stand_where_points_come_down_in_the_faces():
    b = _measured(_pier(30), _pier(50, sides=(1,)), _pier(75))
    assert [(p + q) / 2 for p, q in b.piers] == pytest.approx([30, 50, 75], abs=0.4)
    assert b.out_m == pytest.approx((FACE, FACE), abs=0.1) and not b.arches


def test_a_pier_few_points_show_is_found_by_the_others_distance():
    others = [_pier(20), _pier(40), _pier(80)]
    assert len(_measured(*others, _pier(60, n=2)).piers) == 4
    assert len(_measured(*others).piers) == 3
    assert len(_measured(*others, _pier(66, n=2)).piers) == 3


@pytest.mark.parametrize("thing", [_bush, _tree])
def test_what_grows_by_a_bridge_is_no_pier(thing):
    assert _measured(thing(50)) is None


def test_the_lowest_points_draw_the_arches():
    b = _measured(_arched(14, 50), _arched(50, 86))
    assert len(b.piers) == 1 and sum(b.piers[0]) / 2 == pytest.approx(50, abs=1)
    for arch, middle in zip(b.arches, (32, 68), strict=True):
        assert (arch.from_m + arch.to_m) / 2 == pytest.approx(middle, abs=3)
        assert arch.under(np.array([middle]))[0] == pytest.approx(1.5, abs=0.5)


def test_nothing_is_looked_for_under_a_short_or_low_bridge():
    s, lat, z = _pier(50)
    assert bs.measure(s, lat, z, _depth, (5.0, 5.0), 42.0, 58.0) is None
    assert bs.measure(s, lat, z / 5, lambda x: _depth(x) / 5, (5.0, 5.0), 0.0, 100.0) is None


class _River:
    bounds, res = (-500.0, -500.0, 500.0, 500.0), 1.0

    def sample(self, x, y):
        return 100.0 - _depth(np.asarray(x, float))


def _built(spans, style=None, s0=-50.0):
    s = np.arange(-50.0, 151.0)
    cl = np.column_stack([s, np.zeros(len(s)), np.full(len(s), 100.0)])
    half = np.full(len(s), 3.5)
    return bu.build_objects([spans], [style], cl, (half, half), np.zeros(len(s)), s, _River(), (0.0, 0.0), s0, 150.0)


ARCHED = bs.Spans(
    0.0, 100.0, (5.0, 5.0), [(49.0, 51.0)], [bs.Arch(10.0, 49.0, 1.5, 6.0, 2.0), bs.Arch(51.0, 90.0, 1.5, 6.0, 2.0)]
)


def test_the_arches_are_in_the_parapets_stone_and_open_under_their_edge():
    objects, meshes = _built(ARCHED, "dark_stone")
    (name, (pos, nrm, tri, material, uv)) = next(iter(meshes.items()))
    p = pos + objects["instances"][0]["transform"]["position"]
    assert objects["templates"][name]["acr_material"] == bu.WALLS["dark_stone"].material
    assert material == "parapet_dark_stone" and len(uv) == len(pos)
    assert p[np.abs(p[:, 0] - 29.5) < 1.1][:, 1].min() == pytest.approx(98.5, abs=0.1)
    assert p[:, 1].min() == pytest.approx(100 - DEPTH - bu.FOOT, abs=0.01)
    assert np.abs(p[:, 2]).max() == pytest.approx(5.0 + bu.PROUD, abs=0.01)
    a, b, c = (pos[tri[:, i]] for i in range(3))
    assert (np.einsum("ij,ij->i", np.cross(b - a, c - a), nrm[tri[:, 0]]) > -1e-6).all()


def test_piers_alone_are_concrete_and_stay_under_the_deck():
    objects, meshes = _built(ARCHED._replace(arches=[]), "light_stone")
    (pos, *_, material, _), place = next(iter(meshes.values())), objects["instances"][0]["transform"]["position"]
    assert material == "parapet_concrete"
    assert (pos + place)[:, 1].max() < 100 - bs.DECK_M + 0.1
    assert _built(ARCHED, s0=20.0) == (None, {})
