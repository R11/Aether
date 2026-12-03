#!/usr/bin/env python3
"""R11's lockstep Die Hard Arcade (SBDHL, DIE HARD ARCADE 2P) and Winter Heat (SBWH4, WINTER HEAT 4P) on the Aether
front end, made the way R11's tooling makes them (NOTES.md).

    python mkr11.py SWITCHBOARD_CHECKOUT FRONT_BIN H2H_LIB OUT [--dh DH.cue] [--wh WH.cue] [--no-build]

SWITCHBOARD_CHECKOUT: R11's switchboard at 6b8b0e6 (main after 56618c7, where SBDHL and SBWH4 replaced his relay discs
SBDH and SBWHEAT; the hooks on patches/common/lsnet.h). Its hooks are built unmodified in his toolchain image (docker,
switchboard-build; --no-build takes the ones already in patches/*/build/) and must be the bytes HOOK_MD5 pins (his
mkonline.py REF_IMAGES still name the 2026-11-27 kit's hooks, from before lsnet.h). FRONT_BIN: our
front end, online/front/build/switchboard.bin. H2H_LIB: Sega's XBAND H2H library files (R11's docs/patch-your-own.md
lists them with their md5s; Sega's, never committed). Each disc: R11's mkonline.py (mkdh.py / mkwh.py, then mkdisc.py
with his arguments) with FRONT_BIN in place of his switchboard image. Writes OUT/online/SBDHL/, OUT/online/SBWH4/.
Prints each disc's Track 01 md5 and match id (read as the helper reads it). Never writes to a source image.
"""
import argparse
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HOOKS = {"SBDHL": "die-hard", "SBWH4": "winter-heat"}
HOOK_MD5 = {"die-hard": "0fa8f7603b12fab7ccd1828e2e12bb30", "winter-heat": "7ba95d6972aaca64f60cd1e770021057"}  # 6b8b0e6
TITLES = {"SBDHL": "DIE HARD ARCADE 2P", "SBWH4": "WINTER HEAT 4P"}
H2H_MD5 = {"LOADER.BIN": "24302e3f9f63a0dcf94ac76704d980e5", "FLD_KNL.BIN": "ea30d5124580b1aeab7d9abcf06594b0",
           "XBLIBUS.BIN": "615109cf44f78174534d1fbb2c47e452", "XBAND.BIN": "e6f84631914ed48be644df0b5c5b4f93",
           "DRAMDB.BIN": "bd7b7a2362885c8980209dbf1d850511", "XBAND.DAT": "c2adf6705c06172b2b40ccdf09f376d6",
           "GAMEINFO.BIN": "c94f2500ef2685719026e77f19abd1a6", "XBMAP.BIN": "373e0df8378953b574697ff9a33c72c6"}


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def build_hook(swb, patch):
    env = dict(os.environ, MSYS_NO_PATHCONV="1")         # as patches/common/build-hook.sh: patches/ mounted
    subprocess.run(["docker", "run", "--rm", "-v", "%s:/workspace" % (swb / "patches"), "-w", "/workspace/" + patch,
                    os.environ.get("SB_BUILD_IMAGE", "switchboard-build"), "make", "clean", "all"],
                   check=True, env=env, stdout=subprocess.DEVNULL)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("switchboard", type=Path)
    ap.add_argument("front", type=Path)
    ap.add_argument("lib", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--dh", help="Die Hard Arcade (USA) .cue (Track 01 md5 cf92e7e4...)")
    ap.add_argument("--wh", help="Winter Heat (USA) .cue (Track 01 md5 3a10f37b...)")
    ap.add_argument("--no-build", action="store_true")
    a = ap.parse_args()
    swb = a.switchboard.resolve()
    sys.path.insert(0, str(swb))
    import mkonline as K                          # R11's, unmodified
    for f, want in H2H_MD5.items():
        got = md5(a.lib / f) if (a.lib / f).is_file() else "missing"
        if got != want:
            raise SystemExit("%s: %s, not the tested %s (R11 docs/patch-your-own.md)" % (a.lib / f, got, want))
    todo = [(n, c) for n, c in (("SBDHL", a.dh), ("SBWH4", a.wh)) if c]
    if not todo:
        raise SystemExit("nothing to make: --dh and/or --wh")
    for n, _ in todo:
        patch = HOOKS[n]
        if not a.no_build:
            build_hook(swb, patch)
        got = md5(swb / "patches" / patch / "build" / "hook.bin")
        if got != HOOK_MD5[patch]:
            raise SystemExit("%s hook.bin %s is not R11's 6b8b0e6 build %s" % (patch, got, HOOK_MD5[patch]))
        print("hook %-11s %s (R11's 6b8b0e6)" % (patch, got))
    img = swb / "build" / "switchboard.bin"
    img.parent.mkdir(exist_ok=True)
    if img.exists() and md5(img) != md5(a.front):
        shutil.copyfile(img, img.with_suffix(".bin.r11"))
    shutil.copyfile(a.front, img)
    print("front end %s (%s)" % (md5(img), a.front))
    K.IMAGE, K.H2H_LIB = img, a.lib.resolve()
    spec = importlib.util.spec_from_file_location("sbhelper", ROOT / "online" / "sbhelper" / "sbhelper.py")
    sbh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sbh)
    a.out.mkdir(parents=True, exist_ok=True)
    for n, cue in todo:
        K.make(n, cue, a.out)
        dcue = a.out / "online" / n / (n + ".cue")
        mid, title = sbh.read_disc(str(dcue))[:2]
        if title != TITLES[n]:
            raise SystemExit("%s: title %r, not %r" % (dcue, title, TITLES[n]))
        print("%-6s match %08X %s  Track 01 %s" % (n, mid, title, md5(K.first_file(dcue))))


if __name__ == "__main__":
    main()
