#!/usr/bin/env python3
"""The hook's pure logic against the helper's own encoders (online/sbhelper/sbhelper.py), and the built disc's layout.

  python test_hook.py            (needs Docker with the switchboard-build image for the host compiler)

host_test.c is built from ls_wire.h, tdd3_logic.h and val12's tdd_logic.h with the image's gcc and fed one script; every
case's lines must match. Each mutant (a one-line change to those headers) is built the same way and must fail the
case named with it, so the cases can fail. The layout cases read build/ and the built disc when mk3dd.py has made them
(skipped otherwise: TDD3_DISC, TDD3_SWB, TDD3_VAL12)."""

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
N = 3
SRC = ("host_test.c", "ls_wire.h", "tdd3_logic.h", "tdd_logic.h")


def h(b):
    return bytes(b).hex()


def case_bundles():
    rnd = random.Random(7)
    out, prev = [("init 3", "ok")], sb.ls_row([0] * N, W)
    for f in range(70):
        cur = sb.ls_row([rnd.choice([0, 0x8000, 0x0400, 0x1008, 0xFFF8, 0x0800]) for _ in range(N)], W)
        out.append(("setrun %d" % f, "ok"))
        out.append(("rx " + h(sb.ls_down(f, prev, cur, W)), "ok"))
        exp = " ".join("%04x" % int.from_bytes(cur[i * 2:i * 2 + 2], "big") for i in range(N)) + " 0000"
        out.append(("row %d" % f, exp))
        prev = cur
    out.append(("state", "rx_next 70 run 69 v2 0 v3 0 every 0 rx_bad 0 reset 0"))
    return out


def case_span_rate():
    prev, cur = sb.ls_row([0] * N, W), sb.ls_row([0x8000, 0, 0x0400], W)
    return [("init 3", "ok"), ("rx " + h(sb.ls_down(0, prev, cur, W)), "ok"),
            ("rx " + h(sb.ls_span(1, 3)), "ok"), ("row 3", "8000 0000 0400 0000"),
            ("state", "rx_next 4 run 0 v2 0 v3 0 every 0 rx_bad 0 reset 0"),
            ("rx " + h(sb.ls_span(4, 0)), "ok"), ("state", "rx_next 4 run 0 v2 1 v3 0 every 0 rx_bad 0 reset 0"),
            ("rx " + h(sb.ls_rate(4, 1)), "ok"), ("state", "rx_next 4 run 0 v2 1 v3 1 every 1 rx_bad 0 reset 0"),
            ("rx " + h(sb.ls_rate(4, sb.LS_UPK)), "ok"),
            ("state", "rx_next 4 run 0 v2 1 v3 1 every 0 rx_bad 0 reset 0")]


def case_reset():
    """The helper's RESET (a switch, a restart, or one Saturn left: the session ends) resets the console."""
    return [("init 3", "ok"), ("rx " + h(sb.ls_pad_reset(sb.ls_reset())), "ok"),
            ("state", "rx_next 0 run 0 v2 0 v3 0 every 0 rx_bad 0 reset 1")]


def case_bad():
    prev, cur = sb.ls_row([0] * N, W), sb.ls_row([0x1000, 0, 0x2000], W)
    bad = bytearray(sb.ls_down(0, prev, cur, W))
    bad[-1] ^= 0x55
    wide = bytes([sb.SYNC, 1, 0x08, 0x00, 0x10]) + bytes([sb.ls_chk(bytes([1, 0x08, 0x00, 0x10]))])  # seat 4 in 3
    return [("init 3", "ok"), ("rx " + h(bad), "ok"), ("state", "rx_next 0 run 0 v2 0 v3 0 every 0 rx_bad 1 reset 0"),
            ("rx " + h(sb.ls_down(0, prev, cur, W)), "ok"), ("row 0", "1000 0000 2000 0000"),
            ("rx " + h(wide), "ok"), ("state", "rx_next 1 run 0 v2 0 v3 0 every 0 rx_bad 2 reset 0")]


