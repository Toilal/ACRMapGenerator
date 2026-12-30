"""Switzerland: swisstopo's own elevation before Copernicus, the newest year of a tile, a LAS file in a zip (no network)."""

import struct
import zipfile

import numpy as np
import pytest

from acr_map_generator.core import laz, registry
from acr_map_generator.core.area import Area
from acr_map_generator.sources import swisstopo
from acr_map_generator.sources.pointcloud.switzerland_swisstopo import SwitzerlandPointCloud

BASE = "https://data.geo.admin.ch/x/"


def _item(product, year, tile, *endings):
    name = f"{product}_{year}_{tile}"
    return {"id": name, "assets": {e: {"href": f"{BASE}{name}_{e}"} for e in endings}}


@pytest.fixture(autouse=True)
def _forget():
    swisstopo._known.clear()
    yield
    swisstopo._known.clear()


def test_switzerland_uses_its_own_data():
    champex = Area("c", "c", 7.10, 46.02, 7.13, 46.04, "EPSG:2056", 1.0)
    assert registry.select("terrain", champex).info.id == "ch_swissalti3d"
    assert registry.select("canopy", champex).info.id == "ch_swisstopo_chm"
    assert registry.select("pointcloud", champex).info.id == "ch_swisssurface3d"
    chamonix = Area("f", "f", 6.86, 45.91, 6.88, 45.93, "EPSG:2154", 1.0)  # in Switzerland's box, not in it
    assert registry.select("terrain", chamonix).info.country == "FR"


def test_the_newest_year_of_each_tile_over_the_pages(monkeypatch, tmp_path):
    tif = ("0.5_2056_5728.tif", "2_2056_5728.tif", "0.5_2056_5728.xyz.zip")
    pages = {
        None: {
            "features": [_item("swissalti3d", 2019, "2574-1097", *tif), _item("swissalti3d", 2024, "2574-1097", *tif)],
            "links": [{"rel": "next", "href": "page2"}],
        },
        "page2": {
            "features": [
                _item("swissalti3d", 2019, "2573-1097", *tif),
                _item("swissalti3d", 2019, "2575-1097", *tif),  # the next square's: the box touches it
            ],
            "links": [],
        },
    }
    asked = []

    def get(url, params):
        asked.append(url)
        return pages[url if params is None else None]

    monkeypatch.setattr(swisstopo, "_get", get)
    box = (2_573_100, 1_097_100, 2_574_900, 1_097_900)
    names = [u.rpartition("/")[2] for u in swisstopo.rasters(swisstopo.TERRAIN, box, 0.5, "EPSG:2056")]
    assert names == ["swissalti3d_2019_2573-1097_0.5_2056_5728.tif", "swissalti3d_2024_2574-1097_0.5_2056_5728.tif"]
    assert len(asked) == 2
    assert all("_2_2056" in u for u in swisstopo.rasters(swisstopo.TERRAIN, box, 25, "EPSG:2056"))  # the 2 m files
    assert len(asked) == 2  # listed once

    swisstopo.tiles(swisstopo.TERRAIN, box, r"\.tif", tmp_path)  # in memory: nothing written
    swisstopo._known.clear()
    first = swisstopo.tiles(swisstopo.TERRAIN, box, r"\.tif", tmp_path)
    swisstopo._known.clear()
    n = len(asked)
    assert swisstopo.tiles(swisstopo.TERRAIN, box, r"\.tif", tmp_path) == first and len(asked) == n  # from the cache


def _las(points) -> bytes:
    """A LAS 1.2 file (point format 1, 28 bytes) of (x, y, z, intensity, class), as swisstopo's."""
    h = bytearray(227)
    h[:4], h[24], h[25] = b"LASF", 1, 2
    struct.pack_into("<HII", h, 94, 227, 227, 0)
    h[104] = 1
    struct.pack_into("<HI", h, 105, 28, len(points))
    struct.pack_into("<3d", h, 131, 0.01, 0.01, 0.01)
    struct.pack_into("<3d", h, 155, 2_612_000, 1_189_000, 0)
    body = b"".join(
        struct.pack("<iiiHBB", round((x - 2_612_000) * 100), round((y - 1_189_000) * 100), round(z * 100), i, 0b1001, c)
        + bytes(12)
        for x, y, z, i, c in points
    )
    return bytes(h) + body


def test_a_las_file_in_a_zip_is_read_near_the_road(tmp_path):
    name = "swisssurface3d_2023_2612-1189_2056_5728.las.zip"
    pts = [(2_612_100, 1_189_100, 900, 12, 2), (2_612_103, 1_189_100, 912, 9, 3), (2_612_500, 1_189_500, 905, 5, 6)]
    with zipfile.ZipFile(tmp_path / name, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("2612_1189.las", _las(pts))
    assert laz.read(tmp_path / name).classification.tolist() == [2, 3, 6]

    cloud = SwitzerlandPointCloud()
    line = np.array([[2_612_100.0, 1_189_095.0], [2_612_100.0, 1_189_105.0]])
    p, cost = cloud.read_near(BASE + name, line, 20, tmp_path)
    assert p.classification.tolist() == [2, 5] and p.z.tolist() == [900, 912] and p.last_return.all()
    assert cost["cached"] == 1 and not cost["bytes"]  # the file was there
    far, cost = cloud.read_near(BASE + "swisssurface3d_2023_2620-1189_2056_5728.las.zip", line, 20, tmp_path)
    assert not len(far.x) and not cost["chunks"]  # nothing downloaded: the road does not come near it


def test_its_vegetation_is_found_as_trees(monkeypatch, tmp_path):
    """swisstopo has all vegetation in class 3, which the scenery takes as low: given as 5 from both kinds of file."""
    from acr_map_generator.core.copc import Points
    from acr_map_generator.process import scenery
    from acr_map_generator.sources.pointcloud import switzerland_swisstopo as ch

    assert set(SwitzerlandPointCloud.info.classes) & set(scenery.TREE_CLASSES)
    assert SwitzerlandPointCloud.info.density >= scenery.min_density(SwitzerlandPointCloud.info)
    a = np.zeros(3)
    raw = Points(a, a, a, a.astype(np.uint16), np.array([2, 3, 6], np.uint8), a == 0)
    monkeypatch.setattr(ch._reader, "read_near", lambda *_: (raw, {"chunks": 1}))
    line = np.array([[2_628_500.0, 1_261_500.0]])
    url = BASE + "swisssurface3d_2026_2628-1261_2056_5728.copc.laz"
    p, _ = SwitzerlandPointCloud().read_near(url, line, 20, tmp_path)
    assert p.classification.tolist() == [2, 5, 6] and raw.classification.tolist() == [2, 3, 6]


def test_a_zip_without_one_las_file_is_refused(tmp_path):
    with zipfile.ZipFile(tmp_path / "a.las.zip", "w") as z:
        z.writestr("readme.txt", "x")
    with pytest.raises(ValueError, match="0 LAS/LAZ files"):
        laz.read(tmp_path / "a.las.zip")
