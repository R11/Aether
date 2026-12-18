#!/usr/bin/env python3
"""Lobby diagnostics (the link test disc as a room's game): the verdicts, the automatic pick, the helper-to-helper pings,
the relay to the host's helper, the host's table, the redial that keeps a seat, and a room run with fake discs.
/usr/bin/python3 -m unittest -v test_diag"""

import os
import random
import struct
import sys
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_lobby  # noqa: E402
import test_rooms  # noqa: E402
from fake_linktest import FakeDisc  # noqa: E402

sb = test_lobby.sb
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import labwire as lw  # noqa: E402
lw.sb = sb

LT = sb.LT_MATCH
SPEEDS = [n for n, _ in sb.DG_SPEEDS]


def dial(div_asked=4, div=4, answered=True, status=0, connect="CONNECT 28800/V34/LAPM"):
    return dict(status=status, div_asked=div_asked, div=div, div_answered=answered, connect=connect)


def line(up=600, down=590, bad=0, overruns=0, framing=0, median=1280, tpf16=59700, status=0):
    return dict(status=status, result=dict(up_packets=up, down_packets=down, rtt256=dict(median=median, p90=median)),
                common=dict(bad=bad, overruns=overruns, framing=framing, tpf16=tpf16))


class Verdicts(unittest.TestCase):
    def test_valid_needs_every_packet_checked_both_ways(self):
        r = sb.dg_judge(dial(), line(), dict(good=600, echoes=600, bad=0, junk=0))
        self.assertEqual(r["verdict"], sb.DG_OK)
        self.assertAlmostEqual(r["rtt_ms"], 1280 / 256 * 1000 / 59.94, 1)

    def test_garbled_data_is_invalid_whichever_end_saw_it(self):
        """12-09: error correction off gave ~6,000 garbage bytes a call. A bad check up (the helper's parser), down
        (the disc's common block), stray bytes past a cut-off packet, or a UART overrun or framing error: INVALID."""
        clean = dict(good=600, echoes=600, bad=0, junk=0)
        for d_line, up in ((line(), dict(clean, bad=1)), (line(bad=3), clean), (line(overruns=1), clean),
                           (line(framing=2), clean), (line(), dict(clean, junk=6000))):
            self.assertEqual(sb.dg_judge(dial(), d_line, up)["verdict"], sb.DG_BAD, (d_line, up))
        self.assertEqual(sb.dg_judge(dial(), line(), dict(clean, junk=sb.DG_JUNK_OK))["verdict"], sb.DG_OK)

    def test_a_modem_that_refuses_the_speed_is_a_valid_answer(self):
        r = sb.dg_judge(dial(answered=False, div=8), None, {})
        self.assertEqual(r["verdict"], sb.DG_NO)

    def test_no_call_or_no_line_at_the_speed_failed(self):
        for d, ln in ((dial(div=8), line()), (dial(status=8), line()), (dial(), None), (dial(), line(status=8)),
                      (dial(), line(up=0))):
            self.assertEqual(sb.dg_judge(d, ln, dict(good=600 if ln and ln["result"]["up_packets"] else 0,
                                                     echoes=1))["verdict"], sb.DG_FAIL, (d, ln))
        self.assertEqual(sb.dg_judge(None, None, {})["verdict"], sb.DG_NONE)

    def test_pal_round_trips_are_twenty_ms_fields(self):
        r = sb.dg_judge(dial(), line(median=256, tpf16=67000), dict(good=1, echoes=1))
        self.assertEqual((r["rtt_ms"], sb.dg_video(67000), sb.dg_video(59700), sb.dg_video(0)), (20.0, "PAL", "NTSC",
                                                                                                None))

    def test_line_rate_from_the_connect_line(self):
        self.assertEqual(sb.dg_line_rate("CONNECT 28800/V34/LAPM"), (28800, "V.34"))
        self.assertEqual(sb.dg_line_rate("CONNECT 14400/ARQ"), (14400, None))
        self.assertEqual(sb.dg_line_rate("call already up: CONNECT unknown"), (None, None))


class Picker(unittest.TestCase):
    def pick(self, **v):
        return sb.dg_pick({k.replace("_", " "): x for k, x in v.items()})

    def test_fastest_first(self):
        self.assertEqual(self.pick(Fastest=sb.DG_OK, Faster=sb.DG_OK, Fast=sb.DG_OK, Standard=sb.DG_OK), "Fastest")

    def test_falls_back_past_unsupported_invalid_and_failed(self):
        self.assertEqual(self.pick(Fastest=sb.DG_NO, Faster=sb.DG_OK, Fast=sb.DG_OK, Standard=sb.DG_OK), "Faster")
        self.assertEqual(self.pick(Fastest=sb.DG_BAD, Faster=sb.DG_FAIL, Fast=sb.DG_OK, Standard=sb.DG_OK), "Fast")
        self.assertEqual(self.pick(Fastest=sb.DG_NO, Faster=sb.DG_NO, Fast=sb.DG_BAD, Standard=sb.DG_OK), "Standard")
        self.assertEqual(self.pick(Fast=sb.DG_OK), "Fast")             # untested speeds are passed over

    def test_none_when_nothing_worked(self):
        self.assertIsNone(self.pick(Fastest=sb.DG_NO, Faster=sb.DG_BAD, Fast=sb.DG_FAIL, Standard=sb.DG_BAD))
        self.assertIsNone(self.pick())

    def test_measured_best_is_the_shortest_round_trip(self):
        res = {"Fastest": dict(verdict=sb.DG_OK, rtt_ms=90), "Faster": dict(verdict=sb.DG_OK, rtt_ms=84),
               "Fast": dict(verdict=sb.DG_BAD, rtt_ms=10), "Standard": dict(verdict=sb.DG_OK, rtt_ms=84)}
        self.assertEqual(sb.dg_best(res), "Faster")
        self.assertIsNone(sb.dg_best({"Fast": dict(verdict=sb.DG_NO)}))


