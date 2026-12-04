"""online/tools/test_matchlocal.py -- the local matchmaker answers sbhelper's HttpMatchmaker exactly as it expects."""
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "switchboard", "helper"))
import matchlocal  # noqa: E402
import sbhelper  # noqa: E402


class MatchLocal(unittest.TestCase):
    def setUp(self):
        self.srv = matchlocal.make_server("127.0.0.1", 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d/match_service.php" % self.port
        self.mm = sbhelper.HttpMatchmaker(self.url)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def test_wait_then_match(self):
        self.assertTrue(self.mm.wait("69", "10.0.0.22", 21001))
        self.assertIsNone(self.mm.status("69", "10.0.0.22"))                       # nobody yet
        self.assertEqual(self.mm.match("69", "10.0.0.33", 21002), ("10.0.0.22", 21001))
        self.assertEqual(self.mm.status("69", "10.0.0.22"), ("10.0.0.33", 21002))  # the waiter learns who
        self.assertIsNone(self.mm.status("69", "10.0.0.22"))                       # told once

    def test_same_host_two_helpers(self):                                          # one PC, two ports
        self.assertTrue(self.mm.wait("69", "127.0.0.1", 21001))
        self.assertEqual(self.mm.match("69", "127.0.0.1", 21002), ("127.0.0.1", 21001))
        self.assertEqual(self.mm.status("69", "127.0.0.1"), ("127.0.0.1", 21002))

    def test_never_matches_itself_or_another_room(self):
        self.assertTrue(self.mm.wait("69", "10.0.0.22", 21001))
        self.assertIsNone(self.mm.match("69", "10.0.0.22", 21001))                 # the same endpoint
        self.assertIsNone(self.mm.match("42", "10.0.0.33", 21002))                 # another game id

    def test_timeout_clears_the_wait(self):
        self.assertTrue(self.mm.wait("69", "10.0.0.22", 21001))
        self.mm.timeout("69", "10.0.0.22")
        self.assertIsNone(self.mm.match("69", "10.0.0.33", 21002))

    def test_plain_user_agent_is_refused(self):                                    # as the real server: 406
        q = urllib.parse.urlencode({"action": "wait", "gameID": "69", "client_ip": "010000000022", "port": 1})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(self.url + "?" + q, timeout=5)
        self.assertEqual(e.exception.code, 406)

    def test_bad_key_is_refused(self):
        q = urllib.parse.urlencode({"action": "wait", "gameID": "69", "client_ip": "010000000022", "port": 1,
                                    "key": "wrong"})
        req = urllib.request.Request(self.url + "?" + q, headers={"User-Agent": sbhelper.HttpMatchmaker.UA})
        with urllib.request.urlopen(req, timeout=5) as r:
            self.assertEqual(json.loads(r.read().decode()).get("status"), "bad key")


if __name__ == "__main__":
    unittest.main()
