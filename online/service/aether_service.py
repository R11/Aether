#!/usr/bin/env python3
"""aether_service.py -- runs the Aether Online helper (sbhelper.py, beside this file) as a service, and keeps it current.

  python3 aether_service.py run [-- helper arguments]   what the service runs (systemd, launchd, a Scheduled Task)
  python3 aether_service.py manifest                     rewrite ../sbhelper/RELEASE.json from ../sbhelper/sbhelper.py
  python3 aether_service.py add-dial-code CONFIG         add the [server:199469] block to a netlink_config.ini
  python3 aether_service.py remove-dial-code CONFIG      take it out again (the file is as it was before)

run starts the helper, starts it again if it stops, and once an hour reads RELEASE.json on GitHub. A new sbhelper.py
is downloaded, checked against the manifest's SHA-256, and swapped in (the old one kept as sbhelper.py.prev); the
helper is restarted only while its status file (sbhelper_status.json) says idle, never in a call or a game. A new
helper that stops, or says nothing for HEALTH_S seconds, is rolled back, and that release is not tried again.
Python 3.5+, stdlib only.
"""
import argparse
import hashlib
import json
import logging
import logging.handlers
import os
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.request

MANIFEST_URL = "https://raw.githubusercontent.com/likeagfeld/Aether/main/online/sbhelper/RELEASE.json"
HELPER_URL = "https://raw.githubusercontent.com/likeagfeld/Aether/main/online/sbhelper/sbhelper.py"
HELPER = "sbhelper.py"
STATUS_FILE = "sbhelper_status.json"     # written by sbhelper.py beside its state file
REFUSED = "sbhelper.refused"             # the SHA-256 of a release that was rolled back
CHECK_S = 3600
HEALTH_S = 30
BACKOFF_S = 5
TICK_S = 2
HELPER_ARGS = ["--host", "127.0.0.1", "--port", "20069", "--udp-port", "20069", "--room", "69", "--web-port", "0"]
CODE, PORT = "199469", 20069
BLOCK = "\n[server:%s]\nname = Aether Online\nhost = 127.0.0.1\nport = %d\nhandler = transparent\n" % (CODE, PORT)

log = logging.getLogger("aether")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def parse_manifest(raw):
    """{"version", "sha256", "url"}; anything else is refused (ValueError)."""
    try:
        m = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
    except (ValueError, UnicodeDecodeError) as e:
        raise ValueError("manifest is not JSON: %s" % e)
    if not isinstance(m, dict) or "version" not in m:
        raise ValueError("manifest has no version")
    if not re.fullmatch(r"[0-9a-f]{64}", str(m.get("sha256", ""))):
        raise ValueError("manifest sha256 is not 64 lower-case hex digits")
    if not str(m.get("url", "")).startswith("https://"):
        raise ValueError("manifest url is not https")
    return {"version": m["version"], "sha256": m["sha256"], "url": m["url"]}


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "aether-sbhelper-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def read_file(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def write_file(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


class Updater:
    def __init__(self, folder, manifest_url=MANIFEST_URL, fetch=fetch):
        self.dir, self.url, self.fetch = folder, manifest_url, fetch
        self.path = os.path.join(folder, HELPER)

    def check(self, busy):
        """'swapped' when a new helper is in place (the caller restarts it), else why not."""
        try:
            m = parse_manifest(self.fetch(self.url))
        except (OSError, ValueError) as e:
            log.info("update: no manifest from %s (%s)", self.url, e)
            return "no manifest"
        if m["sha256"] == sha256(read_file(self.path) or b""):
            return "current"
        refused = read_file(os.path.join(self.dir, REFUSED))
        if refused and refused.decode("ascii", "replace").strip() == m["sha256"]:
            return "refused before"
        if busy():
            log.info("update: version %s waits: the helper is in a call or a game", m["version"])
            return "busy"
        try:
            data = self.fetch(m["url"])
        except OSError as e:
            log.info("update: download of %s failed (%s)", m["url"], e)
            return "download failed"
        if sha256(data) != m["sha256"]:
            log.warning("update: %s does not match the manifest's SHA-256: not used", m["url"])
            return "sha mismatch"
        old = read_file(self.path)
        if old is not None:
            write_file(self.path + ".prev", old)
        write_file(self.path, data)
        log.info("update: sbhelper.py version %s in place (the previous one is sbhelper.py.prev)", m["version"])
        return "swapped"

    def rollback(self):
        prev = read_file(self.path + ".prev")
        if prev is None:
            return False
        bad = read_file(self.path) or b""
        write_file(os.path.join(self.dir, REFUSED), sha256(bad).encode() + b"\n")
        write_file(self.path, prev)
        log.warning("update: the new helper did not come up: sbhelper.py rolled back")
        return True


