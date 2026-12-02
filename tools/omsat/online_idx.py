"""Write /aether/ONLINE.IDX on a card: the Aether Online discs in its AetherOnlineGames/ folder, for the menu's Create a room
list and for the helper's LOAD (menu/app/onnet.c games_load, load_check).

Each disc is one R11 switchboard disc made by mkonline.py, kept in a folder named after its game (for example
AetherOnlineGames/Saturn Bomberman (USA)/Saturn Bomberman (USA).cue); its match id and title are
read from the payload in XBAND/XBAND.BIN with the helper's own reader (online/sbhelper/sbhelper.py read_disc), so the
ids are the helper's. One line per disc:
    <match id, 8 hex> <seats> <min players> <per Saturn> <folder>\\t<title>\\n
<folder> is the disc's folder as LIBRARY.IDX writes paths (relative to the card root, '/' separated, ending '/').
Seats, minimum and players per Saturn come from RULES, by title (any title containing the key, as the helper's
ROOM_GAMES; R11's docs/games.md); a disc not listed there gets 2 / 2 / 1.

    python -m omsat.online_idx <card root> [--dry-run]
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_NAME = "ONLINE.IDX"
FOLDER = "AetherOnlineGames"   # the card's online discs (any case)
MAX_GAMES = 5           # onnet.c ON_GAMES
MAX_BYTES = 319         # onnet.c s_idx, less its terminator

# (seats, min players, players per Saturn) by title key (any title containing it), from R11's docs/games.md
RULES = {
    "BOMBERMAN": (10, 2, 2),      # Saturn Bomberman: 2-10 players, two pads a console
    "GUARDIAN HEROES": (6, 2, 1),
    "FIGHTERS MEGAMIX": (2, 2, 1),
    "DIE HARD": (2, 2, 1),
    "DEATH TANK": (7, 2, 1),
    "WINTER HEAT": (4, 2, 1),
    "KERIOTOSSE": (4, 2, 1),      # 4 consoles, one player each (the Aether port of the user's K10a; helper ROOM_GAMES)
}


def _reader():
    spec = importlib.util.spec_from_file_location("sbhelper", ROOT / "online" / "sbhelper" / "sbhelper.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.read_disc


def entries(card: Path) -> list[str]:
    read_disc = _reader()
    online = next((p for p in card.iterdir() if p.is_dir() and p.name.lower() == FOLDER.lower()), None)
    if online is None:
        return []
    lines = []
    for cue in sorted(online.rglob("*.cue")):
        got = read_disc(str(cue))
        if not got:
            continue
        match_id, title = got
        seats, mn, per = next((v for k, v in RULES.items() if k in title.upper()), (2, 2, 1))
        folder = cue.parent.relative_to(card).as_posix() + "/"
        lines.append(f"{match_id:08X} {seats} {mn} {per} {folder}\t{title}\n")
    return lines[:MAX_GAMES]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("card", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    text = "".join(entries(a.card))
    if len(text.encode("ascii")) > MAX_BYTES:
        print(f"{OUT_NAME} would be {len(text)} B; the menu reads {MAX_BYTES}", file=sys.stderr)
        return 1
    sys.stdout.write(text or "(no online discs)\n")
    if not a.dry_run:
        out = a.card / "aether" / OUT_NAME
        out.write_bytes(text.encode("ascii"))
        print(f"wrote {out} ({len(text)} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
