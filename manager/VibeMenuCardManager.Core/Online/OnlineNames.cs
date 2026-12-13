// Aether Card Manager, GPL-3.0-or-later.
// An Aether Online game's name on the card: the feed's display_name ("<plain retail title> (Aether)", switchboard main
// 7a0fee9), or its title without the player-count tags (4P, 2P, ...) + " (Aether)". Characters FAT/Windows refuse become
// spaces; a name another game's folder has gets " (2)", " (3)", ... Layout: AetherOnlineGames/<name>/<name>.cue +
// "<name> (Track NN).bin"; the .cue's FILE lines name the tracks in FILE order (one FILE per track, Redump split).
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

public static partial class OnlineNames
{
    [GeneratedRegex(@"\b\d+P\b", RegexOptions.IgnoreCase)] private static partial Regex Tag();
    [GeneratedRegex(@"\s+")] private static partial Regex Spaces();
    [GeneratedRegex("FILE \"[^\"]*\" BINARY")] private static partial Regex FileLine();
    const string Illegal = ":?*/\\\"<>|";

    public static string For(OnlineGame g) =>
        Clean(!string.IsNullOrWhiteSpace(g.DisplayName) ? g.DisplayName! : Tag().Replace(g.Title, " ").Trim() + " (Aether)");

    static string Clean(string s)
    {
        var chars = s.Select(c => c < ' ' || Illegal.Contains(c) ? ' ' : c).ToArray();
        return Spaces().Replace(new string(chars), " ").Trim().TrimEnd('.', ' ');
    }

    /// <summary>The name, or with " (2)", " (3)", ... when `taken` (the card's other folders) has it.</summary>
    public static string Unique(string name, ISet<string> taken)
    {
        if (!taken.Contains(name)) return name;
        for (int n = 2; ; n++) { var c = $"{name} ({n})"; if (!taken.Contains(c)) return c; }
    }

    public static string TrackFile(string name, int track) => $"{name} (Track {track:00}).bin";

    /// <summary>The .cue with every FILE line naming the new track files, in FILE order; everything else as it was.</summary>
    public static string RewriteCue(string cue, string name)
    {
        int track = 0;
        return FileLine().Replace(cue, _ => $"FILE \"{TrackFile(name, ++track)}\" BINARY");
    }
}
