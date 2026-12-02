// Aether Card Manager, GPL-3.0-or-later.
// /aether/ONLINE.IDX: the card's AetherOnlineGames/ discs (R11's switchboard discs, made by mkonline.py) as tools/omsat/online_idx.py
// writes them, read with AetherOnlineGames/sbhelper's read_disc rule. The fixture disc is AetherOnlineGames/sbhelper/tests/test_games.py's
// make_disc: a MODE1/2352 Track 01 whose ISO9660 holds XBAND/XBAND.BIN = an image (with its own "FDP2" string) + the
// payload + the library, IP and FLD_KNL it sizes.
using System.Buffers.Binary;
using System.Diagnostics;
using System.Text;
using System.Text.Json;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Tests.Card;

public static class OnlineDiscFixture
{
    const int Sector = 2352, User = 2048;
    static readonly byte[] Sync = [0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00];

    static byte[] Rec(string name, int lba, int size, bool dir)
    {
        var n = Encoding.ASCII.GetBytes(name);
        var r = new byte[33 + n.Length + (n.Length + 1) % 2];
        r[0] = (byte)r.Length;
        BinaryPrimitives.WriteUInt32LittleEndian(r.AsSpan(2), (uint)lba);
        BinaryPrimitives.WriteUInt32BigEndian(r.AsSpan(6), (uint)lba);
        BinaryPrimitives.WriteUInt32LittleEndian(r.AsSpan(10), (uint)size);
        BinaryPrimitives.WriteUInt32BigEndian(r.AsSpan(14), (uint)size);
        r[25] = (byte)(dir ? 2 : 0);
        r[32] = (byte)n.Length;
        n.CopyTo(r, 33);
        return r;
    }

    static byte[] Pad4(byte[] b) => [.. b, .. new byte[(4 - b.Length % 4) % 4]];

    /// <summary>A switchboard disc at folder/stem.cue. magic FDP2 / FDP3 (+4 mailbox bytes) / FDP4 (+24);
    /// ip: the Track 01 sector 0 (a System ID), else zeros.</summary>
    public static string Make(string folder, string stem, uint matchId, string title, bool payload = true,
                              string trackMode = "MODE1/2352", string magic = "FDP2", byte[]? ip = null)
    {
        Directory.CreateDirectory(folder);
        byte[] image = [.. new byte[100], .. "FDP2"u8.ToArray(), .. Enumerable.Repeat((byte)0x11, 300)];
        byte[] lib = [.. Enumerable.Repeat((byte)'L', 1001)], ipf = [.. Enumerable.Repeat((byte)'I', 0x200)], fld = [.. Enumerable.Repeat((byte)'F', 77)];
        var blob = new List<byte>(Pad4(image));
        if (payload)
        {
            var p = new byte[216];
            Encoding.ASCII.GetBytes(magic).CopyTo(p, 0);
            BinaryPrimitives.WriteUInt32BigEndian(p.AsSpan(4), 0x10004);
            BinaryPrimitives.WriteUInt32BigEndian(p.AsSpan(8), matchId);
            BinaryPrimitives.WriteUInt16BigEndian(p.AsSpan(12), 7);
            var t = Encoding.ASCII.GetBytes(title);
            t.AsSpan(0, Math.Min(31, t.Length)).CopyTo(p.AsSpan(16));
            "#121#"u8.CopyTo(p.AsSpan(48));
            "#021#"u8.CopyTo(p.AsSpan(72));
            "SATURN-IO"u8.CopyTo(p.AsSpan(192));
            BinaryPrimitives.WriteUInt32BigEndian(p.AsSpan(204), (uint)lib.Length);
            BinaryPrimitives.WriteUInt32BigEndian(p.AsSpan(208), (uint)ipf.Length);
            BinaryPrimitives.WriteUInt32BigEndian(p.AsSpan(212), (uint)fld.Length);
            blob.AddRange(p);
            if (magic == "FDP3") blob.AddRange(new byte[] { 0x06, 0x00, 0x3F, 0xFC });
            if (magic == "FDP4") blob.AddRange(new byte[24]);
        }
        blob.AddRange(Pad4(lib));
        blob.AddRange(Pad4(ipf));
        blob.AddRange(Pad4(fld));
        const int dataLba = 20;
        var sectors = new Dictionary<int, byte[]>();
        byte[] root = [.. Rec("\0", 18, 2048, true), .. Rec("\u0001", 18, 2048, true), .. Rec("XBAND", 19, 2048, true),
                       .. Rec("FLD_KNL.BIN;1", dataLba, 77, false)];
        byte[] xdir = [.. Rec("\0", 19, 2048, true), .. Rec("\u0001", 18, 2048, true), .. Rec("XBAND.BIN;1", dataLba, blob.Count, false)];
        var pvd = new byte[2048];
        pvd[0] = 1; "CD001"u8.CopyTo(pvd.AsSpan(1)); pvd[6] = 1;
        Rec("\0", 18, 2048, true).CopyTo(pvd, 156);
        if (ip != null) sectors[0] = ip;
        sectors[16] = pvd; sectors[18] = root; sectors[19] = xdir;
        var b = blob.ToArray();
        for (int k = 0; k < b.Length; k += User) sectors[dataLba + k / User] = b[k..Math.Min(b.Length, k + User)];
        int n = sectors.Keys.Max() + 2;
        string bin = stem + " SWITCHBOARD (Track 01).bin";
        using (var f = File.Create(Path.Combine(folder, bin)))
            for (int lba = 0; lba < n; lba++)
            {
                var s = new byte[Sector];
                Sync.CopyTo(s, 0);
                s[15] = 1;      // MODE1
                if (sectors.TryGetValue(lba, out var u)) u.CopyTo(s, 16);
                f.Write(s);
            }
        string cue = Path.Combine(folder, stem + ".cue");
        File.WriteAllText(cue, $"FILE \"{bin}\" BINARY\r\n  TRACK 01 {trackMode}\r\n    INDEX 01 00:00:00\r\n" +
                               $"FILE \"{stem} (Track 02).bin\" BINARY\r\n  TRACK 02 AUDIO\r\n");
        return cue;
    }
}

