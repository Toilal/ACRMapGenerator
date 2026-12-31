// The 3D view's trees and houses as the game draws them (install/game_textures.py): the game's own meshes near the camera, in
// place of the simple shapes, and lighter ones farther away (a stage's placed at once would be some fifty million triangles).
import * as THREE from "three";
import { fetched, parseDds, pictureOf } from "./ground_textures3d.js";

const AROUND_M = 40; // m from the camera: drawn wherever it looks
// how far the camera goes (m) or turns (radians) before they are chosen again
const STEP_M = 15,
  TURN = 0.17;
// a tree far away is a picture of it, taken from YAWS sides at each of PITCHES heights (0 to 90 degrees)
const YAWS = 8,
  PITCHES = 4,
  PICTURE = 0.11, // the share of the view under which it is one, when the model does not say the game's
  MARGIN = 1.04; // around the tree in its picture
// how wide each is: about what the tree takes of a view 700 pixels high when it becomes one
const pixelsOf = (screen) => 64 * Math.min(4, Math.ceil((700 * screen) / 64));
const COLOURS = ["Tex Color", "ColorOpacity", "Texture Color/Opacity"]; // what each of the game's base materials calls it
const GLASS = 0x26323a;

// a .model file (the builder's acr-textures, Model.cs): its header, with position, normal, uv (the first) and index, and the
// same for each of its `lighter` versions
export function parseModel(buffer) {
  const d = new DataView(buffer);
  if (buffer.byteLength < 8 || d.getUint32(0, true) !== 0x4d524341) throw new Error("not a model");
  const size = d.getUint32(4, true);
  const h = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 8, size)));
  let at = 8 + size;
  const arrays = (v) => {
    const n = v.vertices,
      from = at,
      index = at + 4 * n * (6 + 2 * v.uvs + (v.colour ? 1 : 0));
    at = index + 4 * v.indices;
    if (at > buffer.byteLength) throw new Error("a model cut short");
    return {
      ...v,
      position: new Float32Array(buffer, from, 3 * n),
      normal: new Float32Array(buffer, from + 12 * n, 3 * n),
      uv: new Float32Array(buffer, from + 24 * n, 2 * n),
      index: new Uint32Array(buffer, index, v.indices),
    };
  };
  return { ...arrays(h), lighter: (h.lighter || []).map(arrays) };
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

// which of the places ({x, y, z, radius, levels: [{triangles, screen}]}) are drawn as the game's from `from`, looking along
// `to` (a unit vector) with a view `half` radians wide on each side, and at which of their levels: {place: its index}. A
// level is for a place that takes less than `screen` of the view, which shows `zoom` times its distance, as in the game;
// a lighter one when they would have more than `triangles`, those that look largest first
export function nearest(places, from, to, half, zoom, triangles) {
  const near = [],
    far = [], // the trees to draw as pictures, in any order
    seen = Math.cos(Math.min(Math.PI, half + 2 * TURN));
  const pictured = (p) => p.levels.at(-1).triangles <= 2;
  for (const p of places) {
    const x = p.x - from.x,
      y = p.y - from.y,
      z = p.z - from.z,
      d = Math.hypot(x, y, z);
    if (d >= AROUND_M && x * to.x + y * to.y + z * to.z <= seen * d) continue;
    const away = d / p.radius;
    let level = 0;
    while (zoom < p.levels[level + 1]?.screen * away) level++;
    if (pictured(p) && level === p.levels.length - 1) far.push(p);
    else near.push({ p, away, level });
  }
  near.sort((a, b) => a.away - b.away);
  const chosen = new Map(),
    cost = (p) => (chosen.has(p) ? p.levels[chosen.get(p)].triangles : 0);
  const take = (p, level) => {
    triangles += cost(p) - p.levels[level].triangles;
    chosen.set(p, level);
  };
  // a picture costs next to nothing: every tree in view has at least that
  for (const { p } of near) if (pictured(p) && triangles >= 2) take(p, p.levels.length - 1);
  for (const p of far) if (triangles >= 2) take(p, p.levels.length - 1);
  for (const { p, level } of near) {
    const fits = p.levels.findIndex((l, i) => i >= level && l.triangles <= triangles + cost(p));
    if (fits >= 0) take(p, fits);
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

// The view's logarithmic depth (viewer3d.js) is written by the fragment, and a graphics card then paints every leaf behind
// another. Leaves are small: theirs is right enough from their corners, and what is hidden is skipped
function depthFromCorners(shader) {
  shader.vertexShader = shader.vertexShader.replace("void main() {", "uniform float logDepthBufFC;\nvoid main() {").replace(
    "#include <logdepthbuf_vertex>",
    `if (isPerspectiveMatrix(projectionMatrix))
    gl_Position.z = (log2(max(EPSILON, gl_Position.w + 1.0)) * logDepthBufFC - 1.0) * gl_Position.w;`,
  );
  shader.fragmentShader = shader.fragmentShader.replace("#include <logdepthbuf_fragment>", "");
}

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
    if (!look.leaves) return;
    shader.fragmentShader = shader.fragmentShader.replace("#include <normal_fragment_begin>", LEAF_NORMAL);
    depthFromCorners(shader);
  };
  material.customProgramCacheKey = () => (look.leaves ? "leaves" : "walls");
  return material;
}

