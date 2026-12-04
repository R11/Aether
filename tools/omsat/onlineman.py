"""ONLINE.MAN: the card's manifest of its switchboard discs, for R11's lab mode (switchboard #20, the S0 gate): the
disc forwards it whole, and the lab checks each disc's Track 01 md5 against the pinned games.json.

    python -m omsat online-man CARD        write it again (python -m omsat.onlineman CARD [--dry-run])

Where: /aether/ONLINE.MAN on an Aether card (its discs: AetherOnlineGames/, as ONLINE.IDX lists them); on a card with
no /aether (a switchboard-front card, discs in /online/<DISC>/ as switchboard's docs say) /ONLINE.MAN at the root,
written only here (the Card Manager writes Aether cards only). online_idx writes it with ONLINE.IDX, sbdiscs make after
making discs. Replaced whole. The Card Manager's Core/Card/OnlineManifest.cs writes the same bytes
(contract/fixtures/online_man.json holds both to that).

One JSON object, compact (no spaces, no newline), printable-ASCII paths, at most MAX bytes:
    {"format":1,"front":..,"aether_build":..,"switchboard_commit":..,"games_json_schema":..,"written":..,"discs":[..]}
    front               "aether" or "switchboard", the front the discs were built with (below)
    aether_build        <version>-<commit> from the card's /autoboot.iso build string ("Aether 0.3 007dafb 2026-11-30"
                        gives 0.3-007dafb; a build without a commit, 0.3-dev); a card without one, this checkout's
    switchboard_commit  the pin (sbvendor.short); games_json_schema: the pinned games.json's schema
    written             UTC, yyyy-mm-ddThh:mm:ssZ
    discs               each {"disc","match_id","cue","track01","track01_md5"}, sorted by disc (then cue path): every
                        disc read_disc reads whose match id the pinned games.json lists (SBLINK included; SBLOBBY has
                        none); card paths from the root ("/AetherOnlineGames/..."); track01_md5 is the md5 of the file
                        on the card now, never games.json's. A disc whose match id is not at the pin is left out.

front: each disc's Track 01 md5 is looked up with sbmanifest.front_of. Discs it does not know (a Track 01 neither front
made at the pin) go in with their real md5 and do not vote; every known disc must say the same front, else nothing is
written. No known disc at all is refused too (any front would be a guess).

Refused (ManifestError, nothing written): fronts that disagree or none known, a path that is not printable ASCII, or a
file over MAX bytes (the disc sends only that much, else status 13). A refusal, or a card with no such discs, removes an
older ONLINE.MAN, so the lab never checks md5s of discs no longer there (it then says the manifest is missing).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import sbmanifest, sbvendor

ROOT = Path(__file__).resolve().parents[2]
NAME = "ONLINE.MAN"
MAX = 4096
FORMAT = 1
AETHER_FOLDER = "AetherOnlineGames"     # online_idx.FOLDER
SB_FOLDER = "online"                    # switchboard's card layout: /online/<DISC>/<DISC>.cue
ISO_WINDOW = 4 << 20                    # ReleaseAssembler.BuildOf reads the first 4 MB
_WORD = r"(?:Aether|VibeMenu)"          # CardPaths.BuildWord
BUILD_RE = re.compile(_WORD + r" ([0-9]+\.[0-9]+[0-9A-Za-z.]*) ([0-9a-f]{7,40})[^\x00\s]*(?: [0-9]{4}-[0-9]{2}-[0-9]{2})?")
DEV_RE = re.compile(_WORD + r" ([0-9]+\.[0-9]+[0-9A-Za-z.]*) dev(?![0-9A-Za-z])")   # AetherBuild.DevRe


class ManifestError(Exception):
    pass


def _reader():
    import importlib.util
    spec = importlib.util.spec_from_file_location("sbhelper", ROOT / "online" / "switchboard" / "helper" / "sbhelper.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_of_iso(iso: Path) -> str | None:
    """'<version>-<commit>' (or '<version>-dev') from an autoboot.iso's build string, as the Card Manager reads it."""
    try:
        with open(iso, "rb") as f:
            text = f.read(ISO_WINDOW).decode("latin-1")
    except OSError:
        return None
    m = BUILD_RE.search(text)
    if m:
        return "%s-%s" % (m.group(1), m.group(2))
    m = DEV_RE.search(text)
    return "%s-dev" % m.group(1) if m else None


def own_build() -> str:
    """This checkout's: menu/src/version.h's version and git's short commit (or dev)."""
    try:
        m = re.search(r'#define\s+VIBEMENU_VERSION\s+"([^"]*)"', (ROOT / "menu" / "src" / "version.h").read_text(encoding="utf-8"))
        ver = m.group(1) if m else "0"
    except OSError:
        ver = "0"
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short=7", "HEAD"], capture_output=True, text=True)
        sha = r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else "dev"
    except OSError:
        sha = "dev"
    return "%s-%s" % (ver, sha)


def aether_build(card: Path) -> str:
    return build_of_iso(Path(card) / "autoboot.iso") or own_build()


