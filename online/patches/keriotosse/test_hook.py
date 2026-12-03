#!/usr/bin/env python3
"""The hook's pure logic against the helper's own encoders (online/sbhelper/sbhelper.py), and the built disc's layout.

  python test_hook.py            (needs Docker with the switchboard-build image for the host compiler)

host_test.c is built from ls_wire.h and ker4_logic.h with the image's gcc and fed one script; every case's lines must
match. Each mutant (a one-line change to those headers) is built the same way and must fail the case named with it,
so the cases can fail. The layout cases read build/ and out/ when mkker4.py has made them (skipped otherwise)."""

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


def h(b):
    return bytes(b).hex()


def case_bundles():
    rnd = random.Random(7)
    out, prev = [("init 4", "ok")], sb.ls_row([0] * 4, W)
    for f in range(70):
        cur = sb.ls_row([rnd.choice([0, 0x8000, 0x0400, 0x1008, 0xFFF8, 0x0800]) for _ in range(4)], W)
        out.append(("setrun %d" % f, "ok"))
        out.append(("rx " + h(sb.ls_down(f, prev, cur, W)), "ok"))
        exp = " ".join("%04x" % int.from_bytes(cur[i * 2:i * 2 + 2], "big") for i in range(4))
        out.append(("row %d" % f, exp))
        prev = cur
    out.append(("state", "rx_next 70 run 69 v2 0 v3 0 every 0 rx_bad 0 reset 0"))
    return out


def case_span_rate():
    prev, cur = sb.ls_row([0] * 4, W), sb.ls_row([0x8000, 0, 0x0400, 0], W)
    return [("init 4", "ok"), ("rx " + h(sb.ls_down(0, prev, cur, W)), "ok"),
            ("rx " + h(sb.ls_span(1, 3)), "ok"), ("row 3", "8000 0000 0400 0000"),
            ("state", "rx_next 4 run 0 v2 0 v3 0 every 0 rx_bad 0 reset 0"),
            ("rx " + h(sb.ls_span(4, 0)), "ok"), ("state", "rx_next 4 run 0 v2 1 v3 0 every 0 rx_bad 0 reset 0"),
            ("rx " + h(sb.ls_rate(4, 1)), "ok"), ("state", "rx_next 4 run 0 v2 1 v3 1 every 1 rx_bad 0 reset 0"),
            ("rx " + h(sb.ls_rate(4, sb.LS_UPK)), "ok"),
            ("state", "rx_next 4 run 0 v2 1 v3 1 every 0 rx_bad 0 reset 0")]


def case_reset():
    """The helper's RESET (a switch, a restart, or one console left: the session ends) resets the console."""
    return [("init 4", "ok"), ("rx " + h(sb.ls_pad_reset(sb.ls_reset())), "ok"),
            ("state", "rx_next 0 run 0 v2 0 v3 0 every 0 rx_bad 0 reset 1")]


def case_bad():
    prev, cur = sb.ls_row([0] * 4, W), sb.ls_row([0x1000, 0, 0, 0x2000], W)
    bad = bytearray(sb.ls_down(0, prev, cur, W))
    bad[-1] ^= 0x55
    two = sb.ls_down(0, sb.ls_row([0, 0], W), sb.ls_row([0, 0], W), W)   # a valid 2-seat bundle...
    wide = bytes([sb.SYNC, 1, 0x04, 0x00, 0x10]) + bytes([sb.ls_chk(bytes([1, 0x04, 0x00, 0x10]))])  # ...seat 3 in 2
    return [("init 4", "ok"), ("rx " + h(bad), "ok"), ("state", "rx_next 0 run 0 v2 0 v3 0 every 0 rx_bad 1 reset 0"),
            ("rx " + h(sb.ls_down(0, prev, cur, W)), "ok"), ("row 0", "1000 0000 0000 2000"),
            ("init 2", "ok"), ("rx " + h(two), "ok"), ("rx " + h(wide), "ok"),
            ("state", "rx_next 1 run 0 v2 0 v3 0 every 0 rx_bad 1 reset 0")]