def helper_status_path(folder, args):
    """Where sbhelper.py writes its status: beside its state file (default: beside its player file, beside it)."""
    base = folder
    for flag in ("--player-file", "--state-file"):
        for i, a in enumerate(args):
            if a == flag and i + 1 < len(args):
                base = os.path.dirname(os.path.abspath(args[i + 1]))
            elif a.startswith(flag + "="):
                base = os.path.dirname(os.path.abspath(a.split("=", 1)[1]))
    return os.path.join(base, STATUS_FILE)


class Runner:
    def __init__(self, folder, args, updater, popen=None, clock=time.time, interval=CHECK_S):
        self.dir, self.args, self.updater = folder, list(args), updater
        self.popen = popen or spawn
        self.clock, self.interval = clock, interval
        self.status_path = helper_status_path(folder, self.args)
        self.child = None
        self.started = self.died = None
        self.next_check = clock() + 60          # first check a minute after start
        self.pending = False                    # a new helper is in place; restart when idle
        self.health_until = None                # after an update's restart: until it says it is up

    def status(self):
        raw = read_file(self.status_path)
        try:
            return json.loads(raw.decode("utf-8")) if raw else None
        except ValueError:
            return None

    def alive(self):
        return self.child is not None and self.child.poll() is None

    def busy(self):
        if not self.alive():
            return False
        st = self.status()
        return not (st and st.get("state") == "idle")

    def start(self):
        try:
            os.remove(self.status_path)         # a dead helper's last word is not the new one's
        except OSError:
            pass
        exe = sys.executable
        console = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.basename(exe).lower() == "pythonw.exe" and os.path.isfile(console):
            exe = console                       # the task runs pythonw; the helper's output comes through a pipe
        cmd = [exe, "-u", os.path.join(self.dir, HELPER)] + self.args
        self.child = self.popen(cmd, self.dir)
        self.started, self.died = self.clock(), None
        log.info("helper started: %s", " ".join(cmd))

    def stop(self):
        c, self.child = self.child, None
        if c is None or c.poll() is not None:
            return
        c.terminate()
        try:
            c.wait(10)
        except subprocess.TimeoutExpired:
            c.kill()
            c.wait()

    def tick(self):
        now = self.clock()
        if self.child is None:
            self.start()
            return
        if self.health_until is not None:
            st = self.status()
            if not self.alive() or (now >= self.health_until and not (st and st.get("t", 0) >= self.started)):
                self.health_until = None
                self.stop()
                if self.updater.rollback():
                    self.start()
                    return
            elif st and st.get("t", 0) >= self.started:
                self.health_until = None
                log.info("update: the new helper is up")
        if not self.alive():
            if self.died is None:
                self.died = now
                log.warning("helper stopped (exit %s); starting it again in %d s",
                            self.child.poll() if self.child else None, BACKOFF_S)
            if now - self.died >= BACKOFF_S:
                self.start()
                if self.pending:                # it starts the new helper: watch it as an update's restart
                    self.pending = False
                    self.health_until = self.started + HEALTH_S
            return
        if now >= self.next_check:
            self.next_check = now + self.interval
            if not self.pending and self.updater.check(self.busy) == "swapped":
                self.pending = True
        if self.pending and not self.busy():
            self.pending = False
            log.info("update: restarting the helper")
            self.stop()
            self.start()
            self.health_until = self.started + HEALTH_S


# ---- the child process: its output goes to sbhelper.log; on Windows it dies with us (a job object) ----

