// Aether Card Manager, GPL-3.0-or-later.
// An Aether Online disc made from the user's own image with a BPS patch from the games list. Synthetic data only:
// the "retail" track is the online fixture disc's Track 01 with its payload's bytes changed, the patch this test
// writer's, served by a fake HTTP handler.
using System.Net;
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online;

public class OnlinePatcherTests
{
    const string PatchFile = "SBBOMB (Track 01).bin";
    static readonly string PatchUrl = OnlineGames.Base + "patches/sbbomb.bps";

    sealed record Setup(string Card, string Images, string Source, byte[] Target, byte[] Patch, OnlineGames Games);

    static Setup Make(TempCard t, string? url = null)
    {
        string card = Path.Combine(t.Dir, "card"), images = Path.Combine(t.Dir, "images");
        Directory.CreateDirectory(Path.Combine(card, "aether"));
        string made = OnlineDiscFixture.Make(Path.Combine(t.Dir, "made"), "SBBOMB", 0xE5C67C32, "SATURN BOMBERMAN");
        byte[] target = File.ReadAllBytes(Path.Combine(t.Dir, "made", "SBBOMB SWITCHBOARD (Track 01).bin"));
        byte[] source = (byte[])target.Clone();
        for (int i = 20 * 2352 + 16; i < 20 * 2352 + 600; i++) source[i] ^= 0x5A;      // the payload is not on a retail disc
        string dir = Path.Combine(images, "Saturn Bomberman (USA)");
        Directory.CreateDirectory(dir);
        string src = Path.Combine(dir, "Saturn Bomberman (USA) (Track 01).bin");
        File.WriteAllBytes(src, source);
        File.WriteAllBytes(Path.Combine(dir, "Saturn Bomberman (USA) (Track 02).bin"), TempCard.DataBytes(3, 2352 * 4));
        File.WriteAllText(Path.Combine(dir, "Saturn Bomberman (USA).cue"),
            "FILE \"Saturn Bomberman (USA) (Track 01).bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n" +
            "FILE \"Saturn Bomberman (USA) (Track 02).bin\" BINARY\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:02:00\r\n");
        File.WriteAllBytes(Path.Combine(images, "unrelated.bin"), new byte[source.Length]);      // same size, another CRC
        byte[] patch = BpsWriter.Simple(source, target);
        string json = $$"""{"version":1,"games":[{"match_id":"E5C67C32","title":"SATURN BOMBERMAN","title_keys":["BOMBERMAN"],"seats":10,"min_players":2,"per_saturn":2,"folder":"SBBOMB","patches":[{"url":"{{url ?? PatchUrl}}","patch_crc32":"{{Bps.Crc(patch.AsSpan(0, patch.Length - 4)):X8}}","source":{"crc32":"{{Bps.Crc(source):X8}}","size":{{source.Length}}},"target":{"crc32":"{{Bps.Crc(target):X8}}","size":{{target.Length}}},"file":"{{PatchFile}}"}]}]}""";
        return new Setup(card, images, src, target, patch, OnlineGames.Parse(json, "test")!);
    }

    static FakeHttp Serve(byte[] patch) =>
        new(r => r.RequestUri!.ToString() == PatchUrl ? new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(patch) }
                                                     : new HttpResponseMessage(HttpStatusCode.NotFound));

    [Fact]
    public async Task The_users_image_becomes_an_online_disc_on_the_card()
    {
        using var t = new TempCard();
        var s = Make(t);
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        Assert.Equal(Path.Combine(Path.GetDirectoryName(s.Source)!, "Saturn Bomberman (USA).cue"), found.Source);   // the user's image: its cue
        Assert.Equal(s.Source, found.Image!.Track1.File);
        var http = Serve(s.Patch);
        var made = await OnlinePatcher.MakeAsync(new HttpClient(http), new CardFs(s.Card), found);
        Assert.Equal([PatchUrl], http.Asked);
        string dir = Path.Combine(s.Card, "AetherOnlineGames", "SBBOMB");
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(dir, PatchFile)));
        Assert.Equal(TempCard.DataBytes(3, 2352 * 4), File.ReadAllBytes(Path.Combine(dir, "Saturn Bomberman (USA) (Track 02).bin")));
        Assert.Equal($"FILE \"{PatchFile}\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n" +
                     "FILE \"Saturn Bomberman (USA) (Track 02).bin\" BINARY\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:02:00\r\n",
                     File.ReadAllText(Path.Combine(dir, "SBBOMB.cue")));
        Assert.Equal("/AetherOnlineGames/SBBOMB/SBBOMB.cue", made.Cue);
        Assert.Equal(["E5C67C32 10 2 2 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n"], OnlineIndex.Lines(s.Card, s.Games));
        // the user's image is untouched, and a second run never writes over the disc
        Assert.Equal(found.Patch.SourceCrc, Bps.Crc(File.ReadAllBytes(s.Source)));
        await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeAsync(new HttpClient(Serve(s.Patch)), new CardFs(s.Card), found));
    }

    [Fact]
    public async Task A_damaged_patch_writes_nothing()
    {
        using var t = new TempCard();
        var s = Make(t);
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        var bad = (byte[])s.Patch.Clone();
        bad[30] ^= 1;
        Assert.Contains("CRC32", (await Assert.ThrowsAsync<OnlinePatchException>(() =>
            OnlinePatcher.MakeAsync(new HttpClient(Serve(bad)), new CardFs(s.Card), found))).Message);
        Assert.False(Directory.Exists(Path.Combine(s.Card, "AetherOnlineGames")));
    }

    [Fact]
    public async Task A_source_that_changed_since_it_was_found_writes_nothing()
    {
        using var t = new TempCard();
        var s = Make(t);
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        var b = File.ReadAllBytes(s.Source);
        b[100] ^= 1;
        File.WriteAllBytes(s.Source, b);
        await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeAsync(new HttpClient(Serve(s.Patch)), new CardFs(s.Card), found));
        Assert.False(Directory.Exists(Path.Combine(s.Card, "AetherOnlineGames", "SBBOMB")));
    }

    [Fact]
    public async Task Nothing_is_downloaded_from_outside_the_games_lists_folder()
    {
        using var t = new TempCard();
        var s = Make(t);
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        // a list that names another place does not read as a patch at all; one forged past the reader is refused unasked
        using (var t2 = new TempCard()) Assert.Empty(Make(t2, "https://example.com/sbbomb.bps").Games.Games.Single().Patches);
        var forged = found with { Patch = found.Patch with { Url = "https://example.com/game.bin" } };
        var http = Serve(s.Patch);
        await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeAsync(new HttpClient(http), new CardFs(s.Card), forged));
        Assert.Empty(http.Asked);
    }
}