public class OnlineIndexTests
{
    static string Idx(string card) => Path.Combine(card, "aether", OnlineIndex.Name);

    static string NewCard(TempCard t)
    {
        string card = Path.Combine(t.Dir, "card");
        Directory.CreateDirectory(Path.Combine(card, "aether"));
        return card;
    }

    [Fact]
    public void A_disc_reads_its_match_id_and_title_from_the_payload()
    {
        using var t = new TempCard();
        foreach (var (magic, id) in new[] { ("FDP2", 0xE5C67C32u), ("FDP3", 0x0000ABCDu), ("FDP4", 0x12345678u) })
        {
            string cue = OnlineDiscFixture.Make(Path.Combine(t.Dir, magic), "SBBOMB", id, "SATURN BOMBERMAN", magic: magic);
            Assert.Equal((id, "SATURN BOMBERMAN"), OnlineIndex.ReadDisc(cue));
        }
    }

    [Fact]
    public void One_line_per_disc_in_the_menus_format()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBBOMB"), "SBBOMB", 0xE5C67C32, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBDH"), "SBDH", 0xA007FED9, "DIE HARD ARCADE");
        var written = OnlineIndex.Write(card);
        byte[] want = Encoding.ASCII.GetBytes("E5C67C32 10 2 2 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n" +
                                              "A007FED9 2 2 1 AetherOnlineGames/SBDH/\tDIE HARD ARCADE\n");
        Assert.Equal(want, File.ReadAllBytes(Idx(card)));
        Assert.Equal(2, written.Count);
    }

    [Fact]
    public void The_menu_takes_five_discs_at_most()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        for (int i = 0; i < 6; i++)
            OnlineDiscFixture.Make(Path.Combine(card, "aetheronlinegames", $"G{i}"), $"G{i}", 0x100u + (uint)i, $"GAME {i}");
        OnlineIndex.Write(card);
        var lines = File.ReadAllText(Idx(card), Encoding.ASCII).Split('\n', StringSplitOptions.RemoveEmptyEntries);
        Assert.Equal(5, lines.Length);
        Assert.Equal("00000100 2 2 1 aetheronlinegames/G0/\tGAME 0", lines[0]);
        Assert.Equal("00000104 2 2 1 aetheronlinegames/G4/\tGAME 4", lines[4]);
    }

    [Fact]
    public void Never_more_than_the_menus_319_bytes_and_never_a_torn_line()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        string longDir = new('D', 40);
        for (int i = 0; i < 5; i++)     // each line: 9 + 7 + "AetherOnlineGames/" 18 + 41 + 1 + 30 + 1 = 107 B
            OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", longDir + i), "X", 0x200u + (uint)i, new string((char)('A' + i), 30));
        OnlineIndex.Write(card);
        var b = File.ReadAllBytes(Idx(card));
        Assert.True(b.Length <= OnlineIndex.MaxBytes, $"{b.Length} B");
        Assert.Equal((byte)'\n', b[^1]);
        Assert.Equal(2, b.Count(x => x == (byte)'\n'));
    }

    [Fact]
    public void A_disc_with_no_payload_or_another_track_mode_is_skipped()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "A"), "A", 0x1, "PLAIN", payload: false);
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "B"), "B", 0x2, "RAW", trackMode: "MODE2/2352");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "C"), "C", 0x3, "GOOD");
        OnlineIndex.Write(card);
        Assert.Equal("00000003 2 2 1 AetherOnlineGames/C/\tGOOD\n", File.ReadAllText(Idx(card), Encoding.ASCII));
    }

    [Fact]
    public void No_online_discs_means_no_file_and_a_stale_one_goes()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        File.WriteAllText(Idx(card), "DEADBEEF 2 2 1 AetherOnlineGames/OLD/\tOLD\n");
        Assert.Empty(OnlineIndex.Write(card));
        Assert.False(File.Exists(Idx(card)));
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "A"), "A", 0x1, "PLAIN", payload: false);
        Assert.Empty(OnlineIndex.Write(card));
        Assert.False(File.Exists(Idx(card)));
        Assert.Null(OnlineIndex.Build(card));
    }

    [Fact]
    public void A_card_build_writes_it_and_removes_a_stale_one()
    {
        using var t = new TempCard();
        t.Realize(JsonDocument.Parse(File.ReadAllText(BuildCheck.Case("card.json"))).RootElement);
        string card = Path.Combine(t.Dir, "card");
        string release = ReleaseFixture.Make(Path.Combine(t.Dir, "release"));
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBBOMB"), "SBBOMB", 0xE5C67C32, "SATURN BOMBERMAN");
        var opts = new PipelineOptions(release, BuildCheck.Case("covers.zip"), BuildCheck.Case("art_cache"));
        var r = CardPipeline.Run(card, opts, 20261202, null, "a");
        Assert.Equal("E5C67C32 10 2 2 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n", File.ReadAllText(Idx(card), Encoding.ASCII));
        Assert.Equal(["E5C67C32 10 2 2 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n"], r.Online);
        Directory.Delete(Path.Combine(card, "AetherOnlineGames"), recursive: true);
        CardPipeline.Run(card, opts, 20261202, null, "b");
        Assert.False(File.Exists(Idx(card)));
    }

    /// <summary>Characterization (passes without any ONLINE.IDX code): an online disc keeps its source disc's IP.BIN
    /// (mkdisc.py rewrites only XBAND.BIN's extent and record; mkbomb.py only the IP's first-read address and jump
    /// literal), so the card scan gives it the base game's key -- the same key, and so the same ART.PAK cover, as a
    /// retail copy of the game.</summary>
    [Fact]
    public void An_online_disc_scans_to_its_base_games_key()
    {
        using var t = new TempCard();
        string card = Path.Combine(t.Dir, "card");
        var sid = SystemIdReader.Make(new Dictionary<string, string>
            { ["product"] = "GS-9001", ["area"] = "JTUE", ["title"] = "DAYTONA USA", ["device"] = "CD-1/1" });
        byte[] ipSector = [.. sid, .. new byte[2048 - sid.Length]];
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBDAY"), "SBDAY", 0x77, "DAYTONA USA", ip: ipSector);
        Directory.CreateDirectory(Path.Combine(card, "Racing", "Daytona"));
        File.WriteAllBytes(Path.Combine(card, "Racing", "Daytona", "Daytona USA.iso"), ipSector);
        var db = GamesDb.Read(File.ReadAllBytes(BuildCheck.Case("GAMES.DB")));
        var res = CardScanner.Scan(new FsSource(card), db.Records.Select(x => x.Key), db.Aliases, 20261202);
        var online = res.Entries.Single(e => e.Path == "AetherOnlineGames/SBDAY/SBDAY.cue");
        var retail = res.Entries.Single(e => e.Path == "Racing/Daytona/Daytona USA.iso");
        Assert.Equal("GS-9001", online.Key);
        Assert.Equal(retail.Key, online.Key);
    }

    /// <summary>Byte-identical to tools/omsat/online_idx.py on the same card (when Python is on this machine).</summary>
    [SkippableFact]
    public void The_python_writer_and_this_one_agree()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBBOMB"), "SBBOMB", 0xE5C67C32, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "sbgh"), "SBGH", 0x1DC88C5E, "GUARDIAN HEROES", magic: "FDP3");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBTANK"), "SBTANK", 0xC667E8AA, "DEATH TANK", magic: "FDP4");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "Nested", "SBKERIO"), "SBKERIO", 0xEB1BE3FF, "KERIOTOSSE");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "NOPAY"), "NOPAY", 0x5, "NONE", payload: false);
        ProcessStartInfo psi = new("python", ["-m", "omsat.online_idx", card])
            { WorkingDirectory = Repo.P("tools"), RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false };
        Process? p = null;
        try { p = Process.Start(psi); } catch (System.ComponentModel.Win32Exception) { }
        Skip.If(p == null, "python is not on this machine");
        string outp = p!.StandardOutput.ReadToEnd() + p.StandardError.ReadToEnd();
        p.WaitForExit();
        Assert.True(p.ExitCode == 0, outp);
        var py = File.ReadAllBytes(Idx(card));
        File.Delete(Idx(card));
        OnlineIndex.Write(card);
        Assert.Equal(Encoding.ASCII.GetString(py), File.ReadAllText(Idx(card), Encoding.ASCII));
        Assert.Equal(4, py.Count(x => x == (byte)'\n'));
    }
}
