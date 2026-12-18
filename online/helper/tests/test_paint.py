#!/usr/bin/env python3
"""The paint test's picture: the helper's model (sbhelper.py PaintModel) against the disc's (linktest/paintlogic.h,
built for the host), the same inputs giving the same picture and one swapped press another, the report through the
rows, the verdict and the stall sums.
/usr/bin/python3 -m unittest -v test_paint"""

import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_lobby  # noqa: E402

sb = test_lobby.sb
HERE = os.path.dirname(os.path.abspath(__file__))
SB = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sb")
PAINT_H = os.environ.get("PAINT_UNDER_TEST") or os.path.join(SB, "linktest", "paintlogic.h")


def mash(seed):
    """A seat's buttons: a press about every third run, from its own random stream."""
    rng = random.Random(seed)
    return [0 if rng.random() < 0.6 else 1 << rng.randrange(15) for _ in range(sb.PT_RUNS)]


def play(seats, seed, delay=4, presses=None, extra=None, absent=(), fields=1800, stalls=0):
    """Every console's PaintModel fed the rows of a session at delay; each sends what pt_local says. extra: (seat, run,
    button) one console alone presses (a desync). Returns the models, the rows and the reports sent."""
    presses = presses or [mash(seed * 31 + s) for s in range(seats)]
    con = [sb.PaintModel(seats, seed) for _ in range(seats)]
    mine = [bytes(sb.PT_REP)] * seats
    sent, rows = [], []
    r = 0
    while not all(c.done for i, c in enumerate(con) if i not in absent) and r < 4000:
        local = []
        for s in range(seats):
            b = presses[s][r] if r < len(presses[s]) else 0
            local.append(sb.PT_ABSENT if s in absent else sb.pt_local(con[s], r, b, mine[s]))
        sent.append(local)
        row = sent[r - delay] if r >= delay else [0] * seats
        row = [sb.PT_ABSENT if s in absent else p for s, p in enumerate(row)]
        rows.append(row)
        for s, c in enumerate(con):
            if s in absent:
                continue
            was = c.frozen_run
            c.row(r, row)
            if extra and extra[0] == s and r == extra[1]:
                c.press(r, s, extra[2])
            if was is None and c.frozen_run is not None:
                mine[s] = sb.pt_report_bytes(c.crc, fields + s, stalls + s)
        r += 1
    return con, rows


class Model(unittest.TestCase):
    def test_same_inputs_same_picture_on_every_console(self):
        con, _ = play(4, 0x1234)
        crcs = {c.crc for c in con}
        self.assertEqual(len(crcs), 1)
        self.assertGreater(con[0].presses, 1000)
        self.assertEqual(play(4, 0x1234)[0][0].crc, con[0].crc)

    def test_one_swapped_press_is_another_picture(self):
        p = [mash(7 * 31 + s) for s in range(3)]
        base = play(3, 7, presses=p)[0][0].crc
        r = next(i for i in range(200, sb.PT_RUNS) if p[0][i] and p[1][i] and p[0][i] != p[1][i])
        q = [list(x) for x in p]
        q[0][r], q[1][r] = p[1][r], p[0][r]                     # two players' presses at one run swapped
        self.assertNotEqual(play(3, 7, presses=q)[0][0].crc, base)

    def test_order_matters_a_later_press_wins(self):
        def cells(run, seat, b):
            m = sb.PaintModel(2, 9)
            m.press(run, seat, b)
            return {i for i, v in enumerate(m.pic) if v}
        run = next(r for r in range(1000) if cells(r, 0, 1) & cells(r, 1, 2))     # two blocks that overlap
        m = sb.PaintModel(2, 9)
        m.press(run, 0, 1)
        m.press(run, 1, 2)
        n = sb.PaintModel(2, 9)
        n.press(run, 1, 2)
        n.press(run, 0, 1)
        self.assertNotEqual(bytes(n.pic), bytes(m.pic))

    def test_the_reports_come_through_the_rows_and_the_verdict_is_yes(self):
        con, rows = play(3, 0xBEEF, fields=1830, stalls=4)
        host = sb.PaintModel(3, 0xBEEF)
        for r, row in enumerate(rows):
            host.row(r, row)
        self.assertTrue(host.done)
        self.assertEqual([host.report(s) for s in range(3)], [(con[0].crc, 1830 + s, 4 + s) for s in range(3)])
        v = sb.pt_verdict(host, ["A", "B", "C"], 5, [5, 6])
        self.assertTrue(v["identical"])
        self.assertAlmostEqual(v["rows"][1]["secs"], 1831 / 60.0)
        self.assertAlmostEqual(v["rows"][1]["stalled"], 31 / 60.0)
        self.assertEqual(v["rows"][2]["stalls"], 6)
        text = "\n".join(t for _, t in sb.pt_table(v))
        self.assertIn("Picture identical on all consoles: yes", text)
        self.assertIn("Input delay 5 frames (5-6)", text)
        self.assertTrue(all(len(t) <= 40 for _, t in sb.pt_table(v)))

    def test_a_desynced_console_makes_it_no(self):
        con, rows = play(3, 0xBEEF, extra=(2, 900, 3))
        self.assertNotEqual(con[2].crc, con[0].crc)
        host = sb.PaintModel(3, 0xBEEF)
        for r, row in enumerate(rows):
            host.row(r, row)
        v = sb.pt_verdict(host, ["A", "B", "C"], 4)
        self.assertFalse(v["identical"])
        self.assertEqual([x["same"] for x in v["rows"]], [True, True, False])
        self.assertIn("Picture identical on all consoles: no", "\n".join(t for _, t in sb.pt_table(v)))

    def test_an_empty_seat_never_holds_the_end_and_a_silent_one_is_cut_off(self):
        con, rows = play(3, 5, absent=(1,))
        self.assertTrue(con[0].done)
        self.assertLess(con[0].frozen_run, sb.PT_RUNS + 20)
        idle = [[0] * 3 for _ in range(sb.PT_RUNS + sb.PT_CUTOFF + 40)]
        m = sb.PaintModel(3, 5)
        for r, row in enumerate(idle):
            m.row(r, row)
        self.assertEqual(m.frozen_run, sb.PT_RUNS + sb.PT_CUTOFF)
        v = sb.pt_verdict(m, ["A", "B", "C"], 4)
        self.assertFalse(v["identical"])            # nobody reported


