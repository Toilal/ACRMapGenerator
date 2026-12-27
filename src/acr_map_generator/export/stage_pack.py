"""Export of a stage pack (.acrmgpack, docs/acrmgpack.md): a location with the stages its author picks, from their Stage
IRs as built, signed. `plan` says what can go in, `export` writes it; the project is only read, but for the uids and
revisions kept in it (core/share.py)."""

from __future__ import annotations

import functools
import hashlib
import json
import lzma
import re
import zipfile
import zlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from .. import logo_style, menu_pictures, weather
from ..core import credits, ir_level, manifest, paths, share, signing
from ..core.rally import marshals_on
from ..core.stage import (
    LICENCES,
    Stage,
    load_stage,
    project_of,
    read_edge_posts,
    read_location,
    read_location_author,
    read_project_meta,
    stage_files,
)
from ..job import check_cancelled
from . import pack_zip

SCHEMA, VERSION = "acrmg/pack", 1
SUFFIX = ".acrmgpack"
MB, GB = 1 << 20, 1 << 30
MAX_JSON, MAX_FILE, MAX_STAGE, MAX_ALL, MAX_PACK = 8 * MB, 512 * MB, 2 * GB, 20 * GB, 8 * GB
MAX_FILES = 50_000
MAX_POINTS = 500  # of a stage's line and of its height profile
LEFT_OUT = ("roadside.geojson", "menu", credits.FILE)  # of a Stage IR: see "The file"; the last two are written anew
KINDS = (".json", ".glb", ".dds", ".gz")  # what else a Stage IR has
PATH = re.compile(r"[A-Za-z0-9_\-./]{1,200}")


class PackError(ValueError):
    """Why a pack cannot be written, for its author."""


# --- what a stage's Stage IR says ---


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PackError(f"{path} cannot be read ({e}): build the stage again") from None


@functools.lru_cache(maxsize=32)
def _ir(path: str, mtime: int) -> dict:
    """What a pack takes of a stage.json, a variant's too (read once per version of the file: some are over 100 MB)."""
    d = _read(Path(path))
    corners = bool((d.get("pacenotes") or {}).get("tokens"))
    start, finish = (next(t for t in d["timing"] if t["type"] == k) for k in ("start", "finish"))
    a, b = start["gate"], finish["gate"]
    origin = d["coordinates"]["origin"]
    at = [g["distance"] - start["distance"] for g in d["gates"][a : b + 1]]
    return {
        "builder": ir_level.of(d),
        "id": d["id"],
        "name": d["name"],
        "country": d["location"]["country"],
        "length_m": d["length_m"],
        "surface_mix": d.get("surface_mix") or {},
        "difficulty": d.get("difficulty"),
        "splits": sum(t["type"] == "time" for t in d["timing"]),
        "pacenotes": corners,
        "line": _line(d["centreline"][a : b + 1], origin),
        "elevation": _elevation(at, [p[1] for p in d["centreline"][a : b + 1]]),
        "variants": d.get("variants") or [],
    }


def _ir_of(path: Path) -> dict:
    try:
        return _ir(str(path), path.stat().st_mtime_ns)
    except OSError as e:
        raise PackError(f"{path} cannot be read ({e}): build the stage again") from None
    except (KeyError, IndexError, StopIteration, TypeError) as e:
        raise PackError(f"{path} has not what a pack needs ({e!r}): build the stage again") from None


def _line(points: list, origin: dict) -> list[list[float]]:
    """The road's points (IR x east, y up, z south) as [lon, lat], MAX_POINTS at most: those its shape needs."""
    from pyproj import Transformer

    from ..core.route_store import thin

    to_geo = Transformer.from_crs(origin["crs"], "EPSG:4326", always_xy=True)
    lon, lat = to_geo.transform([origin["easting"] + p[0] for p in points], [origin["northing"] - p[2] for p in points])
    line = list(zip(lon, lat, strict=True))
    tol = 0.5
    out = thin(line, tol)
    while len(out) > MAX_POINTS:
        tol *= 1.5
        out = thin(line, tol)
    return [[round(x, 6), round(y, 6)] for x, y in out]


def _elevation(at: list[float], z: list[float]) -> dict:
    n = min(len(at), MAX_POINTS)
    pick = [round(i * (len(at) - 1) / (n - 1)) for i in range(n)] if n > 1 else [0]
    return {
        "min_m": round(min(z), 1),
        "max_m": round(max(z), 1),
        "profile": [[round(at[i], 1), round(z[i], 1)] for i in pick],
    }


# --- what can go in ---


