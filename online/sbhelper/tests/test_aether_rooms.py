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

    def test_a_drop_with_two_saturns_left_plays_on_and_with_one_left_ends_cleanly(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.playing(a, b, c)
        over = self.over(a, b, c)
        b.ls.end("our Saturn went quiet", over=False)          # B drops: A and C play on, B's pad idle
        self.advance(1.0)
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        self.assertIsNotNone(a.ls.sid)
        self.assertIn(1, a.ls.relay.dead)
        self.assertEqual(a.rooms.room().seat_of(b.hid), 1)      # B keeps its seat, idle
        c.rooms.leave()                                         # C leaves: only A would play on
        self.advance(1.0)
        self.assertIsNone(a.ls.sid)
        self.assertTrue(over["A"])
        self.assertEqual(a.rooms.room().phase, sb.PH_IDLE)
        self.until(lambda: b.rooms.room().phase == sb.PH_IDLE, 5, "B is back in the room")
        self.assertIn(b.hid, a.rooms.room().members)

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

    def resetting(self, *ls):
        """Each Saturn's hook says (LEAD) it takes LS_RESET; what each helper sends its Saturn from here on."""
        sent = {}
        for l in ls:
            sent[l.name] = []
            l.ls.deliver = sent[l.name].append
            l.ls.from_saturn(sb.ls_up(10, 0, lead=sb.LS_LEAD_RESET | sb.LS_LEAD_NONE))
            self.assertTrue(l.ls.feed.can_reset, l.name)
        return sent

    def test_the_last_saturn_left_is_reset_when_its_hook_can_be_and_the_room_is_kept(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.playing(a, b, c)
        sent = self.resetting(a)
        b.ls.end("our Saturn went quiet", over=False)
        c.rooms.leave()                                         # only A would play on: the host's own Saturn
        self.advance(1.0)
        self.assertIsNone(a.ls.sid)
        self.assertEqual(sent["A"].count(sb.ls_reset()), 3)    # its hook resets it (back to its disc's panel)
        self.assertEqual(a.rooms.room().phase, sb.PH_IDLE)
        self.assertIn(b.hid, a.rooms.room().members)            # nobody is put out of the room

    def test_outside_a_room_the_host_left_alone_is_reset_too_when_its_hook_can_be(self):
        a, b = self.bm_room("A", "B")
        self.playing(a, b)
        sent = self.resetting(a)
        a.ls.rcfg = None                                        # a session file's game: it used to play on alone
        b.ls.end("our Saturn went quiet", over=False)
        self.advance(1.0)
        self.assertIsNone(a.ls.sid)
        self.assertEqual(sent["A"].count(sb.ls_reset()), 3)

    def test_a_hook_that_cannot_reset_is_never_sent_one(self):
        a, b, c = self.bm_room("A", "B", "C")
        self.playing(a, b, c)
        sent = []
        a.ls.deliver = sent.append
        b.ls.end("our Saturn went quiet", over=False)
        c.rooms.leave()
        self.advance(1.0)
        self.assertIsNone(a.ls.sid)
        self.assertNotIn(sb.ls_reset(), sent)

    def test_a_seat_left_alone_by_its_lost_host_is_reset_and_ends_instead_of_playing_solo(self):
        a, b = self.bm_room("A", "B")
        self.playing(a, b)
        sent = self.resetting(b)
        self.net.down.add(a.sock)                               # A's helper dies mid-game
        self.until(lambda: b.ls.sid is None, sb.LOSS_S + sb.ROOM_LOST_S + 5, "B's game ends", dt=0.5)
        self.assertFalse(b.ls.solo)
        self.assertEqual(sent["B"].count(sb.ls_reset()), 3)

    def test_the_hosts_session_end_resets_a_seat_whose_hook_can_be(self):
        a, b = self.bm_room("A", "B")
        self.playing(a, b)
        sent = self.resetting(b)
        b.ls.rcfg = None                                        # not a room's session: it would have played solo
        sid = b.ls.sid
        b.ls.on_datagram(sb.D_LS_END, b.peers[a.hid], struct.pack(">IB", sid, 0))
        self.assertEqual((b.ls.sid, b.ls.solo), (None, False))
        self.assertEqual(sent["B"].count(sb.ls_reset()), 3)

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
            self.assertEqual(sorted(l.rooms.room().members), sorted([a.hid, b.hid, c.hid]), l.name)
        self.assertEqual([sent[n].count(sb.ls_reset()) for n in "ABC"], [3, 3, 0])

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


class Home(test_rooms.Rooms):
    """(Aether) A room's game launched from Aether goes back to Aether when it ends: the disc's panel is told LOAD why 3
    (go home), only a panel that says it can (CAP_HOME), and the player is still in the room when Aether calls in."""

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