class Plans(unittest.TestCase):
    def test_each_consoles_speed_for_a_run(self):
        ok, bad, no = dict(verdict=sb.DG_OK, rtt_ms=90), dict(verdict=sb.DG_BAD), dict(verdict=sb.DG_NO)
        res = {"Fastest": no, "Faster": dict(ok, rtt_ms=80), "Fast": bad, "Standard": dict(ok, rtt_ms=85)}
        self.assertEqual(sb.dg_run_speed("fastest", res), "Faster")
        self.assertEqual(sb.dg_run_speed("best", res), "Faster")
        self.assertEqual(sb.dg_run_speed("Standard", res), "Standard")
        self.assertEqual(sb.dg_run_speed("Fast", res), "Faster")        # refused or bad there: its best valid one
        self.assertEqual(sb.dg_run_speed("fastest", {}), "Standard")    # nothing measured: where every game dials

    def test_the_presets(self):
        names = [n for n, _, _ in sb.DG_PLANS]
        self.assertEqual(names, ["One paint test", "Speeds x edge/adaptive", "Sync methods", "Quick"])
        self.assertEqual([(r["speed"], r["sync"]) for r in sb.DG_PLANS[1][1]],
                         [("Standard", "adaptive"), ("fastest", "adaptive"), ("Standard", "edge"), ("fastest", "edge")])
        self.assertEqual([(r["speed"], r["sync"]) for r in sb.DG_PLANS[2][1]],
                         [("Standard", s) for s in ("adaptive", "fixed", "breaks", "edge")])

    def test_the_length_rides_in_the_seed(self):
        for units in range(1, 9):
            seed = sb.pt_seed(0xFFFFFFFF, units % 2, units)
            self.assertEqual((sb.pt_runs(seed), seed & 1), (sb.PT_RUNS * units, units % 2))
            self.assertEqual(sb.PaintModel(2, seed).runs, sb.PT_RUNS * units)
        self.assertEqual(sb.pt_runs(sb.pt_seed(0, 0, sb.PT_LEN_DEFAULT)), 7200)     # 2 minutes

    def test_one_table_a_block_per_run(self):
        def v(same, snaps=()):
            rows = [dict(name=n, hid=h, crc=1, same=same or n == "A", secs=121.5, stalled=1.5, stalls=40,
                         delays=[4, 6] if n == "A" else [5]) for n, h in (("A", "aa"), ("BOBBYLONGNAME", "bb"),
                                                                           ("C", "cc"))]
            return dict(identical=same, ideal=120.0, rows=rows, snaps=list(snaps))
        snaps = [dict(t=t, behind=t / 100.0, d=[4, 5, 5], st=[1, 2, 3], names=["A", "B", "C"]) for t in
                 range(10, 130, 10)]
        runs = [dict(speed="Standard", sync="adaptive", speeds={"aa": "Standard", "bb": "Standard"}, v=v(True, snaps)),
                dict(speed="fastest", sync="adaptive", speeds={"aa": "Fastest", "bb": "Standard"}, v=v(False)),
                dict(speed="Standard", sync="fixed", n=6, speeds={}, v=dict(ideal=120.0, waiting="It did not finish")),
                dict(speed="fastest", sync="edge", speeds={}, v=None)]
        lines = sb.dg_runs_table("Speeds x edge/adaptive", runs, {}, "Run 4 of 4: calling again")
        text = "\n".join(t for _, t in lines)
        self.assertLessEqual(len(lines), 22)
        self.assertTrue(all(len(t) <= 40 for _, t in lines), lines)
        self.assertIn("1 Standard, adaptive: same picture yes", text)
        self.assertIn("2 Fastest, adaptive: same picture NO", text)
        self.assertIn("Seconds; each run ideally 120 s", text)
        self.assertIn(" Player delay   took stalled stalls", text)
        self.assertIn(" A      4-6    121.5     1.5     40", text)
        self.assertIn(" BOBBYLO5      121.5     1.5     40", text)
        self.assertIn(" BOBBYLONGNAM played at Standard", text)        # its modem refused the fastest
        self.assertIn("3 Standard, fixed 6: It did not finish", text)
        self.assertIn("4 Fastest, edge: next", text)
        self.assertIn(" behind: 0.2 0.4 0.6 0.8 1.0 1.2", text)                # every 20 s on the TV
        for word in ("DTE", "divisor", "dmode", "bundle"):
            self.assertNotIn(word, text)
        self.assertIn("120 s, 1.2 s behind; A d4 1 stalls, B d5 2 stalls, C d5 3 stalls", sb.dg_snap_text(snaps[-1]))


