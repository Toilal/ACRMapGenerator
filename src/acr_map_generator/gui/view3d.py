"""Settings, The 3D view: how far from the camera it shows the game's own trees, houses and ground textures (gui/web/
viewer3d.js), for every project. Farther, the simple shapes and the plain colours; at 0 nothing of the game is asked for."""

from __future__ import annotations

from ..core import paths

SETTING = "view3d"  # settings.json: {name: value}, those changed
OPTIONS = {  # name: (default, most)
    "trees_m": (350, 3000),
    "houses_m": (900, 5000),
    "triangles": (1_500_000, 20_000_000),  # of the trees and houses in view, at most
    "ground_m": (10_000, 10_000),  # past the view's fog
}


def _within(name: str, value) -> int | None:
    if type(value) not in (int, float) or not 0 <= value <= OPTIONS[name][1]:  # NaN is not
        return None
    return round(value)


def options() -> dict[str, int]:
    kept = paths.load_settings().get(SETTING)
    kept = kept if isinstance(kept, dict) else {}
    chosen = {name: _within(name, kept.get(name)) for name in OPTIONS}
    return {name: default if chosen[name] is None else chosen[name] for name, (default, _) in OPTIONS.items()}


def change(new: dict | None) -> None:
    """Keep these options ({name: value}); None: every one as it was at first."""
    s = paths.load_settings()
    s.pop(SETTING, None)
    if new is not None:
        for name, value in new.items():
            if name not in OPTIONS or _within(name, value) is None:
                raise ValueError(f"no such option of the 3D view: {name} = {value!r}")
        now = {**options(), **{name: _within(name, value) for name, value in new.items()}}
        if changed := {name: v for name, v in now.items() if v != OPTIONS[name][0]}:
            s[SETTING] = changed
    paths.save_settings(s)
