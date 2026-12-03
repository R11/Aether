// Aether Card Manager, GPL-3.0-or-later.
// The Aether Online games list, online/games/aether_online_games.json: bundled with the app (embedded, so it cannot
// drift from the repo's file), fetched from the repo's main branch at start-up and kept in the app-data folder, so a
// game added there reaches every Card Manager without a new release. Offline, a 404, a timeout or a body that does not
// read leaves the kept copy as it was; with no kept copy the bundled one is used.
//
// The file: { "version": 1, "games": [ { "match_id": "E5C67C32", "title": "...", "title_keys": ["..."], "seats": 10,
// "min_players": 2, "per_saturn": 2, "mode": "lockstep" | "relay", "folder": "Saturn Bomberman (USA)", "base": [ { "product":
// "MK-81070", "region": "U", "version": "V1.003" } ], "name": "Saturn Bomberman" (optional: the name ONLINE.IDX shows), "patches": [ { "url": "<Base>patches/x.bps", "patch_crc32":
// "...", "source": { "crc32": "...", "size": n }, "target": { "crc32": "...", "size": n }, "file": "x (Track 01).bin" } ] } ] }
// "version" is the format's: a newer one than Version is not read (the bundled copy is used). A game that does not
// read is left out; a patch whose url is not under Base (this repo's online/games/ on main) is left out, so the
// Card Manager never downloads anything else -- never a game image.
using System.Net.Http.Headers;
using System.Reflection;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

/// <param name="Redump">the Redump DAT's name of the retail disc the patches are made from; Tosec: the TOSEC name whose
/// ISO is its Track 01's user data (tools/omsat/mkpatches.py); Track01Size/Track01Crc: Redump's Track 01.</param>
public sealed record OnlineBase(string Product, string Region, string Version, string? Redump = null, string? Tosec = null,
                                long Track01Size = 0, uint? Track01Crc = null);

/// <param name="File">the patched track's file name in the game's folder.</param>
public sealed record OnlinePatch(string Url, uint PatchCrc, uint SourceCrc, long SourceSize, uint TargetCrc, long TargetSize, string File);

/// <summary>A games-list game as the library knows it: its base disc's GAMES.DB key (the scanner's own matcher, so Sega's
/// "MK-81070" is the database's "81070") and the database's title ("Saturn Bomberman", "Keriotosse!").</summary>
public static class OnlineGameNames
{
    public static (string? Key, string? Title) Resolve(OnlineGame g, Formats.GamesDbData? db)
    {
        if (db == null || g.Base.FirstOrDefault() is not { } b) return (null, null);
        var m = new Match.Matcher(db.Records.Select(r => r.Key), db.Aliases).Match(b.Product, b.Region);
        if (m.Key is not string key) return (null, null);
        var rec = db.Records.FirstOrDefault(r => r.Key == key);
        return (key, rec?.TitleEn is { Length: > 0 } t ? t : null);
    }

    /// <summary>The games a user picks from: one a base disc (a disc with two entries, as KERIOTOSSE and KERIOTOSSE 4P,
    /// shows the one with a published patch, else the one with the most seats), in the list's order.</summary>
    public static List<OnlineGame> OnePerDisc(IEnumerable<OnlineGame> games)
    {
        var list = games.ToList();
        var keep = list.GroupBy(g => g.Base.FirstOrDefault()?.Product ?? "\0" + g.Title)
                       .Select(grp => grp.OrderByDescending(g => g.Patches.Count > 0).ThenByDescending(g => g.Seats).First()).ToHashSet();
        return [.. list.Where(keep.Contains)];
    }
}

/// <param name="Name">the list's display name for the disc (optional "name"): the title ONLINE.IDX shows first
/// (Card/OnlineIndex.Lines), so a disc shows "Die Hard Arcade", not its build tag or its base disc's library title.</param>
public sealed record OnlineGame(uint MatchId, string Title, IReadOnlyList<string> TitleKeys, int Seats, int MinPlayers, int PerSaturn,
                                string Mode, string Folder, IReadOnlyList<OnlineBase> Base, IReadOnlyList<OnlinePatch> Patches,
                                string? Name = null);

