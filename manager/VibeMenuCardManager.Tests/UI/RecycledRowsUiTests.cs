// Aether Card Manager, GPL-3.0-or-later.
// A list that recycles a row clears its content first, and Avalonia builds the list's row template for that empty item:
// every row template takes null (a player's crash, 2026-12-16: Make Aether Online discs closed while its game list
// scrolled, NullReferenceException in MakeOnlineWindow.Row).
using Avalonia.Controls;
using Avalonia.LogicalTree;
using Avalonia.Threading;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Online;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

[Collection("CardBackup (static RootOverrideForTests)")]
public class RecycledRowsUiTests
{
    static OnlineGames Many(LiteImage s, int n) => new()
    {
        Games = [.. Enumerable.Range(0, n).Select(i => s.Game with { MatchId = (uint)(0x10000000 + i), Title = $"GAME {i:D2}",
                                                                     Disc = $"SBT{i:D2}", DisplayName = $"Game {i:D2} (Aether)",
                                                                     Base = [.. s.Game.Base.Select(b => b with { Product = $"T-900{i:D2}" })] })],
        Origin = "test",
    };

    [Fact]
    public async Task The_make_window_scrolls_a_long_game_list_both_ways_without_closing()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        await HeadlessApp.Run(() =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [] };
            w.SetOnlineListForTests(Many(s, 40));
            var m = w.NewMakeOnlineWindow();
            m.Height = m.MinHeight;
            m.Show();
            Dispatcher.UIThread.RunJobs();
            for (int pass = 0; pass < 2; pass++)
            {
                m.Games.ScrollIntoView(39);
                Dispatcher.UIThread.RunJobs();
                m.Games.ScrollIntoView(0);
                Dispatcher.UIThread.RunJobs();
            }
            Assert.Equal(40, m.Games.ItemCount);
            m.Close();
            return Task.FromResult(true);
        });
    }

    [Fact]
    public async Task Every_window_list_row_template_takes_an_empty_item()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        await HeadlessApp.Run(() =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [] };
            w.SetOnlineListForTests(Many(s, 3));
            var lists = new List<(string Name, ListBox List)> { ("Make Aether Online discs", w.NewMakeOnlineWindow().Games) };
            using (var card = new TempCard())
            {
                w.Show();
                w.OpenCard(card.Dir);
                var restore = new RestoreWindow(w, w.Load!, []);
                lists.Add(("Restore: snapshots", restore.Snapshots));
                lists.Add(("Restore: changes", restore.Diff));
                foreach (var (name, list) in lists)
                {
                    var ex = Record.Exception(() => list.ItemTemplate!.Build(null));
                    Assert.True(ex is null, $"{name}: {ex}");
                }
            }
            return Task.FromResult(true);
        });
    }

    [Fact]
    public async Task The_lite_window_row_template_takes_an_empty_item()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        await HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [] };
            w.SetOnlineListForTests(Many(s, 3));
            w.UpdateHttpForTests = s.Serve();      // showing the window fetches the games list: never the real network
            w.Show();
            var shown = new TaskCompletionSource<LiteWindow>();
            w.LitePrompt = (_, l) => { shown.SetResult(l); return Task.FromResult(true); };
            var menu = w.GetLogicalDescendants().OfType<Menu>().First();
            var file = menu.Items.OfType<MenuItem>().Single(m => (m.Header as string) == "_File");
            file.Items.OfType<MenuItem>().Single(m => (m.Header as string) == "Aether Online Lite: make a disc for another drive or burning…").Command!.Execute(null);
            var lite = await shown.Task;
            var ex = Record.Exception(() => lite.Games.ItemTemplate!.Build(null));
            Assert.True(ex is null, ex?.ToString());
            return true;
        });
    }
}