const SIDE = `
  vec3 right = vec3(cos(yaw), 0.0, -sin(yaw));
  vec3 up = vec3(-sin(pitch) * sin(yaw), cos(pitch), -sin(pitch) * cos(yaw));`;

// The pictures of a tree, all in one texture: its colours without light, their square roots (8 bits are few for the dark
// ones) times the coverage, as the smaller mips mix them with nothing; or (of: "normal") which way they face. `strength`:
// what its colours are divided by, for none to be above 1. They are taken into `film`, whose four samples a pixel and
// depth would be a waste to keep for each
function takePictures(geometry, looks, pictures, renderer, of, film, strength) {
  const { center, radius } = geometry.boundingSphere;
  const target = new THREE.WebGLRenderTarget(film.width, film.height, {
    generateMipmaps: true,
    minFilter: THREE.LinearMipmapLinearFilter,
    depthBuffer: false,
  });
  const materials = looks.map((look) => {
    const lit = materialOf(look, pictures);
    const material = new THREE.MeshBasicMaterial({ map: lit.map, color: lit.color.clone().multiplyScalar(1 / strength), side: lit.side, alphaTest: lit.alphaTest, toneMapped: false });
    material.onBeforeCompile = (shader) => {
      lit.onBeforeCompile(shader);
      const says = of === "colour" ? "sqrt(gl_FragColor.rgb)" : "0.5 + 0.5 * normalize(vFacing)";
      shader.vertexShader = shader.vertexShader.replace("void main() {", "varying vec3 vFacing;\nvoid main() {\n  vFacing = normal;");
      shader.fragmentShader = shader.fragmentShader
        .replace("void main() {", "varying vec3 vFacing;\nvoid main() {")
        .replace("#include <colorspace_fragment>", `gl_FragColor = vec4(${says}, 1.0);`);
    };
    material.customProgramCacheKey = () => `picture ${of}`;
    return material;
  });
  const mesh = new THREE.InstancedMesh(geometry, materials, YAWS * PITCHES);
  mesh.frustumCulled = false;
  const size = 1 / (radius * MARGIN);
  for (let i = 0; i < YAWS * PITCHES; i++) {
    const yaw = ((i % YAWS) * 2 * Math.PI) / YAWS,
      pitch = (Math.floor(i / YAWS) * Math.PI) / 2 / (PITCHES - 1);
    const [sy, cy, sp, cp] = [Math.sin(yaw), Math.cos(yaw), Math.sin(pitch), Math.cos(pitch)];
    const turned = new THREE.Matrix4().set(cy, 0, -sy, 0, -sp * sy, cp, -sp * cy, 0, cp * sy, sp, cp * cy, 0, 0, 0, 0, 1);
    turned.multiply(new THREE.Matrix4().makeTranslation(-center.x, -center.y, -center.z));
    const cell = new THREE.Matrix4().makeTranslation(2 * (i % YAWS) + 1, 2 * Math.floor(i / YAWS) + 1, 0);
    mesh.setMatrixAt(i, cell.multiply(new THREE.Matrix4().makeScale(size, size, size)).multiply(turned));
  }
  const scene = new THREE.Scene().add(mesh),
    camera = new THREE.OrthographicCamera(0, 2 * YAWS, 2 * PITCHES, 0, -2, 2);
  const clear = renderer.getClearColor(new THREE.Color()),
    alpha = renderer.getClearAlpha();
  const print = new THREE.Mesh(
    new THREE.PlaneGeometry(2, 2),
    new THREE.ShaderMaterial({
      uniforms: { film: { value: film.texture } },
      vertexShader: "void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }",
      fragmentShader: "uniform sampler2D film; void main() { gl_FragColor = texelFetch(film, ivec2(gl_FragCoord.xy), 0); }",
    }),
  );
  print.frustumCulled = false;
  renderer.setRenderTarget(film);
  renderer.setClearColor(0, 0);
  renderer.clear();
  renderer.render(scene, camera);
  renderer.setRenderTarget(target);
  renderer.render(new THREE.Scene().add(print), camera);
  renderer.setRenderTarget(null);
  print.geometry.dispose();
  print.material.dispose();
  renderer.setClearColor(clear, alpha);
  mesh.dispose();
  for (const m of materials) m.dispose();
  return target;
}