def case_packets():
    out = [("init 3", "ok")]
    for run, pad, info in ((0, 0x8408, 0x40), (257, 0x0800, 0x80), (5, 0, 0x7F)):
        out.append(("pkt %d %x %x 1f" % (run, pad, info), h(sb.ls_up(run, pad, info, W))))
    out.append(("rx " + h(sb.ls_span(0, 0)), "ok"))
    out.append(("pkt 9 1234 41 1f", h(sb.ls_up(9, 0x1234, 0x41, W, v2=True))))
    out.append(("rx " + h(sb.ls_rate(0, 1)), "ok"))
    lead = 3 | sb.LS_LEAD_EVERY | sb.LS_LEAD_RESET
    out.append(("pkt 10 fff8 42 3", h(sb.ls_up(10, 0xFFF8, 0x42, W, lead=lead))))
    up = sb.LsUpParser(W)
    got = up.feed(bytes.fromhex(out[-1][1]))
    assert got == [(10, 0xFFF8, 0x42, lead)], got
    return out


def case_due():
    return [("init 3", "ok"), ("due 0400 1 0", "1"),
            ("rx " + h(sb.ls_span(0, 0)), "ok"), ("rx " + h(sb.ls_down(0, sb.ls_row([0] * N, W),
                                                                       sb.ls_row([0] * N, W), W)), "ok"),
            ("due 0000 1 0", "0"), ("due 0401 1 0", "1"), ("due 0000 0 0", "1"), ("due 0000 1 1", "1")]


def case_seats():
    """A START seed for this disc: 4C53 <1..3 seats> 02 (the game has three pads)."""
    out = [("seats %x" % sb.ls_start_seed(n, 2), str(n)) for n in (1, 2, 3)]
    out += [("seats %x" % sb.ls_start_seed(4, 2), "0"), ("seats %x" % sb.ls_start_seed(3, 1), "0"),
            ("seats %x" % 0x12340302, "0"), ("seats 0", "0"), ("seats %x" % sb.ls_start_seed(0, 2), "0")]
    return out


def case_wire():
    """The game's pad word (b0 Down b1 Up b2 Left b3 Right b4 B b5 A b6 C b7 Start b8 Z b9 Y b10 X b11 R b12 L) and the
    wire's two bytes (R L D U St A C B | R X Y Z L 0 0 0, notes/design.md): one to one over all 8192 words."""
    return [("roundtrip", "bad 0 dup 0"), ("towire 00f0", "0f00"), ("towire 0001", "2000"), ("towire 0002", "1000"),
            ("towire 0004", "4000"), ("towire 0008", "8000"), ("towire 0080", "0800"), ("towire 1000", "0008"),
            ("towire 1fff", "fff8"), ("fromwire 0f00", "00f0"), ("fromwire fff8", "1fff"), ("fromwire 0007", "0000"),
            ("towire e000", "0000")]


def case_local():
    """This console's pad: Saturn port 1's, else port 2's (tl_capture's two ports), game format, 13 bits."""
    return [("local 1 0080 1 0020", "0080"), ("local 0 0080 1 0020", "0020"), ("local 0 0 0 0", "0000"),
            ("local 1 ffff 0 0", "1fff"), ("local 1 0 1 0020", "0000")]


def case_padmap():
    """Console k's pad is seat k and player k; an absent seat at run 0 and seats past the session have no buttons."""
    A = "%x" % sb.LS_ABSENT[2]
    return [("present 3 0 2000 0800 0f00 0 0", "7"),
            ("buttons 7 2000 0800 0f00 0", "0001 0080 00f0"),
            ("present 3 0 2000 %s 0f00 0 0" % A, "5"),
            ("present 3 1 2000 0800 0f00 0 5", "5"),                 # later runs keep the run-0 mask
            ("buttons 5 2000 0800 0f00 0", "0001 0000 00f0"),
            ("present 2 0 0400 0800 0 0 0", "3"),
            ("buttons 3 0400 0800 0100 0", "0020 0080 0000"),
            ("buttons 7 ffff 0 0 0", "0000 0000 0000"),              # a sync mark is no buttons
            ("buttons 7 0 %s 0 0" % A, "0000 0000 0000")]


