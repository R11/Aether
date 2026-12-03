// Aether Card Manager, GPL-3.0-or-later.
// The installers' dry runs in plain words (every line of the real output known, so a script change can not hide a
// step), the embedded kit (the repository's files, byte for byte), and "This computer" through online/service's own
// installer with a fake process runner.
using System.Text;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class SetupPlanTests
{
    [Fact]
    public void A_fresh_DreamPi_in_plain_words()
    {
        var p = SetupPlan.Explain(new FakePi().DryRunFresh);
        Assert.Empty(p.Unknown);
        Assert.Null(p.Refused);
        Assert.False(p.Shared);
        Assert.Equal(
        [
            "Add dial code 7926 to DreamPi's settings (netlink_config.ini), pointing at the helper on 127.0.0.1:20011. A dated backup of the file is kept first; nothing else in it changes.",
            "Run the Aether Online helper as a service (aether-sbhelper), answering dial code 7926. It starts at boot and keeps itself up to date, never during a call or a game.",
            "Copy Aether's files to ~/aether-sbhelper.",
            "Serve the companion page at http://192.168.50.96:7969/ (on your home network only).",
            "Add a guard that puts the dial codes back at boot and whenever netlink.py rewrites its settings file.",
            "Check the dial codes every 15 minutes; DreamPi is restarted only if one had to be put back and no call is up.",
            "Restart DreamPi once so it reads the new dial codes, only if no call is up.",
        ], p.Steps);
    }

    [Fact]
    public void Shared_again_and_refused()
    {
        var shared = SetupPlan.Explain(FakePi.DryRunShared);
        Assert.Empty(shared.Unknown);
        Assert.True(shared.Shared);
        Assert.Null(shared.PageUrl);
        Assert.Contains("Point Aether's earlier dial code 199469 at the same helper (it used port 20069), for discs made with it.", shared.Steps);

        var again = SetupPlan.Explain(FakePi.DryRunAgain);
        Assert.Empty(again.Unknown);
        Assert.True(again.RoutesInPlace);
        Assert.DoesNotContain(again.Steps, s => s.StartsWith("Restart DreamPi", StringComparison.Ordinal));

        var refused = SetupPlan.Explain(FakePi.RefuseOut, FakePi.RefuseErr);
        Assert.NotNull(refused.Refused);
        Assert.Contains("far.example.net:20011", refused.Refused);
        Assert.Contains("goes to another host", refused.Raw);
        Assert.NotNull(SetupPlan.Explain("", FakePi.RefuseErr).Refused);      // the message alone is enough
    }

    [Fact]
    public void An_unknown_would_line_is_shown_as_it_is_never_dropped()
    {
        var p = SetupPlan.Explain("aether-install: would: frobnicate the flux capacitor\naether-install: some note\n");
        Assert.Equal(["would: frobnicate the flux capacitor"], p.Unknown);
        Assert.Contains("would: frobnicate the flux capacitor", p.Steps);
    }

    [Fact]
    public void The_PC_installers_dry_runs()
    {
        var win = SetupPlan.Explain("""
            aether-install: would copy sbhelper.py and aether_service.py to C:\Users\me\AppData\Local\aether-sbhelper
            aether-install: would add [server:7926] -> 127.0.0.1:20011 to C:\netlink\tunnel\netlink_config.ini (an old [server:199469] of ours repointed)
            aether-install: would: Register-ScheduledTask 'Aether sbhelper' at log-on of me: C:\Python\pythonw.exe -u "x\aether_service.py" run -- --port 20011
            """);
        Assert.Empty(win.Unknown);
        Assert.Equal(3, win.Steps.Count);
        Assert.Contains("Start the helper when you log on to Windows (the scheduled task \"Aether sbhelper\").", win.Steps);
        var linux = SetupPlan.Explain("""
            aether-install: would route 7926 in /home/me/netlink/tunnel/netlink_config.ini:
            aether-install:   helper=ours
            aether-install:   port=20011
            aether-install:   would: add [server:7926] -> 127.0.0.1:20011
            aether-install: would: mkdir -p /home/me/aether-sbhelper
            aether-install: would: install -m 0644 /k/aether_service.py /home/me/aether-sbhelper/aether_service.py
            aether-install: would write /etc/systemd/system/aether-sbhelper.service
            aether-install: would: systemctl daemon-reload
            aether-install: would: systemctl enable --now aether-sbhelper.service
            """);
        Assert.Empty(linux.Unknown);
        Assert.Contains("Add dial code 7926 to /home/me/netlink/tunnel/netlink_config.ini, pointing at the helper (other entries left as they are).", linux.Steps);
    }
}

public class SetupKitTests
{
    [Theory]
    [InlineData("kit/dreampi/install.sh", "online/dreampi/install.sh")]
    [InlineData("kit/dreampi/uninstall.sh", "online/dreampi/uninstall.sh")]
    [InlineData("kit/service/aether_service.py", "online/service/aether_service.py")]
    [InlineData("kit/service/install.ps1", "online/service/install.ps1")]
    [InlineData("kit/service/uninstall.ps1", "online/service/uninstall.ps1")]
    [InlineData("kit/service/install.sh", "online/service/install.sh")]
    [InlineData("kit/service/uninstall.sh", "online/service/uninstall.sh")]
    [InlineData("kit/sbhelper/sbhelper.py", "online/sbhelper/sbhelper.py")]
    public void The_kit_is_the_repositorys_files(string resource, string repo)
    {
        Assert.Equal(File.ReadAllBytes(Repo.P(repo)), SetupKit.Embedded(resource));
    }