public sealed partial class OnlineGames
{
    public const int Version = 1;
    /// <summary>The list on the repo's main branch (a 404 until it is merged there).</summary>
    public const string Url = "https://raw.githubusercontent.com/likeagfeld/Aether/main/online/games/aether_online_games.json";
    /// <summary>Where patches may come from: the list's own folder.</summary>
    public static readonly string Base = Url[..(Url.LastIndexOf('/') + 1)];
    public const string CacheName = "aether_online_games.json";
    public static readonly TimeSpan Timeout = TimeSpan.FromSeconds(6);

    public required IReadOnlyList<OnlineGame> Games { get; init; }
    /// <summary>"bundled", "cache" or "fetched".</summary>
    public required string Origin { get; init; }

    [GeneratedRegex(@"^[0-9A-Fa-f]{8}$")] private static partial Regex Hex8();
    [GeneratedRegex(@"^[A-Za-z0-9][A-Za-z0-9 _.()!',&+\-]{0,63}$")] private static partial Regex SafeName();   // FAT-safe game titles

    /// <summary>(title key, seats, min players, per Saturn) for ONLINE.IDX: this list's games first, then the built-in
    /// table's keys this list does not have (OnlineIndex.Rules), so a list without a game never loses its seats.</summary>
    public (string Key, int Seats, int Min, int Per)[] Rules
    {
        get
        {
            var mine = Games.SelectMany(g => g.TitleKeys.Select(k => (Key: k.ToUpperInvariant(), g.Seats, Min: g.MinPlayers, Per: g.PerSaturn))).ToList();
            return [.. mine, .. Card.OnlineIndex.Rules.Where(r => !mine.Any(m => m.Key == r.Key))];
        }
    }

