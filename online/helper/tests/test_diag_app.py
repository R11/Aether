#!/usr/bin/env python3
"""The diagnostics app: the room's Diagnostics opens it on every console; the host builds the test plan on its TV (or
the helper's page or ctl), runs it, reads the table, edits and runs again, and leaves back to the room. Every plan's
results go to a JSON file beside the helper's state. Also the room's fourth delay choice, Per player (edge).
/usr/bin/python3 -m unittest -v test_diag_app"""

import json
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_diag  # noqa: E402
test_diag.HERE_SB = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "sb")
import test_rooms  # noqa: E402
from test_web import Page, LAN_HOST  # noqa: E402

sb = test_diag.sb
BM = test_rooms.BM
B, C, A, START, UP, DOWN, LEFT, RIGHT = 0x1, 0x2, 0x4, 0x8, 0x10, 0x20, 0x40, 0x80


def text(lines):
    return "\n".join(t for _, t in lines)


class Plan(unittest.TestCase):
    def test_the_presets_and_quick_is_two_30_s_runs(self):
        self.assertEqual([p[0] for p in sb.DG_PLANS], ["One paint test", "Speeds x edge/adaptive", "Sync methods",
                                                       "Quick"])
        p = sb.DgPlan()
        self.assertEqual((p.name, p.units, len(p.runs)), ("One paint test", 4, 1))     # 2 minutes by default
        p.load(3)
        self.assertEqual((p.name, p.units), ("Quick", 1))
        self.assertEqual([(r["speed"], r["sync"]) for r in p.runs], [("Standard", "adaptive"), ("fastest", "edge")])

    def test_editing_a_run_and_the_settings(self):
        p = sb.DgPlan()
        p.load(3)
        p.speed(0, 1)                                       # Standard -> Each console's best
        p.sync(1, -1)                                       # edge -> at breaks
        self.assertEqual([(r["speed"], r["sync"]) for r in p.runs], [("best", "adaptive"), ("fastest", "breaks")])
        self.assertEqual(p.name, "Quick, edited")
        p.sync(0, 2)                                        # adaptive -> fixed (last run's) -> fixed 2
        self.assertEqual((p.runs[0]["sync"], p.runs[0]["n"]), ("fixed", 2))
        p.add()
        self.assertEqual(len(p.runs), 3)
        self.assertEqual(p.runs[2], p.runs[1])              # a new run is like the last one
        p.remove(0)
        self.assertEqual(len(p.runs), 2)
        p.presses_by(1)
        p.length_by(1)
        self.assertEqual((p.presses, p.units), ("fighter", 4))     # auto-mash -> fighter; 30 s -> 2 minutes
        for _ in range(20):
            p.add()
        self.assertEqual(len(p.runs), sb.DgPlan.MAX_RUNS)
        for _ in range(20):
            p.remove(0)
        self.assertEqual(len(p.runs), 1)                    # never none

    def test_set_from_the_page_or_ctl_and_bad_values_are_refused(self):
        p = sb.DgPlan()
        self.assertIsNone(p.apply(dict(preset="quick", presses="shooter", length=300,
                                       runs=["Fast/fixed4", "best/edge", "standard/room"])))
        self.assertEqual((p.presses, p.units), ("shooter", 10))
        self.assertEqual([(r["speed"], r["sync"], r["n"]) for r in p.runs],
                         [("Fast", "fixed", 4), ("best", "edge", None), ("Standard", "room", None)])
        d = p.to_dict()
        self.assertEqual(d["runs"][0], dict(speed="Fast", sync="fixed", n=4, label="Fast, fixed 4"))
        self.assertEqual((d["presses"], d["length_s"]), ("shooter", 300))
        for bad in (dict(preset="nope"), dict(presses="kick"), dict(length=45), dict(runs=["Warp/edge"]),
                    dict(runs=["Fast/sideways"]), dict(runs=[]), dict(runs=["Fast/edge"] * 65),
                    dict(runs=["Fast/fixed31"]), dict(length=510)):
            self.assertIsNotNone(p.apply(bad), bad)
        self.assertIsNone(p.apply(dict(check="always")))
        self.assertEqual(p.check, "always")
        self.assertIsNotNone(p.apply(dict(check="sometimes")))
        self.assertEqual(p.presses, "shooter")              # a refused set changes nothing

    def test_presses_and_length_ride_in_the_seed(self):
        for k, (name, _) in enumerate(sb.DG_PRESSES):
            seed = sb.pt_seed(0xFFFFFFFF, name != "players", 10, sb.dg_press_profile(name))
            self.assertEqual((seed & 1, sb.pt_runs(seed)), (int(name != "players"), sb.PT_RUNS * 10), name)
            self.assertEqual(seed >> sb.PT_PRESS_SHIFT & 7, sb.dg_press_profile(name))
        pats = {}
        for name in ("mash", "fighter", "shooter", "puzzle"):
            seed = sb.pt_seed(0x1234, True, 1, sb.dg_press_profile(name))
            pats[name] = [sb.pt_auto(seed, 7, r) for r in range(600)]
        self.assertEqual(len({tuple(v) for v in pats.values()}), 4)        # four different patterns
        downs = {n: sum(1 for r in range(1, 600) if v[r] & ~v[r - 1]) for n, v in pats.items()}
        self.assertLess(downs["puzzle"], downs["mash"] / 4)                 # sparse
        self.assertGreater(sum(1 for x in pats["shooter"] if x & 1), 500)  # fire held


