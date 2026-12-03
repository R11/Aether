#!/usr/bin/env python3
"""The G5 hook's pure logic against the helper's own encoders (online/sbhelper/sbhelper.py) at 4-byte pads, and the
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
W = 4
N = 2
SRC = ("host_test.c", "ls_wire.h", "g5_logic.h")
QUIT = 0x0F             # the helper's LS_QUIT_BITS in a pad's first byte: START A C B
IDLE_WORDS = (0, 0xFFFFFFFF, 0xFFFFFFFE)


def h(b):
    return bytes(b).hex()


def strip_quit(w):
    """The helper's _unquit for a pad (sbhelper.py LsFeed._unquit): A+B+C+Start in the first byte is taken out."""
    return w & ~(QUIT << 8 * (W - 1)) if (w >> 8 * (W - 1)) & QUIT == QUIT else w


def bword(held, presses):
    return held << 16 | presses & 0xFFF8 | 2 << 1


def mword(w0, w1, ready):
    return (~w0 & 0xFFFF) << 16 | (~w1 & 0xFFF8) | 1 << 1 | ready


def hword(rnd, nonce):
    return (0xC0 + (rnd & 7)) << 24 | (nonce & 0xFFFF) << 8 | 6


def cword(gen, k, data):
    return 0xC1 << 24 | ((gen & 3) << 6 | k) << 16 | data << 8 | 6


def case_bundles():
    rnd = random.Random(7)
    pool = [0, bword(0x8000, 0), bword(0x0F00, 0x0F00), mword(0xFFFF, 0xFFFF, 1), hword(3, 0xBEEF), cword(1, 32, 0x9A),
            0xFFFFFFFF, 0x12345678]
    out, prev = [("init 2", "ok")], sb.ls_row([0] * N, W)
    for f in range(70):
        cur = sb.ls_row([rnd.choice(pool) for _ in range(N)], W)
        out.append(("setrun %d" % f, "ok"))
        out.append(("rx " + h(sb.ls_down(f, prev, cur, W)), "ok"))
        out.append(("row %d" % f, " ".join("%08x" % int.from_bytes(cur[i * W:(i + 1) * W], "big") for i in range(N))))
        prev = cur
    out.append(("state", "rx_next 70 run 69 v2 0 v3 0 every 0 rx_bad 0 reset 0"))
    return out


