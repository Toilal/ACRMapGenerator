"""The 3D view's trees and houses as the game's own models (gui/web/game_models3d.js), as far as it goes without a graphics
card: the .model files read, what of a material is drawn, and which places get the model instead of the simple shape."""

import json
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "src" / "acr_map_generator" / "gui" / "web"

RUN = """
import fs from "node:fs";
import * as THREE from "THREE_URL";
import * as g from "./game_models3d.mjs";
const read = (f) => { const b = fs.readFileSync(f); return g.parseModel(b.buffer.slice(b.byteOffset, b.byteOffset + b.length)); };
const tried = (f) => { try { read(f); return "read"; } catch (e) { return e.message; } };
const model = read("house.model"), tree = read("tree.model");
const at = (x, z, house = false, triangles = 1) => ({ x, y: 0, z, house, triangles });
const options = { trees_m: 350, houses_m: 900, triangles: 1e6 };
const xs = (places, other) => [...g.nearest(places, { x: 0, y: 0, z: 0 }, { x: 0, y: 0, z: -1 }, 0.7, { ...options, ...other })].map((p) => [p.x, p.z]);

const boxes = new THREE.InstancedMesh(new THREE.BoxGeometry(), new THREE.MeshBasicMaterial(), 3);
const shown = () => [0, 1, 2].map((i) => { const m = new THREE.Matrix4(); boxes.getMatrixAt(i, m); return m.elements[0]; });
const places = [["/Game/H", -10], ["/Game/H", -2000], ["/Game/T", -20]].map(([path, z], i) => {
  const matrix = new THREE.Matrix4().makeTranslation(0, 0, z);
  boxes.setMatrixAt(i, matrix);
  return { path, x: 0, y: 0, z, house: path === "/Game/H", matrix, shapes: [{ mesh: boxes, i, matrix }] };
});
places.push({ ...places[0], path: "/Game/U", shapes: [] });
const parent = new THREE.Group(), camera = new THREE.PerspectiveCamera(60, 1.5, 0.3, 20000);
const models = new Map([["/Game/H", model], ["/Game/T", tree], ["/Game/U", read("unread.model")]]);
const drawn = g.gameModels(models, new Map([["/Game/T_Wall", new THREE.Texture()]]), places, parent); // no picture of the tree's
const steps = [shown()];
let now = options;
const step = () => { camera.updateMatrixWorld(); drawn.choose(camera, now); steps.push(shown()); };
step();
camera.position.z = -1950;
step();
camera.position.z = -1955; // too little to choose again
step();
camera.rotation.y = Math.PI;
camera.position.z = -1900;
step();
camera.fov = 170; // no nearer, but wider
camera.position.z = -1950;
camera.rotation.y = 0;
step();
const hit = (x) => new THREE.Raycaster(new THREE.Vector3(x, 2, -1900), new THREE.Vector3(0, 0, -1)).intersectObjects(parent.children).map((h) => h.distance);
const hits = [hit(3), hit(500)];
now = { ...options, houses_m: 0 };
const inView0 = parent.children[0].children.map((m) => m.count);
step();
const inView = parent.children[0].children.map((m) => m.count);
drawn.dispose();
steps.push(shown());
console.log(JSON.stringify({
  model: [model.name, [...model.position], [...model.normal], [...model.uv], [...model.index]],
  bad: [tried("cut.model"), tried("html.model")],
  looks: [...model.materials, ...tree.materials].map(g.lookOf),
  textures: g.texturesOf(models),
  view: xs([at(0, -100), at(0, 100), at(5, 30), at(0, -360), at(0, -360, true), at(0, -901, true)]),
  most: xs([at(0, -300), at(0, -100), at(0, -200)], { triangles: 2 }),
  off: xs([at(0, -100), at(0, 0), at(0, -100, true)], { trees_m: 0 }).length,
  drawn: drawn.drawn, steps, inView: [...inView0, ...inView], hits, left: parent.children.length,
}));
"""

WALL = {
    "name": "MI_Wall",
    "blend": "BLEND_Opaque",
    "twoSided": False,
    "clip": 0.333,
    "textures": {"Tex Color": "/Game/T_Wall", "Tex Normal": "/Game/T_Wall_N"},
    "scalars": {"Tiling M": 2, "Global_ColorIntensity": 1.5},
    "colours": {"Color Mult": [0.5, 1, 0.2, 0]},
}
UNREAD = {"name": "MI_Unread", "error": "it could not be read", "textures": {}, "scalars": {}}
GLASS = {"name": "MI_Glass", "blend": "BLEND_Translucent", "textures": {"T_Noises_M": "/Game/T_N"}, "scalars": {}}
LEAF = {
    "name": "MI_Leaf",
    "blend": "BLEND_Masked",
    "twoSided": True,
    "clip": 0.25,
    "textures": {"ColorOpacity": "/Game/T_Leaf"},
    "scalars": {"BaseColorIntensity": 2},
    "colours": {},
}


