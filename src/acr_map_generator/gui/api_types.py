"""The shapes of what Api's methods (gui/api.py) answer. scripts/make_api_types.py writes them, and every method's
signature, as TypeScript for the Vue page (frontend/src/api/api.gen.ts); a method that answers a plain dict is
`Record<string, unknown>` there."""

from __future__ import annotations

from typing import Any, Literal, NotRequired, TypedDict


class ApiError(TypedDict):
    error: str


class AppInfo(TypedDict):
    name: str
    version: str  # "" in a source tree that is not installed
    repository: str
    summary: NotRequired[str]
    author: NotRequired[str]
    license: NotRequired[str]


class SurfaceInfo(TypedDict):
    name: str
    category: str
    color: str
    looks: list[str]


class Info(TypedDict):
    surfaces: list[SurfaceInfo]
    road_looks: dict[str, dict[str, tuple[str, str]]]
    road_auto: dict[str, str]
    advanced_ranges: dict[str, dict[str, tuple[float, float, float]]]
    gravels: list[str]
    initial_file: str | None
    app: AppInfo
    theme: Literal["system", "light", "dark"]
    language: str
    debug: bool


class Location(TypedDict):
    id: str
    name: NotRequired[str]
    country: NotRequired[str]


class Mark(TypedDict):
    name: str
    timing: str | None
    surface: str | None
    look: str | None
    lon: float
    lat: float


class FileStage(TypedDict):
    label: str
    stage_id: str
    marks: Any
    exists: bool


class Drafts(TypedDict):
    pacenotes: list[str]
    terrain: list[str]
    menu: bool


class FileInfo(TypedDict):
    warnings: list[str]
    notice: str | None
    project: str | None
    file: str
    name: str
    saved: bool
    pacenotes_unsaved: list[str]
    terrain_unsaved: list[str]
    menu_unsaved: bool
    location: Location
    location_edited: bool
    description: str
    author: dict[str, Any]
    licence: str
    licences: list[str]
    weather: dict[str, Any]
    logo: dict[str, Any]
    stages: list[FileStage]
    opened_instead_of: NotRequired[str]
    left_unsaved: NotRequired[Drafts]


class SideRoad(TypedDict):
    name: str
    surface: str | None
    coords: list[tuple[float, float]]


class SideZone(TypedDict):
    length_m: float
    coords: list[tuple[float, float]]


class SideRoads(TypedDict):
    source: Literal["file", "osm", "edited"]
    roads: list[SideRoad]
    zones: list[SideZone]


class Outline(TypedDict):
    label: str
    stage_id: str
    file: str
    exists: bool
    line: str | None
    length_km: float
    trace: list[tuple[float, float]]
    marks: list[Mark]
    edited: bool
    name: str
    place: str | None
    color: str | None
    in_folder: bool
    code: str | None
    new: bool
    deleted: bool
    unknown: list[str]
    side_roads: SideRoads | None


class Outlines(TypedDict):
    stages: list[Outline]
