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
        self.r = svc.Runner(self.dir, ["--port", "20011"], up, popen=self.popen, clock=lambda: self.now)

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
OURS_OLD = b"\n[server:199469]\nname = Aether Online\nhost = 127.0.0.1\nport = 20069\nhandler = transparent\n"
R11_7926 = b"\n[server:7926]\nname = Switchboard helper\nhost = 127.0.0.1\nport = 20011\nhandler = transparent\n"
UPSTREAM = (b"[Info]\n; upstream\n\n[Metadata]\nversion = 202612010000\n\n[Serial Port]\n;port = /dev/ttyAMA0\n\n"
            b"[DCNet]\nenabled = no\n\n[server:199401]\nname = Coup\nhost = example.org\nport = 4821\n")


def netlink_merge(local, upstream, keep_local_servers):
    """netlink.py's config update (eaudunord/Netlink tunnel/netlink.py read_config, 202610071802): upstream's file with
    the local 'Serial Port' and 'DCNet' sections, and (that version; the DreamPi's own copy drops them) the local
    server: sections upstream lacks."""
    def split(text):
        pre, secs, name, cur = [], [], None, []
        for ln in text.splitlines(True):
            s = ln.strip()
            if s.startswith("[") and s.endswith("]"):
                if name is not None:
                    secs.append((name, "".join(cur)))
                name, cur = s[1:-1].strip(), [ln]
            elif name is None:
                pre.append(ln)
            else:
                cur.append(ln)
        if name is not None:
            secs.append((name, "".join(cur)))
        return "".join(pre), secs
    up_pre, up = split(upstream.decode())
    _, lo = split(local.decode())
    lmap, names = dict(lo), set(n for n, _ in up)
    keep = ["Serial Port", "DCNet"]
    out = [lmap[n] if n in keep and n in lmap else t for n, t in up]
    out += [lmap[n] for n in keep if n in lmap and n not in names]
    if keep_local_servers:
        out += [t for n, t in lo if n.startswith("server:") and n not in names]
    return (up_pre + "".join(out)).encode()


def sections(data):
    import configparser
    c = configparser.ConfigParser()
    c.read_string(data.decode())
    return {s: dict(c.items(s)) for s in c.sections()}


