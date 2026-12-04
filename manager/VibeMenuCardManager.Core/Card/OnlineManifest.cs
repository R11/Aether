// Aether Card Manager, GPL-3.0-or-later.
// /aether/ONLINE.MAN: the card's switchboard discs for R11's lab mode (switchboard #20, the S0 gate), written whenever
// the card's online discs are (with ONLINE.IDX). A port of tools/omsat/onlineman.py, byte for byte
// (contract/fixtures/online_man.json, CliParityTests); the Card Manager writes Aether cards only, so never the root
// /ONLINE.MAN that python -m omsat writes on a card without /aether.
//
// One compact JSON object (no spaces, no newline), printable-ASCII paths, at most Max bytes:
//     {"format":1,"front":..,"aether_build":..,"switchboard_commit":..,"games_json_schema":..,"written":..,"discs":[..]}
// front: "aether" or "switchboard", the front the discs were built with; aether_build: <version>-<commit> from the card's
// /autoboot.iso build string (a build without a commit, <version>-dev; none, this app's); switchboard_commit: the pin
// (SwitchboardManifest.Commit) and games_json_schema its games.json's; written: UTC yyyy-MM-ddTHH:mm:ssZ. discs: each
// {"disc","match_id","cue","track01","track01_md5"}, sorted by disc (then cue path): every AetherOnlineGames disc
// ReadDisc reads whose match id the pinned games.json lists (SBLINK included); card paths from the root; track01_md5 is
// the md5 of the file on the card now, never games.json's.
//
// front: each Track 01 md5 through SwitchboardDisc.FrontOf. A disc it does not know goes in with its real md5 and does
// not vote; every known disc must say the same front. Refused (OnlineManifestException, nothing written): fronts that
// disagree or none known, a path that is not printable ASCII, a file over Max bytes (the disc forwards only that much,
// else status 13). A refusal, or no such discs, removes an older file, so the lab never checks discs no longer there.
using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Core.Card;

public sealed class OnlineManifestException(string message) : Exception(message);

public static partial class OnlineManifest
{
    public const string Name = "ONLINE.MAN";
    public const string SdPath = "/" + CardPaths.Folder + "/" + Name;
    public const int Max = 4096;
    public const int Format = 1;

    [GeneratedRegex(CardPaths.BuildWord + @" ([0-9]+\.[0-9]+[0-9A-Za-z.]*) ([0-9a-f]{7,40})")] private static partial Regex BuildRe();
    [GeneratedRegex(CardPaths.BuildWord + @" ([0-9]+\.[0-9]+[0-9A-Za-z.]*) dev(?![0-9A-Za-z])")] private static partial Regex DevRe();

