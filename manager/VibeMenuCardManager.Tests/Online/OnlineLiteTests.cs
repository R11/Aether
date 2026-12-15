// Aether Card Manager, GPL-3.0-or-later.
// Which feed games Aether Online Lite offers: the feed's per-game "lite" (asked of R11 for mkaether.py) when the entry has
// it; until then, OnlineLite.FallbackDiscs (Saturn Bomberman's SBBOMB only), which the field overrides either way.
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Online;

public class OnlineLiteTests
{
    static string Entry(string disc, string id, string? lite) =>
        $$"""
        {"disc":"{{disc}}","title":"GAME {{disc}}","match_id":"{{id}}","seats":4,"min_players":2,"players_per_saturn":1,
         "aether_ready":true,"aether_compat":1,{{(lite is null ? "" : "\"lite\":" + lite + ",")}}
         "source":{"release":"Game {{disc}} (USA)","tracks":[{"track":1,"md5":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","size":2352000}]},
         "target":{"track01_md5":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","bps":"patches/{{disc}}.bps","bps_sha256":"{{new string('e', 64)}}"},
         "hardware":"untested","version":"v0.11","changes":"Lite"}
        """;

    static string Feed(params string[] entries) => "{\"format\":1,\"games\":[" + string.Join(",", entries) + "]}";

    static OnlineGame Game(string disc, bool? lite) =>
        new(1, "GAME " + disc, [], 4, 2, 1, "lockstep", disc, [], [], Disc: disc, Lite: lite);

    [Fact]
    public void The_feeds_lite_field_is_read_and_left_unset_when_absent()
    {
        var f = AetherFeed.Parse(Feed(Entry("SBBOMB", "20EB4DDD", null), Entry("SBGH", "E7558C56", "true"), Entry("SBWH4", "5AD43FB7", "false")))!;
        Assert.Equal([(string?)null, "True", "False"], f.Offered.Select(g => g.Lite?.ToString()));
    }

    [Fact]
    public void Until_the_feed_says_only_Saturn_Bomberman_is_lite()
    {
        Assert.Equal(["SBBOMB"], OnlineLite.FallbackDiscs);
        Assert.True(OnlineLite.Is(Game("SBBOMB", null)));
        Assert.False(OnlineLite.Is(Game("SBGH", null)));
    }

    [Fact]
    public void The_feeds_field_overrides_the_fallback_both_ways()
    {
        Assert.False(OnlineLite.Is(Game("SBBOMB", false)));
        Assert.True(OnlineLite.Is(Game("SBGH", true)));
        var list = new OnlineGames { Games = [Game("SBBOMB", null), Game("SBGH", true), Game("SBWH4", null), Game("SBTANK", false)], Origin = "test" };
        Assert.Equal(["SBBOMB", "SBGH"], OnlineLite.Games(list).Games.Select(g => g.Disc));
    }
}