class Menu(unittest.TestCase):
    def menu(self):
        p = sb.DgPlan()
        return p, sb.DgMenu(p)

    def test_the_rows_fit_the_screen_and_say_what_each_does(self):
        p, m = self.menu()
        p.load(1)
        for _ in range(4):
            p.add()
        lines = m.lines("2 of 2 ready: press START to test", results=True)
        self.assertLessEqual(len(lines), 24)
        self.assertTrue(all(len(t) <= 40 for _, t in lines), lines)
        t = text(lines)
        for want in ("DIAGNOSTICS", "Preset: Speeds x edge/adaptive, edited", "Presses: Auto-mash",
                     "Length: 2 min each run", "Run 1: Standard, adaptive", "Run 8: Fastest, edge", "Run the plan",
                     "Show the last results", "Leave diagnostics", "2 of 2 ready"):
            self.assertIn(want, t)
        self.assertNotIn("Add a run", t)                   # eight is the most

    def test_keys_edit_the_plan_and_start_runs_it(self):
        p, m = self.menu()
        self.assertIsNone(m.key(RIGHT))                     # preset: the next one
        self.assertEqual(p.name, "Speeds x edge/adaptive")
        m.key(LEFT)
        m.key(LEFT)
        self.assertEqual(p.name, "Quick")
        m.key(DOWN)
        m.key(LEFT)                                         # presses: the one before auto-mash
        self.assertEqual(p.presses, "players")
        m.key(DOWN)
        m.key(RIGHT)
        self.assertEqual(p.units, 4)
        m.key(DOWN)
        self.assertIn("> Speed check: when needed", text(m.lines("")))
        m.key(RIGHT)
        self.assertEqual(p.check, "always")
        m.key(DOWN)                                         # run 1
        m.key(RIGHT)                                        # Standard -> best
        m.key(A)                                            # adaptive -> fixed
        self.assertEqual((p.runs[0]["speed"], p.runs[0]["sync"]), ("best", "fixed"))
        m.key(B)                                            # removed
        self.assertEqual([(r["speed"], r["sync"]) for r in p.runs], [("fastest", "edge")])
        m.key(DOWN)                                         # Add a run
        self.assertIn("> Add a run", text(m.lines("")))
        m.key(A)
        self.assertEqual(len(p.runs), 2)
        self.assertEqual(m.key(START), "run")
        m.sel = 0
        m.key(UP)                                           # round to the last row
        self.assertIn("> Leave diagnostics", text(m.lines("")))
        self.assertEqual(m.key(A), "leave")
        m.key(UP)
        self.assertIn("> Run the plan", text(m.lines("")))
        self.assertEqual(m.key(A), "run")


def dg_key(h, bits):
    """The disc's LAB_START: a button pressed while the helper's screen is up."""
    con = h.L.diag.con
    h.lt.from_saturn(sb.lt_pack(sb.LT_CTRL, bytes([sb.LAB_START]) + struct.pack(">IH", con.session, bits), 0))


