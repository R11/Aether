// Aether Card Manager, GPL-3.0-or-later.
// R11's switchboard games manifest (github.com/R11/switchboard games.json, BSD-3-Clause; his docs/patch-your-own.md):
// the online discs a switchboard release makes, each by match id with its name, method (lockstep or relay; "none" for
// SBLOBBY and SBLINK), seats, min players and players per Saturn. Pinned at one commit (Commit; mirrored in
// tools/omsat/sbmanifest.py PIN), the file at that commit kept in the repo as online/games/switchboard_games.json and
// bundled, so it is never fetched at run time. A disc's match id moves when its hook changes (Saturn Bomberman's
// moves when R11's PR #6 merges): the pin and the Aether patch built for it move together.
//
// Join (OnlineGames.WithSwitchboard): our games list stays the source of our patches; an entry whose match id the
// manifest has takes the manifest's seats, min players and players per Saturn (except a field the entry lists in its
// "keep", e.g. Saturn Bomberman's two pads a console, which the manifest gives as one); a manifest disc with no Aether
// entry is added as coming soon (no patch, so never offered for making, and never naming a line of ONLINE.IDX).
using System.Reflection;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online;

public sealed record SwitchboardDisc(string Disc, uint MatchId, string Name, string DiscTitle, string Method, int Seats, int MinPlayers, int PerSaturn);

public sealed class SwitchboardManifest
{
    /// <summary>The switchboard commit the manifest is pinned at: the one place to move it.</summary>
    public const string Commit = "29591a0";
    public const string Url = "https://raw.githubusercontent.com/R11/switchboard/" + Commit + "/games.json";
    public const string ResourceName = "switchboard_games.json";

    public required IReadOnlyList<SwitchboardDisc> Discs { get; init; }

    static readonly Lazy<SwitchboardManifest> EmbeddedOnce = new(() =>
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(ResourceName)
                      ?? throw new InvalidOperationException($"{ResourceName} is not embedded");
        using var r = new StreamReader(s);
        return Parse(r.ReadToEnd()) ?? throw new InvalidOperationException($"the bundled {ResourceName} does not read");
    });

    /// <summary>The bundled manifest (the pinned commit's games.json).</summary>
    public static SwitchboardManifest Embedded => EmbeddedOnce.Value;

    static string? Str(JsonElement e, string n) => e.TryGetProperty(n, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
    static int? Int(JsonElement e, string n) => e.TryGetProperty(n, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out int i) ? i : null;

    /// <summary>Schema 1; a disc that does not read is left out. Null for another schema or a body that does not read.</summary>
    public static SwitchboardManifest? Parse(string json)
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object || Int(root, "schema") != 1) return null;
            if (!root.TryGetProperty("discs", out var discs) || discs.ValueKind != JsonValueKind.Array) return null;
            var list = new List<SwitchboardDisc>();
            foreach (var d in discs.EnumerateArray())
            {
                if (d.ValueKind != JsonValueKind.Object || Str(d, "disc") is not { } disc || Str(d, "match_id") is not { Length: 8 } id
                    || !uint.TryParse(id, System.Globalization.NumberStyles.HexNumber, null, out uint mid)) continue;
                int seats = Int(d, "seats") ?? 0, min = Int(d, "min_players") ?? 0, per = Int(d, "players_per_saturn") ?? 0;
                list.Add(new SwitchboardDisc(disc, mid, Str(d, "name") ?? disc, Str(d, "disc_title") ?? "", Str(d, "method") ?? "none", seats, min, per));
            }
            return new SwitchboardManifest { Discs = list };
        }
        catch (JsonException) { return null; }
    }

    /// <summary>The online discs (lockstep or relay, sane seats), by match id.</summary>
    public Dictionary<uint, SwitchboardDisc> Playable() =>
        Discs.Where(d => d.Method is "lockstep" or "relay" && d.Seats is >= 1 and <= 255 && d.MinPlayers is >= 1 and <= 255
                         && d.MinPlayers <= d.Seats && d.PerSaturn is >= 1 and <= 2)
             .GroupBy(d => d.MatchId).ToDictionary(g => g.Key, g => g.First());

    /// <summary>Our games whose match id the manifest does not have (tools/omsat/sbmanifest.py check says the same).</summary>
    public IEnumerable<OnlineGame> Missing(OnlineGames list)
    {
        var ids = Playable();
        return list.Games.Where(g => !ids.ContainsKey(g.MatchId));
    }
}
