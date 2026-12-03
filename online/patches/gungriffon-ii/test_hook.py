#!/usr/bin/env python3
"""The G5 hook's pure logic against the helper's own encoders (online/sbhelper/sbhelper.py) at 2-byte pads, and the
built disc's layout.

  python test_hook.py            (needs Docker with the switchboard-build image for the host compiler)

host_test.c is built from ls_wire.h and g5_logic.h with the image's gcc and fed one script; every case's lines must
match (a line's expectation is text, or a check on the text). Each mutant (a one-line change to those headers) is
built the same way and must fail the case named with it, so the cases can fail. The layout cases read build/ and the
built disc when mkg5.py has made them (skipped otherwise: G5_DISC, G5_SRC, G5_SWB)."""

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
W = 2
N = 2
SRC = ("host_test.c", "ls_wire.h", "g5_logic.h")
QUIT = 0x0F             # the helper's LS_QUIT_BITS in a pad's first byte: START A C B


def h(b):
    return bytes(b).hex()


def strip_quit(w):
    """Aether's helper (sbhelper.py LsFeed._unquit): A+B+C+Start in a pad's first byte is taken out."""
    return w & ~(QUIT << 8 * (W - 1)) if (w >> 8 * (W - 1)) & QUIT == QUIT else w


def bword(held):
    return held & 0xFFF8 | 2 << 1


def mword(on, ready):
    """on: the raw pad, active high."""
    return on & 0xFFF8 | 1 << 1 | ready


def hword(rnd, nonce):
    return (nonce & 0x780) << 5 | (nonce & 0x7F) << 4 | (rnd & 1) << 3 | 6


def cword(gen, k, nib):
    return (nib & 15) << 12 | (k & 63) << 5 | (gen & 3) << 3 | 7


def case_bundles():
    rnd = random.Random(7)
    pool = [0, bword(0x8000), bword(0x0F00), mword(0, 1), hword(1, 0x5EF), cword(1, 32, 0xA), 0xFFFF, 0x1234]
    out, prev = [("init 2", "ok")], sb.ls_row([0] * N, W)
    for f in range(70):
        cur = sb.ls_row([rnd.choice(pool) for _ in range(N)], W)
        out.append(("setrun %d" % f, "ok"))
        out.append(("rx " + h(sb.ls_down(f, prev, cur, W)), "ok"))
        out.append(("row %d" % f, " ".join("%04x" % int.from_bytes(cur[i * W:(i + 1) * W], "big") for i in range(N))))
        prev = cur
    out.append(("state", "rx_next 70 run 69 v2 0 v3 0 every 0 rx_bad 0 reset 0"))
    return out


def case_span_rate():
    prev, cur = sb.ls_row([0] * N, W), sb.ls_row([0x8004, 0x04F2], W)
    return [("init 2", "ok"), ("rx " + h(sb.ls_down(0, prev, cur, W)), "ok"),
            ("rx " + h(sb.ls_span(1, 3)), "ok"), ("row 3", "8004 04f2"),
            ("state", "rx_next 4 run 0 v2 0 v3 0 every 0 rx_bad 0 reset 0"),
            ("rx " + h(sb.ls_span(4, 0)), "ok"), ("state", "rx_next 4 run 0 v2 1 v3 0 every 0 rx_bad 0 reset 0"),
            ("rx " + h(sb.ls_rate(4, 1)), "ok"), ("state", "rx_next 4 run 0 v2 1 v3 1 every 1 rx_bad 0 reset 0"),
            ("rx " + h(sb.ls_rate(4, sb.LS_UPK)), "ok"),
            ("state", "rx_next 4 run 0 v2 1 v3 1 every 0 rx_bad 0 reset 0")]


def case_reset():
    """The helper's RESET (a quit, a switch, or one Saturn left: the session ends) resets the console."""
    return [("init 2", "ok"), ("rx " + h(sb.ls_pad_reset(sb.ls_reset())), "ok"),
            ("state", "rx_next 0 run 0 v2 0 v3 0 every 0 rx_bad 0 reset 1")]


