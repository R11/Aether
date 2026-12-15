// Aether Card Manager, GPL-3.0-or-later.
// A DreamPi as the Aether Online setup sees it over SSH, in memory: a host key, a password, and answers to the commands
// the setup runs (install.sh's real dry-run and install output, captured from online/service/test_service.py's mock
// DreamPi). Every command, upload and stdin is recorded so tests can check what was sent and in which order. No test
// ever touches a real Pi.
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public sealed class FakePi : ISshConnector
{
    public string HostKey = "SHA256:Xq3Yb7mK2pF0vJ9rT4hN1sW8eL6cA5dG0uZ3iO7yQ2E";
    public string Password = "correct horse";
    public bool Down;
    /// <summary>netlink_config.ini already sends 7926 to another host: install.sh refuses (exit 1).</summary>
    public bool Refuses;
    /// <summary>R11's switchboard helper is there: install.sh reuses it.</summary>
    public bool Shared;
    public bool Installed;
    public bool JournalNeedsSudo;
    /// <summary>The helper file the install left on the Pi, when not the one uploaded (a copy that did not land).</summary>
    public byte[]? HelperOnPi;
    public string PagePort = "7926";
    public bool MatchmakerUp = true;
    public int Logins;
    public int HostKeyChecks;
    public readonly List<string> Commands = [];
    public readonly List<(string Command, byte[]? Stdin)> Runs = [];
    public readonly List<(string Path, byte[] Data)> Uploads = [];
    /// <summary>Everything sent, in order: "run: ...", "upload: ...", "stdin: <n bytes>".</summary>
    public readonly List<string> Wire = [];

    public Task<ISshSession> ConnectAsync(SshTarget target, Secret password, Func<string, bool> acceptHostKey, CancellationToken ct = default)
    {
        if (Down) throw new SshUnreachableException("No connection could be made because the target machine actively refused it.");
        HostKeyChecks++;
        if (!acceptHostKey(HostKey)) throw new SshHostKeyRejectedException(HostKey);
        Logins++;
        var pw = password.Copy();
        try
        {
            if (Encoding.UTF8.GetString(pw) != Password) throw new SshAuthFailedException("Permission denied (password).");
        }
        finally { Array.Clear(pw); }
        return Task.FromResult<ISshSession>(new Session(this));
    }

    public static string Md5(byte[] b) => Convert.ToHexStringLower(MD5.HashData(b));

    public byte[]? Uploaded(string name) => Uploads.LastOrDefault(u => u.Path == "aether-kit/" + name).Data;

    // install.sh's own output on test_service.py's mock DreamPi (2026-12-03), its paths as on a DreamPi
    public string DryRunFresh => $"""
        aether-install: routes: helper=ours
        aether-install: routes: port=20011
        aether-install: routes: old=no
        aether-install: routes: would: add [server:7926] -> 127.0.0.1:20011
        aether-install: our helper answers 7926 on 127.0.0.1:20011, lobby room -1
        aether-install: would: mkdir -p /home/pi/aether-sbhelper
        aether-install: would: install -m 0644 /home/pi/aether-kit/aether_service.py /home/pi/aether-sbhelper/aether_service.py
        aether-install: would: install -m 0644 /home/pi/aether-kit/sbhelper.py /home/pi/aether-sbhelper/sbhelper.py
        aether-install: companion page: http://192.168.50.96:{PagePort}/ (home network only; never a public address)
        aether-install: would write /etc/systemd/system/aether-sbhelper.service (--port 20011 --udp-port 20011 --room -1 --web-port {PagePort} --web-host auto)
        aether-install: would write /etc/systemd/system/aether-routes.service and /etc/systemd/system/aether-routes.path (ensure-routes /home/pi/dreampi/netlink_config.ini --backup)
        aether-install: would write /etc/systemd/system/aether-routes.timer and /etc/systemd/system/aether-routes-check.service (the same check every 15 minutes; DreamPi restarted only if a route was put back and no call is up)
        aether-install: would change /home/pi/dreampi/netlink_config.ini as above (backup .bak-aether-<date> first)
        aether-install: would: systemctl daemon-reload
        aether-install: would: systemctl enable aether-routes.service
        aether-install: would: systemctl enable --now aether-routes.path
        aether-install: would: systemctl enable --now aether-routes.timer
        aether-install: would: systemctl enable aether-sbhelper.service
        aether-install: would: systemctl restart aether-sbhelper.service
        aether-install: would restart dreampi.service if no call is up
        aether-install: done. On the Saturn: Aether Online in the library.

        """;

    public const string DryRunShared = """
        aether-install: routes: helper=shared
        aether-install: routes: port=20011
        aether-install: routes: old=yes
        aether-install: routes: would: repoint [server:199469] from port 20069 to 20011
        aether-install: routes: note: [server:7926] (Switchboard helper) -> 127.0.0.1:20011 is the household's helper: reused, left as it is
        aether-install: found Rudger's switchboard helper (/etc/systemd/system/sbhelper.service)
        aether-install: the household's helper on 7926 is already there: it is reused (ours is not run)
        aether-install: would: mkdir -p /home/pi/aether-sbhelper
        aether-install: would: install -m 0644 /home/pi/aether-kit/aether_service.py /home/pi/aether-sbhelper/aether_service.py
        aether-install: companion page: the shared helper's own (ours is not run)
        aether-install: would: systemctl disable --now aether-sbhelper.service
        aether-install: would: rm -f /etc/systemd/system/aether-sbhelper.service
        aether-install: our earlier aether-sbhelper.service is removed: one helper per household
        aether-install: would write /etc/systemd/system/aether-routes.service and /etc/systemd/system/aether-routes.path (ensure-routes /home/pi/dreampi/netlink_config.ini --backup --old)
        aether-install: would write /etc/systemd/system/aether-routes.timer and /etc/systemd/system/aether-routes-check.service (the same check every 15 minutes; DreamPi restarted only if a route was put back and no call is up)
        aether-install: would change /home/pi/dreampi/netlink_config.ini as above (backup .bak-aether-<date> first)
        aether-install: would: systemctl daemon-reload
        aether-install: would: systemctl enable aether-routes.service
        aether-install: would: systemctl enable --now aether-routes.path
        aether-install: would: systemctl enable --now aether-routes.timer
        aether-install: would restart dreampi.service if no call is up
        aether-install: done. On the Saturn: Aether Online in the library.

        """;

    public const string DryRunAgain = """
        aether-install: routes: helper=ours
        aether-install: routes: port=20011
        aether-install: routes: old=no
        aether-install: routes: unchanged: /home/pi/dreampi/netlink_config.ini has our routes
        aether-install: our helper answers 7926 on 127.0.0.1:20011, lobby room -1
        aether-install: would: mkdir -p /home/pi/aether-sbhelper
        aether-install: would: install -m 0644 /home/pi/aether-kit/aether_service.py /home/pi/aether-sbhelper/aether_service.py
        aether-install: would: install -m 0644 /home/pi/aether-kit/sbhelper.py /home/pi/aether-sbhelper/sbhelper.py
        aether-install: companion page: http://192.168.50.96:7926/ (home network only; never a public address)
        aether-install: would write /etc/systemd/system/aether-sbhelper.service (--port 20011 --udp-port 20011 --room -1 --web-port 7926 --web-host auto)
        aether-install: would write /etc/systemd/system/aether-routes.service and /etc/systemd/system/aether-routes.path (ensure-routes /home/pi/dreampi/netlink_config.ini --backup)
        aether-install: would write /etc/systemd/system/aether-routes.timer and /etc/systemd/system/aether-routes-check.service (the same check every 15 minutes; DreamPi restarted only if a route was put back and no call is up)
        aether-install: would: systemctl daemon-reload
        aether-install: would: systemctl enable aether-routes.service
        aether-install: would: systemctl enable --now aether-routes.path
        aether-install: would: systemctl enable --now aether-routes.timer
        aether-install: would: systemctl enable aether-sbhelper.service
        aether-install: would: systemctl restart aether-sbhelper.service
        aether-install: done. On the Saturn: Aether Online in the library.

        """;

    public const string PcDryRun = """
        aether-install: would: mkdir -p /home/me/aether-sbhelper
        aether-install: would: install -m 0644 /home/me/aether-kit/sbhelper.py /home/me/aether-sbhelper/sbhelper.py
        aether-install: would: install -m 0644 /home/me/aether-kit/aether_service.py /home/me/aether-sbhelper/aether_service.py
        aether-install: would route 7926 in /home/me/netlink tunnel/netlink_config.ini:
        aether-install:   helper=ours
        aether-install:   port=20011
        aether-install:   old=no
        aether-install:   would: add [server:7926] -> 127.0.0.1:20011
        aether-install: would write /etc/systemd/system/aether-sbhelper.service
        aether-install: would: systemctl daemon-reload
        aether-install: would: systemctl enable --now aether-sbhelper.service
        aether-install: would: systemctl restart aether-sbhelper.service

        """;

    public const string RefuseOut = """
        aether-install: routes: helper=refuse
        aether-install: routes: port=20011
        aether-install: routes: old=no
        aether-install: routes: note: [server:7926] goes to far.example.net:20011 (Switchboard helper), not a helper on this host: nothing changed

        """;
    public const string RefuseErr = "[server:7926] in /home/pi/dreampi/netlink_config.ini goes to another host: not changing it, nothing installed\n";

    public string InstallOut => $"""
        aether-install: routes: helper=ours
        aether-install: routes: port=20011
        aether-install: routes: old=no
        aether-install: routes: would: add [server:7926] -> 127.0.0.1:20011
        aether-install: our helper answers 7926 on 127.0.0.1:20011, lobby room -1
        aether-install: companion page: http://192.168.50.96:{PagePort}/ (home network only; never a public address)
        aether-install: routes: helper=ours
        aether-install: routes: port=20011
        aether-install: routes: old=no
        aether-install: routes: done: add [server:7926] -> 127.0.0.1:20011
        aether-install: routes: backup: /home/pi/dreampi/netlink_config.ini.bak-aether-20261203-074346
        aether-install: DreamPi restarted (idle) to read the new routes
        aether-install: aether-sbhelper is running on 127.0.0.1:20011
        aether-install: done. On the Saturn: Aether Online in the library.

        """;

    public string StatusJson => Installed
        ? $$"""{"helper": {"pid": 812, "state": "idle", "t": 1796290000.5, "version": 7}, "helper_version": 7, "routes": {"helper": "ours", "last_check": 1796291000.0, "last_restore": 1796289000.0, "ok": true, "restored": ["add [server:7926] -> 127.0.0.1:20011"]}, "service": {"args": ["--host", "127.0.0.1", "--port", "20011", "--udp-port", "20011", "--room", "-1", "--web-port", "{{PagePort}}", "--web-host", "auto"], "last_check": 1796290500.0, "result": "current", "room": "-1", "source": "channel"}, "source": "channel"}"""
        : "";

    CommandResult Answer(string cmd, byte[]? stdin)
    {
        const string sudo = "sudo -S -p '' ";
        if (cmd.StartsWith(sudo, StringComparison.Ordinal))
        {
            if (stdin == null || Encoding.UTF8.GetString(stdin) != Password + "\n")
                return new(1, "", "Sorry, try again.\nsudo: 1 incorrect password attempt\n");
            cmd = cmd[sudo.Length..];
            if (cmd.StartsWith("bash ~/aether-kit/install.sh", StringComparison.Ordinal))
            {
                if (Refuses) return new(1, RefuseOut, RefuseErr);
                Installed = true;
                return new(0, Shared ? DryRunShared.Replace("would: ", "").Replace("would ", "") : InstallOut, "");
            }
            if (cmd == "bash ~/aether-kit/uninstall.sh") { Installed = false; return new(0, "aether-uninstall: removed our [server:...] blocks\naether-uninstall: done\n", ""); }
            if (cmd.StartsWith("journalctl", StringComparison.Ordinal)) return new(0, "Dec 03 07:00:01 dreampi python3[812]: sbhelper version 7 listening on 127.0.0.1:20011\n", "");
            return new(127, "", "unknown sudo command: " + cmd);
        }
        if (cmd == "mkdir -p ~/aether-kit" || cmd.StartsWith("sed -i", StringComparison.Ordinal)) return new(0, "", "");
        // online/service's install.sh, over SSH to a Linux PC or a Mac (a Mac's runs as the user: no sudo)
        if (cmd.StartsWith("cd ~/aether-kit && bash install.sh", StringComparison.Ordinal) && cmd.EndsWith("--dry-run", StringComparison.Ordinal))
            return new(0, PcDryRun, "");
        if (cmd.StartsWith("bash ~/aether-kit/install.sh", StringComparison.Ordinal)) { Installed = true; return new(0, "aether-install: done: the helper listens on 127.0.0.1:20011\n", ""); }
        if (cmd == "bash ~/aether-kit/uninstall.sh") { Installed = false; return new(0, "aether-uninstall: done\n", ""); }
        if (cmd.StartsWith("launchctl list net.aether.sbhelper", StringComparison.Ordinal)) return new(0, Installed ? "active\n" : "inactive\n", "");
        if (cmd.StartsWith("ss -Htln", StringComparison.Ordinal) || cmd.StartsWith("lsof -nP", StringComparison.Ordinal)) return new(0, Installed ? "listening\n" : "none\n", "");
        if (cmd.StartsWith("python3 -c 'import sys, urllib.request", StringComparison.Ordinal))
            return MatchmakerUp ? new(0, "", "") : new(1, "<urlopen error timed out>\n", "");
        if (cmd == "tail -n 50 ~/aether-sbhelper/aether_service.log") return new(0, "2026-12-03 07:00:01 aether helper started\n", "");
        if (cmd == "md5 -r ~/aether-sbhelper/sbhelper.py")
            return (HelperOnPi ?? Uploaded("sbhelper.py")) is { } mac ? new(0, Md5(mac) + " /Users/me/aether-sbhelper/sbhelper.py\n", "") : new(1, "", "md5: No such file\n");
        if (cmd == "cd ~/aether-kit && AETHER_USER=$(id -un) bash install.sh --dry-run")
            return Refuses ? new(1, RefuseOut, RefuseErr) : new(0, Shared ? DryRunShared : Installed ? DryRunAgain : DryRunFresh, "");
        if (cmd.StartsWith("systemctl is-active ", StringComparison.Ordinal))
        {
            string unit = cmd["systemctl is-active ".Length..];
            bool on = Installed && (unit == "aether-routes.timer" || unit == (Shared ? "sbhelper" : "aether-sbhelper"));
            return on ? new(0, "active\n", "") : new(3, "inactive\n", "");
        }
        if (cmd == "md5sum ~/aether-sbhelper/sbhelper.py")
            return (HelperOnPi ?? Uploaded("sbhelper.py")) is { } sb ? new(0, Md5(sb) + "  /home/pi/aether-sbhelper/sbhelper.py\n", "") : new(1, "", "md5sum: No such file or directory\n");
        if (cmd.StartsWith("python3 ~/aether-sbhelper/aether_service.py ensure-routes ", StringComparison.Ordinal))
            return Installed ? new(0, "helper=ours\nport=20011\nold=no\nunchanged: /home/pi/dreampi/netlink_config.ini has our routes\n", "")
                             : new(2, "", "python3: can't open file '/home/pi/aether-sbhelper/aether_service.py'\n");
        if (cmd.StartsWith("python3 ~/aether-sbhelper/aether_service.py status", StringComparison.Ordinal))
            return new(0, StatusJson + "\n\naether=" + (Installed && !Shared ? "active" : "inactive") + "\nr11=" + (Installed && Shared ? "active" : "inactive") + "\n", "");
        if (cmd.StartsWith("journalctl", StringComparison.Ordinal))
            return JournalNeedsSudo ? new(0, "Hint: You are currently not seeing messages from other users and the system.\n-- No entries --\n", "")
                                    : new(0, "Dec 03 07:00:01 dreampi python3[812]: sbhelper version 7\n", "");
        return new(127, "", "fake pi: unknown command: " + cmd);
    }

    sealed class Session(FakePi pi) : ISshSession
    {
        public bool Disposed;

        public Task<CommandResult> RunAsync(string command, byte[]? stdin = null, CancellationToken ct = default)
        {
            pi.Commands.Add(command);
            pi.Runs.Add((command, stdin == null ? null : (byte[])stdin.Clone()));
            pi.Wire.Add("run: " + command);
            if (stdin != null) pi.Wire.Add($"stdin: {stdin.Length} bytes");
            return Task.FromResult(pi.Answer(command, stdin));
        }

        public Task UploadAsync(string path, byte[] data, CancellationToken ct = default)
        {
            pi.Uploads.Add((path, data));
            pi.Wire.Add("upload: " + path);
            return Task.CompletedTask;
        }

        public void Dispose() => Disposed = true;
    }
}
