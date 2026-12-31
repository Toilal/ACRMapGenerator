// The 3D view's roads in the game's own textures: what its road materials (install/game_textures.py) are drawn with, and
// where a point of a road is across it (builds/ground_look.py roads, the builder's RoadUv.cs).
import { parseModel } from "./game_models3d.js";
import { fetched } from "./ground_textures3d.js";

// a road has three layers: the wheel tracks (or all of the asphalt), the loose middle and sides, the edge
const SIDE_ROAD_M = 1.5; // past the road's edge: another road, with no tracks of this one
const CELL = 20; // m

export const roadMaterials = (roads) => [...new Set(Object.values(roads?.styles || {}).map((s) => s.material))];
export const loadMaterials = (urls) => fetched(urls, (b) => parseModel(b).materials[0]);

// the layers of a road style, as the ground's looks: {texture, tile_m, saturation, power, tint}, null where there is none
export function roadLayers(style, material) {
  if (!material) return [];
  const { textures, scalars, colours } = material,
    edge = style.edge && { ...style.edge, saturation: 1, power: 1 };
  if (textures.Layer1_BaseColor)
    return [1, 2, 3].map((n) => {
      const of = (name, otherwise) => style.soils[`Layer${n}${name}`] || colours[`Layer${n}${name}`] || otherwise;
      const [gain, saturation, power] = of("AlbedoControls", [1, 1, 1]);
      const texture = style.soils[`texture_${n}`] || textures[`Layer${n}_BaseColor`];
      return texture ? { texture, tile_m: 2 / (of("Tile", [1])[0] || 1), saturation, power, ...(style.soils[`texture_${n}`] ? {} : { relief: textures[`Layer${n}_Normal`] }), tint: of("Color", [1, 1, 1]).slice(0, 3).map((c) => c * gain) } : null;
    });
  if (!textures.Base_TexColor) return [];
  const bright = scalars.BaseColorIntensity ?? 1;
  const tint = (colours.Base_Tint || [1, 1, 1]).slice(0, 3).map((c) => c * bright);
  return [{ texture: textures.Base_TexColor, tile_m: style.across_m / (scalars.BaseTiling || 1), saturation: 1, power: 1, relief: textures.Base_TexNormal, tint }, null, edge];
}

// (x, z, the road's kind) => [metres from the middle, metres along, half its width, 1 on another road, the style's number]
export function roadPlaces(roads) {
  const { line, spans, kinds } = roads,
    number = Object.fromEntries(Object.keys(roads.styles).map((s, i) => [s, i]));
  const cells = new Map(),
    key = (i, j) => i * 1e6 + j,
    at = (v) => Math.floor(v / CELL);
  for (let k = 0; k + 1 < line.length; k++) {
    const [a, b] = [line[k], line[k + 1]];
    for (let i = at(Math.min(a[0], b[0])); i <= at(Math.max(a[0], b[0])); i++)
      for (let j = at(Math.min(a[1], b[1])); j <= at(Math.max(a[1], b[1])); j++) {
        const c = key(i, j);
        if (!cells.has(c)) cells.set(c, []);
        cells.get(c).push(k);
      }
  }
  return (x, z, kind) => {
    let best = Infinity,
      place = [0, 0, 0, 1];
    for (let i = at(x) - 1; i <= at(x) + 1; i++)
      for (let j = at(z) - 1; j <= at(z) + 1; j++)
        for (const k of cells.get(key(i, j)) || []) {
          const [ax, az, aw, as] = line[k],
            [bx, bz, bw, bs] = line[k + 1];
          const dx = bx - ax,
            dz = bz - az,
            f = Math.min(1, Math.max(0, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz || 1)));
          const d = Math.hypot(x - ax - f * dx, z - az - f * dz);
          if (d >= best) continue;
          best = d;
          const half = (aw + (bw - aw) * f) / 2;
          place = [d * Math.sign(dx * (z - az) - dz * (x - ax)), as + (bs - as) * f, half, d > half + SIDE_ROAD_M ? 1 : 0];
        }
    const span = best < Infinity && spans.find(([from, to, k]) => k === kind && place[1] >= from && place[1] <= to);
    return [...place, number[(span && span[3]) || kinds[kind]] ?? 0];
  };
}
