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
import test_web  # noqa: E402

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

    def test_a_switch_while_playing_holds_fixed_n_and_is_logged(self):
        import tempfile
        out = tempfile.mkdtemp()
        clk = Clock()
        L = type("L", (), {"clock": clk, "diag": type("D", (), {"results_path": lambda self: out})()})()
        ls = sb.Lockstep.__new__(sb.Lockstep)
        ls._reset()
        ls.L, ls.sid, ls.game, ls.host, ls.seats, ls.srcs = L, 0x1234, 0xAEE297A9, True, 2, ["A", "B"]
        ls.relay = sb.LsRelay(2, 6, clk)
        ls.relay.consoles, ls.relay.lined_up = {0, 1}, True
        ls.t_first = ls.t0 = clk.t
        self.assertIsNotNone(ls.method(sb.DM_EDGE))
        self.assertIsNone(ls.method(sb.DM_FIXED, 11))
        ls.links_of = {0: dict(queue=sb.LS_QUEUE2, need=20, waits=1, wait_run=0, held=None, held_from=0),
                       1: dict(queue=sb.LS_QUEUE2, need=3, waits=1, wait_run=0, held=None, held_from=0)}
        ls._adapt_delay()
        self.assertEqual(ls.relay.delay_now(), 11)          # its ask of 20 moves nothing
        clk.t += 10
        ls._slog_snap(clk.t)
        with open(ls.slog) as f:
            lines = [json.loads(x) for x in f]
        self.assertEqual([x["ev"] for x in lines], ["switch", "snap"])
        self.assertEqual((lines[0]["mode"], lines[0]["n"]), ("fixed", 11))
        self.assertEqual(lines[1]["mode"], "fixed")
        os.remove(ls.slog)
        os.rmdir(out)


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

    def test_the_new_options_play_identical_pictures_on_an_impaired_link(self):
        a, b = self.opened()
        tunes, begin = [], sb.Lockstep._begin

        def seen(ls, *args, **kw):
            begin(ls, *args, **kw)
            tunes.append((ls.L.name, dict(ls.tune)))
        sb.Lockstep._begin = seen
        self.addCleanup(setattr, sb.Lockstep, "_begin", begin)
        ok, st = a.diag.remote("sweep", dict(
            modes=[dict(sync="breaks"), dict(sync="breaks", params=dict(raise_now=True)),
                   dict(sync="edge", params=dict(edge_v2=True, edge_stall=2))],
            profiles=["heavy"], impairs=[dict(label="B slow", seats={"B": dict(ms=80, jitter=40, loss=0.05)})],
            length=60, go=True))
        self.assertTrue(ok, st.get("error"))
        self.until(lambda: a.diag.stage == "over", 9000, "the sweep")
        runs = a.diag.runs
        self.assertTrue(all(r["v"]["identical"] for r in runs), [r["v"] for r in runs])
        self.assertTrue(all(r["impaired"]["B"]["lost"] > 0 for r in runs))
        got = sorted((n, sorted(t.items())) for n, t in tunes if t)
        self.assertEqual(got, [(n, sorted(t.items())) for n in "AB" for t in (dict(edge_stall=2, edge_v2=True),
                                                                              dict(raise_now=True))])

    def test_a_console_that_comes_in_late_plays_from_the_next_run(self):
        """Hardware 12-18: a console in its menu at the plan's start was left out of the whole plan."""
        a, b = self.two()
        for h in self.h:
            h.disc.cfg["exit_back_s"] = 1e9
        a.diag.results_dir = self.out
        self.assertEqual(a.rooms.run_test(open_app=True), (0, 2))
        self.until(lambda: all(h.L.diag.active() for h in self.h), 20, "the start reaches every console's helper")
        a.diag.remote("set", dict(runs=["Standard/adaptive", "Standard/adaptive"], length=30))
        self.assertTrue(a.diag.remote("run", {})[0])
        self.h[0].load()
        self.until(lambda: a.diag.stage == "paint", sb.DG_READY_WAIT_S + 120, "run 1 without B")
        self.h[1].load()
        self.until(lambda: a.diag.stage == "over", 6000, "the plan")
        self.assertEqual(len(a.diag.runs[0]["v"]["rows"]), 1, a.diag.runs[0]["v"])
        self.assertEqual(len(a.diag.runs[1]["v"]["rows"]), 2, a.diag.runs[1]["v"])
        self.assertTrue(a.diag.runs[1]["v"]["identical"])

    def test_the_method_changes_while_a_run_plays_and_the_picture_stays_the_same(self):
        a, b = self.opened()
        a.diag.remote("set", dict(runs=[dict(sync="adaptive", presses="mash", length=60)]))
        self.assertTrue(a.diag.remote("run", {})[0])
        self.until(lambda: a.ls is not None and a.ls.host and a.ls.relay is not None and a.ls.relay.next > 30, 600,
                   "the run plays")
        seen = []
        for mode, n in (("fixed", 9), ("breaks", None), ("fixed", 5), ("adaptive", None)):
            err, view = sb.method_set(a, mode, n)
            self.assertIsNone(err)
            self.assertEqual((view["mode"], view["n"]), (mode, n))
            f = a.ls.relay.next
            self.until(lambda: a.ls.relay.next > f + 40, 600, "frames after the switch")
            seen.append(a.ls.relay.delay + a.ls.relay.shift)
        self.assertEqual(seen[0], 9)
        self.assertEqual(seen[2], 5)
        self.assertEqual([x["mode"] for x in a.ls.switches], ["fixed", "breaks", "fixed", "adaptive"])
        self.assertIsNotNone(sb.method_set(b, "fixed", 6)[0])                  # only the room's host
        self.assertIsNotNone(sb.method_set(a, "fixed", 40)[0])
        self.assertIsNotNone(sb.method_set(a, "adaptive", None, dict(margin=2))[0])     # not while playing
        self.until(lambda: a.diag.stage == "over", 6000, "the run")
        self.assertTrue(a.diag.runs[0]["v"]["identical"], a.diag.runs[0]["v"])
        self.assertTrue({5, 9} <= set(a.diag.runs[0]["v"]["delays"]), a.diag.runs[0]["v"]["delays"])


