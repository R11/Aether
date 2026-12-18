#!/usr/bin/env python3
"""front.py: a patch step's --own-boot needs no lib/ and leaves mkdisc.py own_tree's tree (AETHER/SB.BIN, AETHER.DSC, no
old records); without it the old files come from lib/ as before.
  /usr/bin/python3 -m unittest -v test_front"""

import argparse
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
COMMON = os.path.dirname(HERE)
TOOLS = os.path.join(os.path.dirname(os.path.dirname(COMMON)), "tools")
sys.path.insert(0, COMMON)
sys.path.insert(0, TOOLS)
import front  # noqa: E402
import mkdisc  # noqa: E402
import test_mkdisc_ownboot as fixture  # noqa: E402


def parse(*argv):
    ap = argparse.ArgumentParser()
    front.args(ap, "/nonexistent-lib")
    return ap.parse_args(list(argv))


class Front(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="front-"))
        self.loader = self.tmp / "loader.bin"
        self.loader.write_bytes(b"OURS" * 300)

    def test_own_boot_reads_no_lib(self):
        b = front.blobs(parse("--own-boot", "--loader", str(self.loader)), {})
        self.assertEqual(sorted(b), sorted(front.OLD))
        self.assertEqual(b["LOADER.BIN"], self.loader.read_bytes())
        self.assertEqual(b["XBAND.BIN"], bytes(front.SB_SLOT))
        self.assertFalse(any(any(v) for k, v in b.items() if k != "LOADER.BIN"))

    def test_without_own_boot_lib_is_still_needed(self):
        with self.assertRaises(SystemExit):
            front.blobs(parse(), {})

    def test_a_step_with_no_default_lib_takes_own_boot_alone(self):
        ap = argparse.ArgumentParser()
        front.args(ap, None, required=True)             # mkker4.py, mk3dd.py
        b = front.blobs(ap.parse_args(["--own-boot", "--loader", str(self.loader)]), {})
        self.assertEqual(b["LOADER.BIN"], self.loader.read_bytes())
        with self.assertRaises(SystemExit):
            front.blobs(ap.parse_args([]), {})

    def test_finish_leaves_our_tree_and_description(self):
        t1, at = fixture.track01()
        p = self.tmp / "t.bin"
        p.write_bytes(t1)
        front.finish(parse("--own-boot"), p)
        t = mkdisc.Track(p)
        root = mkdisc.root_of(t)
        self.assertEqual([r[1] for r in mkdisc.records(t, *root)], [".", "..", "GAME", "AETHER", "XBIP.BIN", "AETHER.DSC"])
        self.assertEqual(mkdisc.front_image(t)[1][1], "SB.BIN")
        self.assertEqual(mkdisc.disc_desc(t, root)[0]["lib"], None)

    def test_finish_does_nothing_without_own_boot(self):
        t1, _ = fixture.track01()
        p = self.tmp / "t.bin"
        p.write_bytes(t1)
        front.finish(parse(), p)
        self.assertEqual(p.read_bytes(), t1)


if __name__ == "__main__":
    unittest.main()
