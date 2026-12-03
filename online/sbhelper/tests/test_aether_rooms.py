#!/usr/bin/env python3
"""Aether's room rules in our sbhelper: Keriotosse, the wait line and its rotation, leaving or dropping mid-game, the
host dropping mid-game, no rejoining a running game. /usr/bin/python3 -m unittest -v test_aether_rooms"""

import os
import struct
import unittest

import test_rooms

sb = test_rooms.sb
DH, BM = test_rooms.DH, test_rooms.BM


class Aether(test_rooms.Rooms):
    bm_room = test_rooms.StartFlow.bm_room
    on_disc = test_rooms.StartFlow.on_disc
    playing = test_rooms.Friction.playing
    helper = test_rooms.Saturn.helper
    do = test_rooms.Saturn.do

    def line(self, l):
        r = l.rooms.room()
        return [l.rooms.name_of(h, r) for h in r.line]

    def duel(self):
        """ANNA hosts a 2-seat game (Die Hard: P3 on sit out); BEN, CARL and DORA join in that order."""
        ls = self.group("ANNA", "BEN", "CARL", "DORA")
        a = ls[0]
        a.rooms.create()
        a.rooms.set_game(DH)
        self.advance(2.5)
        for l in ls[1:]:
            l.rooms.join(self.room_of(l, a).rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == 4, 5, "joined")
        return ls

    def round(self, a, natural=False):
        """A game is played and ends: by the host's end, or by itself."""
        self.assertEqual(a.rooms.start(), (0, 2))
        r = a.rooms.room()
        r.phase, r.playing = sb.PH_PLAYING, True
        if natural:
            self.advance(sb.ROOM_OVER_S + 1)
        else:
            self.assertEqual(a.rooms.end_game(), (0, 0))
        self.assertEqual(r.phase, sb.PH_IDLE)
        self.advance(1.0)


class Games(unittest.TestCase):
    def test_keriotosse_4p_is_a_four_seat_lockstep_game_and_the_2p_relay_disc_two_relay_seats(self):
        self.assertEqual(sb.game_seats("KERIOTOSSE 4P"), (4, sb.K_LOCKSTEP, 2, 6))    # mkker4.py TITLE
        self.assertEqual(sb.game_seats("KERIOTOSSE"), (2, sb.K_RELAY, 1, 0))          # the 2-console relay disc

    def test_gungriffon_ii_2p_is_two_seats_of_four_byte_pads(self):
        self.assertEqual(sb.game_seats("GUNGRIFFON II 2P"), (2, sb.K_LOCKSTEP, 4, 6))
        self.assertIn(4, sb.LS_WIDTHS)
        self.assertEqual((sb.LS_SYNC[4], sb.LS_ABSENT[4]), (0xFFFFFFFF, 0xFFFFFFFE))

    def test_four_byte_pads_travel_whole_and_lose_only_a_quit(self):
        f = sb.LsFeed(0, 2, 6, width=4)
        out = f.feed(sb.ls_up(0, 0x12345678, width=4) + sb.ls_up(1, 0xFFFFFFFF, width=4) +
                     sb.ls_up(2, 0xFFFFFFFE, width=4) + sb.ls_up(3, 0x8F00AA55, width=4))
        self.assertEqual([p for _, p in out], [0x12345678, 0xFFFFFFFF, 0xFFFFFFFE, 0x8000AA55])
        g = sb.LsFeed(0, 2, 6, width=4)
        g.feed(b"".join(sb.ls_up(r, 0x0F000000, width=4) for r in range(sb.LS_QUIT_RUNS + 2)))
        self.assertTrue(g.quit)
        self.assertEqual(sb.ls_pad(0x12345678, 4), 0x12345678)


class Pack(unittest.TestCase):
    def test_the_line_travels_at_the_end_of_the_room_and_an_older_body_has_none(self):
        r = sb.Room(0x1234, b"H" * 8, 0.0)
        r.members = [b"H" * 8, b"W" * 8, b"X" * 8]
        r.line = [b"X" * 8, b"W" * 8]
        r.dmode = sb.DM_FIXED
        body = sb.room_pack(r, 0.0)
        u = sb.room_unpack(body, 0.0)
        self.assertEqual((u.line, u.dmode), ([b"X" * 8, b"W" * 8], sb.DM_FIXED))
        old = sb.room_unpack(body[:-17], 0.0)                   # an older helper's room: it ends at the mode
        self.assertEqual((old.line, old.dmode), ([], sb.DM_FIXED))


class Line(Aether):
    def test_a_watcher_waits_and_the_line_rotates_like_onroom(self):
        a, b, c, d = self.duel()
        self.assertEqual(self.seats(a)[:4], ["ANNA", "BEN", "CARL", "DORA"])    # CARL and DORA sit out
        self.assertEqual(b.rooms.wait(True), (0, 0))           # BEN plays: refused by the host
        self.assertEqual(c.rooms.wait(True), (0, 0))           # DORA just watches
        self.advance(1.0)
        self.assertEqual(self.line(a), ["CARL"])
        self.until(lambda: self.line(d) == ["CARL"], 5, "everyone sees the line")
        self.round(a)
        self.assertEqual(self.seats(a)[:4], ["CARL", "ANNA", None, "DORA"])     # longest waiting first; seat order
        self.assertEqual(self.line(a), ["BEN"])
        self.assertTrue(a.rooms.room().detached(b.hid))         # BEN watches, next in line
        self.assertEqual(a.rooms.room().host, a.hid)            # the host rotates too, and stays host
        self.until(lambda: self.line(d) == ["BEN"] and self.seats(d)[:2] == ["CARL", "ANNA"], 5, "they see it")
        self.round(a)
        self.assertEqual(self.seats(a)[:2], ["BEN", "CARL"])
        self.assertEqual(self.line(a), ["ANNA"])
        self.assertEqual(a.rooms.wait(False), (0, 0))           # the host stops waiting, keeps watching
        self.assertEqual(self.line(a), [])
        self.round(a)
        self.assertEqual(self.seats(a)[:2], ["BEN", "CARL"])    # nobody waiting: the same players stay

    def test_a_natural_end_rotates_too(self):
        a, b, c, d = self.duel()
        self.assertEqual(a.rooms.wait(True), (sb.E_SEAT, 0))   # the host plays: refused
        d.rooms.wait(True)
        self.advance(1.0)
        self.round(a, natural=True)
        self.assertEqual(self.seats(a)[:4], ["DORA", "ANNA", "CARL", None])
        self.assertEqual(self.line(a), ["BEN"])

    def test_nobody_waiting_keeps_the_seats_and_an_unwait_leaves_the_line(self):
        a, b, c, d = self.duel()
        c.rooms.wait(True)
        self.advance(1.0)
        c.rooms.wait(False)
        self.advance(1.0)
        self.assertEqual(self.line(a), [])
        self.round(a)
        self.assertEqual(self.seats(a)[:4], ["ANNA", "BEN", "CARL", "DORA"])

    def test_waiting_is_allowed_while_a_game_plays_and_a_seat_taken_leaves_the_line(self):
        a, b, c, d = self.duel()
        self.assertEqual(a.rooms.start(), (0, 2))
        r = a.rooms.room()
        r.phase, r.playing = sb.PH_PLAYING, True
        a.rooms._still_playing = lambda r: True                 # its relay game runs on
        d.rooms.wait(True)
        self.advance(1.0)
        self.assertEqual(self.line(a), ["DORA"])
        a.rooms.end_game()
        self.assertEqual(self.line(a), ["BEN"])
        self.assertEqual(self.seats(a)[:2], ["DORA", "ANNA"])
        self.assertEqual(b.rooms.wait(True), (0, 0))            # already in line: nothing changes
        self.advance(1.0)
        self.assertEqual(self.line(a), ["BEN"])
        a.rooms.seat(b.hid, 4)                                  # the host seats BEN in P5: sitting out, still waiting
        self.assertEqual(self.line(a), ["BEN"])
        a.rooms.seat(b.hid, 0)                                  # into a game seat: out of the line
        self.assertEqual(self.line(a), [])

    def test_the_saturn_waits_and_unwaits_with_ops_17_and_18(self):
        a, b, c, d = self.duel()
        hd, cd = self.helper(d)
        self.assertEqual((sb.RO_WAIT, sb.RO_UNWAIT), (17, 18))
        self.assertEqual(self.do(hd, cd, sb.RO_WAIT), (0, 0))
        self.advance(1.0)
        self.assertEqual(self.line(a), ["DORA"])
        self.assertEqual(self.do(hd, cd, sb.RO_UNWAIT), (0, 0))
        self.advance(1.0)
        self.assertEqual(self.line(a), [])
        self.assertEqual(a.rooms.view()["room"]["waiting"], [])

    def test_a_member_leaving_the_room_leaves_the_line(self):
        a, b, c, d = self.duel()
        c.rooms.wait(True)
        d.rooms.wait(True)
        self.advance(1.0)
        c.rooms.leave()
        self.advance(1.0)
        self.assertEqual(self.line(a), ["DORA"])
        self.assertEqual([w["name"] for w in a.rooms.view()["room"]["waiting"]], ["DORA"])


