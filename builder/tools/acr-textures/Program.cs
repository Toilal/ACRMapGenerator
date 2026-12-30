using System.Buffers.Binary;
using System.Text;
using AcrRef;
using CUE4Parse.Compression;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.MappingsProvider.Usmap;
using CUE4Parse.UE4.Assets.Exports.Texture;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;

namespace AcrTextures;

/// acr-textures --game <dir> --usmap <file> --oodle <dir> --out <dir> <package>...
///   Each Texture2D as the game has it, <out>/<name>.dds: its own block compression, every mip, nothing converted (the app's
///   page gives them to the graphics card). It only reads the game. --oodle: where the Oodle library is kept.
/// A texture that is not written has a line: "unread <package>: why".
internal static class Program
{
    static int Main(string[] args)
    {
        var named = new Dictionary<string, string>();
        var packages = new List<string>();
        for (int i = 0; i < args.Length; i++)
        {
            if (args[i].StartsWith("--") && i + 1 < args.Length) named[args[i][2..]] = args[++i];
            else packages.Add(args[i]);
        }
        if (packages.Count == 0 || new[] { "game", "usmap", "oodle", "out" }.Any(k => !named.ContainsKey(k)))
        {
            Console.Error.WriteLine("acr-textures --game <dir> --usmap <file> --oodle <dir> --out <dir> </Game/ package>...");
            return 1;
        }
        try
        {
            Directory.CreateDirectory(named["out"]);
            using var game = Open(named["game"], named["usmap"], named["oodle"]);
            foreach (var package in packages.Distinct()) Export(game, package, named["out"]);
            return 0;
        }
        catch (Exception e)
        {
            Console.Error.WriteLine($"{e.GetType().Name}: {e.Message}");
            return 2;
        }
    }

    static DefaultFileProvider Open(string game, string usmap, string oodleDir)
    {
        Directory.CreateDirectory(oodleDir);
        var oodle = Path.Combine(oodleDir, OodleHelper.OODLE_NAME_CURRENT);
        OodleHelper.Initialize(OodleFile.Ready(oodle, p => OodleHelper.DownloadOodleDll(ref p!), Console.Error.WriteLine));
        var provider = new DefaultFileProvider(Path.Combine(game, "acr", "Content", "Paks"), SearchOption.TopDirectoryOnly,
            new VersionContainer(EGame.GAME_UE5_6), StringComparer.OrdinalIgnoreCase);
        provider.MappingsContainer = new FileUsmapTypeMappingsProvider(usmap, StringComparer.OrdinalIgnoreCase);
        provider.Initialize();
        provider.SubmitKey(new FGuid(), new FAesKey(new byte[32]));
        provider.PostMount();
        if (provider.Files.Count == 0) throw new InvalidOperationException("no file of the game could be read");
        return provider;
    }

    static void Export(DefaultFileProvider game, string package, string to)
    {
        var file = "acr/Content/" + package["/Game/".Length..] + ".uasset";
        try
        {
            if (!game.Files.ContainsKey(file)) throw new FileNotFoundException("not in the game files that could be opened");
            var dds = Read(game, file);
            File.WriteAllBytes(Path.Combine(to, package[(package.LastIndexOf('/') + 1)..] + ".dds"), dds);
        }
        catch (Exception e) { Console.WriteLine($"unread {package}: {e.Message.ReplaceLineEndings(" ")}"); }
    }

    static byte[] Read(DefaultFileProvider game, string file)
    {
        var tex = game.LoadPackage(file).GetExports().OfType<UTexture2D>().FirstOrDefault();
        if (tex?.PlatformData is not { } data) throw new InvalidDataException("no Texture2D in it");
        if (data.VTData is not null) throw new InvalidDataException("a virtual texture");
        uint dxgi = data.PixelFormat.ToString() switch
        {
            "PF_DXT1" => 71, "PF_DXT5" => 77, "PF_BC7" => 98,
            var other => throw new InvalidDataException($"its format is {other}"),
        };
        // the largest mips can be in a file of their own that is not there: from the first one that is
        var mips = data.Mips.SkipWhile(m => m.BulkData?.Data is not { Length: > 0 }).TakeWhile(m => m.BulkData?.Data is { Length: > 0 }).ToList();
        if (mips.Count == 0) throw new InvalidDataException("no mip could be read");
        return Dds(tex.SRGB ? dxgi + 1 : dxgi, mips[0].SizeX, mips[0].SizeY, mips.Select(m => m.BulkData!.Data!).ToList());
    }

    /// A DDS file (DX10 header) of these mips, the largest first.
    internal static byte[] Dds(uint dxgi, int w, int h, IReadOnlyList<byte[]> mips)
    {
        var o = new byte[148 + mips.Sum(m => m.Length)];
        void U32(int at, uint v) => BinaryPrimitives.WriteUInt32LittleEndian(o.AsSpan(at), v);
        U32(0, 0x20534444); U32(4, 124);
        U32(8, 0xA1007);   // caps, height, width, pixel format, mip count, linear size
        U32(12, (uint)h); U32(16, (uint)w); U32(20, (uint)mips[0].Length); U32(28, (uint)mips.Count);
        U32(76, 32); U32(80, 4); Encoding.ASCII.GetBytes("DX10").CopyTo(o, 84);
        U32(108, 0x401008);   // complex, texture, mipmap
        U32(128, dxgi); U32(132, 3); U32(140, 1);   // a 2D texture, one of them
        int at = 148;
        foreach (var m in mips) { m.CopyTo(o, at); at += m.Length; }
        return o;
    }
}