class AppBase(test_rooms.Rooms):
    BM = test_diag.FromTheRoom.BM
    two = test_diag.FromTheRoom.test_room

    def step(self, dt=0.25, skip=()):
        super().step(dt, skip)
        for h in self.h:
            h.pump()

    def setUp(self):
        super().setUp()
        self.h = []
        for k, v in (("PT_RUNS", 240), ("PT_CUTOFF", 60), ("DG_LINE_FIELDS", 120)):
            self.addCleanup(setattr, sb, k, getattr(sb, k))
            setattr(sb, k, v)
        self.out = tempfile.mkdtemp()
        self.addCleanup(lambda: [os.remove(os.path.join(self.out, f)) for f in os.listdir(self.out)] and
                        os.rmdir(self.out))

    def opened(self):
        a, b = self.two()
        for h in self.h:
            h.disc.cfg["exit_back_s"] = 1e9
        a.diag.results_dir = self.out
        self.assertEqual(a.rooms.run_test(open_app=True), (0, 2))
        self.until(lambda: all(h.L.diag.active() for h in self.h), 20, "the start reaches every console's helper")
        for h in self.h:
            h.load()
        self.until(lambda: all(p["state"] == "ready" for p in a.diag.players.values()), 60, "both ready")
        self.advance(5)
        return a, b



