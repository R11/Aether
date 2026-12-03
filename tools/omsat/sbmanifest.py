"""R11's switchboard games manifest against the Aether Online games list.

The Card Manager joins online/games/aether_online_games.json with switchboard's games.json on match id
(manager/.../Online/SwitchboardManifest.cs): seats, min players and players per Saturn come from the manifest (but for
an entry's "keep"), and a manifest disc with no Aether patch is shown as coming soon. The games list pins the manifest
at a switchboard commit ("switchboard"; move it with `mkpatches stamp --switchboard COMMIT`), so the pin moves with the
feed. The app's own pin, PIN (mirrors SwitchboardManifest.Commit), is the fallback; its file is kept as
online/games/switchboard_games.json and bundled.

    python -m omsat.sbmanifest check     every Aether entry's match id in the manifest at the list's pin (fetched
                                         when it is not PIN); fields that disagree
    python -m omsat.sbmanifest fetch     (re)write the kept copy from PIN (at a release, after moving PIN), then check

check exits 1 when an Aether entry's match id is missing from the manifest (other than Aether's own ports, which
switchboard does not make: OWN_PORTS) or a field disagrees without a "keep". A disc's match id moves when its hook
changes (Saturn Bomberman's moves when R11's switchboard PR #6 merges): move PIN and rebuild that patch together.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAMES = ROOT / "online" / "games" / "aether_online_games.json"
KEPT = ROOT / "online" / "games" / "switchboard_games.json"
PIN = "29591a0"   # SwitchboardManifest.Commit
URL = "https://raw.githubusercontent.com/R11/switchboard/%s/games.json" % PIN


def url_for(commit: str) -> str:
    return "https://raw.githubusercontent.com/R11/switchboard/%s/games.json" % commit


def pin_of(games: dict) -> str:
    """The commit the games list pins the manifest at (the app's own, PIN, when it names none)."""
    return games.get("switchboard") or PIN


def manifest_for(games: dict) -> dict:
    """The manifest at the list's pin: the kept copy for PIN, else fetched from switchboard."""
    pin = pin_of(games)
    if pin == PIN:
        return json.loads(KEPT.read_text(encoding="utf-8"))
    with urllib.request.urlopen(url_for(pin), timeout=30) as r:
        return json.loads(r.read())

# Aether's own lockstep ports: Aether's discs, not switchboard's, so not in its manifest (match id -> title)
OWN_PORTS = {
    "A7EE8FB3": "KERIOTOSSE 4P",
    "C8B76425": "GUNGRIFFON II 2P",
    "F3F51529": "WARCRAFT II 2P",
    "2F940729": "THREE DIRTY DWARVES 3P",
}

FIELDS = (("seats", "seats"), ("min_players", "min_players"), ("per_saturn", "players_per_saturn"))


def playable(manifest: dict) -> dict[str, dict]:
    return {d["match_id"].upper(): d for d in manifest.get("discs", []) if d.get("method") in ("lockstep", "relay")}


def check(games: dict, manifest: dict) -> tuple[list[str], list[str]]:
    """(problems, notes): a missing match id or an unkept disagreement is a problem; an own port or a kept field a note."""
    sb = playable(manifest)
    problems, notes = [], []
    for g in games["games"]:
        mid = g["match_id"].upper()
        d = sb.get(mid)
        if d is None:
            if OWN_PORTS.get(mid) == g["title"]:
                notes.append("%s %s: Aether's own port, not in switchboard's manifest" % (mid, g["title"]))
            else:
                problems.append("%s %s: match id not in switchboard's manifest @ %s" % (mid, g["title"], pin_of(games)))
            continue
        for ours, theirs in FIELDS:
            if g[ours] != d[theirs]:
                line = "%s %s: %s %s here, %s in switchboard's manifest (%s)" % (mid, g["title"], ours, g[ours], d[theirs], d["disc"])
                (notes if ours in g.get("keep", []) else problems).append(line + (" - kept" if ours in g.get("keep", []) else ""))
    return problems, notes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("check", "fetch"))
    a = ap.parse_args(argv)
    if a.cmd == "fetch":
        with urllib.request.urlopen(URL, timeout=30) as r:
            body = r.read()
        json.loads(body)
        KEPT.write_bytes(body)
        print("wrote %s from %s" % (KEPT, URL))
    games = json.loads(GAMES.read_text(encoding="utf-8"))
    problems, notes = check(games, manifest_for(games))
    for n in notes:
        print("note: " + n)
    for p in problems:
        print("PROBLEM: " + p)
    print("%d problem(s) against switchboard @ %s" % (len(problems), pin_of(games)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
