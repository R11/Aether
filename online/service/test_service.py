"""online/service/test_service.py -- the helper's service runner and updater, its status file, and the installers.
python -m unittest discover -s online/service"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SB_DIR = os.path.join(os.path.dirname(HERE), "sbhelper")
DREAMPI = os.path.join(os.path.dirname(HERE), "dreampi")
sys.path.insert(0, HERE)
sys.path.insert(0, SB_DIR)
import aether_service as svc  # noqa: E402
import sbhelper as sb  # noqa: E402

OLD = b"# old helper\n"
NEW = b"# new helper\n"
URL = "https://raw.githubusercontent.com/likeagfeld/Aether/main/online/sbhelper/sbhelper.py"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def manifest(data, url=URL, version=8):
    return json.dumps({"version": version, "sha256": sha(data), "url": url}).encode()


class Manifest(unittest.TestCase):
    def test_parse(self):
        m = svc.parse_manifest(manifest(NEW))
        self.assertEqual((m["sha256"], m["url"], m["version"]), (sha(NEW), URL, 8))

    def test_refused(self):
        for bad in (b"not json", b"[]", json.dumps({"sha256": sha(NEW), "url": URL}).encode(),
                    json.dumps({"version": 1, "sha256": "abc", "url": URL}).encode(),
                    json.dumps({"version": 1, "sha256": sha(NEW).upper() + "0", "url": URL}).encode(),
                    json.dumps({"version": 1, "sha256": sha(NEW), "url": "http://example.com/sbhelper.py"}).encode()):
            with self.assertRaises(ValueError, msg=bad):
                svc.parse_manifest(bad)

    def test_release_json_matches_the_helper(self):
        """RELEASE.json is regenerated (python aether_service.py manifest) whenever sbhelper.py changes."""
        with open(os.path.join(SB_DIR, "RELEASE.json"), "rb") as f:
            m = svc.parse_manifest(f.read())
        with open(os.path.join(SB_DIR, "sbhelper.py"), "rb") as f:
            self.assertEqual(m["sha256"], sha(f.read()), "stale RELEASE.json: python online/service/aether_service.py "
                                                         "manifest")
        self.assertEqual(m["version"], sb.VERSION)
        self.assertEqual(m["url"], URL)
        self.assertEqual(svc.MANIFEST_URL,
                         "https://raw.githubusercontent.com/likeagfeld/Aether/main/online/sbhelper/RELEASE.json")


class Child:
    """A helper process stand-in."""
    def __init__(self, cmd, cwd):
        self.cmd, self.cwd, self.code, self.terminated = cmd, cwd, None, False

    def poll(self):
        return self.code

    def terminate(self):
        self.terminated = True
        self.code = -15

    def kill(self):
        self.code = -9

    def wait(self, timeout=None):
        return self.code


class Rig(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.helper = os.path.join(self.dir, "sbhelper.py")
        with open(self.helper, "wb") as f:
            f.write(OLD)
        self.now = 1000.0
        self.web = {svc.MANIFEST_URL: manifest(NEW), URL: NEW}
        self.fetched = []
        self.children = []
        up = svc.Updater(self.dir, svc.MANIFEST_URL, fetch=self.fetch)
        self.r = svc.Runner(self.dir, ["--port", "20069"], up, popen=self.popen, clock=lambda: self.now)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def fetch(self, url):
        self.fetched.append(url)
        if url not in self.web:
            raise OSError("404")
        return self.web[url]

    def popen(self, cmd, cwd):
        c = Child(cmd, cwd)
        self.children.append(c)
        return c

    def status(self, state, t=None):
        with open(os.path.join(self.dir, svc.STATUS_FILE), "w") as f:
            json.dump({"state": state, "version": 7, "pid": 1, "t": self.now if t is None else t}, f)

    def helper_bytes(self):
        with open(self.helper, "rb") as f:
            return f.read()

    def started(self, state="idle"):
        self.r.tick()
        self.assertEqual(len(self.children), 1)
        self.assertIn(self.helper, self.children[0].cmd)
        self.status(state)

    def at_check(self):
        self.now += svc.CHECK_S + 1
        self.r.tick()


class Updates(Rig):
    def test_idle_swaps_and_restarts(self):
        self.started("idle")
        self.at_check()
        self.assertEqual(self.helper_bytes(), NEW)
        with open(self.helper + ".prev", "rb") as f:
            self.assertEqual(f.read(), OLD)
        self.assertTrue(self.children[0].terminated)
        self.assertEqual(len(self.children), 2)
        self.status("idle")                         # the new helper's first step
        self.now += 2
        self.r.tick()
        self.assertEqual(self.helper_bytes(), NEW)
        self.assertEqual(len(self.children), 2)

    def test_sha_mismatch_refused(self):
        self.web[URL] = NEW + b"tampered"
        self.started("idle")
        self.at_check()
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertFalse(os.path.exists(self.helper + ".prev"))
        self.assertFalse(self.children[0].terminated)
        self.assertEqual(len(self.children), 1)

    def test_busy_never_restarts(self):
        for state in ("in call", "in game"):
            self.started(state)
            self.at_check()
            self.assertFalse(self.children[0].terminated, state)
            self.assertEqual(len(self.children), 1)
            self.assertEqual(self.helper_bytes(), OLD)
            self.now += 60
            self.r.tick()
            self.assertFalse(self.children[0].terminated, state)
            self.status("idle")                     # the game ends: the next check updates
            self.at_check()
            self.assertTrue(self.children[0].terminated)
            self.assertEqual(self.helper_bytes(), NEW)
            self.tearDown()
            self.setUp()

    def test_no_status_is_busy(self):
        """A live helper that has not said it is idle is never restarted."""
        self.r.tick()
        self.at_check()
        self.assertFalse(self.children[0].terminated)
        self.assertEqual(self.helper_bytes(), OLD)

    def test_busy_after_swap_waits(self):
        """Busy between the download and the restart: the restart waits until the helper is idle."""
        self.started("idle")
        real = self.r.updater.check

        def check(busy):
            res = real(busy)
            self.status("in game")
            return res
        self.r.updater.check = check
        self.at_check()
        self.assertFalse(self.children[0].terminated)
        self.now += 60
        self.r.tick()
        self.assertFalse(self.children[0].terminated)
        self.status("idle")
        self.now += 60
        self.r.tick()
        self.assertTrue(self.children[0].terminated)
        self.assertEqual(len(self.children), 2)

    def test_dead_helper_restarts(self):
        self.started("in game")
        self.children[0].code = 1                   # crashed mid-game: its status file still says in game
        self.r.tick()
        self.assertEqual(len(self.children), 1)
        self.now += svc.BACKOFF_S + 1
        self.r.tick()
        self.assertEqual(len(self.children), 2)
        self.assertFalse(os.path.exists(os.path.join(self.dir, svc.STATUS_FILE)))

    def test_rollback(self):
        self.started("idle")
        self.at_check()
        self.assertEqual(len(self.children), 2)
        self.children[1].code = 1                   # the new helper dies before it says idle
        self.now += 1
        self.r.tick()
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertEqual(len(self.children), 3)
        self.status("idle")
        self.fetched[:] = []
        self.at_check()                             # the same bad release is not tried again
        self.assertEqual(self.fetched, [svc.MANIFEST_URL])
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertEqual(len(self.children), 3)

    def test_rollback_after_a_crash_restart(self):
        """Swapped while busy, then the old helper dies: the new one it restarts with is still checked."""
        self.started("in game")
        real = self.r.updater.check
        self.r.updater.check = lambda busy: real(lambda: False)     # the download raced the game's start
        self.at_check()
        self.assertEqual(self.helper_bytes(), NEW)
        self.assertFalse(self.children[0].terminated)
        self.children[0].code = 1
        self.r.tick()
        self.now += svc.BACKOFF_S + 1
        self.r.tick()
        self.assertEqual(len(self.children), 2)
        self.children[1].code = 1
        self.now += 1
        self.r.tick()
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertEqual(len(self.children), 3)

    def test_rollback_when_silent(self):
        self.started("idle")
        self.at_check()
        self.now += svc.HEALTH_S + 1                # alive but never wrote its status
        self.r.tick()
        self.assertTrue(self.children[1].terminated)
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertEqual(len(self.children), 3)

    def test_manifest_unreachable(self):
        del self.web[svc.MANIFEST_URL]
        self.started("idle")
        self.at_check()
        self.assertEqual(self.helper_bytes(), OLD)
        self.assertEqual(len(self.children), 1)

    def test_current(self):
        self.web[svc.MANIFEST_URL] = manifest(OLD)
        self.started("idle")
        self.at_check()
        self.assertEqual(self.fetched, [svc.MANIFEST_URL])
        self.assertEqual(len(self.children), 1)


class HelperStatus(unittest.TestCase):
    """sbhelper.py writes sbhelper_status.json (idle / in call / in game) when its state changes."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.srv = sb.Server(sb.Helper(os.path.join(self.dir, "netlink_player.txt")), "127.0.0.1", 0)
        self.srv.status_file = os.path.join(self.dir, sb.STATUS_FILE)

    def tearDown(self):
        self.srv.close()
        shutil.rmtree(self.dir)

    def state(self):
        with open(self.srv.status_file) as f:
            return json.load(f)["state"]

    def test_states(self):
        import socket
        self.assertEqual(sb.STATUS_FILE, svc.STATUS_FILE)
        self.srv.step(0.01)
        self.assertEqual(self.state(), "idle")
        s = socket.create_connection(self.srv.addr, timeout=2)
        for _ in range(20):
            self.srv.step(0.01)
            if self.srv.conn:
                break
        self.assertEqual(self.state(), "in call")
        self.srv.conn["mode"] = "lockstep"
        self.srv.step(0.01)
        self.assertEqual(self.state(), "in game")
        s.close()
        self.srv._close("test")
        self.srv.step(0.01)
        self.assertEqual(self.state(), "idle")
        self.srv.links = types.SimpleNamespace(ls=types.SimpleNamespace(sid=0x1234), patch=None)
        self.srv._write_status(None)
        self.assertEqual(self.state(), "in game")    # a room's game starting, before its GO
        self.srv.links = types.SimpleNamespace(ls=None, patch=object())
        self.srv._write_status(None)
        self.assertEqual(self.state(), "in game")
        self.srv.links = None

    def test_first_step_says_idle(self):
        """A helper with nothing to do waits in select; it has said idle before that, or no update could ever run."""
        import socket
        import threading
        t = threading.Thread(target=self.srv.step, daemon=True)
        t.start()
        try:
            for _ in range(50):
                if os.path.exists(self.srv.status_file):
                    break
                time.sleep(0.02)
            seen = self.state() if os.path.exists(self.srv.status_file) else None
        finally:
            socket.create_connection(self.srv.addr, timeout=2).close()     # let the step return
            t.join(5)
        self.assertEqual(seen, "idle")

    def test_off_by_default(self):
        self.srv.status_file = None
        self.srv.step(0.01)
        self.assertEqual(os.listdir(self.dir), [])