class Wire(unittest.TestCase):
    """The helper's copy of the lab wire (sbhelper.py is the one file a DreamPi runs) against labwire.py's."""

    def test_builders_match_labwire(self):
        lines = [(3, "AETHER ONLINE DIAGNOSTICS"), (0, "x" * 50)]
        self.assertEqual(sb.dg_show(7, lines), lw.show(7, lines))
        self.assertEqual(sb.dg_dial_params(4, [(0, "ATI0")]), lw.dial_params(0, 0, 0, 0, 0, [(0, "ATI0")], div=4))
        self.assertEqual(sb.dg_line_params(600), lw.line_params(16, 0, 2, 0, 600, 1))
        self.assertEqual(sb.dg_grant(7, 3, 0), lw.grant(7, 3, 0))

    def test_decoders_match_labwire(self):
        b = lw.dial_result(0, [(0, "OK", "ATI0\nSEGA NetLink Adapter MP1.00\nOK\n")], "CONNECT 28800", 600, 1, 0,
                           div=(4, 8, 2))
        mine, theirs = sb.dg_decode(sb.LAB_DIAL, b), lw.decode_result(lw.P_DIAL, b)
        for k in ("connect", "fallback", "div_asked", "div", "div_answered"):
            self.assertEqual(mine[k], theirs[k], k)
        b = lw.line_result(9, 9, 600, 590, 3, 0, 0, 0, 5, (1, 2, 3, 4, 5))
        mine, theirs = sb.dg_decode(sb.LAB_LINE, b), lw.decode_result(lw.P_LINE, b)
        self.assertEqual((mine["up_packets"], mine["down_packets"], mine["rtt256"]),
                         (theirs["up_packets"], theirs["down_packets"], theirs["rtt256"]))
        com = lw.common_block(tpf16=59700, overruns=1, framing=2, bad=3)
        head = struct.pack(">IHBBBBBB", 1, 2, 3, 4, 5, 6, 7, 8)
        self.assertEqual(sb.dg_common(head + com), dict(tpf16=59700, overruns=1, framing=2, bad=3))

    def test_the_modems_name_without_its_echo(self):
        self.assertEqual(sb._dg_reply("ATI0\r\nSEGA NetLink Adapter MP1.00\r\nOK\r\n"), "SEGA NetLink Adapter MP1.00")


class Pairs(unittest.TestCase):
    def test_good_bad_and_lost(self):
        t = [0.0]
        a, b, c = b"A" * 8, b"B" * 8, b"C" * 8
        pr = sb.DgPairs(5, a, [a, b, c], lambda: t[0], n=10, every=0.0)
        for _ in range(10):
            for hid, body in pr.due(t[0]):
                t[0] += 0.01
                if hid == b:
                    if body[13] % 3 == 0:
                        body = body[:20] + bytes([body[20] ^ 1]) + body[21:]      # garbled on the way back
                    pr.echo_in(hid, body, t[0])                                     # c never answers
        t[0] += sb.DG_PAIR_WAIT_S
        self.assertTrue(pr.done(t[0]))
        rb, rc = pr.result(b, t[0]), pr.result(c, t[0])
        self.assertEqual((rb["sent"], rb["good"], rb["bad"], rb["lost"], rb["verdict"]), (10, 6, 4, 0, sb.DG_BAD))
        self.assertEqual((rc["good"], rc["lost"], rc["verdict"]), (0, 10, sb.DG_FAIL))
        self.assertAlmostEqual(rb["rtt_ms"], 10.0, 3)


class Relay(unittest.TestCase):
    def test_resent_until_acked_and_taken_once(self):
        t = [0.0]
        sent = []
        r = sb.DgRelay(lambda hid, m: sent.append((hid, m)), lambda: t[0])
        r.post(b"H" * 8, dict(op="res", run=1))
        t[0] += sb.DG_RESEND_S
        r.tick(t[0])
        self.assertEqual(len(sent), 2)
        other = sb.DgRelay(lambda hid, m: sent.append(("back", m)), lambda: t[0])
        self.assertIsNotNone(other.on_msg(b"A" * 8, sent[0][1]))
        self.assertIsNone(other.on_msg(b"A" * 8, sent[1][1]))           # the resend: acked, not taken again
        r.on_msg(b"H" * 8, sent[-1][1])                                   # its ack
        t[0] += 5
        n = len(sent)
        r.tick(t[0])
        self.assertEqual(len(sent), n)


class Table(unittest.TestCase):
    def test_plain_words_and_the_screen_size(self):
        sp = {"Fastest": dict(verdict=sb.DG_BAD), "Faster": dict(verdict=sb.DG_OK, rtt_ms=84.2, rate=28800),
              "Fast": dict(verdict=sb.DG_OK, rtt_ms=86), "Standard": dict(verdict=sb.DG_OK, rtt_ms=101)}
        players = [dict(name="PLAYER%d" % i, facts=dict(video="NTSC", modem="SEGA NetLink Adapter MP1.00"),
                        speeds=sp) for i in range(8)]
        pairs = [("PLAYER0", "PLAYER%d" % i, dict(rtt_ms=40.4, jitter_ms=3, lost=0, verdict=sb.DG_OK))
                 for i in range(1, 8)]
        rows = sb.dg_table(players, pairs, "Testing")
        self.assertLessEqual(len(rows), 24)
        self.assertTrue(all(len(t) <= 40 for _, t in rows), rows)
        text = "\n".join(t for _, t in rows)
        for word in ("DTE", "divisor", "V.32", "bis", "baud"):
            self.assertNotIn(word, text)
        self.assertIn("PLAYER0 BAD     ok 84   ok 86   ok 101", text)
        self.assertIn(" auto Faster best Faster 28800", text)
        self.assertIn("more on the helper's log", text)