    static readonly Lazy<OnlineGames> BundledOnce = new(() =>
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(CacheName)
                      ?? throw new InvalidOperationException($"{CacheName} is not embedded");
        using var r = new StreamReader(s);
        return Parse(r.ReadToEnd(), "bundled") ?? throw new InvalidOperationException($"the bundled {CacheName} does not read");
    });

    public static OnlineGames Bundled => BundledOnce.Value;

    public static byte[] BundledBytes()
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(CacheName)!;
        using var m = new MemoryStream();
        s.CopyTo(m);
        return m.ToArray();
    }

    static uint? Crc(JsonElement e, string name) =>
        e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String && Hex8().IsMatch(v.GetString()!)
            ? Convert.ToUInt32(v.GetString(), 16) : null;

    static int? Int(JsonElement e, string name, int min, int max) =>
        e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out int i) && i >= min && i <= max ? i : null;

    static string? Str(JsonElement e, string name) =>
        e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;

    static IEnumerable<JsonElement> Arr(JsonElement e, string name) =>
        e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Array ? v.EnumerateArray() : [];

    static OnlinePatch? ReadPatch(JsonElement p)
    {
        if (p.ValueKind != JsonValueKind.Object) return null;
        string? url = Str(p, "url"), file = Str(p, "file");
        if (url == null || file == null || !SafeName().IsMatch(file)) return null;
        if (!url.StartsWith(Base, StringComparison.Ordinal) || url.Contains("..", StringComparison.Ordinal) || url.Contains('?') || url.Contains('#'))
            return null;
        if (!p.TryGetProperty("source", out var s) || !p.TryGetProperty("target", out var t) || s.ValueKind != JsonValueKind.Object || t.ValueKind != JsonValueKind.Object)
            return null;
        if (Crc(p, "patch_crc32") is not uint pc || Crc(s, "crc32") is not uint sc || Crc(t, "crc32") is not uint tc) return null;
        if (!s.TryGetProperty("size", out var ss) || !ss.TryGetInt64(out long sz) || sz <= 0) return null;
        if (!t.TryGetProperty("size", out var ts) || !ts.TryGetInt64(out long tz) || tz <= 0 || tz > Array.MaxLength) return null;
        return new OnlinePatch(url, pc, sc, sz, tc, tz, file);
    }

    static OnlineBase ReadBase(JsonElement b)
    {
        long size = 0;
        uint? crc = null;
        if (b.TryGetProperty("track01", out var t) && t.ValueKind == JsonValueKind.Object)
        {
            if (t.TryGetProperty("size", out var z) && z.TryGetInt64(out long n) && n > 0) size = n;
            crc = Crc(t, "crc32");
        }
        return new OnlineBase(Str(b, "product")!, Str(b, "region") ?? "", Str(b, "version") ?? "", Str(b, "redump"), Str(b, "tosec"), size, crc);
    }

    static OnlineGame? ReadGame(JsonElement g)
    {
        if (g.ValueKind != JsonValueKind.Object) return null;
        if (Crc(g, "match_id") is not uint id || id == 0) return null;
        string? title = Str(g, "title"), folder = Str(g, "folder");
        if (string.IsNullOrWhiteSpace(title) || folder == null || !SafeName().IsMatch(folder)) return null;
        if (Int(g, "seats", 1, 255) is not int seats || Int(g, "min_players", 1, 255) is not int min || Int(g, "per_saturn", 1, 2) is not int per || min > seats)
            return null;
        var keys = Arr(g, "title_keys").Where(k => k.ValueKind == JsonValueKind.String && !string.IsNullOrWhiteSpace(k.GetString()))
                                         .Select(k => k.GetString()!.ToUpperInvariant()).ToList();
        if (keys.Count == 0) keys.Add(title.ToUpperInvariant());
        var bases = Arr(g, "base").Where(b => b.ValueKind == JsonValueKind.Object && Str(b, "product") != null)
                                    .Select(ReadBase).ToList();
        var patches = Arr(g, "patches").Select(ReadPatch).OfType<OnlinePatch>().ToList();
        string? name = Str(g, "name") is { } n && !string.IsNullOrWhiteSpace(n) ? n : null;
        return new OnlineGame(id, title, keys, seats, min, per, Str(g, "mode") ?? "relay", folder, bases, patches, name);
    }

    /// <summary>The list, or null when it does not read or is of a newer format than this app reads.</summary>
    public static OnlineGames? Parse(string json, string origin)
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object || Int(root, "version", 1, int.MaxValue) is not int v || v > Version) return null;
            if (!root.TryGetProperty("games", out var games) || games.ValueKind != JsonValueKind.Array) return null;
            return new OnlineGames { Games = [.. games.EnumerateArray().Select(ReadGame).OfType<OnlineGame>()], Origin = origin };
        }
        catch (JsonException) { return null; }
    }

    /// <summary>The kept copy in `dir` when it reads, else the bundled one.</summary>
    public static OnlineGames Load(string dir)
    {
        try
        {
            string p = Path.Combine(dir, CacheName);
            if (File.Exists(p) && Parse(File.ReadAllText(p), "cache") is { } kept) return kept;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return Bundled;
    }

    /// <summary>Fetches Url; when it reads, keeps it in `dir` (write then replace) and returns it. Null, and the kept
    /// copy untouched, whenever it cannot be had (offline, timeout, 404, a body that does not read).</summary>
    public static async Task<OnlineGames?> FetchAsync(HttpClient http, string dir, CancellationToken token = default)
    {
        string body;
        try
        {
            using var cts = CancellationTokenSource.CreateLinkedTokenSource(token);
            cts.CancelAfter(Timeout);
            using var req = new HttpRequestMessage(HttpMethod.Get, Url);
            req.Headers.UserAgent.Add(new ProductInfoHeaderValue("AetherCardManager", About.Credits.Version));
            using var resp = await http.SendAsync(req, cts.Token).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode) return null;
            body = await resp.Content.ReadAsStringAsync(cts.Token).ConfigureAwait(false);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or OperationCanceledException or InvalidOperationException)
        {
            return null;
        }
        if (Parse(body, "fetched") is not { } got) return null;
        try
        {
            Directory.CreateDirectory(dir);
            string p = Path.Combine(dir, CacheName), tmp = p + ".tmp";
            File.WriteAllText(tmp, body);
            File.Move(tmp, p, overwrite: true);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return got;
    }
}
