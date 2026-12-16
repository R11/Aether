// Aether Card Manager, GPL-3.0-or-later.
// "Played on real Saturns": the feed's game-level "played" date (mkaether.py PLAYED), shown as a chip per game.
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Online;

public class OnlinePlayedTests
{
    static string Entry(string disc, string id, string? played) =>
        $$"""
        {"disc":"{{disc}}","title":"GAME {{disc}}","match_id":"{{id}}","seats":4,"min_players":2,"players_per_saturn":1,
         "aether_ready":true,"aether_compat":1,"lite":false,{{(played is null ? "" : "\"played\":" + played + ",")}}
         "source":{"release":"Game {{disc}} (USA)","tracks":[{"track":1,"md5":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","size":2352000}]},
         "target":{"track01_md5":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","bps":"patches/{{disc}}.bps","bps_sha256":"{{new string('e', 64)}}"},
         "hardware":"untested","version":"v0.1","changes":"Initial Release"}
        """;

    static string Feed(params string[] entries) => "{\"format\":1,\"games\":[" + string.Join(",", entries) + "]}";

    static OnlineGame Game(string? played, string hardware = "untested") =>
        new(1, "GAME", [], 2, 2, 1, "lockstep", "GAME", [], [], Hardware: hardware, Played: played);

    [Fact]
    public void The_played_date_is_read_and_a_bad_one_is_dropped_not_the_game()
    {
        var f = AetherFeed.Parse(Feed(Entry("SBBOMB", "20EB4DDD", "\"2026-12-12\""), Entry("SBGH", "E7558C56", null),
                                      Entry("SBWH4", "5AD43FB7", "\"12/12/2026\""), Entry("SBTANK", "F3088D4F", "20261212")))!;
        Assert.Equal(["SBBOMB", "SBGH", "SBWH4", "SBTANK"], f.Offered.Select(g => g.Disc));
        Assert.Equal(["2026-12-12", null, null, null], f.Offered.Select(g => g.Played));
    }

    [Fact]
    public void The_chip_follows_the_played_date()
    {
        Assert.Equal(("Played on real Saturns", false), OnlinePlayed.Chip(Game("2026-12-12")));
        Assert.Equal(("Not yet played on real Saturns", true), OnlinePlayed.Chip(Game(null)));
        Assert.Equal(("Played on real Saturns", false), OnlinePlayed.Chip(Game(null, "proven")));
    }
}
