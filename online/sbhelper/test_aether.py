"""online/sbhelper/test_aether.py -- Aether's changes to our sbhelper variant."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sbhelper  # noqa: E402


class Defaults(unittest.TestCase):
    """One household helper shared with R11's switchboard (user, 2026-12-02): his ports and his lobby room."""

    def test_defaults(self):
        for k in ("SBHELPER_PORT", "SBHELPER_UDP_PORT", "SBHELPER_ROOM", "SBHELPER_LAN_PORTS"):
            os.environ.pop(k, None)
        a = sbhelper.build_parser().parse_args([])
        self.assertEqual(a.port, 20011)          # netlink_config: [server:7926] -> 127.0.0.1:20011
        self.assertEqual(a.udp_port, 20011)
        self.assertEqual(a.room, "-1")           # R11's lobby room: no dial string reaches it
        self.assertEqual(sbhelper.LAN_PORTS, tuple(range(20011, 20020)))   # R11's helpers' announce range
        self.assertEqual(a.lan_ports, "20011-20019")

    def test_no_aether_only_number_is_left(self):
        src = open(sbhelper.__file__, encoding="utf-8").read()
        for old in ("20069", "199469", '"69"'):
            self.assertNotIn(old, src)

    def test_env_still_overrides(self):
        os.environ["SBHELPER_PORT"] = "21001"
        try:
            self.assertEqual(sbhelper.build_parser().parse_args([]).port, 21001)
        finally:
            del os.environ["SBHELPER_PORT"]


if __name__ == "__main__":
    unittest.main()
