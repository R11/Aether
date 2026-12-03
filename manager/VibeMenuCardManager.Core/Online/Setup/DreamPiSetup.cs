// Aether Card Manager, GPL-3.0-or-later.
// "Set up Aether Online" on a DreamPi: the same sequence that was run by hand, through SSH, with nothing new installed
// by the app itself. Connect (the host key confirmed by the user the first time, remembered per host on this PC; a
// changed key is refused), then Preview: the kit (install.sh, uninstall.sh, aether_service.py, sbhelper.py) copied to
// ~/aether-kit, CR stripped from the scripts, `bash install.sh --dry-run` run and its plan shown in plain words --
// nothing installed and no sudo. Install: `sudo -S bash install.sh` with the password on stdin, then checks (the helper
// running, its file the one this build carries, the dial code in place). Manage: status, Update (install.sh again),
// Uninstall (uninstall.sh), the recent log. The password lives in a Secret for the session and is zeroed on Dispose.
using System.Globalization;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online.Setup;

public enum ConnectKind { Connected, NeedsTrust, KeyChanged, AuthFailed, Unreachable }

public sealed record ConnectOutcome(ConnectKind Kind, string Message, string? Fingerprint = null, string? Known = null);

public enum StepState { Waiting, Running, Done, Failed, Skipped }

public sealed record SetupStep(string Id, string Title, StepState State, string Detail = "");

public sealed record SetupCheck(string Title, bool Ok, string Detail);

public sealed class SetupStatus
{
    public bool Installed { get; init; }
    public bool Running { get; init; }
    public bool Shared { get; init; }
    public int? HelperVersion { get; init; }
    public string? State { get; init; }
    public string? Room { get; init; }
    public bool? RoutesOk { get; init; }
    public DateTimeOffset? RoutesChecked { get; init; }
    public DateTimeOffset? RoutesRestored { get; init; }
    public DateTimeOffset? UpdateChecked { get; init; }
    public string? UpdateResult { get; init; }
    public string Source { get; init; } = "aether";
    public string? PageUrl { get; init; }
    public string? Error { get; init; }

    public string RoutesText => RoutesOk switch
    {
        null => "Not checked yet",
        false => "7926 goes to another server",
        true when RoutesRestored is { } t => "Routes OK, restored at " + Local(t),
        _ => "Routes OK",
    };

    public static string Local(DateTimeOffset t) => t.ToLocalTime().ToString("d MMM yyyy, HH:mm", CultureInfo.InvariantCulture);

    static DateTimeOffset? Time(JsonElement e, string name) =>
        e.ValueKind == JsonValueKind.Object && e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Number
            ? DateTimeOffset.FromUnixTimeMilliseconds((long)(v.GetDouble() * 1000)) : null;

    static string? Str(JsonElement e, string name) =>
        e.ValueKind == JsonValueKind.Object && e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;

    /// <summary>From `aether_service.py status` (JSON) and whether the helper's service is active.</summary>
    public static SetupStatus Parse(string json, bool running, bool shared, string? host)
    {
        try
        {
            using var d = JsonDocument.Parse(json);
            var r = d.RootElement;
            var helper = r.TryGetProperty("helper", out var h) ? h : default;
            var svc = r.TryGetProperty("service", out var s) ? s : default;
            var routes = r.TryGetProperty("routes", out var ro) ? ro : default;
            int? version = r.TryGetProperty("helper_version", out var v) && v.ValueKind == JsonValueKind.Number ? v.GetInt32() : null;
            if (version == null && helper.ValueKind == JsonValueKind.Object && helper.TryGetProperty("version", out var hv) && hv.ValueKind == JsonValueKind.Number)
                version = hv.GetInt32();
            string? page = null;
            if (svc.ValueKind == JsonValueKind.Object && svc.TryGetProperty("args", out var args) && args.ValueKind == JsonValueKind.Array && host != null)
            {
                var a = args.EnumerateArray().Select(x => x.GetString() ?? "").ToList();
                int i = a.IndexOf("--web-port");
                if (i >= 0 && i + 1 < a.Count && int.TryParse(a[i + 1], out int port) && port > 0) page = $"http://{host}:{port}/";
            }
            return new SetupStatus
            {
                Installed = true, Running = running, Shared = shared, HelperVersion = version, State = Str(helper, "state"),
                Room = Str(svc, "room"),
                RoutesOk = routes.ValueKind == JsonValueKind.Object && routes.TryGetProperty("ok", out var ok) ? ok.ValueKind == JsonValueKind.True : null,
                RoutesChecked = Time(routes, "last_check"), RoutesRestored = Time(routes, "last_restore"),
                UpdateChecked = Time(svc, "last_check"), UpdateResult = Str(svc, "result"),
                Source = Str(r, "source") ?? "aether", PageUrl = page,
            };
        }
        catch (JsonException)
        {
            return new SetupStatus { Installed = false, Running = running, Shared = shared, Error = "Aether Online is not installed here." };
        }
    }
}

