"""export/water.py: the water beside a stage, on ground made up here."""

from types import SimpleNamespace
from typing import get_args

import numpy as np
import pytest

from acr_map_generator.core.stage import WaterConfig
from acr_map_generator.export import far_sea
from acr_map_generator.export import water as w
from acr_map_generator.export.stage_ir import _water as _water_of_stage

SLOPE = 0.001  # of the river, along x


class _Ground:
    """A plain at 105 m with a river along x, 60 m wide round y = 0, at 100 m and falling, an island in it at x 300."""

    bounds, res = (-1000.0, -1000.0, 2000.0, 1000.0), 1.0

    def sample(self, x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        z = np.where(np.abs(y) < 30, 100.0 - SLOPE * x, 105.0)
        return np.where(np.hypot(x - 300, y) < 8, 102.0, z)


def _river(x0=-200.0, x1=900.0, half=30.0):
    return {"type": "Polygon", "coordinates": [[(x0, -half), (x1, -half), (x1, half), (x0, half), (x0, -half)]]}


def _line(x, bridged):
    """A road across the river at x."""
    y = np.arange(-200.0, 201.0, 2.0)
    return np.column_stack([np.full(len(y), x), y, np.full(len(y), 106.0)]), np.full(len(y), bridged)


def _water(shapes=None, x=500.0, bridged=True):
    return w.Water([_river()] if shapes is None else shapes, _Ground(), *_line(x, bridged), 150.0, 7.0)


def test_the_level_slopes_with_the_river_and_passes_over_the_island():
    at = np.array([360.0, 500.0, 640.0])
    assert _water().level_at(at, np.zeros(3)) == pytest.approx(100.0 - SLOPE * at, abs=0.06)
    assert _water(x=300.0).level_at(np.array([300.0]), np.zeros(1)) == pytest.approx(99.7, abs=0.06)


def test_the_bed_is_under_the_water_and_the_banks_and_islands_stay():
    g = w.WateredGround(_Ground(), _water(x=300.0), 1.5)
    x, y = np.array([350.0, 350.0, 300.0, 350.0]), np.array([0.0, 29.0, 0.0, 40.0])
    middle, shore, island, bank = g.sample(x, y)
    assert middle == pytest.approx(98.15, abs=0.1) and island == 102.0 and bank == 105.0
    assert middle < shore < 99.7


def test_the_ground_is_not_put_down_under_a_road_that_is_not_on_a_bridge():
    here = np.array([500.0]), np.array([0.0])
    assert w.WateredGround(_Ground(), _water(bridged=False), 1.5).sample(*here) >= _Ground().sample(*here)
    assert w.WateredGround(_Ground(), _water(), 1.5).sample(*here) < 98.3


@pytest.mark.parametrize("look", get_args(WaterConfig.model_fields["look"].annotation))
def test_the_surface_lies_at_the_level_over_all_the_water(look):
    water = _water()
    objects, meshes = w.build_objects(water, (400.0, 100.0), look)
    assert objects["instances_total"] == len(meshes) == len(objects["templates"])
    assert {t["acr_material"] for t in objects["templates"].values()} == {
        w.LOOKS["river" if look == "auto" else look][0]
    }
    assert all(t["decor"] and not t["bodies"][0]["shapes"] for t in objects["templates"].values())
    covered = 0.0
    for i in objects["instances"]:
        pos, _, tri, *_ = meshes[i["template"]]
        p = pos + i["transform"]["position"]
        e, n = p[:, 0] + 400.0, 100.0 - p[:, 2]
        assert p[:, 1] == pytest.approx(100.0 - SLOPE * e, abs=0.1)
        assert np.abs(n).max() <= 30.0 + w.BANK[1]
        a, b = pos[tri[:, 1]] - pos[tri[:, 0]], pos[tri[:, 2]] - pos[tri[:, 0]]
        up = np.cross(a, b)[:, 1]
        assert (up > 0).all()  # seen from above
        covered += up.sum() / 2
    assert water.area_m2 < covered < 1.3 * water.area_m2


def test_what_stands_in_the_water_and_on_an_island():
    water = _water(x=300.0)
    x, y = np.array([350.0, 300.0, 350.0]), np.array([0.0, 0.0, 45.0])
    assert water.covers(x, y, _Ground().sample(x, y)).tolist() == [True, False, False]


def test_no_water_without_shapes_nor_for_a_garden_pond():
    for shapes in ([], [_river(490.0, 500.0, 5.0)]):
        water = _water(shapes)
        assert w.build_objects(water, (0.0, 0.0), "river") == (None, {})
        here = np.array([495.0]), np.array([0.0])
        assert w.WateredGround(_Ground(), water, 1.5).sample(*here) == _Ground().sample(*here)


@pytest.mark.parametrize("shapes, on, wet", [([_river()], True, True), ([], True, False), ([_river()], False, False)])
def test_a_stage_has_its_water_by_default_and_its_own_ground_without_any(monkeypatch, shapes, on, wet):
    monkeypatch.setattr(w, "water_shapes", lambda area: (shapes, []))
    cl, bridged = _line(500.0, True)
    s = np.arange(len(cl)) * 2.0
    road = SimpleNamespace(
        s=s,
        cl=cl,
        hl=np.full(len(s), 3.0),
        hr=np.full(len(s), 3.0),
        props={"structures": [{"from_m": 0.0, "to_m": s[-1]}]},
    )
    water = WaterConfig() if on else WaterConfig(enabled=False)
    ground = _Ground()
    got, found = _water_of_stage(SimpleNamespace(config=SimpleNamespace(water=water), area=None), road, ground)
    assert (found is not None) == wet and (got is not ground) == wet


class _Coast:
    """The sea north of y = 0 at 1.2 m, a beach up to 105 m in the south, a river along x = 700 into the sea; nothing
    known beyond y = 100."""

    bounds, res = (-1000.0, -1000.0, 2000.0, 1000.0), 1.0

    def sample(self, x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        z = np.where(y > 0, 1.2, np.minimum(1.2 - y / 10.0, 105.0))
        z = np.where((np.abs(x - 700) < 15) & (y <= 0), 1.5, z)
        return np.where(y > 100, np.nan, z)


def _coast(line=((1500.0, 0.0), (-500.0, 0.0)), ground=None, away=60.0):
    x = np.arange(0.0, 1001.0, 2.0)
    cl = np.column_stack([x, np.full(len(x), -away), np.full(len(x), 8.0)])
    river = {"type": "Polygon", "coordinates": [[(685, -400), (715, -400), (715, 0), (685, 0), (685, -400)]]}
    shore = [{"type": "LineString", "coordinates": [[*p, 0.0] for p in line]}]
    return w.Water([river], ground or _Coast(), cl, np.full(len(x), True), 250.0, 7.0, shore)


def test_the_sea_is_on_the_left_of_the_shore_line_and_flat():
    east_to_west = _coast(((-500.0, 0.0), (1500.0, 0.0)))
    x, y = np.array([300.0, 300.0, 300.0, 700.0]), np.array([50.0, 150.0, -20.0, -100.0])
    assert east_to_west.covers(x, y, _Coast().sample(x, y)).tolist() == [True, True, False, True]
    assert east_to_west.level_at(x[:2], y[:2]) == pytest.approx(1.2)
    assert w.WateredGround(_Coast(), east_to_west, 1.5).sample(x[:2], y[:2]) == pytest.approx(-0.3, abs=0.01)
    other_way = _coast()
    assert other_way.covers(x[:1], y[:1], _Coast().sample(x[:1], y[:1])).tolist() == [False]


def test_the_sea_and_the_river_have_each_their_look():
    water = _coast(((-500.0, 0.0), (1500.0, 0.0)))
    objects, meshes = w.build_objects(water, (0.0, 0.0), "auto")
    seen = {}
    for i in objects["instances"]:
        north = -(meshes[i["template"]][0][:, 2] + i["transform"]["position"][2])
        seen.setdefault(objects["templates"][i["template"]]["acr_material"], []).append(north)
    sea, river = (np.concatenate(seen[w.LOOKS[k][0]]) for k in ("sea", "river"))
    assert sea.min() >= -w.BANK[1] - w.CELL and river.max() <= w.BANK[1] + w.CELL
    for look in ("sea", "river"):
        objects, _ = w.build_objects(water, (0.0, 0.0), look)
        assert {t["acr_material"] for t in objects["templates"].values()} == {w.LOOKS[look][0]}


def test_a_beach_at_low_tide_has_no_level_of_its_own():
    assert w.flat_level(np.linspace(-3.0, 6.0, 500)) == w.SEA_LEVEL
    assert w.flat_level(np.r_[np.linspace(-3.0, 6.0, 500), np.full(200, -1.3)]) == pytest.approx(-1.3)
    assert w.flat_level(np.full(5, np.nan), 2.0) == 2.0


def test_a_scrap_of_sea_on_a_hill_stays_dry():
    class Hill(_Coast):
        def sample(self, x, y):
            return np.where(np.asarray(y) < -150, 30.0, super().sample(x, y))

    scrap = [(290.0, -220.0), (310.0, -220.0), (310.0, -200.0), (290.0, -200.0), (290.0, -220.0)]
    x = np.arange(0.0, 1001.0, 2.0)
    cl = np.column_stack([x, np.full(len(x), -60.0), np.full(len(x), 8.0)])
    shore = [{"type": "LineString", "coordinates": p} for p in ([(-500.0, 0.0), (1500.0, 0.0)], scrap)]
    water = w.Water([], Hill(), cl, np.full(len(x), True), 250.0, 7.0, shore)
    here = np.array([300.0]), np.array([-210.0])
    assert water.sea[tuple(int(v[0]) for v in ((water.y1 - here[1]) // w.CELL, (here[0] - water.x0) // w.CELL))]
    assert not water.covers(*here, Hill().sample(*here))[0]


class _Offshore(_Coast):
    """Further out, the coast with a low marsh behind a dune, and nothing known at sea."""

    bounds, res = (-4000.0, -4000.0, 5000.0, 5000.0), 25.0

    def sample(self, x, y):
        return np.where(np.asarray(y) < -1000, 1.3, super().sample(x, y))


def test_the_sea_goes_on_as_far_as_the_distant_ground():
    water = _coast(((-500.0, 0.0), (1500.0, 0.0)))
    far = far_sea.FarSea(water, _Offshore())
    x, y = np.array([300.0, -3000.0, 300.0, 300.0]), np.array([4000.0, 3000.0, -400.0, -2000.0])
    z = _Offshore().sample(x, y)
    assert far.lowered(x, y, z) == pytest.approx([1.2 - far_sea.UNDER] * 2 + [41.2, 1.3])  # the marsh is no sea
    objects, meshes = w.build_objects(water, (0.0, 0.0), "auto", far)
    near, _ = w.build_objects(water, (0.0, 0.0), "auto")
    (one,) = objects["instances"][len(near["instances"]) :]
    assert one["transform"]["position"] == pytest.approx([500.0, 1.2, 60.0], abs=2.0)
    assert objects["templates"][one["template"]]["acr_material"] == w.LOOKS["sea"][0]
    cells = np.kron(water.blocks, w.BLOCK)
    pos, _, tri, *_ = meshes[one["template"]]
    middle = (pos[tri[::2]].mean(axis=1) + one["transform"]["position"])[:, [0, 2]]
    r, c = ((water.y1 + middle[:, 1]) // w.CELL).astype(int), ((middle[:, 0] - water.x0) // w.CELL).astype(int)
    on = (r >= 0) & (r < cells.shape[0]) & (c >= 0) & (c < cells.shape[1])
    assert not cells[r[on], c[on]].any()  # not over the water beside the road


def test_a_sea_out_of_the_corridor_is_seen_all_the_same():
    water = _coast(((-500.0, 0.0), (1500.0, 0.0)), away=900.0)
    assert not water.sea.any()
    far = far_sea.FarSea(water, _Offshore())
    assert far.level == pytest.approx(1.2) and far.surface.any()
    objects, _ = w.build_objects(water, (0.0, 0.0), "auto", far)
    assert w.LOOKS["sea"][0] in {t["acr_material"] for t in objects["templates"].values()}


def test_ground_flown_at_high_tide_is_sea_and_an_island_is_not():
    class Tides(_Offshore):
        def sample(self, x, y):
            x, y = np.asarray(x), np.asarray(y)
            z = np.where((np.abs(x - 1000) < 200) & (np.abs(y - 3000) < 200), 4.0, super().sample(x, y))
            return np.where((np.abs(x + 1000) < 200) & (np.abs(y - 3000) < 200), 25.0, z)

    far = far_sea.FarSea(_coast(((-500.0, 0.0), (1500.0, 0.0))), Tides())
    x, y = np.array([1000.0, -1000.0]), np.array([3000.0, 3000.0])
    assert far.lowered(x, y, np.array([4.0, 25.0])) == pytest.approx([1.2 - far_sea.UNDER, 25.0])