class App(AppBase):
    """From the room's Diagnostics row: the menu, a 2-run Quick plan, the table, an edit, a second run, the results
    files, and Leave diagnostics back to the room."""

    def test_it_opens_on_the_menu_and_waits_for_the_host(self):
        a, b = self.opened()
        self.assertFalse(a.diag.go)                         # nothing runs by itself
        host, guest = "\n".join(self.h[0].shows[-1]), "\n".join(self.h[1].shows[-1])
        self.assertIn("Run the plan", host)
        self.assertIn("2 of 2 ready: press START to test", host)
        self.assertIn("The host is setting up the test plan", guest)
        self.assertIn("One paint test", guest)
        dg_key(self.h[1], START)                            # a guest's START does nothing
        self.advance(2)
        self.assertFalse(a.diag.go)

    def test_edit_run_see_the_table_edit_run_again_and_leave(self):
        a, b = self.opened()
        for k in (LEFT,):                                   # One paint test -> Quick
            dg_key(self.h[0], k)
        self.advance(1)
        self.assertEqual(a.diag.plan.name, "Quick")
        self.assertIn("Preset: Quick", "\n".join(self.h[0].shows[-1]))
        self.assertIn("Quick", "\n".join(self.h[1].shows[-1]))         # the guest sees the plan change
        dg_key(self.h[0], START)
        self.until(lambda: a.diag.stage == "over", 3000, "every run of the first plan")
        self.advance(4)
        self.assertEqual(len(a.diag.runs), 2)
        self.assertTrue(all(r["v"]["identical"] for r in a.diag.runs), [r["v"] for r in a.diag.runs])
        for h in self.h:
            shown = "\n".join(h.shows[-1])
            self.assertIn("PAINT TESTS: Quick", shown)
            self.assertIn("All runs done", shown)
        self.assertIn("A: edit the plan", "\n".join(self.h[0].shows[-1]))
        files = sorted(os.listdir(self.out))
        self.assertEqual(len(files), 1)
        with open(os.path.join(self.out, files[0])) as f:
            res = json.load(f)
        self.assertEqual(res["plan"]["name"], "Quick")
        self.assertEqual(len(res["runs"]), 2)
        self.assertTrue(res["runs"][0]["v"]["snaps"])                   # the 10 s snapshots
        self.assertIn("speeds", res["consoles"][0])
        dg_key(self.h[0], A)                                # back to the menu
        self.advance(1)
        self.assertIn("Run the plan", "\n".join(self.h[0].shows[-1]))
        for k in (DOWN, DOWN, DOWN, DOWN, LEFT):            # run 1: Standard -> Fast
            dg_key(self.h[0], k)
        self.advance(1)
        self.assertEqual(a.diag.plan.runs[0]["speed"], "Fast")
        dg_key(self.h[0], START)
        self.until(lambda: a.diag.stage == "over" and a.diag.plan_name == "Quick, edited", 3000, "the second plan")
        self.advance(4)
        self.assertEqual(a.diag.runs[0]["speed"], "Fast")
        self.assertTrue(all(r["v"]["identical"] for r in a.diag.runs))
        self.assertEqual(len(os.listdir(self.out)), 2)
        dg_key(self.h[0], A)
        self.advance(1)
        a.diag.menu.sel = 0
        dg_key(self.h[0], UP)
        self.advance(1)
        self.assertIn("> Leave diagnostics", "\n".join(self.h[0].shows[-1]))
        dg_key(self.h[0], A)                                # Leave diagnostics
        self.until(lambda: all(h.disc.after_exit or not h.disc.connected for h in self.h), 30,
                   "every disc told to leave")
        for h in self.h:
            h.L.diag.left()                                 # each console's menu says HELLO
        self.until(lambda: a.rooms.room().phase == sb.PH_IDLE, 20, "the room is back")
        self.assertEqual(a.rooms.room().game, self.BM)

    def test_a_plan_run_before_a_console_is_up_waits_for_it(self):
        """Hardware 12-18: the plan was run while the MiSTer's disc was still loading; its paint run seated only the
        host, and the MiSTer showed the table without having played."""
        a, b = self.two()
        for h in self.h:
            h.disc.cfg["exit_back_s"] = 1e9
        a.diag.results_dir = self.out
        self.assertEqual(a.rooms.run_test(open_app=True), (0, 2))
        self.until(lambda: all(h.L.diag.active() for h in self.h), 20, "the start reaches every console's helper")
        a.diag.remote("set", dict(runs=["Standard/adaptive"], length=30))
        self.assertTrue(a.diag.remote("run", {})[0])
        self.h[0].load()
        self.until(lambda: a.diag.players[a.hid]["state"] == "ready", 60, "the host ready")
        self.advance(8)
        self.h[1].load()
        self.until(lambda: a.diag.stage == "over", 3000, "the plan")
        self.assertEqual(sorted(a.diag.plays), sorted([a.hid, b.hid]))
        self.assertTrue(a.diag.runs[0]["v"]["identical"], a.diag.runs[0]["v"])
        self.assertEqual(len(a.diag.runs[0]["v"]["rows"]), 2, a.diag.runs[0]["v"])

    def test_leaving_ends_it_even_when_a_console_never_comes_back(self):
        a, b = self.opened()
        a.diag.remote("leave", {})
        self.until(lambda: a.rooms.room().phase == sb.PH_IDLE, sb.DG_LEAVE_S + 20, "the room is back")

    def test_remote_drive_set_run_and_read_the_results(self):
        a, b = self.opened()
        ok, st = b.diag.remote("run", {})
        self.assertFalse(ok)                                # only the host drives it
        ok, st = a.diag.remote("set", dict(preset="Quick", presses="puzzle", runs=["Standard/adaptive",
                                                                                   "Standard/edge"]))
        self.assertTrue(ok, st)
        self.assertEqual(st["plan"]["presses"], "puzzle")
        self.assertIn("Presses: Puzzle sparse", "\n".join(self.h[0].shows[-1]) + "\n".join(
            t for _, t in a.diag.host_view()))
        ok, st = a.diag.remote("run", {})
        self.assertTrue(ok, st)
        ok, st = a.diag.remote("run", {})
        self.assertFalse(ok)                                # one plan at a time
        self.until(lambda: a.diag.stage == "over", 3000, "the plan")
        ok, st = a.diag.remote("state", {})
        self.assertEqual(st["stage"], "over")
        self.assertEqual([r["label"] for r in st["runs"]], ["Standard, adaptive", "Standard, edge"])
        self.assertTrue(all(r["v"]["identical"] for r in st["runs"]))
        self.assertTrue(st["file"].startswith(self.out))
        for h in self.h:
            self.assertEqual(h.paint.model.seed >> sb.PT_PRESS_SHIFT & 7, sb.dg_press_profile("puzzle"))


