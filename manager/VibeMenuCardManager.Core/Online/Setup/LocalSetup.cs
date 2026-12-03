// Aether Card Manager, GPL-3.0-or-later.
// "Set up Aether Online" on this computer: online/service's own installer for the OS (install.ps1 on Windows, install.sh
// on Linux and a Mac), copied out of the app to a temporary folder and run as it is: -DryRun / --dry-run for the
// Preview, then for real. On Linux the installer needs sudo, which reads the password from stdin. Status and the log are
// read from the install folder (%LOCALAPPDATA%\aether-sbhelper, ~/aether-sbhelper).
using System.Diagnostics;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online.Setup;

public enum LocalOs { Windows, Linux, Mac }

public interface ILocalRunner
{
    Task<CommandResult> RunAsync(string file, IReadOnlyList<string> args, byte[]? stdin = null, CancellationToken ct = default);
}

/// <summary>Runs a process, its output read to the end (stdin written and closed first).</summary>
public sealed class ProcessRunner : ILocalRunner
{
    public async Task<CommandResult> RunAsync(string file, IReadOnlyList<string> args, byte[]? stdin = null, CancellationToken ct = default)
    {
        var psi = new ProcessStartInfo(file) { RedirectStandardOutput = true, RedirectStandardError = true, RedirectStandardInput = true, UseShellExecute = false, CreateNoWindow = true };
        foreach (var a in args) psi.ArgumentList.Add(a);
        try
        {
            using var p = Process.Start(psi) ?? throw new InvalidOperationException("did not start");
            if (stdin != null) await p.StandardInput.BaseStream.WriteAsync(stdin, ct);
            p.StandardInput.Close();
            var o = p.StandardOutput.ReadToEndAsync(ct);
            var e = p.StandardError.ReadToEndAsync(ct);
            await p.WaitForExitAsync(ct);
            return new CommandResult(p.ExitCode, await o, await e);
        }
        catch (System.ComponentModel.Win32Exception x)
        {
            return new CommandResult(127, "", $"{file}: {x.Message}");
        }
    }
}

public sealed class LocalSetup : ISetupTarget
{
    readonly ILocalRunner _run;
    readonly LocalOs _os;
    readonly SetupKit _kit;
    readonly string _installDir;
    readonly string? _netlinkDir;
    readonly Func<string, CancellationToken, Task<bool>> _probe;
    readonly Func<string?> _lan;
    readonly Func<TimeSpan, CancellationToken, Task> _delay;
    Secret? _password;
    string? _kitDir;

    public LocalSetup(ILocalRunner run, LocalOs os, string installDir, string? netlinkDir = null, Secret? sudoPassword = null,
                      SetupKit? kit = null, Func<string, CancellationToken, Task<bool>>? probePage = null, Func<string?>? lanAddress = null,
                      Func<TimeSpan, CancellationToken, Task>? delay = null)
    {
        _run = run; _os = os; _installDir = installDir; _netlinkDir = string.IsNullOrWhiteSpace(netlinkDir) ? null : netlinkDir;
        _password = sudoPassword; _kit = kit ?? new SetupKit();
        _probe = probePage ?? ((_, _) => Task.FromResult(false));
        _lan = lanAddress ?? (() => null);
        _delay = delay ?? Task.Delay;
    }

    public static LocalOs ThisOs => OperatingSystem.IsWindows() ? LocalOs.Windows : OperatingSystem.IsMacOS() ? LocalOs.Mac : LocalOs.Linux;

