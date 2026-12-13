// Aether Card Manager, GPL-3.0-or-later.
// Renaming the Aether Online discs already on a card to their names (OnlineNames: the feed's display_name), as
// AetherOnlineGames/<name>/<name>.cue + "<name> (Track NN)<its own extension>". Plan lists each card disc (matched to the
// feed by match id, OnlineUpdates.CardDiscs) whose folder, .cue or track files are not under its name; Stage puts the
// ones that can be renamed on the card's staged changes, and Save changes runs them as one more MovePlan beside the
// disc-set organize and the online buckets (CardEditSession.MovePlans): the same journal (/aether/DISCSET.JNL), the same
// undo on a failure, the same put-back by the next save when a card is pulled part-way.
// Moves only, all inside the card: each track renamed in its folder, then the folder. The .cue's new text is the only
// write: it goes on the card as "<name>.cue.tmp" before the journal (a file the card scan and ONLINE.IDX never read),
// and the journal's moves set the old .cue aside as "<old>.cue.bak" (kept, nothing is deleted) and move the .tmp in as
// "<name>.cue", so a journal put back always gives the old disc whole. Every file in the folder is checked after the
// moves, size and md5 against what it was before (the .cue against its new text); any difference undoes the save.
// A game is skipped, with its reason, when its cue is not one FILE per track, its folder holds another .cue, a file its
// cue names is missing, or anything would land on a name already on the card (never moved onto, never numbered).
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.Core.Online;

/// <param name="OldFolder">the disc's card folder now ("AetherOnlineGames/SBGH").</param>
/// <param name="NewFolder">its folder after the rename (the same folder when only its files are renamed).</param>
/// <param name="Skip">why it is not renamed (null: it is).</param>
public sealed record OnlineRenameItem(string OldFolder, string NewFolder, string? Skip);

public static class OnlineRename
{
    public const string SetName = "the Aether Online names";