def case_span_rate():
    prev, cur = sb.ls_row([0] * N, W), sb.ls_row([0x80000004, 0x0400FFF2], W)
    return [("init 2", "ok"), ("rx " + h(sb.ls_down(0, prev, cur, W)), "ok"),
            ("rx " + h(sb.ls_span(1, 3)), "ok"), ("row 3", "80000004 0400fff2"),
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
    prev, cur = sb.ls_row([0] * N, W), sb.ls_row([0x10000000, 0x20000002], W)
    bad = bytearray(sb.ls_down(0, prev, cur, W))
    bad[-1] ^= 0x55
    body = bytes([1, 0x04]) + bytes(4)                      # seat 3 in a 2-seat session
    wide = bytes([sb.SYNC]) + body + bytes([sb.ls_chk(body)])
    return [("init 2", "ok"), ("rx " + h(bad), "ok"), ("state", "rx_next 0 run 0 v2 0 v3 0 every 0 rx_bad 1 reset 0"),
            ("rx " + h(sb.ls_down(0, prev, cur, W)), "ok"), ("row 0", "10000000 20000002"),
            ("rx " + h(wide), "ok"), ("state", "rx_next 1 run 0 v2 0 v3 0 every 0 rx_bad 2 reset 0")]


def case_packets():
    out = [("init 2", "ok")]
    for run, pad, info in ((0, 0x84080004, 0x40), (257, 0x0800FFF8, 0x80), (5, 0, 0x7F)):
        out.append(("pkt %d %x %x 1f" % (run, pad, info), h(sb.ls_up(run, pad, info, W))))
    out.append(("rx " + h(sb.ls_span(0, 0)), "ok"))
    out.append(("pkt 9 12345678 41 1f", h(sb.ls_up(9, 0x12345678, 0x41, W, v2=True))))
    out.append(("rx " + h(sb.ls_rate(0, 1)), "ok"))
    lead = 3 | sb.LS_LEAD_EVERY | sb.LS_LEAD_RESET
    out.append(("pkt 10 fff80006 42 3", h(sb.ls_up(10, 0xFFF80006, 0x42, W, lead=lead))))
    got = sb.LsUpParser(W).feed(bytes.fromhex(out[-1][1]))
    assert got == [(10, 0xFFF80006, 0x42, lead)], got
    return out


def case_due():
    return [("init 2", "ok"), ("due 0400 1 0", "1"),
            ("rx " + h(sb.ls_span(0, 0)), "ok"),
            ("rx " + h(sb.ls_down(0, sb.ls_row([0] * N, W), sb.ls_row([0] * N, W), W)), "ok"),
            ("due 0 1 0", "0"), ("due 10000 1 0", "1"), ("due 0 0 0", "1"), ("due 0 1 1", "1")]


def case_seats():
    """START's seed for this disc: 4C53 02 04 (two seats, 4-byte pads); anything else is no lockstep session."""
    return [("seats %x" % sb.ls_start_seed(2, 4), "2"), ("seats %x" % sb.ls_start_seed(2, 2), "0"),
            ("seats %x" % sb.ls_start_seed(3, 4), "0"), ("seats %x" % sb.ls_start_seed(1, 4), "0"),
            ("seats 0", "0"), ("seats 4c530402", "0")]


def case_words():
    """The battle and menu words: b0 is R L D U St A C B (the helper's quit strip sees A+B+C+Start), the kind sits in
    bits 2..1 of the low byte; the menu's words go up inverted (active-low on the console)."""
    out = []
    for held, pr in ((0, 0), (0x8000, 0x8000), (0x0700, 0x0400), (0xF7FB, 0xFFF8), (0x0403, 0)):
        out.append(("bword %x %x" % (held, pr), "%08x" % bword(held, pr)))
        out.append(("bslot %x" % bword(held, pr), "%04x %04x" % (held, pr)))
    out.append(("bword 1234 ffff", "%08x" % bword(0x1234, 0xFFF8)))                 # presses' bits 2..0 never set
    for w0, w1, r in ((0xFFFF, 0xFFFF, 0), (0xF0FF, 0xFFFF, 1), (0x7FFF, 0xFE07, 0), (0x0700, 7, 1)):
        out.append(("mword %x %x %d" % (w0, w1, r), "%08x" % mword(w0, w1, r)))
        out.append(("mslot %x" % mword(w0, w1, r), "%04x %04x %d" % (w0, w1 | 7, r)))
    q = bword(0x0F00 | 0x8000, 0)                     # held A+B+C+Start (and Right): the helper strips the four
    out.append(("bslot %x" % strip_quit(q), "%04x 0000" % 0x8000))
    m = mword(~0x0F00 & 0xFFFF, 0xFFFF, 0)          # the menu pressed A+B+C+Start (active-low)
    out.append(("mslot %x" % strip_quit(m), "ffff ffff 0"))
    return out


def case_quitpress():
    """A+B+C+Start held: the hook clears the four from the presses half too (battle) and from the menu's second word,
    so after the helper's strip no console's game sees any part of the combination (rig q1: the presses half carried
    St/A/C/B edges; one console aborted the mission and the other paused). Fewer than all four pass as they are."""
    out = []
    for held, pr in ((0x0F00, 0x0F00), (0x8F00, 0x0C00), (0x0F40, 0x0F80)):
        out.append(("bword %x %x" % (held, pr), "%08x" % bword(held, pr & ~0x0F00)))
        out.append(("bslot %x" % strip_quit(bword(held, pr & ~0x0F00)),
                    "%04x %04x" % (held & ~0x0F00, pr & ~0x0F00 & 0xFFF8)))
    for held, pr in ((0x0E00, 0x0E00), (0x0700, 0x0F00), (0x0B00, 0x0800)):
        out.append(("bword %x %x" % (held, pr), "%08x" % bword(held, pr)))
    for w0, w1 in ((~0x0F00 & 0xFFFF, ~0x0F00 & 0xFFFF), (~0x8F00 & 0xFFFF, ~0x0400 & 0xFFFF)):
        out.append(("mword %x %x 0" % (w0, w1), "%08x" % mword(w0, w1 | 0x0F00, 0)))
        out.append(("mslot %x" % strip_quit(mword(w0, w1 | 0x0F00, 0)), "%04x %04x 0" % (w0 | 0x0F00, (w1 | 0x0F00) | 7)))
    out.append(("mword %x %x 1" % (~0x0E00 & 0xFFFF, ~0x0E00 & 0xFFFF), "%08x" % mword(~0x0E00 & 0xFFFF, ~0x0E00 & 0xFFFF, 1)))
    return out


def case_kinds():
    """A slot of any other kind decodes as idle: start-up zeros, the helper's sync and no-console marks, a hello, a
    config byte, and the other pad kind (a bundle still in flight from the phase before)."""
    others_b = list(IDLE_WORDS) + [mword(0, 0, 1), mword(0xFFFF, 0xFFFF, 0), hword(0, 0x1234), cword(1, 5, 0xFF)]
    others_m = list(IDLE_WORDS) + [bword(0x8F00, 0x0400), bword(0, 0), hword(7, 0xFFFF), cword(3, 32, 0)]
    out = [("bslot %x" % w, "0000 0000") for w in others_b] + [("mslot %x" % w, "ffff ffff 0") for w in others_m]
    out += [("kind %x" % w, str(k)) for w, k in ((bword(1, 0), 2), (mword(0, 0, 0), 1), (hword(1, 1), 3),
                                                  (cword(0, 0, 0), 3), (0, 0))]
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
    return [("hreset", "ok"), ("hset 0 1111", "ok"),
            ("hrow 0 0", "0 0 0"), ("hrow %x 0" % hword(0, 0x1111), "0 0 0"),
            ("hrow %x %x" % (hword(0, 0x1111), mword(0, 0, 0)), "0 0 0"),
            ("hrow %x %x" % (hword(1, 0x1111), hword(1, 0x2222)), "0 0 0"),        # not our round
            ("hrow %x %x" % (hword(0, 0x5555), hword(0, 0x5555)), "1 1 0"),        # equal: next round
            ("hrow %x %x" % (hword(0, 0x1111), hword(0, 0x2222)), "0 1 0"),        # round 0 again: stale
            ("hset 1 2222", "ok"),
            ("hrow %x %x" % (hword(1, 0x7777), hword(1, 0x2222)), "2 1 1"),
            ("hreset", "ok"), ("hset 0 abcd", "ok"),
            ("hrow %x %x" % (hword(0, 0xABCD), hword(0, 0x0001)), "2 0 0"),
            ("hreset", "ok"), ("hset 0 abcd", "ok"),
            ("hrow %x %x" % (hword(0, 0x0002), hword(0, 0x0001)), "3 0 0")]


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
    """The config stream: one indexed byte a run (the last repeating), the peer's bytes by index, done when both seats'
    33 bytes have been seen; a word of an earlier stream (generation) or another kind is not taken."""
    mine = bytes(range(0x40, 0x40 + 33))
    out = [("cstart " + mine.hex(), "1")]
    out += [("cup", "%08x" % cword(1, k, 0x40 + k)) for k in range(33)]
    out += [("cup", "%08x" % cword(1, 32, 0x60))]
    out.append(("cstart " + mine.hex(), "2"))
    left = 66
    for k in range(33):
        left -= 2
        out.append(("crow %x %x 0" % (cword(2, k, 0x40 + k), cword(2, k, 0x80 + k)), "%d %d" % (left == 0, left)))
        if k == 10:
            out.append(("crow %x %x 0" % (cword(1, 11, 0), cword(2, 10, 0x55)), "0 %d" % left))   # old stream, repeat
            out.append(("crow %x %x 0" % (bword(0x8000, 0), mword(0, 0, 1)), "0 %d" % left))
    out.append(("cpeer", "".join("%02x" % (0x80 + k) for k in range(33))))
    return out


def case_simcfg():
    """Two consoles stream their config through the relay model at delays 0..12 (a repeated bundle, a dropped equal
    frame), and two streams back to back with no runs between (the second must not take the first's bytes)."""
    out = []
    for d in range(13):
        for rep, drop in ((-1, -1), (4, -1), (-1, 3), (6, 20)):
            if drop >= 0 and d == 0:
                continue
            out.append(("simcfg %d %d %d 1 %d" % (d, rep, drop, d + 2), cfg_ok(1)))
            out.append(("simcfg %d %d %d 2 0" % (d, rep, drop), cfg_ok(2)))
    return out


def case_quitheld():
    """The hook's raw-pad flag: with St, A, C and B down now, the word's first byte carries all four whatever the game's
    own words hold (a menu's first word is an edge word: rig q2 saw the combination in 1 of ~150 exchanges), the
    helper strips them, and the game sees none of the four; without the flag the words are as before."""
    out = []
    for held, pr in ((0, 0), (0x8000, 0x0400), (0x0F00, 0x0F00)):
        w = bword(held | 0x0F00, pr & ~0x0F00)
        out.append(("bword %x %x 1" % (held, pr), "%08x" % w))
        out.append(("bslot %x" % strip_quit(w), "%04x %04x" % (held & ~0x0F00, pr & ~0x0F00 & 0xFFF8)))
    out.append(("bword 400 400 0", "%08x" % bword(0x0400, 0x0400)))
    for w0, w1 in ((0xFFFF, 0xFFFF), (0x7FFF, 0xFBFF)):
        w = mword(w0 & ~0x0F00, w1 | 0x0F00, 0)
        out.append(("mword %x %x 0 1" % (w0, w1), "%08x" % w))
        out.append(("mslot %x" % strip_quit(w), "%04x %04x 0" % (w0 | 0x0F00, (w1 | 0x0F00) | 7)))
    out.append(("mword ffff fbff 0 0", "%08x" % mword(0xFFFF, 0xFBFF, 0)))
    return out


CASES = {"bundles": case_bundles, "span_rate": case_span_rate, "reset": case_reset, "bad": case_bad,
         "packets": case_packets, "due": case_due, "seats": case_seats, "words": case_words, "kinds": case_kinds,
         "hash": case_hash, "quitpress": case_quitpress, "quitheld": case_quitheld, "hello": case_hello, "simhello": case_simhello, "cfg": case_cfg, "simcfg": case_simcfg}

# (case it must fail, file, old text, new text)
MUTANTS = [
    ("quitheld", "g5_logic.h", "        held |= G5_QUIT;", "        held |= 0;"),
    ("quitheld", "g5_logic.h", "        w0 &= (ls_u16)~G5_QUIT;", "        w0 &= 0xFFFFu;"),
    ("quitpress", "g5_logic.h", "if ((held & G5_QUIT) == G5_QUIT)", "if (0)"),
    ("quitpress", "g5_logic.h", "if ((~w0 & G5_QUIT) == G5_QUIT)", "if (0)"),
    ("quitpress", "g5_logic.h", "#define G5_QUIT         0x0F00u", "#define G5_QUIT         0x0E00u"),
    ("bundles", "ls_wire.h", "s->cur[s->k] = s->cur[s->k] << 8 | b;", "s->cur[s->k] = s->cur[s->k] << 8 ^ b << 1;"),
    ("bundles", "ls_wire.h", "if (++s->nb == LS_W) {", "if (++s->nb == LS_W - 1) {"),
    ("span_rate", "ls_wire.h", "s->q[s->rx_next % LS_QN][i] = s->last[i];", "s->q[s->rx_next % LS_QN][i] = 0;"),
    ("reset", "ls_wire.h", "s->reset = 1;", "s->reset = 0;"),
    ("bad", "ls_wire.h", "if (b != s->c) {", "if (0) {"),
    ("bad", "ls_wire.h", "if (b & s->extra) {", "if (0) {"),
    ("packets", "ls_wire.h", "out[2 + i] = (ls_u8)(pad >> (8 * (LS_W - 1 - i)));", "out[2 + i] = (ls_u8)(pad >> (8 * i));"),
    ("packets", "ls_wire.h", "| LS_RESETS);", ");"),
    ("due", "ls_wire.h", "pad != s->up_pad ||", ""),
    ("seats", "g5_logic.h", "#define G5_SEED_2P      0x4C530204u", "#define G5_SEED_2P      0x4C530202u"),
    ("words", "g5_logic.h", "(presses & 0xFFF8u) | G5_K_BATTLE << 1", "presses | G5_K_BATTLE << 1"),
    ("words", "g5_logic.h", "*w1 = (ls_u16)((~w & 0xFFF8u) | G5_MENU_LOW);", "*w1 = (ls_u16)(~w & 0xFFF8u);"),
    ("words", "g5_logic.h", "*ready = w & 1u;", "*ready = 0;"),
    ("words", "g5_logic.h", "return (ls_u32)(ls_u16)~w0 << 16", "return (ls_u32)w0 << 16"),
    ("kinds", "g5_logic.h", "if (g5_kind(w) == G5_K_BATTLE) {", "if (g5_kind(w) != G5_K_MENU) {"),
    ("kinds", "g5_logic.h", "if (g5_kind(w) == G5_K_MENU) {", "if (g5_kind(w) != G5_K_BATTLE) {"),
    ("hash", "g5_logic.h", "(chk ^ chk >> 6 ^ chk >> 12) & 0x3Fu", "(chk ^ chk >> 8) & 0x3Fu"),
    ("hello", "g5_logic.h", "if (na == nb) {", "if (0) {"),
    ("hello", "g5_logic.h", "|| ra != (h->round & 7u))", ")"),
    ("hello", "g5_logic.h", "    return G5_HELLO_LOST;", "    h->seat = 1;\n    return G5_HELLO_SEAT;"),
    ("simhello", "g5_logic.h", "        h->seat = 0;\n        return G5_HELLO_SEAT;", "        h->seat = 1;\n        return G5_HELLO_SEAT;"),
    ("simhello", "g5_logic.h", "h->round++;", "(void)0;"),
    ("cfg", "g5_logic.h", "if (s != me)", "if (s == me)"),
    ("cfg", "g5_logic.h", "(row[s] >> 22 & 3u) != c->gen || ", ""),
    ("simcfg", "g5_logic.h", "(row[s] >> 22 & 3u) != c->gen || ", ""),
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
    this hook's entry; the hook sits in Joe's transport code and nothing kept points into it."""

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
