#!/usr/bin/env python3
"""--sync edge / Per player: a D_LS_EDGE counts only for the seat the session gave its (authenticated) sender; frames far
past the horizon and pads of a seat that was not dropped are not kept; the schedule a helper holds is bounded.
/usr/bin/python3 -m unittest -v test_edge_trust"""

import struct
import unittest

import test_rooms
import test_web
from test_lockstep import pad_of

sb = test_rooms.sb
BM = test_rooms.BM
FORGED = 0x40           # a pad pad_of() never gives


class Edge(test_web.Page):
    """A room's edge game on A (the lockstep host), B, C ...; `out` are linked helpers that stay in the lobby."""

    def playing(self, names, out=(), sit_out=(), sync="edge"):
        ls, ws = self.pages(*names)
        self.out = {}
        for l in ls:
            l.sync = sync
            l._info_all()
            l.ls = sb.Lockstep(l)
            buf = self.out[l.name] = bytearray()
            l.ls.deliver = (lambda b: lambda data: b.extend(data) or True)(buf)
        self.advance(2.0)
        room = [(l, w) for l, w in zip(ls, ws) if l.name not in out]
        a, wa = room[0]
        self.do(wa, op="create")
        self.do(wa, op="game", game="%08x" % BM)
        self.advance(2.5)
        rid = self.get(room[1][1])["rooms"][0]["id"]
        for _, w in room[1:]:
            self.do(w, op="join", room=rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == len(room), 5, "joined")
        for name, seat in sit_out:
            l = [x for x, _ in room if x.name == name][0]
            self.assertEqual(self.do(wa, op="seat", player=l.hid.hex(), seat=seat)[0], 200)
        self.assertEqual(self.do(wa, op="start")[0], 200)
        self.on = [l for l, _ in room]
        for l in self.on:
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.advance(2.0)
        for l in self.on:
            self.assertTrue(l.ls.go(BM), l.name)
            self.assertEqual(l.ls.edge is not None, sync == "edge", l.name)
        self.run = 0
        self.runs(40)
        return ls, ws

    def runs(self, n):
        for _ in range(n):
            for l in self.on:
                l.ls.from_saturn(sb.ls_up(self.run, pad_of(l.ls.src)(self.run)))
            self.run += 1
            self.advance(0.05, dt=0.05)

    def bundles(self, l):
        return [row for _, row in sb.LsDownParser(l.ls.seats).feed(bytes(self.out[l.name]))]

    def forge(self, frm, to, **fields):
        """frm sends `to` a D_LS_EDGE of to's session over their link, as any linked helper that heard the sid can."""
        e = to.ls.edge
        m = dict(seat=0, first=0, pads=[], have=[-1] * e.seats, horizon=0, budget=None, nsched=0, s0=0, sched=[],
                 relay=[])
        m.update(fields)
        frm._send(sb.D_LS_EDGE, struct.pack(">I", to.ls.sid) + sb.edge_pack(m, e.width), frm.peers[to.hid])
        self.advance(0.05, dt=0.05)

    def one_game(self, more=60):
        """Every console in the game plays on and gets the same bundles, none of them forged."""
        before = min(len(self.bundles(l)) for l in self.on)
        self.runs(more)
        rows = [self.bundles(l) for l in self.on]
        k = min(len(r) for r in rows)
        self.assertGreater(k, before + more // 2)
        for r in rows[1:]:
            self.assertEqual(r[:k], rows[0][:k])
        for l in self.on:
            for s in range(l.ls.edge.seats):
                self.assertNotIn(FORGED, l.ls.edge.pads[s].values(), "%s holds a forged pad of seat %d" % (l.name, s + 1))


class Seat(Edge):
    def test_a_linked_helper_outside_the_game_cannot_send_a_seats_pads(self):
        a, b, c, x = self.playing(("A", "B", "C", "X"), out=("X",))[0]
        e = a.ls.edge
        for seat in (0, 1, 2):          # the host's own seat too
            first = e.have[seat] + 1
            self.forge(x, a, seat=seat, first=first, pads=[FORGED] * 200)
            self.assertNotIn(FORGED, e.pads[seat].values(), "seat %d" % (seat + 1))
        for l in (a, b):                # nor is it a watcher whose lack of every frame holds the rest
            self.forge(x, l, seat=3, have=[-1] * 3)
            self.assertNotIn(3, l.ls.edge.peer_have, l.name)
        self.assertIn("X", a.ls.edge_drops)             # counted and logged, as a datagram edge_unpack refuses is
        self.one_game()

    def test_a_linked_helper_outside_the_game_cannot_pose_as_the_lockstep_host(self):
        a, b, c, x = self.playing(("A", "B", "C", "X"), out=("X",))[0]
        e = b.ls.edge
        sched, horizon = list(e.sched), e.horizon
        self.assertEqual(e.host_seat, 0)
        self.forge(x, b, seat=0, horizon=horizon + 100000, nsched=len(sched) + 1, s0=len(sched),
                   sched=[(e.next_rel + 5, 2, sb.EDGE_DROP)])
        self.assertEqual((e.sched, e.horizon), (sched, horizon))
        self.one_game()

    def test_a_player_cannot_send_another_seats_pads_or_the_hosts_schedule(self):
        a, b, c = self.playing(("A", "B", "C"))[0]
        ea, eb = a.ls.edge, b.ls.edge
        for seat in (0, 1):             # C as A (to A itself) and as B
            self.forge(c, a, seat=seat, first=ea.have[seat] + 1, pads=[FORGED] * 200)
            self.assertNotIn(FORGED, ea.pads[seat].values(), "seat %d" % (seat + 1))
        sched, horizon = list(eb.sched), eb.horizon
        self.forge(c, b, seat=0, horizon=horizon + 100000, nsched=len(sched) + 1, s0=len(sched),
                   sched=[(eb.next_rel + 5, 1, sb.EDGE_DROP)])
        self.assertEqual((eb.sched, eb.horizon), (sched, horizon))
        for e, l in ((ea, a), (eb, b)):                 # a player is not a watcher either
            self.forge(c, l, seat=3, have=[-1] * 3)
            self.assertNotIn(3, e.peer_have, l.name)
        self.one_game()

    def test_a_seat_that_was_not_dropped_is_not_relayed(self):
        a, b, c = self.playing(("A", "B", "C"))[0]
        e = a.ls.edge
        self.forge(c, a, seat=2, have=list(e.have), relay=[(1, e.have[1] + 1, [FORGED] * 200)])
        self.assertNotIn(FORGED, e.pads[1].values())
        self.one_game()

    def test_a_watchers_helper_is_still_heard_by_every_helper(self):
        """A member that sits out sends what it holds; the host and the other seats take it (their resends follow it)."""
        a, b, c, d = self.playing(("A", "B", "C", "D"), sit_out=(("D", 11),))[0]
        self.assertEqual((a.ls.seats, d.ls.src), (3, 3))
        self.runs(40)
        for l in (a, b, c):
            self.assertIn(3, l.ls.edge.peer_have, l.name)
            self.assertNotIn("D", l.ls.edge_drops, l.name)
        self.assertEqual(d.ls.edge_drops, {})
        ea, eb = a.ls.edge, b.ls.edge   # a watcher is no seat, and not the host
        self.forge(d, a, seat=1, first=ea.have[1] + 1, pads=[FORGED] * 200)
        sched, horizon = list(eb.sched), eb.horizon
        self.forge(d, b, seat=0, horizon=horizon + 100000, nsched=len(sched) + 1, s0=len(sched),
                   sched=[(eb.next_rel + 5, 1, sb.EDGE_DROP)])
        self.assertEqual((eb.sched, eb.horizon), (sched, horizon))
        self.one_game()
        self.assertGreater(len(self.bundles(d)), 60)

    def test_a_live_swap_moves_ports_not_sources_so_nothing_is_dropped_after_it(self):
        (a, b, c), (wa, wb, wc) = self.playing(("A", "B", "C"))
        self.assertEqual(self.do(wa, op="seat", player=b.hid.hex(), seat=1)[0], 200)     # B to P1: A and B swap
        self.runs(40)
        self.assertEqual((b.ls.seat, a.ls.seat), (0, 1))        # every helper's ports moved (D_LS_MAP)
        self.one_game(100)
        self.assertEqual([l.ls.edge_drops for l in (a, b, c)], [{}, {}, {}])

    def test_an_honest_game_drops_nothing(self):
        a, b, c = self.playing(("A", "B", "C"))[0]
        self.one_game(200)
        self.assertEqual([l.ls.edge_drops for l in (a, b, c)], [{}, {}, {}])


class Bounds(unittest.TestCase):
    """EdgeSession alone: what one seat's helper, or the lockstep host, can make another hold."""

    def session(self, seat=1, seats=2, **kw):
        return sb.EdgeSession(seat, seats, 2, host=False, host_seat=0, **kw)

    def body(self, e, **fields):
        m = dict(seat=0, first=0, pads=[], have=[-1] * e.seats, horizon=0, budget=None, nsched=len(e.sched), s0=0,
                 sched=[], relay=[])
        m.update(fields)
        return sb.edge_pack(m, e.width)

    def test_frames_far_past_the_horizon_are_not_kept(self):
        e = self.session()
        e.receive(self.body(e, horizon=100), 0.0)
        for i in range(2000):           # the host's seat, far ahead: 2000 datagrams of 255 frames each
            e.receive(self.body(e, first=10 ** 6 + 255 * i, pads=[1] * 255, horizon=100), 0.0)
        self.assertEqual(e.pads[0], {})
        e.receive(self.body(e, first=0, pads=[1] * 255, horizon=100), 0.0)      # what it can play is kept
        self.assertEqual(e.have[0], 254)
        e.receive(self.body(e, first=100 + sb.EDGE_FAR - 5, pads=[1] * 10, horizon=100), 0.0)
        self.assertEqual(max(e.pads[0]), 100 + sb.EDGE_FAR - 1)                # up to the window's end, no further

    def test_a_far_frame_refused_is_taken_when_the_horizon_reaches_it(self):
        e = self.session()
        f = sb.EDGE_FAR + 50
        e.receive(self.body(e, first=f, pads=[7]), 0.0)
        self.assertNotIn(f, e.pads[0])
        e.receive(self.body(e, first=f, pads=[7], horizon=100), 0.0)            # the sender repeats what we lack
        self.assertEqual(e.pads[0].get(f), 7)

    def test_no_datagram_brings_our_own_seats_pads(self):
        e = self.session(seat=1)
        e.receive(self.body(e, seat=1, first=0, pads=[FORGED] * 20, horizon=100), 0.0)
        self.assertEqual(e.pads[1], {})

    def test_the_schedule_a_helper_holds_is_bounded(self):
        e = self.session()
        self.addCleanup(setattr, sb, "EDGE_SCHED_MAX", sb.EDGE_SCHED_MAX)
        self.assertLessEqual(sb.EDGE_SCHED_MAX, 0xFFFF)         # D_LS_EDGE counts its entries in 16 bits
        sb.EDGE_SCHED_MAX = 200
        for _ in range(20):
            n = len(e.sched)
            e.receive(self.body(e, nsched=n + 64, s0=n, sched=[(1000 + n + i, 1, 3) for i in range(64)]), 0.0)
        self.assertEqual(len(e.sched), 200)

    def test_relayed_pads_are_kept_only_under_a_seats_drop_frame(self):
        e = self.session(seat=1, seats=3)
        e.receive(self.body(e, horizon=200, relay=[(2, 0, [FORGED] * 50)]), 0.0)
        self.assertEqual(e.pads[2], {})                         # seat 3 plays: only its own helper sends its pads
        e.receive(self.body(e, horizon=200, nsched=4, s0=3, sched=[(30, 2, sb.EDGE_DROP)],
                            relay=[(2, 0, [5] * 50)]), 0.0)
        self.assertEqual(sorted(e.pads[2]), list(range(30)))    # its last pads before the drop, as the host relays them


if __name__ == "__main__":
    unittest.main()