    /// <summary>"&lt;version&gt;-&lt;commit&gt;" (or "&lt;version&gt;-dev") from an autoboot.iso's build string (its first 4 MB,
    /// as ReleaseAssembler.BuildOf); null when it has none or cannot be read.</summary>
    public static string? BuildOfIso(string iso)
    {
        try
        {
            if (!File.Exists(iso)) return null;
            var buf = new byte[4 << 20];
            int n;
            using (var f = File.OpenRead(iso)) n = f.ReadAtLeast(buf, buf.Length, throwOnEndOfStream: false);
            string text = Encoding.Latin1.GetString(buf, 0, n);
            if (BuildRe().Match(text) is { Success: true } m) return $"{m.Groups[1].Value}-{m.Groups[2].Value}";
            return DevRe().Match(text) is { Success: true } d ? $"{d.Groups[1].Value}-dev" : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The card's Aether build, else this app's (its version and commit).</summary>
    public static string AetherBuildOf(string card) =>
        BuildOfIso(Path.Combine(card, "autoboot.iso")) ?? $"{About.Credits.Version}-{Update.BuildInfo.Running().Commit ?? "dev"}";

    sealed record Found(string Disc, string MatchId, string Cue, string Track01, string Md5, string? Front, string[] Parts);

    static string CardPath(string full, string p)
    {
        string s = "/" + Path.GetRelativePath(full, p).Replace(Path.DirectorySeparatorChar, '/');
        if (s.Any(c => c < ' ' || c > '~'))
            throw new OnlineManifestException($"{s}: not a printable-ASCII path (ONLINE.MAN holds ASCII paths): rename it");
        return s;
    }

    static string Md5Of(string path)
    {
        using var f = File.OpenRead(path);
        return Convert.ToHexString(MD5.HashData(f)).ToLowerInvariant();
    }

    static List<Found> Discs(string full, SwitchboardManifest manifest, List<string>? notes)
    {
        string? online = Directory.Exists(full)
            ? Directory.EnumerateDirectories(full).FirstOrDefault(d => Path.GetFileName(d).Equals(OnlineIndex.Folder, StringComparison.OrdinalIgnoreCase))
            : null;
        if (online == null) return [];
        var byId = new Dictionary<uint, SwitchboardDisc>();
        foreach (var d in manifest.Discs) byId.TryAdd(d.MatchId, d);
        var o = new List<Found>();
        foreach (var cue in Directory.EnumerateFiles(online, "*", SearchOption.AllDirectories).Where(p => p.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)))
        {
            if (OnlineIndex.ReadDisc(cue) is not { } got) continue;
            string mid = got.MatchId.ToString("X8", CultureInfo.InvariantCulture);
            if (!byId.TryGetValue(got.MatchId, out var e))
            {
                notes?.Add($"{CardPath(full, cue)}: match id {mid} is not in switchboard's games.json at {SwitchboardManifest.Commit}, left out of {Name}");
                continue;
            }
            if (OnlineIndex.Track1(cue) is not string t1 || !File.Exists(t1)) continue;
            string md5 = Md5Of(t1), cp = CardPath(full, cue);
            o.Add(new Found(e.Disc, mid, cp, CardPath(full, t1), md5, e.FrontOf(md5), cp.Split('/')));
        }
        // by disc, then cue path (component by component, case-folded), as onlineman.py sorts
        o.Sort((a, b) => string.CompareOrdinal(a.Disc, b.Disc) is int c && c != 0 ? c : OnlineIndex.ComparePaths(a.Parts, b.Parts));
        return o;
    }

    static string FrontOf(List<Found> found)
    {
        var known = found.Where(d => d.Front != null).Select(d => d.Front!).Distinct().ToList();
        if (known.Count > 1)
            throw new OnlineManifestException(
                $"the discs were built with different fronts (switchboard: {string.Join(", ", found.Where(d => d.Front == "switchboard").Select(d => d.Disc))}; " +
                $"aether: {string.Join(", ", found.Where(d => d.Front == "aether").Select(d => d.Disc))}): make them again with one");
        if (known.Count == 0)
            throw new OnlineManifestException(
                $"no disc's Track 01 is one switchboard's games.json at {SwitchboardManifest.Commit} lists ({string.Join(", ", found.Select(d => d.Disc))}): make them again at the pin");
        return known[0];
    }

    /// <summary>A JSON string as Python's json.dumps writes printable ASCII.</summary>
    static string J(string s) => "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";

    /// <summary>The file's bytes; null when the card has no switchboard discs. OnlineManifestException when refused.
    /// manifest: the pinned games.json (SwitchboardManifest.Embedded); commit: its pin (SwitchboardManifest.Commit).</summary>
    public static byte[]? Build(string card, DateTime nowUtc, SwitchboardManifest? manifest = null, string? aetherBuild = null,
                                string? commit = null, List<string>? notes = null)
    {
        string full = Path.GetFullPath(card);
        manifest ??= SwitchboardManifest.Embedded;
        var found = Discs(full, manifest, notes);
        if (found.Count == 0) return null;
        var sb = new StringBuilder();
        sb.Append("{\"format\":").Append(Format.ToString(CultureInfo.InvariantCulture))
          .Append(",\"front\":").Append(J(FrontOf(found)))
          .Append(",\"aether_build\":").Append(J(aetherBuild ?? AetherBuildOf(full)))
          .Append(",\"switchboard_commit\":").Append(J(commit ?? SwitchboardManifest.Commit))
          .Append(",\"games_json_schema\":").Append(manifest.Schema.ToString(CultureInfo.InvariantCulture))
          .Append(",\"written\":").Append(J(nowUtc.ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", CultureInfo.InvariantCulture)))
          .Append(",\"discs\":[");
        for (int i = 0; i < found.Count; i++)
        {
            var d = found[i];
            if (i > 0) sb.Append(',');
            sb.Append("{\"disc\":").Append(J(d.Disc)).Append(",\"match_id\":").Append(J(d.MatchId)).Append(",\"cue\":").Append(J(d.Cue))
              .Append(",\"track01\":").Append(J(d.Track01)).Append(",\"track01_md5\":").Append(J(d.Md5)).Append('}');
        }
        sb.Append("]}");
        var data = Encoding.ASCII.GetBytes(sb.ToString());
        if (data.Length > Max)
            throw new OnlineManifestException($"{Name} would be {data.Length} bytes, over the {Max} the disc reads ({found.Count} discs): not written");
        return data;
    }

    /// <summary>Writes /aether/ONLINE.MAN (write-then-replace), or removes it when the card has no switchboard discs; on the
    /// confirmed volume only. A refusal removes an older file, then throws. Returns the bytes written (null: none).</summary>
    public static byte[]? Write(string card, string? confirmedIdentity = null, DateTime? nowUtc = null, SwitchboardManifest? manifest = null)
    {
        var fs = new Saves.CardFs(card, confirmedIdentity);
        fs.Verify();
        byte[]? data;
        try { data = Build(fs.Root, nowUtc ?? DateTime.UtcNow, manifest); }
        catch (OnlineManifestException)
        {
            if (!fs.Absent(SdPath)) fs.Delete(SdPath);
            throw;
        }
        if (data != null) fs.WriteReplace(SdPath, data);
        else if (!fs.Absent(SdPath)) fs.Delete(SdPath);
        return data;
    }
}