def case_bad():
    prev, cur = sb.ls_row([0] * N, W), sb.ls_row([0x1000, 0x2002], W)
    bad = bytearray(sb.ls_down(0, prev, cur, W))
    bad[-1] ^= 0x55
    body = bytes([1, 0x04]) + bytes(2)                      # seat 3 in a 2-seat session
    wide = bytes([sb.SYNC]) + body + bytes([sb.ls_chk(body)])
    return [("init 2", "ok"), ("rx " + h(bad), "ok"), ("state", "rx_next 0 run 0 v2 0 v3 0 every 0 rx_bad 1 reset 0"),
            ("rx " + h(sb.ls_down(0, prev, cur, W)), "ok"), ("row 0", "1000 2002"),
            ("rx " + h(wide), "ok"), ("state", "rx_next 1 run 0 v2 0 v3 0 every 0 rx_bad 2 reset 0")]


def case_packets():
    """Up packets as the helper parses them; LEAD bit 80 (R11's leave) exactly on pad words holding St A C B."""
    out = [("init 2", "ok")]
    for run, pad, info in ((0, 0x8404, 0x40), (257, 0x0802, 0x80), (5, 0, 0x7F)):
        out.append(("pkt %d %x %x 1f" % (run, pad, info), h(sb.ls_up(run, pad, info, W))))
    out.append(("rx " + h(sb.ls_span(0, 0)), "ok"))
    out.append(("pkt 9 1234 41 1f", h(sb.ls_up(9, 0x1234, 0x41, W, v2=True))))
    out.append(("rx " + h(sb.ls_rate(0, 1)), "ok"))
    lead = 3 | sb.LS_LEAD_EVERY | sb.LS_LEAD_RESET
    for pad, leave in ((0xFFF2, 1), (bword(0x8F00), 1), (mword(0x0F00, 1), 1), (bword(0x0E00), 0),
                       (hword(1, 0x7FF), 0), (cword(3, 63, 15), 0), (0xFFFF, 0), (0xFFFE, 0), (0x0F00, 0)):
        out.append(("pkt 10 %x 42 3" % pad, h(sb.ls_up(10, pad, 0x42, W, lead=lead | (0x80 if leave else 0)))))
    got = sb.LsUpParser(W).feed(bytes.fromhex(out[-2][1]))
    assert got == [(10, 0xFFFE, 0x42, lead)], got
    return out


def case_due():
    return [("init 2", "ok"), ("due 0400 1 0", "1"),
            ("rx " + h(sb.ls_span(0, 0)), "ok"),
            ("rx " + h(sb.ls_down(0, sb.ls_row([0] * N, W), sb.ls_row([0] * N, W), W)), "ok"),
            ("due 0 1 0", "0"), ("due 10 1 0", "1"), ("due 0 0 0", "1"), ("due 0 1 1", "1")]


def case_seats():
    """START's seed for this disc: 4C53 02 02 (two seats, 2-byte pads); anything else is no lockstep session."""
    return [("seats %x" % sb.ls_start_seed(2, 2), "2"), ("seats %x" % sb.ls_start_seed(2, 1), "0"),
            ("seats %x" % sb.ls_start_seed(3, 2), "0"), ("seats %x" % sb.ls_start_seed(1, 2), "0"),
            ("seats 0", "0"), ("seats 4c530204", "0")]


def case_words():
    """Battle: the held word, kind 2 in bits 2..1. Menu: the raw pad turned active high, kind 1, the ready flag in bit 0.
    The first byte is R L D U St A C B for both, so a helper sees A+B+C+Start."""
    out = []
    for held in (0, 0x8000, 0x0400, 0xFFFB, 0x0403):
        out.append(("bword %x" % held, "%04x" % bword(held)))
    for raw, r in ((0xFFFF, 0), (0xF0FF, 1), (0x7FFF, 0), (0x0007, 1)):
        out.append(("mword %x %d" % (raw, r), "%04x" % mword(~raw & 0xFFFF, r)))
    return out


