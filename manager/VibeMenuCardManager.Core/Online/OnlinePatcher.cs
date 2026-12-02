// Aether Card Manager, GPL-3.0-or-later.
// An Aether Online disc made from the user's own image: for a games-list game with a patch, a track in the user's
// folder of the patch's size and CRC32 is the source; the patch (a .bps under the list's own folder in the repo, never
// anything else, never a game image) is downloaded, its own CRC32 and the source's checked, applied, the result's CRC32
// checked, and the disc written to the card's AetherOnlineGames/<folder>/: the patched track under the patch's file
// name, the image's other tracks copied as they are, and <folder>.cue naming them. Nothing is written over: a folder
// already on the card is refused, and a failure removes what this made. ONLINE.IDX is the caller's to refresh after.
using System.IO.Hashing;
using System.Text;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

public sealed class OnlinePatchException(string message) : Exception(message);

/// <param name="Folder">the card path of the disc's folder ("/AetherOnlineGames/SBBOMB").</param>
public sealed record OnlineDiscMade(OnlineGame Game, string Folder, string Cue, IReadOnlyList<string> Files);

public sealed record OnlineSourceFound(OnlineGame Game, OnlinePatch Patch, string Source);

public static partial class OnlinePatcher
{
    public const long MaxPatch = 64L << 20;

