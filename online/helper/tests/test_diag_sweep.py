#!/usr/bin/env python3
"""Diagnostics test controls the host drives: a sweep of modes x presses x impairments in one request, each run's
mode parameters, impairment and length on every helper for that run only, the comparison table and the results the
page serves; a console that comes in late plays from the next run.
/usr/bin/python3 -m unittest -v test_diag_sweep"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_diag_app  # noqa: E402

sb = test_diag_app.sb


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class Units(unittest.TestCase):
    def test_a_run_object_and_its_checks(self):
        r, err = sb.dg_run(dict(sync="fixed", n=14, presses="script:idle,heavy", length=60,
                                params=dict(margin=2, lower=False), impair={"P2": dict(ms=80, loss=0.05)}))
        self.assertIsNone(err)
        self.assertEqual((r["sync"], r["n"], r["length"], r["params"]), ("fixed", 14, 60, dict(margin=2, lower=False)))
        for bad in (dict(sync="fixed", n=31), dict(presses="kick"), dict(length=45), dict(params=dict(warp=1)),
                    dict(params=dict(margin=11)), dict(params=dict(lower="maybe")), dict(impair={"P1": dict(ms=-1)}),
                    dict(impair={"P1": dict(loss=0.95)}), dict(impair={"P1": dict(lag=5)}), dict(colour="red"),
                    dict(presses="script:idle,idle,idle,idle,idle")):
            self.assertIsNotNone(sb.dg_run(bad)[1], bad)

    def test_a_sweep_is_every_mode_by_profile_by_impairment(self):
        runs, err = sb.dg_sweep(dict(modes=["adaptive", "fixed12", "edge"], profiles=["idle", "heavy"],
                                     impairs=[None, dict(label="P2 lossy", seats={"P2": dict(loss=0.05)})],
                                     length=60, repeat=2))
        self.assertIsNone(err)
        self.assertEqual(len(runs), 3 * 2 * 2 * 2)
        self.assertEqual([r["sync"] for r in runs[:6]], ["adaptive"] * 2 + ["fixed"] * 2 + ["edge"] * 2)
        self.assertEqual(runs[2]["n"], 12)
        self.assertEqual({r["presses"] for r in runs}, {"idle", "heavy"})
        self.assertTrue(all(r["impair"] == {"P2": dict(loss=0.05)} for r in runs[12:]))
        self.assertTrue(runs[12]["label"].endswith("P2 lossy"))
        self.assertTrue(all(r["length"] == 60 for r in runs))
        self.assertIsNotNone(sb.dg_sweep(dict(modes=["adaptive"] * 65))[1])
        self.assertIsNotNone(sb.dg_sweep(dict(modes=["sideways"]))[1])

    def test_script_seeds_each_quarter(self):
        sd = sb.pt_seed(0xC0FFEE, True, 4, sb.PT_SCRIPT, [sb.PT_IDLE, sb.PT_HEAVY])
        n = sb.pt_runs(sd)
        self.assertTrue(all(sb.pt_auto(sd, 1, r) == 0 for r in range(0, n // 4)))           # idle
        self.assertTrue(all(sb.pt_auto(sd, 1, r) for r in range(n // 4, n // 2)))          # heavy: every run
        self.assertTrue(all(sb.pt_auto(sd, 1, r) == 0 for r in range(n // 2, 3 * n // 4)))  # idle again

    def test_bursty_has_breaks_and_heavy_has_none(self):
        b = sb.pt_seed(5, True, 4, sb.PT_BURSTY)
        self.assertTrue(all(sb.pt_auto(b, 0, r) == 0 for r in range(120, 360)))
        self.assertTrue(any(sb.pt_auto(b, 0, r) for r in range(0, 120)))
        h = sb.pt_seed(5, True, 4, sb.PT_HEAVY)
        self.assertTrue(all(sb.pt_auto(h, 0, r) for r in range(0, 1000)))

    def test_net_impair_holds_loses_in_bursts_and_spikes(self):
        clk = Clock()
        imp = sb.NetImpair(dict(ms=50, jitter=20), clk, seed=1)
        for k in range(100):
            imp.take("out", bytes([k]), ("x", 1))
        self.assertEqual(imp.due(clk.t + 0.049), [])
        got = imp.due(clk.t + 0.071)
        self.assertEqual(len(got), 100)
        st = imp.stats()
        self.assertEqual(st["lost"], 0)
        self.assertTrue(50 <= st["mean_ms"] <= 70, st)
        lossy = sb.NetImpair(dict(loss=0.2, burst=4), clk, seed=2)
        runs, cur = [], 0
        for _ in range(20000):
            n0 = lossy.counts["lost"]
            lossy.take("in", b"", None)
            if lossy.counts["lost"] > n0:
                cur += 1
            elif cur:
                runs.append(cur)
                cur = 0
        self.assertAlmostEqual(lossy.stats()["loss"], 0.2, delta=0.03)
        self.assertAlmostEqual(sum(runs) / float(len(runs)), 4, delta=0.6)       # losses come in bursts of 4
        sp = sb.NetImpair(dict(spike_ms=3000, spike_every=10, spike_len=1), clk, seed=3)
        sp.take("out", b"a", None)                                              # in the spike
        clk.t += 2
        sp.take("out", b"b", None)                                              # after it
        self.assertEqual([d for _, d, _ in sp.due(clk.t + 0.001)], [b"b"])
        self.assertEqual([d for _, d, _ in sp.due(clk.t + 1.5)], [b"a"])

    def test_score_slope_is_per_minute_over_the_last_minute(self):
        snaps = [dict(t=t, el=t, behind=0.0, lag=0.5 + (0.0 if t <= 60 else (t - 60) / 60.0), run=t * 50, d=[8, 9],
                      wait=[3, 7], moved=2) for t in range(10, 130, 10)]
        run = dict(i=0, speed="Standard", sync="edge", units=4, v=dict(identical=True, snaps=snaps, rows=[
            dict(name="A", crc=1, same=True, stalled=0.5, stalls=3, delays=[8]),
            dict(name="B", crc=1, same=True, stalled=0.1, stalls=1, delays=[9])]))
        sc = sb.dg_score(run)
        self.assertAlmostEqual(sc["lag_slope"], 1.0, places=3)
        self.assertEqual((sc["worst_stalled_frames"], sc["late_delay"], sc["moved"]), (30, 9, 2))
        self.assertEqual([x["waited"] for x in sc["seats"]], [3, 7])
        self.assertEqual(len(sb.dg_compare_lines([sc])), 2)

class Sweep(test_diag_app.AppBase):
    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, sb, "DG_SNAP_S", sb.DG_SNAP_S)
        sb.DG_SNAP_S = 1.0

    def test_a_sweep_runs_each_run_with_its_own_settings_and_serves_the_comparison(self):
        a, b = self.opened()
        ok, st = a.diag.remote("sweep", dict(
            modes=[dict(sync="adaptive", params=dict(start=8, lower=False)), "fixed6"], profiles=["heavy"],
            impairs=[None, dict(label="B lossy", seats={"B": dict(ms=30, jitter=20, loss=0.1)})], length=30,
            go=True))
        self.assertTrue(ok, st.get("error"))
        self.assertEqual(len(st["plan"]["runs"]), 4)
        self.until(lambda: a.diag.stage == "over", 6000, "the sweep")
        runs = a.diag.runs
        self.assertTrue(all(r["v"]["identical"] for r in runs), [r["v"] for r in runs])
        self.assertTrue(min(runs[0]["v"]["delays"]) >= 8, runs[0]["v"]["delays"])      # its start param
        self.assertEqual(runs[1]["v"]["delays"], [6])
        self.assertNotIn("impaired", runs[0])
        lossy = runs[2]["impaired"]["B"]
        self.assertTrue(lossy["datagrams"] > 0 and lossy["lost"] > 0, lossy)
        self.assertIsNone(b.impair)                                   # off once the run is over
        for h in self.h:
            self.assertEqual(h.paint.model.seed >> sb.PT_PRESS_SHIFT & 7, sb.PT_HEAVY)
        ok, rec = a.diag.saved()
        self.assertTrue(ok)
        self.assertEqual(len(rec["compare"]), 4)
        self.assertTrue(all(c["lag_end"] is not None for c in rec["compare"]), rec["compare"])
        self.assertEqual(len(rec["files"]), 1)
        ok, old = a.diag.saved(rec["files"][0])
        self.assertTrue(ok)
        self.assertEqual(len(old["compare"]), 4)
        self.assertFalse(a.diag.saved("../" + rec["files"][0])[0])
        self.assertTrue(any(line.startswith("run ") for line in a.diag.plan_lines()))
        json.dumps(a.diag.remote("state", {})[1])


if __name__ == "__main__":
    unittest.main()
