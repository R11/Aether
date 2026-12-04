"""Make an Aether Online disc from your own disc image, as the Card Manager's "Make Aether Online discs"
(Core/Online/OnlinePatcher.cs) does: for a games-list game with a patch, an image whose Track 01 has the patch's source
size and CRC32 is the source; the patch (the release's online/games/patches/, checked against the list: its own CRC32,
patch_crc32, source and target) is applied, the result's CRC32 checked, and the disc written to the card's
AetherOnlineGames/<folder>/ split as Redump's: the patched Track 01 under the patch's file name, every other track its own
file (a split one copied, a merged one's cut out), and <folder>.cue naming them. Your files are only read; a folder
already on the card is refused, and a failure removes what this made. ONLINE.IDX is written again after.

    python -m omsat make-online IMAGE [IMAGE ...] --card CARD     (or --out DIR: the disc folders there)
    python -m omsat make-online --list                             the games and the retail disc each needs

IMAGE: a .cue (split or merged), .ccd or TOSEC .iso of your own legally obtained retail disc; a folder is searched."""
from __future__ import annotations

import json
import zlib
from pathlib import Path

from . import mkpatches
from .sourceimage import SourceImage, open_image

ROOT = Path(__file__).resolve().parents[2]
GAMES = ROOT / "online" / "games" / "aether_online_games.json"
FOLDER = "AetherOnlineGames"


class MakeError(Exception):
    pass


def load_games(path: Path = GAMES) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["games"]


def _hex(s) -> int:
    return int(s, 16) if isinstance(s, str) else int(s)


def patch_of(game: dict, patch: dict, games_json: Path = GAMES) -> bytes:
    """The patch file beside the list (patches/x.bps), verified against the list's entry (OnlinePatcher.Verify)."""
    url = patch["url"]
    if not url.startswith("patches/") or ".." in url or "/" in url[len("patches/"):]:
        raise MakeError(f"{url}: not a patch beside the games list")
    p = Path(games_json).parent / url
    if not p.is_file():
        raise MakeError(f"{p} is missing: use a release's tools/ (it carries online/games/patches)")
    bps = p.read_bytes()
    try:
        h = mkpatches.header(bps)
    except mkpatches.PatchError as e:
        raise MakeError(f"{p.name}: {e}")
    if h["patch_crc"] != _hex(patch["patch_crc32"]):
        raise MakeError(f"{p.name}: its CRC32 is {h['patch_crc']:08X}, the games list says {patch['patch_crc32']}")
    if (h["source_crc"], h["source_size"], h["target_crc"], h["target_size"]) != (
            _hex(patch["source"]["crc32"]), patch["source"]["size"], _hex(patch["target"]["crc32"]), patch["target"]["size"]):
        raise MakeError(f"{p.name} is not the patch the games list describes")
    return bps


def images_in(paths) -> list[Path]:
    out = []
    for p in map(Path, paths):
        if p.is_dir():
            named = set()
            found = sorted(f for f in p.rglob("*") if f.suffix.lower() in (".cue", ".ccd"))
            for f in found:
                img = open_image(f)
                if img:
                    named |= {t.file.resolve() for t in img.tracks}
            out += found
            out += sorted(f for f in p.rglob("*") if f.suffix.lower() == ".iso" and f.resolve() not in named)
        else:
            out.append(p)
    return out


def match(games: list[dict], image: Path):
    """(game, patch, SourceImage) for the patch this image is the source of, else (None, None, reason)."""
    img = open_image(image)
    if img is None:
        return None, None, f"{image.name} does not read as a Saturn disc image (.cue, .ccd or .iso, every file beside it)"
    size, crc = img.track1.raw_length, None
    for g in games:
        for p in g.get("patches", []):
            if p["source"]["size"] != size:
                continue
            crc = img.track1_crc() if crc is None else crc
            if crc == _hex(p["source"]["crc32"]):
                return g, p, img
    if crc is None:
        return None, None, f"{image.name}: no games-list patch is for a Track 01 of {size:,} bytes"
    return None, None, f"{image.name}: Track 01 CRC32 {crc:08X} is not a clean retail dump any patch is for"