def case_packets():
    out = [("init 4", "ok")]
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
    return [("init 4", "ok"), ("take 0400", "0400"), ("due 0400 1 0", "1"),        # v1: every run
            ("rx " + h(sb.ls_span(0, 0)), "ok"), ("rx " + h(sb.ls_down(0, sb.ls_row([0] * 4, W),
                                                                       sb.ls_row([0] * 4, W), W)), "ok"),
            ("due 0400 1 0", "0"), ("due 0401 1 0", "1"), ("due 0400 0 0", "1"), ("due 0400 1 1", "1")]


def case_seats():
    out = [("seats %x" % sb.ls_start_seed(n, 2), str(n)) for n in (1, 2, 3, 4)]
    out += [("seats %x" % sb.ls_start_seed(5, 2), "0"), ("seats %x" % sb.ls_start_seed(4, 1), "0"),
            ("seats %x" % (0x12340402), "0"), ("seats 0", "0")]
    return out


def case_local():
    return [("local ff 0 ff 0", "0000"), ("local ff ffff 02 7fff", "8000"), ("local 02 fffe 02 0000", "0000"),
            ("local e0 0000 15 fbff", "0400")]


def case_padmap():
    """Console k's pad is seat k and player k; an absent seat at run 0 and seats past the session have no buttons."""
    A = "%x" % sb.LS_ABSENT[2]
    return [("present 4 0 8000 4000 2000 1000 0", "f"),
            ("buttons f 8000 4000 2000 1000", "8000 4000 2000 1000"),
            ("present 4 0 8000 %s 2000 1000 0" % A, "d"),
            ("present 4 1 8000 4000 2000 1000 d", "d"),          # later runs keep the run-0 mask
            ("buttons d 8000 4000 2000 1000", "8000 0000 2000 1000"),
            ("present 2 0 0400 0800 0 0 0", "3"),
            ("buttons 3 0400 0800 0100 0200", "0400 0800 0000 0000"),
            ("buttons f ffff 0 0 0", "0000 0000 0000 0000"),     # a sync mark is no buttons
            ("buttons f 0 0807 0 0", "0000 0800 0000 0000")]     # bits below L are never a button


def case_leave():
    """R11's leave (switchboard becbe1f, lsnet.h LS_LEAVING): St A C B held together in one field of this console's
    own pad says LEAD 0x80 on every v3 packet from then on (the helper idles our pad and ends our part of the game, or
    the whole game when we are its host). Four buttons pressed in different fields add up in the step's pad but are no
    leave (three-dirty-dwarves NOTES: presses over a load added up to A+B+C+Start). The pad itself goes up as it is."""
    base = 3 | sb.LS_LEAD_EVERY | sb.LS_LEAD_RESET
    out = [("init 4", "ok"), ("rx " + h(sb.ls_rate(0, 1)), "ok"),
           ("field 0 0800", "0800 0"), ("field 0800 0400", "0c00 0"), ("field 0c00 0300", "0f00 0"),
           ("field 0 0e00", "0e00 0"), ("field 0 0700", "0700 0"), ("field 0 0b08", "0b08 0"),
           ("pkt 10 0f00 42 3", h(sb.ls_up(10, 0x0F00, 0x42, W, lead=base))),
           ("field 0400 8f08", "8f08 1"),
           ("pkt 11 8f08 42 3", h(sb.ls_up(11, 0x8F08, 0x42, W, lead=base | sb.LS_LEAD_LEAVE))),
           ("field 0 0", "0000 1"),
           ("pkt 12 0 42 3", h(sb.ls_up(12, 0, 0x42, W, lead=base | sb.LS_LEAD_LEAVE))),
           ("init 2", "ok"), ("field 0 0f00", "0f00 1"),                  # before the rate: A5 carries no LEAD
           ("pkt 13 0f00 41 1f", h(sb.ls_up(13, 0x0F00, 0x41, W))),
           ("rx " + h(sb.ls_rate(0, sb.LS_UPK)), "ok"),
           ("pkt 14 0 41 1f", h(sb.ls_up(14, 0, 0x41, W, lead=31 | sb.LS_LEAD_RESET | sb.LS_LEAD_LEAVE)))]
    got = sb.LsUpParser(W).feed(bytes.fromhex(out[10][1]))
    assert got == [(11, 0x8F08, 0x42, base | sb.LS_LEAD_LEAVE)], got
    assert sb.LS_LEAD_LEAVE == 0x80
    return out


