// Aether Card Manager, GPL-3.0-or-later.
// The online buckets in the window (headless): the sidebar's Aether Online and XBAND & NetLink rows with their logos
// and counts, CHECK's "Online games outside their bucket" (after the background read of the discs), each bucket's list
// and toolbar, Move to / Remove / Leave it here, the Gather wizard (answered here), adds from the PC (a plain disc
// dropped on Aether Online is offered XBAND & NetLink instead), one Ctrl+Z for each, and Save changes writing it all
// after the PC backup -- nothing on the card changes before Save changes.
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

[Collection("CardBackup (static RootOverrideForTests)")]
public class OnlineBucketsUiTests
{
    static byte[] Ip(string product, string area) =>
        SystemIdReader.Make(new Dictionary<string, string> { ["product"] = product, ["area"] = area, ["title"] = "T", ["device"] = "CD-1/1" });

    static string Cue(string folder, string stem, bool payload, string product, string area)
    {
        string cue = OnlineDiscFixture.Make(folder, stem, 0x55AA0001, "SATURN BOMBERMAN", payload: payload, ip: Ip(product, area));
        File.WriteAllBytes(Path.Combine(folder, stem + " (Track 02).bin"), new byte[2352]);
        return cue;
    }

    static void PlainIso(string folder, string name, string product, string area)
    {
        Directory.CreateDirectory(folder);
        File.WriteAllBytes(Path.Combine(folder, name), [.. Ip(product, area), .. new byte[2048 * 20]]);
    }

    /// <summary>A card with: an XBAND disc in the bucket, one outside it, an Aether Online disc outside its bucket, the
    /// user's homebrew NetLink folder and a plain game.</summary>
    static void MakeCard(string root)
    {
        Directory.CreateDirectory(Path.Combine(root, "aether"));
        File.WriteAllBytes(Path.Combine(root, "aether", "GAMES.DB"), GamesDb.Write([], [], new Dictionary<string, string>(), 20261202));
        Cue(Path.Combine(root, "XBAND & NetLink", "USA", "Virtual-On"), "VO", payload: false, "MK-81072", "U");
        Cue(Path.Combine(root, "Duke Nukem 3D (USA)"), "Duke", payload: false, "MK-81071", "U");
        Cue(Path.Combine(root, "Bomb Online"), "Bomb", payload: true, "MK-81070", "U");
        PlainIso(Path.Combine(root, "!_NETLINK COUP TEST", "Coup 1.0"), "game.iso", "", "U");
        PlainIso(Path.Combine(root, "Daytona USA"), "Daytona.iso", "MK-81200", "U");
    }

    static MainWindow Window(string dir)
    {
        var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
        w.AllowFixedVolumeForTests(VolumeResolver.Resolve(dir).Id!);
        return w;
    }

    static int Count(MainWindow w, MainWindow.LibraryView v) =>
        ((IEnumerable<object>)w.ViewsList.ItemsSource!).OfType<MainWindow.NavViewItem>().Single(i => i.Kind == v).Count;

    [Fact]
    public async Task The_sidebar_counts_the_buckets_and_the_check_finds_online_discs_outside_them()
    {
        using var card = new TempCard();
        MakeCard(card.Dir);
        MainWindow.LeavePathOverrideForTests = Path.Combine(card.Dir, "..", $"vmcm-leave-{Guid.NewGuid():N}.json");
        try
        {
            await HeadlessApp.Run(async () =>
            {
                var w = Window(card.Dir);
                w.Show();
                w.OpenCard(card.Dir);
                await w.OnlineScanTaskForTests!;
                Assert.Equal(1, Count(w, MainWindow.LibraryView.XbandBucket));
                Assert.Equal(0, Count(w, MainWindow.LibraryView.AetherBucket));
                Assert.Equal(2, Count(w, MainWindow.LibraryView.OutsideBucket));     // Duke, the Aether disc; never Coup or Daytona
                var items = ((IEnumerable<object>)w.ViewsList.ItemsSource!).OfType<MainWindow.NavViewItem>().ToList();
                Assert.NotNull(items.Single(i => i.Kind == MainWindow.LibraryView.XbandBucket).Logo);

                w.SelectViewForTests(MainWindow.LibraryView.XbandBucket);
                Assert.True(w.BucketAddButton.IsVisible);
                Assert.Equal("XBAND & NetLink", w.LibraryTitle.Text);
                Assert.Equal("XBAND & NetLink/USA", Assert.IsType<MainWindow.FolderListRow>(w.LibraryItemsForTests[0]).Folder.Path);   // its subfolders
                Assert.Equal("XBAND & NetLink/USA/Virtual-On/VO.cue", Assert.Single(w.LibraryItemsForTests.OfType<GameRow>()).Path);

                // CHECK: move each to its own bucket, one Ctrl+Z
                w.SelectViewForTests(MainWindow.LibraryView.OutsideBucket);
                Assert.Equal(2, w.LibraryItemsForTests.Count);
                foreach (var i in w.LibraryItemsForTests) w.GameList.SelectedItems!.Add(i);
                w.MoveSelectedToOwnBucket();
                Assert.Equal(0, Count(w, MainWindow.LibraryView.OutsideBucket));
                Assert.Equal(2, Count(w, MainWindow.LibraryView.XbandBucket));
                Assert.Equal(1, Count(w, MainWindow.LibraryView.AetherBucket));
                Assert.Contains(w.Load!.BucketMoves, m => m.From == "Bomb Online" && m.To == "AetherOnlineGames/Bomb Online" && m.Folder);
                Assert.True(Directory.Exists(Path.Combine(card.Dir, "Duke Nukem 3D (USA)")));      // nothing moved yet
                w.UndoLast();
                Assert.Empty(w.Load.BucketMoves);
                Assert.Equal(2, Count(w, MainWindow.LibraryView.OutsideBucket));

                // Leave it here: remembered for this card on this PC, not on the card
                var duke = w.Load.Rows.Single(r => r.Path.StartsWith("Duke", StringComparison.Ordinal));
                w.GameList.SelectedItems!.Clear();
                w.GameList.SelectedItem = duke;
                w.LeaveSelectedHere();
                Assert.Equal(1, Count(w, MainWindow.LibraryView.OutsideBucket));
                Assert.False(CardEditSession.HasChanges(w.Load));
                w.OpenCard(card.Dir);
                await w.OnlineScanTaskForTests!;
                Assert.Equal(1, Count(w, MainWindow.LibraryView.OutsideBucket));
                return 0;
            });
        }
        finally { try { File.Delete(MainWindow.LeavePathOverrideForTests!); } catch (IOException) { } MainWindow.LeavePathOverrideForTests = null; }
    }

