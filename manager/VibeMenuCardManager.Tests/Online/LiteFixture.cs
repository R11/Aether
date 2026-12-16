// Aether Card Manager, GPL-3.0-or-later.
// A player's vanilla image for "Make a disc for another drive or for burning" (Aether Online Lite): Saturn Bomberman's
// Track 01 (40 raw Mode 1 sectors, its IP MK-81070) and two audio tracks (Track 02 with a 2-second pregap), as a Redump
// split .cue/.bin or as one merged .bin; the feed's game for it (display_name, the target's md5, the patch's sha256),
// its patched Track 01 five sectors longer than the retail one (so a single-.bin cue must use the patched size), and a
// fake feed serving the patch. Synthetic data only.
using System.Net;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online;

sealed record LiteImage(string Dir, string Cue, byte[] Source, byte[] Target, byte[] Audio2, byte[] Audio3, byte[] Patch, OnlineGame Game,
                        OnlineGames List, string PatchUrl)
{
    public const string Name = "Saturn Bomberman (Aether)";
    public const uint MatchId = 0x20EB4DDD;

    public FakeHttp Serve() => new(r => r.RequestUri!.ToString() == PatchUrl
        ? new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(Patch) }
        : new HttpResponseMessage(HttpStatusCode.NotFound));

    public static string Md5(byte[] b) => Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(b));

    static byte[] Ip(string product, string area) =>
        SystemIdReader.Make(new Dictionary<string, string> { ["product"] = product, ["area"] = area, ["title"] = "SATURN BOMBERMAN", ["device"] = "CD-1/1" });

    /// <summary>The image under `root`/Saturn Bomberman (USA) (1S): split (Redump) or merged (one .bin).</summary>
    public static LiteImage Make(string root, bool merged = false, bool cover = false)
    {
        // the patched Track 01: a switchboard disc (its XBAND.BIN payload: match id 20EB4DDD) with the retail IP, 45
        // sectors; the retail one: its first 40 sectors with the payload's sectors not there
        string sb = Path.Combine(root, ".switchboard");
        var ip = Ip("MK-81070", "U");
        Card.OnlineDiscFixture.Make(sb, "SBBOMB", MatchId, "SATURN BOMBERMAN", ip: [.. ip, .. new byte[2048 - ip.Length]], cover: cover);
        byte[] built = File.ReadAllBytes(Path.Combine(sb, "SBBOMB SWITCHBOARD (Track 01).bin"));
        Directory.Delete(sb, true);
        int ts = Math.Max(45, built.Length / 2352);               // with a cover slot: the built disc's own length
        var target = new byte[2352 * ts];
        built.CopyTo(target, 0);
        for (int s = built.Length / 2352; s < ts; s++) Mode1Sector.Build(s, new byte[2048].Select((_, i) => (byte)(i + s)).ToArray(), target.AsSpan(s * 2352, 2352));
        var source = target[..(2352 * (ts - 5))];
        for (int i = 2352 * 19 + 16; i < 2352 * 21 + 600; i++) source[i] ^= 0x41;
        var audio2 = TempCard.DataBytes(5, 2352 * 160);           // a 2-second pregap (150 frames) then 10 frames
        var audio3 = TempCard.DataBytes(9, 2352 * 30);
        string dir = Path.Combine(root, "Saturn Bomberman (USA) (1S)");
        Directory.CreateDirectory(dir);
        string cue = Path.Combine(dir, "Saturn Bomberman (USA) (1S).cue");
        if (merged)
        {
            File.WriteAllBytes(Path.Combine(dir, "SB.bin"), [.. source, .. audio2, .. audio3]);
            // Track 02 starts at its INDEX 00 (frame 40), Track 03 at frame 40 + 160
            File.WriteAllText(cue, "FILE \"SB.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n" +
                                   "  TRACK 02 AUDIO\r\n    INDEX 00 00:00:40\r\n    INDEX 01 00:02:40\r\n" +
                                   "  TRACK 03 AUDIO\r\n    INDEX 01 00:02:50\r\n");
        }
        else
        {
            string T(int n) => $"Saturn Bomberman (USA) (1S) (Track {n:00}).bin";
            File.WriteAllBytes(Path.Combine(dir, T(1)), source);
            File.WriteAllBytes(Path.Combine(dir, T(2)), audio2);
            File.WriteAllBytes(Path.Combine(dir, T(3)), audio3);
            File.WriteAllText(cue, $"FILE \"{T(1)}\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n" +
                                   $"FILE \"{T(2)}\" BINARY\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:02:00\r\n" +
                                   $"FILE \"{T(3)}\" BINARY\r\n  TRACK 03 AUDIO\r\n    INDEX 01 00:00:00\r\n");
        }
        byte[] patch = BpsWriter.Simple(source, target);
        string url = AetherFeed.Base + "patches/SBBOMB.bps";
        var p = new OnlinePatch(url, Bps.Crc(patch.AsSpan(0, patch.Length - 4)), Bps.Crc(source), source.Length, Bps.Crc(target), target.Length,
                                "SBBOMB (Track 01).bin");
        var game = ListFixture.Bomberman(p, patch) with
        {
            Disc = "SBBOMB", DisplayName = Name, TargetMd5 = Md5(target), Version = "v0.11",
            Tracks = [new AetherFeedTrack(1, Md5(source), source.Length), new AetherFeedTrack(2, Md5(audio2), audio2.Length),
                      new AetherFeedTrack(3, Md5(audio3), audio3.Length)],
        };
        return new LiteImage(dir, cue, source, target, audio2, audio3, patch, game, new OnlineGames { Games = [game], Origin = "test" }, url);
    }
}