def case_steppad():
    """A step's pad: every press since the last step (k4_field), but never A+B+C+Start unless one field held all four
    (our player's leave). Pressed in different fields over a load, the four would add up to a pad the game acts on in
    a bundle: on the previous disc a guest's held A+B+C+Start in the bundles reset all four consoles at one run
    (rig 2026-12-03, the path in the game not located); R11's helper idles only a pad its LEAD says is leaving."""
    return [("init 4", "ok"), ("step 0800 0700", "0000 0"), ("step 0c00 8300", "8000 0"), ("step 0f08 0", "0008 0"),
            ("step 0400 0300", "0700 0"), ("step 0 0f00", "0f00 1"), ("step 0800 0700", "0f00 1"),
            ("step 0 0", "0000 1")]


CASES = {"bundles": case_bundles, "span_rate": case_span_rate, "reset": case_reset, "bad": case_bad,
         "packets": case_packets, "due": case_due, "seats": case_seats, "local": case_local, "padmap": case_padmap,
         "leave": case_leave, "steppad": case_steppad}

# (case it must fail, file, old text, new text)
MUTANTS = [
    ("leave", "ker4_logic.h", "if ((pad & K4_LEAVE) == K4_LEAVE)", "if (((acc | pad) & K4_LEAVE) == K4_LEAVE)"),
    ("leave", "ker4_logic.h", "if ((pad & K4_LEAVE) == K4_LEAVE)", "if (pad & K4_LEAVE)"),
    ("leave", "ker4_logic.h", "return acc | pad;", "return pad;"),
    ("leave", "ls_wire.h", " | (s->leave ? LS_LEAVING : 0)", ""),
    ("steppad", "ker4_logic.h", "        p &= ~K4_LEAVE;", ""),
    ("steppad", "ker4_logic.h", "if (!s->leave && (p & K4_LEAVE) == K4_LEAVE)", "if (!s->leave && (p & K4_LEAVE))"),
    ("leave", "ls_wire.h", "#define LS_LEAVING  0x80", "#define LS_LEAVING  0x08"),
    ("padmap", "ker4_logic.h", "return row[i] & K4_BUTTONS;", "return row[(i + 1) % LS_NP] & K4_BUTTONS;"),
    ("padmap", "ker4_logic.h", "if (row[i] == LS_ABSENT)", "if (0)"),
    ("reset", "ls_wire.h", "s->reset = 1;", "s->reset = 0;"),
    ("bad", "ls_wire.h", "if (b != s->c) {", "if (0) {"),
    ("bad", "ls_wire.h", "if (b & s->extra) {", "if (0) {"),
    ("bundles", "ls_wire.h", "s->cur[s->k++] |= b;", "s->cur[s->k++] |= (ls_u16)(b << 8);"),
    ("seats", "ker4_logic.h", "n > LS_NP", "n > 12"),
    ("local", "ker4_logic.h", "~data[i] & K4_BUTTONS", "~data[i]"),
    ("packets", "ls_wire.h", " | LS_RESETS | (s->leave", " | (s->leave"),
    ("due", "ls_wire.h", "pad != s->up_pad ||", ""),
]