    [GeneratedRegex("^(\\s*FILE\\s+)\"([^\"]+)\"(.*)$", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex FileLine();

    static uint CrcOf(string path, CancellationToken token)
    {
        var c = new Crc32();
        using var f = File.OpenRead(path);
        var buf = new byte[1 << 20];
        int n;
        while ((n = f.Read(buf, 0, buf.Length)) > 0) { token.ThrowIfCancellationRequested(); c.Append(buf.AsSpan(0, n)); }
        return c.GetCurrentHashAsUInt32();
    }

    /// <summary>The files under `dir` that are a patch's source: size first, CRC32 only for a size that matches.</summary>
    public static List<OnlineSourceFound> Find(OnlineGames games, string dir, CancellationToken token = default)
    {
        var wanted = games.Games.SelectMany(g => g.Patches.Select(p => (Game: g, Patch: p))).ToList();
        var o = new List<OnlineSourceFound>();
        if (wanted.Count == 0 || !Directory.Exists(dir)) return o;
        var sizes = wanted.Select(w => w.Patch.SourceSize).ToHashSet();
        var opts = new EnumerationOptions { RecurseSubdirectories = true, IgnoreInaccessible = true };
        foreach (var f in Directory.EnumerateFiles(dir, "*", opts))
        {
            token.ThrowIfCancellationRequested();
            long len;
            try { len = new FileInfo(f).Length; } catch (IOException) { continue; }
            if (!sizes.Contains(len)) continue;
            uint crc;
            try { crc = CrcOf(f, token); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { continue; }
            foreach (var w in wanted.Where(w => w.Patch.SourceSize == len && w.Patch.SourceCrc == crc))
                if (!o.Any(x => x.Patch == w.Patch)) o.Add(new OnlineSourceFound(w.Game, w.Patch, f));
        }
        return o;
    }

    /// <summary>The cue beside `track` that names it as a FILE, else null.</summary>
    public static string? CueOf(string track)
    {
        string dir = Path.GetDirectoryName(track)!, name = Path.GetFileName(track);
        foreach (var cue in Directory.EnumerateFiles(dir).Where(p => p.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)))
        {
            string text;
            try { text = File.ReadAllText(cue, Encoding.Latin1); } catch (IOException) { continue; }
            if (text.Split('\n').Any(l => FileLine().Match(l.TrimEnd('\r')) is { Success: true } m && Path.GetFileName(m.Groups[2].Value).Equals(name, StringComparison.OrdinalIgnoreCase)))
                return cue;
        }
        return null;
    }

    static async Task<byte[]> Download(HttpClient http, string url, CancellationToken token)
    {
        if (!url.StartsWith(OnlineGames.Base, StringComparison.Ordinal) || url.Contains("..", StringComparison.Ordinal))
            throw new OnlinePatchException($"{url} is not in the games list's folder: not downloaded");
        try
        {
            using var resp = await http.GetAsync(url, HttpCompletionOption.ResponseHeadersRead, token).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode) throw new OnlinePatchException($"the patch could not be downloaded ({(int)resp.StatusCode})");
            if (resp.Content.Headers.ContentLength > MaxPatch) throw new OnlinePatchException("the patch is too large");
            using var s = await resp.Content.ReadAsStreamAsync(token).ConfigureAwait(false);
            using var m = new MemoryStream();
            var buf = new byte[81920];
            int n;
            while ((n = await s.ReadAsync(buf, token).ConfigureAwait(false)) > 0)
            {
                m.Write(buf, 0, n);
                if (m.Length > MaxPatch) throw new OnlinePatchException("the patch is too large");
            }
            return m.ToArray();
        }
        catch (HttpRequestException e) { throw new OnlinePatchException($"the patch could not be downloaded ({e.Message})"); }
    }

    /// <summary>Downloads the patch, checks it and the source, applies it and writes the disc to the card.</summary>
    public static async Task<OnlineDiscMade> MakeAsync(HttpClient http, Saves.CardFs fs, OnlineSourceFound found, CancellationToken token = default)
    {
        var (game, patch, source) = (found.Game, found.Patch, found.Source);
        string cue = CueOf(source) ?? throw new OnlinePatchException($"no cue beside {Path.GetFileName(source)} names it");
        string folder = "/" + Card.OnlineIndex.Folder + "/" + game.Folder;
        if (!fs.Absent(folder)) throw new OnlinePatchException($"{folder} is already on the card: nothing was written");

        byte[] bps = await Download(http, patch.Url, token).ConfigureAwait(false);
        BpsHeader h;
        try { h = Bps.Header(bps); } catch (BpsException e) { throw new OnlinePatchException(e.Message); }
        if (h.PatchCrc != patch.PatchCrc) throw new OnlinePatchException($"the patch's CRC32 is {h.PatchCrc:X8}, the games list says {patch.PatchCrc:X8}");
        if (h.SourceCrc != patch.SourceCrc || h.SourceSize != patch.SourceSize || h.TargetCrc != patch.TargetCrc || h.TargetSize != patch.TargetSize)
            throw new OnlinePatchException("the patch is not the one the games list describes");
        byte[] src = await File.ReadAllBytesAsync(source, token).ConfigureAwait(false);
        if (Bps.Crc(src) != patch.SourceCrc) throw new OnlinePatchException($"{Path.GetFileName(source)} changed since it was found");
        byte[] target;
        try { target = Bps.Apply(src, bps); } catch (BpsException e) { throw new OnlinePatchException(e.Message); }

        // the cue's FILE lines: the patched track under its new name, every other track copied under its own name
        string cueDir = Path.GetDirectoryName(cue)!, srcName = Path.GetFileName(source);
        var lines = File.ReadAllText(cue, Encoding.Latin1).Replace("\r\n", "\n").Split('\n');
        var copies = new List<(string From, string Name)>();
        for (int i = 0; i < lines.Length; i++)
        {
            if (FileLine().Match(lines[i]) is not { Success: true } m) continue;
            string name = Path.GetFileName(m.Groups[2].Value);
            if (name.Equals(srcName, StringComparison.OrdinalIgnoreCase)) name = patch.File;
            else
            {
                if (name.Equals(patch.File, StringComparison.OrdinalIgnoreCase)) throw new OnlinePatchException($"the image has a track called {name} already");
                string from = Path.Combine(cueDir, m.Groups[2].Value);
                if (!File.Exists(from)) throw new OnlinePatchException($"{m.Groups[2].Value}, named in {Path.GetFileName(cue)}, is not there");
                copies.Add((from, name));
            }
            lines[i] = $"{m.Groups[1].Value}\"{name}\"{m.Groups[3].Value}";
        }
        if (copies.Select(c => c.Name).Distinct(StringComparer.OrdinalIgnoreCase).Count() != copies.Count)
            throw new OnlinePatchException($"{Path.GetFileName(cue)} names two tracks of the same file name");

        var written = new List<string>();
        try
        {
            fs.Verify();
            fs.MkDir(folder);
            string host = fs.Host(folder);
            written.Add(patch.File);
            await File.WriteAllBytesAsync(Path.Combine(host, patch.File), target, token).ConfigureAwait(false);
            foreach (var (from, name) in copies)
            {
                token.ThrowIfCancellationRequested();
                fs.Verify();
                written.Add(name);
                File.Copy(from, Path.Combine(host, name));
            }
            string cueName = game.Folder + ".cue";
            written.Add(cueName);
            File.WriteAllText(Path.Combine(host, cueName), string.Join("\r\n", lines).TrimEnd('\r', '\n') + "\r\n", Encoding.Latin1);
            return new OnlineDiscMade(game, folder, folder + "/" + cueName, written);
        }
        catch
        {
            // only what this wrote, then the folder when that leaves it empty
            try
            {
                string host = fs.Host(folder);
                foreach (var n in written) if (File.Exists(Path.Combine(host, n))) File.Delete(Path.Combine(host, n));
                if (Directory.Exists(host) && !Directory.EnumerateFileSystemEntries(host).Any()) Directory.Delete(host);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            throw;
        }
    }
}
