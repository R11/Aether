"""online/sbhelper/test_aether.py -- Aether's changes to our sbhelper variant."""
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sbhelper  # noqa: E402


class Defaults(unittest.TestCase):
    """One household helper shared with R11's switchboard (user, 2026-12-02): his ports and his lobby room."""

    def test_defaults(self):
        for k in ("SBHELPER_PORT", "SBHELPER_UDP_PORT", "SBHELPER_ROOM", "SBHELPER_LAN_PORTS"):
            os.environ.pop(k, None)
        a = sbhelper.build_parser().parse_args([])
        self.assertEqual(a.port, 20011)          # netlink_config: [server:7926] -> 127.0.0.1:20011
        self.assertEqual(a.udp_port, 20011)
        self.assertEqual(a.room, "-1")           # R11's lobby room: no dial string reaches it
        self.assertEqual(sbhelper.LAN_PORTS, tuple(range(20011, 20020)))   # R11's helpers' announce range
        self.assertEqual(a.lan_ports, "20011-20019")

    def test_no_aether_only_number_is_left(self):
        src = open(sbhelper.__file__, encoding="utf-8").read()
        for old in ("20069", "199469", '"69"'):
            self.assertNotIn(old, src)

    def test_env_still_overrides(self):
        os.environ["SBHELPER_PORT"] = "21001"
        try:
            self.assertEqual(sbhelper.build_parser().parse_args([]).port, 21001)
        finally:
            del os.environ["SBHELPER_PORT"]