    static string Dir(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[..i] : "";
    static string Name(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[(i + 1)..] : p;
    static string Join(string a, string b) => a == "" ? b : a + "/" + b;
    static string H(string root, string sd) => sd == "" ? root : Path.Combine(root, sd.Replace('/', Path.DirectorySeparatorChar));
    static bool Same(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);

    /// <summary>One disc's rename, read from the card: its .cue, the new .cue text and (old, new) for each track file.</summary>
    sealed record Disc(string Folder, string NewFolder, string Cue, string NewCue, IReadOnlyList<(string From, string To)> Files);

    /// <summary>The card's online discs the feed knows (by match id) that are not under their names, each with its new
    /// folder or why it is skipped. A disc already under its name is not listed.</summary>
    public static IReadOnlyList<OnlineRenameItem> Plan(string root, OnlineGames feed)
    {
        var discs = OnlineUpdates.CardDiscs(root);
        var found = new List<(string Folder, string Name)>();
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var g in feed.Games)
            if (discs.TryGetValue(g.MatchId, out var d) && seen.Add(d.Folder)) found.Add((d.Folder, OnlineNames.For(g)));
        // two games of one name: the one already under it keeps it, the next gets " (2)"
        var names = new HashSet<string>(found.Where(f => Same(Name(f.Folder), f.Name)).Select(f => f.Name), StringComparer.OrdinalIgnoreCase);
        var o = new List<OnlineRenameItem>();
        foreach (var (folder, baseName) in found)
        {
            string name = Same(Name(folder), baseName) ? baseName : OnlineNames.Unique(baseName, names);
            names.Add(name);
            var (disc, skip) = Read(root, folder, name);
            if (disc == null && skip == null) continue;                  // already under its name
            o.Add(new OnlineRenameItem(folder, Join(Dir(folder), name), skip));
        }
        return o;
    }

    /// <summary>The disc in `folder` and its rename to `name`: (null, null) when it is under that name already, (null,
    /// why) when it cannot be renamed.</summary>
    static (Disc? Disc, string? Skip) Read(string root, string folder, string name)
    {
        string dir = H(root, folder);
        List<string> entries;
        try { entries = [.. Directory.EnumerateFileSystemEntries(dir).Select(Path.GetFileName).OfType<string>()]; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return (null, $"its folder does not read ({e.Message})"); }
        var cues = entries.Where(n => n.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && File.Exists(Path.Combine(dir, n))).ToList();
        if (cues.Count != 1) return (null, "its folder holds more than one .cue");
        string cue = cues[0];
        if (Encoding.Latin1.GetString(Encoding.Latin1.GetBytes(name)) != name) return (null, "its name has characters a .cue cannot hold");
        string text;
        try { text = File.ReadAllText(Path.Combine(dir, cue), Encoding.Latin1); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return (null, $"its cue does not read ({e.Message})"); }
        if (OnlineNames.RenameCue(text, name) is not { } r) return (null, "its cue is not in the expected form");
        string newCue = name + ".cue";
        if (Same(Name(folder), name) && Same(cue, newCue) && r.Files.All(f => Same(f.From, f.To))) return (null, null);

        bool Has(string n) => entries.Contains(n, StringComparer.OrdinalIgnoreCase);
        foreach (var (from, _) in r.Files)
            if (!Has(from)) return (null, $"{from}, a file its cue names, is not in its folder");
        string newFolder = Join(Dir(folder), name);
        if (!Same(newFolder, folder) && (Directory.Exists(H(root, newFolder)) || File.Exists(H(root, newFolder))))
            return (null, $"a folder named {name} is already on the card");
        foreach (var (from, to) in r.Files)
            if (!Same(from, to) && Has(to)) return (null, $"a file named {to} is already in its folder");
        if (!Same(cue, newCue) && Has(newCue)) return (null, $"a file named {newCue} is already in its folder");
        if (Has(cue + ".bak")) return (null, $"a file named {cue}.bak is already in its folder");
        string After(string n) => r.Files.Where(f => Same(f.From, n)).Select(f => f.To).FirstOrDefault() ?? n;
        foreach (var n in entries.Select(n => Join(newFolder, After(n))).Append(Join(newFolder, newCue)))
            if (Encoding.UTF8.GetByteCount(n) > 255) return (null, $"{n} would be longer than the 255 bytes a card path can have");
        return (new Disc(folder, newFolder, cue, r.Cue, r.Files), null);
    }

    /// <summary>Puts the games that can be renamed on the card's staged changes (Save changes renames them).</summary>
    public static void Stage(CardLoad load, IReadOnlyList<OnlineRenameItem> items)
    {
        foreach (var i in items.Where(i => i.Skip == null))
            if (!load.OnlineRenames.Any(s => Same(s.OldFolder, i.OldFolder))) load.OnlineRenames.Add(i);
    }

    /// <summary>The moves Save changes runs for the staged renames, read again from the card: per game, each track file
    /// renamed, the old .cue set aside as .cue.bak, the new .cue (written before the journal as .cue.tmp) moved in, then
    /// the folder. `taken`: destinations other plans of the same save use.</summary>
    public static MovePlan Moves(string root, IReadOnlyList<OnlineRenameItem> items, ISet<string>? taken = null)
    {
        var plan = new MovePlan { SetName = SetName, VerifyMd5 = true };
        var dests = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var item in items)
        {
            var (d, skip) = Read(root, item.OldFolder, Name(item.NewFolder));
            if (skip != null) { plan.Errors.Add($"{item.OldFolder}: {skip}"); continue; }
            if (d == null) continue;                                       // under its name already
            if (!Same(d.NewFolder, item.NewFolder)) { plan.Errors.Add($"{item.OldFolder}: its new folder is not {item.NewFolder} any more"); continue; }
            if (taken?.Contains(d.NewFolder) == true || !dests.Add(d.NewFolder)) { plan.Errors.Add($"two moves would land on {d.NewFolder}"); continue; }
            string f = d.Folder, name = Name(d.NewFolder), tmp = Join(f, name + ".cue.tmp");
            foreach (var (from, to) in d.Files)
                if (!Same(from, to)) plan.Steps.Add(new MoveStep("move", Join(f, from), Join(f, to)));
            plan.Steps.Add(new MoveStep("move", Join(f, d.Cue), Join(f, d.Cue + ".bak")));
            plan.Steps.Add(new MoveStep("move", tmp, Join(f, name + ".cue")));
            if (!Same(f, d.NewFolder)) plan.Steps.Add(new MoveStep("move", f, d.NewFolder));
            plan.PreWrites.Add((tmp, Encoding.Latin1.GetBytes(d.NewCue)));
            plan.Images[Join(f, d.Cue)] = Join(d.NewFolder, name + ".cue");
        }
        return plan;
    }

    /// <summary>Each file a plan moves (a moved folder's, all of them), by its path after the plan: its size and md5,
    /// read now (before the moves, after the plan's PreWrites are on the card).</summary>
    public static Dictionary<string, (long Size, string Md5)> Snapshot(string root, MovePlan plan)
    {
        var o = new Dictionary<string, (long, string)>(StringComparer.OrdinalIgnoreCase);
        void Add(string sd)
        {
            string after = plan.Remap(sd);
            if (o.ContainsKey(after)) return;
            o[after] = (new FileInfo(H(root, sd)).Length, Md5(H(root, sd)));
        }
        foreach (var s in plan.Steps.Where(s => s.Kind == "move"))
        {
            string h = H(root, s.From);
            if (Directory.Exists(h))
                foreach (var file in Directory.EnumerateFiles(h, "*", SearchOption.AllDirectories))
                    Add(Join(s.From, Path.GetRelativePath(h, file).Replace(Path.DirectorySeparatorChar, '/')));
            else if (File.Exists(h)) Add(s.From);
        }
        return o;
    }

    /// <summary>Every file of a Snapshot at its new path with the same size and md5; an IOException names the first that is not.</summary>
    public static void Verify(string root, IReadOnlyDictionary<string, (long Size, string Md5)> snapshot)
    {
        foreach (var (sd, (size, md5)) in snapshot)
        {
            string h = H(root, sd);
            if (!File.Exists(h)) throw new IOException($"/{sd} is not there after the move");
            if (new FileInfo(h).Length != size || !string.Equals(Md5(h), md5, StringComparison.Ordinal))
                throw new IOException($"/{sd}: its size and md5 are not what they were before the move");
        }
    }

    static string Md5(string path)
    {
        using var f = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20);
        return Convert.ToHexStringLower(MD5.HashData(f));
    }
}