class Disc(unittest.TestCase):
    """paintlogic.h built for the host gives the helper's picture, end and reports for the same rows."""

    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.mkdtemp()
        inc = os.path.join(cls.tmp, "inc")
        os.mkdir(inc)
        shutil.copy(PAINT_H, os.path.join(inc, "paintlogic.h"))
        cls.exe = os.path.join(cls.tmp, "cpaint")
        subprocess.check_call([cc, "-std=gnu99", "-Wall", "-Werror", "-O1", "-I", inc, "-o", cls.exe,
                               os.path.join(HERE, "cpaint_main.c")])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_disc(self, seats, seed, rows, extra_cmds=()):
        cmds = ["seed %x seats %d" % (seed, seats)]
        cmds += ["row %x %s" % (r, " ".join("%x" % p for p in row)) for r, row in enumerate(rows)]
        cmds += list(extra_cmds) + ["end"]
        out = subprocess.run([self.exe], input="\n".join(cmds) + "\n", stdout=subprocess.PIPE,
                             universal_newlines=True, check=True).stdout.split("\n")
        return out

    def test_the_disc_and_the_helper_agree(self):
        con, rows = play(4, 0xC0FFEE, delay=6)
        out = self.run_disc(4, 0xC0FFEE, rows)
        end = next(x for x in out if x.startswith("frozen"))
        self.assertEqual(end, "frozen 1 %x crc %08x done 1 %x" % (con[0].frozen_run, con[0].crc, con[0].done_run))
        reports = sorted(x for x in out if x.startswith("report"))
        self.assertEqual(reports, ["report %d %08x %x %x" % (s, con[0].crc, 1800 + s, s) for s in range(4)])

    def test_the_length_in_the_seed_is_the_same_on_both(self):
        seed = sb.pt_seed(0xC0FFEE, 0, 2)
        con, rows = play(2, seed, delay=5)
        self.assertGreaterEqual(con[0].frozen_run, 2 * sb.PT_RUNS)
        out = self.run_disc(2, seed, rows)
        end = next(x for x in out if x.startswith("frozen"))
        self.assertEqual(end, "frozen 1 %x crc %08x done 1 %x" % (con[0].frozen_run, con[0].crc, con[0].done_run))

    def test_the_disc_sends_what_the_helper_expects(self):
        m = sb.PaintModel(2, 3)
        rows = [[0, 0]] * (sb.PT_RUNS + 2) + [[sb.PT_DONE_PAD, sb.PT_DONE_PAD]]
        for r, row in enumerate(rows):
            m.row(r, row)
        mine = sb.pt_report_bytes(m.crc, 1800, 7)
        runs = [5, sb.PT_RUNS - 1, sb.PT_RUNS, m.frozen_run] + [m.frozen_run + k for k in range(1, 10)] + \
            [m.frozen_run + 30]
        out = self.run_disc(2, 3, rows, ["local %x 8fff" % r for r in runs] + ["auto 1234 77 %x" % r for r in
                                                                                  range(40)])
        want = ["local %x %x" % (r, sb.pt_local(m, r, 0x8FFF, mine)) for r in runs]
        self.assertEqual([x for x in out if x.startswith("local")], want)
        self.assertEqual([x for x in out if x.startswith("auto")], ["auto %x" % sb.pt_auto(0x1234, 0x77, r)
                                                                    for r in range(40)])
        self.assertIn("local %x fff" % 5, want)                 # bit 15 is never a press

    def test_every_press_pattern_and_five_minutes_are_the_same_on_both(self):
        seeds = [sb.pt_seed(0xC0FFEE, True, 10, sb.dg_press_profile(n)) for n, _ in sb.DG_PRESSES]
        seeds.append(sb.pt_seed(0xC0FFEE, True, 1, sb.PT_SCRIPT,
                                [sb.PT_HEAVY, sb.PT_IDLE, sb.PT_BURSTY, sb.PT_FIGHTER]))
        out = self.run_disc(2, seeds[0], [], ["auto %x 77 %x" % (sd, r) for sd in seeds for r in range(0, 2100, 7)])
        self.assertEqual([x for x in out if x.startswith("auto")], ["auto %x" % sb.pt_auto(sd, 0x77, r)
                                                                    for sd in seeds for r in range(0, 2100, 7)])
        seed = sb.pt_seed(0xC0FFEE, 0, 10)
        out = self.run_disc(2, seed, [], ["local %x 1" % (sb.PT_RUNS * 10 - 1), "local %x 1" % (sb.PT_RUNS * 10)])
        self.assertEqual([x for x in out if x.startswith("local")], ["local %x 1" % (sb.PT_RUNS * 10 - 1),
                                                                     "local %x %x" % (sb.PT_RUNS * 10, sb.PT_DONE_PAD)])


if __name__ == "__main__":
    unittest.main()
