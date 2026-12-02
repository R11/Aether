// Aether Card Manager, GPL-3.0-or-later.
// /aether/ONLINE.IDX: the Aether Online discs in the card's AetherOnlineGames/ folder (R11's switchboard discs, made by
// mkonline.py, each in a folder named after its game), for the menu's Create a room list and the helper's LOAD (menu/app/onnet.c games_load). A
// port of tools/omsat/online_idx.py; each disc's match id and title are read as online/sbhelper/sbhelper.py read_disc
// reads them (Track 01's ISO9660, XBAND/XBAND.BIN, the mkdisc.py payload at its end). One ASCII line per disc:
//     <match id, 8 hex> <seats> <min players> <per Saturn> <folder>\t<title>\n
// with <folder> relative to the card root, '/' separated, ending '/'. Seats, minimum and players per Saturn come from
// the Aether Online games list (Online/OnlineGames.cs: its title keys, then Rules for the keys it does not have; first
// title that contains a key), else 2 / 2 / 1.
// Where it differs from online_idx.py: no online discs removes the file (online_idx.py writes it empty; onnet.c reads a
// missing file and an empty one the same: no games); over the menu's 319 bytes (onnet.c s_idx) the last whole lines are
// left out (online_idx.py refuses and writes nothing); a title byte outside ASCII becomes '?' (online_idx.py fails).
//
// Art: an online disc needs no mapping. mkdisc.py rewrites only XBAND.BIN's extent and its directory record, and the
// patch steps (mkbomb.py: the IP's first-read address and jump literal; mkgh/mkfm/mkdh/mkwh.py: the disc's own IP with
// a hook in its tail; mkdt.py: the Duke Nukem 3D disc's DUKEIP.BIN) keep the source disc's System ID, so the card scan gives AetherOnlineGames/<game>/<game>.cue Saturn
// Bomberman's own key and ART.PAK its cover (OnlineIndexTests.An_online_disc_scans_to_its_base_games_key).
using System.Buffers.Binary;
using System.Text;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Card;

public static partial class OnlineIndex
{
    public const string Name = "ONLINE.IDX";
    public const string SdPath = "/aether/" + Name;
    public const int MaxGames = 5;      // onnet.c ON_GAMES
    public const int MaxBytes = 319;    // onnet.c s_idx, less its terminator

    /// <summary>The card's folder of online discs (any case).</summary>
    public const string Folder = "AetherOnlineGames";

    /// <summary>(title key, seats, min players, players per Saturn): any title containing the key, as the helper's
    /// ROOM_GAMES; from R11's docs/games.md; first match wins. The built-in table, under the games list's own keys.</summary>
    public static readonly (string Key, int Seats, int Min, int Per)[] Rules =
    [
        ("BOMBERMAN", 10, 2, 2),       // Saturn Bomberman: 2-10 players, two pads a console
        ("GUARDIAN HEROES", 6, 2, 1),
        ("FIGHTERS MEGAMIX", 2, 2, 1),
        ("DIE HARD", 2, 2, 1),
        ("DEATH TANK", 7, 2, 1),
        ("WINTER HEAT", 4, 2, 1),
        ("KERIOTOSSE", 4, 2, 1),       // 4 consoles, one player each (the Aether port of the user's K10a)
    ];

    const int Sector = 2352, User = 2048, PayloadSize = 216;
    static readonly (string Magic, int Extra)[] Magics = [("FDP2", 0), ("FDP3", 4), ("FDP4", 24)];   // FDP3: a mailbox; FDP4: then the save