class PaintSim:
    """The paint test on a console (linktest/paint.c): START, GO, then a run at a time, its pad up and the run's bundle
    down, the picture from the bundles (PaintModel) and its report sent as pads (pt_local)."""

    def __init__(self, links, clock, me, desync=None, quit_early=False):
        self.L, self.clock, self.me, self.desync, self.quit_early = links, clock, me, desync, quit_early
        self.buf, self.model, self.run, self.sent = bytearray(), None, 0, -1
        self.mine, self.done_t, self.t0, self.waits, self.auto = bytes(sb.PT_REP), None, None, 0, False
        self.rng = random.Random(me)

    def deliver(self, data):
        self.buf.extend(data)
        return True

    def step(self):
        ls = self.L.ls
        if self.model is None:
            if not (ls.pending and ls.game == sb.PAINT_MATCH):
                return
            seed, seed2 = struct.unpack(">I", ls.pending[6:10])[0], struct.unpack(">I", ls.pending[-4:])[0]
            self.model = sb.PaintModel((seed >> 8) & 0xFF, seed2)
            self.parser, self.auto, self.t0 = sb.LsDownParser(self.model.seats, 2), bool(seed2 & 1), self.clock()
            ls.go(sb.PAINT_MATCH)
        if self.done_t is not None:
            return
        for _ in range(64):
            if self.sent < self.run:
                b = sb.pt_auto(self.model.seed, self.me, self.run) if self.auto else \
                    (1 << self.rng.randrange(15) if self.rng.random() < 0.3 else 0)
                ls.from_saturn(sb.ls_up(self.run, sb.pt_local(self.model, self.run, b, self.mine), width=2))
                self.sent = self.run
            rows = self.parser.feed(bytes(self.buf))
            self.buf.clear()
            self.rows = getattr(self, "rows", []) + [r for _, r in rows]
            if len(self.rows) <= self.run:
                self.waits += 1
                return
            row = self.rows[self.run]
            was = self.model.frozen_run
            self.model.row(self.run, [int.from_bytes(row[2 * i:2 * i + 2], "big") for i in range(self.model.seats)])
            if self.desync is not None and self.run == self.desync:
                self.model.press(self.run, 0, 0)            # this console alone saw one more press
            if was is None and self.model.frozen_run is not None:
                fields = int(round((self.clock() - self.t0) * 60))
                self.mine = sb.pt_report_bytes(self.model.crc, fields, self.waits)
            self.run += 1
            if self.model.done or (self.quit_early and self.run > 40):
                self.done_t = self.clock()
                return


class Harness:
    """A helper's LinkTest with a FakeDisc on its call: the call comes up when the disc dials, ends when it hangs up.
    LAB_PAINT takes it to the paint test (PaintSim) and back to the stream after it."""

    def __init__(self, links, clock, cfg=None, desync=None, quit_early=False):
        self.L, self.clock = links, clock
        self.disc = FakeDisc(clock, dict(dict(redial_s=3.0, delay_s=0.02), **(cfg or {})), sb)
        self.disc.connect_at = None             # it dials once the room's start reaches it
        self.lt = sb.LinkTest(links, clock)
        self.lt.deliver = self._deliver
        links.lt = self.lt
        links.diag.lt = self.lt
        links.ls = sb.Lockstep(links)
        self.sim = lambda: PaintSim(links, clock, int.from_bytes(links.hid[:4], "big"), desync, quit_early)
        self.paint = self.sim()
        links.ls.deliver = self.paint.deliver
        self.painting = self.painted = False
        self.paint_seen = self.paint_taken = self.paints = 0
        self.shows = []

    def _deliver(self, pkt):
        if not self.disc.connected:
            return False
        mins = dict(sb.LT_MIN)
        mins.update(sb.LAB_MIN)
        for sync, head, _ in sb.LtParser(mins).feed(pkt):
            if sync == sb.LT_CTRL and head[:1] == bytes([sb.LAB_PAINT]):
                self.paint_seen += 1
            if sync == sb.LT_CTRL and head[:1] == bytes([sb.LAB_SHOW]):
                n, o, lines = head[5], 6, []
                for _ in range(n):
                    lines.append(bytes(head[o + 2:o + 2 + head[o + 1]]).decode())
                    o += 2 + head[o + 1]
                self.shows.append(lines)
        self.disc.feed(pkt)
        return True

    def load(self):
        self.disc.connect_at = self.clock()

    def start(self):
        con = self.L.diag.con
        self.lt.from_saturn(sb.lt_pack(sb.LT_CTRL, bytes([sb.LAB_START]) + struct.pack(">I", con.session), 0))

    def pump(self):
        d = self.disc
        if self.paint_seen > self.paint_taken and not self.painting:     # its HELLO on the paint test
            self.painting, self.paint_taken, self.paints = True, self.paint_seen, self.paints + 1
            if self.paints > 1:
                self.paint = self.sim()
                self.L.ls.deliver = self.paint.deliver
            self.lt.end(sb.REATTACHED_LT)
            self.L.set_local(game=sb.PAINT_MATCH, where=sb.W_SWITCHBOARD)
        if self.painting:
            self.paint.step()
            if self.paint.done_t is not None and self.clock() - self.paint.done_t >= 3.0:
                self.painting, self.painted = False, True               # its HELLO and LT_GO on the test again
                self.paint_taken = self.paint_seen
                if self.L.ls.active:
                    self.L.ls.end("our Saturn re-attached")
                self.L.set_local(game=LT, where=sb.W_SWITCHBOARD)
                self.lt.begin(lw.go_body(d.cfg["connect"], b"\\N3W2", d.cfg["caps"], b"261217-abcdef0"))
            return
        if not d.connected and d.connect_at is not None and self.clock() >= d.connect_at:
            d.on_connected()
            self.L.set_local(game=LT, where=sb.W_SWITCHBOARD)
            self.L.set_present(True)
            go = lw.go_body(d.cfg["connect"], b"\\N3W2", d.cfg["caps"], b"261217-abcdef0")
            self.lt.begin(go)
        d.tick()
        out = d.take()
        if out and d.connected:
            self.lt.from_saturn(out)
        if d.connected and d.want_close and not d.out:
            d.on_closed()
            self.lt.end("the disc hung up")
            self.L.set_present(False)