class LineC(Aether):
    """sbc.c (csbc_main.c) sends ROOM_DO 17 / 18 and reads each row's place in the line from ROOM."""
    setUpClass = classmethod(test_rooms.RoomsC.setUpClass.__func__)
    tearDownClass = classmethod(test_rooms.RoomsC.tearDownClass.__func__)
    client = test_rooms.RoomsC.client

    def places(self, c):
        self.assertEqual(c("poll")[0], "1")
        return dict(x.split(":") for x in c("line").split("|")[1:])

    def test_the_saturn_waits_unwaits_and_reads_the_line(self):
        a, b, c3, d = self.group("ANNA", "BEN", "CARL", "DORA")
        hc, c = self.client(c3)
        a.rooms.create()
        a.rooms.set_game(DH)
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "BEN in")
        self.assertEqual(c("poll")[0], "1")
        self.assertEqual(c("do %d 1 0" % sb.RO_JOIN), "0")
        self.until(lambda: len(a.rooms.room().members) == 3, 5, "CARL in")
        d.rooms.join(self.room_of(d, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 4, 5, "DORA in")
        self.advance(1.0)
        self.assertEqual(self.places(c), {"ANNA": "0", "BEN": "0", "CARL": "0", "DORA": "0"})
        self.assertEqual(c("dmode"), str(sb.DM_ADAPTIVE))      # no line: R11's layout, as before
        self.assertEqual(c("wait 1"), "0")                     # ROOM_DO 17
        self.assertIn((sb.T_ROOM_DO, bytes([17, 0, 0, 0, 0, 0])), c.sent)
        self.advance(1.0)
        d.rooms.wait(True)
        self.advance(1.0)
        self.assertEqual(self.line(a), ["CARL", "DORA"])
        self.assertEqual(self.places(c), {"ANNA": "0", "BEN": "0", "CARL": "1", "DORA": "2"})
        self.assertEqual(c("dmode"), str(sb.DM_ADAPTIVE))      # the places come after the mode
        self.assertEqual(c("wait 0"), "0")                     # ROOM_DO 18
        self.assertIn((sb.T_ROOM_DO, bytes([18, 0, 0, 0, 0, 0])), c.sent)
        self.advance(1.0)
        self.assertEqual(self.line(a), ["DORA"])
        self.assertEqual(self.places(c), {"ANNA": "0", "BEN": "0", "CARL": "0", "DORA": "1"})

    def test_an_older_reader_stops_before_the_places(self):
        a, b = self.group("ANNA", "BEN")
        hb, c = self.client(b)
        a.rooms.create()
        self.advance(2.5)
        self.assertEqual(c("poll")[0], "1")
        self.assertEqual(c("do %d 1 0" % sb.RO_JOIN), "0")
        self.advance(1.0)
        a.rooms.seat(b.hid, None)
        a.rooms.set_delay_mode(sb.DM_BREAKS)
        b.rooms.wait(True)
        self.advance(1.0)
        tail = b.rooms.room_tail()
        self.assertEqual(tail[-3:], bytes([2, 0, 1]))           # after the mode: two rows, ANNA 0, BEN first
        self.assertEqual(tail[-4], sb.DM_BREAKS)
        self.assertEqual(len(tail), 2 + 2 + len(b.rooms.news_now(True)[1]) + 1 + 1 + 3)
        self.assertEqual(c("dmode"), str(sb.DM_BREAKS))


def tail_pings(tail):
    """A ROOM tail's pings: after the mode come the places (a count, one a row), then a count and a u16 a member."""
    news = tail[3]
    at = 2 + 2 + news + 2
    at += 1 + tail[at]
    n = tail[at]
    return list(struct.unpack(">%dH" % n, tail[at + 1:at + 1 + 2 * n]))


class Pings(Aether):
    """Aether: each linked peer's round trip, measured by the helpers' INFO (a stamp, the echo of the other's, how long
    it was held), and each row's ping (ms, 0xFFFF unknown) appended to the Saturn's STATE rows and ROOM members when
    the Saturn is Aether's menu (HELLO title AETHER); any other program gets R11's layout."""

    def group(self, *names, **k):
        ls = super().group(*names, **k)
        for l in ls:
            l.aether_client = True
        return ls

    def test_info_measures_a_round_trip_to_each_linked_peer(self):
        a, b = self.group("ANNA", "BEN")
        self.advance(4.0)
        pb, pa = a.peers[b.hid], b.peers[a.hid]
        self.assertIsNotNone(pb.rtt)
        self.assertIsNotNone(pa.rtt)
        self.assertLess(a.ping_ms(pb), 0xFFFF)
        self.assertEqual(a.ping_ms(pb), min(0xFFFE, int(round(pb.rtt * 1000))))

    def test_an_older_helpers_info_has_no_stamp_and_its_ping_stays_unknown(self):
        a, b = self.group("ANNA", "BEN")
        sent = []
        real = b._send
        def cut(t, body, p, *x, **k):
            if t == sb.D_INFO:
                body = body[:-10]               # the INFO an older helper sends: it ends at its members
                sent.append(body)
            return real(t, body, p, *x, **k)
        b._send = cut
        self.advance(2.0)                       # what it sent before is in
        a.peers[b.hid].rtt = None
        self.advance(4.0)
        self.assertTrue(sent)
        self.assertIsNone(a.peers[b.hid].rtt)
        self.assertEqual(a.ping_ms(a.peers[b.hid]), 0xFFFF)

    def test_another_program_gets_no_pings(self):
        a, b = self.group("ANNA", "BEN")
        a.rooms.create()
        self.advance(3.0)
        a.aether_client = False
        self.assertEqual(len(a.rooms.room_tail()), 2 + 2 + len(a.rooms.news_now(True)[1]) + 2)   # ends at the mode
        body = a.state_body(True, 0, sb.LOBBY_SATURN_VERSION, 0)
        self.assertEqual(len(body), 2 + 20 * body[1] + 13)

    def test_the_room_tail_carries_each_members_ping_and_ours_is_unknown(self):
        a, b = self.group("ANNA", "BEN")
        a.rooms.create()
        a.rooms.set_game(DH)
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "BEN in")
        self.advance(3.0)
        self.assertEqual(tail_pings(a.rooms.room_tail()), [0xFFFF, a.ping_ms(a.peers[b.hid])])
        self.assertEqual(tail_pings(b.rooms.room_tail()), [b.ping_ms(b.peers[a.hid]), 0xFFFF])
        self.assertLess(a.ping_ms(a.peers[b.hid]), 0xFFFF)

    def test_each_state_page_ends_with_its_rows_pings(self):
        names = ["ANNA"] + ["P%d" % i for i in range(6)]
        ls = self.group(*names)
        a = ls[0]
        self.advance(4.0)
        everyone = a.shown()
        self.assertGreater(len(everyone), sb.STATE_PAGE)
        for start in (0, sb.STATE_PAGE):
            body = a.state_body(True, 0, sb.LOBBY_SATURN_VERSION, start)
            rows = body[1]
            self.assertLessEqual(len(body) + 2, sb.MAX_LEN)
            at = 2 + 20 * rows + 13
            self.assertEqual(body[at], rows)
            got = list(struct.unpack(">%dH" % rows, body[at + 1:at + 1 + 2 * rows]))
            self.assertEqual(got, [a.ping_ms(p) for p in everyone[start:start + rows]])


