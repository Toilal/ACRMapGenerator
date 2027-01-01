"""process/bridge_guards.py: what stands at a bridge's edges, from points made up here."""

import numpy as np
import pytest

from acr_map_generator.process import bridge_guards as bg

LONG, EDGE, PAVED = 60.0, 5.2, 0.12


def _side(height, *, top_m=0.1, per_m=3, every=0.0, noise=0.0):
    """(s, out, z) of one side: road to 3.6 m, a pavement to the edge, and what stands there."""
    rng = np.random.default_rng(1)
    n = int(LONG * EDGE * 15)
    s, out = rng.uniform(0, LONG, n), rng.uniform(0, EDGE, n)
    z = np.where(out > 3.6, PAVED, 0.0) + rng.normal(0, 0.01, n)
    m = int(LONG * per_m)
    gs = rng.uniform(0, LONG, m)
    keep = gs >= every
    top = PAVED + height + rng.normal(0, 0.01, m) + noise * np.sin(gs / 4)
    return (
        np.r_[s, gs[keep]],
        np.r_[out, (EDGE - 0.2 + rng.uniform(-top_m / 2, top_m / 2, m))[keep]],
        np.r_[z, top[keep]],
    )


def test_an_open_railings_height_is_over_its_pavement():
    g = bg.measure(*_side(1.05), 0.0, LONG)
    assert g.height_m == pytest.approx(1.05, abs=0.03) and not g.wall


def test_a_wall_gives_back_more_points_from_a_wider_top():
    assert bg.measure(*_side(0.85, top_m=0.5, per_m=9), 0.0, LONG).wall
    assert not bg.measure(*_side(0.85, top_m=0.1, per_m=9), 0.0, LONG).wall  # a flat handrail
    assert not bg.measure(*_side(0.85, top_m=0.5, per_m=2), 0.0, LONG).wall
    assert not bg.measure(*_side(1.2, top_m=0.5, per_m=9), 0.0, LONG).wall  # a girder


@pytest.mark.parametrize("wrong", [{"height": 1.9}, {"height": 1.05, "noise": 0.3}, {"height": 1.05, "every": 40.0}])
def test_what_is_not_a_guard_all_along_is_not_measured(wrong):
    """Too high, uneven, or only along a third of the bridge."""
    assert bg.measure(*_side(**wrong), 0.0, LONG) is None


def test_nothing_without_points_or_on_a_culvert():
    none = np.zeros(0)
    assert bg.measure(none, none, none, 0.0, LONG) is None
    assert bg.measure(*_side(1.05), 0.0, 6.0) is None


def _wall(from_m, to_m, high=0.8, out_m=5.0, seed=2, per_m=9, over=0):
    rng = np.random.default_rng(seed)
    n = int((to_m - from_m) * per_m)
    s, out = rng.uniform(from_m, to_m, n), out_m + rng.uniform(-0.25, 0.25, n)
    z = high + rng.normal(0, 0.01, n)
    m = n * over
    return np.r_[s, rng.uniform(from_m, to_m, m)], np.r_[out, np.full(m, out_m)], np.r_[z, np.full(m, high + 1.0)]


def _joined(*parts):
    return tuple(np.concatenate(p) for p in zip(*parts, strict=True))


ON_BRIDGE = bg.Guard(100.0, 120.0, 0.8, True, 5.0, 0.0)


def test_a_guard_goes_on_past_the_bridge_as_far_as_it_is_seen():
    g = bg.followed(ON_BRIDGE, *_joined(_wall(60, 160), _wall(20, 180, high=0.0, seed=3)))
    assert g.from_m == pytest.approx(60, abs=4.1) and g.to_m == pytest.approx(160, abs=4.1)
    assert g._replace(from_m=100.0, to_m=120.0) == ON_BRIDGE


def test_a_guard_is_followed_over_a_short_gap_only():
    g = bg.followed(ON_BRIDGE, *_joined(_wall(100, 124), _wall(128, 148), _wall(70, 88)))
    assert (g.from_m, g.to_m) == (100.0, pytest.approx(148, abs=0.5))


@pytest.mark.parametrize("beyond", [{"high": 1.3}, {"out_m": 6.2}, {"per_m": 2}, {"over": 1}])
def test_what_is_not_the_same_guard_is_not_followed(beyond):
    """Another height, further out, a few points only, or under a hedge."""
    g = bg.followed(ON_BRIDGE, *_joined(_wall(100, 120), _wall(120, 160, **beyond)))
    assert (g.from_m, g.to_m) == (100.0, 120.0)