def _stage_problem(st: Stage) -> str | None:
    """Why a stage cannot go into a pack as it is now; None when it can."""
    from ..install.stage_spec import ir_folder, renamed

    ir = ir_folder(st)
    if ir is None:
        return "not built yet: build it first"
    try:
        head = _ir_of(ir / "stage.json")
        if head["builder"] is None:
            return "built by an older version of the app: build it once more"
        if renamed(st, head["name"]):
            return f"built under another name ({head['name']}): build it again"
        if head["country"] != st.config.location.country:
            return "built with another country: build it again"
        if [v["name"] for v in head["variants"]] != [v.name for v in st.config.variants]:
            return "its variants changed since it was built: build it again"
        for v in [None, *head["variants"]]:
            if not (_ir_of(ir / v["file"]) if v else head)["pacenotes"]:
                return "it has no pacenotes" if v is None else f"its variant {v['label']} has no pacenotes"
    except PackError as e:
        return str(e)
    return None


def _stages(project: Path) -> list[tuple[str, Path]]:
    """The project's stages in order (ss2 before ss10): (stage id, its file)."""

    def key(x):
        return [(int(t), "") if t.isdigit() else (-1, t) for t in re.split(r"(\d+)", x[1].stem) if t]

    return sorted(((sid, f) for sid, f in stage_files().items() if project_of(f) == project), key=key)


def _authors(project: Path) -> dict:
    author = read_location_author(project)
    if author.get("name"):
        return author
    for _, f in _stages(project):  # an older project: each stage's own [source] author
        author = credits._author(load_stage(f), project)
        if author.get("name"):
            return author
    return {}


def plan(project: Path) -> dict:
    """What the export would find: {problem (of the project: nothing can be exported), author, email (whether the author
    gave one), licence, stages: [{id, folder, name, problem, bytes (unpacked)}], revision (the last exported, 0: none)}."""
    from ..install.stage_spec import ir_folder

    rows = []
    for sid, f in _stages(project):
        row = {"id": sid, "folder": f.stem, "name": f.stem.upper(), "problem": None, "bytes": 0}
        try:
            st = load_stage(f)
            row["name"] = st.config.stage.name
            row["problem"] = _stage_problem(st)
            if row["problem"] is None:
                row["bytes"] = sum(p.stat().st_size for _, p in _ir_files(ir_folder(st)))
        except (ValueError, OSError) as e:  # a stage file that does not load: the others still can
            row["problem"] = str(e)
        rows.append(row)
    try:
        author = _authors(project)
        problem = _project_problem(project, author)
        rec = share.read(share.location_share(project))
    except (ValueError, OSError) as e:
        author, problem, rec = {}, str(e), None
    return {
        "problem": problem,
        "author": author.get("name", ""),
        "email": bool(author.get("email")),
        "licence": read_project_meta(project).get("licence", ""),
        "stages": rows,
        "revision": rec["revision"] if rec else 0,
    }


def _project_problem(project: Path, author: dict) -> str | None:
    if not author.get("name"):
        return "who made it is not set: give your name or a nickname (1 · Route)"
    if not read_project_meta(project).get("licence"):
        return "the stage design has no licence: choose one (1 · Route)"
    weather.region(read_location(project) or {})  # ValueError: one the app does not know
    return None


# --- the files ---


def _ir_files(ir: Path) -> list[tuple[str, Path]]:
    """The files of a Stage IR that go in, by their path in it."""
    out = []
    for p in sorted(ir.rglob("*")):
        rel = p.relative_to(ir)
        if rel.parts[0] in LEFT_OUT or p.is_dir():
            continue
        if p.is_symlink() or p.suffix not in KINDS or not PATH.fullmatch(rel.as_posix()):
            raise PackError(f"{p}: not a file of a Stage IR. Take it out of the folder, or build the stage again")
        out.append((rel.as_posix(), p))
    return out


def _pictures(project: Path, location: dict) -> tuple[list[tuple[str, Path]], list[str]]:
    """The location's own pictures as Install uses them, and the private ones (local/) that stay out."""
    from .menu_images import LOCAL

    use = {"logo.png": logo_style.own_used(location), "plate.png": True, "tile.png": True}
    files = [(f"location/{n}", project / n) for n, used in use.items() if used and (project / n).is_file()]
    private = LOCAL / "locations" / project.name
    return files, [str(private / n) for n, used in use.items() if used and (private / n).is_file()]


def _art(st: Stage) -> tuple[Path | None, str | None]:
    """A stage's own picture, and its private one that stays out."""
    from .menu_images import LOCAL

    own = menu_pictures.art_file(st.path)
    private = LOCAL / "locations" / project_of(st.path).name / own.name
    return (own if own.is_file() else None), (str(private) if private.is_file() else None)


def _hash_all(files: dict[str, Path | bytes]) -> dict[str, tuple[int, str]]:
    def one(src: Path | bytes) -> tuple[int, str]:
        check_size = len(src) if isinstance(src, bytes) else src.stat().st_size
        if isinstance(src, bytes):
            return check_size, hashlib.sha256(src).hexdigest()
        with open(src, "rb") as f:
            return check_size, hashlib.file_digest(f, "sha256").hexdigest()

    with ThreadPoolExecutor(pack_zip.WORKERS) as pool:
        return dict(zip(files, pool.map(one, files.values()), strict=True))


