// VibeMenu Card Manager, GPL-3.0-or-later.
// Mutation demos for GAMES.DB: each corruption must make the reader or the writer
// refuse. Corruptions that keep the CRC valid (re-signed tables) prove the order and range checks, not only the CRC.
using VibeMenuCardManager.Core;
using VibeMenuCardManager.Core.Formats;
using FormatException = VibeMenuCardManager.Core.Formats.FormatException;

namespace VibeMenuCardManager.Tests.Mutation;

public class GamesDbMutationTests
{
    static byte[] Tiny() => File.ReadAllBytes(Repo.P("contract/fixtures/tiny.games.db"));

    /// <summary>Recompute the table CRC after a table edit, so only the edit itself can be what the reader rejects.</summary>
    static void Resign(byte[] b)
    {
        var h = CommonHeader.Unpack(b);
        Be.Put32(b, 0x24, CommonHeader.Crc32(b.AsSpan((int)h.TableOff, (int)h.TableSize)));
    }

    [Fact]
    public void Unmutated_reads() => Assert.Equal(4, GamesDb.Read(Tiny()).Records.Count);

    [Fact]
    public void Two_swapped_records_are_rejected_even_with_a_valid_CRC()
    {
        var b = Tiny();
        var r0 = b.AsSpan(64, GamesDb.Rec).ToArray();                      // v2: 44 B records (SPEC 5.3.1)
        b.AsSpan(64 + GamesDb.Rec, GamesDb.Rec).CopyTo(b.AsSpan(64, GamesDb.Rec));
        r0.CopyTo(b.AsSpan(64 + GamesDb.Rec, GamesDb.Rec));
        Resign(b);
        Assert.StartsWith("order: record 1", Assert.Throws<FormatException>(() => GamesDb.Read(b)).Message);
    }

    [Fact]
    public void A_flipped_table_byte_fails_the_CRC()
    {
        var b = Tiny();
        b[64 + 0x11] ^= 0x01;
        Assert.Contains("CRC", Assert.Throws<FormatException>(() => GamesDb.Read(b)).Message);
    }

    [Fact]
    public void A_title_offset_past_the_pool_is_a_format_error_not_a_crash()
    {
        var b = Tiny();
        Be.Put32(b, 64 + 0x10, 0x00FFFFFF);                                // v2: the title offset
        Resign(b);
        Assert.StartsWith("pool:", Assert.Throws<FormatException>(() => GamesDb.Read(b)).Message);
    }

    [Fact]
    public void A_file_over_the_console_limit_is_refused_by_reader_and_writer()
    {
        // a GAMES.DB padded past 155,644 B (SPEC 5.9): the reader refuses it before parsing
        var big = new byte[GamesDb.ConsoleMax + 1];
        Tiny().CopyTo(big, 0);
        Assert.StartsWith("size:", Assert.Throws<FormatException>(() => GamesDb.Read(big)).Message);
        // 3,900 records with long titles make a file over the limit: the writer refuses to produce it
        var recs = Enumerable.Range(0, 3900).Select(i => new GameRecord { Key = $"T-{i:D6}", TitleEn = $"TITLE {i:D6} " + new string('X', 30) });
        Assert.Contains("over the menu's 155644 B", Assert.Throws<FormatException>(() => GamesDb.Write(recs, [], new Dictionary<string, string>(), 1)).Message);
    }

    [Fact]
    public void The_console_limit_follows_omlayout_h()
    {
        // menu/src/omlayout.h's OM_LW_GAMESDB_MAX is the menu's cap; the menu refuses size + 4 > cap (menu/app/sd.c)
        var lay = File.ReadAllText(Repo.P("menu/src/omlayout.h"));
        var cap = Convert.ToInt32(System.Text.RegularExpressions.Regex.Match(lay, @"OM_LW_GAMESDB_MAX\s+0x([0-9A-Fa-f]+)u").Groups[1].Value, 16);
        Assert.Equal(GamesDb.ConsoleMax, cap - 4);
    }

    [Fact]
    public void A_file_the_old_limit_took_is_refused_now_that_ONLINE_BIN_sits_above_GAMES_DB()
    {
        // Aether Online: menu/src/omlayout.h OM_LW_GAMESDB_MAX 0x30000 -> 0x2F000 (ONLINE.BIN's 52 KB at 0x22F000), then
        // 0x2E000 (2026-12-03: ONLINE.BIN's 56 KB at 0x22E000); the menu refuses size + 4 > cap (menu/app/sd.c), so the
        // largest card file is 0x2E000 - 4; then 0x26000 - 4 (GAMES.DB v2: ONLINE.BIN's 88 KB at 0x226000)
        Assert.Equal(0x26000 - 4, GamesDb.ConsoleMax);
        // v2: 44 B records + 13 B titles, 2,800 records
        var recs = Enumerable.Range(0, 2800).Select(i => new GameRecord { Key = $"T-{i:D6}", TitleEn = $"TITLE {i:D6}" });
        var msg = Assert.Throws<FormatException>(() => GamesDb.Write(recs, [], new Dictionary<string, string>(), 1)).Message;
        var size = int.Parse(System.Text.RegularExpressions.Regex.Match(msg, @"would be (\d+) B").Groups[1].Value);
        Assert.InRange(size, 0x26000 - 3, 0x2E000 - 4);    // over the new limit, under the old one
        var at = new byte[GamesDb.ConsoleMax + 1];
        Tiny().CopyTo(at, 0);
        Assert.StartsWith("size: 155645 B", Assert.Throws<FormatException>(() => GamesDb.Read(at)).Message);
    }

    [Fact]
    public void A_fingerprint_section_of_the_wrong_size_is_rejected()
    {
        var b = File.ReadAllBytes(Repo.P("contract/fixtures/tiny.library.idx"));
        Be.Put32(b, 0x3C, 3);
        Assert.Contains("fingerprint", Assert.Throws<FormatException>(() => LibraryIndex.Read(b)).Message);
    }
}