class SpeedCheck(AppBase):
    """The 4-speed check (about 7 minutes on hardware) runs only when a run needs it (Fastest or Best), once, and its
    results serve every later plan; "before this plan" measures again."""

    def setUp(self):
        super().setUp()
        self.lines = 0
        start = sb.DgConsole._start

        def counted(con, step):
            self.lines += step["probe"] == sb.LAB_LINE
            return start(con, step)
        sb.DgConsole._start = counted
        self.addCleanup(setattr, sb.DgConsole, "_start", start)

    def lines_run(self):
        return self.lines

    def test_a_plan_of_named_speeds_skips_it_then_fastest_measures_once_and_reuses_it(self):
        a, b = self.opened()
        a.diag.remote("set", dict(runs=["Standard/adaptive", "Fast/adaptive"], length=30))
        self.assertEqual(a.diag.remote("run", {})[0], True)
        self.until(lambda: a.diag.stage == "over", 3000, "the named-speed plan")
        self.assertEqual(self.lines_run(), 0)                          # no speed check
        self.assertTrue(all(r["v"]["identical"] for r in a.diag.runs), [r["v"] for r in a.diag.runs])
        self.assertEqual(a.diag.runs[1]["speeds"], {a.hid.hex(): "Fast", b.hid.hex(): "Fast"})
        a.diag.remote("set", dict(runs=["fastest/adaptive"]))
        a.diag.remote("run", {})
        self.until(lambda: a.diag.stage == "over" and a.diag.plan_k == 2, 3000, "the Fastest plan")
        n = self.lines_run()
        self.assertEqual(n, 2 * len(sb.DG_SPEEDS))                      # measured once, every speed, both consoles
        a.diag.remote("run", {})
        self.until(lambda: a.diag.stage == "over" and a.diag.plan_k == 3, 3000, "the same plan again")
        self.assertEqual(self.lines_run(), n)                          # the results reused
        a.diag.remote("set", dict(check="always"))
        a.diag.remote("run", {})
        self.until(lambda: a.diag.stage == "over" and a.diag.plan_k == 4, 3000, "measured again")
        self.assertEqual(self.lines_run(), 2 * n)


class PaintDisc(unittest.TestCase):
    def test_every_paint_run_starts_lsnet_afresh(self):
        """Hardware 12-18: run 2 of a plan left at frame 0 on every console: the disc kept lsnet's state (its run,
        queue, v2/v3) from run 1, so the next session began past its own end."""
        src = open(os.environ.get("PAINT_C_UNDER_TEST") or os.path.join(test_diag.HERE_SB, "linktest", "paint.c")).read()
        body = src[src.index("int paint_run("):]
        reset, seed = body.find("memset(&S, 0, sizeof(S));"), body.find("ls_take_seed(")
        self.assertTrue(0 <= reset < seed, "lsnet's S is cleared before the session's seed")


