// Aether Card Manager, GPL-3.0-or-later.
// "Make Aether Online discs" with no card open (headless): the window opens anyway with the no-card banner, Open card…
// runs the open flow and the window carries on (the picked game and checked image stay, Make disc stages), and Save to
// a folder… makes the disc into <folder>/AetherOnlineGames/<game>/ on the PC. The File menu's card items with no card:
// a "No card open" dialog whose Open card… opens the card and carries on.
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

[Collection("CardBackup (static RootOverrideForTests)")]
public class MakeOnlineNoCardUiTests
{
    static byte[] Ip(string product, string area) =>
        SystemIdReader.Make(new Dictionary<string, string> { ["product"] = product, ["area"] = area, ["title"] = "T", ["device"] = "CD-1/1" });

    static void MakeCard(string root)
    {
        Directory.CreateDirectory(Path.Combine(root, "aether"));
        File.WriteAllBytes(Path.Combine(root, "aether", "GAMES.DB"), GamesDb.Write([], [], new Dictionary<string, string>(), 20261203));
        Directory.CreateDirectory(Path.Combine(root, "Daytona USA"));
        File.WriteAllBytes(Path.Combine(root, "Daytona USA", "Daytona.iso"), [.. Ip("MK-81200", "U"), .. new byte[2048 * 20]]);
    }

    /// <summary>The user's Saturn Bomberman (USA) image (Track 01 the patch's source, Track 02 audio), the patched Track
    /// 01, and a games list whose only makeable game is it, its patch served by a fake feed.</summary>
    sealed record Fixture(string Cue, string Image, byte[] Raw, byte[] Target, byte[] Audio, Core.Online.OnlineGames List,
                          VibeMenuCardManager.Tests.Update.FakeHttp Http);