def render_health(health):
    """The page's own renderHealth() run by node on the health the helper served."""
    import shutil
    import subprocess
    import tempfile
    page = sb.COMPANION_HTML
    js = page[page.index("<script>") + 8:page.rindex("</script>")]
    stub = ("const document = {getElementById: () => ({addEventListener() {}}), addEventListener() {}};\n"
            "const window = {scrollTo() {}}; const fetch = () => new Promise(() => {});\n")
    run = "\nprocess.stdout.write(renderHealth(%s, {age: 1}));\n" % json.dumps(health)
    d = tempfile.mkdtemp()
    try:
        f = os.path.join(d, "page.js")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(stub + js + run)
        return subprocess.check_output([test_web.NODE, f], timeout=30).decode("utf-8")
    finally:
        shutil.rmtree(d)


class MethodPage(test_web.Page):
    """The host flips the method from its page while a game plays: every console takes it at the same frame through
    the bundles, the page shows it, a guest cannot, and edge waits for the next start."""

    playing = test_web.LiveSwaps.playing
    runs = test_web.LiveSwaps.runs
    bundles = test_web.LiveSwaps.bundles

    def test_flip_the_method_mid_game_from_the_page(self):
        (a, b, c), (wa, wb, wc) = self.playing(("A", "B", "C"))
        self.runs(40)
        st, rep = self.do(wa, op="method", mode="fixed", n=12)
        self.assertEqual(st, 200, rep)
        self.runs(40)
        self.assertEqual(a.ls.relay.delay + a.ls.relay.shift, 12)
        self.assertEqual(self.do(wb, op="method", mode="adaptive")[0], 409)         # a guest cannot
        self.assertEqual(self.do(wa, op="method", mode="fixed", n=99)[0], 409)
        st, rep = self.do(wa, op="method", mode="breaks", params=dict(lower=False))
        self.assertEqual(st, 200, rep)
        self.runs(20)
        h = self.get(wa)["health"]
        self.assertEqual((h["method"]["mode"], h["method"]["params"]), ("breaks", dict(lower=False)))
        self.assertEqual([x["mode"] for x in h["method"]["switches"]], ["fixed", "breaks"])
        self.assertEqual(a.rooms.room().dmode, sb.DM_BREAKS)
        rows = [self.bundles(l, 4) for l in (a, b, c)]
        n = min(len(x) for x in rows)
        self.assertTrue(n > 60 and rows[0][:n] == rows[1][:n] == rows[2][:n])     # the same bundles on every console
        if test_web.NODE:
            html = render_health(self.get(wa)["health"])
            self.assertIn("Method: <b>breaks</b>", html)
            self.assertIn("Fixed 12", html)


if __name__ == "__main__":
    unittest.main()