def run_variants(script):
    """Builds host_test.c as is and once per mutant in one container; returns each variant's output lines."""
    tmp = Path(tempfile.mkdtemp(prefix="ker4-host-"))
    try:
        variants = [("base", {})] + [("m%d" % k, {f: (old, new)}) for k, (_, f, old, new) in enumerate(MUTANTS)]
        sh = ["set -e"]
        for name, edits in variants:
            d = tmp / name
            d.mkdir()
            for f in ("host_test.c", "ls_wire.h", "ker4_logic.h"):
                text = (HERE / f).read_text()
                if f in edits:
                    old, new = edits[f]
                    assert text.count(old) == 1, (name, f, old)
                    text = text.replace(old, new)
                (d / f).write_text(text, newline="\n")
            sh.append("gcc -std=c99 -O1 -Wall -Wextra %s -o %s/t %s/host_test.c" % ("-Werror" if name == "base" else "-w",
                                                                                name, name))
            sh.append("%s/t < script.txt > %s/out.txt" % (name, name))
        (tmp / "script.txt").write_text(script, newline="\n")
        (tmp / "run.sh").write_text("\n".join(sh) + "\n", newline="\n")
        r = subprocess.run(["docker", "run", "--rm", "-v", "%s:/t" % tmp.as_posix(), "-w", "/t", IMAGE,
                            "sh", "run.sh"], capture_output=True, text=True, env=dict(os.environ, MSYS_NO_PATHCONV="1"))
        if r.returncode:
            raise RuntimeError("host build failed:\n" + r.stdout + r.stderr)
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

    def test_local(self):
        self.check("local")

    def test_padmap(self):
        self.check("padmap")

    def test_leave(self):
        self.check("leave")

    def test_steppad(self):
        self.check("steppad")

    def test_every_mutant_fails_its_case(self):
        missed = [(k, MUTANTS[k][0]) for k in range(len(MUTANTS)) if MUTANTS[k][0] not in self.mut[k]]
        self.assertEqual(missed, [])


def step_quits(src):
    """What in hook.c's ls_step could end the game on a bundle's pads (P1's A+B+C+Start once did: every console reset
    itself at that run, before any helper knew). Under R11's leave the hook only says LEAD 0x80, and the helper ends
    the game and resets the consoles (switchboard becbe1f, sbhelper.py _leave_for)."""
    body = src.split("static void ls_step(void)", 1)[1].split("\n}\n", 1)[0]
    return [w for w in ("ker_end", "sysres", "quit") if w in body]


class Leave(unittest.TestCase):
    def test_a_bundle_never_ends_the_step(self):
        src = (HERE / "hook.c").read_text()
        self.assertEqual(step_quits(src), [])
        bad = src.replace("    L.run++;\n    restore_irq(sr);\n}", "    L.run++;\n    restore_irq(sr);\n"
                          "    if (k4_quit(row, k4_present_mask))\n        ker_end();\n}", 1)
        self.assertNotEqual(bad, src)
        self.assertEqual(step_quits(bad), ["ker_end", "quit"])          # the check can fail

    def test_the_vbl_and_the_step_judge_each_field(self):
        src = (HERE / "hook.c").read_text()
        self.assertEqual(src.count("k4_field(&L, "), 1)                # ker_vbl_core
        self.assertEqual(src.count("k4_step_pad(&L, "), 1)             # ls_step


DISC, SWB, K10A = (os.environ.get(k) for k in ("KER4_DISC", "KER4_SWB", "KER4_K10A"))


def track_files(cue, names):
    """The named files of a cue's Track 01, read with R11's mkdisc.py helpers."""
    sys.path.insert(0, SWB)
    import mkdisc
    t = mkdisc.Track(Path(cue).parent / mkdisc.parse_cue(cue)[0])
    pvd = t.user(16)
    root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
    out = {}
    for d, f in names:
        dr = mkdisc.find(t, *root, d)
        r = mkdisc.find(t, dr[2], dr[3], f)
        out[d + "/" + f] = t.extent(r[2], r[3])
    return out