/// <summary>Preview, Install, Test, Status, Update, Uninstall and the log, for one place the helper runs.</summary>
public interface ISetupTarget : IDisposable
{
    string Name { get; }
    Task<SetupPlan> PreviewAsync(CancellationToken ct = default);
    /// <summary>The installer, its steps reported as they go; false when a step failed (its Detail says why).</summary>
    Task<bool> InstallAsync(IProgress<SetupStep> progress, CancellationToken ct = default);
    Task<List<SetupCheck>> TestAsync(CancellationToken ct = default);
    Task<SetupStatus> StatusAsync(CancellationToken ct = default);
    Task<(bool Ok, string Text)> UninstallAsync(CancellationToken ct = default);
    Task<string> LogAsync(CancellationToken ct = default);
    /// <summary>The companion page's address, once known (the installer's output, else the helper's own arguments).</summary>
    string? PageUrl { get; }
}

public sealed class DreamPiSetup : ISetupTarget
{
    public const string KitDir = "aether-kit";
    const string Kit = "~/" + KitDir;
    const string Sudo = "sudo -S -p '' ";
    /// <summary>The settings file netlink.py reads (install.sh's own rule: /boot's copy first).</summary>
    const string Config = "$( [ -f /boot/netlink_config.ini ] && echo /boot/netlink_config.ini || echo ~/dreampi/netlink_config.ini )";

    readonly ISshConnector _ssh;
    readonly KnownHosts _known;
    readonly SetupKit _kit;
    readonly Func<string, CancellationToken, Task<bool>> _probe;
    ISshSession? _session;
    Secret? _password;
    SshTarget? _target;
    string? _pending;           // the fingerprint the user is asked to confirm
    SetupPlan? _plan;

    public DreamPiSetup(ISshConnector ssh, KnownHosts known, SetupKit? kit = null, Func<string, CancellationToken, Task<bool>>? probePage = null)
    {
        _ssh = ssh; _known = known; _kit = kit ?? new SetupKit();
        _probe = probePage ?? ((_, _) => Task.FromResult(false));
    }

    public string Name => _target?.ToString() ?? "DreamPi";
    public SshTarget? Target => _target;
    public bool Connected => _session != null;
    public string? PageUrl { get; private set; }
    public bool Shared => _plan?.Shared ?? false;
    /// <summary>A host key waits for the user to confirm it (TrustAsync).</summary>
    public bool AwaitingTrust => _pending != null;

    /// <summary>Connects. The first time a host is seen its key is not trusted: NeedsTrust with the fingerprint, and no
    /// password has been sent; TrustAsync remembers it and connects. A host whose key changed is refused.</summary>
    public async Task<ConnectOutcome> ConnectAsync(SshTarget target, Secret password, CancellationToken ct = default)
    {
        CloseSession();
        _password?.Dispose();
        _target = target;
        _password = password;
        return await Open(_known.Get(target), ct);
    }

    public async Task<ConnectOutcome> TrustAsync(CancellationToken ct = default)
    {
        if (_target == null || _pending == null) throw new InvalidOperationException("nothing to trust");
        _known.Remember(_target, _pending);
        return await Open(_pending, ct);
    }

    async Task<ConnectOutcome> Open(string? trusted, CancellationToken ct)
    {
        var t = _target!;
        string? seen = null;
        try
        {
            _session = await _ssh.ConnectAsync(t, _password!, fp => { seen = fp; return trusted != null && fp == trusted; }, ct);
            _pending = null;
            return new ConnectOutcome(ConnectKind.Connected, $"Connected to {t} as {t.User}.", seen);
        }
        catch (SshHostKeyRejectedException e)
        {
            if (trusted == null)
            {
                _pending = e.Fingerprint;
                return new ConnectOutcome(ConnectKind.NeedsTrust,
                    $"This is the first time this PC connects to {t}. Check that the fingerprint below is your DreamPi's, then confirm. It is remembered on this PC.",
                    e.Fingerprint);
            }
            return new ConnectOutcome(ConnectKind.KeyChanged,
                $"{t} answered with a different host key than the one this PC trusted. That can mean the DreamPi was re-imaged, or that something else is answering at that address. Nothing was sent. If you re-imaged it, remove {t.Key} from {_known.Path} and connect again.",
                e.Fingerprint, trusted);
        }
        catch (SshAuthFailedException)
        {
            return new ConnectOutcome(ConnectKind.AuthFailed, $"{t} refused that username or password.");
        }
        catch (SshUnreachableException e)
        {
            return new ConnectOutcome(ConnectKind.Unreachable, $"Could not reach {t}: {e.Message} Check that the DreamPi is on, and the address and SSH port.");
        }
    }