def case_edges():
    """Every console turns a seat's slots into the game's words the same way: battle presses = held now and not in the
    seat's last battle row; menu presses and releases (active low, the unused low bits 7) against its last menu row;
    another kind is nothing down; each seat's history is its own."""
    out = [("ereset", "ok"),
           ("bslot 0 %x" % bword(0x8400), "8400 8400"), ("bslot 0 %x" % bword(0x8400), "8400 0000"),
           ("bslot 0 %x" % bword(0x0480), "0480 0080"), ("bslot 1 %x" % bword(0x0400), "0400 0400"),
           ("bslot 0 %x" % mword(0, 1), "0000 0000"), ("bslot 0 %x" % bword(0x0480), "0480 0480"),
           ("bslot 1 ffff", "0000 0000"), ("bslot 1 %x" % bword(0x0400), "0400 0400"),
           ("ereset", "ok"),
           ("mslot 0 %x" % mword(0x0800, 1), "f7ff ffff 1"), ("mslot 0 %x" % mword(0x0800, 1), "ffff ffff 1"),
           ("mslot 0 %x" % mword(0x0400, 0), "fbff f7ff 0"), ("mslot 1 %x" % mword(0x8000, 0), "7fff ffff 0"),
           ("mslot 0 %x" % bword(0x8000), "ffff fbff 0"), ("mslot 0 fffe", "ffff ffff 0"),
           ("mslot 1 %x" % hword(0, 5), "ffff 7fff 0")]
    return out


def case_kinds():
    """A slot of any other kind is idle: start-up zeros, the helper's sync and no-console marks, a hello, a config
    nibble, and the other pad kind (a bundle still in flight from the phase before)."""
    others_b = [0, 0xFFFF, 0xFFFE, mword(0x0F00, 1), hword(0, 0x123), cword(1, 5, 0xF)]
    others_m = [0, 0xFFFF, 0xFFFE, bword(0x8F00), hword(1, 0x7FF), cword(3, 32, 0)]
    out = [("ereset", "ok")]
    out += [("bslot 0 %x" % w, "0000 0000") for w in others_b]
    out += [("mslot 1 %x" % w, "ffff ffff 0") for w in others_m]
    out += [("kind %x" % w, str(k)) for w, k in ((bword(1), 2), (mword(0, 0), 1), (hword(1, 1), 3),
                                                  (cword(0, 0, 0), 3), (0, 0))]
    return out


def case_leave():
    """A+B+C+Start: with this console's raw pad holding St A C B, a pad word carries the four in its first byte, whatever
    the game's own words held (a menu's own first word is an edge word: rig q2 saw the combination in 1 of ~150
    exchanges); Aether's helper takes them out, R11's idles the pad on LEAD 80; either way the game sees none of the
    four. A control word never reads as a leave (bit 11 is 0 in every one)."""
    out = [("ereset", "ok")]
    for held in (0, 0x8000, 0x0F00):
        w = bword(held | 0x0F00)
        out.append(("bword %x 1" % held, "%04x" % w))
        out.append(("leave %x" % w, "1"))
        out.append(("bslot 0 %x" % strip_quit(w), "%04x %04x" % (held & ~0x0F00, held & ~0x0F00 & 0xFFF8)))
        out.append(("bslot 0 0", "0000 0000"))
    for raw in (0xFFFF, 0x7FFF):
        w = mword((~raw & 0xFFFF) | 0x0F00, 0)
        out.append(("mword %x 0 1" % raw, "%04x" % w))
        out.append(("leave %x" % w, "1"))
    out.append(("bword 400 0", "%04x" % bword(0x0400)))
    out += [("leave %x" % w, "0") for w in (bword(0x0E00), mword(0x0700, 0), 0xFFFF, 0xFFFE, 0x0F00)]
    out += [("leave %x" % hword(r, n), "0") for r in (0, 1) for n in (0, 0x7FF, 0x4F0, 0x0F)]
    out += [("leave %x" % cword(g, k, v), "0") for g in (0, 3) for k in (0, 63) for v in (0, 15)]
    return out


def case_hash():
    """The check word's aux hash: every one of its 16 bits reaches the 6 the helper compares."""
    def py(v):
        v &= 0xFFFF
        return (v ^ v >> 6 ^ v >> 12) & 0x3F
    out = [("hash %x" % (1 << b), str(py(1 << b))) for b in range(16)]
    out += [("hash %x" % v, str(py(v))) for v in (0, 0xFFFF, 0x1234, 0xBEEF, 0x12345678)]
    assert all(py(1 << b) for b in range(16))
    return out