@unittest.skipUnless(DISC and SWB and (HERE / "build" / "hook.sym").exists(),
                     "needs KER4_DISC (the built SBKER4 cue), KER4_SWB (R11's checkout) and build/")
class Layout(unittest.TestCase):
    """The built disc: /KERI/0 carries the hook where the K10a stub copies its glue, the kernel calls it, the stub
    leaves the mailbox alone, and GAMEINFO names the 4P rules."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(HERE))
        import mkker4
        cls.mk = mkker4
        cls.f = track_files(DISC, [("KERI", "0"), ("GAMEINFO", "GAMEINFO.BIN")])
        cls.sym = mkker4.symbols(HERE / "build" / "hook.sym")

    def test_hook_image_and_kernel_words(self):
        k0, mk = self.f["KERI/0"], self.mk
        hook = (HERE / "build" / "hook.bin").read_bytes()
        o = 0x06027298 - mk.LOAD
        self.assertEqual(k0[o:o + len(hook)], hook)
        self.assertEqual(k0[o + len(hook):o + 0x5790], bytes(0x5790 - len(hook)))   # bss ships as zeros
        for site, _, name in mk.HOOKS:
            self.assertEqual(mk.u32(k0, 0x1000 + site - 0x06004000), self.sym[name])

    def test_stub_keeps_the_mailbox_and_names_no_buffer(self):
        k0, mk = self.f["KERI/0"], self.mk
        self.assertEqual(mk.u32(k0, mk.STUB_REBASE), 0)
        for i in range(mk.u32(k0, mk.STUB_ZERO_N)):
            a, n = mk.u32(k0, mk.STUB_ZERO + 8 * i), mk.u32(k0, mk.STUB_ZERO + 8 * i + 4)
            self.assertFalse(a < mk.MAILBOX + 4 and mk.MAILBOX - 4 < a + n, "zero range %08X+%X hits the mailbox" % (a, n))
        for i in range(mk.u32(k0, mk.STUB_COPY_N)):
            d, _, n = (mk.u32(k0, mk.STUB_COPY + 12 * i + 4 * j) for j in range(3))
            self.assertFalse(d < mk.MAILBOX + 4 and mk.MAILBOX - 4 < d + n, "copy %08X+%X hits the mailbox" % (d, n))
        self.assertLessEqual(self.sym["_hook_end"], 0x060FB790)

    def test_title_names_the_4p_rules(self):
        self.assertEqual(self.f["GAMEINFO/GAMEINFO.BIN"][8:8 + 14], b"KERIOTOSSE 4P" + bytes(1))


@unittest.skipUnless(K10A and SWB and (HERE / "build" / "hook.sym").exists(), "needs KER4_K10A (the K10a cue) and KER4_SWB")
class Patcher(unittest.TestCase):
    def test_patches_k10a_and_refuses_anything_else(self):
        import mkker4
        k0 = track_files(K10A, [("KERI", "0")])["KERI/0"]
        hook = (HERE / "build" / "hook.bin").read_bytes()
        sym = mkker4.symbols(HERE / "build" / "hook.sym")
        new = mkker4.patch_keri0(k0, hook, sym)
        diff = [i for i in range(len(k0)) if k0[i] != new[i]]
        self.assertTrue(all(i in range(0x248, 0x2C0) or i in range(0x1000, 0x1000 + 0x130E8) or
                            i in range(0x1E298, 0x1E298 + 0x5790) for i in diff))
        for off in (mkker4.STUB_ZERO + 8 * 3 + 4, 0x1000 + 0xA4):          # another zero table; another kernel
            bad = bytearray(k0)
            bad[off] ^= 1
            with self.assertRaises(SystemExit):
                mkker4.patch_keri0(bytes(bad), hook, sym)



R1_POOLS = {0x0602260C: 0x060225C0, 0x060226D0: 0x06022670}    # GAME5 VBL hook's slRandom pool word -> its sole loader


def game5_table():
    """ker_game5_online's KER_R1_FIX entries: {addr: (orig, value)}."""
    t = (HERE / "ker_patches.h").read_text().split("/* @table ker_game5_online ", 1)[1].split("/* @end */", 1)[0]
    r1 = t.split("#ifdef KER_R1_FIX", 1)[1].split("#endif", 1)[0] if "#ifdef KER_R1_FIX" in t else ""
    out = {}
    for line in r1.splitlines():
        if line.strip().startswith("KP("):
            a, w, o, v = (x.strip() for x in line.split("KP(", 1)[1].split(")", 1)[0].split(","))
            out[int(a, 16)] = (int(w), int(o, 16), v)
    return out


