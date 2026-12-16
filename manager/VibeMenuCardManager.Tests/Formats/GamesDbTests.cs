// VibeMenu Card Manager, GPL-3.0-or-later.
using System.Security.Cryptography;
using System.Text.Json;
using VibeMenuCardManager.Core;
using VibeMenuCardManager.Core.Formats;
using FormatException = VibeMenuCardManager.Core.Formats.FormatException;

namespace VibeMenuCardManager.Tests.Formats;

public class GamesDbTests
{
    static byte[] Tiny() => File.ReadAllBytes(Repo.P("contract/fixtures/tiny.games.db"));

    static byte[] RoundTrip(byte[] b)
    {
        var d = GamesDb.Read(b);
        return GamesDb.Write(d.Records, d.Genres, d.Aliases, d.BuildDate);
    }

    [Fact]
    public void Tiny_games_db_reads_and_writes_back_byte_for_byte()
    {
        var b = Tiny();
        var d = GamesDb.Read(b);
        Assert.Equal(4, d.Records.Count);
        var gs = d.Records.Single(r => r.Key == "GS-9001");
        Assert.Equal(("Daytona USA", "SEGA", 1, 3, "JHL loader required", 0x04), (gs.TitleEn, gs.Maker, gs.LoaderHint, gs.CompatFlags, gs.CompatNote, gs.CompatRegions));
        Assert.Equal("GS-7103", d.Aliases["610-6342"]);
        Assert.Equal(b, RoundTrip(b));
    }

    /// <summary>The full card DB this machine built (build/db/GAMES.DB), when present: the sheet, the libretro DAT's 183
    /// and the save tools make 2,112 records and 28 aliases (coverproject.py --libretro-dat; without it the DAT's are
    /// silently dropped), plus one record per tools/data/gamesdb/extra_games.json row (3a35524), each its product's key.</summary>
    [SkippableFact]
    public void A_full_games_db_round_trips_when_this_machine_has_one()
    {
        var p = Repo.P("build/db/GAMES.DB");
        Skip.IfNot(File.Exists(p), "build/db/GAMES.DB is not on this checkout (a build artifact)");
        var b = File.ReadAllBytes(p);
        Assert.True(b.Length <= GamesDb.ConsoleMax, $"{b.Length} B over the console's {GamesDb.ConsoleMax}");
        var db = GamesDb.Read(b);
        var extra = JsonDocument.Parse(File.ReadAllText(Repo.P("tools/data/gamesdb/extra_games.json"))).RootElement
            .GetProperty("games").EnumerateArray().Select(g => g.GetProperty("product").GetString()!).ToList();
        int want = 2112 + extra.Count;
        Assert.True(db.Records.Count == want, $"{db.Records.Count} records, not {want} (2,112 + {extra.Count} extra games): was it built with --libretro-dat build/thirdparty/libretro-saturn-redump.dat, after 3a35524 added extra_games.json?");
        var keys = db.Records.Select(r => r.Key).ToHashSet();
        foreach (var k in extra) Assert.Contains(k, keys);
        Assert.Equal(28, db.Aliases.Count);
        Assert.Equal(b, RoundTrip(b));
    }

    [Fact]
    public void FillDates_equals_omsat_gamesdb_fill_dates()
    {
        var x = JsonDocument.Parse(File.ReadAllText(Repo.P("manager/golden/expect/gamesdb_fill.json"))).RootElement;
        var dates = x.GetProperty("dates").EnumerateObject().ToDictionary(p => p.Name, p => p.Value.GetUInt32());
        var (o, n) = GamesDb.FillDates(Tiny(), dates);
        Assert.Equal(x.GetProperty("filled").GetInt32(), n);
        Assert.Equal(x.GetProperty("len").GetInt32(), o.Length);
        Assert.Equal(x.GetProperty("sha256").GetString(), Convert.ToHexStringLower(SHA256.HashData(o)));
    }

    [Fact]
    public void Nothing_to_fill_returns_the_input_unchanged()
    {
        var b = Tiny();
        var (o, n) = GamesDb.FillDates(b, new Dictionary<string, uint> { ["GS-9001"] = 19990101 });
        Assert.Equal(0, n);
        Assert.Same(b, o);
    }

    [Fact]
    public void FillDates_leaves_a_record_with_a_year_alone()
    {
        var recs = new[] { new GameRecord { Key = "A-1", TitleEn = "A", Year = 1996 }, new GameRecord { Key = "B-1", TitleEn = "B" } };
        var b = GamesDb.Write(recs, ["X"], new Dictionary<string, string>(), 20261122);
        var (o, n) = GamesDb.FillDates(b, new Dictionary<string, uint> { ["A-1"] = 19970101, ["B-1"] = 19980202 });
        Assert.Equal(1, n);
        var d = GamesDb.Read(o).Records.ToDictionary(r => r.Key);
        Assert.Equal((1996, 19960000u), (d["A-1"].Year, d["A-1"].Date));   // v2: the year alone (SPEC 5.3.1)
        Assert.Equal((1998, 19980202u), (d["B-1"].Year, d["B-1"].Date));
    }