    ISshSession S => _session ?? throw new InvalidOperationException("not connected");

    async Task<CommandResult> Run(string cmd, CancellationToken ct) => await S.RunAsync(cmd, null, ct);

    async Task<CommandResult> RunSudo(string cmd, CancellationToken ct)
    {
        var line = _password!.Line();
        try { return await S.RunAsync(Sudo + cmd, line, ct); }
        finally { Array.Clear(line); }
    }

    static bool SudoRefused(CommandResult r) => !r.Ok &&
        (r.Error.Contains("incorrect password", StringComparison.OrdinalIgnoreCase) || r.Error.Contains("Sorry, try again", StringComparison.Ordinal) ||
         r.Error.Contains("not in the sudoers", StringComparison.Ordinal) || r.Error.Contains("no password was provided", StringComparison.Ordinal));

    /// <summary>The kit into ~/aether-kit (only there), LF line ends.</summary>
    async Task<CommandResult> CopyKit(CancellationToken ct)
    {
        var mk = await Run($"mkdir -p {Kit}", ct);
        if (!mk.Ok) return mk;
        foreach (var (name, data) in _kit.DreamPi()) await S.UploadAsync($"{KitDir}/{name}", data, ct);
        return await Run($"sed -i 's/\\r$//' {Kit}/*.sh", ct);
    }

    public async Task<SetupPlan> PreviewAsync(CancellationToken ct = default)
    {
        var copy = await CopyKit(ct);
        if (!copy.Ok) return new SetupPlan { Refused = "Could not copy the installer to ~/aether-kit: " + First(copy.Error, copy.Output), Raw = copy.Error };
        var r = await Run($"cd {Kit} && AETHER_USER=$(id -un) bash install.sh --dry-run", ct);
        var plan = SetupPlan.Explain(r.Output, r.Error);
        if (!r.Ok && plan.Refused == null) plan.Refused = "The installer's preview stopped: " + First(r.Error, r.Output);
        _plan = plan;
        if (plan.PageUrl != null) PageUrl = plan.PageUrl;
        return plan;
    }

    static string First(params string[] texts) =>
        texts.Select(t => t.Trim()).FirstOrDefault(t => t.Length > 0)?.Split('\n').Last().Trim() ?? "no output";

    public async Task<bool> InstallAsync(IProgress<SetupStep> progress, CancellationToken ct = default) =>
        await RunInstall(progress, "install.sh", ct);

    async Task<bool> RunInstall(IProgress<SetupStep> progress, string script, CancellationToken ct)
    {
        bool shared = Shared;
        var steps = new List<(string Id, string Title)>
        {
            ("copy", "Copy the installer to the DreamPi"),
            ("install", "Run the installer"),
            ("helper", shared ? "R11's helper is running" : "The helper is running"),
            ("file", "The helper is this version"),
            ("routes", "Dial code 7926 is in place"),
            ("watch", "The dial codes are checked every 15 minutes"),
        };
        foreach (var (id, title) in steps) progress.Report(new SetupStep(id, title, StepState.Waiting));
        string T(string id) => steps.First(s => s.Id == id).Title;
        bool Fail(string id, string why) { progress.Report(new SetupStep(id, T(id), StepState.Failed, why)); return false; }
        void Ok(string id, string detail = "") => progress.Report(new SetupStep(id, T(id), StepState.Done, detail));
        void Go(string id) => progress.Report(new SetupStep(id, T(id), StepState.Running));

        Go("copy");
        var c = await CopyKit(ct);
        if (!c.Ok) return Fail("copy", First(c.Error, c.Output));
        Ok("copy", "~/aether-kit");

        Go("install");
        var r = await RunSudo($"bash {Kit}/{script}", ct);
        if (SudoRefused(r)) return Fail("install", "sudo refused the password: nothing was changed.");
        var after = SetupPlan.Explain(r.Output, r.Error);
        if (after.Refused != null) return Fail("install", after.Refused);
        if (!r.Ok) return Fail("install", First(r.Error, r.Output));
        if (after.PageUrl != null) PageUrl = after.PageUrl;
        Ok("install");

        Go("helper");
        var unit = shared ? "sbhelper" : "aether-sbhelper";
        var a = await Run($"systemctl is-active {unit}", ct);
        if (a.Output.Trim() != "active") return Fail("helper", $"{unit} is {First(a.Output, a.Error)}. See View recent log.");
        Ok("helper", unit);

        if (shared) progress.Report(new SetupStep("file", T("file"), StepState.Skipped, "R11's helper is his own"));
        else
        {
            Go("file");
            var m = await Run("md5sum ~/aether-sbhelper/sbhelper.py", ct);
            string want = _kit.HelperMd5();
            if (!m.Output.TrimStart().StartsWith(want, StringComparison.Ordinal))
                return Fail("file", $"~/aether-sbhelper/sbhelper.py is not the helper this Card Manager carries (md5 {First(m.Output, m.Error).Split(' ')[0]}, expected {want}).");
            Ok("file", "md5 " + want[..8]);
        }

        Go("routes");
        var rt = await Run($"python3 ~/aether-sbhelper/aether_service.py ensure-routes {Config} --dry-run", ct);
        var rp = SetupPlan.Explain(rt.Output, rt.Error);
        if (!rt.Ok || !rp.RoutesInPlace) return Fail("routes", rp.Refused ?? First(rt.Output, rt.Error));
        Ok("routes");

        Go("watch");
        var w = await Run("systemctl is-active aether-routes.timer", ct);
        if (w.Output.Trim() != "active") return Fail("watch", "aether-routes.timer is " + First(w.Output, w.Error));
        Ok("watch");
        return true;
    }

