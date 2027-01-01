"""The look of a bridge's railings, read in street photos drawn here (process/railing_photos.py, bridge_photos.py), and
where the photos come from (sources/streetphoto/panoramax.py)."""

import io
import json
import math
from functools import lru_cache
from types import SimpleNamespace

import numpy as np
import pytest
import requests
from PIL import Image

from acr_map_generator import pipeline
from acr_map_generator.core import credits, manifest, registry
from acr_map_generator.core.area import Area
from acr_map_generator.core.registry import StreetPhoto
from acr_map_generator.process import bridge_photos as bp
from acr_map_generator.process import railing_photos as rp
from acr_map_generator.process.bridge_guards import Guard
from acr_map_generator.sources.streetphoto import panoramax

CAMERA, AWAY, HIGH = 2.1, 4.0, 1.05
GREEN, GREY = (52, 120, 74), (150, 150, 150)


def _what_is_there(style, color, along, z):
    """(colour, whether solid) of a railing at some places of its plane."""
    spot = np.zeros((*along.shape, 3))
    spot[:] = color
    shade = 1 + 0.06 * np.sin(along * 2.1)[..., None]
    bar = (along % 0.125) < 0.035
    top = (z > HIGH - 0.07) & (z < HIGH)
    rails = top.copy()
    for at in (0.3, 0.62):
        rails |= np.abs(z - at) < 0.06
    low = z < 0.45
    solid = {
        "bars": top | bar & (z < HIGH),
        "rails": rails | ((along % 2.0) < 0.12) & (z < HIGH),
        "wall_bars": top | low | bar & (z < HIGH),
        "wall": z < HIGH,
        "guarded": top | bar & (z < HIGH) | (z > 0.35) & (z < 0.68),
    }[style]
    if style == "wall_bars":
        spot[low] = (176, 170, 160)
    if style == "guarded":
        spot[(z > 0.35) & (z < 0.68)] = (205, 206, 208)
    return np.clip(spot * shade, 0, 255), solid & (z > 0)


@lru_cache
def photo(style="bars", color=GREY, moved=0.0, aside=0.0, turned=0.0, camera=CAMERA):
    """A 360° photo on a bridge with the same railing on both sides: sky, far hills, the road, a pavement."""
    h, w = 1024, 2048
    az = ((np.arange(w) + 0.5) / w - 0.5) * 2 * np.pi + math.radians(turned)
    el = (0.5 - (np.arange(h) + 0.5) / h) * np.pi
    az, el = np.meshgrid(az, el)
    ahead, right, up = np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)
    rng = np.random.default_rng(3)
    out = np.where((up > 0.03)[..., None], (196, 208, 222), (104, 112, 100)).astype(float)
    down = np.where(up < 0, camera / np.maximum(-up, 1e-6), np.inf)
    across = right * down
    half = AWAY + np.where(right > 0, -aside, aside)
    ground = (np.abs(across) < half) & np.isfinite(down)
    out[ground] = (118, 116, 114)
    d = half / np.maximum(np.abs(right), 1e-6)
    spot, solid = _what_is_there(style, color, ahead * d + moved + 500.0, camera + up * d)
    seen = solid & (d < 60)
    out[seen] = spot[seen]
    out += rng.normal(0, 2.0, out.shape)
    return out.clip(0, 255).astype(np.uint8)


def readings(style, color=GREY, n=3, camera=CAMERA, **k):
    got = []
    for i in range(n):
        im = photo(style, color, moved=i * 7.3, aside=0.3, camera=camera, **k)
        sides = (("left", -1, AWAY + 0.3), ("right", 1, AWAY - 0.3))
        got.append({name: rp.look_for(rp.upright(im, 0.0, sg), away, HIGH) for name, sg, away in sides})
    rp.settle(got)
    return {name: [x[name] for x in got if x[name].found] for name in ("left", "right")}


OPEN = {"left": False, "right": False}


@pytest.fixture(scope="module")
def green_bars():
    return readings("bars", GREEN)


def test_a_railing_is_found_where_it_stands(green_bars):
    assert all(len(v) == 3 for v in green_bars.values())
    for x in green_bars["left"]:
        assert x.camera == pytest.approx(CAMERA, abs=0.12)
        assert x.away * x.line[4] == pytest.approx(AWAY + 0.3, abs=0.3)


def test_upright_bars_and_their_colour(green_bars):
    look = rp.looks(green_bars, OPEN)
    assert {v.style for v in look.values()} == {"bars"} and look["left"].photos == 6
    r, g, b = bytes.fromhex(look["left"].color[1:])
    assert g > 1.3 * r and g > 1.15 * b


@pytest.mark.parametrize("style", ["rails", "wall_bars", "guarded"])
def test_the_other_open_railings(style):
    look = rp.looks(readings(style), OPEN)["left"]
    assert look.style == style
    assert (look.wall_m == pytest.approx(0.45, abs=0.1)) if style == "wall_bars" else look.wall_m is None
    r, g, b = bytes.fromhex(look.color[1:])
    assert max(r, g, b) - min(r, g, b) < 20  # grey