def case_leave():
    """R11's leave (switchboard becbe1f, lsnet.h LS_LEAVING): Start, A, C and B (game bits 7, 5, 6, 4: 0x00F0) held
    together in one parse of this console's own pad say LEAD 0x80 on every v3 packet from then on (the helper idles our
    pad and ends our part of the game, or the whole game when we are its host). The same buttons pressed in different
    parses are no leave, though a step's pad may carry them all (t3_up_pad). The pad itself goes up as it is."""
    base = 3 | sb.LS_LEAD_EVERY | sb.LS_LEAD_RESET
    out = [("init 3", "ok"), ("rx " + h(sb.ls_rate(0, 1)), "ok"),
           ("field 0080", "0"), ("field 0020", "0"), ("field 0050", "0"),      # Start, A, then C+B: no leave
           ("field 00e0", "0"), ("field 0070", "0"), ("field 00b0", "0"), ("field 1f0f", "0"),
           ("pkt 10 0f00 42 3", h(sb.ls_up(10, 0x0F00, 0x42, W, lead=base))),
           ("field 01f3", "1"),                                                # with Z and two directions held too
           ("pkt 11 0f00 42 3", h(sb.ls_up(11, 0x0F00, 0x42, W, lead=base | sb.LS_LEAD_LEAVE))),
           ("field 0", "1"),
           ("pkt 12 0 42 3", h(sb.ls_up(12, 0, 0x42, W, lead=base | sb.LS_LEAD_LEAVE))),
           ("init 3", "ok"), ("field 00f0", "1"),                              # before the rate: A5 carries no LEAD
           ("pkt 13 0f00 41 1f", h(sb.ls_up(13, 0x0F00, 0x41, W))),
           ("rx " + h(sb.ls_rate(0, sb.LS_UPK)), "ok"),
           ("pkt 14 0 41 1f", h(sb.ls_up(14, 0, 0x41, W, lead=31 | sb.LS_LEAD_RESET | sb.LS_LEAD_LEAVE)))]
    got = sb.LsUpParser(W).feed(bytes.fromhex(out[11][1]))
    assert got == [(11, 0x0F00, 0x42, base | sb.LS_LEAD_LEAVE)], got
    assert sb.LS_LEAD_LEAVE == 0x80
    return out


def case_apply():
    """A bundle into the game's pad block through val12's tl_pad_write: compaction, edges, src, the count flag (raised
    when any per-player write changes the count, as val12's per-player commit: the last row swaps P2 in and P3 out)."""
    return [("treset", "ok"),
            ("apply 7 2000 0800 0f00 0", "chg 1 count 3 any 1 held 0001 0080 00f0 edge 0001 0080 00f0 src 01 11 12"),
            ("apply 7 2000 0800 0f00 0", "chg 0 count 3 any 1 held 0001 0080 00f0 edge 0000 0000 0000 src 01 11 12"),
            ("apply 5 0 0800 0400 0", "chg 1 count 2 any 1 held 0000 0020 0000 edge 0000 0000 0000 src 01 12 00"),
            ("apply 3 0 0 0 0", "chg 1 count 2 any 1 held 0000 0000 0000 edge 0000 0000 0000 src 01 11 00")]


def case_clock():
    """The masked-field clock over the FRC: whole fields of FRC ticks while masked (across the 16-bit wrap), nothing
    while unmasked (the VBL interrupt counts), a restart at each load and after an unmasked poll (no stale span). Poll:
    FRC value in hex, m when masked, r before it when a load begins. 1000 ticks a field here."""
    return [("clk 1000 0m 3e8m 7d0m bb8m", "3"),                  # 3 fields masked
            ("clk 1000 0m 1f4m 3e8m 5dcm", "1"),                  # 1.5 fields: one whole
            ("clk 1000 0m 2bcm 578m 834m bb8m", "3"),             # remainders carry: 700-tick polls, 3000 ticks
            ("clk 1000 0 3e8 7d0 bb8", "0"),                      # unmasked: the interrupt counts
            ("clk 1000 ff00m 2e8m 6d0m", "2"),                    # across the wrap (0x100 + 0x2e8 = 1000)
            ("clk 1000 0m 3e8m 9000 9100m 94e8m", "2"),           # an unmasked poll restarts: 0x9000-0x9100 not counted
            ("clk 1000 0m 3e8m 8000rm 83e8m", "2"),               # a load restarts the clock: 0x3e8-0x8000 not counted
            ("clk 0 0m 3e8m 7d0m", "0")]                          # no tick rate (external clock): never counts


def case_uppad():
    """A step's pad: presses since the last step OR the pad now within 8 fields (a slow frame); after a longer stretch without
    a step only the pad now (A, B, C and Start pressed at different moments of a load are not A+B+C+Start)."""
    return [("uppad 0020 0000 1", "0400"), ("uppad 0020 0080 8", "0c00"), ("uppad 0070 0080 9", "0800"),
            ("uppad 0070 0080 600", "0800"), ("uppad 00f0 0000 1", "0f00"), ("uppad 0000 0001 900", "2000")]


