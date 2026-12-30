using System.Text.Json;
using System.Text.Json.Nodes;
using AcrRef;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.Assets.Exports;
using CUE4Parse.UE4.Assets.Exports.Material;
using CUE4Parse.UE4.Assets.Exports.StaticMesh;
using CUE4Parse.UE4.Assets.Objects;
using CUE4Parse.UE4.Objects.UObject;

namespace AcrTextures;

/// A static mesh of the game (its LOD0, in GameMesh's frame) with what its materials are, for the app's 3D view: "ACRM", the
/// length of a JSON header (4 bytes), the header, then little-endian arrays, one after the other:
///   position 3 floats, normal 3 floats, uv `uvs` times 2 floats, colour 4 bytes BGRA (when `colour`), for each vertex;
///   then the indices, 4 bytes each.
/// Header: name, vertices, indices, uvs, colour, lods, sections [{first, count, material}] (material: in `materials`, -1 none),
/// materials [{name, parents, blend, twoSided, clip, textures {parameter: /Game/ package}, scalars, colours, switches}].
internal static class Model
{
    public static byte[] Write(IFileProvider game, string package, UStaticMesh mesh)
    {
        var d = GameMesh.Load(game, package);
        var materials = new JsonArray();
        var at = new Dictionary<int, int>();
        var sections = new JsonArray();
        foreach (var s in d.Sections)
        {
            if (!at.TryGetValue(s.MaterialIndex, out int m))
            {
                var used = s.MaterialIndex >= 0 && s.MaterialIndex < (mesh.StaticMaterials?.Length ?? 0) ? mesh.StaticMaterials![s.MaterialIndex].MaterialInterface : null;
                m = used is null ? -1 : materials.Count;
                if (used is not null) materials.Add(Describe(used));
                at[s.MaterialIndex] = m;
            }
            sections.Add(new JsonObject { ["first"] = s.FirstIndex, ["count"] = 3 * s.NumTriangles, ["material"] = m });
        }
        var header = new JsonObject
        {
            ["name"] = d.Name, ["vertices"] = d.Pos.Length, ["indices"] = d.Idx.Length, ["uvs"] = Math.Clamp(d.UvChannels, 1, 4),
            ["colour"] = d.Colour is not null, ["lods"] = GameMesh.LodSummary(mesh), ["sections"] = sections, ["materials"] = materials,
        };
        using var o = new MemoryStream();
        using var w = new BinaryWriter(o);
        var text = JsonSerializer.SerializeToUtf8Bytes(header);
        Array.Resize(ref text, (text.Length + 3) / 4 * 4);   // the arrays start on a multiple of 4
        for (int i = text.Length - 1; i >= 0 && text[i] == 0; i--) text[i] = (byte)' ';
        w.Write("ACRM"u8);
        w.Write(text.Length);
        w.Write(text);
        foreach (var v in d.Pos) { w.Write(v.X); w.Write(v.Y); w.Write(v.Z); }
        foreach (var v in d.Nrm) { w.Write(v.X); w.Write(v.Y); w.Write(v.Z); }
        foreach (var uv in new[] { d.Uv }.Concat(d.UvExtra).Take(Math.Clamp(d.UvChannels, 1, 4)))
            foreach (var t in uv) { w.Write(t.X); w.Write(t.Y); }
        foreach (var c in d.Colour ?? []) w.Write(c);
        foreach (var i in d.Idx) w.Write(i);
        w.Flush();
        return o.ToArray();
    }

    /// The parameters a material is drawn with: an instance's own before its parents', then the base material's defaults.
    static JsonObject Describe(ILoadableObject used)
    {
        JsonObject textures = [], scalars = [], colours = [], switches = [];
        var parents = new JsonArray();
        var o = new JsonObject { ["name"] = "", ["parents"] = parents };
        try
        {
            var top = used.Load() as UMaterialInterface ?? throw new InvalidDataException("no material");
            o["name"] = Package(top);
            for (UMaterialInterface? m = top; m is not null && parents.Count < 16; m = (m as UMaterialInstance)?.Parent?.Load() as UMaterialInterface)
            {
                parents.Add(Package(m));
                if (m is UMaterialInstanceConstant c)
                {
                    foreach (var t in c.TextureParameterValues ?? []) if (Package(t.ParameterValue) is { } p) textures.TryAdd(t.Name, p);
                    foreach (var s in c.ScalarParameterValues ?? []) scalars.TryAdd(s.Name, Number(s.ParameterValue));
                    foreach (var v in c.VectorParameterValues ?? [])
                        if (v.ParameterValue is { } k) colours.TryAdd(v.Name, new JsonArray(Number(k.R), Number(k.G), Number(k.B), Number(k.A)));
                }
                if (m is UMaterialInstance { StaticParameters.StaticSwitchParameters: { } set })
                    foreach (var s in set) switches.TryAdd(s.Name, s.Value);
                if (m.GetOrDefault<FStructFallback>("BasePropertyOverrides") is { } b)
                {
                    if (b.GetOrDefault<bool>("bOverride_TwoSided")) o.TryAdd("twoSided", b.GetOrDefault<bool>("TwoSided"));
                    if (b.GetOrDefault<bool>("bOverride_OpacityMaskClipValue")) o.TryAdd("clip", Number(b.GetOrDefault<float>("OpacityMaskClipValue")));
                }
                if (m is UMaterial u) { o.TryAdd("twoSided", u.TwoSided); o.TryAdd("clip", Number(u.OpacityMaskClipValue)); }
            }
            var all = new CMaterialParams2();
            top.GetParams(all, EMaterialDepth.AllLayers);
            o["blend"] = all.BlendMode.ToString();
            foreach (var (k, t) in all.Textures) if (Package(t) is { } p) textures.TryAdd(k, p);
            foreach (var (k, s) in all.Scalars) scalars.TryAdd(k, Number(s));
            foreach (var (k, v) in all.Colors) colours.TryAdd(k, new JsonArray(Number(v.R), Number(v.G), Number(v.B), Number(v.A)));
            foreach (var (k, v) in all.Switches) switches.TryAdd(k, v);
        }
        catch (Exception e) { o["error"] = $"{e.GetType().Name}: {e.Message}"; }   // the rest of the model is still good
        o["textures"] = textures; o["scalars"] = scalars; o["colours"] = colours; o["switches"] = switches;
        return o;
    }

    static JsonNode Number(float v) => float.IsFinite(v) ? v : 0f;

    static string? Package(object? o)
    {
        var path = o switch
        {
            UObject u => u.GetPathName(), ResolvedObject r => r.GetPathName(), FPackageIndex i => i.ResolvedObject?.GetPathName(), _ => null,
        };
        if (path is null) return null;
        path = path.Split('.')[0];
        int c = path.IndexOf("/Content/", StringComparison.OrdinalIgnoreCase);
        return path.StartsWith("acr/", StringComparison.OrdinalIgnoreCase) && c > 0 ? "/Game/" + path[(c + "/Content/".Length)..] : path;
    }
}