// a square turned to the camera, with the tree's picture from the nearest side, lit as what is in it
function pictureMaterial(colours, normals, strength, { center, radius }) {
  const material = new THREE.MeshLambertMaterial({ map: colours, alphaTest: 0.4, alphaToCoverage: true });
  material.color.setScalar(strength);
  material.onBeforeCompile = (shader) => {
    shader.uniforms.normals = { value: normals };
    shader.uniforms.ball = { value: new THREE.Vector4(center.x, center.y, center.z, radius * MARGIN) };
    shader.vertexShader = shader.vertexShader
      .replace("void main() {", "uniform vec4 ball;\nvarying mat3 vToView;\nvoid main() {")
      .replace(
        "#include <uv_vertex>",
        `mat4 place = modelMatrix * instanceMatrix;
  vec3 seen = isPerspectiveMatrix(projectionMatrix)
    ? cameraPosition - (place * vec4(ball.xyz, 1.0)).xyz
    : vec3(viewMatrix[0][2], viewMatrix[1][2], viewMatrix[2][2]);
  seen = normalize(inverse(mat3(place)) * seen);
  float yaw = abs(seen.x) + abs(seen.z) < 0.0001 ? 0.0 : atan(seen.x, seen.z), pitch = asin(clamp(seen.y, 0.0, 1.0));
  ${SIDE}
  vec2 cell = vec2(mod(floor(yaw / ${((2 * Math.PI) / YAWS).toFixed(6)} + 0.5), ${YAWS}.0), floor(pitch / ${(Math.PI / 2 / (PITCHES - 1)).toFixed(6)} + 0.5));
  vMapUv = (cell + 0.5 + 0.5 * position.xy) / vec2(${YAWS}.0, ${PITCHES}.0);`,
      )
      .replace("#include <beginnormal_vertex>", "vec3 objectNormal = seen;\n  mat3 grown = mat3(instanceMatrix);\n  for (int i = 0; i < 3; i++) grown[i] /= dot(grown[i], grown[i]);\n  vToView = normalMatrix * grown;")
      .replace("#include <begin_vertex>", "vec3 transformed = ball.xyz + ball.w * (position.x * right + position.y * up);");
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <map_fragment>", `${LEAVES}\n  vec3 root = sampledDiffuseColor.rgb / max(sampledDiffuseColor.a, 0.01);\n  diffuseColor.rgb = diffuse * root * root;`)
      .replace("void main() {", "uniform sampler2D normals;\nvarying mat3 vToView;\nvoid main() {")
      .replace("#include <normal_fragment_begin>", `vec4 facing = texture2D(normals, vMapUv);
  vec3 normal = normalize(vToView * (2.0 * facing.rgb / max(facing.a, 0.01) - 1.0));
  vec3 nonPerturbedNormal = normal;`);
    depthFromCorners(shader);
  };
  material.customProgramCacheKey = () => "far tree";
  return material;
}