INI = (b"; netlink.py config\n[Metadata]\nversion = 202605151334\n\n[server:199420]\nhost = example.net\n"
       b"port = 1\n")


class DialCode(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.ini = os.path.join(self.dir, "netlink_config.ini")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def read(self):
        with open(self.ini, "rb") as f:
            return f.read()

    def test_round_trip(self):
        for before in (INI, INI.rstrip(b"\n"), INI.replace(b"\n", b"\r\n")):
            with open(self.ini, "wb") as f:
                f.write(before)
            self.assertTrue(svc.add_dial_code(self.ini))
            self.assertFalse(svc.add_dial_code(self.ini))           # once
            after = self.read()
            self.assertEqual(after.count(b"[server:199469]"), 1)
            self.assertIn(b"host = 127.0.0.1", after)
            self.assertIn(b"handler = transparent", after)
            self.assertTrue(svc.remove_dial_code(self.ini))
            self.assertEqual(self.read(), before)

    def test_missing_file(self):
        self.assertTrue(svc.add_dial_code(self.ini))
        import configparser
        c = configparser.ConfigParser()
        c.read(self.ini)
        self.assertEqual(dict(c.items("server:199469")),
                         {"name": "Aether Online", "host": "127.0.0.1", "port": "20069", "handler": "transparent"})

    def test_after_netlink_rewrote_it(self):
        """netlink.py's config update rewrites the file through configparser, keeping local server sections."""
        import configparser
        with open(self.ini, "wb") as f:
            f.write(INI)
        svc.add_dial_code(self.ini)
        c = configparser.ConfigParser()
        c.read(self.ini)
        with open(self.ini, "w") as f:
            c.write(f)
        self.assertTrue(svc.remove_dial_code(self.ini))
        c = configparser.ConfigParser()
        c.read(self.ini)
        self.assertEqual(c.sections(), ["Metadata", "server:199420"])


def bash():
    for b in ([r"C:\Program Files\Git\bin\bash.exe"] if os.name == "nt" else []) + ["bash"]:
        try:
            subprocess.check_output([b, "-c", "echo ok"])
            return b
        except (OSError, subprocess.CalledProcessError):
            pass
    return None


BASH = bash()


def posix(p):
    if os.name != "nt":
        return p
    out = subprocess.check_output([BASH, "-c", 'cygpath -u "$1" 2>/dev/null || echo "$1"', "_", p])
    return out.decode().strip()


STUBS = {
    "systemctl": 'echo "systemctl $*" >> "$STUBLOG"\n',
    "launchctl": 'echo "launchctl $*" >> "$STUBLOG"\n',
    "chown": 'echo "chown $*" >> "$STUBLOG"\n',
    "id": '[ "$1" = -u ] && { echo "${STUB_UID:-0}"; exit 0; }\nexec /usr/bin/id "$@"\n',
    "sleep": 'exit 0\n',
    "uname": 'echo "${STUB_UNAME:-Linux}"\n',
}


@unittest.skipUnless(BASH, "no bash")
class Installers(unittest.TestCase):
    """The shell installers in a mock root: stub systemctl / launchctl / chown / id, every path under a temp dir."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.bin = os.path.join(self.root, "bin")
        os.makedirs(self.bin)
        for name, body in STUBS.items():
            with open(os.path.join(self.bin, name), "w", newline="\n") as f:
                f.write("#!/bin/bash\n" + body)
        self.home = os.path.join(self.root, "home")
        self.units = os.path.join(self.root, "units")
        self.log = os.path.join(self.root, "stub.log")
        for d in (self.home, self.units):
            os.makedirs(d)

    def tearDown(self):
        shutil.rmtree(self.root)

    def run_sh(self, script, *args, **env):
        e = dict(os.environ, AETHER_HOME=posix(self.home), AETHER_USER="pi", AETHER_UNITDIR=posix(self.units),
                 STUBLOG=posix(self.log), AETHER_PYTHON=posix(sys.executable))
        e.update(env)
        cmd = 'export PATH="%s:$PATH"; exec bash "%s" "$@"' % (posix(self.bin), posix(script))
        p = subprocess.run([BASH, "-c", cmd, "_"] + list(args), env=e, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=120)
        return p.returncode, p.stdout.decode(errors="replace")

    def tree(self):
        out = {}
        for d, _, files in os.walk(self.root):
            for n in files:
                p = os.path.join(d, n)
                if p != self.log:
                    with open(p, "rb") as f:
                        out[os.path.relpath(p, self.root)] = f.read()
        return out

    def calls(self):
        if not os.path.exists(self.log):
            return ""
        with open(self.log) as f:
            return f.read()

    def dreampi(self):
        dp = os.path.join(self.home, "dreampi")
        os.makedirs(dp)
        with open(os.path.join(dp, "netlink.py"), "w") as f:
            f.write("# stub\n")
        ini = os.path.join(dp, "netlink_config.ini")
        with open(ini, "wb") as f:
            f.write(INI)
        return ini

    def test_dreampi(self):
        ini = self.dreampi()
        before = self.tree()
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"), "--dry-run")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.tree(), before)
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 0, out)
        dest = os.path.join(self.home, "aether-sbhelper")
        for n in ("sbhelper.py", "aether_service.py"):
            self.assertTrue(os.path.isfile(os.path.join(dest, n)), n)
        with open(os.path.join(self.units, "aether-sbhelper.service")) as f:
            unit = f.read()
        self.assertIn("aether_service.py run -- --host 127.0.0.1 --port 20069 --udp-port 20069 --room 69 --web-port 0",
                      unit)
        self.assertIn("User=pi", unit)
        self.assertIn("restart dreampi.service", self.calls())
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 0, out)
        with open(ini, "rb") as f:
            self.assertEqual(f.read().count(b"[server:199469]"), 1)
        rc, out = self.run_sh(os.path.join(DREAMPI, "uninstall.sh"))
        self.assertEqual(rc, 0, out)
        with open(ini, "rb") as f:
            self.assertEqual(f.read(), INI)
        self.assertFalse(os.path.exists(dest))
        self.assertFalse(os.path.exists(os.path.join(self.units, "aether-sbhelper.service")))

    def test_linux_pc(self):
        nl = os.path.join(self.root, "tunnel")
        os.makedirs(nl)
        ini = os.path.join(nl, "netlink_config.ini")
        with open(ini, "wb") as f:
            f.write(INI)
        script = os.path.join(HERE, "install.sh")
        before = self.tree()
        rc, out = self.run_sh(script, "--dry-run", "--netlink-dir", posix(nl))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.tree(), before)
        rc, out = self.run_sh(script, "--netlink-dir", posix(nl))
        self.assertEqual(rc, 0, out)
        with open(os.path.join(self.units, "aether-sbhelper.service")) as f:
            unit = f.read()
        self.assertIn("aether_service.py run", unit)
        self.assertIn("enable --now aether-sbhelper.service", self.calls())
        with open(ini, "rb") as f:
            self.assertEqual(f.read().count(b"[server:199469]"), 1)
        rc, out = self.run_sh(os.path.join(HERE, "uninstall.sh"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.tree(), before)

    def test_mac(self):
        nl = os.path.join(self.root, "tunnel")
        os.makedirs(nl)
        script = os.path.join(HERE, "install.sh")
        before = self.tree()
        rc, out = self.run_sh(script, "--netlink-dir", posix(nl), STUB_UNAME="Darwin", STUB_UID="501")
        self.assertEqual(rc, 0, out)
        plist = os.path.join(self.home, "Library", "LaunchAgents", "net.aether.sbhelper.plist")
        with open(plist) as f:
            p = f.read()
        self.assertIn("<string>run</string>", p)
        self.assertIn("<key>KeepAlive</key>", p)
        self.assertIn("launchctl bootstrap gui/501", self.calls())
        self.assertTrue(os.path.isfile(os.path.join(nl, "netlink_config.ini")))
        rc, out = self.run_sh(os.path.join(HERE, "uninstall.sh"), STUB_UNAME="Darwin", STUB_UID="501")
        self.assertEqual(rc, 0, out)
        self.assertIn("launchctl bootout gui/501", self.calls())
        after = self.tree()
        self.assertEqual(after, before)


PS = (shutil.which("pwsh") or shutil.which("powershell")) if os.name == "nt" else None


@unittest.skipUnless(PS, "Windows PowerShell only")
class WindowsInstaller(unittest.TestCase):
    """install.ps1 / uninstall.ps1 -DryRun: nothing is registered or written on this PC."""

    @classmethod
    def setUpClass(cls):
        try:
            subprocess.run([PS, "-NoProfile", "-Command", "exit 0"], timeout=20)
        except subprocess.TimeoutExpired:
            raise unittest.SkipTest("PowerShell did not start in 20 s on this PC")

    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root)

    def ps(self, script, *args):
        e = dict(os.environ, AETHER_HOME=self.root)
        p = subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(HERE, script),
                            "-DryRun"] + list(args), env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=120)
        return p.returncode, p.stdout.decode(errors="replace")

    def test_dry_run(self):
        nl = os.path.join(self.root, "tunnel")
        os.makedirs(nl)
        rc, out = self.ps("install.ps1", "-NetlinkDir", nl, "-Python", sys.executable)
        self.assertEqual(rc, 0, out)
        self.assertIn("Register-ScheduledTask", out)
        self.assertIn("aether_service.py", out)
        self.assertIn("[server:199469]", out)
        self.assertEqual(os.listdir(self.root), ["tunnel"])
        self.assertEqual(os.listdir(nl), [])
        rc, out = self.ps("uninstall.ps1")
        self.assertEqual(rc, 0, out)
        self.assertIn("Unregister-ScheduledTask", out)


@unittest.skipUnless(os.name == "nt", "Windows job object")
class WindowsJob(unittest.TestCase):
    def test_child_dies_with_runner(self):
        """Ending the Scheduled Task kills the runner without a signal; its helper must not live on holding the port."""
        code = ("import sys, time; sys.path.insert(0, %r); import aether_service as s; "
                "c = s.spawn([sys.executable, '-c', 'import time; time.sleep(60)'], %r, log=None); "
                "print(c.pid, flush=True); time.sleep(60)") % (HERE, HERE)
        runner = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
        pid = int(runner.stdout.readline())
        self.assertTrue(alive(pid))
        runner.kill()
        runner.wait()
        runner.stdout.close()
        for _ in range(50):
            if not alive(pid):
                break
            time.sleep(0.1)
        self.assertFalse(alive(pid))


def alive(pid):
    out = subprocess.check_output(["tasklist", "/FI", "PID eq %d" % pid, "/NH"]).decode(errors="replace")
    return str(pid) in out


if __name__ == "__main__":
    unittest.main()
