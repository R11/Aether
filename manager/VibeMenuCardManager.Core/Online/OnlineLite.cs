// Aether Card Manager, GPL-3.0-or-later.
// Aether Online Lite: which feed games play from a plain disc on any drive (a burned CD-R, Rhea/Phoebe, MODE, Fenrir, a
// Satiator on another menu): the disc shows its own game's rooms and reboots itself back into the room (R11's switchboard
// main f13b9e3). The feed's per-game "lite" says so (asked of R11 for mkaether.py, 2026-12-15); an entry without it
// falls back to FallbackDiscs, the discs known to be Lite before the feed carried the field. The field wins either way.

namespace VibeMenuCardManager.Core.Online;

public static class OnlineLite
{
    /// <summary>The Lite discs until the feed says: Saturn Bomberman, rebuilt for Lite at switchboard 4d17fbf (feed v0.11).</summary>
    public static readonly IReadOnlyList<string> FallbackDiscs = ["SBBOMB"];

    /// <summary>The game plays from a plain disc: the feed's "lite", else FallbackDiscs.</summary>
    public static bool Is(OnlineGame g) => g.Lite ?? (g.Disc is string d && FallbackDiscs.Contains(d, StringComparer.Ordinal));

    /// <summary>The list's Lite games (with a patch or not), in its order.</summary>
    public static OnlineGames Games(OnlineGames list) => new() { Games = [.. list.Games.Where(Is)], Origin = list.Origin, Notes = list.Notes };
}