function geometryOf(level) {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(level.position, 3));
  geometry.setAttribute("normal", new THREE.BufferAttribute(level.normal, 3));
  geometry.setAttribute("uv", new THREE.BufferAttribute(level.uv, 2));
  geometry.setIndex(new THREE.BufferAttribute(level.index, 1));
  for (const s of level.sections) geometry.addGroup(s.first, s.count, s.material);
  geometry.computeBoundingSphere();
  geometry.computeBoundingBox();
  return geometry;
}

// from a box's origin to its farthest corner
const farthest = ({ min, max }) => Math.hypot(...["x", "y", "z"].map((k) => Math.max(Math.abs(min[k]), Math.abs(max[k]))));

// a click on one is a click on its box: thousands of triangles each would take too long. Tens of thousands can be drawn:
// those the ray passes far from are told by their place alone (reach: how far from it the mesh goes)
function hitBoxes(raycaster, hits) {
  const { boundingBox: box } = this.geometry,
    { reach } = this.userData,
    at = this.instanceMatrix.array,
    near = raycaster.ray.clone().applyMatrix4(this.matrixWorld.clone().invert()),
    { origin: o, direction: v } = near;
  const matrix = new THREE.Matrix4(),
    ray = new THREE.Ray();
  for (let i = 0; i < this.count; i++) {
    const k = 16 * i,
      x = at[k + 12] - o.x,
      y = at[k + 13] - o.y,
      z = at[k + 14] - o.z,
      along = Math.max(0, x * v.x + y * v.y + z * v.z),
      grown = Math.max(Math.hypot(at[k], at[k + 1], at[k + 2]), Math.hypot(at[k + 4], at[k + 5], at[k + 6]), Math.hypot(at[k + 8], at[k + 9], at[k + 10]));
    if (Math.hypot(x - along * v.x, y - along * v.y, z - along * v.z) > reach * grown) continue;
    this.getMatrixAt(i, matrix);
    matrix.premultiply(this.matrixWorld);
    ray.copy(raycaster.ray).applyMatrix4(matrix.clone().invert());
    const point = box.containsPoint(ray.origin) ? null : ray.intersectBox(box, new THREE.Vector3());
    if (!point) continue;
    const distance = point.applyMatrix4(matrix).distanceTo(raycaster.ray.origin);
    if (distance >= raycaster.near && distance <= raycaster.far) hits.push({ distance, point, object: this, instanceId: i });
  }
}

