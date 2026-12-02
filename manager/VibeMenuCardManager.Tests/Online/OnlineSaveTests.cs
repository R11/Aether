// Aether Card Manager, GPL-3.0-or-later.
// Save changes writes /aether/ONLINE.IDX as a card build does: the card's AetherOnlineGames/ discs, with the seats of
// the games list the app holds, and no file when there are none.
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Card;

namespace VibeMenuCardManager.Tests.Online;

public class OnlineSaveTests
{
    static string Idx(string card) => Path.Combine(card, "aether", "ONLINE.IDX");

    static void BuildCard(string root)
    {
        Directory.CreateDirectory(Path.Combine(root, "aether"));
        var db = new List<GameRecord> { new() { Key = "T-00001", TitleEn = "Alpha Game", DiscCount = 1, Year = 1996 } };
        File.WriteAllBytes(Path.Combine(root, "aether", "GAMES.DB"), GamesDb.Write(db, [], new Dictionary<string, string>(), 20261202));
        Directory.CreateDirectory(Path.Combine(root, "Games", "Alpha"));
        var sid = SystemIdReader.Make(new Dictionary<string, string> { ["product"] = "T-00001", ["area"] = "U", ["title"] = "ALPHA GAME", ["device"] = "CD-1/1" });
        File.WriteAllBytes(Path.Combine(root, "Games", "Alpha", "Alpha.iso"), [.. sid, .. new byte[2048 - sid.Length]]);
    }

    static ApplyReport Save(string card, OnlineGames? games = null)
    {
        var load = CardEditSession.Load(card, 20261202);
        var row = load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso");
        row.Favorite = !row.Favorite;
        return CardEditSession.Apply(new CardFs(card), load, 20261202, null, CancellationToken.None, onlineGames: games);
    }

    [Fact]
    public void Save_changes_writes_ONLINE_IDX_and_removes_a_stale_one()
    {
        using var t = new TempCard();
        BuildCard(t.Dir);
        OnlineDiscFixture.Make(Path.Combine(t.Dir, "AetherOnlineGames", "SBBOMB"), "SBBOMB", 0xE5C67C32, "SATURN BOMBERMAN");
        var r = Save(t.Dir);
        Assert.Equal("E5C67C32 10 2 2 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n", File.ReadAllText(Idx(t.Dir), Encoding.ASCII));
        Assert.Contains("ONLINE.IDX", r.Steps);
        var mine = OnlineGames.Parse("""{"version":1,"games":[{"match_id":"E5C67C32","title":"SATURN BOMBERMAN","title_keys":["BOMBERMAN"],"seats":4,"min_players":2,"per_saturn":2,"folder":"SBBOMB"}]}""", "test");
        Save(t.Dir, mine);
        Assert.Equal("E5C67C32 4 2 2 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n", File.ReadAllText(Idx(t.Dir), Encoding.ASCII));
        Directory.Delete(Path.Combine(t.Dir, "AetherOnlineGames"), recursive: true);
        Save(t.Dir);
        Assert.False(File.Exists(Idx(t.Dir)));
    }
}