    /// <summary>"Test connection": the helper running, the route in place, the companion page answering.</summary>
    public async Task<List<SetupCheck>> TestAsync(CancellationToken ct = default)
    {
        var st = await StatusAsync(ct);
        var list = new List<SetupCheck>
        {
            new("Helper running", st.Running, st.Running ? (st.Shared ? "R11's helper (sbhelper)" : "aether-sbhelper is active") : "the helper's service is not active"),
        };
        var rt = await Run($"python3 ~/aether-sbhelper/aether_service.py ensure-routes {Config} --dry-run", ct);
        var rp = SetupPlan.Explain(rt.Output, rt.Error);
        list.Add(new("Dial code 7926 in place", rt.Ok && rp.RoutesInPlace, rt.Ok && rp.RoutesInPlace ? "netlink_config.ini routes 7926 to the helper" : rp.Refused ?? First(rt.Output, rt.Error)));
        string? page = PageUrl ?? st.PageUrl;
        if (page == null) list.Add(new("Companion page answering", false, "its address is not known yet (run Install or Update)"));
        else
        {
            bool up = await _probe(page, ct);
            list.Add(new("Companion page answering", up, up ? page : page + " did not answer from this PC"));
        }
        return list;
    }

    public async Task<SetupStatus> StatusAsync(CancellationToken ct = default)
    {
        var r = await Run("python3 ~/aether-sbhelper/aether_service.py status 2>/dev/null; echo; " +
                          "echo \"aether=$(systemctl is-active aether-sbhelper)\"; echo \"r11=$(systemctl is-active sbhelper)\"", ct);
        var lines = r.Output.Split('\n').Select(l => l.Trim()).ToList();
        string json = lines.FirstOrDefault(l => l.StartsWith('{')) ?? "";
        bool ours = lines.Contains("aether=active"), theirs = lines.Contains("r11=active");
        var st = SetupStatus.Parse(json, ours || theirs, !ours && theirs, _target?.Host);
        if (st.PageUrl != null) PageUrl ??= st.PageUrl;
        return st;
    }

    /// <summary>Update: the installer this build carries, run again (it updates the helper and changes nothing else).</summary>
    public Task<bool> UpdateAsync(IProgress<SetupStep> progress, CancellationToken ct = default) => RunInstall(progress, "install.sh", ct);

    public async Task<(bool Ok, string Text)> UninstallAsync(CancellationToken ct = default)
    {
        var c = await CopyKit(ct);
        if (!c.Ok) return (false, First(c.Error, c.Output));
        var r = await RunSudo($"bash {Kit}/uninstall.sh", ct);
        if (SudoRefused(r)) return (false, "sudo refused the password: nothing was changed.");
        return (r.Ok, (r.Output + "\n" + r.Error).Trim());
    }

    /// <summary>The helper's last 50 log lines (journalctl; sudo when this user may not read the system journal).</summary>
    public async Task<string> LogAsync(CancellationToken ct = default)
    {
        string unit = Shared ? "sbhelper" : "aether-sbhelper";
        string cmd = $"journalctl -u {unit} -n 50 --no-pager";
        var r = await Run(cmd, ct);
        if (!r.Ok || r.Output.Contains("not seeing messages", StringComparison.Ordinal) || r.Output.Contains("No journal files", StringComparison.Ordinal))
            r = await RunSudo(cmd, ct);
        return (r.Output.Trim().Length > 0 ? r.Output : r.Error).Trim();
    }

    void CloseSession()
    {
        _session?.Dispose();
        _session = null;
    }

    public void Dispose()
    {
        CloseSession();
        _password?.Dispose();
        _password = null;
    }
}
