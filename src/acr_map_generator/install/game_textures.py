"""The game's own ground textures for the app's 3D view: read from the user's installed game with the builder's acr-textures
into the app data folder, game-textures/, as .dds files the page gives to the graphics card as they are.
Nothing of the game is in this repository, a project, a Stage IR or a stage pack.

Only the textures a Ground look can have (native_terrain_texturing.TEXTURES) are read, each when it is first asked for,
and again when the game's build changes. The game is never started for it: until an install, or remote mode, made the
usmap of this build, the ones kept are all there is, and `why` says what is missing. It takes none of an install's locks: it
writes only its own tool's folder, and an install can run meanwhile."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from ..core import paths
from ..core.files import run_text, write_atomic
from ..native_terrain_texturing import TEXTURES
from . import folders, needs, prebuilt, work_lock

SHA = re.compile(r"[0-9a-f]{64}")
MOST = 64 << 20  # bytes: a texture of the game is a few MB
reading = threading.Lock()  # one reading at a time in this app
TOOL = "acr-textures"
BUILD_S = (
    240  # the tool's build from the source tree: its NuGet packages are there already, as an install needs the same
)


@dataclass
class Found:
    """The textures there are, by their /Game/ path, and why some are not there or may be of an older game: "" (nothing to
    say), "game", "prepare" or "failed" (`detail`); from another PC also "noAnswer", "unpaired", "version"."""

    files: dict[str, Path] = field(default_factory=dict)
    why: str = ""
    detail: str = ""


def folder() -> Path:
    return paths.app_data_dir() / "game-textures"


def _index() -> dict[str, list]:
    """The textures kept: {path: [SHA-256, bytes, the game's build it was read from]}."""
    try:
        kept = json.loads((folder() / "index.json").read_text(encoding="utf-8")).items()
    except (OSError, ValueError, AttributeError):
        return {}
    return {p: v for p, v in kept if p in TEXTURES and is_entry(v)}


def is_entry(v) -> bool:
    return (
        isinstance(v, list)
        and [type(x) for x in v] == [str, int, str]
        and bool(SHA.fullmatch(v[0]))
        and 0 < v[1] <= MOST
    )


def _file(path: str, sha: str) -> Path:
    """Named by its content too: one read again has another address, and is never written over while the page loads it."""
    return folder() / f"{path.rsplit('/', 1)[-1]}-{sha[:12]}.dds"


def _there(path: str, entry: list) -> bool:
    try:
        return _file(path, entry[0]).stat().st_size == entry[1]
    except OSError:
        return False


def _known(wanted: Iterable[str]) -> list[str]:
    return [p for p in dict.fromkeys(wanted) if p in TEXTURES]


def entries(wanted: Iterable[str]) -> dict[str, list]:
    """Those of the wanted textures that are there already, as _index has them: what another PC has to know of them."""
    have = _index()
    return {p: have[p] for p in _known(wanted) if p in have and _there(p, have[p])}


def kept(wanted: Iterable[str]) -> dict[str, Path]:
    return {p: _file(p, v[0]) for p, v in entries(wanted).items()}


def by_sha(sha: str) -> Path | None:
    """The kept texture with this content, None without one."""
    return next((_file(p, sha) for p, v in entries(TEXTURES).items() if v[0] == sha), None)


def missing(wanted: Iterable[str], game: str) -> list[str]:
    """The wanted textures not kept from this build of the game."""
    have = entries(wanted)
    return [p for p in _known(wanted) if p not in have or have[p][2] != game]


def keep(new: dict[str, tuple[Path, str]]) -> None:
    """Take in the textures read ({path: its file, moved from there, and the game's build}), each in place of the one
    kept before: one that could not be read again stays."""
    with work_lock.FileLock(folder() / "index.lock", "another app is keeping textures", wait=30):
        have = _index()
        for path, (file, game) in new.items():
            with open(file, "rb") as f:
                sha = hashlib.file_digest(f, "sha256").hexdigest()
            have[path] = [sha, file.stat().st_size, game]
            if not _there(path, have[path]):
                shutil.move(file, _file(path, sha))
        write_atomic(folder() / "index.json", json.dumps(have, indent=1))
        now = {_file(p, v[0]).name for p, v in have.items()}
        for path in new:
            for old in folder().glob(f"{path.rsplit('/', 1)[-1]}-*.dds"):
                if old.name not in now:
                    old.unlink(missing_ok=True)


def incoming() -> tempfile.TemporaryDirectory:
    """Where new ones are written before `keep` takes them: beside the others, on the same drive."""
    folder().mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(dir=folder(), prefix="new-", ignore_cleanup_errors=True)


def read(wanted: Iterable[str], log: Callable[[str], None] = print) -> Found:
    """The wanted textures, those not kept from this build of the game read from it. A few seconds the first time."""
    wanted = _known(wanted)
    with reading:
        why, detail = _read(wanted, log)
    return Found(kept(wanted), why, detail)


def _read(wanted: list[str], log: Callable[[str], None]) -> tuple[str, str]:
    game, work = folders.game_dir(), folders.work_dir()
    if game is None:
        return "game", ""
    usmap = needs.usmap(game, work)[0] if work else None
    if usmap is None:
        return "prepare", ""
    todo = missing(wanted, usmap.stem)
    if not todo:
        return "", ""
    try:
        tool = _tool(work, log)
        if tool is None:
            return "prepare", ""
        with incoming() as tmp:
            where = ["--game", str(game), "--usmap", str(usmap), "--oodle", str(work / "bin" / TOOL), "--out", tmp]
            said = run_text([str(tool), *where, *todo], timeout=240, check=False, creationflags=needs.NO_WINDOW)
            if said.returncode != 0:
                return "failed", _first(said.stderr or said.stdout)
            made = {p: Path(tmp) / f"{p.rsplit('/', 1)[-1]}.dds" for p in todo}
            keep({p: (f, usmap.stem) for p, f in made.items() if f.is_file()})
        unread = [line for line in said.stdout.splitlines() if line.startswith("unread ")]
        for line in unread:
            log(line)
        return ("failed", unread[0][:300]) if unread else ("", "")
    except (OSError, RuntimeError, subprocess.SubprocessError) as e:
        return "failed", str(e)


def _tool(work: Path, log: Callable[[str], None]) -> Path | None:
    """acr-textures.exe: the package's own, else the one built into the work folder, built again when its sources changed;
    None without the .NET SDK to build it."""
    if prebuilt.there():
        return prebuilt.DIR / TOOL / f"{TOOL}.exe"
    tools, to = folders.BUILDER / "tools", work / "bin" / TOOL
    exe, built = to / f"{TOOL}.exe", to / "sources.txt"
    sources = [
        *sorted((tools / TOOL).glob("*.cs*")),
        tools / "acr-ref" / "OodleFile.cs",
        tools / "Directory.Build.props",
    ]
    now = "\n".join(f"{f.name} {hashlib.sha256(f.read_bytes()).hexdigest()}" for f in sources)
    with work_lock.FileLock(work / "bin" / f"{TOOL}.lock", "another app is building acr-textures", wait=BUILD_S):
        if exe.is_file() and built.is_file() and built.read_text(encoding="utf-8") == now:
            return exe
        if needs.dotnet_sdk() is None:
            return None
        log("building acr-textures")
        publish = ["dotnet", "publish", str(tools / TOOL / "AcrTextures.csproj"), "-c", "Release", "-o", str(to)]
        said = run_text([*publish, "--nologo", "-v", "q"], timeout=BUILD_S, check=False, creationflags=needs.NO_WINDOW)
        if said.returncode != 0:
            raise RuntimeError(f"acr-textures could not be built: {_first(said.stdout or said.stderr)}")
        built.write_text(now, encoding="utf-8")
    return exe


def _first(said: str) -> str:
    return next((ln.strip() for ln in said.splitlines() if ln.strip()), "no reason given")[:300]