def model(name: str, materials: list[dict]) -> bytes:
    """Three vertices, a triangle for each material, two uv channels and a colour, as acr-textures' Model.cs writes."""
    sections = [{"first": 3 * i, "count": 3, "material": i} for i in range(len(materials))]
    n = 3 * len(materials)
    head = {"name": name, "vertices": 3, "indices": n, "uvs": 2, "colour": True}
    text = json.dumps({**head, "sections": sections, "materials": [{"colours": {}, **m} for m in materials]}).encode()
    text += b" " * (-len(text) % 4)
    arrays = struct.pack("<18f12f3I", *range(18), *range(100, 112), 0, 0, 0) + struct.pack(
        f"<{n}I", *[0, 1, 2] * (n // 3)
    )
    return b"ACRM" + struct.pack("<I", len(text)) + text + arrays


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("needs Node.js")
    at = tmp_path_factory.mktemp("js")
    three = (WEB / "vendor" / "three" / "three.module.min.js").as_uri()
    for name in ("ground_textures3d", "game_models3d"):
        js = (WEB / f"{name}.js").read_text(encoding="utf-8")
        js = js.replace('from "three"', f'from "{three}"').replace("./ground_textures3d.js", "./ground_textures3d.mjs")
        (at / f"{name}.mjs").write_text(js, encoding="utf-8")
    house = model("SM_House", [WALL, GLASS])
    for name, data in {
        "house": house,
        "tree": model("SM_Tree", [LEAF]),
        "unread": model("SM_Unread", [UNREAD]),
        "cut": house[:-4],
        "html": b"<!doctype html>" * 20,
    }.items():
        (at / f"{name}.model").write_bytes(data)
    (at / "run.mjs").write_text(RUN.replace("THREE_URL", three), encoding="utf-8")
    out = subprocess.run([node, "run.mjs"], cwd=at, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_a_model_is_read_with_its_first_uv(got):
    name, position, normal, uv, index = got["model"]
    assert name == "SM_House" and position == list(range(9)) and normal == list(range(9, 18))
    assert uv == list(range(100, 106)) and index == [0, 1, 2, 0, 1, 2]
    assert got["bad"] == ["a model cut short", "not a model"]


def test_a_material_is_drawn_in_its_colour_texture(got):
    wall, glass, leaf = got["looks"]
    assert wall["texture"] == "/Game/T_Wall" and wall["tiling"] == 2 and wall["clip"] == 0 and not wall["twoSided"]
    assert wall["tint"] == pytest.approx([0.75, 1.5, 0.3])
    assert glass["texture"] is None and glass["glass"] and not wall["glass"]
    assert leaf["texture"] == "/Game/T_Leaf" and leaf["clip"] == 0.25 and leaf["twoSided"] and leaf["tint"] == [2, 2, 2]
    assert got["textures"] == ["/Game/T_Wall", "/Game/T_Leaf"]


def test_the_nearest_in_view_are_the_games(got):
    """Trees to 350 m, houses to 900; one beside the camera wherever it looks; the nearest first when they are too many."""
    assert sorted(got["view"]) == [[0, -360], [0, -100], [5, 30]]
    assert got["off"] == 1  # with 0 for the trees, only the house
    assert got["most"] == [[0, -100], [0, -200]]


def test_a_simple_shape_goes_only_where_the_game_model_is(got):
    assert (
        got["drawn"] == 2
    )  # not the tree, one of its textures is not there, nor the one whose material could not be read
    start, first, there, same, behind, back, off, end = got["steps"]
    assert start == [1, 1, 1] and first == [0, 1, 1]
    assert there == same == [1, 0, 1]
    assert behind == [1, 1, 1]  # it looks away, from too far for one beside it
    assert end == [1, 1, 1] and got["left"] == 0
    assert back == [1, 0, 1] and got["inView"] == [1, 0]
    assert off == [1, 1, 1]  # the setting changed: chosen again where it stands


def test_a_click_finds_a_model_by_its_box(got):
    (near, *_), missed = got["hits"]
    assert near == pytest.approx(92) and missed == []