def case_hello():
    """One bundle during seat discovery: wait until both seats show the current round's hello; equal nonces go to the
    next round; else our nonce's seat is ours."""
    return [("hreset", "ok"), ("hset 0 111", "ok"),
            ("hrow 0 0", "0 0 0"), ("hrow %x 0" % hword(0, 0x111), "0 0 0"),
            ("hrow %x %x" % (hword(0, 0x111), hword(1, 0x222)), "0 0 0"),        # the other seat's round differs
            ("hrow %x %x" % (hword(0, 0x111), mword(0, 0)), "0 0 0"),
            ("hrow %x %x" % (hword(1, 0x111), hword(1, 0x222)), "0 0 0"),        # not our round
            ("hrow %x %x" % (hword(0, 0x555), hword(0, 0x555)), "1 1 0"),        # equal: next round
            ("hrow %x %x" % (hword(0, 0x111), hword(0, 0x222)), "0 1 0"),        # round 0 again: stale
            ("hset 1 222", "ok"),
            ("hrow %x %x" % (hword(1, 0x777), hword(1, 0x222)), "2 1 1"),
            ("hreset", "ok"), ("hset 0 7cd", "ok"),
            ("hrow %x %x" % (hword(0, 0x7CD), hword(0, 0x001)), "2 0 0"),
            ("hreset", "ok"), ("hset 0 7cd", "ok"),
            ("hrow %x %x" % (hword(0, 0x002), hword(0, 0x001)), "3 0 0"),
            ("hword 1 7ff", "%04x" % hword(1, 0x7FF)), ("nonce 0 0", lambda g: g and 0 < int(g, 16) < 0x800)]


def sim_ok(collide):
    def chk(got):
        p = (got or "").split()
        if len(p) != 6 or p[0] == "fail":
            return False
        return {p[0], p[1]} == {"0", "1"} and p[2] == p[3] and p[4] == p[5] and (p[4] == "1") == bool(collide)
    chk.__name__ = "seats 0/1 at one run" + (", one reroll" if collide else "")
    return chk


def case_simhello():
    """Two consoles through the relay model: both learn complementary seats at the same run, at delays 0..12, with a
    repeated bundle and a dropped (equal) pad frame, and after a forced equal first round. Identical entropy on both
    (a deterministic pair) can never decide: both give up at the same run."""
    out = []
    for d in range(13):
        for rep, drop in ((-1, -1), (3, -1), (-1, 5), (2, 9)):
            if drop >= 0 and d == 0:
                continue
            out.append(("simhello %d 1234 98765 %d %d 0" % (d, rep, drop), sim_ok(False)))
            out.append(("simhello %d 77 78 %d %d 1" % (d, rep, drop), sim_ok(True)))
    out.append(("simhello 4 555 555 -1 -1 0", lambda g: (g or "").startswith("fail rounds 8")))
    return out


def cfg_ok(streams):
    def chk(got):
        parts = (got or "").split(" | ")
        if len(parts) != streams:
            return False
        for s in parts:
            p = s.split()
            if len(p) != 4 or p[0] != p[2] or p[0] == "-1" or p[1] != "1" or p[3] != "1":
                return False
        return True
    chk.__name__ = "%d stream(s): both consoles end at one run with the other's bytes" % streams
    return chk


def case_cfg():
    """The config stream: one indexed nibble a run (the last repeating), the peer's nibbles by index, done when both
    seats' 64 nibbles have been seen; a word of an earlier stream (generation) or another kind is not taken."""
    mine = bytes(range(0x40, 0x40 + 32))
    nib = [(b >> 4, b & 15)[k & 1] for k, b in ((k, mine[k >> 1]) for k in range(64))]
    peer = bytes((0x91 + 7 * i) & 0xFF for i in range(32))
    pnib = [(b >> 4, b & 15)[k & 1] for k, b in ((k, peer[k >> 1]) for k in range(64))]
    out = [("cstart " + mine.hex(), "1")]
    out += [("cup", "%04x" % cword(1, k, nib[k])) for k in range(64)]
    out += [("cup", "%04x" % cword(1, 63, nib[63]))]
    out.append(("cstart " + mine.hex(), "2"))
    left = 128
    for k in range(64):
        left -= 2
        out.append(("crow %x %x 0" % (cword(2, k, nib[k]), cword(2, k, pnib[k])), "%d %d" % (left == 0, left)))
        if k == 10:
            out.append(("crow %x %x 0" % (cword(1, 11, 0), cword(2, 10, 5)), "0 %d" % left))   # old stream, repeat
            out.append(("crow %x %x 0" % (bword(0x8000), mword(0, 1)), "0 %d" % left))
    out.append(("cpeer", peer.hex()))
    return out


