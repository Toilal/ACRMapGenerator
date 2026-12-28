"""The Overpass servers: the fastest here first, a bad answer skipped."""

from __future__ import annotations

import json

import pytest

from acr_map_generator.core.area import Area
from acr_map_generator.sources.roads import overpass


class _Response:
    def __init__(self, status: int, body: object, html: bool = False):
        self.status_code = status
        self._body = body
        self._html = html

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError(str(self.status_code))

    def json(self):
        if self._html:
            raise ValueError("not JSON")
        return self._body


@pytest.fixture
def servers(monkeypatch):
    monkeypatch.delenv("ACRMG_OVERPASS_URL", raising=False)
    monkeypatch.setattr(overpass, "OVERPASS_URLS", ["https://a/i", "https://b/i", "https://c/i"])
    monkeypatch.setattr(overpass, "_seconds", None)  # read again from this test's cache folder


def test_a_bad_answer_is_skipped_and_the_fastest_server_is_tried_first_next_time(servers, monkeypatch):
    asked = []

    def post(url, data, headers, timeout):
        asked.append(url)
        if url == "https://a/i":
            return _Response(200, None, html=True)  # an HTML error page with 200
        return _Response(200, {"elements": [{"id": 1}]})

    monkeypatch.setattr("requests.post", post)
    assert overpass._query("q") == [{"id": 1}] and asked == ["https://a/i", "https://b/i"]
    assert overpass._servers() == ["https://b/i", "https://c/i", "https://a/i"]  # b answered, c untried, a failed
    monkeypatch.setattr(overpass, "_seconds", None)
    assert overpass._servers()[0] == "https://b/i"  # kept for the next run


def test_a_list_given_in_the_environment_keeps_its_order(servers, monkeypatch):
    monkeypatch.setenv("ACRMG_OVERPASS_URL", "https://mine/i, https://other/i")
    assert overpass._servers() == ["https://mine/i", "https://other/i"]


def test_the_bridges_and_tunnels_are_fetched_apart_from_the_roads(monkeypatch, tmp_path):
    asked = []
    way = {
        "id": 7,
        "tags": {"railway": "rail", "bridge": "viaduct", "name": "x"},
        "geometry": [{"lon": 3.0, "lat": 45.0}, {"lon": 3.001, "lat": 45.0}],
    }
    monkeypatch.setattr(overpass, "_query", lambda q: asked.append(q) or [way])
    area = Area("x", "x", 2.9, 44.9, 3.1, 45.1, "EPSG:2154", 1.0, root=tmp_path)
    out = overpass.Overpass().fetch_structures(area, tmp_path)
    assert all(
        f'way[{k}]["{t}"]["{t}"!="no"]' in asked[0] for k in ("highway", "railway") for t in ("bridge", "tunnel")
    )
    (f,) = json.loads(out.read_text(encoding="utf-8"))["features"]
    assert f["properties"] == {"osm_id": 7, "bridge": "viaduct"}
    assert f["geometry"]["coordinates"][0] == pytest.approx([700000, 6433000], abs=2000)