    [GeneratedRegex("FILE\\s+\"([^\"]+)\"[^\\n]*\\n\\s*TRACK\\s+0?1\\s+MODE1/2352", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex Track1Re();

    /// <summary>Track 01's file beside the cue when it is MODE1/2352, else null (sbhelper _cue_track1).</summary>
    static string? Track1(string cue)
    {
        string text;
        try { text = File.ReadAllText(cue, Encoding.Latin1); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
        if (text.Length > 65536) text = text[..65536];
        var m = Track1Re().Match(text);
        return m.Success ? Path.Combine(Path.GetDirectoryName(cue)!, m.Groups[1].Value) : null;
    }

    /// <summary>A sector's user data, short (or empty) past the end of the file, as Python's f.read is.</summary>
    static byte[] ReadUser(FileStream f, long lba)
    {
        long at = lba * Sector + 16;
        if (at >= f.Length) return [];
        f.Position = at;
        var b = new byte[(int)Math.Min(User, f.Length - at)];
        f.ReadExactly(b);
        return b;
    }

    static byte[] ReadExtent(FileStream f, long lba, long size)
    {
        var o = new List<byte>();
        for (long k = 0; k < (size + User - 1) / User; k++) o.AddRange(ReadUser(f, lba + k));
        return o.Count > size ? o.GetRange(0, (int)size).ToArray() : o.ToArray();
    }

    /// <summary>sbhelper _iso_records: (name, lba, size, isDir) for a directory's records; stops at a malformed one.</summary>
    static IEnumerable<(string Name, uint Lba, uint Size, bool Dir)> Records(FileStream f, long lba, long size)
    {
        var raw = ReadExtent(f, lba, size);
        int i = 0;
        while (i < raw.Length)
        {
            int n = raw[i];
            if (n == 0) { i = (i / User + 1) * User; continue; }
            var e = raw.AsSpan(i, Math.Min(n, raw.Length - i));
            if (n < 34 || 33 + e[32] > n) yield break;
            var nm = e[33..Math.Min(e.Length, 33 + e[32])];
            string name = new string([.. nm.ToArray().Select(c => c < 0x80 ? (char)c : '\uFFFD')]).Split(';')[0].ToUpperInvariant();
            yield return (name, BinaryPrimitives.ReadUInt32LittleEndian(e[2..6]), BinaryPrimitives.ReadUInt32LittleEndian(e[10..14]), (e[25] & 2) != 0);
            i += n;
        }
    }

    /// <summary>(match id, title) from the payload mkdisc.py put in XBAND/XBAND.BIN, or null when the disc has none
    /// (sbhelper read_disc).</summary>
    public static (uint MatchId, string Title)? ReadDisc(string cue)
    {
        string? bin = Track1(cue);
        if (bin == null) return null;
        byte[] blob;
        try
        {
            using var f = File.OpenRead(bin);
            var pvd = ReadUser(f, 16);
            if (pvd.Length < 6 || !pvd.AsSpan(1, 5).SequenceEqual("CD001"u8)) return null;
            uint rootLba = BinaryPrimitives.ReadUInt32LittleEndian(pvd.AsSpan(158, 4)), rootSize = BinaryPrimitives.ReadUInt32LittleEndian(pvd.AsSpan(166, 4));
            var xb = Records(f, rootLba, rootSize).FirstOrDefault(r => r.Name == "XBAND" && r.Dir);
            if (xb.Name == null) return null;
            var fb = Records(f, xb.Lba, xb.Size).FirstOrDefault(r => r.Name == "XBAND.BIN" && !r.Dir);
            if (fb.Name == null || fb.Size > 4 << 20) return null;
            blob = ReadExtent(f, fb.Lba, fb.Size);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException or IndexOutOfRangeException)
        {
            return null;
        }
        foreach (var (magic, extra) in Magics)
        {
            var m = Encoding.ASCII.GetBytes(magic);
            for (int at = blob.AsSpan().IndexOf(m); at >= 0; at = Next(blob, m, at + 1))
            {
                if (at + PayloadSize + extra > blob.Length) continue;
                var v = blob.AsSpan(at, PayloadSize);
                uint id = BinaryPrimitives.ReadUInt32BigEndian(v[8..]);
                long sizes = 0;
                foreach (int o in new[] { 204, 208, 212 }) sizes += ((long)BinaryPrimitives.ReadUInt32BigEndian(v[o..]) + 3) / 4 * 4;
                if (id != 0 && at + PayloadSize + extra + sizes == blob.Length)
                {
                    var t = v.Slice(16, 32);
                    int nul = t.IndexOf((byte)0);
                    if (nul >= 0) t = t[..nul];
                    return (id, new string([.. t.ToArray().Select(c => c < 0x80 ? (char)c : '?')]));
                }
            }
        }
        return null;
    }

    static int Next(byte[] b, byte[] m, int from)
    {
        if (from >= b.Length) return -1;
        int k = b.AsSpan(from).IndexOf(m);
        return k < 0 ? -1 : from + k;
    }

    /// <summary>Python's Windows path order (sorted Path objects): component by component, each case-folded.</summary>
    static int ComparePaths(string[] a, string[] b)
    {
        for (int i = 0; i < Math.Min(a.Length, b.Length); i++)
        {
            int c = string.CompareOrdinal(a[i].ToLowerInvariant(), b[i].ToLowerInvariant());
            if (c != 0) return c;
        }
        return a.Length.CompareTo(b.Length);
    }

    /// <summary>The card's ONLINE.IDX lines, in online_idx.py's order, at most MaxGames (its entries()).</summary>
    public static List<string> Lines(string card, Online.OnlineGames? games = null)
    {
        string full = Path.GetFullPath(card);
        string? online = Directory.Exists(full)
            ? Directory.EnumerateDirectories(full).FirstOrDefault(d => Path.GetFileName(d).Equals(Folder, StringComparison.OrdinalIgnoreCase))
            : null;
        if (online == null) return [];
        var cues = Directory.EnumerateFiles(online, "*", SearchOption.AllDirectories)
                            .Where(p => p.EndsWith(".cue", StringComparison.OrdinalIgnoreCase))
                            .Select(p => (Path: p, Parts: Path.GetRelativePath(online, p).Split(Path.DirectorySeparatorChar)))
                            .ToList();
        cues.Sort((x, y) => ComparePaths(x.Parts, y.Parts));
        var rules = (games ?? Online.OnlineGames.Bundled).Rules;
        var lines = new List<string>();
        foreach (var (cue, _) in cues)
        {
            if (ReadDisc(cue) is not { } got) continue;
            string dir = Path.GetDirectoryName(cue)!;
            string title = got.Title.ToUpperInvariant();
            var (seats, min, per) = rules.FirstOrDefault(r => title.Contains(r.Key, StringComparison.Ordinal)) is { Key: not null } r
                ? (r.Seats, r.Min, r.Per) : (2, 2, 1);
            string folder = Path.GetRelativePath(full, dir).Replace(Path.DirectorySeparatorChar, '/') + "/";
            lines.Add(string.Create(System.Globalization.CultureInfo.InvariantCulture, $"{got.MatchId:X8} {seats} {min} {per} {folder}\t{got.Title}\n"));
        }
        return lines.Count > MaxGames ? lines[..MaxGames] : lines;
    }

    /// <summary>The lines the file gets: Lines, less any last whole lines past MaxBytes.</summary>
    static List<string> Fitted(string card, Online.OnlineGames? games)
    {
        var o = new List<string>();
        int total = 0;
        foreach (var l in Lines(card, games))
        {
            int n = Encoding.ASCII.GetByteCount(l);
            if (total + n > MaxBytes) break;
            o.Add(l);
            total += n;
        }
        return o;
    }

    /// <summary>The file's bytes, or null when the card has no online discs (then there is no file).</summary>
    public static byte[]? Build(string card, Online.OnlineGames? games = null) => Fitted(card, games) is { Count: > 0 } l ? Encoding.ASCII.GetBytes(string.Concat(l)) : null;

    /// <summary>Writes /aether/ONLINE.IDX (write-then-replace), or removes it when the card has no online discs; on the
    /// confirmed volume only. Returns the lines written.</summary>
    public static List<string> Write(string card, string? confirmedIdentity = null, Online.OnlineGames? games = null)
    {
        var lines = Fitted(card, games);
        var fs = new Saves.CardFs(card, confirmedIdentity);
        fs.Verify();
        if (lines.Count > 0) fs.WriteReplace(SdPath, Encoding.ASCII.GetBytes(string.Concat(lines)));
        else if (!fs.Absent(SdPath)) fs.Delete(SdPath);
        return lines;
    }
}