def case_simcfg():
    """Two consoles stream their tables through the relay model at delays 0..12 (a repeated bundle, a dropped equal
    frame), and two streams back to back with no runs between (the second must not take the first's nibbles)."""
    out = []
    for d in range(13):
        for rep, drop in ((-1, -1), (4, -1), (-1, 3), (6, 20)):
            if drop >= 0 and d == 0:
                continue
            out.append(("simcfg %d %d %d 1 %d" % (d, rep, drop, d + 2), cfg_ok(1)))
            out.append(("simcfg %d %d %d 2 0" % (d, rep, drop), cfg_ok(2)))
    return out


CASES = {"bundles": case_bundles, "span_rate": case_span_rate, "reset": case_reset, "bad": case_bad,
         "packets": case_packets, "due": case_due, "seats": case_seats, "words": case_words, "edges": case_edges,
         "kinds": case_kinds, "leave": case_leave, "hash": case_hash, "hello": case_hello, "simhello": case_simhello,
         "cfg": case_cfg, "simcfg": case_simcfg}

# (case it must fail, file, old text, new text)
MUTANTS = [
    ("bundles", "ls_wire.h", "s->cur[s->k] = s->cur[s->k] << 8 | b;", "s->cur[s->k] = s->cur[s->k] << 8 ^ b << 1;"),
    ("bundles", "ls_wire.h", "if (++s->nb == LS_W) {", "if (++s->nb == LS_W - 1) {"),
    ("span_rate", "ls_wire.h", "s->q[s->rx_next % LS_QN][i] = s->last[i];", "s->q[s->rx_next % LS_QN][i] = 0;"),
    ("reset", "ls_wire.h", "s->reset = 1;", "s->reset = 0;"),
    ("bad", "ls_wire.h", "if (b != s->c) {", "if (0) {"),
    ("bad", "ls_wire.h", "if (b & s->extra) {", "if (0) {"),
    ("packets", "ls_wire.h", "out[2 + i] = (ls_u8)(pad >> (8 * (LS_W - 1 - i)));", "out[2 + i] = (ls_u8)(pad >> (8 * i));"),
    ("packets", "ls_wire.h", "| LS_RESETS | (LS_LEAVE_OF", "| (LS_LEAVE_OF"),
    ("packets", "ls_wire.h", "(LS_LEAVE_OF(pad) ? LS_LEAVING : 0)", "0"),
    ("due", "ls_wire.h", "pad != s->up_pad ||", ""),
    ("seats", "g5_logic.h", "#define G5_SEED_2P      0x4C530202u", "#define G5_SEED_2P      0x4C530204u"),
    ("words", "g5_logic.h", "return (ls_u32)(held & 0xFFF8u) | G5_K_BATTLE << 1;", "return (ls_u32)held | G5_K_BATTLE << 1;"),
    ("words", "g5_logic.h", "ls_u16 on = (ls_u16)~raw;", "ls_u16 on = raw;"),
    ("words", "g5_logic.h", "G5_K_MENU << 1 | (ready & 1u);", "G5_K_MENU << 1;"),
    ("edges", "g5_logic.h", "*presses = (ls_u16)(h & ~e->prev[s]);", "*presses = h;"),
    ("edges", "g5_logic.h", "    e->prev[s] = h;", "    (void)0;"),
    ("edges", "g5_logic.h", "*w1 = (ls_u16)(~(e->prev[s] & ~on) & 0xFFF8u) | G5_MENU_LOW;", "*w1 = 0xFFFFu;"),
    ("edges", "g5_logic.h", "    e->prev[s] = on;", "    e->prev[0] = on;"),
    ("kinds", "g5_logic.h", "ls_u16 h = g5_kind(w) == G5_K_BATTLE ? (ls_u16)(w & 0xFFF8u) : 0;", "ls_u16 h = (ls_u16)(w & 0xFFF8u);"),
    ("kinds", "g5_logic.h", "ls_u16 on = g5_kind(w) == G5_K_MENU ? (ls_u16)(w & 0xFFF8u) : 0;", "ls_u16 on = (ls_u16)(w & 0xFFF8u);"),
    ("leave", "g5_logic.h", "        held |= G5_QUIT;", "        held |= 0;"),
    ("leave", "g5_logic.h", "        on |= G5_QUIT;", "        on |= 0;"),
    ("leave", "g5_logic.h", "return (k == G5_K_MENU || k == G5_K_BATTLE) && (w & G5_QUIT) == G5_QUIT;", "return (w & G5_QUIT) == G5_QUIT;"),
    ("leave", "g5_logic.h", "#define G5_QUIT         0x0F00u", "#define G5_QUIT         0x0E00u"),
    ("hash", "g5_logic.h", "(chk ^ chk >> 6 ^ chk >> 12) & 0x3Fu", "(chk ^ chk >> 8) & 0x3Fu"),
    ("hello", "g5_logic.h", "if (na == nb) {", "if (0) {"),
    ("hello", "g5_logic.h", "|| (row[1] >> 3 & 1u) != (h->round & 1u))", ")"),
    ("hello", "g5_logic.h", "    return G5_HELLO_LOST;", "    h->seat = 1;\n    return G5_HELLO_SEAT;"),
    ("hello", "g5_logic.h", "return (nonce & 0x780u) << 5 |", "return (nonce & 0x780u) << 6 |"),
    ("simhello", "g5_logic.h", "        h->seat = 0;\n        return G5_HELLO_SEAT;", "        h->seat = 1;\n        return G5_HELLO_SEAT;"),
    ("simhello", "g5_logic.h", "h->round++;", "(void)0;"),
    ("cfg", "g5_logic.h", "if (s != me)", "if (s == me)"),
    ("cfg", "g5_logic.h", "(row[s] >> 3 & 3u) != c->gen || ", ""),
    ("cfg", "g5_logic.h", "return (ls_u8)(c->peer[2 * i] << 4 | c->peer[2 * i + 1]);", "return (ls_u8)(c->peer[2 * i + 1] << 4 | c->peer[2 * i]);"),
    ("simcfg", "g5_logic.h", "(row[s] >> 3 & 3u) != c->gen || ", ""),
    ("simcfg", "g5_logic.h", "return c->left == 0;", "return c->left <= 2;"),
]