class Routes(unittest.TestCase):
    """route_plan against fixture netlink_config.ini files: only our own sections are ever added, moved or removed."""

    AETHER = {"name": "Aether Online", "host": "127.0.0.1", "port": "20011", "handler": "transparent"}

    def test_none_present(self):
        p = svc.route_plan(INI)
        self.assertEqual((p["helper"], p["port"], p["old"]), ("ours", 20011, False))
        self.assertTrue(p["data"].startswith(INI))
        got = sections(p["data"])
        self.assertEqual(got["server:7926"], self.AETHER)
        self.assertNotIn("server:199469", got)
        self.assertEqual(got["server:199420"], {"host": "example.net", "port": "1"})
        self.assertIsNone(svc.route_plan(p["data"])["data"])          # once

    def test_no_file(self):
        p = svc.route_plan(None)
        self.assertEqual(sections(p["data"]), {"server:7926": self.AETHER})

    def test_our_old_block_is_repointed_and_kept(self):
        """The user's DreamPi today: our [server:199469] -> 20069, no 7926."""
        p = svc.route_plan(INI + OURS_OLD)
        self.assertEqual((p["helper"], p["old"]), ("ours", True))
        self.assertEqual(p["changes"], ["add [server:7926] -> 127.0.0.1:20011",
                                        "repoint [server:199469] from port 20069 to 20011"])
        got = sections(p["data"])
        self.assertEqual(got["server:199469"], self.AETHER)
        self.assertEqual(got["server:7926"], self.AETHER)
        self.assertTrue(p["data"].startswith(INI))                    # everything before ours untouched
        self.assertIsNone(svc.route_plan(p["data"])["data"])

    def test_old_block_not_ours_is_left(self):
        other = OURS_OLD.replace(b"Aether Online", b"Someone else").replace(b"127.0.0.1", b"example.com")
        p = svc.route_plan(INI + other)
        self.assertFalse(p["old"])
        self.assertTrue(p["data"].startswith(INI + other))
        p = svc.route_plan(INI + other, keep_old=True)
        self.assertIn("[server:199469] (Someone else) is not ours: left as it is", p["notes"])
        self.assertEqual(sections(p["data"])["server:199469"]["host"], "example.com")

    def test_7926_present_not_ours_is_reused(self):
        """R11's switchboard installer's route: the shared helper. Nothing of it changes; our old block points at it."""
        p = svc.route_plan(INI + R11_7926)
        self.assertEqual((p["helper"], p["port"], p["data"]), ("shared", 20011, None))
        r11 = R11_7926.replace(b"20011", b"20015")
        p = svc.route_plan(INI + r11 + OURS_OLD)
        self.assertEqual((p["helper"], p["port"]), ("shared", 20015))
        self.assertEqual(p["changes"], ["repoint [server:199469] from port 20069 to 20015"])
        self.assertTrue(p["data"].startswith(INI + r11))
        self.assertEqual(sections(p["data"])["server:7926"]["name"], "Switchboard helper")

    def test_7926_dotted_header(self):
        p = svc.route_plan(INI + R11_7926.replace(b"[server:7926]", b"[server.7926]"))
        self.assertEqual((p["helper"], p["data"]), ("shared", None))

    def test_7926_already_ours(self):
        data = INI + svc.BLOCK.encode()
        p = svc.route_plan(data)
        self.assertEqual((p["helper"], p["data"], p["changes"]), ("ours", None, []))

    def test_7926_elsewhere_is_refused(self):
        far = R11_7926.replace(b"127.0.0.1", b"lobby.example.net")
        p = svc.route_plan(INI + far + OURS_OLD)
        self.assertEqual((p["helper"], p["data"]), ("refuse", None))

    def test_crlf(self):
        crlf = (INI + OURS_OLD).replace(b"\n", b"\r\n")
        p = svc.route_plan(crlf)
        self.assertNotIn(b"\n", p["data"].replace(b"\r\n", b""))
        self.assertEqual(sections(p["data"].replace(b"\r\n", b"\n"))["server:199469"]["port"], "20011")

    def test_remove_takes_only_ours(self):
        mixed = INI + R11_7926 + OURS_OLD
        self.assertEqual(svc.remove_plan(mixed), INI + R11_7926)
        self.assertIsNone(svc.remove_plan(INI + R11_7926))           # R11's route is never ours to remove

    def test_netlink_rebuild_then_ensure(self):
        """netlink.py's rebuild from a newer upstream copy, both ways: the DreamPi's copy keeps only Serial Port and
        DCNet; upstream's current one also keeps local server: sections. ensure_routes puts ours back either way,
        keeps upstream's and the local serial settings, and then holds still."""
        d = tempfile.mkdtemp()
        try:
            ini = os.path.join(d, "netlink_config.ini")
            with open(ini, "wb") as f:
                f.write(INI + OURS_OLD)
            for keep in (False, True):
                svc.ensure_routes(ini, keep_old=True, backup=True)
                with open(ini, "rb") as f:
                    mine = f.read().replace(b"[Metadata]\nversion = 202605151334", b"[Metadata]\nversion = 1\n\n"
                                            b"[Serial Port]\nport = /dev/ttyUSB1")
                rebuilt = netlink_merge(mine, UPSTREAM, keep)
                self.assertEqual("server:7926" in sections(rebuilt), keep)
                with open(ini, "wb") as f:
                    f.write(rebuilt)
                p = svc.ensure_routes(ini, keep_old=True, backup=True)
                self.assertEqual(p["data"] is None, keep)
                with open(ini, "rb") as f:
                    got = sections(f.read())
                self.assertEqual(got["server:7926"], self.AETHER)
                self.assertEqual(got["server:199469"], self.AETHER)
                self.assertEqual(got["server:199401"]["name"], "Coup")
                self.assertEqual(got["Serial Port"], {"port": "/dev/ttyUSB1"})
                self.assertIsNone(svc.ensure_routes(ini, keep_old=True, backup=True)["data"])
                with open(ini, "wb") as f:
                    f.write(INI + OURS_OLD)
            self.assertTrue([n for n in os.listdir(d) if n.startswith("netlink_config.ini.bak-aether-")])
        finally:
            shutil.rmtree(d)

    def test_cli_exit_codes(self):
        d = tempfile.mkdtemp()
        try:
            ini = os.path.join(d, "netlink_config.ini")
            with open(ini, "wb") as f:
                f.write(INI + R11_7926.replace(b"127.0.0.1", b"far.example.net"))
            self.assertEqual(svc.main(["ensure-routes", ini]), 3)
            with open(ini, "wb") as f:
                f.write(INI)
            self.assertEqual(svc.main(["ensure-routes", ini, "--dry-run"]), 0)
            with open(ini, "rb") as f:
                self.assertEqual(f.read(), INI)                          # a dry run writes nothing
        finally:
            shutil.rmtree(d)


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
        for before in (INI, INI.rstrip(b"\n"), INI.replace(b"\n", b"\r\n"), INI + R11_7926):
            with open(self.ini, "wb") as f:
                f.write(before)
            self.assertEqual(svc.add_dial_code(self.ini), before != INI + R11_7926)
            self.assertFalse(svc.add_dial_code(self.ini))           # once
            after = self.read()
            self.assertEqual(after.count(b"[server:7926]"), 1)
            self.assertIn(b"host = 127.0.0.1", after)
            self.assertIn(b"handler = transparent", after)
            self.assertEqual(svc.remove_dial_code(self.ini), before != INI + R11_7926)
            self.assertEqual(self.read(), before)

    def test_missing_file(self):
        self.assertTrue(svc.add_dial_code(self.ini))
        import configparser
        c = configparser.ConfigParser()
        c.read(self.ini)
        self.assertEqual(dict(c.items("server:7926")),
                         {"name": "Aether Online", "host": "127.0.0.1", "port": "20011", "handler": "transparent"})
        self.assertTrue(svc.remove_dial_code(self.ini))
        self.assertFalse(os.path.exists(self.ini))

    def test_after_netlink_rewrote_it(self):
        """netlink.py's config update rewrites the file through configparser, keeping local server sections."""
        import configparser
        with open(self.ini, "wb") as f:
            f.write(INI + OURS_OLD)
        svc.add_dial_code(self.ini)
        c = configparser.ConfigParser()
        c.read(self.ini)
        with open(self.ini, "w") as f:
            c.write(f)
        self.assertTrue(svc.remove_dial_code(self.ini))
        c = configparser.ConfigParser()
        c.read(self.ini)
        self.assertEqual(c.sections(), ["Metadata", "server:199420"])

    def test_written_in_place(self):
        """The same file (owner, mode) is written: a root routes job must not leave netlink.py a root-owned copy."""
        with open(self.ini, "wb") as f:
            f.write(INI)
        before = os.stat(self.ini)
        svc.add_dial_code(self.ini)
        self.assertEqual(os.stat(self.ini).st_ino, before.st_ino)


