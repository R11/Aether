// Aether Card Manager, GPL-3.0-or-later.
// The Set up Aether Online window, headless, against the fake DreamPi: Where -> the host key confirmed -> the dry run's
// plan shown with nothing installed -> Install ticked -> ready, the page link and Test connection; the refusal, a wrong
// password and a host that is down; Manage (status, the R11 switch off) and Uninstall; the password box emptied as soon
// as it is read.
using Avalonia.Controls;
using VibeMenuCardManager.Core.Online.Setup;
using VibeMenuCardManager.Tests.Online.Setup;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

public class OnlineSetupUiTests
{
    sealed class Rig : IDisposable
    {
        public readonly string Dir = Path.Combine(Path.GetTempPath(), "aether-setupui-" + Guid.NewGuid().ToString("N")[..8]);
        public readonly FakePi Pi = new();
        public readonly List<string> Opened = [];
        public readonly List<string> Asked = [];
        public bool Answer = true;
        public OnlineSetupWindow W = null!;

        public OnlineSetupWindow Make()
        {
            W = new OnlineSetupWindow(
                () => new DreamPiSetup(Pi, new KnownHosts(Path.Combine(Dir, "known-hosts.json")), probePage: (_, _) => Task.FromResult(true)),
                (dir, sudo) => throw new InvalidOperationException("not this computer"),
                (t, _) => { Asked.Add(t); return Task.FromResult(Answer); },
                openUrl: Opened.Add);
            W.Address.Text = "192.168.50.96";
            W.SshPort.Text = "2222";
            W.Password.Text = Pi.Password;
            W.Show();
            return W;
        }

        public void Dispose()
        {
            W?.Close();
            if (Directory.Exists(Dir)) Directory.Delete(Dir, true);
        }
    }

    static List<string> Texts(Panel p) => p.Children.SelectMany(c => c is DockPanel d ? d.Children.OfType<TextBlock>().Select(t => t.Text ?? "") : []).ToList();

    [Fact]
    public async Task The_whole_setup_trust_preview_install_ready_test()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            Assert.Equal(OnlineSetupWindow.Page.Where, w.Current);
            Assert.Equal("pi", w.User.Text);
            await w.Start(manage: false);
            Assert.Equal("", w.Password.Text);                                  // read once, then emptied
            Assert.Equal(OnlineSetupWindow.Page.Preview, w.Current);
            Assert.True(w.TrustCard.IsVisible);
            Assert.Equal(r.Pi.HostKey, w.Fingerprint.Text);
            Assert.Equal(0, r.Pi.Logins);
            Assert.False(w.InstallButton.IsEnabled);
            Assert.False(w.InstallButton.IsVisible);

            await w.Trust();
            Assert.False(w.TrustCard.IsVisible);
            Assert.True(w.PlanList.IsVisible);
            Assert.Contains(Texts(w.PlanList), t => t.StartsWith("Add dial code 7926", StringComparison.Ordinal));
            Assert.Contains("Nothing has been changed yet", w.PreviewNote.Text);
            Assert.True(w.InstallButton.IsEnabled);
            Assert.False(r.Pi.Installed);
            Assert.DoesNotContain(r.Pi.Commands, c => c.Contains("sudo", StringComparison.Ordinal));

            Assert.True(await w.Install());
            Assert.Equal(OnlineSetupWindow.Page.Install, w.Current);
            Assert.True(r.Pi.Installed);
            Assert.Equal(6, Texts(w.StepList).Count(t => t == "✓"));
            Assert.True(w.ReadyCard.IsVisible);
            Assert.True(w.PageLink.IsVisible);
            Assert.Equal("http://192.168.50.96:7969/", (w.PageLink.Content as TextBlock)?.Text);
            w.PageLink.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
            Assert.Equal(["http://192.168.50.96:7969/"], r.Opened);

