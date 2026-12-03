#!/usr/bin/env python3
"""The library's pure logic against the helper's own code (online/sbhelper/sbhelper.py), and the built disc's layout.

  python test_hook.py            (needs Docker with the switchboard-build image for the host compiler)

host_test.c is built from run.h, chan.h and ls12.h with the image's gcc and driven line by line. Codec cases feed it
the helper's encoders; the session cases run two consoles (the C logic, as lib.c runs it) through the helper's real
LsRelay and LsFeed on one virtual clock and check every pair XBExchangeGameData returns on both consoles: master's and
slave's packet k - LIB_Q (before that, both sides' packet 0: XBLIBNET's prefill, glue/lockstep.c), whole, in order,
the same on both. Faults: up packets lost on the line (the helper plays the
run as the run before), a delay raised and lowered (bundles repeated, pad frames left out), down bytes lost (the
helper goes back). Each mutant (a one-line change to those headers) must fail at least one case. The layout case reads
the built disc when mkwc2.py has made it (WC2_DISC, WC2_RC2, WC2_SWB; skipped otherwise)."""

import hashlib
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "sbhelper"))
import sbhelper as sb  # noqa: E402

IMAGE = os.environ.get("SB_BUILD_IMAGE", "switchboard-build")
SRC = ("host_test.c", "run.h", "chan.h", "ls12.h")
W = sb.LS_TRANSPORT
Q = 8                   # lib.c LIB_Q
FIELD = 1 / 60.0


