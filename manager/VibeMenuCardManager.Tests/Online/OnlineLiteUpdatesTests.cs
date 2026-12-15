// Aether Card Manager, GPL-3.0-or-later.
// Aether Online Lite's "Check for updates in a folder": the Lite discs in a folder the user picks (any path, a network share
// too), each matched to a feed game by its match id (else its disc title, as a rebuild can change the id), its Track 01
// md5 against the feed's target: "Update available: <version> - <changes>" as the card's update says it. An update remakes
// the disc from the user's vanilla image in a work folder, checks it, then replaces the old disc's folder (each copy
// checked); on any failure the old disc stays whole.
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Online;

public class OnlineLiteUpdatesTests
{
    const string Name = LiteImage.Name;
    static string T(int n) => $"{Name} (Track {n:00}).bin";

    static OnlineSourceFound Found(LiteImage s) => Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Dir)!));

    /// <summary>The disc made into `folder`, then made "old": a byte of its Track 01 changed past the payload (another md5,
    /// the same match id), and a BOX.TGA of the user's beside it.</summary>
    static async Task<(LiteImage S, string Disc, byte[] Old)> OldDisc(TempCard t, string folder, bool singleBin = false)
    {
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        var made = await OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), Found(s), folder, singleBin);
        string t1 = Path.Combine(made.Folder, singleBin ? Name + ".bin" : T(1));
        var b = File.ReadAllBytes(t1);
        b[2352 * 44 + 100] ^= 1;
        File.WriteAllBytes(t1, b);
        File.WriteAllBytes(Path.Combine(made.Folder, "BOX.TGA"), [9, 9, 9]);
        return (s, made.Folder, b);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task An_old_disc_in_a_folder_shows_its_update_and_updating_replaces_it_checked(bool singleBin)
    {
        using var t = new TempCard();
        string folder = Path.Combine(t.Dir, "Burned");
        var (s, disc, _) = await OldDisc(t, folder, singleBin);
        var d = Assert.Single(OnlineLiteUpdates.Find(s.List, folder));
        Assert.Equal((disc, s.Game.MatchId, singleBin), (d.Folder, d.Game.MatchId, d.SingleBin));
        Assert.Equal($"Update available: {s.Game.Version} - {s.Game.Changes}", d.Update!.Text);
        Assert.Equal(OnlineUpdates.Text(s.Game), d.Update.Text);                                     // the card's own words
        var saved = await OnlineLiteUpdates.UpdateAsync(new HttpClient(s.Serve()), d, Found(s));
        Assert.Equal(disc, saved.Folder);
        var after = SourceImage.Open(saved.Cue)!;
        Assert.Equal(s.Game.TargetMd5, LiteImage.Md5(after.ReadTrack1Bytes()));
        Assert.Equal([9, 9, 9], File.ReadAllBytes(Path.Combine(disc, "BOX.TGA")));                  // the user's own file kept
        Assert.Equal([Name], Directory.GetFileSystemEntries(folder).Select(Path.GetFileName));     // nothing hidden left
        Assert.Null(Assert.Single(OnlineLiteUpdates.Find(s.List, folder)).Update);
    }

    [Fact]
    public async Task A_folder_it_cannot_read_is_skipped_and_the_rest_are_still_checked()
    {
        if (!OperatingSystem.IsWindows()) return;
        using var t = new TempCard();
        string folder = Path.Combine(t.Dir, "ode");
        var (s, disc, _) = await OldDisc(t, folder);
        string locked = Path.Combine(folder, "a locked folder");   // sorts before the disc's folder
        Directory.CreateDirectory(locked);
        var acl = new System.Security.AccessControl.DirectorySecurity();
        acl.AddAccessRule(new System.Security.AccessControl.FileSystemAccessRule(Environment.UserName,
            System.Security.AccessControl.FileSystemRights.ListDirectory, System.Security.AccessControl.AccessControlType.Deny));
        new DirectoryInfo(locked).SetAccessControl(acl);
        try
        {
            Assert.Equal(disc, Assert.Single(OnlineLiteUpdates.Find(s.List, folder)).Folder);
        }
        finally
        {
            new DirectoryInfo(locked).SetAccessControl(new System.Security.AccessControl.DirectorySecurity());
        }
    }

    [Fact]
    public async Task A_current_disc_shows_no_update()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        string folder = Path.Combine(t.Dir, "Burned");
        await OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), Found(s), folder);
        var d = Assert.Single(OnlineLiteUpdates.Find(s.List, folder));
        Assert.Null(d.Update);
        Assert.Equal(s.Game.TargetMd5, d.Md5);
    }

    [Fact]
    public async Task A_disc_rebuilt_with_another_match_id_is_still_found_by_its_title()
    {
        using var t = new TempCard();
        string folder = Path.Combine(t.Dir, "Burned");
        var (s, disc, _) = await OldDisc(t, folder);
        var newer = new OnlineGames { Games = [s.Game with { MatchId = 0x12345678 }], Origin = "test" };
        Assert.Equal(disc, Assert.Single(OnlineLiteUpdates.Find(newer, folder)).Folder);
    }

    [Fact]
    public async Task A_failed_update_leaves_the_old_disc_whole()
    {
        using var t = new TempCard();
        string folder = Path.Combine(t.Dir, "Burned");
        var (s, disc, old) = await OldDisc(t, folder);
        var before = Directory.GetFiles(disc).Order().Select(f => (Path.GetFileName(f), LiteImage.Md5(File.ReadAllBytes(f)))).ToList();
        var d = Assert.Single(OnlineLiteUpdates.Find(s.List, folder));
        int n = 0;
        var e = await Assert.ThrowsAsync<OnlinePatchException>(() => OnlineLiteUpdates.UpdateAsync(new HttpClient(s.Serve()), d, Found(s),
            copyFile: (from, to) => { if (++n == 3) throw new IOException("The network name is no longer available."); File.Copy(from, to); }));
        Assert.Contains("is as it was", e.Message);
        Assert.Equal(before, Directory.GetFiles(disc).Order().Select(f => (Path.GetFileName(f), LiteImage.Md5(File.ReadAllBytes(f)))).ToList());
        Assert.Equal(old, File.ReadAllBytes(Path.Combine(disc, T(1))));
        Assert.Equal([Name], Directory.GetFileSystemEntries(folder).Select(Path.GetFileName));
        // an image that is not the game's: refused before anything is made
        var wrong = Found(s) with { Game = s.Game with { MatchId = 1, Disc = "SBGH", Title = "GUARDIAN HEROES" } };
        await Assert.ThrowsAsync<OnlinePatchException>(() => OnlineLiteUpdates.UpdateAsync(new HttpClient(s.Serve()), d, wrong));
    }
}