class CompanionPage(unittest.TestCase):
    """The service runs the helper with the companion page on 7969, served on a home-network address only."""

    def test_service_args(self):
        a = sb.build_parser().parse_args(svc.HELPER_ARGS)
        self.assertEqual((a.web_port, a.web_host, a.room, a.port), (7969, "auto", "-1", 20011))

    def test_never_a_public_or_any_address(self):
        for ip in ("0.0.0.0", "8.8.8.8", "100.64.1.2", "203.0.113.5", "::"):
            self.assertFalse(sb.web_host_ok(ip), ip)
        for ip in ("192.168.50.96", "10.0.0.5", "172.16.3.4"):
            self.assertTrue(sb.web_host_ok(ip), ip)
        self.assertFalse(sb.web_client_ok("8.8.8.8"))
        self.assertFalse(sb.web_hostname_ok("evil.example.com"))
        ip = sb.lan_address()
        self.assertTrue(ip is None or sb.web_host_ok(ip), ip)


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

    def dreampi(self, ini_bytes=INI):
        dp = os.path.join(self.home, "dreampi")
        os.makedirs(dp)
        with open(os.path.join(dp, "netlink.py"), "w") as f:
            f.write("# stub\n")
        ini = os.path.join(dp, "netlink_config.ini")
        with open(ini, "wb") as f:
            f.write(ini_bytes)
        return ini

    def unit(self, name):
        p = os.path.join(self.units, name)
        if not os.path.exists(p):
            return None
        with open(p) as f:
            return f.read()

    def dry_run_changes_nothing(self):
        before = self.tree()
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"), "--dry-run")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.calls(), "")
        return out

    def test_dreampi(self):
        """None present: our helper on 20011 room -1, our 7926 route, the routes guard; uninstall puts it all back."""
        ini = self.dreampi()
        out = self.dry_run_changes_nothing()
        self.assertIn("would: add [server:7926] -> 127.0.0.1:20011", out)
        self.assertRegex(out, r"companion page: (http://(10|127|172|192)\.[0-9.]+:7969/ \(home network only|off until)")
        self.assertIn("--web-port 7969 --web-host auto", out)
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 0, out)
        self.assertIn("companion page: ", out)
        dest = os.path.join(self.home, "aether-sbhelper")
        for n in ("sbhelper.py", "aether_service.py"):
            self.assertTrue(os.path.isfile(os.path.join(dest, n)), n)
        unit = self.unit("aether-sbhelper.service")
        self.assertIn("aether_service.py run -- --host 127.0.0.1 --port 20011 --udp-port 20011 --room -1 "
                      "--web-port 7969 --web-host auto", unit)
        self.assertIn("User=pi", unit)
        self.assertIn("ensure-routes %s --backup\n" % posix(ini), self.unit("aether-routes.service"))
        self.assertIn("Before=dreampi.service", self.unit("aether-routes.service"))
        self.assertIn("PathChanged=%s" % posix(ini), self.unit("aether-routes.path"))
        self.assertIn("enable --now aether-routes.path", self.calls())
        self.assertIn("restart dreampi.service", self.calls())
        with open(ini, "rb") as f:
            self.assertEqual(sections(f.read())["server:7926"]["port"], "20011")
        open(self.log, "w").close()
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))     # again: nothing to change, DreamPi left alone
        self.assertEqual(rc, 0, out)
        self.assertNotIn("restart dreampi.service", self.calls())
        with open(ini, "rb") as f:
            self.assertEqual(f.read().count(b"[server:7926]"), 1)
        rc, out = self.run_sh(os.path.join(DREAMPI, "uninstall.sh"))
        self.assertEqual(rc, 0, out)
        with open(ini, "rb") as f:
            self.assertEqual(f.read(), INI)
        self.assertFalse(os.path.exists(dest))
        self.assertEqual(os.listdir(self.units), [])

    def test_dreampi_migrates_our_old_install(self):
        """The user's DreamPi: our [server:199469] -> 20069 and our aether-sbhelper.service on 20069 room 69."""
        ini = self.dreampi(INI + OURS_OLD)
        with open(os.path.join(self.units, "aether-sbhelper.service"), "w") as f:
            f.write("ExecStart=/usr/bin/python3 -u x/aether_service.py run -- --port 20069 --room 69\n")
        out = self.dry_run_changes_nothing()
        self.assertIn("would: repoint [server:199469] from port 20069 to 20011", out)
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 0, out)
        with open(ini, "rb") as f:
            data = f.read()
        self.assertTrue(data.startswith(INI))
        got = sections(data)
        self.assertEqual((got["server:7926"]["port"], got["server:199469"]["port"]), ("20011", "20011"))
        self.assertIn("--port 20011 --udp-port 20011 --room -1", self.unit("aether-sbhelper.service"))
        self.assertIn("--backup --old", self.unit("aether-routes.service"))     # 199469 is put back too
        baks = [n for n in os.listdir(os.path.dirname(ini)) if n.startswith("netlink_config.ini.bak-aether-")]
        self.assertEqual(len(baks), 1)
        with open(os.path.join(os.path.dirname(ini), baks[0]), "rb") as f:
            self.assertEqual(f.read(), INI + OURS_OLD)

    def test_dreampi_reuses_r11s_helper(self):
        """R11's switchboard helper is there (its 7926 route, sbhelper.service): it is the one helper. Ours is not run,
        an old one of ours is removed, R11's route and unit are not touched; our old 199469 points at his helper."""
        ini = self.dreampi(INI + R11_7926 + OURS_OLD)
        r11_unit = "[Service]\nExecStart=/usr/bin/python3 -u /home/pi/sbhelper/sbhelper.py --host 127.0.0.1 --port 20011\n"
        with open(os.path.join(self.units, "sbhelper.service"), "w") as f:
            f.write(r11_unit)
        with open(os.path.join(self.units, "aether-sbhelper.service"), "w") as f:
            f.write("ExecStart=old ours\n")
        out = self.dry_run_changes_nothing()
        self.assertIn("is reused", out)
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.unit("sbhelper.service"), r11_unit)
        self.assertIsNone(self.unit("aether-sbhelper.service"))
        self.assertIn("disable --now aether-sbhelper.service", self.calls())
        self.assertNotIn("restart aether-sbhelper", self.calls())
        self.assertFalse(os.path.exists(os.path.join(self.home, "aether-sbhelper", "sbhelper.py")))
        with open(ini, "rb") as f:
            data = f.read()
        self.assertTrue(data.startswith(INI + R11_7926))
        self.assertEqual(sections(data)["server:199469"]["port"], "20011")
        rc, out = self.run_sh(os.path.join(DREAMPI, "uninstall.sh"))
        self.assertEqual(rc, 0, out)
        with open(ini, "rb") as f:
            self.assertEqual(f.read(), INI + R11_7926)                  # R11's route stays
        self.assertEqual(os.listdir(self.units), ["sbhelper.service"])

    def test_dreampi_refuses_7926_elsewhere(self):
        far = INI + R11_7926.replace(b"127.0.0.1", b"far.example.net")
        ini = self.dreampi(far)
        before = self.tree()
        rc, out = self.run_sh(os.path.join(DREAMPI, "install.sh"))
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.tree(), before)
        with open(ini, "rb") as f:
            self.assertEqual(f.read(), far)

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
            self.assertEqual(f.read().count(b"[server:7926]"), 1)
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
        self.assertIn("[server:7926]", out)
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