class PingsC(Aether):
    """sbc.c (csbc_main.c) reads the pings into its STATE peers and ROOM members."""
    setUpClass = classmethod(test_rooms.RoomsC.setUpClass.__func__)
    tearDownClass = classmethod(test_rooms.RoomsC.tearDownClass.__func__)

    def client(self, l):
        pf = os.path.join(self.dir, l.name + ".txt")
        with open(pf, "w") as f:
            f.write(l.name + "\n")
        h = sb.Helper(pf, links=l, shelf=sb.GameShelf(folders=[]), clock=self.clock)
        h.call = h.new_call()
        c = test_rooms.test_lobby.CClient(self.exe, h)
        self.addCleanup(c.close)
        self.assertEqual(c("hello 35F 4 0 AETHER")[:4], "ok " + l.name[0])    # Aether's menu (onglue.h)
        self.assertTrue(l.aether_client)
        return h, c

    def test_the_saturn_reads_the_pings_of_the_lobby_and_of_its_room(self):
        a, b, c3 = self.group("ANNA", "BEN", "CARL")
        hc, c = self.client(c3)
        a.rooms.create()
        a.rooms.set_game(DH)
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "BEN in")
        self.assertEqual(c("poll")[0], "1")
        self.assertEqual(c("do %d 1 0" % sb.RO_JOIN), "0")
        self.until(lambda: len(a.rooms.room().members) == 3, 5, "CARL in")
        self.advance(3.0)
        self.assertEqual(c("poll")[0], "1")
        want = {p.name: str(c3.ping_ms(p)) for p in c3.shown()}
        self.assertEqual(dict(x.split(":") for x in c("pings").split("|")[1:]), want)
        self.assertNotIn("65535", want.values())
        rp = dict(x.split(":") for x in c("rping").split("|")[1:])
        self.assertEqual(rp, {"ANNA": str(c3.ping_ms(c3.peers[a.hid])), "BEN": str(c3.ping_ms(c3.peers[b.hid])),
                              "CARL": "65535"})

    def test_an_older_helpers_state_leaves_every_ping_unknown(self):
        a, b = self.group("ANNA", "BEN")
        hb, c = self.client(b)
        self.advance(3.0)
        self.assertEqual(c("poll")[0], "1")
        self.assertNotEqual(c("pings"), "1|ANNA:65535")
        state = b.state_body
        b.state_body = lambda *x, **k: state(*x, **k)[:-3]      # one row: its ping trailer cut off
        self.assertEqual(c("poll")[0], "1")
        self.assertEqual(c("pings"), "1|ANNA:65535")