class R1Fix(unittest.TestCase):
    """K11's R1 fix (xbandpatcher 33210b3, d28 audit 4.2 B): GAME5's per-VBL lightning hook draws a private LCG online,
    never the lockstep RNG (0x060FFF3C, the check word)."""

    def test_game5_table_redirects_both_vbl_draws(self):
        self.assertEqual(game5_table(), {a: (4, 0x06012270, "KV_G5RAND") for a in R1_POOLS})
        self.assertIn("#define KV_G5RAND  ((u32)ker_g5_rand)", (HERE / "ker_patches.h").read_text())

    def test_built_with_the_fix(self):
        mk = (HERE / "Makefile").read_text()
        self.assertEqual(mk.count("-DKER_R1_FIX"), 2, "CFLAGS and the ker_asm.o rule")

    @unittest.skipUnless((HERE / "build" / "hook.lst").exists(), "needs build/")
    def test_g5_rand_no_call_macl_kept_private_state(self):
        lst = (HERE / "build" / "hook.lst").read_text().split("<_ker_g5_rand>:", 1)[1].split(chr(10) * 2, 1)[0]
        ins = [" ".join(ln.split(chr(9))[2:]).strip() for ln in lst.splitlines() if ln.count(chr(9)) >= 2]
        body = ins[:ins.index("rts") + 2]
        ops = [x.split()[0] for x in body]
        for op in ("jsr", "bsr", "jmp", "braf", "bsrf", "trapa"):
            self.assertNotIn(op, ops)
        self.assertFalse([x for x in body if "mach" in x or "gbr" in x], body)
        self.assertEqual([x for x in body if "macl" in x], ["sts macl,r3", "sts macl,r0", "lds r3,macl"])
        self.assertIn("<_ker_g5_seed>", lst)
        self.assertNotIn("60fff3c", lst.lower())
        sym = {ln.split()[2]: int(ln.split()[0], 16) for ln in (HERE / "build" / "hook.sym").read_text().splitlines()
               if len(ln.split()) == 3}
        self.assertEqual(sym["_ker_g5_seed"] & 3, 0)

    @unittest.skipUnless(K10A and SWB, "needs KER4_K10A (the K10a cue) and KER4_SWB")
    def test_orig_on_the_k10a_disc_and_sole_loaders(self):
        g5 = track_files(K10A, [("KERI", "GAME5.BIN")])["KERI/GAME5.BIN"]
        base = 0x0601D000
        for a in R1_POOLS:
            self.assertEqual(struct.unpack_from(">I", g5, a - base)[0], 0x06012270)
        loads = {a: [] for a in R1_POOLS}
        for o in range(0, len(g5) - 1, 2):
            op = (g5[o] << 8) | g5[o + 1]
            if op >> 12 == 0xD:
                t = ((base + o + 4) & ~3) + (op & 0xFF) * 4
                if t in loads:
                    loads[t].append(base + o)
        self.assertEqual(loads, {a: [ld] for a, ld in R1_POOLS.items()})

if __name__ == "__main__":
    unittest.main()
