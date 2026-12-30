// The 3D view's trees and houses as the game draws them (install/game_textures.py): the game's own meshes near the camera, in
// place of the simple shapes, which stay beyond (a stage's placed at once would be some fifty million triangles).
import * as THREE from "three";
import { fetched, parseDds, pictureOf } from "./ground_textures3d.js";

const AROUND_M = 40; // m from the camera: drawn wherever it looks
// how far the camera goes (m) or turns (radians) before they are chosen again
const STEP_M = 15,
  TURN = 0.17;
const COLOURS = ["Tex Color", "ColorOpacity", "Texture Color/Opacity"]; // what each of the game's base materials calls it
const GLASS = 0x26323a;

// a .model file (the builder's acr-textures, Model.cs): its header, with position, normal, uv (the first) and index
export function parseModel(buffer) {
  const d = new DataView(buffer);
  if (buffer.byteLength < 8 || d.getUint32(0, true) !== 0x4d524341) throw new Error("not a model");
  const size = d.getUint32(4, true);
  const h = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 8, size)));
  const n = h.vertices,
    at = 8 + size,
    index = at + 4 * n * (6 + 2 * h.uvs + (h.colour ? 1 : 0));
  if (index + 4 * h.indices !== buffer.byteLength) throw new Error("a model cut short");
  return {
    ...h,
    position: new Float32Array(buffer, at, 3 * n),
    normal: new Float32Array(buffer, at + 12 * n, 3 * n),
    uv: new Float32Array(buffer, at + 24 * n, 2 * n),
    index: new Uint32Array(buffer, index, h.indices),
  };
}

// what the view draws of one of a model's materials: its colour texture (null: none, `glass` or not known), how often it repeats, its tint (linear)
export function lookOf(m) {
  const key = COLOURS.find((k) => m.textures[k]);
  const bright = m.scalars.Global_ColorIntensity ?? m.scalars.BaseColorIntensity ?? 1;
  const tint = (m.colours["Color Mult"] || [1, 1, 1]).slice(0, 3).map((c) => c * bright);
  return {
    texture: key ? m.textures[key] : null,
    tiling: (key === "Tex Color" ? m.scalars["Tiling M"] : m.scalars.Tiling) || 1,
    tint,
    clip: m.blend === "BLEND_Masked" ? m.clip || 0.333 : 0,
    glass: !key && m.blend === "BLEND_Translucent",
    twoSided: !!m.twoSided,
    leaves: key === "ColorOpacity",
  };
}

export const texturesOf = (models) => [
  ...new Set([...models.values()].flatMap((m) => m.sections.map((s) => m.materials[s.material] && lookOf(m.materials[s.material]).texture)).filter(Boolean)),
];

// which of the places ({x, y, z, triangles, house}) are drawn as the game's from `from`, looking along `to` (a unit vector)
// with a view `half` radians wide on each side; options: how far, and the triangles they may have (gui/view3d.py)
export function nearest(places, from, to, half, options) {
  let { triangles } = options;
  const near = [],
    seen = Math.cos(Math.min(Math.PI, half + 2 * TURN));
  for (const p of places) {
    const most = p.house ? options.houses_m : options.trees_m;
    const x = p.x - from.x,
      y = p.y - from.y,
      z = p.z - from.z,
      d = Math.hypot(x, y, z);
    if (d < most && (d < AROUND_M || x * to.x + y * to.y + z * to.z > seen * d)) near.push([d / most, p]);
  }
  near.sort((a, b) => a[0] - b[0]);
  const chosen = new Set();
  for (const [, p] of near) {
    triangles -= p.triangles;
    if (triangles < 0) break;
    chosen.add(p);
  }
  return chosen;
}

export const loadModels = (urls) => fetched(urls, parseModel);

export async function loadPictures(urls, renderer) {
  const pictures = await fetched(urls, (b) => pictureOf(parseDds(b), renderer));
  for (const p of pictures.values()) {
    p.wrapS = p.wrapT = THREE.RepeatWrapping;
    p.anisotropy = 4;
  }
  return pictures;
}

// a leaf's holes grow with its smaller mips: its alpha is raised as much, or a tree goes bare a few metres away
const LEAVES = `#include <map_fragment>
#ifdef USE_ALPHATEST
  vec2 texel = vMapUv * vec2(textureSize(map, 0));
  float mip = max(0.0, 0.5 * log2(max(dot(dFdx(texel), dFdx(texel)), dot(dFdy(texel), dFdy(texel)))));
  diffuseColor.a = min(1.0, diffuseColor.a * (1.0 + 0.25 * mip));
#endif`;

// a leaf lets the light through: lit alike on both sides, and brighter than a wall of its colour
const LEAF_LIGHT = 1.3;
const LEAF_NORMAL = "vec3 normal = normalize(vNormal);\nvec3 nonPerturbedNormal = normal;";