# --- pack.json ---


def _location_settings(project: Path, location: dict) -> dict:
    out = {"weather": weather.region(location), **logo_style.location_keys(project)}
    return out | ({"edge_posts": True} if read_edge_posts(project) else {})


def _stage_settings(st: Stage) -> dict:
    cfg = st.config
    ground = cfg.native_ground
    art = {k: v for k, v in menu_pictures.art_placement(st).items() if v != menu_pictures.DEFAULT[k]}
    out = {
        "road_look": dict(cfg.install.road_look),
        "native_ground": ground.model_dump(exclude_defaults=True) if ground is not None and ground.enabled else {},
        "marshals": marshals_on(cfg.rally),
        "art": art,
    }
    return {k: v for k, v in out.items() if v}


def _stage_entry(st: Stage, ir: Path) -> dict:
    """The stage's entry in pack.json, but for its uid and revision."""
    d = _ir_of(ir / "stage.json")
    out = {
        "folder": st.path.stem,
        "id": d["id"],
        "name": d["name"],
        "code": st.config.event.code.strip(),
        "builder": d["builder"],
        "length_m": d["length_m"],
        "surface_mix": d["surface_mix"],
        "difficulty": {
            k: d["difficulty"][k]
            for k in ("level", "band", "width_m", "corners_per_km")
            if (d["difficulty"] or {}).get(k) is not None
        },
        "splits": d["splits"],
        "start": d["line"][0],
        "finish": d["line"][-1],
        "line": d["line"],
        "elevation": d["elevation"],
        "variants": [],
        "open_data": credits.open_data(manifest.load(st.area).get("layers") or {}),
        "settings": _stage_settings(st),
    }
    for v in d["variants"]:
        line = _ir_of(ir / v["file"])["line"]
        out["variants"].append(
            {k: v[k] for k in ("name", "label", "reverse", "length_m")}
            | {"start": line[0], "finish": line[-1], "line": line}
        )
    return {k: v for k, v in out.items() if v or k not in ("code", "difficulty")}


def _content(*parts) -> str:
    """The hash a revision goes by."""
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _same_pack(path: Path, head: dict) -> bool:
    """Whether the file there is this very pack, whole and by the same author: exporting it again changes nothing, and
    its hash may be listed somewhere already."""
    mine = {k: v for k, v in head.items() if k not in ("made_at", "made_with")}
    try:
        with zipfile.ZipFile(path) as z:
            raw = z.read("pack.json")
            theirs = {k: v for k, v in json.loads(raw).items() if k not in ("made_at", "made_with")}
            return (
                theirs == json.loads(json.dumps(mine))
                and signing.check_pack(z.read("pack.sig"), raw) == signing.public_key()
                and z.testzip() is None
            )
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, NotImplementedError, lzma.LZMAError, zlib.error):
        return False