def test_a_wall_is_the_point_clouds_to_tell():
    seen = readings("wall", (190, 180, 160))
    assert rp.looks(seen, {"left": True, "right": True})["left"].style == "wall"


def test_a_side_that_does_not_tell_looks_as_the_other(green_bars):
    look = rp.looks({"left": [], "right": green_bars["right"]}, OPEN)
    assert look["left"].style == look["right"].style == "bars"
    apart = rp.looks({"left": [], "right": green_bars["right"]}, {"left": True, "right": False})
    assert apart["left"].style is None
    assert rp.looks({"left": [], "right": []}, OPEN)["left"] == rp.Look()


# ---- which photos ---------------------------------------------------------------------------------------------------


def _shot(name, drive, m, left=0.0, turn=0.0, taken="2024-05-01"):
    p = StreetPhoto(name, taken, drive, 0.0, 0.0, 0.0, "etalab-2.0", f"https://x/{name}.jpg")
    return (p, m, left, turn)


def test_photos_of_the_newest_drives_over_the_bridge():
    along = [_shot(f"{d}{i}", d, 110.0 + 8 * i, taken=f"20{d}-01-01") for d in ("20", "24", "22") for i in range(12)]
    got = bp.choose(along, 100.0, 220.0)
    assert len(got) == bp.MOST and {p[0].drive for p in got} == {"20", "22", "24"} and got[0][0].drive == "24"
    under = [_shot(f"u{i}", "under", 150.0 + 0.2 * i, left=-8.0 + 4 * i) for i in range(5)]
    assert bp.choose(under, 100.0, 220.0) == []
    assert bp.choose([_shot("off", "off", 101.0), _shot("far", "far", 150.0, left=20.0)], 100.0, 220.0) == []


@pytest.mark.parametrize(("turn", "read"), [(8.0, 1), (-172.0, 1), (95.0, 0)])
def test_a_photo_alone_counts_when_it_heads_along_the_road(turn, read):
    assert len(bp.choose([_shot("a", "a", 150.0, turn=turn)], 100.0, 220.0)) == read


# ---- the step -------------------------------------------------------------------------------------------------------


class Served:
    info = panoramax.Panoramax.info

    def __init__(self, shots, color=GREEN):
        self.shots, self.color, self.asked, self.down = shots, color, 0, False

    def photos(self, bbox):
        self.asked += 1
        if self.down:
            raise requests.ConnectionError("down")
        return [p for p in self.shots if bbox[0] <= p.lon <= bbox[2] and bbox[1] <= p.lat <= bbox[3]]

    def fetch_photo(self, p):
        self.asked += 1
        if self.down:
            raise requests.ConnectionError("down")
        buf = io.BytesIO()
        Image.fromarray(photo("bars", self.color, moved=float(p.id[1:]))).save(buf, "JPEG", quality=92)
        return buf.getvalue()


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    """A road going east with a bridge from 20 to 80 m, and two photos on it."""
    from pyproj import Transformer

    area = Area("s", "s", 2.99, 44.79, 3.01, 44.81, "EPSG:2154", 1.0, root=tmp_path)
    x0, y0 = Transformer.from_crs(4326, 2154, always_xy=True).transform(3.0, 44.8)
    s = np.arange(0.0, 101.0, 2.0)
    cl = np.column_stack([x0 + s, np.full(len(s), y0), np.zeros(len(s))])
    monkeypatch.setattr("acr_map_generator.process.centreline.centreline_inputs", lambda st: {"cl": cl, "s": s})
    monkeypatch.setattr(bp, "line_print", lambda area: "this line")
    guards = {k: [Guard(20.0, 80.0, HIGH, False, AWAY)] for k in ("left", "right")}
    monkeypatch.setattr(bp, "measured_guards", lambda area: guards)
    back = Transformer.from_crs(2154, 4326, always_xy=True).transform
    shots = [
        StreetPhoto(f"p{m}", "2025-01-01", "d", *back(x0 + m, y0), 90.0, "etalab-2.0", "https://x/y.jpg")
        for m in (34, 62)
    ]
    served = Served(shots)
    monkeypatch.setattr(bp, "source", lambda area: served)
    return SimpleNamespace(stage=SimpleNamespace(area=area, name="s"), area=area, served=served, guards=guards)


def test_the_guards_take_the_look_of_the_photos(bridge):
    bp.build_bridge_photos(bridge.stage)
    got = bp.load_guards(bridge.area)
    for side in ("left", "right"):
        (g,) = got[side]
        assert (g.style, g.height_m, g.wall) == ("bars", HIGH, False) and g.color.startswith("#")
    assert bp.failed(bridge.area) is None
    credited = credits.open_data(manifest.load(bridge.area)["layers"])
    assert any("Panoramax" in e["attribution"] for e in credited)
    asked = bridge.served.asked
    bp.build_bridge_photos(bridge.stage)
    assert bridge.served.asked == asked  # again in a build: from what is kept