    public static string DefaultInstallDir(LocalOs os) => os == LocalOs.Windows
        ? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "aether-sbhelper")
        : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "aether-sbhelper");

    public string Name => _os switch { LocalOs.Windows => "this Windows PC", LocalOs.Mac => "this Mac", _ => "this Linux PC" };
    public bool NeedsSudo => _os == LocalOs.Linux;
    public string? PageUrl { get; private set; }

    string KitDir()
    {
        if (_kitDir != null) return _kitDir;
        _kitDir = Path.Combine(Path.GetTempPath(), "aether-kit-" + Guid.NewGuid().ToString("N")[..8]);
        _kit.WritePc(_kitDir);
        return _kitDir;
    }

    (string File, List<string> Args, bool Sudo) Command(string script, bool dry)
    {
        string kit = KitDir();
        if (_os == LocalOs.Windows)
        {
            var a = new List<string> { "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", Path.Combine(kit, script + ".ps1") };
            if (script == "install" && _netlinkDir != null) a.AddRange(["-NetlinkDir", _netlinkDir]);
            if (dry) a.Add("-DryRun");
            return ("powershell", a, false);
        }
        var b = new List<string> { Path.Combine(kit, script + ".sh") };
        if (script == "install" && _netlinkDir != null) b.AddRange(["--netlink-dir", _netlinkDir]);
        if (dry) b.Add("--dry-run");
        bool sudo = _os == LocalOs.Linux && !dry;
        return sudo ? ("sudo", ["-S", "-p", "", "bash", .. b], true) : ("bash", b, false);
    }

    async Task<CommandResult> Run(string script, bool dry, CancellationToken ct)
    {
        var (file, args, sudo) = Command(script, dry);
        if (!sudo) return await _run.RunAsync(file, args, null, ct);
        var line = _password?.Line() ?? [(byte)'\n'];
        try { return await _run.RunAsync(file, args, line, ct); }
        finally { Array.Clear(line); }
    }

    public async Task<SetupPlan> PreviewAsync(CancellationToken ct = default)
    {
        var r = await Run("install", dry: true, ct);
        var plan = SetupPlan.Explain(r.Output, r.Error);
        if (!r.Ok && plan.Refused == null) plan.Refused = "The installer's preview stopped: " + Last(r.Error, r.Output);
        return plan;
    }

    static string Last(params string[] texts) =>
        texts.Select(t => t.Trim()).FirstOrDefault(t => t.Length > 0)?.Split('\n').Last().Trim() ?? "no output";

    public async Task<bool> InstallAsync(IProgress<SetupStep> progress, CancellationToken ct = default)
    {
        var steps = new List<(string Id, string Title)> { ("install", "Run the installer"), ("helper", "The helper is running") };
        if (_netlinkDir != null) steps.Add(("routes", "Dial code 7926 is in place"));
        foreach (var (id, title) in steps) progress.Report(new SetupStep(id, title, StepState.Waiting));
        string T(string id) => steps.First(s => s.Id == id).Title;

        progress.Report(new SetupStep("install", T("install"), StepState.Running));
        var r = await Run("install", dry: false, ct);
        if (!r.Ok)
        {
            progress.Report(new SetupStep("install", T("install"), StepState.Failed, Last(r.Error, r.Output)));
            return false;
        }
        progress.Report(new SetupStep("install", T("install"), StepState.Done, _installDir));

        progress.Report(new SetupStep("helper", T("helper"), StepState.Running));
        SetupStatus st = await StatusAsync(ct);
        for (int i = 0; i < 15 && !st.Running; i++)
        {
            await _delay(TimeSpan.FromSeconds(1), ct);
            st = await StatusAsync(ct);
        }
        if (!st.Running)
        {
            progress.Report(new SetupStep("helper", T("helper"), StepState.Failed, "it did not say it was up within 15 s: see View recent log"));
            return false;
        }
        progress.Report(new SetupStep("helper", T("helper"), StepState.Done));
        if (_netlinkDir != null)
        {
            bool ok = RouteInPlace();
            progress.Report(new SetupStep("routes", T("routes"), ok ? StepState.Done : StepState.Failed, ok ? "" : "netlink_config.ini has no [server:7926]"));
            if (!ok) return false;
        }
        return true;
    }

    bool RouteInPlace()
    {
        if (_netlinkDir == null) return false;
        string ini = Path.Combine(_netlinkDir, "netlink_config.ini");
        return File.Exists(ini) && File.ReadAllText(ini).Contains("[server:7926]", StringComparison.Ordinal);
    }

    static JsonElement Json(string path)
    {
        try { return File.Exists(path) ? JsonDocument.Parse(File.ReadAllText(path)).RootElement.Clone() : default; }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException) { return default; }
    }

    static bool Alive(JsonElement st)
    {
        if (st.ValueKind != JsonValueKind.Object || !st.TryGetProperty("pid", out var p) || !p.TryGetInt32(out int pid)) return false;
        try { using var proc = Process.GetProcessById(pid); return !proc.HasExited; }
        catch (Exception e) when (e is ArgumentException or InvalidOperationException) { return false; }
    }

    public Task<SetupStatus> StatusAsync(CancellationToken ct = default)
    {
        if (!Directory.Exists(_installDir))
            return Task.FromResult(new SetupStatus { Installed = false, Error = "Aether Online is not installed on " + Name + "." });
        var helper = Json(Path.Combine(_installDir, "sbhelper_status.json"));
        var service = Json(Path.Combine(_installDir, "aether_service_status.json"));
        string sb = Path.Combine(_installDir, "sbhelper.py");
        var m = File.Exists(sb) ? System.Text.RegularExpressions.Regex.Match(File.ReadAllText(sb), @"(?m)^VERSION = (\d+)") : null;
        var obj = new Dictionary<string, object?>
        {
            ["helper_version"] = m is { Success: true } ? int.Parse(m.Groups[1].Value) : null,
            ["helper"] = helper.ValueKind == JsonValueKind.Object ? helper : null,
            ["service"] = service.ValueKind == JsonValueKind.Object ? service : null,
            ["routes"] = _netlinkDir != null ? new Dictionary<string, object> { ["ok"] = RouteInPlace() } : null,
        };
        var st = SetupStatus.Parse(JsonSerializer.Serialize(obj), Alive(helper), false, _lan());
        if (st.PageUrl != null) PageUrl = st.PageUrl;
        return Task.FromResult(st);
    }

    public async Task<List<SetupCheck>> TestAsync(CancellationToken ct = default)
    {
        var st = await StatusAsync(ct);
        var list = new List<SetupCheck> { new("Helper running", st.Running, st.Running ? "the helper says it is up" : "the helper is not running") };
        list.Add(_netlinkDir == null
            ? new("Dial code 7926 in place", false, "no NetLink tunnel folder was given")
            : new("Dial code 7926 in place", RouteInPlace(), RouteInPlace() ? "netlink_config.ini routes 7926 to the helper" : "netlink_config.ini has no [server:7926]"));
        if (PageUrl == null) list.Add(new("Companion page answering", false, "its address is not known (no home-network address)"));
        else
        {
            bool up = await _probe(PageUrl, ct);
            list.Add(new("Companion page answering", up, up ? PageUrl : PageUrl + " did not answer"));
        }
        return list;
    }

    public async Task<(bool Ok, string Text)> UninstallAsync(CancellationToken ct = default)
    {
        var r = await Run("uninstall", dry: false, ct);
        return (r.Ok, (r.Output + "\n" + r.Error).Trim());
    }

    public Task<string> LogAsync(CancellationToken ct = default)
    {
        string log = Path.Combine(_installDir, "aether_service.log");
        try
        {
            if (!File.Exists(log)) return Task.FromResult("No log yet: " + log);
            using var f = new FileStream(log, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            using var rd = new StreamReader(f);
            var lines = rd.ReadToEnd().Split('\n');
            return Task.FromResult(string.Join('\n', lines.TakeLast(51)).Trim());
        }
        catch (IOException e) { return Task.FromResult(e.Message); }
    }

    public void Dispose()
    {
        _password?.Dispose();
        _password = null;
        if (_kitDir != null) try { Directory.Delete(_kitDir, true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
    }
}
