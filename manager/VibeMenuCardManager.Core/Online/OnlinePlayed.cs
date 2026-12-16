// Aether Card Manager, GPL-3.0-or-later.
// "Played on real Saturns": the feed's per-game "played" date (a clean two-Saturn game), kept across rebuilds.

namespace VibeMenuCardManager.Core.Online;

public static class OnlinePlayed
{
    /// <summary>The game's chip text and whether it is a warning.</summary>
    public static (string Text, bool Warn) Chip(OnlineGame g) =>
        g.Played is not null || g.Hardware == "proven" ? ("Played on real Saturns", false) : ("Not yet played on real Saturns", true);
}