def _md5(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _child(card: Path, name: str) -> Path | None:
    try:
        return next((p for p in card.iterdir() if p.is_dir() and p.name.lower() == name.lower()), None)
    except OSError:
        return None


def is_aether(card: Path) -> bool:
    return (Path(card) / "aether").is_dir()


def path_of(card: Path) -> Path:
    """/aether/ONLINE.MAN on an Aether card, else /ONLINE.MAN at the root."""
    card = Path(card)
    return card / "aether" / NAME if is_aether(card) else card / NAME


def _card_path(card: Path, p: Path) -> str:
    s = "/" + Path(os.path.relpath(p, card)).as_posix()
    if not all(" " <= c <= "~" for c in s):
        raise ManifestError("%s: not a printable-ASCII path (ONLINE.MAN holds ASCII paths): rename it" % s)
    return s


def discs(card: Path, manifest: dict, log=None) -> list[dict]:
    """The card's switchboard discs with front (None: not known), sorted as written."""
    card = Path(card)
    folder = _child(card, AETHER_FOLDER if is_aether(card) else SB_FOLDER)
    if folder is None:
        return []
    sb = _reader()
    by_id = {}
    for d in manifest.get("discs", []):
        if isinstance(d.get("match_id"), str):
            by_id.setdefault(d["match_id"].upper(), d)
    out = []
    for cue in sorted(folder.rglob("*.cue")):
        got = sb.read_disc(str(cue))
        if not got:
            continue
        mid = "%08X" % got[0]
        e = by_id.get(mid)
        if e is None:
            if log:
                log("%s: match id %s is not in switchboard's games.json at %s, left out of %s" % (
                    _card_path(card, cue), mid, sbvendor.short(), NAME))
            continue
        t1 = sb._cue_track1(str(cue))
        if not t1 or not os.path.isfile(t1):
            continue
        md5 = _md5(Path(t1))
        out.append({"disc": e["disc"], "match_id": mid, "cue": _card_path(card, cue), "track01": _card_path(card, Path(t1)),
                    "track01_md5": md5, "_front": sbmanifest.front_of(e, md5)})
    # by disc, then cue path (component by component, case-folded: OnlineIndex.ComparePaths)
    out.sort(key=lambda d: (d["disc"], [c.lower() for c in d["cue"].split("/")]))
    return out


def front_of(found: list[dict]) -> str:
    known = {d["_front"] for d in found if d["_front"]}
    if len(known) > 1:
        sw = ", ".join(d["disc"] for d in found if d["_front"] == "switchboard")
        ae = ", ".join(d["disc"] for d in found if d["_front"] == "aether")
        raise ManifestError("the discs were built with different fronts (switchboard: %s; aether: %s): make them again "
                            "with one" % (sw, ae))
    if not known:
        raise ManifestError("no disc's Track 01 is one switchboard's games.json at %s lists (%s): make them again at the "
                            "pin" % (sbvendor.short(), ", ".join(d["disc"] for d in found)))
    return known.pop()


def build(card: Path, now: datetime | None = None, manifest: dict | None = None, aether: str | None = None,
          commit: str | None = None, log=None) -> bytes | None:
    """The file's bytes; None when the card has no switchboard discs. ManifestError when refused."""
    if manifest is None:
        manifest = sbmanifest.taken(json.loads(sbmanifest.KEPT.read_text(encoding="utf-8")))
    found = discs(card, manifest, log)
    if not found:
        return None
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    doc = {
        "format": FORMAT,
        "front": front_of(found),
        "aether_build": aether or aether_build(card),
        "switchboard_commit": commit or sbvendor.short(),
        "games_json_schema": manifest["schema"],
        "written": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "discs": [{k: d[k] for k in ("disc", "match_id", "cue", "track01", "track01_md5")} for d in found],
    }
    data = json.dumps(doc, separators=(",", ":")).encode("ascii")
    if len(data) > MAX:
        raise ManifestError("%s would be %d bytes, over the %d the disc reads (%d discs): not written" % (
            NAME, len(data), MAX, len(found)))
    return data


def _replace(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".omsat-new")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write(card: Path, now: datetime | None = None, manifest: dict | None = None, log=None) -> bytes | None:
    """Writes (or, with no discs, removes) the card's ONLINE.MAN; a refusal removes an older one, then raises."""
    out = path_of(card)
    try:
        data = build(card, now, manifest, log=log)
    except ManifestError:
        if out.is_file():
            out.unlink()
        raise
    if data is None:
        if out.is_file():
            out.unlink()
        return None
    _replace(out, data)
    return data


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m omsat online-man", description=__doc__.split("\n\n")[0])
    ap.add_argument("card", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="print it, write nothing")
    a = ap.parse_args(argv)
    if not a.card.is_dir():
        print("error: %s: not a folder" % a.card, file=sys.stderr)
        return 1
    note = lambda s: print("note: " + s)
    try:
        data = build(a.card, log=note) if a.dry_run else write(a.card, log=note)
    except (ManifestError, sbmanifest.SchemaError) as e:
        print("error: %s not written: %s" % (NAME, e), file=sys.stderr)
        return 1
    if data is None:
        print("no switchboard discs: no %s" % NAME)
    else:
        print(data.decode("ascii"))
        if not a.dry_run:
            print("wrote %s (%d B)" % (path_of(a.card), len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