CASES = {"bundles": case_bundles, "span_rate": case_span_rate, "reset": case_reset, "bad": case_bad,
         "packets": case_packets, "due": case_due, "seats": case_seats, "wire": case_wire, "local": case_local,
         "padmap": case_padmap, "leave": case_leave, "apply": case_apply, "clock": case_clock,
         "uppad": case_uppad}

# (case it must fail, file, old text, new text)
MUTANTS = [
    ("leave", "tdd3_logic.h", "if ((t3_to_wire(local) & T3_LEAVE) == T3_LEAVE)", "if (t3_to_wire(local) & T3_LEAVE)"),
    ("leave", "tdd3_logic.h", "if ((t3_to_wire(local) & T3_LEAVE) == T3_LEAVE)", "if ((local & T3_LEAVE) == T3_LEAVE)"),
    ("leave", "tdd3_logic.h", "#define T3_LEAVE   0x0F00u", "#define T3_LEAVE   0x0700u"),
    ("leave", "ls_wire.h", " | (s->leave ? LS_LEAVING : 0)", ""),
    ("leave", "ls_wire.h", "#define LS_LEAVING  0x80", "#define LS_LEAVING  0x08"),
    ("padmap", "tdd3_logic.h", "return t3_from_wire(t3_wire_buttons(row, present, i));",
     "return t3_from_wire(t3_wire_buttons(row, present, (i + 1) % T3_SEATS));"),
    ("padmap", "tdd3_logic.h", "if (row[i] == LS_ABSENT)", "if (0)"),
    ("seats", "tdd3_logic.h", "n > T3_SEATS", "n > LS_NP"),
    ("wire", "tdd3_logic.h", "0x0100u, 0x0400u, 0x0200u, 0x0800u", "0x0100u, 0x0400u, 0x0400u, 0x0800u"),
    ("wire", "tdd3_logic.h", "0x0040u, 0x0080u, 0x0008u", "0x0040u, 0x0080u, 0x0004u"),
    ("local", "tdd3_logic.h", "pres[0] ? btn[0]", "pres[1] ? btn[0]"),
    ("local", "tdd3_logic.h", ") & TL_BUTTONS);", "));"),
    ("apply", "tdd3_logic.h", "(present >> p) & 1u", "1u"),
    ("reset", "ls_wire.h", "s->reset = 1;", "s->reset = 0;"),
    ("bad", "ls_wire.h", "if (b != s->c) {", "if (0) {"),
    ("bad", "ls_wire.h", "if (b & s->extra) {", "if (0) {"),
    ("bundles", "ls_wire.h", "s->cur[s->k++] |= b;", "s->cur[s->k++] |= (ls_u16)(b << 8);"),
    ("packets", "ls_wire.h", " | LS_RESETS | (s->leave", " | (s->leave"),
    ("due", "ls_wire.h", "pad != s->up_pad ||", ""),
    ("clock", "tdd3_logic.h", "if (!masked || !ticks) {", "if (!ticks) {"),
    ("clock", "tdd3_logic.h", "(frc - c->last) & 0xFFFFu", "(frc - c->last)"),
    ("clock", "tdd3_logic.h", "c->on = 0;      /* a load begins */", "(void)c;"),
    ("clock", "tdd3_logic.h", "c->acc -= ticks;", "c->acc = 0;"),
    ("uppad", "tdd3_logic.h", "fields_since_step <= T3_ACC_FIELDS", "fields_since_step < 100000u"),
    ("uppad", "tdd3_logic.h", "#define T3_ACC_FIELDS 8u", "#define T3_ACC_FIELDS 0u"),
]


def step_quits(src):
    """What in hook.c's ls_step could end the game on a bundle's pads (P1's A+B+C+Start once did: every console reset
    itself at that run, before any helper knew). Under R11's leave the hook only says LEAD 0x80, and the helper ends
    the game and resets the consoles (switchboard becbe1f, sbhelper.py _leave_for)."""
    body = src.split("static void __attribute__((noinline)) ls_step(void)", 1)[1].split("\n}\n", 1)[0]
    return [w for w in ("t_end", "sysres", "quit") if w in body]