    [Fact]
    public void Write_sorts_records_and_aliases_by_key_bytes()
    {
        var recs = new[] { new GameRecord { Key = "T-2", TitleEn = "b" }, new GameRecord { Key = "GS-1", TitleEn = "a" } };
        var aliases = new Dictionary<string, string> { ["Z9"] = "T-2", ["A1"] = "GS-1" };
        var d = GamesDb.Read(GamesDb.Write(recs, [], aliases, 1));
        Assert.Equal(["GS-1", "T-2"], d.Records.Select(r => r.Key));
        Assert.Equal(["A1", "Z9"], d.Aliases.Keys);
    }

    /// <summary>SPEC 5.3.1: version 2, 44 B records, every u32 aligned; the fields at their offsets.</summary>
    [Fact]
    public void Write_is_version_2_with_44_byte_records()
    {
        var recs = new[] { new GameRecord { Key = "GS-9001", TitleEn = "Daytona USA", Maker = "SEGA", Genre = 0, RegionFlags = 0xF, Players = 2,
                                            Peripherals = 1, Date = 19950401, LoaderHint = 1, CompatFlags = 3, CompatNote = "n", CompatRegions = 4, IsUserTitle = true } };
        var b = GamesDb.Write(recs, ["Racing"], new Dictionary<string, string>(), 20261203);
        Assert.Equal((2, 64, 44), (Be.Get16(b, 8), (int)Be.Get32(b, 0x10), (int)Be.Get32(b, 0x14)));
        var t = b[64..108];
        uint pool = Be.Get32(b, 0x18);
        string S(int off) => System.Text.Encoding.ASCII.GetString(b, (int)(pool + Be.Get32(t, off)), b.AsSpan((int)(pool + Be.Get32(t, off))).IndexOf((byte)0));
        Assert.Equal(("Daytona USA", "SEGA", 19950401u, "n"), (S(0x10), S(0x14), Be.Get32(t, 0x18), S(0x1C)));
        Assert.Equal(new byte[] { 0, 1, 0, 0xF, 2, 1, 3, 4, 1, 0, 0, 0 }, t[0x20..]);
    }

    /// <summary>SPEC 5.3.1 (gamesdb.py v2_date): the year folds into the date.</summary>
    [Fact]
    public void Year_folds_into_the_date()
    {
        var recs = new[] { new GameRecord { Key = "A-1", TitleEn = "A", Year = 1997 }, new GameRecord { Key = "B-1", TitleEn = "B", Year = 1999, Date = 19960101 },
                           new GameRecord { Key = "C-1", TitleEn = "C", Year = 1996, Date = 19960101 }, new GameRecord { Key = "D-1", TitleEn = "D" } };
        var d = GamesDb.Read(GamesDb.Write(recs, [], new Dictionary<string, string>(), 20261203)).Records.ToDictionary(r => r.Key);
        Assert.Equal((1997, 19970000u), (d["A-1"].Year, d["A-1"].Date));
        Assert.Equal((1999, 19990000u), (d["B-1"].Year, d["B-1"].Date));
        Assert.Equal((1996, 19960101u), (d["C-1"].Year, d["C-1"].Date));
        Assert.Equal((0, 0u), (d["D-1"].Year, d["D-1"].Date));
    }

