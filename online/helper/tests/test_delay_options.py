#!/usr/bin/env python3
"""The delay methods' selectable options (DG_PARAMS), each off by default so a sweep compares old and new: at breaks
raising at once, adaptive lowering a step at a time, and edge_v2's estimator (a cap, a short window, raise at once,
lower after a hold, stall feedback, the lower median).
/usr/bin/python3 -m unittest -v test_delay_options"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_lockstep  # noqa: E402

sb = test_lockstep.sb


class Breaks(test_lockstep.RelayLower):
    def mashed(self, raise_now):
        r = self.relay()
        r.breaks, r.raise_now = sb.LS_BREAK_RUNS, raise_now
        pads = [lambda fr: fr & 0x3F, lambda fr: (fr * 3) & 0x3F]   # every frame changes: never a break
        self.play(r, pads, 6, 40)
        r.add_delay(5)
        self.play(r, pads, 40, 200)
        return r

    def test_a_raise_waits_for_a_break_that_never_comes(self):
        r = self.mashed(False)
        self.assertEqual((r.repeat, r.shift), (5, 0))

    def test_raise_now_makes_it_at_once_and_still_lowers_only_at_breaks(self):
        r = self.mashed(True)
        self.assertEqual((r.repeat, r.shift, r.inserted), (0, 5, 5))
        r.add_delay(-3)
        pads = [lambda fr: fr & 0x3F, lambda fr: (fr * 3) & 0x3F]
        self.play(r, pads, 200, 300)
        self.assertEqual((r.lower, r.skipped), (3, 0))


class LowerStep(test_lockstep.AdaptDelay):
    def test_lower_step_takes_one_frame_per_window(self):
        for step, want in ((None, 14 - (6 - 1 - sb.LS_LOWER_SPARE)), (1, 13)):
            ls, clock = self.ls()
            ls.tune = {} if step is None else dict(lower_step=step)
            r = ls.relay
            ls.links_of = {0: self.link(14, 1), 1: self.link(9, 3)}
            ls._adapt_delay()
            r.repeat, r.shift, r.changed = 0, 8, 100
            ls.links_of = {0: self.link(14, 1, held=9, held_from=140), 1: self.link(9, 3, held=6, held_from=500)}
            r.next = r.pnext = sb.LS_FLOOR_RUNS
            ls._adapt_delay()
            self.assertEqual(r.delay_now(), want, step)


class EdgeV2(unittest.TestCase):
    V2 = dict(raise_s=1.0, hold=10.0, ask_cap=20)

    def budget(self, frames):
        return (frames - 0.6) * sb.EDGE_FIELD_S

    def test_the_old_way_holds_a_spike_and_lowers_a_field_a_window(self):
        es = sb.EdgeSeats(2, 0.0)
        out = es.evaluate(1.0, 0, [self.budget(58), self.budget(8)], [6, 6])
        self.assertEqual(dict(out)[0], 58)                  # two seats: the "median" is the higher ask
        es.t_known = -100.0
        out = es.evaluate(es.next_t, 1000, [self.budget(10), self.budget(8)], [58, 8])
        self.assertEqual(dict(out)[0], 57)                  # a field per window

    def test_v2_caps_the_ask_and_takes_the_lower_median(self):
        es = sb.EdgeSeats(2, 0.0, v2=self.V2)
        out = dict(es.evaluate(1.0, 0, [self.budget(58), self.budget(8)], [6, 6]))
        self.assertEqual(out[0], 8 + sb.EDGE_SEAT_CAP)      # the lower median + the seat cap, under the ask cap
        es = sb.EdgeSeats(3, 0.0, v2=self.V2)
        out = dict(es.evaluate(1.0, 0, [self.budget(58), self.budget(50), self.budget(45)], [6, 6, 6]))
        self.assertEqual(out[0], 20)                        # the ask cap

    def test_v2_lowers_only_after_the_ask_sat_two_under_for_the_hold(self):
        es = sb.EdgeSeats(1, 0.0, v2=self.V2)
        es.t_known = -100.0
        t, d = 1.0, 12
        seen = []
        while t < 40:
            out = dict(es.evaluate(t, 0, [self.budget(9)], [d]))
            d = out.get(0, d)
            seen.append((t, d))
            t = es.next_t
        self.assertEqual([x for x in seen if x[0] < 11][-1][1], 12)          # not before the hold
        self.assertEqual(seen[-1][1], 11 - 1 if seen[-1][0] >= 31 else 11)
        out = dict(es.evaluate(es.next_t, 0, [self.budget(10)], [10]))        # ask 1 under: held
        self.assertNotIn(0, out)
        out = dict(es.evaluate(es.next_t, 0, [self.budget(13)], [10]))        # a raise: at once
        self.assertEqual(out[0], 13)

    def test_v2_a_seat_raised_for_stalls_is_not_lowered_under_that_for_a_while(self):
        es = sb.EdgeSeats(1, 0.0, v2=self.V2)
        es.t_known = -100.0
        self.assertEqual(es.stalled(5.0, 0, 0, 7), 8)
        t, d = 6.0, 8
        while t < 5.0 + sb.EDGE_FLOOR_S - 1:
            d = dict(es.evaluate(t, 0, [self.budget(4)], [d])).get(0, d)
            t = es.next_t
        self.assertEqual(d, 8)
        while t < 5.0 + sb.EDGE_FLOOR_S + 30:
            d = dict(es.evaluate(t, 0, [self.budget(4)], [d])).get(0, d)
            t = es.next_t
        self.assertLess(d, 8)


if __name__ == "__main__":
    unittest.main()