function materialOf(look, pictures) {
  const material = new THREE.MeshLambertMaterial({ side: look.twoSided ? THREE.DoubleSide : THREE.FrontSide });
  if (!look.texture) {
    material.color.set(GLASS);
    return material;
  }
  material.map = pictures.get(look.texture);
  material.color.setRGB(...look.tint.map((c) => c * (look.leaves ? LEAF_LIGHT : 1)));
  if (look.clip) {
    material.alphaTest = look.clip;
    material.alphaToCoverage = true;
  }
  material.onBeforeCompile = (shader) => {
    shader.uniforms.tiling = { value: look.tiling };
    shader.vertexShader = shader.vertexShader
      .replace("void main() {", "uniform float tiling;\nvoid main() {")
      .replace("#include <uv_vertex>", "#include <uv_vertex>\n  vMapUv *= tiling;");
    shader.fragmentShader = shader.fragmentShader.replace("#include <map_fragment>", LEAVES);
    if (look.leaves) shader.fragmentShader = shader.fragmentShader.replace("#include <normal_fragment_begin>", LEAF_NORMAL);
  };
  material.customProgramCacheKey = () => (look.leaves ? "leaves" : "walls");
  return material;
}

// a click on one is a click on its box: thousands of triangles each would take too long
function hitBoxes(raycaster, hits) {
  if (!this.geometry.boundingBox) this.geometry.computeBoundingBox();
  const matrix = new THREE.Matrix4(),
    ray = new THREE.Ray(),
    box = this.geometry.boundingBox;
  for (let i = 0; i < this.count; i++) {
    this.getMatrixAt(i, matrix);
    matrix.premultiply(this.matrixWorld);
    ray.copy(raycaster.ray).applyMatrix4(matrix.clone().invert());
    const point = box.containsPoint(ray.origin) ? null : ray.intersectBox(box, new THREE.Vector3());
    if (!point) continue;
    const distance = point.applyMatrix4(matrix).distanceTo(raycaster.ray.origin);
    if (distance >= raycaster.near && distance <= raycaster.far) hits.push({ distance, point, object: this, instanceId: i });
  }
}

// The models at their places ({path, x, y, z, matrix, house, shapes: [{mesh, i, matrix}] the simple ones it stands for}), into
// `parent`: {drawn: how many of the places can be, choose(camera, options): draw the nearest it sees, dispose()}. A model lacking one of its
// textures is left out: its simple shapes stay.
export function gameModels(models, pictures, places, parent) {
  const materials = new Map(),
    meshes = new Map(),
    group = new THREE.Group();
  group.name = "scenery";
  parent.add(group);
  const ready = [];
  const count = new Map();
  for (const p of places) count.set(p.path, (count.get(p.path) || 0) + 1);
  for (const [path, m] of models) {
    const looks = m.sections.map((s) => m.materials[s.material] && lookOf(m.materials[s.material]));
    if (!count.get(path) || looks.some((l) => !l || (l.texture ? !pictures.has(l.texture) : !l.glass))) continue;
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(m.position, 3));
    geometry.setAttribute("normal", new THREE.BufferAttribute(m.normal, 3));
    geometry.setAttribute("uv", new THREE.BufferAttribute(m.uv, 2));
    geometry.setIndex(new THREE.BufferAttribute(m.index, 1));
    const used = looks.map((look, i) => {
      geometry.addGroup(m.sections[i].first, m.sections[i].count, i);
      const key = JSON.stringify(look);
      if (!materials.has(key)) materials.set(key, materialOf(look, pictures));
      return materials.get(key);
    });
    const mesh = new THREE.InstancedMesh(geometry, used, count.get(path));
    mesh.count = 0;
    mesh.frustumCulled = false; // they are all around the camera
    mesh.raycast = hitBoxes;
    meshes.set(path, mesh);
    group.add(mesh);
  }
  for (const p of places) {
    if (!meshes.has(p.path)) continue;
    p.triangles = models.get(p.path).indices / 3;
    ready.push(p);
  }
  let before = new Set(),
    was = null; // where the camera was and looked, how wide, and the options
  const none = new THREE.Matrix4().makeScale(0, 0, 0);
  const shape = (p, shown) => {
    for (const s of p.shapes) {
      s.mesh.setMatrixAt(s.i, shown ? s.matrix : none);
      s.mesh.instanceMatrix.needsUpdate = true;
    }
  };
  return {
    group,
    drawn: ready.length,
    choose(camera, options) {
      const from = camera.getWorldPosition(new THREE.Vector3()),
        to = camera.getWorldDirection(new THREE.Vector3());
      const up = Math.tan((camera.fov * Math.PI) / 360),
        half = Math.atan(Math.hypot(up, up * camera.aspect));
      if (was && was.options === options && was.from.distanceTo(from) < STEP_M && was.to.angleTo(to) < TURN && Math.abs(half - was.half) < TURN) return;
      was = { from, to, half, options };
      const now = nearest(ready, from, to, half, options);
      for (const p of before) if (!now.has(p)) shape(p, true);
      for (const p of now) if (!before.has(p)) shape(p, false);
      before = now;
      for (const mesh of meshes.values()) mesh.count = 0;
      for (const p of now) {
        const mesh = meshes.get(p.path);
        mesh.setMatrixAt(mesh.count++, p.matrix);
        mesh.instanceMatrix.needsUpdate = true;
      }
    },
    dispose() {
      for (const p of before) shape(p, true);
      for (const mesh of meshes.values()) {
        mesh.geometry.dispose();
        mesh.dispose();
      }
      for (const m of materials.values()) m.dispose();
      for (const p of pictures.values()) p.dispose();
      group.removeFromParent();
    },
  };
}
