#!/usr/bin/env python3
"""mkrelay.py: an Aether Online relay disc from an XBAND build (the games list's "relay" entries with a "build"): the
Aether front end (online/front) in place of XBAND OS, everything else on the disc as it was.

  python mkrelay.py SRC.cue OUTDIR --switchboard R11_SWITCHBOARD_CHECKOUT [--image switchboard.bin]
  python mkrelay.py --check OUT.cue SRC.cue --switchboard R11_SWITCHBOARD_CHECKOUT [--image switchboard.bin]

The source Track 01 must be one of the list's relay builds (md5). R11's mkdisc.py (unmodified, run with --image and no
other argument, as his mkonline.py does for a relay disc) writes the front end and its payload (the disc's own
XBLIBNET, game IP and FLD_KNL) over XBAND/XBAND.BIN's extent. Then the read-back (R1-R7) must be GREEN:
R1 the front end at the head of XBAND.BIN; R2 a relay payload (FDP2); R3 the payload's library, IP and FLD_KNL equal
the source disc's; R4 match id = CRC32 of GAMEINFO + IP + library + the game directory's first file, game id, dir fid
and the XBAND route; R5 only XBAND.BIN's sectors and its directory sector differ from the source Track 01; R6 audio
tracks identical; R7 the match id is the games list's for that build. Never writes to SRC."""

import argparse
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAMES = HERE.parent.parent / "games" / "aether_online_games.json"
IMAGE = HERE.parent.parent / "front" / "build" / "switchboard.bin"
SECTOR, USER = 2352, 2048


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def relay_builds():
    d = json.loads(GAMES.read_text(encoding="utf-8"))
    gs = d["games"] if isinstance(d, dict) else d
    return {g["build"]["track01_md5"]: g for g in gs if g.get("mode") == "relay" and g.get("build")}