def export(
    project: Path,
    stage_ids: list[str],
    folder: Path,
    email: bool = False,
    progress: Callable[[int, int], None] = lambda done, total: None,
) -> dict:
    """Write <folder>/<location>-v<revision>.acrmgpack with these stages of the project. email: with the author's, in
    pack.json and the credits. progress(bytes done, of all). Returns {path, revision, bytes, sha256, new_key (the
    author's key was made now: ask to back it up), private (pictures left out), same (the pack was there already),
    stages: [{id, revision}]}. PackError says what is missing."""
    from ..install.stage_spec import ir_folder

    project = Path(project)
    author = _authors(project)
    problem = _project_problem(project, author)
    if problem:
        raise PackError(problem)
    chosen = [(sid, f) for sid, f in _stages(project) if sid in set(stage_ids)]
    if not chosen or len(chosen) != len(set(stage_ids)):
        raise PackError("choose the stages to export: at least one, all of this project")
    location = read_location(project)
    files: dict[str, Path | bytes] = {}
    pictures, private = _pictures(project, location)
    files.update(pictures)
    entries, records = [], []
    for sid, f in chosen:
        st = load_stage(f)
        problem = _stage_problem(st)
        if problem:
            raise PackError(f"{st.config.stage.name}: {problem}")
        ir, base = ir_folder(st), f"stages/{f.stem}/"
        files.update({base + rel: p for rel, p in _ir_files(ir)})
        files[base + credits.FILE] = credits.stage_credits(st, pack=True, email=email).encode("utf-8")
        art, kept = _art(st)
        if art:
            files[f"{base}menu/art.png"] = art
        private += [kept] if kept else []
        entries.append(_stage_entry(st, ir))
        records.append((sid, share.stage_share(f), share.ensure_stage(f)))
    check_cancelled()
    hashes = _hash_all(files)
    _check_sizes(hashes)
    check_cancelled()

    listed = [{"path": p, "size": hashes[p][0], "sha256": hashes[p][1]} for p in sorted(files)]
    stages, contents = [], []
    for e, (_, _, rec) in zip(entries, records, strict=True):
        base = f"stages/{e['folder']}/"
        mine = [[x["path"][len(base) :], x["sha256"]] for x in listed if x["path"].startswith(base)]
        contents.append(_content({k: v for k, v in e.items() if k != "folder"}, mine))
        stages.append({"uid": rec["uid"], "revision": share.next_revision(rec, contents[-1]), **e})
    meta, loc_rec = read_project_meta(project), share.ensure_location(project)
    licence = {"name": meta["licence"]} | ({"url": LICENCES[meta["licence"]]} if meta["licence"] in LICENCES else {})
    place = {
        "uid": loc_rec["uid"],
        "id": location["id"],
        "name": location["name"],
        "country": location["country"],
        **({"description": meta["description"]} if meta.get("description") else {}),
        "settings": _location_settings(project, location),
    }
    authors = [{k: v for k, v in author.items() if k != "email" or email}]
    pictures_in = [[x["path"], x["sha256"]] for x in listed if x["path"].startswith("location/")]
    content = _content(
        place, authors, licence, pictures_in, [[s["uid"], c] for s, c in zip(stages, contents, strict=True)]
    )
    revision = share.next_revision(loc_rec, content)
    head = {
        "schema": SCHEMA,
        "version": VERSION,
        "made_with": {"name": paths.APP_NAME, "version": paths.app_version(), "url": manifest.TOOL_URL},
        "made_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "revision": revision,
        "location": place,
        "authors": authors,
        "licence": licence,
        "terms": credits.TERMS_URL,
        "stages": stages,
        "files": listed,
    }
    raw = json.dumps(head, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(raw) > MAX_JSON:
        raise PackError(
            f"the pack's description is {len(raw) / MB:.1f} MB, more than {MAX_JSON // MB}: export fewer stages"
        )
    new_key = signing.ensure_key()

    out = Path(folder) / f"{location['id']}-v{revision}{SUFFIX}"
    same = out.is_file() and _same_pack(out, head)
    if not same:
        _write(out, raw, files, hashes, progress)
    # the pack is there: now its revisions are taken
    for (_, path, rec), c in zip(records, contents, strict=True):
        share.exported(path, rec, c)
    share.exported(share.location_share(project), loc_rec, content)
    with open(out, "rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    return {
        "path": str(out),
        "revision": revision,
        "bytes": out.stat().st_size,
        "sha256": sha,
        "new_key": new_key,
        "private": private,
        "same": same,
        "stages": [{"id": sid, "revision": s["revision"]} for (sid, _, _), s in zip(records, stages, strict=True)],
    }


def _check_sizes(hashes: dict[str, tuple[int, str]]) -> None:
    by: dict[str, int] = {}
    for path, (size, _) in hashes.items():
        if size > MAX_FILE:
            raise PackError(f"{path} is {size / MB:.0f} MB: a file of a pack is {MAX_FILE // MB} MB at most")
        if path.startswith("stages/"):
            name = path.split("/")[1]
            by[name] = by.get(name, 0) + size
    for name, size in by.items():
        if size > MAX_STAGE:
            raise PackError(f"{name.upper()} is {size / GB:.1f} GB: a stage of a pack is {MAX_STAGE // GB} GB at most")
    if sum(s for s, _ in hashes.values()) > MAX_ALL or len(hashes) > MAX_FILES:
        raise PackError("too much for one pack: export fewer stages")


def _write(out: Path, raw: bytes, files: dict, hashes: dict, progress: Callable[[int, int], None]) -> None:
    """The pack, whole or not at all."""
    total = sum(s for s, _ in hashes.values())
    at = 0

    def check(name: str, data: bytes) -> None:
        if name in hashes and hashlib.sha256(data).hexdigest() != hashes[name][1]:
            raise PackError(f"{name} changed while the pack was written: export it again")

    def done(name: str, size: int) -> None:
        nonlocal at
        check_cancelled()
        at += size if name in hashes else 0
        progress(at, total)

    def entries():
        yield "pack.json", pack_zip.DEFLATE, raw
        yield "pack.sig", pack_zip.DEFLATE, signing.sign_pack(raw)
        for name in sorted(files):
            yield name, pack_zip.DEFLATE if name.endswith(credits.FILE) else pack_zip.LZMA, files[name]

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".part")
    try:
        with open(tmp, "wb") as f:
            pack_zip.write(f, entries(), check, done)
        if tmp.stat().st_size > MAX_PACK:
            raise PackError("the pack is over 8 GB: export fewer stages")
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)