    /// <summary>A version-1 file (SPEC 5.3, 64 B records), as every writer made before 5.3.1: the old card's.</summary>
    internal static byte[] V1(IReadOnlyList<GameRecord> recs, IReadOnlyList<string> genres, IReadOnlyDictionary<string, string> aliases, uint buildDate)
    {
        var pool = new List<byte> { 0 };
        var idx = new Dictionary<string, uint> { [""] = 0 };
        uint Add(string s)
        {
            if (!idx.TryGetValue(s, out var o)) { idx[s] = o = (uint)pool.Count; pool.AddRange(System.Text.Encoding.ASCII.GetBytes(s)); pool.Add(0); }
            return o;
        }
        var sorted = recs.OrderBy(r => r.Key, StringComparer.Ordinal).ToList();
        var table = new byte[64 * sorted.Count];
        for (int i = 0; i < sorted.Count; i++)
        {
            var r = sorted[i];
            var t = table.AsSpan(64 * i, 64);
            CommonHeader.KeyBytes(r.Key).CopyTo(t);
            t[0x10] = (byte)r.DiscCount; t[0x11] = (byte)r.Genre; t[0x12] = (byte)r.RegionFlags; t[0x13] = (byte)r.Players;
            Be.Put16(t, 0x14, (ushort)r.Peripherals); Be.Put16(t, 0x16, (ushort)r.Year); Be.Put32(t, 0x18, r.Date);
            Be.Put32(t, 0x1C, Add(r.TitleEn)); Be.Put32(t, 0x20, Add(r.TitleRom != "" ? r.TitleRom : r.TitleEn)); Be.Put32(t, 0x24, Add(r.Maker));
            t[0x2E] = (byte)r.LoaderHint; t[0x2F] = (byte)r.CompatFlags; Be.Put32(t, 0x30, Add(r.CompatNote));
            t[0x34] = (byte)r.CompatRegions; t[0x35] = (byte)(r.IsUserTitle ? 1 : 0);
        }
        var g = new List<byte> { 0, (byte)genres.Count };
        foreach (var s in genres) { g.AddRange(System.Text.Encoding.ASCII.GetBytes(s)); g.Add(0); }
        var a = aliases.OrderBy(kv => kv.Key, StringComparer.Ordinal).SelectMany(kv => CommonHeader.KeyBytes(kv.Key).Concat(CommonHeader.KeyBytes(kv.Value))).ToArray();
        uint gOff = 64 + (uint)table.Length, aOff = gOff + (uint)g.Count, pOff = aOff + (uint)a.Length;
        var h = new CommonHeader(CommonHeader.Gdb, (uint)sorted.Count, 64, (uint)table.Length, pOff, (uint)pool.Count, buildDate,
            CommonHeader.Crc32(table), [(gOff, (uint)g.Count), (aOff, (uint)a.Length), (pOff, (uint)pool.Count)], 1);
        return [.. h.Pack(), .. table, .. g, .. a, .. pool];
    }

    /// <summary>SPEC 5.3.1: an old card's version-1 file still reads (converted in memory) and ToV2 rewrites it as the same
    /// records written directly; a version-2 file comes back as it is.</summary>
    [Fact]
    public void A_version_1_file_reads_and_ToV2_rewrites_it()
    {
        var recs = new List<GameRecord>
        {
            new() { Key = "T-8113H", TitleEn = "Alien Trilogy", Maker = "Acclaim", Genre = 1, RegionFlags = 4, Players = 1, Year = 1996, Date = 19960101,
                    LoaderHint = 1, CompatFlags = 3, CompatNote = "Use a standard pad", CompatRegions = 4, IsUserTitle = true },
            new() { Key = "GS-9001", TitleEn = "Daytona USA", Year = 1995 },
        };
        var aliases = new Dictionary<string, string> { ["610-6342"] = "GS-9001" };
        var v1 = V1(recs, ["Racing", "FPS"], aliases, 20261117);
        Assert.Equal(1, GamesDb.FileVersion(v1));
        var d = GamesDb.Read(v1);
        var t = d.Records.Single(r => r.Key == "T-8113H");
        Assert.Equal(("Alien Trilogy", 1996, 19960101u, "Use a standard pad", true), (t.TitleEn, t.Year, t.Date, t.CompatNote, t.IsUserTitle));
        Assert.Equal((1995, 0u), (d.Records.Single(r => r.Key == "GS-9001").Year, d.Records.Single(r => r.Key == "GS-9001").Date));
        var v2 = GamesDb.ToV2(v1);
        Assert.Equal(2, GamesDb.FileVersion(v2));
        Assert.Same(v2, GamesDb.ToV2(v2));
        Assert.Equal(GamesDb.Write(recs, ["Racing", "FPS"], aliases, 20261117), v2);
        Assert.True(v2.Length < v1.Length);
    }

    [Theory]
    [InlineData("JTUE", 0b01111)]
    [InlineData("UB", 0b10100)]
    [InlineData("", 0)]
    public void RegionFlags(string a, int want) => Assert.Equal(want, GamesDb.RegionFlagsFrom(a));

    [Fact]
    public void AsciiFold_drops_accents_and_marks_the_rest()
    {
        Assert.Equal("Pokemon", GamesDb.AsciiFold("Pokémon"));
        Assert.Equal("??", GamesDb.AsciiFold("日本"));
    }

    [Fact]
    public void Readers_reject_corruption()
    {
        var b = Tiny();
        var crc = (byte[])b.Clone(); crc[64 + 20] ^= 1;                 // a table byte: CRC mismatch
        Assert.Contains("CRC", Assert.Throws<FormatException>(() => GamesDb.Read(crc)).Message);
        var mag = (byte[])b.Clone(); mag[0] = (byte)'X';
        Assert.Contains("magic", Assert.Throws<FormatException>(() => GamesDb.Read(mag)).Message);
        Assert.Contains("range", Assert.Throws<FormatException>(() => GamesDb.Read(b[..^10])).Message);
        var ver = (byte[])b.Clone(); ver[9] = 3;
        Assert.Contains("version", Assert.Throws<FormatException>(() => GamesDb.Read(ver)).Message);
    }
}
