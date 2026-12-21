#!/usr/bin/env python3
"""Bounds on what a linked helper's packets may make this helper do: a handler that raises, introductions and game
list queries used as a reflector, a refusal nobody asked for, text with control characters, far bundles, long seat
lists.  /usr/bin/python3 -m unittest -v test_peer_bounds"""

import logging
import os
import shutil
import socket
import struct
import tempfile
import types
import unittest

import test_lobby
import test_lockstep
import test_rooms

sb = test_rooms.sb
BM = test_rooms.BM


class Handlers(unittest.TestCase):
    """Server.step's handlers and line chores, as its ticks: only the running helper outlives one that raises."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.t = 1000.0
        self.srv = sb.Server(sb.Helper(os.path.join(self.dir, "p.txt"), shelf=sb.GameShelf(folders=[])),
                             "127.0.0.1", 0, clock=lambda: self.t)
        self.addCleanup(self.srv.close)
        self.ran = []
        self.srv.helper.tick = lambda: self.ran.append("helper")

    def knock(self):
        s = socket.create_connection(self.srv.lsock.getsockname())
        self.addCleanup(s.close)

    def test_a_handler_that_raises_still_raises_where_nobody_asked_otherwise(self):
        self.srv._accept = lambda: 1 // 0
        self.knock()
        with self.assertRaises(ZeroDivisionError):
            self.srv.step(1.0)

    def test_the_running_helper_logs_a_handler_that_raises_and_runs_on(self):
        self.srv.keep_running = True
        self.srv._accept = lambda: 1 // 0
        self.knock()
        with self.assertLogs("sbhelper", logging.ERROR) as logs:
            for _ in range(20):
                self.srv.step(1.0)
        self.assertEqual(self.ran, ["helper"] * 20)                             # the ticks after it still run
        self.assertEqual(len(logs.records), 1)                                  # now and then, not 20 times
        self.assertIn("ZeroDivisionError", logs.output[0])

    def test_the_running_helper_outlives_a_line_chore_that_raises(self):
        self.srv.helper.set_presence = lambda on: [][1]
        with self.assertRaises(IndexError):
            self.srv.step(0)
        self.srv.keep_running = True
        with self.assertLogs("sbhelper", logging.ERROR) as logs:
            for _ in range(5):
                self.srv.step(0)
        self.assertEqual(self.ran, ["helper"] * 5)
        self.assertEqual(len(logs.records), 1)


if __name__ == "__main__":
    unittest.main()
