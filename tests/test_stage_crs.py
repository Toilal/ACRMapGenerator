"""The working CRS written in a stage file: by `new`, by `import-route` and `--crs`, and a change of it once built."""

import json
import shutil
import tomllib
from pathlib import Path

import pytest
from pyproj import Transformer

from acr_map_generator import pipeline
from acr_map_generator.core import stage as stage_mod
from acr_map_generator.core.crs import stage_crs
from acr_map_generator.process import route_import

FIXTURES = Path(__file__).parent / "fixtures" / "la_fauge"


def _crs(path: Path) -> str | None:
    return tomllib.loads(path.read_text(encoding="utf-8"))["terrain"].get("crs")


@pytest.fixture
def projects(tmp_path, monkeypatch):
    monkeypatch.setattr(stage_mod, "PROJECTS_DIR", tmp_path / "projects")
    monkeypatch.setattr(route_import, "write_views", lambda a: [tmp_path / "route.png", tmp_path / "route.html"])
    return tmp_path


def _import(folder: Path, lon: float, lat: float, works_in: str, **kw):
    """The import of a line running east, on a road given in `works_in`, the CRS the import must work in."""
    line = [(lon + i / 1000, lat) for i in range(11)]
    gpx = folder / "line.gpx"
    points = "".join(f'<trkpt lat="{y}" lon="{x}"/>' for x, y in line)
    gpx.write_text(
        f'<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1"><trk><trkseg>{points}</trkseg></trk></gpx>',
        encoding="utf-8",
    )
    roads = folder / "roads.geojson"
    t = Transformer.from_crs("EPSG:4326", works_in, always_xy=True)
    road = {
        "type": "Feature",
        "properties": {"highway": "secondary", "ref": "D 1"},
        "geometry": {"type": "LineString", "coordinates": [t.transform(*p) for p in line]},
    }
    crs = {"type": "name", "properties": {"name": works_in}}
    roads.write_text(json.dumps({"type": "FeatureCollection", "crs": crs, "features": [road]}), encoding="utf-8")
    return route_import.import_route(
        "rally_ss1", gpx, surface="TarmacSmooth", roads_file=roads, log=lambda *_: None, **kw
    )


@pytest.mark.parametrize(
    ("country", "lon", "lat"), [("FR", 3.1, 44.9), ("FI", 25.7, 62.2), ("EE", 26.7, 58.0), ("US", -91.36, 41.28)]
)
def test_a_stage_made_by_new_works_in_the_crs_of_its_line(projects, country, lon, lat):
    stage_mod.new_project("Rally", country)
    path = stage_mod.new_stage("rally_ss1")
    assert _crs(path) is None  # it has no line to choose it from
    crs = stage_crs(lon, lat, country)
    _import(projects, lon, lat, crs)
    text = path.read_text(encoding="utf-8").replace('name = "TODO"', 'name = "Somewhere"')
    path.write_text(text, encoding="utf-8")
    assert stage_mod.load_stage("rally_ss1").area.crs == crs


def test_crs_asked_for_is_written_in_a_stage_that_exists(projects):
    stage_mod.new_project("Rally", "FR")
    path = _import(projects, 55.47, -21.15, "EPSG:2154", crs="EPSG:2154").stage_path
    assert _crs(path) == "EPSG:2154"
    _import(projects, 55.47, -21.15, "EPSG:2154")
    assert _crs(path) == "EPSG:2154"  # not asked for: kept
    _import(projects, 55.47, -21.15, "EPSG:32740", crs="EPSG:32740")
    assert _crs(path) == "EPSG:32740"


@pytest.mark.parametrize(
    "text",
    [
        '[terrain]\ncrs = "EPSG:2154"  # kept\nmargin = 1000\n\n[scenery]\nenabled = true\n',
        "[route]\nlength_km = 1.0\n\n# about it\n[terrain]  # kept\nmargin = 1000\n",
        "[terrain]",
        "[route]\nlength_km = 1.0\n",
    ],
)
def test_set_crs_changes_that_key_alone(text):
    out = route_import.set_crs(text, "EPSG:32740")
    before, after = tomllib.loads(text), tomllib.loads(out)
    before.setdefault("terrain", {})["crs"] = "EPSG:32740"
    assert after == before
    assert out.count("#") == text.count("#")


def test_the_route_is_made_again_when_the_crs_changes(projects):
    folder = stage_mod.PROJECTS_DIR / "la_fauge"
    shutil.copytree(FIXTURES, folder)

    def route():
        return next(r for r in pipeline.status("la_fauge_ss1") if r["step"] == "route")

    def terrain():
        return pipeline.BY_NAME["terrain"].params(stage_mod.load_stage("la_fauge_ss1"))["crs"]

    pipeline.build("la_fauge_ss1", only=["route"])
    assert (route()["state"], terrain()) == ("ok", "EPSG:2154")
    f = folder / "ss1" / "ss1.toml"
    f.write_text(route_import.set_crs(f.read_text(encoding="utf-8"), "EPSG:32631"), encoding="utf-8")
    assert (route()["state"], route()["reason"]) == ("stale", "projection changed: EPSG:2154 -> EPSG:32631")
    pipeline.build("la_fauge_ss1", ["route"])
    assert route()["state"] == "ok"
    assert terrain() == "EPSG:32631"  # the steps that read the route run again after the terrain
    assert all("terrain" in pipeline.BY_NAME[s].deps for s in ("centreline", "surface"))