def _job_object():
    """A job whose handle closes when this process ends however it ends (a Scheduled Task's End is TerminateProcess,
    which runs no handler), so the helper it holds is killed too, not left holding port 20069."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.OpenProcess.restype = wintypes.HANDLE
    job = k32.CreateJobObjectW(None, None)

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                    ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", wintypes.DWORD), ("f", ctypes.c_size_t),
                    ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("i", ctypes.c_size_t * 4)]

    info = Extended()
    info.basic.LimitFlags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)):
        return None, None                   # 9: JobObjectExtendedLimitInformation
    return k32, job


_JOB = None


def spawn(cmd, cwd, log=True):
    global _JOB
    out = subprocess.PIPE if log else subprocess.DEVNULL
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000    # CREATE_NO_WINDOW
    p = subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kw)
    if os.name == "nt":
        try:
            if _JOB is None:
                _JOB = _job_object()
            k32, job = _JOB
            if job:
                from ctypes import wintypes
                h = k32.OpenProcess(0x0101, False, p.pid)       # PROCESS_SET_QUOTA | PROCESS_TERMINATE
                k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(h))
                k32.CloseHandle(wintypes.HANDLE(h))
        except (OSError, AttributeError) as e:
            logging.getLogger("aether").warning("no job object: %s", e)
    if log:
        hl = logging.getLogger("aether.helper")
        threading.Thread(target=lambda: [hl.info("%s", line.decode("utf-8", "replace").rstrip())
                                         for line in iter(p.stdout.readline, b"")], daemon=True).start()
    return p


def setup_logging(folder):
    fmt = logging.Formatter("%(asctime)s %(name)s %(message)s")
    root = logging.getLogger("aether")
    root.setLevel(logging.INFO)
    fh = logging.handlers.RotatingFileHandler(os.path.join(folder, "aether_service.log"), maxBytes=2000000,
                                              backupCount=2, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if sys.stdout is not None:              # pythonw has none
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        root.addHandler(sh)


def run(folder, args, manifest_url):
    setup_logging(folder)
    r = Runner(folder, args or HELPER_ARGS, Updater(folder, manifest_url))
    stop = []

    def on_signal(*_):
        stop.append(1)
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, on_signal)
    log.info("aether service in %s; updates from %s every %d s", folder, manifest_url, CHECK_S)
    try:
        while not stop:
            r.tick()
            time.sleep(TICK_S)
    finally:
        r.stop()
        log.info("aether service stopped")
    return 0


# ---- the dial code in netlink_config.ini ----

def add_dial_code(path):
    """Appends the [server:199469] block once. False when one is there already."""
    data = read_file(path)
    if data is not None and re.search(br"(?m)^\[server[:.]" + CODE.encode() + br"\]", data):
        return False
    block = BLOCK.encode()
    if data is not None and b"\r\n" in data:
        block = block.replace(b"\n", b"\r\n")
    write_file(path, (data or b"") + block)
    return True


def remove_dial_code(path):
    """Takes the block out: exactly what add_dial_code appended when it is still there, else the section's lines
    (netlink.py's own config update rewrites the file). A file left empty is removed. False when there is none."""
    data = read_file(path)
    if data is None:
        return False
    for block in (BLOCK.encode().replace(b"\n", b"\r\n"), BLOCK.encode()):
        i = data.rfind(block)
        if i >= 0:
            data = data[:i] + data[i + len(block):]
            break
    else:
        lines = data.splitlines(True)
        out, skip, found = [], False, False
        for ln in lines:
            s = ln.strip()
            if s.startswith(b"["):
                skip = s in (b"[server:" + CODE.encode() + b"]", b"[server." + CODE.encode() + b"]")
                found = found or skip
                if skip:
                    while out and not out[-1].strip():
                        out.pop()
                    if out and not out[-1].endswith(b"\n"):
                        out[-1] += b"\n"
            if not skip:
                out.append(ln)
        if not found:
            return False
        if out and lines and lines[-1].strip() == b"" and out[-1].strip():
            out.append(lines[-1])
        data = b"".join(out)
    if data:
        write_file(path, data)
    else:
        os.remove(path)
    return True


def write_manifest(sb_dir):
    with open(os.path.join(sb_dir, HELPER), "rb") as f:
        data = f.read()
    v = re.search(br"(?m)^VERSION = (\d+)", data)
    m = {"version": int(v.group(1)) if v else 0, "sha256": sha256(data), "url": HELPER_URL}
    write_file(os.path.join(sb_dir, "RELEASE.json"), (json.dumps(m, indent=2) + "\n").encode())
    return m


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    argv = list(sys.argv[1:] if argv is None else argv)
    helper_args = []
    if "--" in argv:
        i = argv.index("--")
        argv, helper_args = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description="Aether Online helper service")
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("run")
    r.add_argument("--dir", default=here)
    r.add_argument("--manifest", default=MANIFEST_URL)
    sub.add_parser("manifest")
    for name in ("add-dial-code", "remove-dial-code"):
        sub.add_parser(name).add_argument("config")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        return run(os.path.abspath(a.dir), helper_args, a.manifest)
    if a.cmd == "manifest":
        print(json.dumps(write_manifest(os.path.join(os.path.dirname(here), "sbhelper"))))
        return 0
    if a.cmd == "add-dial-code":
        print("added [server:%s] to %s" % (CODE, a.config) if add_dial_code(a.config) else
              "%s already has a [server:%s] block" % (a.config, CODE))
        return 0
    if a.cmd == "remove-dial-code":
        print("removed [server:%s] from %s" % (CODE, a.config) if remove_dial_code(a.config) else
              "no [server:%s] block in %s" % (CODE, a.config))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
