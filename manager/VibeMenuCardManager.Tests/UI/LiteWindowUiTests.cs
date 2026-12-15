// Aether Card Manager, GPL-3.0-or-later.
// File > "Aether Online Lite: make a disc for another drive or burning…", headless: its own window (not the card's Make
// window), opened with no card and never asking for one; only the feed's Lite games; Make disc asks where to save it every
// time (a fake picker), a folder that has the disc asks Replace / another folder / Cancel, and the finished card shows the
// final path; "Check for updates in a folder" shows an old disc's update in the card's words and Update replaces it.
using Avalonia.Controls;
using Avalonia.LogicalTree;
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Online;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

[Collection("CardBackup (static RootOverrideForTests)")]
public class LiteWindowUiTests
{
    const string Name = LiteImage.Name;
    static string T1(string dir) => Path.Combine(dir, Name, Name + " (Track 01).bin");

    /// <summary>The main window with no card, the feed's list (the Lite game and one that is not), opening the Lite window
    /// from the File menu; `use` drives it.</summary>
    static async Task<TResult> WithLite<TResult>(LiteImage s, Func<MainWindow, LiteWindow, Task<TResult>> use)
    {
        var notLite = s.Game with { MatchId = 0xE7558C56, Title = "GUARDIAN HEROES", Disc = "SBGH", DisplayName = "Guardian Heroes (Aether)" };
        return await HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [] };
            w.SetOnlineListForTests(new OnlineGames { Games = [s.Game, notLite], Origin = "test" });
            w.UpdateHttpForTests = s.Serve();
            w.Show();
            w.NoCardPrompt = (_, _) => throw new InvalidOperationException("the Lite tool asked for a card");
            var shown = new TaskCompletionSource<LiteWindow>();
            w.LitePrompt = (_, l) => { shown.SetResult(l); return Task.CompletedTask; };
            var menu = w.GetLogicalDescendants().OfType<Menu>().First();
            var file = menu.Items.OfType<MenuItem>().Single(m => (m.Header as string) == "_File");
            file.Items.OfType<MenuItem>().Single(m => (m.Header as string) == "Aether Online Lite: make a disc for another drive or burning…").Command!.Execute(null);
            return await use(w, await shown.Task);
        });
    }

    [Fact]
    public async Task With_no_card_it_opens_its_own_window_with_only_the_lite_games_and_nothing_about_a_card()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        var (title, games, cardWords, load) = await WithLite(s, (w, l) =>
        {
            var words = l.GetLogicalDescendants().OfType<TextBlock>().Select(x => x.Text ?? "")
                         .Concat(l.GetLogicalDescendants().OfType<ContentControl>().Select(x => x.Content as string ?? ""))
                         .Where(x => x.Contains("card", StringComparison.OrdinalIgnoreCase) || x.Contains("Save changes", StringComparison.Ordinal)).ToList();
            return Task.FromResult((l.Title, ((IEnumerable<OnlineGame>)l.Games.ItemsSource!).Select(g => g.Disc).ToList(), words, w.Load));
        });
        Assert.Equal("Aether Online Lite: make a disc for another drive or burning", title);
        Assert.Equal(["SBBOMB"], games);                                   // Guardian Heroes is not Lite (yet)
        Assert.Empty(cardWords);
        Assert.Null(load);
    }

    [Fact]
    public async Task Make_disc_asks_where_to_save_every_time_and_shows_the_final_path()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        string a = Path.Combine(t.Dir, "Burn A"), b = Path.Combine(t.Dir, "Burn B");
        var (asked, first, second, title, text) = await WithLite(s, async (_, l) =>
        {
            var folders = new Queue<string>([a, b]);
            int asked = 0;
            l.PickSaveFolder = () => { asked++; return Task.FromResult<string?>(folders.Dequeue()); };
            l.SelectGame("SATURN BOMBERMAN");
            await l.CheckImage(s.Cue);
            await l.Make();
            string? first = l.SavedFolder;
            await l.CheckImage(s.Cue);
            await l.Make();                                                 // asked again: never the last folder
            return (asked, first, l.SavedFolder, l.ResultTitle.Text, l.Result.Text);
        });
        Assert.Equal(2, asked);
        Assert.Equal(Path.Combine(a, Name), first);
        Assert.Equal(Path.Combine(b, Name), second);
        Assert.Equal($"{Name} is saved", title);
        Assert.StartsWith(Path.Combine(b, Name), text);
        Assert.Equal(s.Game.TargetMd5, LiteImage.Md5(File.ReadAllBytes(T1(a))));
        Assert.Equal(s.Game.TargetMd5, LiteImage.Md5(File.ReadAllBytes(T1(b))));
    }

    [Fact]
    public async Task A_folder_that_has_the_disc_asks_and_another_folder_or_replace_or_cancel_do_what_they_say()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        string a = Path.Combine(t.Dir, "Burn A"), b = Path.Combine(t.Dir, "Burn B");
        Directory.CreateDirectory(Path.Combine(a, Name));
        File.WriteAllText(Path.Combine(a, Name, "old.txt"), "old");
        var r = await WithLite(s, async (_, l) =>
        {
            var folders = new Queue<string?>([a, b, a, a, null]);
            var answers = new Queue<LiteConflict>([LiteConflict.Another, LiteConflict.Replace, LiteConflict.Cancel]);
            var conflicts = new List<string>();
            l.PickSaveFolder = () => Task.FromResult(folders.Dequeue());
            l.AskConflict = p => { conflicts.Add(p); return Task.FromResult(answers.Dequeue()); };
            l.SelectGame("SATURN BOMBERMAN");
            await l.CheckImage(s.Cue);
            await l.Make();                                                 // a: has it -> another folder -> b
            string? firstSaved = l.SavedFolder;
            await l.CheckImage(s.Cue);
            await l.Make();                                                 // a: has it -> Replace
            string? secondSaved = l.SavedFolder;
            await l.CheckImage(s.Cue);
            await l.Make();                                                 // a: has it -> Cancel
            string cancelled = l.ResultTitle.Text!;
            await l.CheckImage(s.Cue);
            await l.Make();                                                 // the picker cancelled
            return (conflicts, firstSaved, secondSaved, cancelled, NoFolder: l.ResultTitle.Text);
        });
        Assert.Equal([Path.Combine(a, Name), Path.Combine(a, Name), Path.Combine(a, Name)], r.conflicts);
        Assert.Equal(Path.Combine(b, Name), r.firstSaved);
        Assert.Equal(Path.Combine(a, Name), r.secondSaved);
        Assert.Equal("old", File.ReadAllText(Path.Combine(a, Name, "old.txt")));           // not a disc file: kept in the new folder
        Assert.Equal(s.Game.TargetMd5, LiteImage.Md5(File.ReadAllBytes(T1(a))));
        Assert.Equal("Not saved", r.cancelled);
        Assert.Equal("Not saved", r.NoFolder);
        Assert.Equal([Name], Directory.GetFileSystemEntries(a).Select(Path.GetFileName));   // nothing hidden left
    }

    [Fact]
    public async Task Check_for_updates_in_a_folder_shows_an_old_discs_update_and_Update_replaces_it()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        string folder = Path.Combine(t.Dir, "Burned");
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Dir)!));
        var made = await OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), found, folder);
        var bytes = File.ReadAllBytes(T1(folder));
        bytes[^9] ^= 1;
        File.WriteAllBytes(T1(folder), bytes);
        var (title, line, ok, after) = await WithLite(s, async (_, l) =>
        {
            l.PickUpdatesFolder = () => Task.FromResult<string?>(folder);
            l.PickImage = _ => Task.FromResult<string?>(s.Cue);
            await l.CheckUpdatesIn(folder);
            string title = l.UpdatesTitle.Text!;
            string line = string.Join("\n", l.UpdateRows.GetLogicalDescendants().OfType<TextBlock>().Select(x => x.Text));
            bool ok = await l.UpdateDisc(Assert.Single(l.UpdateDiscs));
            await l.CheckUpdatesIn(folder);
            return (title, line, ok, l.UpdatesTitle.Text);
        });
        Assert.Equal($"1 disc has an update in {folder}.", title);
        Assert.Contains($"Update available: {s.Game.Version} - {s.Game.Changes}", line);
        Assert.True(ok);
        Assert.Equal(s.Game.TargetMd5, LiteImage.Md5(File.ReadAllBytes(T1(folder))));
        Assert.Equal($"Your discs in {folder} are up to date.", after);
        Assert.Equal(made.Folder, Path.Combine(folder, Name));
    }

    // The card's own Make window keeps its rules (and says nothing of Lite): the two tools stay apart.
    [Fact]
    public async Task The_card_make_window_is_unchanged_and_has_no_folder_or_lite_choice()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        var words = await HeadlessApp.Run(() =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [] };
            w.SetOnlineListForTests(s.List);
            var m = w.NewMakeOnlineWindow();
            return Task.FromResult(m.GetLogicalDescendants().OfType<ContentControl>().Select(x => x.Content as string ?? "")
                                    .Where(x => x.Contains("folder", StringComparison.OrdinalIgnoreCase) || x.Contains(".bin", StringComparison.Ordinal)).ToList());
        });
        Assert.Empty(words);
    }
}