class RoomRun(test_rooms.Rooms):
    def setUp(self):
        super().setUp()
        self.h = []
        self._fields = sb.DG_LINE_FIELDS
        sb.DG_LINE_FIELDS = 120
        self.addCleanup(setattr, sb, "DG_LINE_FIELDS", self._fields)

    def step(self, dt=0.25, skip=()):
        super().step(dt, skip)
        for h in self.h:
            h.pump()

    def room(self, cfgs, lite=()):
        names = ["A", "B", "C"][:len(cfgs) + len(lite)]
        ls = self.group(*names, games={LT: "AETHER ONLINE DIAGNOSTICS TOOL", 0xAEE297A9: "SATURN BOMBERMAN"})
        for l in ls:
            if l.name in lite:              # a Lite disc sends no list: its helper is plain
                l.games_source = lambda: (1, [], True)
                l._info_all()
        for l in ls:
            for p in l.peers.values():
                p.games_asked = 0
        self.advance(sb.GAMES_ASK_S + 2)
        self.h = [Harness(l, self.clock, cfgs[i]) for i, l in enumerate(ls) if l.name not in lite]
        a = ls[0]
        a.rooms.create()
        a.rooms.set_game(LT, "AETHER ONLINE DIAGNOSTICS TOOL")
        self.advance(2.5)
        rid = self.room_of(ls[1], a).rid
        for l in ls[1:]:
            l.rooms.join(rid)
            self.advance(1.0)
        self.until(lambda: len(a.rooms.room().members) == len(ls), 10, "everyone in the room")
        return ls

    def test_every_console_runs_it_and_the_host_shows_one_table(self):
        a, b, c = self.room([dict(garble=(2,)), dict(fast_ok=False)], lite=("C",))
        self.assertEqual(a.rooms.start(), (0, 2))
        self.until(lambda: a.diag.active() and b.diag.active(), 10, "the start reaches both helpers")
        self.assertFalse(c.diag.active())
        news = [r.news[1] for r in [a.rooms.room()]]
        self.assertIn("C can't run the test (old disc)", news[0])
        for h in self.h:
            h.load()
        self.until(lambda: all(p["state"] == "ready" for p in a.diag.players.values()), 30, "both consoles ready")
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        self.assertIn("2 of 2 ready: press START to test", self.h[0].shows[-1])
        self.assertIn("Waiting for the host to start", self.h[1].shows[-1])
        self.h[1].start()                       # a member's START does nothing
        self.advance(2)
        self.assertFalse(a.diag.go)
        a.diag.plan.check = "always"            # the 4-speed check even for a plan at Standard
        self.h[0].start()
        self.until(lambda: all(len(a.diag.players[l.hid]["speeds"]) == 4 for l in (a, b)), 400, "every speed")
        self.until(lambda: len(a.diag.pair_res) == 2, 60, "both pairs")
        sa, sb_ = a.diag.players[a.hid]["speeds"], a.diag.players[b.hid]["speeds"]
        self.assertEqual([sa[n]["verdict"] for n in SPEEDS], [sb.DG_BAD, sb.DG_OK, sb.DG_OK, sb.DG_OK])
        self.assertEqual([sb_[n]["verdict"] for n in SPEEDS], [sb.DG_NO, sb.DG_NO, sb.DG_NO, sb.DG_OK])
        self.assertGreater(sa["Fastest"]["up_bad"], 0)
        self.assertGreater(sa["Fastest"]["down_bad"], 0)
        self.assertEqual(a.diag.players[a.hid]["facts"]["video"], "NTSC")
        for r in a.diag.pair_res.values():
            self.assertEqual((r["sent"], r["good"], r["bad"], r["lost"]), (sb.DG_PAIR_N, sb.DG_PAIR_N, 0, 0))
        self.advance(3)
        shown = "\n".join(self.h[0].shows[-1])
        self.assertIn("A       BAD     ok", shown)
        self.assertIn(" auto Faster", shown)
        self.assertIn("B       no      no      no      ok", shown)
        self.assertIn(" auto Standard", shown)
        self.assertIn("A-B", shown)
        self.assertIn("auto Standard", "\n".join(self.h[1].shows[-1]))      # the host's table on B's screen too
        self.assertEqual(b.rooms.room().members, a.rooms.room().members)     # nobody lost a seat to a redial

    def test_a_console_already_on_the_disc_joins_on_its_call(self):
        """A player who booted the disc before the host started (or stayed on it from the last run) is in the run on
        the call it has: no second LT_GO comes."""
        a, b = self.room([{}, {}])
        for h in self.h:
            h.load()
        self.until(lambda: all(h.lt.active for h in self.h), 20, "both on the disc")
        a.rooms.start()
        self.until(lambda: all(p["state"] == "ready" for p in a.diag.players.values()) and
                   len(a.diag.players) == 2, 30, "both IDENTed on their calls")

    def test_the_host_leaving_ends_it_for_the_room(self):
        a, b = self.room([{}, {}])
        a.rooms.start()
        self.until(lambda: a.diag.active() and b.diag.active(), 10, "started")
        for h in self.h:
            h.load()
        self.until(lambda: a.rooms.room().phase == sb.PH_PLAYING, 30, "playing")
        a.diag.left()
        self.until(lambda: a.rooms.room().phase == sb.PH_IDLE, 10, "the room is back")
        self.until(lambda: not b.diag.active(), 10, "B's run ends too")


