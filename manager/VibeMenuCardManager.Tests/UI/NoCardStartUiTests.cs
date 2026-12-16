// Aether Card Manager, GPL-3.0-or-later.
// Opening with no SD card in: the card picker offers "Browse…" but picks nothing by itself, so no folder dialog opens
// while the window is still being built (a player's freeze, 2026-12-16: the dialog opened for a window not yet shown and
// the app hung with no window). Choosing "Browse…" opens the dialog, and can be chosen again after a cancel.
using Avalonia.Threading;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

[Collection("CardBackup (static RootOverrideForTests)")]
public class NoCardStartUiTests
{
    [Fact]
    public async Task With_no_card_in_browse_is_offered_but_not_chosen()
    {
        var (index, items) = await HeadlessApp.Run(() =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [] };
            Dispatcher.UIThread.RunJobs();
            var r = (w.DrivePicker.SelectedIndex, w.DrivePicker.ItemCount);
            return Task.FromResult(r);
        });
        Assert.Equal(1, items);                 // "Browse…" is offered
        Assert.Equal(-1, index);                // not chosen for the user, so no folder dialog opens at start-up
    }

    [Fact]
    public async Task Choosing_browse_opens_the_folder_dialog_each_time_even_after_a_cancel()
    {
        int asked = await HeadlessApp.Run(() =>
        {
            int asked = 0;
            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [] };
            w.PickFolderForTests = _ => { asked++; return Task.FromResult<string?>(null); };   // the user cancels
            Dispatcher.UIThread.RunJobs();
            w.DrivePicker.SelectedIndex = 0;
            Dispatcher.UIThread.RunJobs();
            w.DrivePicker.SelectedIndex = 0;
            Dispatcher.UIThread.RunJobs();
            return Task.FromResult(asked);
        });
        Assert.Equal(2, asked);
    }
}