    [Fact]
    public void Scripts_lose_CR_and_nothing_else_does()
    {
        var kit = new SetupKit(r => Encoding.ASCII.GetBytes("a\r\nb\r\n\r"));
        Assert.Equal("a\nb\n\r"u8.ToArray(), kit.File("x.sh"));
        Assert.Equal("a\r\nb\r\n\r"u8.ToArray(), kit.File("x.py"));
    }

    [Fact]
    public void The_PC_kit_is_written_whole()
    {
        string dir = Path.Combine(Path.GetTempPath(), "aether-pckit-" + Guid.NewGuid().ToString("N")[..8]);
        try
        {
            new SetupKit().WritePc(dir);
            Assert.Equal(SetupKit.PcFiles.Keys.Order(), Directory.GetFiles(dir).Select(Path.GetFileName).Order()!);
        }
        finally { Directory.Delete(dir, true); }
    }
}

public sealed class LocalSetupTests : IDisposable
{
    readonly string _home = Path.Combine(Path.GetTempPath(), "aether-local-" + Guid.NewGuid().ToString("N")[..8]);

    public void Dispose()
    {
        if (Directory.Exists(_home)) Directory.Delete(_home, true);
    }

    sealed class FakeRunner(Func<string, IReadOnlyList<string>, byte[]?, CommandResult> answer) : ILocalRunner
    {
        public readonly List<(string File, List<string> Args, byte[]? Stdin)> Ran = [];

        public Task<CommandResult> RunAsync(string file, IReadOnlyList<string> args, byte[]? stdin = null, CancellationToken ct = default)
        {
            Ran.Add((file, [.. args], stdin == null ? null : (byte[])stdin.Clone()));
            return Task.FromResult(answer(file, args, stdin));
        }
    }

    sealed class Steps : IProgress<SetupStep>
    {
        public readonly List<SetupStep> All = [];
        public void Report(SetupStep s) => All.Add(s);
    }

    void HelperUp() => File.WriteAllText(Path.Combine(_home, "sbhelper_status.json"), $$"""{"state": "idle", "pid": {{Environment.ProcessId}}, "version": 7}""");

    [Fact]
    public async Task Windows_previews_with_DryRun_then_installs_with_install_ps1()
    {
        string nl = Path.Combine(_home, "tunnel");
        var run = new FakeRunner((_, args, _) =>
        {
            if (!args.Contains("-DryRun")) { Directory.CreateDirectory(_home); HelperUp(); Directory.CreateDirectory(nl); File.WriteAllText(Path.Combine(nl, "netlink_config.ini"), "[server:7926]\n"); }
            return new(0, args.Contains("-DryRun") ? "aether-install: would copy sbhelper.py and aether_service.py to X\n" : "aether-install: done\n", "");
        });
        using var s = new LocalSetup(run, LocalOs.Windows, _home, nl, delay: (_, _) => Task.CompletedTask);
        var plan = await s.PreviewAsync();
        Assert.Equal(["Copy the helper's files to X."], plan.Steps);
        var (file, args, stdin) = run.Ran.Single();
        Assert.Equal("powershell", file);
        Assert.Equal(["-NoProfile", "-ExecutionPolicy", "Bypass", "-File"], args.Take(4));
        Assert.EndsWith("install.ps1", args[4]);
        Assert.True(File.Exists(args[4]));                                    // the kit, written out
        Assert.Equal(["-NetlinkDir", nl, "-DryRun"], args.Skip(5));
        Assert.Null(stdin);
        Assert.False(Directory.Exists(_home));                                // the preview changed nothing
        var steps = new Steps();
        Assert.True(await s.InstallAsync(steps));
        Assert.DoesNotContain("-DryRun", run.Ran[1].Args);
        Assert.All(steps.All.GroupBy(x => x.Id), g => Assert.Equal(StepState.Done, g.Last().State));
        var st = await s.StatusAsync();
        Assert.True(st.Running);
        Assert.True(st.RoutesOk);
    }

    [Fact]
    public async Task Linux_installs_with_sudo_reading_the_password_from_stdin_and_the_dry_run_needs_none()
    {
        var run = new FakeRunner((_, _, _) => new(0, "", ""));
        using var s = new LocalSetup(run, LocalOs.Linux, _home, null, new Secret("pw"), delay: (_, _) => Task.CompletedTask);
        await s.PreviewAsync();
        Assert.Equal("bash", run.Ran[0].File);
        Assert.Equal("--dry-run", run.Ran[0].Args[^1]);
        Assert.Null(run.Ran[0].Stdin);
        Assert.False(await s.InstallAsync(new Steps()));                      // no helper status appears: not up
        Assert.Equal("sudo", run.Ran[1].File);
        Assert.Equal(["-S", "-p", "", "bash"], run.Ran[1].Args.Take(4));
        Assert.Equal("pw\n"u8.ToArray(), run.Ran[1].Stdin);
        Assert.DoesNotContain(run.Ran, r => r.Args.Any(a => a.Contains("pw", StringComparison.Ordinal) && a.Length == 2));
    }

    [Fact]
    public async Task Mac_runs_bash_without_sudo_and_a_failed_installer_says_why()
    {
        var run = new FakeRunner((_, args, _) => args.Contains("--dry-run") ? new(0, "", "") : new(1, "", "needs python3 3.5 or newer\n"));
        using var s = new LocalSetup(run, LocalOs.Mac, _home);
        var steps = new Steps();
        Assert.False(await s.InstallAsync(steps));
        Assert.Equal("bash", run.Ran.Single().File);
        Assert.Equal("needs python3 3.5 or newer", steps.All.Last().Detail);
        Assert.False((await s.StatusAsync()).Installed);
    }
}