class FromTheRoom(RoomRun):
    """The room's Run connection test: every member's switchboard runs it in place (a Lite disc's too), the speeds go
    by themselves, then the paint test on the real lockstep path, and the room's game comes back after."""
    BM = 0xAEE297A9

    def setUp(self):
        super().setUp()
        for k, v in (("PT_RUNS", 240), ("PT_CUTOFF", 60)):
            self.addCleanup(setattr, sb, k, getattr(sb, k))
            setattr(sb, k, v)

    def test_room(self, lite=(), old=(), desync=None, quit_early=()):
        names = ["A", "B", "C"][:3 if old else 2]
        ls = self.group(*names, games={self.BM: "SATURN BOMBERMAN"})
        for l in ls:
            if l.name in lite:              # a Lite disc sends no list: its helper is plain
                l.games_source = lambda: (1, [], True)
            l.conntest = l.name not in old  # an older switchboard cannot run it
            l._info_all()
        self.advance(sb.GAMES_ASK_S + 2)
        self.h = [Harness(l, self.clock, desync=desync if l.name == "B" else None, quit_early=l.name in quit_early)
                  for l in ls if l.name not in old]
        a = ls[0]
        a.rooms.create()
        a.rooms.set_game(self.BM, "SATURN BOMBERMAN")
        self.advance(2.5)
        for l in ls[1:]:
            l.rooms.join(self.room_of(l, a).rid)
            self.advance(1.0)
        self.until(lambda: len(a.rooms.room().members) == len(ls), 10, "everyone in the room")
        return ls

    def run_it(self, a, auto=False):
        self.assertEqual(a.rooms.run_test(auto), (0, len(self.h)))
        self.until(lambda: all(h.L.diag.active() for h in self.h), 20, "the start reaches every console's helper")
        self.assertTrue(all(h.L.diag.wants_console() for h in self.h))     # its switchboard is told: LOAD
        for h in self.h:
            h.load()
        self.until(lambda: a.diag.go, 60, "it goes by itself once every console is ready")
        self.until(lambda: a.diag.paint_res is not None, 900, "the paint test's result")
        self.advance(4)
        return a.diag.paint_res

    def test_a_lite_console_runs_it_and_every_picture_is_the_same(self):
        a, b = self.test_room(lite=("B",))
        self.assertTrue(a.rooms.has_game(b.hid, LT))
        v = self.run_it(a)
        self.assertTrue(v["identical"], v)
        self.assertEqual([r["name"] for r in v["rows"]], ["A", "B"])
        self.assertTrue(all(r["same"] and r["secs"] > 0 for r in v["rows"]))
        self.assertIsNotNone(v["delay"])
        for h in self.h:
            self.assertTrue(h.painted)
            self.assertEqual(h.paint.model.crc, v["crc"])
            shown = "\n".join(h.shows[-1])
            self.assertIn("Picture identical on all consoles: yes", shown)
            self.assertIn("Input delay", shown)
            self.assertIn("back to the room", shown)
        a.diag.left()
        self.until(lambda: a.rooms.room().phase == sb.PH_IDLE, 10, "the room is back")
        self.assertEqual(a.rooms.room().game, self.BM)              # its game, as before the test

    def test_a_desynced_console_says_no(self):
        a, b = self.test_room(desync=100)
        v = self.run_it(a)
        self.assertFalse(v["identical"])
        self.assertEqual([r["same"] for r in v["rows"]], [True, False])
        self.assertIn("Picture identical on all consoles: no", "\n".join(self.h[0].shows[-1]))

    def test_auto_mash_is_the_seeds_pattern(self):
        a, b = self.test_room()
        v = self.run_it(a, auto=True)
        self.assertTrue(v["identical"])
        for h in self.h:
            self.assertTrue(h.paint.auto)
            self.assertEqual(h.paint.model.seed & 1, 1)

    def test_a_plan_redials_each_run_and_picks_the_sync_per_run(self):
        """Speeds x edge/adaptive: four runs, each console's call at the run's speed first (B's modem refuses the
        faster speeds: it plays those runs at Standard and the table says so), host-bundled then edge though only B's
        helper defaults to edge, every 10 s a snapshot, one table on every TV and the helper's page."""
        a, b = self.test_room()
        a.sync, b.sync = "host", "edge"
        self.h[1].disc.cfg["fast_ok"] = False
        sessions, dials = [], []
        for h in self.h:
            def rec(*args, _o=h.L.ls._begin, _l=h.L, **kw):
                if args[1] == sb.PAINT_MATCH:
                    sessions.append((_l.name, kw.get("edge")))
                return _o(*args, **kw)
            h.L.ls._begin = rec
        start = sb.DgConsole._start

        def rec_start(con, step):
            if step.get("run") is not None:
                dials.append((con.diag.L.name, step["run"], step["speed"]))
            return start(con, step)
        snap = sb.DG_SNAP_S
        sb.DG_SNAP_S = 0.25
        self.addCleanup(setattr, sb, "DG_SNAP_S", snap)
        with unittest.mock.patch.object(sb.DgConsole, "_start", rec_start):
            self.assertEqual(a.rooms.run_test(True, 1, 1), (0, 2))
            self.until(lambda: all(h.L.diag.active() for h in self.h), 20, "started")
            for h in self.h:
                h.load()
            self.until(lambda: a.diag.stage == "over", 3000, "every run")
            self.advance(4)
        runs = a.diag.runs
        self.assertEqual(len(runs), 4)
        self.assertTrue(all(r["v"]["identical"] for r in runs), [r["v"] for r in runs])
        self.assertEqual([r["speeds"][b.hid.hex()] for r in runs], ["Standard"] * 4)
        self.assertEqual([r["speeds"][a.hid.hex()] for r in runs], ["Standard", "Fastest", "Standard", "Fastest"])
        self.assertEqual(dials, [("A", 1, "Fastest"), ("A", 2, "Standard"), ("A", 3, "Fastest")])   # B never moves
        self.assertEqual([e for n, e in sessions if n == "A"], [False, False, True, True])
        self.assertEqual([e for n, e in sessions if n == "B"], [False, False, True, True])
        self.assertTrue(all(r["v"]["snaps"] for r in runs), [len(r["v"]["snaps"]) for r in runs])
        for h in self.h:
            shown = "\n".join(h.shows[-1])
            self.assertIn("PAINT TESTS: Speeds x edge/adaptive", shown)
            self.assertIn("All runs done", shown)
            self.assertIn("2 Fastest, adaptive: same picture yes", shown)
            self.assertIn("4 Fastest, edge: same picture yes", shown)
            self.assertIn("B played at Standard", shown)
            self.assertIn("back to the room", shown)
        page = "\n".join(a.rooms.view()["room"]["diag"])
        self.assertIn("run 4 at", page)
        self.assertIn("All runs done", page)

    def test_sync_methods_fixed_holds_the_delay_and_breaks_is_the_rooms_mode(self):
        a, b = self.test_room()
        seen = []
        orig = a.ls.configure_room
        a.ls.configure_room = lambda cfg: (seen.append((cfg.get("sync"), cfg.get("dmode"), cfg.get("fixed"))),
                                           orig(cfg))[1]
        held, start = [], a.ls._edge_start
        a.ls._edge_start = lambda d: (held.append(a.ls.game_fixed), start(d))[1]
        self.assertEqual(a.rooms.run_test(True, 2, 1), (0, 2))
        self.until(lambda: all(h.L.diag.active() for h in self.h), 20, "started")
        for h in self.h:
            h.load()
        self.until(lambda: a.diag.stage == "over", 3000, "every run")
        n = a.diag.runs[1]["n"]
        self.assertEqual(n, max(a.diag.runs[0]["v"]["delays"]))        # fixed at what adaptive settled on
        self.assertEqual(seen, [("host", sb.DM_ADAPTIVE, None), ("host", sb.DM_FIXED, n), ("host", sb.DM_BREAKS, None),
                                ("edge", sb.DM_ADAPTIVE, None)])
        self.assertEqual(held, [None, n, None, None])                 # the lockstep host holds it there
        self.assertEqual(a.diag.runs[1]["v"]["delays"], [n])
        self.assertTrue(all(r["v"]["identical"] for r in a.diag.runs))

    def test_the_room_and_the_page_pick_the_plan(self):
        a, b = self.test_room()
        self.assertEqual(a.rooms.run_test(True, 9), (sb.E_BAD_BODY, 0))
        self.assertEqual(a.rooms.run_test(True, 2, 1)[0], 0)
        r = a.rooms.room()
        self.assertEqual((r.test_plan, r.test_units, r.test_auto), (2, 1, True))

    def test_an_older_disc_is_left_out_and_said_so(self):
        a, b, c = self.test_room(old=("C",))
        self.assertFalse(a.rooms.has_game(c.hid, LT))
        self.assertEqual(a.rooms.run_test(), (0, 2))
        self.assertIn("C can't run the test (old disc)", a.rooms.room().news[1])

    def test_a_console_that_stops_painting_is_no_report(self):
        a, b = self.test_room(quit_early=("B",))
        v = self.run_it(a)
        self.assertFalse(v["identical"])
        self.assertIsNone(v["rows"][1]["crc"])


