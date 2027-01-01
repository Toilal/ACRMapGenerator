"""export/water.py: the water beside a stage, on ground made up here."""

from types import SimpleNamespace
from typing import get_args

import numpy as np
import pytest

from acr_map_generator.core.stage import WaterConfig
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
    assert {t["acr_material"] for t in objects["templates"].values()} == {w.LOOKS[look][0]}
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
    monkeypatch.setattr(w, "water_shapes", lambda area: shapes)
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