def track_names(game: dict, patch: dict, img: SourceImage) -> dict[int, str]:
    names: dict[int, str] = {}
    for t in img.tracks[1:]:
        if not t.whole_file and t.file_type.upper() != "BINARY":
            raise MakeError(f"{t.file.name} ({t.file_type}) holds several tracks: convert the image to .cue/.bin first")
        name = t.file.name if t.whole_file else f"{game['folder']} (Track {t.no:02d}).bin"
        if name.lower() == patch["file"].lower() or name in names.values():
            raise MakeError(f"the image has two tracks called {name}")
        names[t.no] = name
    return names


def make(game: dict, patch: dict, img: SourceImage, parent: Path, games_json: Path = GAMES) -> Path:
    """Writes <parent>/<game folder>/ (never over an existing one) and returns its .cue."""
    folder = Path(parent) / game["folder"]
    if folder.exists():
        raise MakeError(f"{folder} is already there: nothing was written")
    bps = patch_of(game, patch, games_json)
    names = track_names(game, patch, img)
    src = img.read_track1()
    if len(src) != patch["source"]["size"] or zlib.crc32(src) & 0xFFFFFFFF != _hex(patch["source"]["crc32"]):
        raise MakeError(f"{img.path.name} changed since it was found")
    try:
        target = mkpatches.apply(src, bps)
    except mkpatches.PatchError as e:
        raise MakeError(str(e))
    del src
    written: list[Path] = []
    try:
        folder.mkdir(parents=True)
        written.append(folder)
        t1 = folder / patch["file"]
        written.append(t1)
        t1.write_bytes(target)
        for t in img.tracks[1:]:
            dst = folder / names[t.no]
            written.append(dst)
            with open(t.file, "rb") as s, open(dst, "xb") as d:
                s.seek(t.offset)
                left = t.length
                while left:
                    b = s.read(min(1 << 20, left))
                    if not b:
                        raise MakeError(f"{t.file.name} is shorter than its cue says")
                    d.write(b)
                    left -= len(b)
        cue = folder / (game["folder"] + ".cue")
        written.append(cue)
        cue.write_bytes(img.made_cue(patch["file"], names).encode("latin-1"))
        return cue
    except BaseException:
        for p in reversed(written):
            try:
                if p.is_file():
                    p.unlink()
                elif p.is_dir() and not any(p.iterdir()):
                    p.rmdir()
            except OSError:
                pass
        raise


def run(images, card: Path | None, out: Path | None, games_json: Path = GAMES, log=print) -> int:
    games = load_games(games_json)
    parent = Path(card) / FOLDER if card else Path(out)
    made = bad = 0
    for image in images_in(images):
        game, patch, img = match(games, image)
        if game is None:
            log(f"skipped: {img}")
            bad += 1
            continue
        try:
            cue = make(game, patch, img, parent, games_json)
        except MakeError as e:
            log(f"{game['name']}: {e}")
            bad += 1
            continue
        log(f"made: {game['name']} -> {cue}")
        made += 1
    if card and made:
        from . import online_idx
        online_idx.main([str(card)])
    log(f"{made} disc(s) made, {bad} image(s) not used")
    return 0 if made else 1


def listing(games_json: Path = GAMES) -> list[str]:
    out = []
    for g in load_games(games_json):
        if not g.get("patches"):
            continue
        b = (g.get("base") or [{}])[0]
        need = b.get("redump") or f"{b.get('product', '')} {b.get('region', '')}".strip()
        t1 = b.get("track01", {})
        out.append(f"{g['name']}: {need} (Track 01 {t1.get('size', 0):,} B, CRC32 {t1.get('crc32', '?')})")
    return out
