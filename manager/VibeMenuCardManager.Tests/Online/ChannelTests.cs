// Aether Card Manager, GPL-3.0-or-later.
// Channel: online/channel.json on Aether's main names the branch and the paths of the feed, its patches, the helper and
// the games list; every fetch follows it (a kept copy when it cannot be had, else the built-in default, branch AO).
using System.Net;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online;

public class ChannelTests
{
    const string Other = """{"format":1,"branch":"next-1","feed":"online/aether/games.json","patches":"online/aether/patches/","helper":"online/helper/sbhelper.py","games":"online/games.json"}""";

    [Fact]
    public void The_default_is_branch_AO_at_the_specs_paths()
    {
        var d = Channel.Default;
        Assert.Equal((1, "AO", "online/aether/games.json", "online/aether/patches/", "online/helper/sbhelper.py", "online/games.json"),
                     (d.Format, d.Branch, d.Feed, d.Patches, d.Helper, d.Games));
        Assert.Equal("https://raw.githubusercontent.com/likeagfeld/Aether/main/online/channel.json", Channel.Url);
        Assert.Equal("https://raw.githubusercontent.com/likeagfeld/Aether/AO/online/aether/games.json", d.FeedUrl);
        Assert.Equal("https://raw.githubusercontent.com/likeagfeld/Aether/AO/online/aether/", d.FeedBase);
        Assert.Equal(AetherFeed.Url, d.FeedUrl);
        Assert.Equal(AetherFeed.Base, d.FeedBase);
    }

    [Fact]
    public void The_repositorys_channel_file_is_the_default()
    {
        Assert.Equal(Channel.Default, Channel.Parse(File.ReadAllText(Repo.P("online/channel.json"))));
    }

    [Fact]
    public void A_channel_that_does_not_read_or_leaves_the_repository_is_refused()
    {
        Assert.NotNull(Channel.Parse(Other));
        foreach (var bad in new[] {
            "not json", "[]", Other.Replace("\"format\":1", "\"format\":2"), Other.Replace("next-1", "../main"),
            Other.Replace("next-1", ""), Other.Replace("next-1", "a b"), Other.Replace("\"online/aether/games.json\"", "\"../x/games.json\""),
            Other.Replace("\"online/aether/games.json\"", "\"/online/aether/games.json\""),
            Other.Replace("\"online/aether/patches/\"", "\"online/aether/patches\""),
            Other.Replace("\"online/aether/patches/\"", "\"online/elsewhere/\""),          // patches outside the feed's folder
            Other.Replace("\"online/helper/sbhelper.py\"", "\"https://example.com/sbhelper.py\""),
            Other.Replace(",\"games\":\"online/games.json\"", "") })
            Assert.Null(Channel.Parse(bad));
    }

    [Fact]
    public async Task A_fetched_channel_is_used_and_kept_then_the_kept_one_then_the_default()
    {
        using var t = new TempCard();
        var on = new FakeHttp(r => r.RequestUri!.ToString() == Channel.Url
            ? new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(Other) } : new HttpResponseMessage(HttpStatusCode.NotFound));
        Assert.Equal("next-1", (await Channel.LoadAsync(new HttpClient(on), t.Dir)).Branch);
        var off = new FakeHttp(_ => throw new HttpRequestException("offline"));
        Assert.Equal("next-1", (await Channel.LoadAsync(new HttpClient(off), t.Dir)).Branch);     // the kept copy
        Assert.Equal("next-1", Channel.Kept(t.Dir)!.Branch);
        using var t2 = new TempCard();
        Assert.Equal(Channel.Default, await Channel.LoadAsync(new HttpClient(off), t2.Dir));      // nothing kept: AO
        var junk = new FakeHttp(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("{\"format\":9}") });
        Assert.Equal("next-1", (await Channel.LoadAsync(new HttpClient(junk), t.Dir)).Branch);    // a bad one is not kept
    }

    [Fact]
    public async Task A_channel_naming_another_branch_makes_every_fetch_use_it()
    {
        using var t = new TempCard();
        byte[] src = Encoding.ASCII.GetBytes(new string('s', 2352 * 3)), tgt = Encoding.ASCII.GetBytes(new string('t', 2352 * 3));
        byte[] bps = AetherFeedLoadTests.Patch(src, tgt);
        string sha = Convert.ToHexStringLower(SHA256.HashData(bps));
        string feed = $$"""
            {"format":1,"games":[{"disc":"SBWH4","title":"WINTER HEAT 4P","display_name":"Winter Heat (Aether)","match_id":"5AD43FB7","seats":4,"min_players":2,
              "players_per_saturn":1,"aether_ready":true,"aether_compat":1,
              "source":{"release":"Winter Heat (USA)","tracks":[{"track":1,"md5":"{{Convert.ToHexStringLower(MD5.HashData(src))}}","size":{{src.Length}}}]},
              "target":{"track01_md5":"{{Convert.ToHexStringLower(MD5.HashData(tgt))}}","bps":"patches/SBWH4.bps","bps_sha256":"{{sha}}"},
              "hardware":"untested","version":"v0.1","changes":"Initial Release"}]}
            """;
        const string B = "https://raw.githubusercontent.com/likeagfeld/Aether/next-1/online/aether/";
        var web = new FakeHttp(r => r.RequestUri!.ToString() switch
        {
            Channel.Url => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(Other) },
            B + "games.json" => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(feed) },
            B + "patches/SBWH4.bps" => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(bps) },
            _ => new HttpResponseMessage(HttpStatusCode.NotFound),
        });
        var got = await AetherFeed.LoadAsync(new HttpClient(web), t.Dir);
        var g = Assert.Single(got.Games);
        Assert.Equal(B + "patches/SBWH4.bps", Assert.Single(g.Patches).Url);
        Assert.DoesNotContain(web.Asked, u => u.Contains("/AO/", StringComparison.Ordinal) || u.Contains("R11/switchboard", StringComparison.Ordinal));
        Assert.True(AetherFeed.InFeed(B + "patches/SBWH4.bps"));          // the patcher downloads from the channel's branch
        Assert.False(AetherFeed.InFeed("https://raw.githubusercontent.com/someone/else/AO/online/aether/patches/SBWH4.bps"));
        Assert.False(AetherFeed.InFeed(B + "patches/../../../x.bps"));
    }
}