def run_variants(script, mutants=MUTANTS):
    """Builds host_test.c as is and once per mutant in one container; returns each variant's output lines."""
    tmp = Path(tempfile.mkdtemp(prefix="g5-host-"))
    try:
        variants = [("base", {})] + [("m%d" % k, {f: (old, new)}) for k, (_, f, old, new) in enumerate(mutants)]
        sh = []
        for name, edits in variants:
            d = tmp / name
            d.mkdir()
            for f in SRC:
                text = (HERE / f).read_text()
                if f in edits:
                    old, new = edits[f]
                    if text.count(old) != 1:
                        text = "#error mutant text not found once: " + old.replace("\n", " ") + "\n" + text
                    text = text.replace(old, new)
                (d / f).write_text(text, newline="\n")
            sh.append("(gcc -std=c99 -O1 -Wall -Wextra %s -o %s/t %s/host_test.c && %s/t < script.txt > %s/out.txt) "
                      "|| echo BUILD-FAILED > %s/out.txt" % ("-Werror" if name == "base" else "-w", name, name, name,
                                                             name, name))
        (tmp / "script.txt").write_text(script, newline="\n")
        (tmp / "run.sh").write_text("\n".join(sh) + "\n", newline="\n")
        r = subprocess.run(["docker", "run", "--rm", "-v", "%s:/t" % tmp.as_posix(), "-w", "/t", IMAGE,
                            "sh", "run.sh"], capture_output=True, text=True, env=dict(os.environ, MSYS_NO_PATHCONV="1"))
        if r.returncode:
            raise RuntimeError("host run failed:\n" + r.stdout + r.stderr)
        return {name: (tmp / name / "out.txt").read_text().splitlines() for name, _ in variants}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def failures(lines, plan):
    """Case names whose lines differ from the expected ones (an expectation is text or a check on the text)."""
    bad = {}
    for (case, cmd, exp), got in zip(plan, lines + [None] * (len(plan) - len(lines))):
        ok = exp(got) if callable(exp) else got == exp
        if not ok:
            bad.setdefault(case, (cmd[:60], getattr(exp, "__name__", exp), got))
    return bad