class LoadHold(unittest.TestCase):
    """--aether-load-hold: a measuring knob, off by default. Only Aether's menu's call (HELLO title AETHER) is kept
    past R11's 3 s after LOADING, and never past AETHER_LOAD_HOLD_MAX; every other client keeps R11's rule."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.srv = sbhelper.Server(sbhelper.Helper(os.path.join(self.dir, "p.txt")), "127.0.0.1", 0)
        self.stop = False
        self.t = threading.Thread(target=self.loop, daemon=True)
        self.t.start()
        self.saved = sbhelper.AETHER_LOAD_HOLD_S

    def loop(self):
        while not self.stop:
            self.srv.step(0.05)

    def tearDown(self):
        sbhelper.AETHER_LOAD_HOLD_S = self.saved
        self.stop = True
        self.t.join()
        self.srv.close()
        shutil.rmtree(self.dir)

    def closed_after(self, title):
        """Seconds from the LOADING's OK until the helper ends the silent call."""
        s = socket.create_connection(self.srv.addr, timeout=2)
        d = sbhelper.Decoder()
        body = bytes([5]) + struct.pack(">II", sbhelper.CAP_ROOMS, 0x12345678) + bytes([len(title)]) + title
        s.sendall(sbhelper.encode(sbhelper.T_HELLO, 1, body))
        s.sendall(sbhelper.encode(sbhelper.T_LOADING, 2, struct.pack(">IB", 0x12345678, 0)))
        got = []
        while len(got) < 2:
            got += [f[0] for f in d.feed(s.recv(4096))]
        self.assertEqual(got[:2], [sbhelper.T_WELCOME, sbhelper.T_OK])
        t = time.monotonic()
        s.settimeout(sbhelper.AETHER_LOAD_HOLD_MAX + 5)
        while s.recv(4096):
            pass
        s.close()
        return time.monotonic() - t

    def test_off_by_default(self):
        self.assertEqual(sbhelper.build_parser().parse_args([]).aether_load_hold, 0.0)
        self.assertLess(self.closed_after(b"AETHER"), sbhelper.LOADING_DROP_S + 1)

    def test_aether_only(self):
        sbhelper.AETHER_LOAD_HOLD_S = sbhelper.LOADING_DROP_S + 2
        self.assertGreaterEqual(self.closed_after(b"AETHER"), sbhelper.LOADING_DROP_S + 1.9)
        self.assertLess(self.closed_after(b"DIE HARD ARCADE"), sbhelper.LOADING_DROP_S + 1)

    def test_capped(self):
        sbhelper.AETHER_LOAD_HOLD_S = 10000.0
        self.srv.helper.title = sbhelper.AETHER_TITLE
        call = self.srv.helper.new_call()
        self.srv.helper._loading(call, 1, struct.pack(">IB", 0x12345678, 0))
        self.assertEqual(call["drop_s"], sbhelper.AETHER_LOAD_HOLD_MAX)


    def test_flag_reaches_the_helper(self):
        """The service passes it on the command line: the running helper must use it."""
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        env = dict(os.environ, SBHELPER_NETLINK=self.dir)
        p = subprocess.Popen([sys.executable, sbhelper.__file__, "--host", "127.0.0.1", "--port", str(port),
                              "--udp-port", "0", "--web-port", "0", "--lobby", "off", "--lan-addr", "127.0.0.1",
                              "--player-file", os.path.join(self.dir, "pp.txt"), "--games", self.dir,
                              "--aether-load-hold", "7"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            for _ in range(100):
                try:
                    s = socket.create_connection(("127.0.0.1", port), timeout=2)
                    break
                except OSError:
                    time.sleep(0.1)
            d = sbhelper.Decoder()
            body = bytes([5]) + struct.pack(">II", sbhelper.CAP_ROOMS, 0x12345678) + bytes([6]) + b"AETHER"
            s.sendall(sbhelper.encode(sbhelper.T_HELLO, 1, body) +
                      sbhelper.encode(sbhelper.T_LOADING, 2, struct.pack(">IB", 0x12345678, 0)))
            got = []
            while len(got) < 2:
                got += [f[0] for f in d.feed(s.recv(4096))]
            s.close()
        finally:
            p.terminate()
            out = p.communicate(timeout=10)[0].decode(errors="replace")
        self.assertIn("(Aether) the call is held 7 s through the boot", out)


os.environ.setdefault("SBHELPER_UNDER_TEST", os.path.abspath(sbhelper.__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
import test_web  # noqa: E402
NODE = shutil.which("node")


def render_room(state):
    """The companion page's own renderRoom() run by node on a state the helper served: the room's HTML."""
    page = sbhelper.COMPANION_HTML
    js = page[page.index("<script>") + 8:page.rindex("</script>")]
    stub = ("const document = {getElementById: () => ({addEventListener() {}}), addEventListener() {}};" + chr(10) +
            "const window = {scrollTo() {}}; const fetch = () => new Promise(() => {});" + chr(10))
    run = chr(10) + "S = %s; process.stdout.write(renderRoom(S.room));" % json.dumps(state) + chr(10)
    d = tempfile.mkdtemp()
    try:
        f = os.path.join(d, "page.js")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(stub + js + run)
        return subprocess.check_output([NODE, f], timeout=30).decode("utf-8")
    finally:
        shutil.rmtree(d)


@unittest.skipUnless(NODE, "node is needed to run the page's script")
class CompanionLive(test_web.Page):
    """The host's live swaps from a phone while the lockstep game plays: Move on a watcher and a player, Watch, a
    guest's Ask for a seat mid-game, and the host's Give; the page's own script renders each from the served state."""

    playing = test_web.LiveSwaps.playing
    runs = test_web.LiveSwaps.runs

    def test_host_and_guest_pages_mid_game(self):
        (a, b, c, d), (wa, wb, wc, wd) = self.playing(("A", "B", "C", "D"))
        self.runs(10)
        st = self.get(wa)
        r = st["room"]
        self.assertTrue(r["live"])
        self.assertFalse(r["can_ask"])                       # the host moves; it does not ask
        h = render_room(st)
        self.assertIn("Move a player to change ports now.", h)
        self.assertEqual(h.count(">Move</button>"), 4)       # every seated player can be moved
        self.assertEqual(self.do(wa, op="seat", player=b.hid.hex(), seat=None)[0], 200)     # B to watching
        self.runs(10)
        h = render_room(self.get(wa))
        self.assertIn("Watching (1)", h)
        self.assertEqual(h.count(">Move</button>"), 4)       # three seated, and B among the watchers
        sb_ = self.get(wb)
        self.assertTrue(sb_["room"]["can_ask"])
        hb = render_room(sb_)
        self.assertIn("Ask for P2", hb)                      # B asks mid-game for the seat it left
        self.assertEqual(self.do(wb, op="request", seat=2)[0], 200)
        self.advance(1.0)
        ha = render_room(self.get(wa))
        self.assertIn("Give P2", ha)
        self.assertIn("ASKS FOR P2", ha)
        hb = render_room(self.get(wb))
        self.assertIn("Withdraw ask", hb)
        self.assertEqual(self.do(wa, op="grant", player=b.hid.hex(), yes=True)[0], 200)
        self.runs(10)
        self.assertEqual(self.seat_names(wa)[:4], ["A", "B", "C", "D"])
        self.assertEqual(a.ls.relay.ports[1], 1)

    def test_aether_look(self):
        page = sbhelper.COMPANION_HTML
        self.assertIn("<title>Aether Online</title>", page)
        self.assertIn('name="viewport" content="width=device-width, initial-scale=1"', page)
        self.assertNotIn("SATURN ONLINE", page)


if __name__ == "__main__":
    unittest.main()
