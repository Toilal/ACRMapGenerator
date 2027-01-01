"""Panoramax: street photos shared by people and public bodies, found through one catalogue of all its instances (a STAC
API). Worldwide, by far the densest in France.

Each photo has its licence: Etalab Licence Ouverte 2.0 or CC BY-SA 4.0 (both allow commercial use; attribution: the
photo's own author, and Panoramax).
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

from ...core.area import Area
from ...core.registry import USER_AGENT, SourceInfo, StreetPhoto, register

SEARCH_URL = "https://api.panoramax.xyz/api/search"
LICENCES = {"etalab-2.0", "CC-BY-SA-4.0"}
MOST = 400  # photos asked for at a time
APART = 0.35  # s between two requests
TIMEOUT = (10, 40)  # s
TRIES = 3
BUSY_WAIT = (5.0, 60.0)  # s waited after "too many requests", unless it names a time; and at most

_lock = threading.Lock()
_next = [0.0]


def _get(url: str, params: dict | None = None) -> requests.Response:
    why = None
    for attempt in range(TRIES):
        with _lock:
            time.sleep(max(0.0, _next[0] - time.monotonic()))
            _next[0] = time.monotonic() + APART
        try:
            r = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
        except requests.RequestException as e:
            why, wait = e, 2.0 * (attempt + 1)
        else:
            if r.ok:
                return r
            why = requests.HTTPError(f"{r.status_code}: {r.text[:200]}")
            if r.status_code != 429 and r.status_code < 500:
                break
            wait = _busy_wait(r.headers.get("retry-after")) if r.status_code == 429 else 2.0 * (attempt + 1)
        if attempt < TRIES - 1:
            time.sleep(wait)
    raise requests.RequestException(f"Panoramax did not answer: {why!r}")


def _busy_wait(said: str | None) -> float:
    try:
        return min(max(float(said), 1.0), BUSY_WAIT[1])
    except (TypeError, ValueError):
        return BUSY_WAIT[0]


def _photo(feature: dict) -> StreetPhoto | None:
    """A photo of the catalogue, when it is a 360° one whose heading and licence are known."""
    p = feature.get("properties") or {}
    url = ((feature.get("assets") or {}).get("sd") or {}).get("href") or ""
    if (p.get("pers:interior_orientation") or {}).get("field_of_view") != 360 or p.get("view:azimuth") is None:
        return None
    if p.get("license") not in LICENCES or urlsplit(url).scheme != "https":
        return None
    lon, lat = feature["geometry"]["coordinates"][:2]
    return StreetPhoto(
        id=str(feature["id"]),
        taken=str(p.get("datetime") or ""),
        drive=str(feature.get("collection") or feature["id"]),
        lon=float(lon),
        lat=float(lat),
        heading=float(p["view:azimuth"]),
        licence=p["license"],
        url=url,
    )


class Panoramax:
    info = SourceInfo(
        id="panoramax",
        kind="streetphoto",
        title="Panoramax (street photos)",
        coverage="worldwide where people share photos; most of them in France",
        licence="Etalab Licence Ouverte 2.0 or CC BY-SA 4.0, by photo",
        attribution="© Panoramax contributors (Etalab 2.0, CC BY-SA 4.0)",
        url="https://panoramax.fr",
    )

    def covers(self, area: Area) -> bool:
        return self.info.covers(area)

    def fetch(self, area: Area, out_dir: Path) -> Path:
        raise NotImplementedError("read at the route's bridges: see process/bridge_photos.py")

    def photos(self, bbox: tuple[float, float, float, float]) -> list[StreetPhoto]:
        found = _get(SEARCH_URL, {"bbox": ",".join(f"{v:.6f}" for v in bbox), "limit": MOST}).json()["features"]
        return [p for p in map(_photo, found) if p is not None]

    def fetch_photo(self, photo: StreetPhoto) -> bytes:
        return _get(photo.url).content


register(Panoramax())