def check(M, out_cue, src_cue, front, want_match=None):
    """The read-back; returns the failed checks' names (empty = GREEN)."""
    fails = []

    def gate(name, ok, detail, symptom):
        print("%-5s %s  %s" % ("GREEN" if ok else "RED", name, detail))
        if not ok:
            fails.append(name)
            print("      symptom: " + symptom)

    def tracks(cue):
        return [cue.parent / f for f in M.parse_cue(cue)]

    def root(t):
        pvd = t.user(16)
        return struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]

    def xbrec(t):
        d = M.find(t, *root(t), "XBAND")
        return M.find(t, d[2], d[3], "XBAND.BIN")

    ot, st = tracks(out_cue), tracks(src_cue)
    o, s = M.Track(ot[0]), M.Track(st[0])
    ox, sx = xbrec(o), xbrec(s)
    blob = o.extent(ox[2], ox[3])
    pf = front + b"\0" * (-len(front) % 4)
    gate("R1 front end in XBAND.BIN", blob[:len(pf)] == pf,
         "XBAND.BIN %d B; first %d B == front end md5 %s" % (ox[3], len(pf), hashlib.md5(front).hexdigest()),
         "the disc boots XBAND OS or another front end")
    fmt = M.PAYLOAD_FMT
    p = blob[len(pf):len(pf) + struct.calcsize(fmt)]
    ok = len(p) == struct.calcsize(fmt) and p[:4] == b"FDP2"
    gate("R2 relay payload", ok, "magic %r" % (p[:4],), "the front end finds no relay payload and cannot start the game")
    if ok:
        magic, gid, mid, fid, trk, ndir, title, dial, wait, direct, name, nlib, nip, nfld = struct.unpack(fmt, p)
        rest = blob[len(pf) + len(p):]
        parts = []
        for n in (nlib, nip, nfld):
            parts.append(rest[:n])
            rest = rest[n + (-n % 4):]
        lib, ip, fld = parts
        r = root(s)
        xbmap = s.extent(*M.find(s, *r, "XBMAP.BIN")[2:4])
        gdir, idir, ifile = (M.cstr(xbmap[4 + 16 * k:20 + 16 * k]) for k in range(3))
        irec = M.find(s, *r, idir)
        gi = s.extent(*M.find(s, irec[2], irec[3], ifile)[2:4])
        slib = s.extent(*M.find(s, irec[2], irec[3], M.cstr(gi[0xD8:0xE8]))[2:4])
        sip = s.extent(*M.find(s, *r, M.cstr(gi[0xC8:0xD8]))[2:4])
        sfld = s.extent(*M.find(s, *r, "FLD_KNL.BIN")[2:4])
        grec = M.find(s, *r, gdir)
        first = next(x for x in M.records(s, grec[2], grec[3]) if not x[4])
        crc = zlib.crc32(gi + sip + slib + s.extent(*first[2:4]))
        gate("R3 library, IP, FLD_KNL = the source's", (lib, ip, fld) == (slib, sip, sfld) and rest == b"",
             "lib %d IP %d FLD %d B, %d B trailing" % (len(lib), len(ip), len(fld), len(rest)),
             "the game boots with the wrong library or IP")
        routes = set(re.findall(rb"#1([0-9]{2})#\x00", s.extent(sx[2], sx[3])))
        nn = routes.pop().decode() if len(routes) == 1 else "??"
        gate("R4 ids and route", mid == crc and gid == struct.unpack(">I", gi[:4])[0] and fid == grec[0]
             and M.cstr(dial) == "#1%s#" % nn and M.cstr(wait) == "#0%s#" % nn,
             "match %08X (crc %08X), game id %08X, %r, dir fid %d, dial %s wait %s (source route %s)" %
             (mid, crc, gid, M.cstr(title), fid, M.cstr(dial), M.cstr(wait), nn),
             "the helpers pair it with the wrong game, or the direct dial uses the wrong route")
        if want_match is not None:
            gate("R7 match id = the games list's", "%08X" % mid == want_match.upper(),
                 "%08X vs %s" % (mid, want_match), "Aether and the helper do not know this disc as the listed game")
    nsec = len(s.data) // SECTOR
    allowed = set(range(sx[2], sx[2] + (sx[3] + USER - 1) // USER)) | {sx[5]}
    diff = [k for k in range(nsec) if o.data[k * SECTOR:(k + 1) * SECTOR] != s.data[k * SECTOR:(k + 1) * SECTOR]]
    bad = [k for k in diff if k not in allowed]
    gate("R5 nothing else changed", len(o.data) == len(s.data) and not bad and bool(diff),
         "%d of %d sectors differ, %d outside XBAND.BIN (lba %d) and its directory sector %d" %
         (len(diff), nsec, len(bad), sx[2], sx[5]), "game data changed: the game may crash or desync")
    same = [md5(x) == md5(y) for x, y in zip(ot[1:], st[1:])]
    gate("R6 audio tracks untouched", len(ot) == len(st) and all(same),
         "%d of %d tracks identical" % (sum(same), len(st) - 1), "music missing or wrong")
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cue", nargs="?")
    ap.add_argument("outdir", nargs="?")
    ap.add_argument("--switchboard", required=True, help="R11's switchboard checkout (mkdisc.py, mkcue.py)")
    ap.add_argument("--image", default=str(IMAGE))
    ap.add_argument("--check", nargs=2, metavar=("OUT_CUE", "SRC_CUE"), help="only the read-back")
    a = ap.parse_args()
    sbd = Path(a.switchboard).resolve()
    sys.path.insert(0, str(sbd))
    import mkdisc as M  # noqa: E402
    front = Path(a.image).read_bytes()
    builds = relay_builds()
    if a.check:
        out_cue, src_cue = Path(a.check[0]), Path(a.check[1])
        g = builds.get(md5(src_cue.parent / M.parse_cue(src_cue)[0]))
        fails = check(M, out_cue, src_cue, front, g["match_id"] if g else None)
        sys.exit(1 if fails else 0)
    if not (a.cue and a.outdir):
        ap.error("SRC.cue and OUTDIR (or --check)")
    src = Path(a.cue).resolve()
    t1 = md5(src.parent / M.parse_cue(src)[0])
    g = builds.get(t1)
    if g is None:
        raise SystemExit("%s: Track 01 md5 %s is none of the games list's relay builds (%s)" % (
            src, t1, ", ".join("%s %s" % (v["build"]["name"], k) for k, v in builds.items())))
    dest = Path(a.outdir).resolve() / g["folder"]
    if dest.exists():
        raise SystemExit("%s exists" % dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(dest.parent)) as tmp:
        r = subprocess.run([sys.executable, str(sbd / "mkdisc.py"), str(src), str(Path(tmp) / "d"),
                            "--image", str(Path(a.image).resolve())], capture_output=True, text=True)
        print(r.stdout + r.stderr, end="")
        if r.returncode:
            raise SystemExit("mkdisc.py failed (%d)" % r.returncode)
        made = next((Path(tmp) / "d").glob("* SWITCHBOARD.cue"))
        shutil.move(str(Path(tmp) / "d"), str(dest))
    out_cue = dest / made.name
    print("%s (%s %s) -> %s" % (g["title"], g["build"]["name"], t1, out_cue))
    fails = check(M, out_cue, src, front, g["match_id"])
    if fails:
        raise SystemExit("read-back RED: %s" % ", ".join(fails))


if __name__ == "__main__":
    main()