def test_a_server_that_is_down_leaves_the_point_clouds_guards(bridge):
    bridge.served.down = True
    bp.build_bridge_photos(bridge.stage)
    assert bp.load_guards(bridge.area) == bridge.guards and bp.failed(bridge.area) == "panoramax"
    step = pipeline.BY_NAME["bridge_photos"]
    assert "panoramax" in pipeline._waiting(SimpleNamespace(area=bridge.area), step)
    bridge.served.down = False
    bp.build_bridge_photos(bridge.stage)
    assert bp.failed(bridge.area) is None and bp.load_guards(bridge.area)["left"][0].style == "bars"


def test_without_photos_nothing_is_credited_nor_asked_again(bridge):
    bridge.served.shots = []
    bp.build_bridge_photos(bridge.stage)
    assert bp.load_guards(bridge.area) == bridge.guards and bp.failed(bridge.area) is None
    assert not credits.open_data(manifest.load(bridge.area)["layers"])


def test_another_line_or_a_wall_keeps_what_was_measured(bridge, monkeypatch):
    bp.build_bridge_photos(bridge.stage)
    monkeypatch.setattr(bp, "line_print", lambda area: "another")
    assert bp.load_guards(bridge.area) == bridge.guards
    wall = Guard(20.0, 80.0, 0.8, True, AWAY)
    look = {"style": "wall", "color": "#aabbcc", "wall_m": None}
    assert bp._dressed(wall, None) == wall
    assert bp._dressed(wall, look) == wall._replace(style="light_stone")
    assert bp._dressed(wall, look | {"color": "#5a5248"}) == wall._replace(style="dark_stone")


def test_a_grey_like_the_games_metal_is_the_metal():
    g = Guard(0.0, 50.0, 1.0, False, AWAY)
    look = {"style": "bars", "wall_m": None}
    assert bp._dressed(g, look | {"color": "#b0aeab"}).color is None
    assert bp._dressed(g, look | {"color": "#346a4a"}).color == "#346a4a"


@pytest.mark.parametrize(
    ("roadside", "used"),
    [("enabled = true", True), ("enabled = true\nrailings = false", False), ("enabled = true\nruns = []", False)],
)
def test_a_build_reads_the_photos_only_for_the_rules_railings(example_location, roadside, used):
    from acr_map_generator.core.stage import load_stage

    example_location("ss1")
    path = load_stage("x_t").path
    path.write_text(path.read_text(encoding="utf-8") + f"\n[roadside]\n{roadside}\n", encoding="utf-8")
    assert pipeline._unused(load_stage("x_t"), pipeline.BY_NAME["bridge_photos"]) is not used


# ---- Panoramax ------------------------------------------------------------------------------------------------------


def _feature(**wrong):
    p = {
        "datetime": "2025-01-01T10:00:00Z",
        "license": "etalab-2.0",
        "view:azimuth": 12,
        "pers:interior_orientation": {"field_of_view": 360},
    }
    return {
        "id": "a-b",
        "collection": "c",
        "geometry": {"coordinates": [2.5, 47.5]},
        "properties": p | wrong,
        "assets": {"sd": {"href": "https://x/sd.jpg"}},
    }


@pytest.mark.parametrize(
    "wrong", [{"license": "proprietary"}, {"view:azimuth": None}, {"pers:interior_orientation": {"field_of_view": 70}}]
)
def test_only_360_photos_of_a_known_licence_and_heading(wrong):
    assert panoramax._photo(_feature()).heading == 12.0
    assert panoramax._photo(_feature(**wrong)) is None


def test_a_busy_server_is_waited_for(monkeypatch):
    waits, answers = [], [(429, {"retry-after": "7"}), (200, {})]

    def get(url, **k):
        code, headers = answers.pop(0)
        r = requests.Response()
        r.status_code, r._content = code, json.dumps({"features": [_feature()]}).encode()
        r.headers.update(headers)
        return r

    monkeypatch.setattr(panoramax.requests, "get", get)
    monkeypatch.setattr(panoramax.time, "sleep", waits.append)
    assert [p.id for p in registry.get("streetphoto", "panoramax").photos((2, 47, 3, 48))] == ["a-b"]
    assert 7.0 in waits


def test_a_bridges_two_guards_are_read_in_the_same_photos_when_one_is_longer():
    left, right, other = (Guard(a, b, 0.8, True, 5.0, 0.0) for a, b in ((60.0, 120.0), (100.0, 160.0), (300.0, 320.0)))
    assert bp._bridges({"left": [left], "right": [right, other]}) == [
        (100.0, 120.0, {"left": left, "right": right}),
        (300.0, 320.0, {"right": other}),
    ]