class Host:
    """host_test.c built in a scratch copy of SRC (a mutant: one replacement in one file) and run in the image."""

    def __init__(self, mutant=None):
        self.dir = tempfile.mkdtemp(prefix="wc2ht_")
        for f in SRC:
            shutil.copy(HERE / f, self.dir)
        if mutant:
            f, a, b = mutant
            p = Path(self.dir) / f
            s = p.read_text()
            assert s.count(a) == 1, (f, a)
            p.write_text(s.replace(a, b))
        self.p = subprocess.Popen(
            ["docker", "run", "-i", "--rm", "-v", "%s:/w" % self.dir, "-w", "/w", IMAGE, "sh", "-c",
             "gcc -O1 -Wall -Wextra -Wno-unused-parameter -o /tmp/ht host_test.c && exec /tmp/ht"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
            env=dict(os.environ, MSYS_NO_PATHCONV="1"))

    def __call__(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        out = self.p.stdout.readline()
        if not out:
            raise RuntimeError("host_test ended at: " + line)
        return out.rstrip("\n")

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(30)
        except Exception:
            self.p.kill()
        shutil.rmtree(self.dir, ignore_errors=True)


def h(b):
    return bytes(b).hex()


def kv(line):
    p = line.split()
    return dict((p[i], int(p[i + 1])) for i in range(0, len(p) - 1, 2))


def glue_pkt(c, k, rnd):
    """A packet as RC2's glue builds it: tag (its exchange count), pad_a, pad_b, kind 0x40-0x6F, info, check. Most are
    the game's idle stream slices (kind NET, 8 bytes of 0x00 padding: wc2_net.h), in stretches of 40, as in a quiet
    stretch of play; the rest random."""
    if (k // 40) % 2:
        return struct.pack(">HHHBBI", k & 0xFFFF, 0, 0, 0x60, rnd.getrandbits(8), 0)
    return struct.pack(">HHHBBI", k & 0xFFFF, rnd.getrandbits(16), rnd.getrandbits(16), rnd.choice((0x60, 0x61, 0x42,
                       0x43, 0x48, 0x4F, 0x53, 0x41, 0x6A)), rnd.getrandbits(8), rnd.getrandbits(32))


# ---------------------------------------------------------------------------------------------------- codec ---

def case_bundles(H):
    """The helper's bundles for console 0 (own slot left out, as LsFeed.out sends them), spans, a rate and a reset."""
    rnd = random.Random(3)
    H("init 0")
    prev = bytes(2 * W)
    for f in range(40):
        cur = bytes(W) + bytes(rnd.getrandbits(8) for _ in range(W)) if f % 3 else prev
        H("setrun 0 %d" % f)
        H("rx 0 " + h(sb.ls_down(f, prev, cur, W)))
        assert H("row 0 %d" % f) == "%s %s" % (h(cur[:W]), h(cur[W:])), f
        prev = cur
    st = kv(H("state 0"))
    assert (st["rx_next"], st["rx_bad"], st["seen"]) == (40, 0, 2), st
    H("rx 0 " + h(sb.ls_span(40, 0)))
    H("rx 0 " + h(sb.ls_rate(40, 1)))
    st = kv(H("state 0"))
    assert (st["v2"], st["v3"], st["every"]) == (1, 1, 1), st
    bad = bytearray(sb.ls_down(40, prev, bytes(W) + bytes([7] * W), W))
    bad[-1] ^= 0x55
    H("rx 0 " + h(bad))
    assert kv(H("state 0"))["rx_bad"] == 1
    H("rx 0 " + h(sb.ls_pad_reset(sb.ls_reset())))
    assert kv(H("state 0"))["reset"] == 1


def case_packets(H):
    """Our up packets parse with the helper's own parser at LS_TRANSPORT: A5, then A6 after a span of 0, then A4 with
    LEAD (it takes RESET) after a rate; the slot is the channel's."""
    H("init 1")
    up, out = sb.LsUpParser(W), []
    for r in range(3):
        H("rx 1 " + h(sb.ls_down(r, bytes(2 * W), bytes(2 * W), W)))
    pkt = H("begin 1 0").split()[0]
    out += up.feed(bytes.fromhex(pkt))
    assert out and out[-1][0] == 0 and out[-1][3] is None and pkt[:2] == "a5", (pkt, out)
    assert out[-1][2] == 0, out         # run % 4 == 0: no hash (the helper's compare would see false desyncs)
    H("end 1 0")
    H("rx 1 " + h(sb.ls_span(3, 0)))
    pkt = H("begin 1 0").split()[0]
    assert pkt[:2] == "a6", pkt
    H("end 1 0")
    H("rx 1 " + h(sb.ls_rate(3, 1)))
    pkt = H("begin 1 0").split()[0]
    got = up.feed(bytes.fromhex(pkt))
    assert pkt[:2] == "a4" and len(bytes.fromhex(pkt)) == 17 and got[0][3] & sb.LS_LEAD_RESET, (pkt, got)
    slot = got[0][1].to_bytes(W, "big")
    assert slot[5] == 0x7E and slot[0] == 2 and got[0][2] & sb.LS_VALID and got[0][0] == 2, (slot.hex(), got)
    assert up.bad == 0


def case_seat(H):
    """The seat comes from the bundles: only the other console's slot changes in ours; a watcher sees both."""
    for c, other in ((0, 1), (1, 0)):
        H("init %d" % c)
        prev = bytes(2 * W)
        for f in range(9):
            cur = bytearray(2 * W)
            cur[other * W:other * W + W] = bytes([f + 1] + [0] * 4 + [0x7E] + [0] * 6)
            H("rx %d %s" % (c, h(sb.ls_down(f, prev, bytes(cur), W))))
            prev = bytes(cur)
            assert kv(H("state %d" % c))["seat"] == (2 if f < 7 else c), (c, f)
    H("init 0")
    prev = bytes(2 * W)
    for f in range(3):
        cur = bytes([f + 1] * (2 * W))
        H("rx 0 " + h(sb.ls_down(f, prev, cur, W)))
        prev = cur
    assert kv(H("state 0"))["seat"] == 3


# ------------------------------------------------------------------------------------------------- channel ---

def slot_of(pkt, ack, nak=0):
    return pkt[1:2] + pkt[2:6] + bytes([pkt[6] | (0x80 if nak else 0), pkt[7]]) + pkt[8:12] + bytes([ack & 0xFF])


def case_channel(H):
    """In order only: a repeat is dropped, one ahead sets NAK until the missing one comes; an ack moves on; a NAK
    sends again from the ack; a silent loss is sent again after twice the longest ack; the pair is master's first."""
    rnd = random.Random(5)
    H("init 0")
    P = [glue_pkt(1, k, rnd) for k in range(6)]
    run = 100
    H("peer 0 %d %s" % (run, h(slot_of(P[0], 0))))
    H("peer 0 %d %s" % (run, h(slot_of(P[0], 0))))           # a repeat
    H("peer 0 %d %s" % (run, h(slot_of(P[2], 0))))           # 1 missing
    st = kv(H("chan 0"))
    assert (st["exp"], st["dups"], st["gaps"], st["nak"]) == (1, 1, 1, 1), st
    assert H("slot 0 %d" % run)[10:12] == "fe"                # hello with NAK: kind 7E | 80
    H("peer 0 %d %s" % (run, h(slot_of(P[1], 0))))
    H("peer 0 %d %s" % (run, h(slot_of(P[2], 0))))
    st = kv(H("chan 0"))
    assert (st["exp"], st["nak"]) == (3, 0), st
    mine = [glue_pkt(0, k, rnd) for k in range(6)]
    for p in mine:
        H("put 0 " + h(p))
    sent = [bytes.fromhex(H("slot 0 %d" % (run + 1 + k))) for k in range(6)]
    assert [s[0] for s in sent] == list(range(6)) and sent[0][11] == 3 and sent[0][1:5] == mine[0][2:6], sent[0]
    assert H("pair 0 1 1") == "%s %s" % (h(mine[1]), h(P[1])) and H("pair 0 2 0") == "%s %s" % (h(P[2]), h(mine[2]))
    H("peer 0 %d %s" % (run + 9, h(slot_of(P[3], 4, nak=1))))     # acks 0-3, then a NAK: back to 4
    st = kv(H("chan 0"))
    assert (st["acked"], st["next_tx"], st["rewinds"]) == (4, 4, 1), st
    assert bytes.fromhex(H("slot 0 %d" % (run + 10)))[0] == 4
    lat = kv(H("chan 0"))["lat"]
    for r in range(run + 11, run + 11 + 2 * lat + 12):            # nothing more: a silent go-back to 5
        H("slot 0 %d" % r)
    st = kv(H("chan 0"))
    assert st["rewinds"] == 2 and st["acked"] == 4, st


# ------------------------------------------------------------------------------------------------- session ---

class Session:
    """Two consoles (the C logic as lib.c runs it) and the helper's relay and feeds, on one virtual clock."""

    def __init__(self, H, n, seed=1, delay=6, drop_up=(), delays=(), drop_down=(), line=0.03, every=2, leave=None):
        self.H, self.n, self.rnd = H, n, random.Random(seed)
        self.t = 1000.0
        clock = lambda: self.t
        self.relay = sb.LsRelay(2, delay, clock, width=W)
        self.feeds = [sb.LsFeed(c, 2, delay, clock, width=W) for c in range(2)]
        self.up = [[] for _ in range(2)]        # (arrival time, bytes) towards the helper
        self.down = [[] for _ in range(2)]      # (arrival time, bytes) towards the Saturn
        self.drop_up, self.delays, self.drop_down = set(drop_up), dict(delays), set(drop_down)
        self.line, self.every = line, every
        self.pkts = [[glue_pkt(c, k, self.rnd) for k in range(n)] for c in range(2)]
        self.pairs = [{}, {}]
        self.ups = [0, 0]
        self.downs = [0, 0]
        self.done = [False, False]
        self.seat = [None, None]
        self.leave = leave                      # (console, exchange): it stops there and the host gives up on its seat
        self.idle = [0, 0]
        self.k = [0, 0]
        self.gone = [None, None]                # the exchange at which a console saw the other leave (lib.c GONE_RUNS)
        for c in range(2):
            H("init %d" % c)
        self.gens = [self.console(c) for c in range(2)]

    def send(self, c, line):
        p = line.split()
        hexs = p[0] if len(p) == 2 else ""
        if not hexs:
            return
        self.ups[c] += 1
        if self.ups[c] in self.drop_up:
            return                              # lost on the way up
        self.up[c].append((self.t + self.line, bytes.fromhex(hexs)))

    def rx(self, c):
        """The bytes that arrived; whether this run's bundle is here (None: nothing arrived)."""
        if not self.down[c] or self.down[c][0][0] > self.t:
            return None
        due = [d for d in self.down[c] if d[0] <= self.t]
        self.down[c] = self.down[c][len(due):]
        return self.H("rx %d %s" % (c, h(b"".join(d[1] for d in due)))) == "ok 1"

    def run_once(self, c, peer):
        H = self.H
        have = self.rx(c)
        self.send(c, H("begin %d 0" % c))
        if not (have or (have is None and H("have %d" % c) == "1")):
            self.send(c, H("stall %d 1" % c))
            t0 = self.t
            while True:
                yield
                if self.rx(c):
                    self.send(c, H("came %d" % c))
                    break
                if self.t - t0 >= 30 * FIELD:
                    t0 = self.t
                    self.send(c, H("stall %d 0" % c))
        H("end %d %d" % (c, peer))
        if self.seat[c] is not None:            # lib.c run_once: after every run, GONE_RUNS idle slots in a row: SYSRES
            self.idle[c] = self.idle[c] + 1 if H("idle %d %d" % (c, peer)) == "1" else 0
            if self.idle[c] >= 30:
                self.gone[c] = self.k[c]
                self.done[c] = True
                while True:
                    yield

    def console(self, c):
        H = self.H
        while True:                             # XBInitXBAND: the seat
            st = kv(H("state %d" % c))
            if st["seat"] != 2:
                break
            yield from self.run_once(c, 0)
        assert st["seat"] in (0, 1), st
        self.seat[c] = st["seat"]
        peer = st["seat"] ^ 1
        for k in range(self.n):                 # XBExchangeGameData, one every `every` fields at most
            self.k[c] = k
            t_next = self.t + self.every * FIELD
            if self.leave and self.leave[0] == c and k == self.leave[1]:
                self.relay.dead.add(c)          # "it plays on as an idle pad" (sbhelper seat_left)
                self.done[c] = True
                while True:
                    yield
            while H("room %d" % c) != "1":
                yield from self.run_once(c, peer)
            H("put %d %s" % (c, h(self.pkts[c][k])))
            yield from self.run_once(c, peer)
            want = max(0, k - Q)                # lib.c x_exchange: before Q, the pair of exchange 0
            while H("ready %d %d" % (c, want)) != "1":
                yield from self.run_once(c, peer)
            self.pairs[c][k] = H("pair %d %d %d" % (c, want, int(self.seat[c] == 0)))
            while self.t < t_next:
                yield
        self.done[c] = True
        while True:                             # the glue goes on calling; nothing more is checked
            yield

    def helper(self):
        for c in range(2):
            due = [d for d in self.up[c] if d[0] <= self.t]
            self.up[c] = [d for d in self.up[c] if d[0] > self.t]
            for _, data in due:
                for fr, pad in self.feeds[c].feed(data):
                    self.relay.put(c, fr, pad)
        for fr in [fr for fr in self.delays if fr <= self.relay.next]:
            self.relay.add_delay(self.delays.pop(fr))
        for fr in self.relay.emit():
            for f in self.feeds:
                f.add(fr, self.relay.bundles[fr])
        for c in range(2):
            data = self.feeds[c].out()
            if data:
                self.downs[c] += 1
                if self.downs[c] in self.drop_down:
                    data = data[:1] + data[2:]  # a byte lost (an overrun)
                self.down[c].append((self.t + self.line, data))

    def play(self, limit_s):
        end = self.t + limit_s
        while self.t < end and not all(self.done):
            self.t += 0.002
            self.helper()
            for g in self.gens:
                next(g)
        return self.t - (end - limit_s)

    def check(self):
        master = self.seat.index(0)
        slave = master ^ 1
        assert all(self.done) and self.gone == [None, None], ("not done", self.gone, [len(p) for p in self.pairs], self.H("chan 0"), self.H("chan 1"))
        for c in range(2):
            for k in range(self.n):
                j = max(0, k - Q)               # XBLIBNET's prefill: copies of each side's first packet
                want = "%s %s" % (h(self.pkts[master][j]), h(self.pkts[slave][j]))
                assert self.pairs[c][k] == want, (c, k, self.pairs[c][k], want)


def case_clean(H):
    """A clean line: 600 exchanges (past a tag's low byte twice), every pair right on both, near the glue's pace."""
    s = Session(H, 320)
    took = s.play(120)
    s.check()
    assert sorted(s.seat) == [0, 1]
    assert took < 320 * 2 * FIELD * 1.3, took
    st = [kv(H("chan %d" % c)) for c in range(2)]
    assert all(x["rewinds"] == 0 and x["gaps"] == 0 for x in st), st
    return took


def case_up_lost(H):
    """Up packets lost: the helper plays each such run as the run before; the gap is asked for again and filled."""
    s = Session(H, 300, seed=2, drop_up=(40, 41, 97, 150, 151, 152, 300, 455))
    s.play(200)
    s.check()
    st = [kv(H("chan %d" % c)) for c in range(2)]
    assert sum(x["rewinds"] for x in st) >= 2 and sum(x["gaps"] for x in st) >= 2, st


def case_delay(H):
    """The host raises the delay (bundles repeated: every slot twice) and lowers it (pad frames left out)."""
    s = Session(H, 300, seed=3, delays={120: 4, 200: 3, 280: -5})
    s.play(200)
    s.check()
    assert sum(kv(H("chan %d" % c))["dups"] for c in range(2)) > 0


def case_peer_gone(H):
    """The other console stops and the host plays its seat as an idle pad: within 30 runs this one sees it left (and
    would reset to its front end); until then every pair was right."""
    s = Session(H, 200, seed=6, leave=(1, 100))
    s.play(120)
    assert s.gone[0] is not None and 100 <= s.gone[0] <= 100 + Q + 2, s.gone
    master = s.seat.index(0)
    for k in range(s.gone[0]):
        j = max(0, k - Q)
        assert s.pairs[0][k] == "%s %s" % (h(s.pkts[master][j]), h(s.pkts[master ^ 1][j])), k


def case_leave(H):
    """R11's leave (switchboard becbe1f, lsnet.h LS_LEAVING) at LS_TRANSPORT, where it cannot ride the slot: once the
    glue's quit is done (XBCloseSession, both consoles past its END barrier; lib.c leave()) every packet says LEAD 0x80,
    and the runs the helper still bundles are stepped through, so the host's stop frame is reached at once. Never
    before the close: the helper idles a leaving console's slot, which would cut the glue's exchanged EXIT short."""
    s = Session(H, 40, seed=8)
    s.play(60)
    s.check()
    assert not any(f.leaving for f in s.feeds), "a leave before the close"
    for c in range(2):
        st = kv(H("state %d" % c))
        assert st["leave"] == 0, st
        pkt = H("leave %d 1" % c).split()[0]                # the close: says it at once
        st2 = kv(H("state %d" % c))
        assert st2["leave"] == 1 and st2["run"] == st["rx_next"], (st, st2)    # every held bundle stepped through
        (got,) = sb.LsUpParser(W).feed(bytes.fromhex(pkt))
        assert got[0] == st2["run"] & 0xFF and got[3] & sb.LS_LEAD_LEAVE and got[3] & sb.LS_LEAD_RESET, got
        s.feeds[c].feed(bytes.fromhex(pkt))
        assert s.feeds[c].leaving, c                        # the helper's own feed takes it as our player leaving
        assert H("leave %d 0" % c) == " .", "nothing new: no packet"
        H("rx %d %s" % (c, h(sb.ls_down(st2["run"], bytes(2 * W), bytes(2 * W), W))))
        pkt = H("leave %d 0" % c).split()[0]                # a bundle came: the next run, still leaving
        (got,) = sb.LsUpParser(W).feed(bytes.fromhex(pkt))
        assert got[0] == (st2["run"] + 1) & 0xFF and got[3] & sb.LS_LEAD_LEAVE, got
        assert kv(H("state %d" % c))["run"] == st2["run"] + 1
    assert sb.LS_LEAD_LEAVE == 0x80


def lib_leave_paths(src):
    """lib.c: after the close, XBHangupModem goes to leave(), which bounds its wait for the helper's RESET (the call
    gone, or LEAVE_FIELDS) and never SYSRESes first. Returns what is missing."""
    hang = src.split("static u32 x_hangup(void)", 1)[1].split("\n}\n", 1)[0]
    lv = src.split("static void __attribute__((noreturn)) leave(void)", 1)[-1].split("\n}\n", 1)[0]
    need = {"x_hangup: if (t_closed) leave();": "if (t_closed)\n        leave();" in hang,
            "leave: run_leave": "run_leave(&L, " in lv, "leave: the call gone": "rd(MSR) & 0x80" in lv,
            "leave: bounded": "LEAVE_FIELDS" in lv, "leave: rx (RESET)": "rx_all();" in lv}
    return [k for k, v in need.items() if not v]


class Leave(unittest.TestCase):
    def test_the_close_goes_to_leave(self):
        src = (HERE / "lib.c").read_text()
        self.assertEqual(lib_leave_paths(src), [])
        bad = src.replace("if (t_closed)\n        leave();", "if (t_closed)\n        sysres();", 1)
        self.assertNotEqual(bad, src)
        self.assertEqual(lib_leave_paths(bad), ["x_hangup: if (t_closed) leave();"])     # the check can fail


def case_down_lost(H):
    """Down bytes lost: the hook's STALL makes the helper go back; bundles come again, some twice."""
    s = Session(H, 280, seed=4, drop_down=(30, 31, 160, 400))
    s.play(200)
    s.check()
    assert sum(f.naks for f in s.feeds) > 0, [f.naks for f in s.feeds]     # the helper went back


CASES = (case_bundles, case_packets, case_seat, case_channel, case_leave, case_peer_gone, case_clean, case_up_lost, case_delay,
         case_down_lost)

MUTANTS = (
    ("chan.h", "    if (d == 0) {", "    if (d < 0x80u) {"),                          # takes one ahead
    ("chan.h", "        c->nak = 1;", "        c->nak = 0;"),                             # never asks again
    ("chan.h", "    if ((s[5] & CH_NAK) && c->acked < c->next_tx", "    if (0 && c->acked < c->next_tx"),
    ("chan.h", "    if (c->acked < c->next_tx && run - c->tx_run[c->acked & (CH_TX - 1)] > (c->lat << 1) + CH_SLACK &&",
     "    if (0 && run - c->tx_run[c->acked & (CH_TX - 1)] > (c->lat << 1) + CH_SLACK &&"),
    ("chan.h", "        c->acked += d;", "        c->acked += 0;"),
    ("chan.h", "    ls_copy(m, master ? own : peer, LS_W);", "    ls_copy(m, master ? peer : own, LS_W);"),
    ("chan.h", "        p[0] = (ch_u8)(c->exp >> 8);", "        p[0] = 0;"),
    ("chan.h", "    if (!ch_kind_ok(k) && k != CH_HELLO)", "    if (0)"),
    ("chan.h", "        out[0] = (ch_u8)run;", "        out[0] = 0;"),
    ("chan.h", "    out[11] = (ch_u8)c->exp;\n}", "    out[11] = 0;\n}"),
    ("chan.h", "        out[i] = p[i + 1];              /* pad_a, pad_b */", "        out[i] = p[i];"),
    ("ls12.h", "    return s->seen == 1 ? 1 : 0;", "    return s->seen == 1 ? 0 : 1;"),
    ("ls12.h", "        if (s->b == LS_W) {", "        if (s->b == LS_W - 1) {"),
    ("ls12.h", "        out[3 + LS_W] = (ls_u8)(s->lo | (s->every ? LS_EVERY : 0) | LS_RESETS |",
     "        out[3 + LS_W] = (ls_u8)(s->lo | (s->every ? LS_EVERY : 0) |"),
    ("ls12.h", "    return k ? (ls_u8)(LS_VALID | (v & 0x3F)) : 0;", "    return (ls_u8)(LS_VALID | (v & 0x3F));"),
    ("ls12.h", " | (s->leave ? LS_LEAVING : 0)", ""),                                  # the leave never said
    ("ls12.h", "#define LS_LEAVING  0x80", "#define LS_LEAVING  0x08"),
    ("run.h", "    L->leave = 1;", ""),
    ("run.h", "    while (ls_have(L)) {", "    while (0) {"),                              # the stop frame waited for
    ("run.h", "    ch_peer(C, L->run, L->q[L->run % LS_QN][peer]);", "    ch_peer(C, L->run, L->q[L->run % LS_QN][peer ^ 1]);"),
    ("run.h", "    return L->masks && !L->q[(L->run - 1) % LS_QN][peer][5];", "    return 0;"),
    ("run.h", "    return L->masks && !L->q[(L->run - 1) % LS_QN][peer][5];", "    return !L->q[(L->run - 1) % LS_QN][peer][1];"),
)


def run_cases(H, first=False):
    failed = []
    for case in CASES:
        try:
            case(H)
        except Exception as e:          # noqa: BLE001
            failed.append((case.__name__, repr(e)[:300]))
            if first:
                break
    return failed


class Logic(unittest.TestCase):
    def test_cases(self):
        H = Host()
        try:
            failed = run_cases(H)
        finally:
            H.close()
        self.assertEqual(failed, [])

    def test_mutants_fail(self):
        if os.environ.get("WC2_NO_MUTANTS"):
            self.skipTest("WC2_NO_MUTANTS")
        missed = []
        for m in MUTANTS:
            H = Host(m)
            try:
                failed = run_cases(H, first=True)
            finally:
                H.close()
            if not failed:
                missed.append(m[1].strip()[:60])
            print("mutant %-62s %s" % (m[1].strip()[:60], "caught by " + ",".join(f[0] for f in failed)
                                       if failed else "MISSED"), flush=True)
        self.assertEqual(missed, [])


# -------------------------------------------------------------------------------------------------- layout ---

class Layout(unittest.TestCase):
    """The built disc against RC2 (mkwc2.py): only the library bytes, the stub's one zero entry and GAMEINFO's title
    changed in RC2's files; the library is build/lib.bin; mkwc2.py refuses RC2 with one bit changed."""

    @classmethod
    def setUpClass(cls):
        cls.disc, cls.rc2, cls.swb = (os.environ.get(k) for k in ("WC2_DISC", "WC2_RC2", "WC2_SWB"))
        if not (cls.disc and cls.rc2 and cls.swb):
            raise unittest.SkipTest("WC2_DISC / WC2_RC2 / WC2_SWB not set")
        sys.path.insert(0, cls.swb)
        sys.path.insert(0, str(HERE))
        import mkwc2
        cls.mk = mkwc2

    def files(self, cue):
        return self.mk.read_files(Path(cue))

    def test_only_the_library_the_mailbox_hole_and_the_title_changed(self):
        new, old = self.files(self.disc), self.files(self.rc2)
        mk = self.mk
        lib = (HERE / "build" / "lib.bin").read_bytes()
        a, b = old["RALLY/0"], new["RALLY/0"]
        self.assertEqual(len(a), len(b))
        o = mk.LIB_SRC - mk.LOAD
        self.assertEqual(b[o:o + len(lib)], lib)
        self.assertEqual(b[o + len(lib):o + mk.LIB_SIZE], bytes(mk.LIB_SIZE - len(lib)))
        diff = [i for i in range(len(a)) if a[i] != b[i] and not o <= i < o + mk.LIB_SIZE]
        z = mk.ZERO + 8 * mk.ZERO_TAIL
        self.assertTrue(all(z <= i < z + 8 for i in diff), [hex(i) for i in diff])
        self.assertEqual(struct.unpack_from(">II", b, z), (mk.MAILBOX + 4, 0x00300000 - mk.MAILBOX - 4))
        self.assertEqual(new["GAMEINFO/GAMEINFO.BIN"][8:8 + len(mk.TITLE)], mk.TITLE)
        for k in old:
            if k not in ("RALLY/0", "GAMEINFO/GAMEINFO.BIN"):
                self.assertEqual(old[k], new[k], k)

    def test_the_builder_refuses_anything_but_rc2(self):
        old = self.files(self.rc2)
        bad = dict(old)
        r0 = bytearray(old["RALLY/0"])
        r0[self.mk.ZERO + 8 * self.mk.ZERO_TAIL + 3] ^= 1
        bad["RALLY/0"] = bytes(r0)
        lib = (HERE / "build" / "lib.bin").read_bytes()
        with self.assertRaises(SystemExit):
            self.mk.patch_files(bad, lib, self.mk.symbols(HERE / "build" / "lib.sym"))


if __name__ == "__main__":
    unittest.main()