class InPlace(test_rooms.Rooms):
    """At the helper's call: a switchboard that says CAP_CONNTEST is sent LOAD of the test when its room starts it;
    its diagnostics program's HELLO on the test or on the paint test is not leaving it, its own game's is."""
    BM = 0xAEE297A9
    DISC = 0x5F | sb.CAP_ROOMS | sb.CAP_MENU_RETURN

    def helper(self, l):
        pf = os.path.join(self.dir, l.name + ".txt")
        with open(pf, "w") as f:
            f.write(l.name + "\n")
        return sb.Helper(pf, links=l, clock=self.clock)

    def hello(self, h, call, game, caps):
        body = bytes([5]) + struct.pack(">I", caps) + struct.pack(">I", game) + bytes([2]) + b"SB"
        return sb.Decoder().feed(h.handle(call, sb.T_HELLO, 1, body))[0][0]

    def poll(self, h, call):
        return sb.Decoder().feed(h.handle(call, sb.T_POLL, 2, bytes([0, 0])))[0]

    def test_the_room_start_loads_the_test_in_place(self):
        a, b = self.group("A", "B", games={self.BM: "SATURN BOMBERMAN"})
        a.conntest = True
        ha, hb = self.helper(a), self.helper(b)
        ca, cb = ha.new_call(), hb.new_call()
        self.assertEqual(self.hello(ha, ca, self.BM, self.DISC | sb.CAP_CONNTEST), sb.T_WELCOME)
        self.assertEqual(self.hello(hb, cb, self.BM, self.DISC | sb.CAP_CONNTEST), sb.T_WELCOME)
        self.assertTrue(b.conntest)
        a.rooms.create()
        a.rooms.set_game(self.BM, "SATURN BOMBERMAN")
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2 and a.rooms.has_game(b.hid, LT), 10, "B in, in place")
        self.assertEqual(a.rooms.run_test(), (0, 2))
        self.until(lambda: b.diag.active(), 20, "the start reaches B")
        t, _, body = self.poll(hb, cb)
        self.assertEqual((t, struct.unpack(">I", body[:4])[0]), (sb.T_LOAD, LT))
        self.hello(hb, cb, LT, self.DISC | sb.CAP_CONNTEST)                  # its diagnostics program
        self.assertNotEqual(self.poll(hb, cb)[0], sb.T_LOAD)
        b.diag.con.idented = b.diag.con.joined = True                        # it IDENTed
        self.hello(hb, cb, sb.PAINT_MATCH, self.DISC | sb.CAP_CONNTEST)      # the paint test: still in the run
        self.assertIsNotNone(b.diag.con)
        b.diag.con.call_closed(sb.REATTACHED_LT)                             # its switchboard's re-attach ends the stream
        self.hello(hb, cb, self.BM, self.DISC | sb.CAP_CONNTEST)            # back on its game: it left
        self.assertIsNone(b.diag.con)
        self.assertNotEqual(self.poll(hb, cb)[0], sb.T_LOAD)                 # and is not sent into it again

    def test_a_menu_whose_list_lacks_the_test_is_still_sent_load(self):
        """Hardware 12-18: a console sitting in its Aether menu was left out of every other plan; the room's start
        refused the test disc because the menu's game list does not name it, while a HELLO would have loaded it."""
        a, b = self.group("A", "B", games={self.BM: "SATURN BOMBERMAN"})
        hb = self.helper(b)
        cb = hb.new_call()
        self.hello(hb, cb, 0, 0x5F | sb.CAP_LOADS_DISCS | sb.CAP_ROOMS)
        hb.client_games = {self.BM: "SATURN BOMBERMAN"}
        b.diag.begin(9, a.hid, [a.hid, b.hid])
        b.want = LT
        hb._partner_pick(LT, "the room's start")
        self.assertEqual(hb.load, (LT, sb.LOAD_PARTNER))
        hb.load = None
        hb._partner_pick(0x12345678, "the room's start")                     # any other disc still needs the list
        self.assertIsNone(hb.load)

    def test_a_switchboard_without_it_is_not_sent_load(self):
        a, b = self.group("A", "B", games={self.BM: "SATURN BOMBERMAN"})
        hb = self.helper(b)
        cb = hb.new_call()
        self.hello(hb, cb, self.BM, self.DISC)
        self.assertFalse(b.conntest)
        b.diag.begin(9, a.hid, [a.hid, b.hid])
        b.want = LT
        hb._partner_pick(LT, "test")
        self.assertIsNone(hb.load)


class Seat(test_rooms.Rooms):
    def test_a_redial_away_past_the_lobby_limit_keeps_the_seat(self):
        """A speed the modem refuses is a dial, a 10 s wait and a standard dial: well over a minute away. The run's
        console keeps its lobby place and room seat however long its redials take while the run goes on."""
        a, b = self.group("A", "B")
        a.rooms.create()
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 10, "joined")
        b.diag.begin(77, a.hid, [a.hid, b.hid])
        b.diag.con = sb.DgConsole(b.diag, sb.LinkTest(b, self.clock), 77)
        b.diag.con.go, b.diag.con.queue = True, [dict(probe=sb.LAB_DIAL)]
        b.saturn_bye = True                 # a DIAL hangs up with a BYE: no reconnect hold
        b.set_present(False)
        self.advance(sb.LOAD_HOLD_S + 30)
        self.assertTrue(b.in_lobby)
        self.assertIn(b.hid, a.rooms.room().members)
        b.diag.end("done")
        self.advance(sb.GONE_LEAVE_S + 30)
        self.assertFalse(b.in_lobby)


if __name__ == "__main__":
    unittest.main()