// The models at their places ({path, x, y, z, matrix, house, shapes: [{mesh, i}] the simple ones it stands for}), into
// `parent`: {drawn: how many of the places can be, choose(camera, options): draw the nearest it sees, dispose()}. A model
// lacking one of its textures is left out: its simple shapes stay. renderer: takes the pictures of the trees (none: no
// pictures).
export function gameModels(models, pictures, places, parent, renderer) {
  const materials = new Map(),
    meshes = new Map(), // {path: [{mesh, screen, triangles}]}, the finest first
    targets = [],
    group = new THREE.Group();
  group.name = "scenery";
  parent.add(group);
  const count = new Map();
  for (const p of places) count.set(p.path, (count.get(p.path) || 0) + 1);
  const films = new Map();
  const filmOf = (px) => {
    if (!films.has(px)) films.set(px, new THREE.WebGLRenderTarget(YAWS * px, PITCHES * px, { samples: 4 }));
    return films.get(px);
  };
  const trees = new Set(places.filter((p) => !p.house).map((p) => p.path));
  for (const [path, m] of models) {
    const looks = m.materials.map(lookOf),
      drawn = m.sections.map((s) => looks[s.material]);
    if (!count.get(path) || drawn.some((l) => !l || (l.texture ? !pictures.has(l.texture) : !l.glass))) continue;
    const tree = trees.has(path);
    const used = looks.map((look) => {
      const key = JSON.stringify(look);
      if (!materials.has(key)) materials.set(key, materialOf(look, pictures));
      return materials.get(key);
    });
    const levels = [];
    const add = (geometry, material, screen) => {
      const mesh = new THREE.InstancedMesh(geometry, material, count.get(path));
      mesh.count = 0;
      mesh.frustumCulled = false; // they are all around the camera
      mesh.raycast = hitBoxes;
      mesh.userData.reach = farthest(geometry.boundingBox);
      group.add(mesh);
      levels.push({ mesh, screen, triangles: geometry.index.count / 3 });
    };
    for (const level of [m, ...m.lighter]) add(geometryOf(level), used, level.screen);
    if (tree && renderer) {
      const { geometry } = levels[0].mesh,
        screen = m.picture || PICTURE,
        px = pixelsOf(screen),
        strength = Math.max(1, ...drawn.flatMap((l) => l.tint.map((c) => c * LEAF_LIGHT))),
        colours = takePictures(geometry, looks, pictures, renderer, "colour", filmOf(px), strength),
        normals = takePictures(geometry, looks, pictures, renderer, "normal", filmOf(px / 2), 1),
        square = new THREE.PlaneGeometry(2, 2);
      targets.push(colours, normals);
      square.boundingBox = geometry.boundingBox; // what a click finds
      const material = pictureMaterial(colours.texture, normals.texture, strength, geometry.boundingSphere);
      materials.set(path, material);
      add(square, material, screen);
    }
    meshes.set(path, levels);
  }
  for (const film of films.values()) film.dispose();
  const ready = places.filter((p) => meshes.has(p.path));
  for (const p of ready) {
    p.levels = meshes.get(p.path);
    p.radius = p.levels[0].mesh.geometry.boundingSphere.radius * p.matrix.getMaxScaleOnAxis();
  }
  let before = new Map(),
    was = null; // where the camera was and looked, how wide, and the options
  // the simple shapes: {mesh: {matrices, hidden: which of them}}, those shown kept first in the mesh
  const simple = new Map(),
    changed = new Set();
  const shape = (p, shown) => {
    for (const { mesh, i } of p.shapes) {
      if (!simple.has(mesh)) simple.set(mesh, { matrices: mesh.instanceMatrix.array.slice(), hidden: new Set() });
      simple.get(mesh).hidden[shown ? "delete" : "add"](i);
      changed.add(mesh);
    }
  };
  const drawShapes = () => {
    for (const mesh of changed) {
      const { matrices, hidden } = simple.get(mesh);
      mesh.count = 0;
      for (let i = 0; i < matrices.length / 16; i++)
        if (!hidden.has(i)) mesh.instanceMatrix.array.set(matrices.subarray(16 * i, 16 * i + 16), 16 * mesh.count++);
      mesh.instanceMatrix.needsUpdate = true;
    }
    changed.clear();
  };
  return {
    group,
    drawn: ready.length,
    choose(camera, options) {
      const from = camera.getWorldPosition(new THREE.Vector3()),
        to = camera.getWorldDirection(new THREE.Vector3());
      const up = Math.tan((camera.fov * Math.PI) / 360),
        half = Math.atan(Math.hypot(up, up * camera.aspect)),
        zoom = Math.max(1, 1 / camera.aspect) / up;
      if (was && was.options === options && was.from.distanceTo(from) < STEP_M && was.to.angleTo(to) < TURN && Math.abs(half - was.half) < TURN && Math.abs(Math.log(zoom / was.zoom)) < 0.1) return;
      was = { from, to, half, zoom, options };
      const now = nearest(ready, from, to, half, zoom, options.triangles);
      for (const p of before.keys()) if (!now.has(p)) shape(p, true);
      for (const p of now.keys()) if (!before.has(p)) shape(p, false);
      drawShapes();
      before = now;
      for (const levels of meshes.values()) for (const { mesh } of levels) mesh.count = 0;
      for (const [p, level] of now) {
        const { mesh } = p.levels[level];
        mesh.setMatrixAt(mesh.count++, p.matrix);
      }
      for (const { mesh } of [...meshes.values()].flat()) {
        if (!mesh.count) continue;
        mesh.instanceMatrix.clearUpdateRanges();
        mesh.instanceMatrix.addUpdateRange(0, 16 * mesh.count); // the rest is not drawn
        mesh.instanceMatrix.needsUpdate = true;
      }
    },
    dispose() {
      for (const p of before.keys()) shape(p, true);
      drawShapes();
      for (const { mesh } of [...meshes.values()].flat()) {
        mesh.geometry.dispose();
        mesh.dispose();
      }
      for (const t of targets) t.dispose();
      for (const m of materials.values()) m.dispose();
      for (const p of pictures.values()) p.dispose();
      group.removeFromParent();
    },
  };
}