class Leave(unittest.TestCase):
    def test_a_bundle_never_ends_the_step(self):
        src = (HERE / "hook.c").read_text()
        self.assertEqual(step_quits(src), [])
        bad = src.replace("    L.run++;\n    restore_irq(sr);\n    if (t_cnt_owned)",
                          "    L.run++;\n    restore_irq(sr);\n    if (t3_quit(row, t_present))\n        WHY(1), t_end();\n"
                          "    if (t_cnt_owned)", 1)
        self.assertNotEqual(bad, src)
        self.assertEqual(step_quits(bad), ["t_end", "quit"])            # the check can fail

    def test_each_parse_is_judged(self):
        src = (HERE / "hook.c").read_text()
        parse = src.split("u32 tdd_parse_c(void)", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("t3_field(&L, p);", parse)


def run_variants(script, mutants=MUTANTS):
    """Builds host_test.c as is and once per mutant in one container; returns each variant's output lines."""
    tmp = Path(tempfile.mkdtemp(prefix="tdd3-host-"))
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
    """Case names whose lines differ from the expected ones."""
    bad = {}
    for (case, cmd, exp), got in zip(plan, lines + [None] * (len(plan) - len(lines))):
        if got != exp:
            bad.setdefault(case, (cmd[:60], exp, got))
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

    def test_bundles(self):
        self.check("bundles")

    def test_span_rate(self):
        self.check("span_rate")

    def test_reset(self):
        self.check("reset")

    def test_bad(self):
        self.check("bad")

    def test_packets(self):
        self.check("packets")

    def test_due(self):
        self.check("due")

    def test_seats(self):
        self.check("seats")

    def test_wire(self):
        self.check("wire")

    def test_local(self):
        self.check("local")

    def test_padmap(self):
        self.check("padmap")

    def test_leave(self):
        self.check("leave")

    def test_apply(self):
        self.check("apply")

    def test_clock(self):
        self.check("clock")

    def test_uppad(self):
        self.check("uppad")

    def test_every_mutant_fails_its_case(self):
        missed = [(k, MUTANTS[k][0]) for k in range(len(MUTANTS)) if MUTANTS[k][0] not in self.mut[k]]
        self.assertEqual(missed, [])


DISC, SWB, VAL12 = (os.environ.get(k) for k in ("TDD3_DISC", "TDD3_SWB", "TDD3_VAL12"))


def track_files(cue, paths):
    """The named files of a cue's Track 01 (paths under the root, '/'-separated), read with R11's mkdisc.py."""
    sys.path.insert(0, SWB)
    import mkdisc
    t = mkdisc.Track(Path(cue).parent / mkdisc.parse_cue(cue)[0])
    pvd = t.user(16)
    root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
    out = {}
    for path in paths:
        d = root
        parts = path.split("/")
        for q in parts[:-1]:
            r = mkdisc.find(t, d[0], d[1], q)
            d = r[2], r[3]
        r = mkdisc.find(t, d[0], d[1], parts[-1])
        out[path] = t.extent(r[2], r[3])
    return out


def site_files():
    import mk3dd
    return mk3dd, sorted({e[0] for e in mk3dd.SITES})


@unittest.skipUnless(DISC and SWB and (HERE / "build" / "hook.sym").exists(),
                     "needs TDD3_DISC (the built SBTDD3 cue), TDD3_SWB (R11's checkout) and build/")
class Layout(unittest.TestCase):
    """The built disc: every val12 site holds this hook's entry, val12's carve or the original word; /RALLY/0 carries
    the hook where the stub copies it, the stub leaves the mailbox alone and zeroes past the hook; the title names the
    3P rules."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(HERE))
        cls.mk, names = site_files()
        cls.f = track_files(DISC, ["RALLY/" + n for n in names] + ["GAMEINFO/GAMEINFO.BIN"])
        cls.sym = cls.mk.symbols(HERE / "build" / "hook.sym")

    def test_every_site(self):
        mk = self.mk
        for e in mk.SITES:
            b = self.f["RALLY/" + e[0]]
            self.assertEqual(mk.u32(b, mk.site_off(e[0], e[1])), mk.new_word(e, self.sym), "%s %08X" % e[:2])

    def test_hook_image_and_stub(self):
        mk, b = self.mk, self.f["RALLY/0"]
        hook = (HERE / "build" / "hook.bin").read_bytes()
        o = 0x06061FC8 - mk.LOAD
        self.assertEqual(b[o:o + len(hook)], hook)
        self.assertEqual(b[o + len(hook):o + mk.HOOK_SPAN], bytes(mk.HOOK_SPAN - len(hook)))   # bss ships as zeros
        self.assertLessEqual(self.sym["_hook_end"], mk.HOOK_BASE + mk.HOOK_SPAN)
        self.assertEqual(mk.u32(b, mk.REBASE), 0)
        self.assertEqual(mk.u32(b, mk.HDR_DEST), 0x060FC000)
        zero = [(mk.u32(b, mk.ZERO + 8 * i), mk.u32(b, mk.ZERO + 8 * i + 4)) for i in range(mk.u32(b, mk.ZERO_N))]
        copy = [tuple(mk.u32(b, mk.COPY + 12 * i + 4 * j) for j in range(3)) for i in range(mk.u32(b, mk.COPY_N))]
        self.assertEqual((zero, copy), (mk.NEW_ZERO, mk.NEW_COPY))
        for a, n in zero:
            self.assertFalse(a < mk.MAILBOX + 4 and mk.MAILBOX - 4 < a + n, "zero %08X+%X hits the mailbox" % (a, n))
            self.assertFalse(n and a < mk.HOOK_BASE + mk.HOOK_SPAN and mk.HOOK_BASE < a + n, "zero %08X+%X hits the hook" % (a, n))
        for d, _, n in copy:
            self.assertFalse(d < mk.MAILBOX + 4 and mk.MAILBOX - 4 < d + n, "copy %08X+%X hits the mailbox" % (d, n))

    def test_title_names_the_3p_rules(self):
        self.assertEqual(self.f["GAMEINFO/GAMEINFO.BIN"][8:8 + 23], b"THREE DIRTY DWARVES 3P" + bytes(1))


def debug_symbols(sym):
    """The rig-only build's symbols (TDD3_DEBUG) found in a hook.sym's names."""
    return sorted(n for n in sym if n.startswith(("_t_dbg", "_dbg_", "_t_ld_log", "_t_ld_run", "_t_ld_n")))


@unittest.skipUnless((HERE / "build" / "hook.sym").exists(), "needs build/ (build.sh)")
class ReleaseHasNoDebug(unittest.TestCase):
    """build/hook.bin (what mk3dd.py puts on a disc by default) carries none of the rig-only build; the rig-only build,
    when built, carries them, so the check can fail."""

    def test_release(self):
        import mk3dd
        self.assertEqual(debug_symbols(mk3dd.symbols(HERE / "build" / "hook.sym")), [])

    @unittest.skipUnless((HERE / "build" / "dbg" / "hook.sym").exists(), "needs build/dbg (build.sh debug)")
    def test_rig_build_is_seen(self):
        import mk3dd
        self.assertIn("_t_dbg_op", debug_symbols(mk3dd.symbols(HERE / "build" / "dbg" / "hook.sym")))


@unittest.skipUnless(VAL12 and SWB and (HERE / "build" / "hook.sym").exists(),
                     "needs TDD3_VAL12 (the val12 cue) and TDD3_SWB")
class Patcher(unittest.TestCase):
    def test_patches_val12_and_refuses_anything_else(self):
        sys.path.insert(0, str(HERE))
        mk, names = site_files()
        files = {k.split("/", 1)[1]: v for k, v in track_files(VAL12, ["RALLY/" + n for n in names]).items()}
        hook = (HERE / "build" / "hook.bin").read_bytes()
        sym = mk.symbols(HERE / "build" / "hook.sym")
        new = mk.patch_files(files, hook, sym)
        sites = {(e[0], mk.site_off(e[0], e[1]) & ~3) for e in mk.SITES}
        for n in names:
            for i in range(len(files[n])):
                if files[n][i] != new[n][i]:
                    ok = (n, i & ~3) in sites or (n == "0" and (0x31C <= i < 0x3A0 or
                                                                0x58FC8 <= i < 0x58FC8 + mk.HOOK_SPAN))
                    self.assertTrue(ok, "%s +%X changed" % (n, i))
        for f, off in (("0", mk.ZERO + 8 * 4 + 4), ("0", mk.site_off("0", 0x0602E8F4)),
                       ("LOGO/LOGO.OVL", mk.site_off("LOGO/LOGO.OVL", 0x060601D4))):
            bad = dict(files)
            b = bytearray(bad[f])
            b[off + 3] ^= 1
            bad[f] = bytes(b)
            with self.assertRaises(SystemExit):
                mk.patch_files(bad, hook, sym)


if __name__ == "__main__":
    unittest.main()