    [Fact]
    public async Task Gather_adds_and_save_changes_write_the_buckets()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var backups = new TempCard();
        MakeCard(card.Dir);
        string plainOnPc = Path.Combine(pc.Dir, "Sega Rally Plus", "Rally.cue");
        Cue(Path.Combine(pc.Dir, "Sega Rally Plus"), "Rally", payload: false, "GS-9116", "J");
        PlainIso(Path.Combine(pc.Dir, "Plain"), "plain.iso", "MK-81200", "U");
        CardBackup.RootOverrideForTests = backups.Dir;
        MainWindow.LeavePathOverrideForTests = Path.Combine(pc.Dir, "leave.json");
        try
        {
            var status = await HeadlessApp.Run(async () =>
            {
                var w = Window(card.Dir);
                w.Show();
                w.OpenCard(card.Dir);
                await w.OnlineScanTaskForTests!;

                IReadOnlyList<GatherItem>? offered = null;
                w.GatherPrompt = (_, items) =>
                {
                    offered = items;
                    // the user keeps the defaults but leaves the Aether disc where it is
                    return Task.FromResult<IReadOnlyList<GatherItem>?>([.. items.Select(i => i.Target == BucketTarget.AetherOnline ? i with { Target = BucketTarget.Leave } : i)]);
                };
                await w.GatherFromMyFolders();
                Assert.NotNull(offered);
                Assert.Contains(offered!, i => i.From == "!_NETLINK COUP TEST" && i.Target == BucketTarget.Homebrew && i.Name == "NETLINK COUP TEST");
                Assert.Contains(offered!, i => i.From == "Duke Nukem 3D (USA)" && i.Target == BucketTarget.Usa);
                Assert.Contains(offered!, i => i.From == "Bomb Online" && i.Target == BucketTarget.AetherOnline);
                Assert.DoesNotContain(offered!, i => i.From.StartsWith("Daytona", StringComparison.Ordinal) || i.From.StartsWith("XBAND", StringComparison.Ordinal));
                Assert.Equal(2, w.Load!.BucketMoves.Count);
                Assert.True(Directory.Exists(Path.Combine(card.Dir, "!_NETLINK COUP TEST")));

                // a plain disc dropped on Aether Online: no patch for it, the user says XBAND & NetLink instead
                w.SelectViewForTests(MainWindow.LibraryView.AetherBucket);
                var asked = new List<string>();
                w.YesNoPrompt = (_, title, _) => { asked.Add(title); return Task.FromResult(true); };
                w.AddGamesPrompt = _ => Task.FromResult<IReadOnlyList<string>?>([plainOnPc]);
                await w.AddGames();
                Assert.Equal(["Put it in XBAND & NetLink?"], asked);
                var add = Assert.Single(w.Load.PendingAdds);
                Assert.Equal("XBAND & NetLink/Japan/Sega Rally Plus", add.To);
                // Remove drops the staged add again; Ctrl+Z brings it back
                w.SelectViewForTests(MainWindow.LibraryView.XbandBucket);
                w.GameList.SelectedItem = w.LibraryItemsForTests.OfType<MainWindow.PendingAddRow>().Single();
                w.RemoveSelectedFromBucket();
                Assert.Empty(w.Load.PendingAdds);
                w.UndoLast();
                Assert.Single(w.Load.PendingAdds);

                Assert.Contains(w.Load.Rows, r => r.Path.StartsWith("!_NETLINK", StringComparison.Ordinal));
                await w.SaveChanges();
                return w.Status.Text ?? "";
            });
            Assert.StartsWith("Saved:", status);
            Assert.NotEmpty(Directory.GetDirectories(backups.Dir));                         // the PC backup came first
            string x = Path.Combine(card.Dir, "XBAND & NetLink");
            Assert.True(File.Exists(Path.Combine(x, "Homebrew", "NETLINK COUP TEST", "Coup 1.0", "game.iso")));
            Assert.True(File.Exists(Path.Combine(x, "USA", "Duke Nukem 3D (USA)", "Duke.cue")));
            Assert.True(File.Exists(Path.Combine(x, "Japan", "Sega Rally Plus", "Rally.cue")));
            Assert.True(File.Exists(Path.Combine(x, "Japan", "Sega Rally Plus", "Rally (Track 02).bin")));
            Assert.True(File.Exists(Path.Combine(x, "FOLDER.PNG")));
            Assert.True(Directory.Exists(Path.Combine(card.Dir, "Bomb Online")));        // left where it is
            Assert.False(Directory.Exists(Path.Combine(card.Dir, "!_NETLINK COUP TEST")));
            var lib = LibraryIndex.Read(File.ReadAllBytes(Path.Combine(card.Dir, "aether", "LIBRARY.IDX"))).Entries.Select(e => e.Path).ToList();
            Assert.Contains("XBAND & NetLink/USA/Duke Nukem 3D (USA)/Duke.cue", lib);
            Assert.Contains("XBAND & NetLink/Japan/Sega Rally Plus/Rally.cue", lib);
        }
        finally { CardBackup.RootOverrideForTests = null; MainWindow.LeavePathOverrideForTests = null; }
    }

    [Fact]
    public async Task The_make_window_lists_every_game_with_the_image_that_matched_and_its_kind()
    {
        using var pc = new TempCard();
        void Src(string cue, string track)
        {
            File.WriteAllBytes(Path.Combine(pc.Dir, track), new byte[4]);
            File.WriteAllText(Path.Combine(pc.Dir, cue), $"FILE \"{track}\" BINARY\r\n  TRACK 01 MODE1/2352\r\n");
        }
        Src("Saturn Bomberman (USA).cue", "Saturn Bomberman (USA) (Track 1).bin");
        Src("Keriotosse! (1996)(Fuji Television)(JP).cue", "Keriotosse! (1996)(Fuji Television)(JP)(Track 01 of 02).bin");
        var bundled = Core.Online.OnlineGames.Bundled;
        var patch = new Core.Online.OnlinePatch(Core.Online.OnlineGames.Base + "patches/x.bps", 1, 2, 3, 4, 5, "x.bin");
        var games = bundled.Games.Select(g => g.Title is "SATURN BOMBERMAN" or "KERIOTOSSE 4P" ? g with { Patches = [patch] } : g).ToList();
        var list = new Core.Online.OnlineGames { Games = games, Origin = "test" };
        var found = new List<Core.Online.OnlineSourceFound>
        {
            new(games.First(g => g.Title == "SATURN BOMBERMAN"), patch, Path.Combine(pc.Dir, "Saturn Bomberman (USA) (Track 1).bin")),
            new(games.First(g => g.Title == "KERIOTOSSE 4P"), patch, Path.Combine(pc.Dir, "Keriotosse! (1996)(Fuji Television)(JP)(Track 01 of 02).bin")),
        };
        Assert.Equal("Redump", MakeOnlineWindow.MatchLabel(found[0]));
        Assert.Equal("TOSEC JP", MakeOnlineWindow.MatchLabel(found[1]));
        var made = new List<string>();
        var (button, summary) = await HeadlessApp.Run(async () =>
        {
            var w = new MakeOnlineWindow(list, _ => Task.FromResult(found), (f, report) =>
            {
                foreach (var x in f) { made.Add(x.Game.Title); report(x, "Made: /AetherOnlineGames/" + x.Game.Folder, true); }
                return Task.CompletedTask;
            });
            await w.Search(pc.Dir);
            string b = w.MakeButton.Content as string ?? "";
            w.MakeButton.Command?.Execute(null);
            w.MakeButton.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Avalonia.Controls.Button.ClickEvent));
            return (b, w.Summary.Text ?? "");
        });
        Assert.Equal("Make 2 discs", button);
        Assert.Equal(["SATURN BOMBERMAN", "KERIOTOSSE 4P"], made);
        Assert.StartsWith("2 of 2 disc(s) made", summary);
    }
}
