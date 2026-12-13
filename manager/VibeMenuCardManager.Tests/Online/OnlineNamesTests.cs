// Aether Card Manager, GPL-3.0-or-later.
// OnlineNames: an Aether Online game's card name ("<display_name>", or the title without its nP tags + " (Aether)"),
// made safe for FAT/Windows, numbered on a collision, its track files and its .cue's FILE lines.
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Online;

public class OnlineNamesTests
{
    [Theory]
    [InlineData("Guardian Heroes (Aether)", "GUARDIAN HEROES", "Guardian Heroes (Aether)")]
    [InlineData(null, "WINTER HEAT 4P", "WINTER HEAT (Aether)")]
    [InlineData(null, "DIE HARD ARCADE 2P", "DIE HARD ARCADE (Aether)")]
    [InlineData("Fire Pro: S/6Men? (Aether)", "X", "Fire Pro S 6Men (Aether)")]
    public void Name(string? display, string title, string want) =>
        Assert.Equal(want, OnlineNames.For(TestGames.Online(title, display)));

    [Fact]
    public void Collisions_get_a_number() =>
        Assert.Equal("Keriotosse (Aether) (2)", OnlineNames.Unique("Keriotosse (Aether)", new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "keriotosse (aether)" }));

    [Fact]
    public void Track_file_names() =>
        Assert.Equal("Guardian Heroes (Aether) (Track 01).bin", OnlineNames.TrackFile("Guardian Heroes (Aether)", 1));

    [Fact]
    public void Cue_rewrite_points_every_FILE_at_the_new_names()
    {
        var cue = "FILE \"SBGH SWITCHBOARD (Track 01).bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\nFILE \"SBGH SWITCHBOARD (Track 02).bin\" BINARY\r\n  TRACK 02 AUDIO\r\n    INDEX 01 00:00:00\r\n";
        var got = OnlineNames.RewriteCue(cue, "Guardian Heroes (Aether)");
        Assert.Contains("FILE \"Guardian Heroes (Aether) (Track 01).bin\" BINARY", got);
        Assert.Contains("FILE \"Guardian Heroes (Aether) (Track 02).bin\" BINARY", got);
        Assert.DoesNotContain("SBGH", got);
        Assert.Contains("\r\n", got);                       // line endings kept
    }
}

static class TestGames
{
    public static OnlineGame Online(string title, string? display) =>
        OnlineGamesTests.Sample(title) with { DisplayName = display };
}