            await w.Test();
            Assert.Equal(3, w.TestList.Children.Count);
            Assert.Equal(3, Texts(w.TestList).Count(t => t == "✓"));
            return 0;
        });
    }

    [Fact]
    public async Task A_7926_route_elsewhere_shows_why_and_Install_stays_off()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            r.Pi.Refuses = true;
            var w = r.Make();
            await w.Start(manage: false);
            await w.Trust();
            Assert.True(w.ProblemCard.IsVisible);
            Assert.Equal("Nothing will be installed", w.ProblemTitle.Text);
            Assert.Contains("far.example.net", w.ProblemText.Text);
            Assert.False(w.InstallButton.IsEnabled);
            Assert.False(w.InstallButton.IsVisible);
            Assert.False(await w.Install());
            Assert.DoesNotContain(r.Pi.Commands, c => c.Contains("sudo", StringComparison.Ordinal));
            return 0;
        });
    }

    [Fact]
    public async Task Wrong_password_and_host_down_go_back_to_Where_with_the_reason()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            new KnownHosts(Path.Combine(r.Dir, "known-hosts.json")).Remember(new SshTarget("192.168.50.96", 2222, "pi"), r.Pi.HostKey);
            w.Password.Text = "nope";
            await w.Start(manage: false);
            Assert.Equal(OnlineSetupWindow.Page.Where, w.Current);
            Assert.True(w.WhereError.IsVisible);
            Assert.Contains("refused that username or password", w.WhereError.Text);
            Assert.Equal("", w.Password.Text);
            r.Pi.Down = true;
            w.Password.Text = r.Pi.Password;
            await w.Start(manage: false);
            Assert.Contains("Could not reach 192.168.50.96:2222", w.WhereError.Text);
            w.Password.Text = "";
            await w.Start(manage: false);
            Assert.Contains("password", w.WhereError.Text);
            w.SshPort.Text = "99999";
            w.Password.Text = "x";
            await w.Start(manage: false);
            Assert.Contains("SSH port", w.WhereError.Text);
            Assert.Empty(r.Pi.Commands);
            return 0;
        });
    }

    [Fact]
    public async Task Manage_shows_the_status_the_R11_switch_off_and_uninstalls_after_asking()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            r.Pi.Installed = true;
            var w = r.Make();
            await w.Start(manage: true);
            await w.Trust();
            Assert.Equal(OnlineSetupWindow.Page.Manage, w.Current);
            Assert.Equal("Running", w.HelperValue.Text);
            Assert.Equal("7", w.VersionValue.Text);
            Assert.StartsWith("-1", w.RoomValue.Text);
            Assert.StartsWith("Routes OK, restored at ", w.RoutesValue.Text);
            Assert.EndsWith("(up to date)", w.UpdateValue.Text);
            Assert.Equal("Aether (this project)", w.SourceValue.Text);
            Assert.False(w.R11Toggle.IsEnabled);
            Assert.False(w.R11Toggle.IsChecked);

            await w.ShowLog();
            Assert.True(w.LogText.IsVisible);
            Assert.Contains("sbhelper version 7", w.LogText.Text);

            r.Answer = false;
            Assert.False(await w.Uninstall());
            Assert.True(r.Pi.Installed);
            r.Answer = true;
            Assert.True(await w.Uninstall());
            Assert.Equal(["Uninstall Aether Online?", "Uninstall Aether Online?"], r.Asked);
            Assert.False(r.Pi.Installed);
            Assert.Equal("Not installed", w.HelperValue.Text);
            Assert.Contains("was removed", w.ManageNote.Text);
            return 0;
        });
    }

    [Fact]
    public async Task Update_from_Manage_runs_the_installer_again()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            r.Pi.Installed = true;
            var w = r.Make();
            await w.Start(manage: true);
            await w.Trust();
            Assert.True(await w.Update());
            Assert.Equal(OnlineSetupWindow.Page.Install, w.Current);
            Assert.True(w.ReadyCard.IsVisible);
            Assert.Single(r.Pi.Commands, c => c == "sudo -S -p '' bash ~/aether-kit/install.sh");
            Assert.True(r.Pi.Commands.IndexOf("cd ~/aether-kit && AETHER_USER=$(id -un) bash install.sh --dry-run")
                        < r.Pi.Commands.IndexOf("sudo -S -p '' bash ~/aether-kit/install.sh"));
            return 0;
        });
    }

    [Fact]
    public async Task The_menu_opens_it()
    {
        await HeadlessApp.Run(async () =>
        {
            var main = new MainWindow(removableDriveListForTests: () => []);
            OnlineSetupWindow? shown = null;
            main.OnlineSetupPrompt = (_, w) => { shown = w; return Task.CompletedTask; };
            await main.ShowOnlineSetup();
            Assert.NotNull(shown);
            Assert.Equal("Set up Aether Online", shown!.Title);
            main.Close();
            return 0;
        });
    }
}