class MidGame(Aether):
    def over(self, *ls):
        box = {l.name: [] for l in ls}
        for l in ls:
            l.on_game_over = (lambda b: lambda game, why: b.append(why))(box[l.name])
        return box

    def test_a_player_leaving_leaves_the_rest_playing_down_to_the_last(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.playing(a, b, c)
        over = self.over(a, b, c)
        b.ls.end("our Saturn went quiet", over=False)          # B drops: A and C play on, B's pad idle
        self.advance(1.0)
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        self.assertIsNotNone(a.ls.sid)
        self.assertIn(1, a.ls.relay.dead)
        self.assertEqual(a.rooms.room().seat_of(b.hid), 1)      # B keeps its seat, idle
        self.assertEqual(a.rooms.news_now(True)[1], "B left: an idle pad now")
        c.rooms.leave()                                         # C leaves: A plays on with two idle pads
        self.advance(1.0)
        self.assertIsNotNone(a.ls.sid)
        self.assertEqual(a.ls.relay.dead, {1, 2})
        self.assertFalse(over["A"])
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        frame = a.ls.relay.next
        for run in range(10, 20):
            a.ls.from_saturn(sb.ls_up(run, 0))
            self.advance(0.05, dt=0.05)
        self.assertGreater(a.ls.relay.next, frame)              # its frames still go out

    def test_a_watcher_leaving_never_ends_the_game(self):
        a, b, c = self.bm_room("A", "B", "C")
        a.rooms.seat(c.hid, None)                               # C watches
        self.playing(a, b, c)
        c.ls.end("our Saturn went quiet", over=False)
        self.advance(1.0)
        self.assertIsNotNone(a.ls.sid)
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)

    def test_the_host_dropping_mid_game_ends_it_cleanly_and_the_next_member_hosts(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.playing(a, b, c)
        over = self.over(b, c)
        self.net.down.add(a.sock)                               # A's helper dies mid-game
        self.until(lambda: b.rooms.hosting(), sb.LOSS_S + sb.ROOM_LOST_S + 5, "B takes over", dt=0.5)
        self.advance(1.0)
        for l in (b, c):
            self.assertIsNone(l.ls.sid, l.name)                 # ended, not playing on alone
            self.assertFalse(l.ls.solo, l.name)
            self.assertTrue(over[l.name], l.name)               # back to the room
            self.assertEqual(l.rooms.room().phase, sb.PH_IDLE, l.name)
            self.assertEqual(l.rooms.room().host, b.hid, l.name)
        self.assertIsNone(b.rooms.cur)
        self.assertIsNone(c.rooms.cur)
        r = b.rooms.room()
        self.assertEqual(r.ended, r.start["stamp"])             # the members' copies end that start

    def test_the_host_dropping_while_it_watches_a_relay_game_leaves_that_game_playing(self):
        a, b, c = self.group("A", "B", "C")
        a.rooms.create()
        a.rooms.set_game(DH)
        self.advance(2.5)
        for l in (b, c):
            l.rooms.join(self.room_of(l, a).rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == 3, 5, "joined")
        a.rooms.seat(a.hid, None)                               # A watches; B and C play
        a.rooms.seat(c.hid, 0)
        self.assertEqual(a.rooms.start(), (0, 2))
        self.advance(1.0)
        for l in (b, c):
            l.set_local(game=DH, where=sb.W_SWITCHBOARD)
        self.advance(2.0)
        self.assertTrue(b.go(b.patch.idx, DH) and c.go(c.patch.idx, DH))
        self.advance(3.0)
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        over = self.over(b, c)
        self.net.down.add(a.sock)                               # A's helper dies mid-game
        self.until(lambda: b.rooms.hosting(), sb.LOSS_S + sb.ROOM_LOST_S + 5, "B takes over", dt=0.5)
        self.advance(3.0)
        for l in (b, c):
            self.assertTrue(l.patch and l.patch.active, l.name)
            self.assertFalse(over[l.name], l.name)
            self.assertEqual(l.rooms.room().phase, sb.PH_PLAYING, l.name)
            self.assertEqual(l.rooms.room().host, b.hid, l.name)

    def late(self):
        """A and B play Bomberman in A's room; C, in the lobby, has not joined."""
        a, b, c = self.group("A", "B", "C")
        for l in (a, b, c):
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
        a.rooms.create()
        a.rooms.set_game(BM)
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "B joined")
        self.playing(a, b)
        return a, b, c

    def test_joining_a_running_game_watches_and_the_line_seats_it_next(self):
        a, b, c = self.late()
        hc, cc = self.helper(c)
        self.assertEqual(self.do(hc, cc, sb.RO_JOIN, c.rooms.handle(self.room_of(c, a).rid)), (0, 0))   # op 2
        self.until(lambda: c.hid in a.rooms.room().members, 5, "C is in")
        r = a.rooms.room()
        self.assertIsNone(r.seat_of(c.hid))                     # watching: no seat
        self.assertTrue(r.detached(c.hid))
        self.assertNotIn(c.hid, r.start["plays"] + r.start["watchers"])     # not in the running game
        self.assertNotIn(c.hid, a.ls.recv)
        self.advance(2.0)
        self.assertEqual((c.want, c.ls.rcfg, c.ls.sid, c.rooms.cur), (0, None, None, None))
        self.assertEqual(c.rooms.seat(c.hid, 3), (sb.E_PLAYING, 0))         # no seat mid-game
        self.assertEqual(c.rooms.wait(True), (0, 0))
        self.advance(1.0)
        self.assertEqual(self.line(a), ["C"])
        self.assertEqual(a.rooms.end_game(), (0, 0))
        self.assertEqual(r.seat_of(c.hid), 0)                   # waited longest: P1
        self.assertEqual(self.seats(a)[:3], ["C", "A", "B"])

    def test_joining_a_running_game_then_taking_a_free_seat_after_it(self):
        a, b, c = self.late()
        self.assertEqual(c.rooms.join(self.room_of(c, a).rid), (0, 0))
        self.until(lambda: c.rooms.room() is not None, 5, "C is in")
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)  # the game runs on
        a.rooms.end_game()
        self.advance(1.0)
        self.assertEqual(c.rooms.seat(c.hid, 3), (0, 0))
        self.until(lambda: self.seats(a)[3] == "C", 5, "C takes P4")
        for l in (a, b, c):
            l.set_local(where=sb.W_SWITCHBOARD)
        self.assertEqual(a.rooms.start(), (0, 3))               # C plays the next game

    def test_no_joining_while_a_start_loads(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.assertEqual(a.rooms.start(), (0, 3))
        self.advance(1.0)
        self.until(lambda: c.rooms.room().phase == sb.PH_LOADING, 5, "C sees the start loading")
        rid = c.rooms.room().rid
        c.rooms.leave()
        self.advance(1.0)
        self.assertEqual(c.rooms.join(rid), (sb.E_STARTING, 0))         # back in only when it plays or is idle

    def test_no_rejoining_a_running_game(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.playing(a, b, c)
        b.ls.end("our Saturn went quiet", over=False)          # B drops
        self.advance(1.0)
        self.on_disc(b)                                         # B's Saturn is back on the disc
        self.advance(3.0)
        self.assertIsNone(b.ls.sid)                             # no session for it mid-game
        self.assertIn(1, a.ls.relay.dead)
        self.assertEqual(b.rooms.seat(b.hid, 5), (sb.E_PLAYING, 0))         # no seat of its own
        self.assertEqual(a.rooms.seat(b.hid, 2), (sb.E_NOT_IN_GAME, 0))     # nor from the host
        self.assertIn(b.hid, a.rooms.room().members)            # it waits in the room
        self.assertEqual(a.rooms.end_game(), (0, 0))
        self.advance(1.0)
        for l in (a, b, c):
            l.set_local(where=sb.W_SWITCHBOARD)
        self.assertEqual(a.rooms.start(), (0, 3))               # back in for the next game
        self.assertIn(b.hid, a.rooms.room().start["plays"])


QUIT = 0x0F                     # A+B+C+Start in a pad's first byte (St A C B), active high


class Quit(Aether):
    """A+B+C+Start in a lockstep game is the player's way back, never a pad: the console's own helper takes it out of
    the pads (the game's own soft reset would otherwise reach every console through the bundles; Aether's hardware
    test, 2026-12-02: a Bomberman guest's quit sent both consoles to the title) and, held LS_QUIT_RUNS, acts on it:
    the room host's ends the game for everyone, anyone else's console alone leaves (its hook resets it) and the rest
    play on. A room's game that ends while a console plays it resets that console (it would wait for bundles forever)."""

    def resetting(self, *ls):
        """Each Saturn's hook says (LEAD) it takes LS_RESET; what each helper sends its Saturn from here on."""
        sent = {}
        for l in ls:
            sent[l.name] = []
            l.ls.deliver = sent[l.name].append
            l.ls.from_saturn(sb.ls_up(10, 0, lead=sb.LS_LEAD_RESET | sb.LS_LEAD_NONE))
            self.assertTrue(l.ls.feed.can_reset, l.name)
        return sent

    def watch_relay(self, host):
        """What the lockstep host's relay is given: [(src, frame, pad)]."""
        seen, put = [], host.ls.relay.put
        host.ls.relay.put = lambda src, frame, pad: (seen.append((src, frame, pad)), put(src, frame, pad))[1]
        return seen

    def press(self, l, pad=QUIT, lead=sb.LS_LEAD_RESET | sb.LS_LEAD_NONE):
        for r in range(11, 11 + sb.LS_QUIT_RUNS + 3):
            l.ls.from_saturn(sb.ls_up(r, pad, lead=lead))
            self.advance(0.05, dt=0.05)

    def test_a_guests_quit_resets_only_its_console_and_never_reaches_a_pad(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.playing(a, b, c)
        sent = self.resetting(a, b, c)
        seen = self.watch_relay(a)
        self.press(b)
        self.advance(1.0)
        self.assertEqual([sent[n].count(sb.ls_reset()) for n in "ABC"], [0, 3, 0])
        self.assertIsNone(b.ls.sid)
        self.assertIsNotNone(a.ls.sid)                          # A and C play on, B's pad idle
        self.assertIn(1, a.ls.relay.dead)
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        self.assertFalse([x for x in seen if x[2] & QUIT == QUIT], "the quit reached the host's relay")
        self.assertIn(b.hid, a.rooms.room().members)

    def test_the_last_player_quits_alone_and_the_host_plays_on(self):
        a, b = self.bm_room("A", "B")
        self.playing(a, b)
        sent = self.resetting(a, b)
        self.press(b)
        self.advance(1.0)
        self.assertEqual([sent[n].count(sb.ls_reset()) for n in "AB"], [0, 3])
        self.assertIsNotNone(a.ls.sid)                          # one Saturn left plays on with an idle pad
        self.press(a)                                           # ... until its player quits too: the host's quit
        self.advance(1.0)
        self.assertEqual(sent["A"].count(sb.ls_reset()), 3)
        r = a.rooms.room()
        self.assertEqual((a.ls.sid, r.phase, sorted(r.members)), (None, sb.PH_IDLE, sorted([a.hid, b.hid])))

    def test_the_room_hosts_quit_ends_the_game_for_everyone(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.playing(a, b, c)
        sent = self.resetting(a, b, c)
        seen = self.watch_relay(a)
        self.press(a)
        self.advance(1.0)
        self.assertEqual([sent[n].count(sb.ls_reset()) for n in "ABC"], [3, 3, 3])
        for l in (a, b, c):
            self.assertIsNone(l.ls.sid, l.name)
            self.assertEqual(l.rooms.room().phase, sb.PH_IDLE, l.name)
        r = a.rooms.room()
        self.assertEqual(sorted(r.members), sorted([a.hid, b.hid, c.hid]))
        self.assertEqual(r.ended, r.start["stamp"])             # the room's host ended it: its start is over for all
        self.assertFalse([x for x in seen if x[2] & QUIT == QUIT], "the quit reached the host's relay")

    def test_the_hosts_end_for_everyone_resets_every_console_still_in_the_game(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.playing(a, b, c)
        sent = self.resetting(a, b)                             # C's hook cannot reset: its player presses Reset
        sent["C"] = []
        c.ls.deliver = sent["C"].append
        self.assertEqual(a.rooms.end_game(), (0, 0))
        self.advance(1.0)
        for l in (a, b, c):
            self.assertIsNone(l.ls.sid, l.name)
            self.assertEqual(l.rooms.room().phase, sb.PH_IDLE, l.name)
        self.assertEqual([sent[n].count(sb.ls_reset()) for n in "ABC"], [3, 3, 0])

    def test_the_host_dropping_mid_game_resets_the_seats(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.playing(a, b, c)
        sent = self.resetting(b, c)
        self.net.down.add(a.sock)                               # A's helper dies mid-game
        self.until(lambda: b.rooms.hosting(), sb.LOSS_S + sb.ROOM_LOST_S + 5, "B takes over", dt=0.5)
        self.advance(1.0)
        self.assertEqual([sent[n].count(sb.ls_reset()) for n in "BC"], [3, 3])

    def test_a_hook_that_cannot_reset_only_loses_the_combination(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.playing(a, b, c)
        sent = []
        b.ls.deliver = sent.append
        seen = self.watch_relay(a)
        for r in range(11, 11 + sb.LS_QUIT_RUNS + 3):
            b.ls.from_saturn(sb.ls_up(r, QUIT))                 # an A5 hook: no LEAD, no RESET
            self.advance(0.05, dt=0.05)
        self.advance(1.0)
        self.assertIsNotNone(b.ls.sid)                          # still in the game: nothing could take it out
        self.assertNotIn(sb.ls_reset(), sent)
        self.assertFalse([x for x in seen if x[2] & QUIT == QUIT])

    def test_the_marks_stay_and_a_combination_once_is_no_quit(self):
        f = sb.LsFeed(0, 2, 6, width=1)
        out = f.feed(sb.ls_up(0, 0xFF) + sb.ls_up(1, 0x8F) + sb.ls_up(2, 0x07))
        self.assertEqual([p for _, p in out], [0xFF, 0x80, 0x07])   # 0xFF is LS_SYNC: kept; 0x8F: RIGHT stays
        self.assertFalse(f.quit)                                # once (presses a hook added up over a load)
        g = sb.LsFeed(0, 2, 6, width=2)
        out = g.feed(sb.ls_up(0, 0x0F40, width=2) + sb.ls_up(1, 0xFFFF, width=2) + sb.ls_up(2, 0xFFFE, width=2))
        self.assertEqual([p for _, p in out], [0x0040, 0xFFFF, 0xFFFE])
        self.assertFalse(g.quit)

    def test_the_combination_held_is_a_quit_and_let_go_starts_over(self):
        f = sb.LsFeed(0, 2, 6, width=1)
        n = sb.LS_QUIT_RUNS
        f.feed(b"".join(sb.ls_up(r, QUIT) for r in range(n)) + sb.ls_up(n, 0))   # held n runs, let go
        self.assertFalse(f.quit)
        f.feed(b"".join(sb.ls_up(r, QUIT) for r in range(n + 1, 2 * n + 1)))
        self.assertFalse(f.quit)
        f.feed(sb.ls_up(n - 3, QUIT) + sb.ls_up(2 * n + 1, QUIT))                # a keepalive's old run changes nothing
        self.assertTrue(f.quit)


class HostQuiet(Quit):
    """The lockstep host's Saturn going quiet (reset, switched off) ends the room's game for everyone: the seats would
    otherwise wait for bundles that never come."""

    def test_the_hosts_saturn_going_quiet_ends_the_game_for_everyone(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.playing(a, b, c)
        sent = self.resetting(a, b, c)
        a.ls.from_saturn(sb.ls_up(5, 0, lead=sb.LS_LEAD_RESET | sb.LS_LEAD_NONE))   # a keepalive: an old run
        self.assertTrue(a.ls.feed.keepalive)
        for _ in range(int(sb.LS_QUIET_S / 0.25) + 4):         # B and C go on sending; A says nothing
            for l in (b, c):
                l.ls.from_saturn(sb.ls_up(11, 0, lead=sb.LS_LEAD_RESET | sb.LS_LEAD_NONE))
            self.advance(0.25, dt=0.25)
        self.advance(1.0)
        self.assertEqual([sent[n].count(sb.ls_reset()) for n in "BC"], [3, 3])
        for l in (a, b, c):
            self.assertIsNone(l.ls.sid, l.name)
        r = a.rooms.room()
        self.assertEqual((r.phase, sorted(r.members)), (sb.PH_IDLE, sorted([a.hid, b.hid, c.hid])))


class HeldUp(Aether):
    """A helper held up (its process stopped for seconds: a loaded machine) counts no silence over that time, neither
    its own Saturn's nor the seats' helpers' (Aether's bench, 2026-12-03: a 7 s stall of the PC ended a game it
    should not have, and gave a seat up)."""
    resetting = Quit.resetting

    def test_a_held_up_host_ends_nothing_and_gives_no_seat_up(self):
        a, b = self.bm_room("A", "B")
        self.playing(a, b)
        self.resetting(a, b)
        a.ls.from_saturn(sb.ls_up(5, 0, lead=sb.LS_LEAD_RESET | sb.LS_LEAD_NONE))   # a keepalive: an old run
        self.clock.t += 8.0                                     # A's helper held up 8 s: nothing ran
        a.ls.tick()
        self.assertIsNotNone(a.ls.sid)
        self.assertEqual(a.ls.relay.dead, set())
        a.ls.from_saturn(sb.ls_up(11, 0, lead=sb.LS_LEAD_NONE))   # what it sent meanwhile arrives
        b.ls.from_saturn(sb.ls_up(11, 0, lead=sb.LS_LEAD_NONE))
        self.advance(0.5, dt=0.25)
        self.assertIsNotNone(a.ls.sid)

    def test_silence_after_the_hold_still_counts(self):
        a, b = self.bm_room("A", "B")
        self.playing(a, b)
        self.resetting(a, b)
        a.ls.from_saturn(sb.ls_up(5, 0, lead=sb.LS_LEAD_RESET | sb.LS_LEAD_NONE))
        self.clock.t += 8.0
        a.ls.tick()
        for _ in range(int(sb.LS_QUIET_WAIT_S / 0.25) + 4):     # B goes on; A's Saturn says nothing
            b.ls.from_saturn(sb.ls_up(11, 0, lead=sb.LS_LEAD_NONE))
            self.advance(0.25, dt=0.25)
        self.assertIsNone(a.ls.sid)

class Flush(unittest.TestCase):
    """The line is never dropped right after a RESET went to our Saturn: the DreamPi must pass the bytes on first
    (Aether's hardware test, 2026-12-02: the reset went out 20 ms before the hang-up)."""

    def test_a_reset_holds_the_drop_for_the_quiet_time(self):
        c = {"last_rx": 0.0}
        self.assertTrue(sb.Server.drop_due(c, sb.LS_QUIET_S + 0.1))
        c["reset_t"] = sb.LS_QUIET_S
        self.assertFalse(sb.Server.drop_due(c, sb.LS_QUIET_S + 0.1))
        self.assertTrue(sb.Server.drop_due(c, 2 * sb.LS_QUIET_S + 0.1))

    def test_a_reset_sent_to_our_saturn_is_stamped(self):
        import types
        out = []
        srv = types.SimpleNamespace(conn={"mode": "lockstep", "last_rx": 0.0}, clock=lambda: 7.0,
                                    _send=lambda c, d: out.append(d) or True)
        self.assertTrue(sb.Server._ls_to_saturn(srv, sb.ls_up(1, 0)))
        self.assertNotIn("reset_t", srv.conn)
        self.assertTrue(sb.Server._ls_to_saturn(srv, sb.ls_reset()))
        self.assertEqual((srv.conn["reset_t"], out[-1]), (7.0, sb.ls_reset()))


def room_ready(body):
    """{row name: ready} from a T_ROOM body's first page: the rows, then the tail's Ready mask."""
    total, start, n = body[11:14]
    off, names = 14, []
    for _ in range(n):
        k = body[off + 4]
        names.append(body[off + 5:off + 5 + k].decode())
        off += 5 + k
    off += 2                                                    # phase, seats used
    off += 1 + 1 + body[off + 1]                                # news seq, news
    off += 2                                                    # next host, delay mode
    off += 1 + body[off]                                        # places in the wait line
    off += 1 + 2 * body[off]                                    # pings
    k, mask = body[off], struct.unpack(">H", body[off + 1:off + 3])[0]
    return dict((nm, bool(mask >> i & 1)) for i, nm in enumerate(names[:k]))


def room_count(body):
    """The ms left on the host's Start countdown from a T_ROOM body's first page: the u16 after the Ready mask."""
    total, start, n = body[11:14]
    off = 14
    for _ in range(n):
        off += 5 + body[off + 4]
    off += 2
    off += 1 + 1 + body[off + 1]
    off += 2
    off += 1 + body[off]
    off += 1 + 2 * body[off]
    off += 1 + 2                                                # the Ready mask
    assert off + 2 == len(body), (off, len(body))               # the last field of the tail
    return struct.unpack(">H", body[off:off + 2])[0]


class Ready(Aether):
    """A member says Ready (ROOM_DO 19) or not (20); every member's Saturn reads it in its ROOM (after the pings: the
    member rows' count and a 16-bit mask). It only shows: the host's Start does not wait for it. A start clears it;
    so does leaving; it is refused while a start loads or the game plays."""

    def helper(self, l):
        """Aether's menu on l's helper (HELLO title AETHER): its ROOM carries the pings and the Ready mask."""
        pf = os.path.join(self.dir, l.name + ".txt")
        with open(pf, "w") as f:
            f.write(l.name + "\n")
        h = sb.Helper(pf, links=l, clock=self.clock)
        call = h.new_call()
        hello = bytes([5]) + struct.pack(">II", 0x35F, 0) + bytes([6]) + b"AETHER"
        self.assertEqual(sb.Decoder().feed(h.handle(call, sb.T_HELLO, 1, hello))[0][0], sb.T_WELCOME)
        return h, call

    def room(self, h, call, seq=40):
        t, _, body = sb.Decoder().feed(h.handle(call, sb.T_ROOM_Q, seq, b"\0"))[0]
        self.assertEqual(t, sb.T_ROOM)
        self.assertLessEqual(len(body), sb.MAX_LEN)
        return room_ready(body)

    def test_ready_travels_to_every_member_and_a_start_clears_it(self):
        self.assertEqual((sb.RO_READY, sb.RO_UNREADY), (19, 20))
        a, b, c = self.bm_room("A", "B", "C")
        ha, ca = self.helper(a)
        hb, cb = self.helper(b)
        self.assertEqual(self.room(ha, ca), {"A": False, "B": False, "C": False})
        self.assertEqual(self.do(hb, cb, sb.RO_READY), (0, 0))  # a guest: through the host
        self.assertEqual(self.do(ha, ca, sb.RO_READY), (0, 0))  # the host itself
        self.advance(1.0)
        for h, call in ((ha, ca), (hb, cb)):
            self.assertEqual(self.room(h, call), {"A": True, "B": True, "C": False})
        self.until(lambda: sorted(c.rooms.room().ready) == sorted([a.hid, b.hid]), 5, "C's copy has it")
        self.assertEqual(self.do(hb, cb, sb.RO_UNREADY), (0, 0))
        self.advance(1.0)
        self.assertEqual(self.room(ha, ca), {"A": True, "B": False, "C": False})
        self.assertEqual(a.rooms.start()[0], 0)                 # C was not ready: the start does not wait for it
        self.advance(sb.START_COUNT_S + 1.0)                    # (an Aether host: after its countdown)
        self.assertEqual(a.rooms.room().ready, [])
        self.assertEqual(a.rooms.set_ready(True), (sb.E_STARTING, 0))     # refused while it starts
        self.do(hb, cb, sb.RO_READY)                            # a guest's: the host refuses it
        self.advance(1.0)
        self.assertEqual(a.rooms.room().ready, [])
        self.assertEqual(self.room(hb, cb), {"A": False, "B": False, "C": False})

    def test_leaving_drops_the_mark(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.assertEqual(b.rooms.set_ready(True), (0, 0))
        self.advance(1.0)
        self.assertEqual(a.rooms.room().ready, [b.hid])
        b.rooms.leave()
        self.advance(1.0)
        self.assertEqual(a.rooms.room().ready, [])

    def test_the_mark_travels_between_helpers_and_an_older_reader_stops_before_it(self):
        r = sb.Room(0x1234, b"H" * 8, 0.0)
        r.members = [b"H" * 8, b"W" * 8]
        r.ready = [b"W" * 8]
        body = sb.room_pack(r, 0.0)
        self.assertEqual((sb.room_unpack(body, 0.0).ready, sb.room_unpack(body, 0.0).line), ([b"W" * 8], []))
        r.line = [b"H" * 8]
        body = sb.room_pack(r, 0.0)
        u = sb.room_unpack(body, 0.0)
        self.assertEqual((u.ready, u.line), ([b"W" * 8], [b"H" * 8]))
        old = sb.room_unpack(body[:-9], 0.0)                    # an older helper's body: it ends at the line
        self.assertEqual((old.ready, old.line), ([], [b"H" * 8]))


class Countdown(Ready):
    """(Aether) An Aether host's Start counts down START_COUNT_S (5 s) before the room's start (the load) begins.
    Every member's ROOM carries the ms left after the Ready mask (u16, 0: none runs), so every menu shows the same
    number; the host's cancel (ROOM_DO DECIDE, DEC_CANCEL) clears it and nothing loads."""

    def count(self, h, call):
        t, _, body = sb.Decoder().feed(h.handle(call, sb.T_ROOM_Q, 41, b"\0"))[0]
        self.assertEqual(t, sb.T_ROOM)
        self.assertLessEqual(len(body), sb.MAX_LEN)
        return room_count(body)

    def test_start_counts_down_on_every_console_then_loads(self):
        self.assertEqual(sb.START_COUNT_S, 5.0)
        a, b, c = self.bm_room("A", "B", "C")
        ha, ca = self.helper(a)
        hb, cb = self.helper(b)
        self.assertEqual((self.count(ha, ca), self.count(hb, cb)), (0, 0))
        self.assertEqual(self.do(ha, ca, sb.RO_START), (0, 3))
        self.assertEqual(self.count(ha, ca), 5000)
        self.assertEqual(a.rooms.room().phase, sb.PH_IDLE)      # nothing loads yet
        self.advance(1.0)
        na, nb = self.count(ha, ca), self.count(hb, cb)
        self.assertTrue(3900 <= na <= 4000, na)
        self.assertLessEqual(abs(na - nb), 250)                 # the guest's is the host's, one test tick later
        self.assertEqual(self.do(ha, ca, sb.RO_START), (0, 3))  # pressed again: the countdown stands
        self.assertTrue(3900 <= self.count(ha, ca) <= 4000)
        self.assertIsNone(a.rooms.room().start)
        self.advance(sb.START_COUNT_S - 1.0 + 0.5)
        r = a.rooms.room()
        self.assertEqual((r.phase, r.count_end), (sb.PH_LOADING, None))
        self.assertIsNotNone(r.start)
        self.advance(1.0)
        self.assertEqual((self.count(ha, ca), self.count(hb, cb)), (0, 0))
        self.assertEqual(b.rooms.room().phase, sb.PH_LOADING)

    def test_the_hosts_cancel_clears_it_and_nothing_loads(self):
        a, b = self.bm_room("A", "B")
        ha, ca = self.helper(a)
        hb, cb = self.helper(b)
        self.assertEqual(self.do(ha, ca, sb.RO_START), (0, 2))
        self.advance(1.0)
        self.assertGreater(self.count(hb, cb), 0)
        self.assertEqual(self.do(hb, cb, sb.RO_DECIDE, sb.DEC_CANCEL)[0], sb.E_NOT_HOST)    # a guest cannot
        self.assertEqual(self.do(ha, ca, sb.RO_DECIDE, sb.DEC_CANCEL), (0, 0))
        self.advance(1.0)
        self.assertEqual((self.count(ha, ca), self.count(hb, cb)), (0, 0))
        self.advance(sb.START_COUNT_S + 1.0)
        r = a.rooms.room()
        self.assertEqual((r.phase, r.start, r.playing), (sb.PH_IDLE, None, False))

    def test_another_game_or_a_new_host_clears_it(self):
        a, b, c = self.bm_room("A", "B", "C")
        a.aether_client = True
        self.assertEqual(a.rooms.start(), (0, 3))
        a.rooms.set_game(DH)
        self.assertIsNone(a.rooms.room().count_end)
        self.assertEqual(a.rooms.start()[0], 0)
        self.advance(1.0)
        self.assertIsNotNone(b.rooms.room().count_end)
        a.rooms.leave()                                         # B hosts now: A's countdown is not B's
        self.until(lambda: b.rooms.room().host == b.hid, 10, "B hosts")
        self.assertIsNone(b.rooms.room().count_end)
        self.advance(sb.START_COUNT_S + 1.0)
        self.assertEqual(b.rooms.room().phase, sb.PH_IDLE)

    def test_when_nobody_is_left_at_its_end_it_just_stops(self):
        a, b = self.bm_room("A", "B")
        a.aether_client = True
        self.assertEqual(a.rooms.start(), (0, 2))
        b.rooms.leave()
        self.advance(sb.START_COUNT_S + 1.0)
        r = a.rooms.room()
        self.assertEqual((r.phase, r.count_end, r.start), (sb.PH_IDLE, None, None))

    def test_another_programs_host_starts_at_once(self):
        a, b = self.bm_room("A", "B")
        self.assertFalse(a.aether_client)
        self.assertEqual(a.rooms.start(), (0, 2))
        self.assertEqual((a.rooms.room().phase, a.rooms.room().count_end), (sb.PH_LOADING, None))

    def test_it_travels_between_helpers_and_an_older_reader_stops_before_it(self):
        r = sb.Room(0x1234, b"H" * 8, 0.0)
        r.members = [b"H" * 8, b"W" * 8]
        r.count_end = 10.0
        body = sb.room_pack(r, 7.5)
        self.assertEqual(body[-2:], b"\x09\xc4")               # 2500 ms
        u = sb.room_unpack(body, 100.0)
        self.assertAlmostEqual(u.count_end, 102.5)
        self.assertEqual((u.line, u.ready), ([], []))
        self.assertIsNone(sb.room_unpack(body[:-2], 100.0).count_end)   # an older helper's body ends at the Ready list
        r.count_end = None
        self.assertIsNone(sb.room_unpack(sb.room_pack(r, 7.5), 100.0).count_end)
        r.count_end = 7.0                                       # due, not fired yet: 1 ms, still running
        self.assertEqual(sb.count_ms(r, 7.5), 1)


class Home(test_rooms.Rooms):
    """(Aether) A room's game launched from Aether goes back to Aether when it ends: the disc's panel is told LOAD why 3
    (go home), only a panel that says it can (CAP_HOME), and the player is still in the room when Aether calls in."""

    def setUp(self):
        super().setUp()
        self._count, sb.START_COUNT_S = sb.START_COUNT_S, 0.0  # these start at once (Countdown covers the countdown)

    def tearDown(self):
        sb.START_COUNT_S = self._count
        super().tearDown()

    def aether(self, l):
        pf = os.path.join(self.dir, l.name + ".txt")
        with open(pf, "w") as f:
            f.write(l.name + "\n")
        h = sb.Helper(pf, links=l, shelf=sb.GameShelf(folders=[]), clock=self.clock)
        self.hello(h, 0, sb.AETHER_TITLE)
        return h

    def hello(self, h, game, title, caps=0x5F | sb.CAP_LOADS_DISCS | sb.CAP_ROOMS):
        h.call = h.new_call()
        body = bytes([5]) + struct.pack(">II", caps, game) + bytes([len(title)]) + title.encode()
        self.assertEqual(sb.Decoder().feed(h.handle(h.call, sb.T_HELLO, 1, body))[0][0], sb.T_WELCOME)

    def poll(self, h):
        t, _, body = sb.Decoder().feed(h.handle(h.call, sb.T_POLL, 2, b"\0\0"))[0]
        return t, body

    def launched(self):
        """A (Aether on a Satiator) and B in A's Die Hard room; A's start: LOAD, LOADING, the disc boots."""
        a, b = self.group("A", "B")
        ha = self.aether(a)
        a.rooms.create()
        a.rooms.set_game(DH)
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "joined")
        self.assertEqual(a.rooms.start()[0], 0)
        self.advance(1.0)
        t, body = self.poll(ha)
        self.assertEqual((t, struct.unpack(">IB", body[:5])), (sb.T_LOAD, (DH, sb.LOAD_PARTNER)))
        t, _, _ = sb.Decoder().feed(ha.handle(ha.call, sb.T_LOADING, 3, struct.pack(">IB", DH, 0)))[0]
        self.assertEqual(t, sb.T_OK)
        ha.call_ended(ha.call)
        return a, b, ha

    def disc(self, h, caps=0x5F | sb.CAP_LOADS_DISCS | sb.CAP_ROOMS | sb.CAP_HOME):
        self.hello(h, DH, "DIE HARD ARCADE", caps)

    def test_the_start_itself_is_not_sent_home(self):
        a, b, ha = self.launched()
        self.disc(ha)
        t, body = self.poll(ha)
        self.assertFalse(t == sb.T_LOAD and body[4] == sb.LOAD_HOME)

    def test_after_the_game_the_disc_is_sent_home_and_aether_finds_the_room_idle_with_everyone(self):
        a, b, ha = self.launched()
        self.disc(ha)
        self.advance(1.0)
        self.assertEqual(a.rooms.end_game(), (0, 0))            # the game is over (the host's end)
        self.advance(1.0)
        ha.call_ended(ha.call)                                  # the console reset: its disc's panel calls back in
        self.disc(ha)
        t, body = self.poll(ha)
        self.assertEqual((t, struct.unpack(">IB", body[:5])), (sb.T_LOAD, (0, sb.LOAD_HOME)))
        self.assertEqual(self.poll(ha)[0], sb.T_LOAD)           # on every POLL until LOADING
        t, _, _ = sb.Decoder().feed(ha.handle(ha.call, sb.T_LOADING, 4, struct.pack(">IB", 0, 0)))[0]
        self.assertEqual(t, sb.T_OK)
        self.assertNotEqual(self.poll(ha)[0], sb.T_LOAD)
        self.assertTrue(a.loading)                              # the seat is held while it boots Aether
        ha.call_ended(ha.call)
        self.hello(ha, 0, sb.AETHER_TITLE)                      # Aether re-attaches (or calls again)
        self.assertNotEqual(self.poll(ha)[0], sb.T_LOAD)
        r = a.rooms.room()
        self.assertEqual((r.phase, sorted(r.members)), (sb.PH_IDLE, sorted([a.hid, b.hid])))
        t, _, body = sb.Decoder().feed(ha.handle(ha.call, sb.T_ROOM_Q, 5, b"\0"))[0]
        self.assertEqual((t, body[2] & sb.RF_MINE), (sb.T_ROOM, sb.RF_MINE))
        self.disc(ha)                                           # Aether's HELLO ended it: a disc booted by hand stays
        self.assertNotEqual(self.poll(ha)[0], sb.T_LOAD)

    def test_going_home_never_depends_on_the_call_or_how_long_the_boot_takes(self):
        """The line is dropped 3 s after LOADING (a DreamPi's: the reset is coming) and Aether calls in minutes later on
        a new call: still in the room, seat kept, the room idle. The bound is LOAD_HOLD_S."""
        a, b, ha = self.launched()
        self.disc(ha)
        a.rooms.end_game()
        self.advance(1.0)
        ha.call_ended(ha.call)
        self.disc(ha)
        self.assertEqual(struct.unpack(">IB", self.poll(ha)[1][:5]), (0, sb.LOAD_HOME))
        sb.Decoder().feed(ha.handle(ha.call, sb.T_LOADING, 4, struct.pack(">IB", 0, 0)))
        ha.call_ended(ha.call)                                  # the helper ends the line: no call to keep
        ha.set_presence(False)
        seat = a.rooms.room().seat_of(a.hid)
        end = self.clock.t + sb.LOAD_HOLD_S - 20                # a slow Satiator boot, then Aether's own dial
        while self.clock.t < end:
            self.step(0.5)
            ha.tick()
        self.assertEqual(a.lobby_state(), sb.LB_IN)
        self.hello(ha, 0, sb.AETHER_TITLE)
        ha.set_presence(True)
        self.advance(1.0)
        r = a.rooms.room()
        self.assertEqual((r.phase, sorted(r.members), r.seat_of(a.hid)), (sb.PH_IDLE, sorted([a.hid, b.hid]), seat))
        self.assertTrue(b.rooms.room() is not None and b.rooms.room().rid == r.rid)

    def test_after_a_played_relay_game_the_disc_is_sent_home(self):
        a, b, ha = self.launched()
        self.disc(ha)
        b.set_local(game=DH, where=sb.W_SWITCHBOARD)            # B's disc came up too
        self.advance(2.0)
        self.assertTrue(a.patch and b.patch)
        self.assertTrue(a.go(a.patch.idx, DH) and b.go(b.patch.idx, DH))
        self.advance(2.0)
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        self.disc(ha)                                           # the game quits to its switchboard: HELLO again
        t, body = self.poll(ha)
        self.assertEqual((t, struct.unpack(">IB", body[:5])), (sb.T_LOAD, (0, sb.LOAD_HOME)))
        self.assertIsNone(a.patch)                              # our side of the relay ended at the re-attach
        b.set_local(where=sb.W_SWITCHBOARD)                     # B's game lost its peer and quit to its panel too
        self.advance(sb.ROOM_OVER_S + 2)
        r = a.rooms.room()
        self.assertEqual((r.phase, sorted(r.members)), (sb.PH_IDLE, sorted([a.hid, b.hid])))

    def test_after_a_played_lockstep_game_the_disc_is_sent_home(self):
        a, b = self.group("A", "B")
        for l in (a, b):
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
        ha = self.aether(a)
        a.rooms.create()
        a.rooms.set_game(BM)
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "joined")
        self.assertEqual(a.rooms.start()[0], 0)
        self.advance(1.0)
        t, body = self.poll(ha)
        self.assertEqual((t, struct.unpack(">IB", body[:5])), (sb.T_LOAD, (BM, sb.LOAD_PARTNER)))
        sb.Decoder().feed(ha.handle(ha.call, sb.T_LOADING, 3, struct.pack(">IB", BM, 0)))
        ha.call_ended(ha.call)
        self.hello(ha, BM, "SATURN BOMBERMAN", 0x5F | sb.CAP_LOADS_DISCS | sb.CAP_ROOMS | sb.CAP_HOME)
        b.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.advance(2.0)
        self.assertEqual(self.poll(ha)[0], sb.T_START)          # the start itself: not home
        self.assertTrue(a.ls.go(BM) and b.ls.go(BM))
        for run in range(10):
            for l in (a, b):
                l.ls.from_saturn(sb.ls_up(run, 0))
            self.advance(0.05, dt=0.05)
        self.advance(1.0)
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        self.assertEqual(a.rooms.end_game(), (0, 0))            # the host ends it for everyone (its hook resets)
        ha.call_ended(ha.call)                                  # SYSRES: the line goes
        self.hello(ha, BM, "SATURN BOMBERMAN", 0x5F | sb.CAP_LOADS_DISCS | sb.CAP_ROOMS | sb.CAP_HOME)
        t, body = self.poll(ha)
        self.assertEqual((t, struct.unpack(">IB", body[:5])), (sb.T_LOAD, (0, sb.LOAD_HOME)))
        self.advance(1.0)
        r = a.rooms.room()
        self.assertEqual((r.phase, sorted(r.members)), (sb.PH_IDLE, sorted([a.hid, b.hid])))

    def test_a_start_cancelled_while_the_disc_waits_sends_it_home_at_once(self):
        a, b, ha = self.launched()
        self.disc(ha)                                           # on the disc's panel, B never loads
        self.assertNotEqual(self.poll(ha)[0], sb.T_LOAD)
        self.assertEqual(a.rooms.end_game(), (0, 0))            # the host cancels the start: no HELLO comes
        t, body = self.poll(ha)
        self.assertEqual((t, struct.unpack(">IB", body[:5])), (sb.T_LOAD, (0, sb.LOAD_HOME)))

    def test_a_panel_that_cannot_go_home_is_never_told_to(self):
        a, b, ha = self.launched()
        self.disc(ha)
        a.rooms.end_game()
        self.advance(1.0)
        ha.call_ended(ha.call)
        self.disc(ha, caps=0x5F | sb.CAP_LOADS_DISCS | sb.CAP_ROOMS)
        self.assertNotEqual(self.poll(ha)[0], sb.T_LOAD)

    def test_the_rooms_next_game_on_another_disc_goes_through_aether(self):
        a, b, ha = self.launched()
        self.disc(ha)
        a.rooms.end_game()
        self.advance(1.0)
        a.rooms.set_game(BM)
        self.advance(1.0)
        a.rooms.start()
        self.advance(1.0)
        t, body = self.poll(ha)                                 # not the disc's own /online scan: Aether loads it
        self.assertEqual((t, struct.unpack(">IB", body[:5])), (sb.T_LOAD, (0, sb.LOAD_HOME)))
        sb.Decoder().feed(ha.handle(ha.call, sb.T_LOADING, 4, struct.pack(">IB", 0, 0)))
        ha.call_ended(ha.call)
        self.hello(ha, 0, sb.AETHER_TITLE)                      # Aether is back: the room's game is its LOAD
        t, body = self.poll(ha)
        self.assertEqual((t, struct.unpack(">IB", body[:5])), (sb.T_LOAD, (BM, sb.LOAD_PARTNER)))


if __name__ == "__main__":
    unittest.main()