@unittest.skipUnless(shutil.which("docker"), "needs Docker (the switchboard-build image's gcc)")
class Logic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = [(name, cmd, exp) for name, fn in CASES.items() for cmd, exp in fn()]
        out = run_variants("".join(cmd + "\n" for _, cmd, _ in cls.plan))
        cls.base = failures(out["base"], cls.plan)
        cls.mut = {k: failures(out["m%d" % k], cls.plan) for k in range(len(MUTANTS))}

    def check(self, name):
        self.assertNotIn(name, self.base, self.base.get(name))

    def test_every_mutant_fails_its_case(self):
        missed = [(k, MUTANTS[k][0], MUTANTS[k][3][:40]) for k in range(len(MUTANTS)) if MUTANTS[k][0] not in self.mut[k]]
        self.assertEqual(missed, [])


for _name in CASES:
    setattr(Logic, "test_" + _name, lambda self, n=_name: self.check(n))


DISC, SRCDISC, SWB = (os.environ.get(k) for k in ("G5_DISC", "G5_SRC", "G5_SWB"))


@unittest.skipUnless(DISC and SWB and SRCDISC and (HERE / "build" / "hook.sym").exists(),
                     "needs G5_DISC (the built cue), G5_SRC (the G5 cue), G5_SWB (R11's checkout) and build/")
class Layout(unittest.TestCase):
    """The built disc against G5: only /GAME2/0's sites and hook image and GAMEINFO's title changed; every site holds
    this hook's entry; the hook sits in eaudunord's transport code and nothing kept points into it."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(HERE))
        import mkg5
        cls.mk = mkg5
        cls.new = mkg5.read_files(DISC, SWB)
        cls.old = mkg5.read_files(SRCDISC, SWB)
        cls.sym = mkg5.symbols(HERE / "build" / "hook.sym")

    def test_sites_and_image(self):
        self.assertEqual(self.mk.verify(self.old, self.new, (HERE / "build" / "hook.bin").read_bytes(), self.sym), [])


@unittest.skipUnless(SRCDISC and SWB and (HERE / "build" / "hook.sym").exists(), "needs G5_SRC, G5_SWB and build/")
class Patcher(unittest.TestCase):
    def test_refuses_anything_but_g5(self):
        sys.path.insert(0, str(HERE))
        import mkg5
        files = mkg5.read_files(SRCDISC, SWB)
        hook = (HERE / "build" / "hook.bin").read_bytes()
        sym = mkg5.symbols(HERE / "build" / "hook.sym")
        new = mkg5.patch_files(files, hook, sym)
        self.assertEqual(mkg5.verify(files, new, hook, sym), [])
        self.assertNotEqual(mkg5.verify(files, dict(new, **{mkg5.ROBSYS: files[mkg5.ROBSYS]}), hook, sym), [])
        for site in mkg5.SITES[:3] + mkg5.SITES[-2:]:
            bad = dict(files)
            b = bytearray(bad["GAME2/0"])
            b[mkg5.file_off(site[0]) + 3] ^= 1
            bad["GAME2/0"] = bytes(b)
            with self.assertRaises(SystemExit):
                mkg5.patch_files(bad, hook, sym)
        for f, load, addr, _, _ in mkg5.HALFWORDS[2:]:
            bad = dict(files)
            b = bytearray(bad[f])
            b[addr - load + 1] ^= 1
            bad[f] = bytes(b)
            with self.assertRaises(SystemExit):
                mkg5.patch_files(bad, hook, sym)
        for f in mkg5.HW_FILES:
            self.assertNotEqual(mkg5.verify(files, dict(new, **{f: files[f]}), hook, sym), [], f)
        bad = dict(files)
        b = bytearray(bad["GAME2/0"])
        b[mkg5.IP_OFF + mkg5.CDWAIT - mkg5.IP_BASE + 5] ^= 1
        bad["GAME2/0"] = bytes(b)
        with self.assertRaises(SystemExit):
            mkg5.patch_files(bad, hook, sym)


if __name__ == "__main__":
    unittest.main()
