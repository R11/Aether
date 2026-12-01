"""online/sbhelper/test_aether.py -- Aether's changes to our sbhelper variant."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sbhelper  # noqa: E402


class Defaults(unittest.TestCase):
    def test_defaults(self):
        for k in ("SBHELPER_PORT", "SBHELPER_UDP_PORT"):
            os.environ.pop(k, None)
        a = sbhelper.build_parser().parse_args([])
        self.assertEqual(a.port, 20069)          # netlink_config: [server:199469] -> 127.0.0.1:20069
        self.assertEqual(a.udp_port, 20069)
        self.assertEqual(a.room, "69")           # lobby ID placeholder until Joe assigns one
        self.assertEqual(sbhelper.LAN_PORTS[0], 20069)   # never announces into R11's helpers (20011-20019)
        self.assertNotIn(20011, sbhelper.LAN_PORTS)

    def test_env_still_overrides(self):
        os.environ["SBHELPER_PORT"] = "21001"
        try:
            self.assertEqual(sbhelper.build_parser().parse_args([]).port, 21001)
        finally:
            del os.environ["SBHELPER_PORT"]


if __name__ == "__main__":
    unittest.main()
