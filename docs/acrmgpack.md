# Stage pack format (`.acrmgpack`)

> **Status: draft, version 1.** Nothing reads or writes it yet. The points still to be confirmed are listed under
> [To confirm](#to-confirm).

A stage pack is one stage in one file, for sharing it and for installing it. It holds the stage's
[Stage IR](stage-ir.md), who made it, the licences, and a hash of every file. There are no game files in it: whoever
installs it builds the stage with their own copy of the game (#243).

- One pack is one stage, with all its variants (reversed, shortened).
- A pack is data. Nothing in it is ever run.
- It is not the project: the stage cannot be edited from it. To let others change a stage, share its design
  (Settings, Export this project).
- It installs without a network connection and without any site.

This page is the format's one reference, for every program that writes or reads packs.

## The file

A ZIP file named `<location>_<stage>-r<revision>.acrmgpack`, e.g. `corsica_ss8-r3.acrmgpack`. The name is only for
people: a reader takes nothing from it.

```
pack.json                   what the pack is, and the hash of every other file
pack.sig                    reserved for the author's signature (see "Signature"); not written in version 1
ir/                         the Stage IR
  stage.json
  collision.glb
  CREDITS.md
  render/...                vista.glb, objects.glb, facades.dds, ground_bake/, land_cover/
  replay/cameras.json
  variants/<name>/...       stage.json, replay/cameras.json
  menu/<kind>.png           logo, plate, tile, art
```

- `pack.json` is the first entry, so a program can show what a pack is after reading its first few kilobytes.
- `pack.json` and `ir/CREDITS.md` are compressed with Deflate, so any ZIP program opens them. The other files may use
  LZMA (ZIP method 14). A reader takes Stored, Deflate and LZMA, and no other method.
- No encryption, no split archives, no entries for folders.

What the writer changes from the Stage IR folder:

- `roadside.geojson` is left out: it is for checking, and the builder does not read it.
- `menu/` holds the pictures 8 · Install would use at that moment: a new picture needs no new Build, so the folder's
  copies may be old. Pictures from `local/` are private and never go in; the export says which one was left out.
  Install finds these files by their names, so `stage.json`'s `menu` may name a picture that is not in the pack.
- `CREDITS.md` is written again from the project as it is now, as Install does.

Every other file is copied byte for byte.

## `pack.json`

UTF-8 JSON, 1 MB at most. An example, shortened:

```json
{
  "schema": "acrmg/pack",
  "version": 1,
  "made_with": {"name": "ACR Map Generator", "version": "0.14.0", "url": "https://github.com/icq4ever/ACRMapGenerator"},
  "made_at": "2026-12-28T09:30:00Z",
  "uid": "5b0c3c0e-6a53-4c1e-9d0e-0f6f3d1a7c42",
  "revision": 3,
  "stage": {
    "id": "corsica_ss8", "name": "Muracciole - Noceta", "code": "SS8",
    "length_m": 10580.2, "surface_mix": {"Tarmac": 100}, "difficulty": 7,
    "start": [9.1712, 42.1650], "finish": [9.2051, 42.1934],
    "line": [[9.1712, 42.1650], [9.1720, 42.1661]],
    "variants": [{"name": "reverse", "label": "Reversed", "reverse": true, "length_m": 10492.7}]
  },
  "location": {
    "uid": "c1f0a5de-2f0b-4a55-8a3e-6b1f6f0f2b11",
    "id": "corsica", "name": "Corsica", "country": "FR", "description": "..."
  },
  "authors": [{"name": "A nickname", "url": "https://example.org"}],
  "licence": {"name": "CC BY-SA 4.0", "url": "https://creativecommons.org/licenses/by-sa/4.0/"},
  "open_data": [
    {"attribution": "© IGN", "title": "LiDAR HD", "used_for": ["terrain"], "licence": "Etalab 2.0", "url": "https://..."}
  ],
  "terms": "https://github.com/icq4ever/ACRMapGenerator/blob/main/TERMS.md",
  "settings": {"location": {"weather": "Alsace", "logo_style": "green-gold"}, "stage": {"marshals": true}},
  "files": [
    {"path": "ir/CREDITS.md", "size": 2761, "sha256": "..."},
    {"path": "ir/collision.glb", "size": 36152156, "sha256": "..."}
  ]
}
```

| Field | Meaning |
|---|---|
| `schema`, `version` | `acrmg/pack` and the format's version, a whole number |
| `made_with` | the app that wrote the pack. The app that built the Stage IR is in `stage.json`, `sources.producer` |
| `made_at` | when it was written, UTC |
| `needs_app` | optional: the oldest app version whose builder makes this stage properly ([below](#older-and-newer-versions)) |
| `uid`, `revision` | which stage it is, and which revision of it ([below](#which-stage-it-is)) |
| `stage` | what a list of stages shows. `line`: the road from start to finish as `[lon, lat]` (WGS 84), 200 points at most |
| `location` | the location in the game's menu; `description` is the project's |
| `authors` | who made the stage, at least one: `name`, and `email` and `url` when the project has them, as in `CREDITS.md`. A list, so that whoever changes a stage later can be added |
| `licence` | the stage design's licence. A pack is not written without one |
| `open_data` | the open data the stage is made from, as in `CREDITS.md` |
| `terms` | the terms of use |
| `settings` | what Install needs that is not in the Stage IR ([below](#settings)) |
| `files` | every entry but `pack.json` and `pack.sig`: path, size in bytes, SHA-256 in lowercase hexadecimal; sorted by path |

`stage` and `location` repeat values of `stage.json`, so that a list can be made from `pack.json` alone, without the
rest of the pack. The game gets those of `stage.json`. A reader that has the whole pack refuses it when `id`, `name`,
`country`, `length_m` or the variants' names differ between the two.

A field a reader does not know is ignored. A missing field that the table does not call optional is an error; `code`,
`difficulty`, `description` and a data item's `licence` and `url` are optional.

### Settings

Install takes some choices from the project and the stage file, not from the Stage IR. They go in the pack under the
names they have there ([stage-format.md](stage-format.md)):

| In `settings` | Keys |
|---|---|
| `location`, from `[location]` | `weather` (the region itself, never `auto`), `logo_own`, `logo_style`, the `logo_*` and `plate_*` keys, the tile's placement, `edge_posts` (from the project's `[install]`) |
| `stage`, from the stage file | `road_look`, `native_ground`, `marshals`, the art's placement |

A key left out has its default. The reader checks the values as it checks its own project files, and never passes on a
key it does not know.

## Which stage it is

Names are not enough: two people may both make `corsica_ss1`, and both stages must fit in one game.

- **`uid`** is a random UUID (version 4, lowercase, with hyphens; a reader takes no other form) made at the stage's first
  export and kept in its stage file. Every revision of the stage has the same one. `location.uid` is the same for the
  project, so a rally's stages come together in one menu location. A copy of a stage or of a project gets new ones.
- **`revision`** is 1 at the first export. The app raises it when the exported content differs from the last export's.
  A published revision never changes: a fix is a new revision.

An imported stage's names in the game are its usual ones plus `x` and the first 8 digits of the uid
(`AcrMgCorsicaSS8x5b0c3c0e`, in the location `AcrMgCorsicaxc1f0a5de`). It then clashes neither with another author's
stage of that name nor with your own project's. These names are not shown in the menu.

Importing a pack whose `uid` is already there:

| The pack is | The app |
|---|---|
| a higher revision | offers to update the stage |
| the same revision, same files | says it is already there |
| the same revision, other files | warns: a revision does not change. Keep the one there, or replace it |
| a lower revision | asks before going back |
| by another author | warns, and asks before replacing |

## Hashes

| Hash | Where | What it shows |
|---|---|---|
| of each file | `files` in `pack.json` | the pack is complete and not damaged |
| of the whole pack | not in the pack: wherever it is listed | it is the file that was listed |

Whoever changes a pack can also write new hashes into it. Only the hash of the whole pack, from a place you trust,
shows that it was not altered. No hash says that a pack is safe: that is what the checks below are for.

## Signature

Version 1 has no signature. The name `pack.sig` is reserved for one, so that adding it later breaks no older reader:
a version 1 reader accepts the entry (64 KB at most) and ignores it. A signature would be over the exact bytes of
`pack.json`. That covers the whole pack, since the hash of every file is in there.

## Checks

A reader makes all of them, wherever the pack came from, before it uses anything of it. The first that fails refuses
the pack, with the reason. It unpacks into a new temporary folder, moved into place only once everything has passed.

**The archive**

- Entries are `pack.json`, optionally `pack.sig`, and exactly the files in `files`: none missing, none more, none twice.
- A path has the characters `A-Z a-z 0-9 _ - . /` only, no empty, `.` or `..` part, no part that ends in a dot, no
  Windows device name (`con`, `nul`, `com1`, ...), and 200 characters at most. No two paths differ only in case.
- No links or other special entries.
- The sizes are counted while unpacking, not taken from the ZIP's headers:

| Limit | |
|---|---|
| the pack file | 1 GB |
| all files, unpacked | 2 GB |
| one file, unpacked | 512 MB |
| number of files | 5,000 |

**The files**: only these, and each must be what its name says.

| Files | Check |
|---|---|
| `.json` | parses as UTF-8 JSON |
| `.glb` | glTF 2.0 binary with its buffers inside: no `uri` |
| `.dds` | DDS header; the size fits its width, height, format and mip levels |
| `.png` | decodes; 8192 pixels a side at most |
| `ir/CREDITS.md` | UTF-8 text, 256 KB at most; must be there |
| `ir/render/land_cover/cover.u8.gz` | gzip that unpacks to exactly `width` × `height` bytes of its `manifest.json`, 256 MB at most |

`cover.u8.gz` is the only compressed file allowed inside a pack: the builder reads it as it is. It is one grid of
numbers, not an archive.

**What the files say**

- Each file named in `stage.json` or in a manifest (but `menu`, above) is a relative path inside `ir/` and is in the
  pack.
- Each game asset named is a path under `/Game/` with no `..`.
- Names of variants are lowercase letters, digits and `_`.
- Text from a pack is shown as plain text, never as HTML, and never becomes part of a command line's code. Links open
  only when they start with `https://` or `http://`.

## Older and newer versions

A pack is refused with a reason a player can act on, never half read:

| The pack | The app says |
|---|---|
| `version` higher than the app knows | made with a newer app (which one): update yours |
| `needs_app` higher than the app's own version | the same |
| its Stage IR is from an app older than the oldest one the builder still reads | made with an old app (which one): ask its author to build and export it again |

- The exporter writes `needs_app` from a constant in the app, raised only when the Stage IR changes in a way that an
  older builder would get wrong.
- The oldest producer the builder still reads is a constant in the app. A change to the builder that ends support for
  older Stage IRs raises it, in the same pull request.
- `version` goes up only for a change that an older reader would get wrong. A new optional field does not raise it.

## Where an imported stage is kept

In `Packs/` in the app's work folder, beside `Projects/` and never in a project: `Packs/<uid>/`, with `pack.json` and
`ir/`. It stays there while the stage is installed, as every install reads the Stage IRs of all installed stages.

Only a `.acrmgpack` file is imported, not an unpacked folder: there is one way in, and it always goes through the checks.

Every app that installs packs on a PC uses the same work folders, the same install record
(`acr/install/state.json` in the builder work folder) and the same `zz_acrmg` prefix. With a record each, one app's
install would take the other's stages out of the game.

## Sizes

Six stages of a real project in Spain, 7 to 18 km (app 0.13.0): 149 to 322 MB unpacked, 75 to 173 MB with Deflate. Of a
10.3 km one:

| | Unpacked | Deflate |
|---|---|---|
| `render/ground_bake/` (the aerial photo) | 64 MB | 55 MB |
| `collision.glb` | 36 MB | 16 MB |
| `stage.json` | 82 MB | 13 MB |
| `menu/` | 5 MB | 5 MB |
| the rest | 5 MB | 2 MB |
| **all** | **193 MB** | **91 MB** |

With LZMA the whole is 71 MB, 22 % smaller; unpacking it takes about 3 s. Writing `stage.json` without spaces would
save 0.3 MB of the pack, so it stays as it is.

## To confirm

This section goes when the format is settled.

| | Question | Proposed here |
|---|---|---|
| 1 | Variants | all in the stage's pack |
| 2 | An unpacked folder | not imported |
| 3 | A rally | one pack a stage; the list of stages is kept elsewhere, `location.uid` ties them together |
| 4 | Where imported stages are kept | `Packs/` beside `Projects/` |
| 5 | Size | leave out `roadside.geojson`; `stage.json` as it is; compress with LZMA |
| 6 | Older Stage IRs | read back to a fixed app version, else refused with the reason |
| 7 | Two apps on one PC | one install record and one builder work folder |
| 8 | Two authors, one name | a `uid` in the stage file, and in the game's internal names |
| 9 | `cover.u8.gz` | the one compressed file allowed, checked against its manifest |
| 10 | Signature | only the name `pack.sig` is reserved |