    static Fixture Bomberman(string pc)
    {
        var raw = new byte[2352 * 40];
        for (int s = 0; s < 40; s++) Mode1Sector.Build(s, new byte[2048].Select((_, i) => (byte)(i + s)).ToArray(), raw.AsSpan(s * 2352, 2352));
        Ip("MK-81070", "U").CopyTo(raw, 16);
        var audio = TempCard.DataBytes(5, 2352 * 160);
        string dir = Path.Combine(pc, "Saturn Bomberman (USA) (1S)");
        Directory.CreateDirectory(dir);
        File.WriteAllBytes(Path.Combine(dir, "SB.bin"), [.. raw, .. audio]);
        string cue = Path.Combine(dir, "SB.cue");
        File.WriteAllText(cue, "FILE \"SB.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:00:40\r\n    INDEX 01 00:02:40\r\n");
        var target = (byte[])raw.Clone();
        for (int i = 2352 * 2 + 16; i < 2352 * 2 + 300; i++) target[i] ^= 0x41;
        var patchBytes = VibeMenuCardManager.Tests.Online.BpsWriter.Simple(raw, target);
        string url = Core.Online.OnlineGames.Base + "patches/saturn-bomberman.bps";
        var patch = new Core.Online.OnlinePatch(url, Core.Online.Bps.Crc(patchBytes.AsSpan(0, patchBytes.Length - 4)), Core.Online.Bps.Crc(raw), raw.Length,
                                                Core.Online.Bps.Crc(target), target.Length, "Saturn Bomberman (USA) (Track 01).bin");
        var games = Core.Online.OnlineGames.Bundled.Games.Select(g => g.Title == "SATURN BOMBERMAN"
            ? g with { Patches = [patch], Base = [g.Base[0] with { Track01Size = raw.Length, Track01Crc = Core.Online.Bps.Crc(raw) }] } : g with { Patches = [] }).ToList();
        var http = new VibeMenuCardManager.Tests.Update.FakeHttp(r => r.RequestUri!.ToString() == url
            ? new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.OK) { Content = new System.Net.Http.ByteArrayContent(patchBytes) }
            : new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.NotFound));
        return new(cue, Path.Combine(dir, "SB.bin"), raw, target, audio, new Core.Online.OnlineGames { Games = games, Origin = "test" }, http);
    }

    static MainWindow Window(string card, string work, Fixture f)
    {
        var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
        w.AllowFixedVolumeForTests(VolumeResolver.Resolve(card).Id!);
        w.SetOnlineListForTests(f.List);
        w.OnlineWorkDirForTests = work;
        w.UpdateHttpForTests = f.Http;
        return w;
    }

    const string Folder = "Saturn Bomberman (USA)";

    [Fact]
    public async Task With_no_card_the_window_opens_with_the_banner_and_Open_card_carries_on_to_Make_disc()
    {
        using var card = new TempCard();
        using var notCard = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        using var backups = new TempCard();
        MakeCard(card.Dir);
        var f = Bomberman(pc.Dir);
        CardBackup.RootOverrideForTests = backups.Dir;
        try
        {
            var (shown, before, notAether, after, staged) = await HeadlessApp.Run(async () =>
            {
                var w = Window(card.Dir, work.Dir, f);
                w.Show();
                Assert.Null(w.Load);
                bool shown = false;
                (bool Banner, string Text, bool Open, bool Make, bool Save, bool SavePrimary) before = default;
                (bool Banner, string Text) notAether = default;
                (bool Banner, bool Matched, bool Make, bool Save, bool SavePrimary) after = default;
                var picks = new Queue<string?>([null, notCard.Dir, card.Dir]);
                w.CardFolderPrompt = _ => Task.FromResult(picks.Dequeue());
                w.MakeOnlinePrompt = async (_, m) =>
                {
                    shown = true;
                    m.SelectGame("SATURN BOMBERMAN");
                    await m.CheckImage(f.Cue);
                    Assert.NotNull(m.Matched);
                    before = (m.NoCardBanner.IsVisible, m.NoCardText.Text ?? "", m.OpenCardButton.IsVisible, m.MakeButton.IsVisible,
                              m.SaveFolderButton.IsVisible, m.SaveFolderButton.Classes.Contains("primary"));
                    await m.OpenCard();                                                  // the picker cancelled: no change
                    Assert.True(m.NoCardBanner.IsVisible);
                    Assert.Equal(MakeOnlineWindow.NoCardMessage, m.NoCardText.Text);
                    await m.OpenCard();                                                  // a folder that is not an Aether card
                    notAether = (m.NoCardBanner.IsVisible, m.NoCardText.Text ?? "");
                    await m.OpenCard();                                                  // the card: the window carries on
                    after = (m.NoCardBanner.IsVisible, m.Matched != null, m.MakeButton.IsVisible && m.MakeButton.IsEnabled,
                             m.SaveFolderButton.IsVisible, m.SaveFolderButton.Classes.Contains("primary"));
                    await m.Make();
                    Assert.True(m.Done);
                };
                await w.MakeOnlineDiscs();
                return (shown, before, notAether, after, w.Load!.PendingOnlineDiscs.Count);
            });
            Assert.True(shown);                                                          // the window, not just a status line
            Assert.True(before.Banner);
            Assert.Equal("No card open. Open your Aether card to add discs to it", before.Text);
            Assert.True(before.Open);
            Assert.False(before.Make);                                                   // nothing to stage onto
            Assert.True(before.Save && before.SavePrimary);                              // Save to a folder is the way on
            Assert.True(notAether.Banner);
            Assert.Contains("no /aether/GAMES.DB", notAether.Text);
            Assert.False(after.Banner);
            Assert.True(after.Matched);                                                  // the checked image stayed
            Assert.True(after.Make);
            Assert.True(after.Save && !after.SavePrimary);                               // still there, secondary now
            Assert.Equal(1, staged);
            Assert.False(Directory.Exists(Path.Combine(card.Dir, "AetherOnlineGames")));   // staged, written at Save changes
        }
        finally { CardBackup.RootOverrideForTests = null; }
    }

    [Fact]
    public async Task Save_to_a_folder_makes_the_disc_on_the_PC_and_refuses_a_card()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var outDir = new TempCard();
        using var work = new TempCard();
        using var backups = new TempCard();
        MakeCard(card.Dir);
        var f = Bomberman(pc.Dir);
        byte[] imageBefore = File.ReadAllBytes(f.Image);
        CardBackup.RootOverrideForTests = backups.Dir;
        try
        {
            var (refused, title, text, again, status) = await HeadlessApp.Run(async () =>
            {
                var w = Window(card.Dir, work.Dir, f);
                w.Show();
                string refused = "", title = "", text = "", again = "";
                w.MakeOnlinePrompt = async (_, m) =>
                {
                    m.SelectGame("SATURN BOMBERMAN");
                    await m.CheckImage(f.Cue);
                    await m.SaveToFolder(card.Dir);                                      // a card: refused, open it instead
                    refused = m.Result.Text ?? "";
                    Assert.False(m.Done);
                    Assert.True(m.SaveFolderButton.IsVisible);
                    Directory.CreateDirectory(Path.Combine(outDir.Dir, "AetherOnlineGames"));
                    await m.SaveToFolder(Path.Combine(outDir.Dir, "AetherOnlineGames"));    // its parent is meant
                    title = m.ResultTitle.Text ?? "";
                    text = m.Result.Text ?? "";
                    Assert.True(m.Done);
                    Assert.False(m.SaveFolderButton.IsVisible);
                    Assert.True(m.NoCardBanner.IsVisible);                               // still no card
                };
                await w.MakeOnlineDiscs();
                Assert.Null(w.Load);                                                     // nothing staged, no card touched
                // made again into the same folder: refused, nothing written over
                var found = Core.Online.OnlinePatcher.Check(f.List.Games.Single(g => g.Patches.Count > 0), f.Cue).Found!;
                again = (await w.SaveOnlineDiscToFolder(found, outDir.Dir)).Message;
                return (refused, title, text, again, w.Status.Text ?? "");
            });
            Assert.Contains("looks like a card", refused);
            Assert.Contains("Open card", refused);
            Assert.False(Directory.Exists(Path.Combine(card.Dir, "AetherOnlineGames")));
            Assert.Equal("Saturn Bomberman is saved on this PC", title);
            string made = Path.Combine(outDir.Dir, "AetherOnlineGames", Folder);
            Assert.Contains(made, text);
            Assert.Contains("Copy the AetherOnlineGames folder to the root of your Aether card", text);
            Assert.Equal(f.Target, File.ReadAllBytes(Path.Combine(made, "Saturn Bomberman (USA) (Track 01).bin")));
            Assert.Equal(f.Audio, File.ReadAllBytes(Path.Combine(made, "Saturn Bomberman (USA) (Track 02).bin")));
            Assert.True(File.Exists(Path.Combine(made, Folder + ".cue")));
            Assert.False(Directory.Exists(Path.Combine(outDir.Dir, "AetherOnlineGames", "AetherOnlineGames")));
            Assert.Equal(imageBefore, File.ReadAllBytes(f.Image));                       // the user's image: only read
            Assert.Contains("is already there", again);
            Assert.StartsWith("Saved Saturn Bomberman", status);
        }
        finally { CardBackup.RootOverrideForTests = null; }
    }

    [Fact]
    public async Task A_File_menu_card_item_with_no_card_asks_to_open_one_and_carries_on()
    {
        using var card = new TempCard();
        using var backups = new TempCard();
        MakeCard(card.Dir);
        CardBackup.RootOverrideForTests = backups.Dir;
        try
        {
            var (asked, settingsShown, cancelledShown, loaded) = await HeadlessApp.Run(async () =>
            {
                var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [] };
                w.Show();
                var asked = new List<string>();
                bool open = false;
                w.NoCardPrompt = (_, text) => { asked.Add(text); return Task.FromResult(open); };
                w.CardFolderPrompt = _ => Task.FromResult<string?>(card.Dir);
                int shown = 0;
                w.SettingsPrompt = (_, s) => { shown++; return Task.FromResult<MenuSettings?>(null); };
                await w.EditMenuSettings();                                              // Cancel: nothing opens
                int cancelled = shown;
                bool loadedAfterCancel = w.Load != null;
                open = true;
                await w.EditMenuSettings();                                              // Open card…, then the settings
                Assert.False(loadedAfterCancel);
                return (asked, shown, cancelled, w.Load is { Problem: null });
            });
            Assert.Equal(["No card open. Open your Aether card to change its menu settings.",
                          "No card open. Open your Aether card to change its menu settings."], asked);
            Assert.Equal(0, cancelledShown);
            Assert.Equal(1, settingsShown);
            Assert.True(loaded);
        }
        finally { CardBackup.RootOverrideForTests = null; }
    }

    [Fact]
    public async Task An_online_disc_copied_in_by_hand_is_marked_for_the_next_save_which_lists_it_and_adds_the_logo()
    {
        using var card = new TempCard();
        using var backups = new TempCard();
        MakeCard(card.Dir);
        string online = Path.Combine(card.Dir, "AetherOnlineGames");
        VibeMenuCardManager.Tests.Card.OnlineDiscFixture.Make(Path.Combine(online, "Hand Copied"), "Hand", 0x55AA0042, "SATURN BOMBERMAN");
        var before = Directory.GetFiles(card.Dir, "*", SearchOption.AllDirectories).Order().ToList();
        CardBackup.RootOverrideForTests = backups.Dir;
        try
        {
            var (status, unsaved, changes, after, reopened, reStatus) = await HeadlessApp.Run(async () =>
            {
                var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
                w.AllowFixedVolumeForTests(VolumeResolver.Resolve(card.Dir).Id!);
                w.Show();
                w.OpenCard(card.Dir);
                string status = w.Status.Text ?? "";
                string unsaved = w.UnsavedText.Text ?? "";
                var changes = CardEditSession.Describe(w.Load!);
                var after = Directory.GetFiles(card.Dir, "*", SearchOption.AllDirectories).Order().ToList();   // nothing written on open
                await w.SaveChanges();
                w.OpenCard(card.Dir);
                return (status, unsaved, changes, after, CardEditSession.HasChanges(w.Load!), w.Status.Text ?? "");
            });
            Assert.Equal("1 online disc copied in by hand will be added to the menu when you save.", status);
            Assert.StartsWith("1 unsaved change", unsaved);
            Assert.Contains(changes, c => c.Contains("AetherOnlineGames/Hand Copied/"));
            Assert.Equal(before, after);
            string idx = File.ReadAllText(Path.Combine(card.Dir, "aether", "ONLINE.IDX"));
            Assert.Contains("55AA0042 ", idx);
            Assert.Contains("AetherOnlineGames/Hand Copied/", idx);
            Assert.True(File.Exists(Path.Combine(online, "FOLDER.PNG")));
            Assert.False(reopened);                                                      // saved: nothing left to add
            Assert.StartsWith("Opened ", reStatus);
        }
        finally { CardBackup.RootOverrideForTests = null; }
    }

    [Fact]
    public void A_listed_disc_with_its_logo_is_not_marked_and_a_missing_logo_alone_is()
    {
        using var card = new TempCard();
        MakeCard(card.Dir);
        string online = Path.Combine(card.Dir, "AetherOnlineGames");
        VibeMenuCardManager.Tests.Card.OnlineDiscFixture.Make(Path.Combine(online, "Listed"), "L", 0x55AA0043, "SATURN BOMBERMAN");
        OnlineIndex.Write(card.Dir);
        var load = CardEditSession.Load(card.Dir, 20261203);
        Assert.Empty(load.UnlistedOnlineDiscs);
        Assert.True(load.OnlineArtMissing);
        Assert.Equal("The AetherOnlineGames folder's logo will be added when you save.", MainWindow.HandCopiedOnlineLine(load));
        File.WriteAllBytes(Path.Combine(online, "folder.jpg"), [1, 2, 3]);                 // the user's own art, any case
        load = CardEditSession.Load(card.Dir, 20261203);
        Assert.False(load.OnlineArtMissing);
        Assert.False(CardEditSession.HasChanges(load));
        Assert.Null(MainWindow.HandCopiedOnlineLine(load));
    }
}