class Remote(Page):
    """The page and ctl reach the same controls."""

    def test_the_page_opens_sets_runs_and_reads_it(self):
        a, b = self.group("A", "B", games={sb.LT_MATCH: "AETHER ONLINE DIAGNOSTICS TOOL", BM: "SATURN BOMBERMAN"})
        wa, wb = self.page(a), self.page(b)
        for w in (wa, wb):
            w.C.H.client_games[sb.LT_MATCH] = "AETHER ONLINE DIAGNOSTICS TOOL"
        self.advance(sb.GAMES_ASK_S + 2)
        self.do(wa, op="create")
        self.advance(2.5)
        self.do(wb, op="join", room="%08x" % self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "joined")
        st, reply = self.do(wb, op="diag", do="open")
        self.assertEqual(st, 403)                           # the host's
        st, reply = self.do(wa, op="diag", do="open")
        self.assertEqual(st, 200, reply)
        self.until(lambda: a.diag.active(), 10, "open")
        st, reply = self.do(wa, op="diag", do="set", presses="fighter", length=30, runs=["fastest/edge"])
        self.assertEqual(st, 200, reply)
        self.assertEqual(reply["diag"]["plan"]["runs"][0]["label"], "Fastest, edge")
        status, _, body, _ = wa.handle("GET", "/api/diag", "", LAN_HOST, b"", "192.168.1.30")
        self.assertEqual(status, 200)
        d = json.loads(body.decode())
        self.assertEqual((d["active"], d["host"], d["plan"]["presses"], d["plan"]["length_s"]),
                         (True, True, "fighter", 30))
        st, reply = self.do(wa, op="diag", do="set", presses="kick")
        self.assertEqual(st, 409)
        st, reply = self.do(wa, op="diag", do="leave")
        self.assertEqual(st, 200)

    def test_ctl_diag_words(self):
        (a,), (wa,) = self.pages("A")
        out = sb.diag_ctl(a.diag, a.rooms, ["state"])
        self.assertTrue(out.startswith("ok diag"), out)
        self.assertFalse(json.loads(out.split("\n", 1)[1])["active"])
        self.assertTrue(sb.diag_ctl(a.diag, a.rooms, ["run"]).startswith("error"))
        self.assertTrue(sb.diag_ctl(a.diag, a.rooms, ["open"]).startswith("error"))    # no room
        self.assertTrue(sb.diag_ctl(a.diag, a.rooms, ["bogus"]).startswith("error"))
        a.diag.plan.load(0)
        out = sb.diag_ctl(a.diag, a.rooms, ["set", "preset=Quick", "presses=shooter", "length=300",
                                            "runs=Fast/fixed4,best/edge"])
        self.assertTrue(out.startswith("ok diag"), out)
        self.assertEqual((a.diag.plan.presses, a.diag.plan.units, len(a.diag.plan.runs)), ("shooter", 10, 2))
        self.assertTrue(sb.diag_ctl(a.diag, a.rooms, ["set", "length=7"]).startswith("error"))


class EdgeDelay(test_rooms.Rooms):
    """The room's fourth delay choice: each console decides its own delay (edge) for the next game, without a helper
    restart; when a playing helper cannot, the room's previous mode and a news line naming it."""

    def room(self, a_cap=True, b_cap=True):
        a, b = self.group("A", "B")
        for l, cap in ((a, a_cap), (b, b_cap)):
            l.sync, l.edge_cap = "host", cap
            l._info_all()
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
        self.advance(2.0)
        a.rooms.create()
        a.rooms.set_game(BM)
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "joined")
        return a, b

    def play(self, a, b):
        self.assertEqual(a.rooms.start(), (0, 2))
        self.advance(1.0)
        for l in (a, b):
            l.set_local(game=BM, where=sb.W_SWITCHBOARD)
        self.advance(2.0)
        self.assertTrue(a.ls.go(BM))

    def test_the_mode_is_the_fourth_choice_and_every_member_sees_it(self):
        a, b = self.room()
        self.assertEqual(sb.DELAY_MODES[sb.DM_EDGE], "edge")
        self.assertEqual(a.rooms.set_delay_mode(sb.DM_FIXED), (0, sb.DM_FIXED))
        self.assertEqual(a.rooms.do("delay", mode=sb.DM_EDGE), (0, sb.DM_EDGE))
        self.until(lambda: b.rooms.room().dmode == sb.DM_EDGE, 5, "B sees it")
        self.assertEqual(b.rooms.room_tail()[-1], sb.DM_EDGE)
        self.assertEqual(b.rooms.view()["room"]["delay_mode"], "edge")

    def test_every_helper_can_so_the_game_plays_edge_though_both_default_to_host(self):
        a, b = self.room()
        a.rooms.set_delay_mode(sb.DM_EDGE)
        self.play(a, b)
        self.assertIsNotNone(a.ls.edge)

    def test_one_helper_cannot_so_the_previous_mode_and_the_news_names_it(self):
        a, b = self.room(b_cap=False)
        a.rooms.set_delay_mode(sb.DM_BREAKS)
        a.rooms.set_delay_mode(sb.DM_EDGE)
        self.play(a, b)
        self.assertIsNone(a.ls.edge)
        self.assertEqual(a.ls.delay_mode(), sb.DM_BREAKS)
        a.ls._adapt_delay()
        self.assertEqual(a.ls.relay.breaks, sb.LS_BREAK_RUNS)
        news = a.rooms.room().news[1]
        self.assertIn("B", news)
        self.assertIn("at breaks", news.lower())


if __name__ == "__main__":
    unittest.main()
