"""omsat.tieout: the release docs tie out with the feed, the helper's seats, the version and the images; each check
fires on its own mistake."""
from pathlib import Path

from omsat import aetherfeed, tieout

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
CREDITS = (ROOT / "CREDITS.md").read_text(encoding="utf-8")
IMAGES = {p.name for p in (ROOT / "docs" / "images").iterdir() if p.is_file()}
# the feed's offered games (online/aether/games.json)
FEED = aetherfeed.offered(aetherfeed.load(ROOT / "online" / "aether" / "games.json"))
NOTES = " ".join(g["title"].split(" ")[0].title() for g in FEED)
HELPER = tieout._helper()


def run(readme=README, feed=FEED, notes=NOTES, seats=None, images=IMAGES,
        cm="Make Aether Online discs Aether Online Lite: make a disc for another drive or burning Check for updates in a folder One .bin file Set up Aether Online Add games Gather from my folders View recent log Update helper Send feedback Save changes",
        menu="Go online at start", final=False):
    return tieout.check(readme, CREDITS, notes, feed, seats or HELPER.game_seats, HELPER.K_LOCKSTEP, "0.3", images, cm, menu, final)


def test_the_docs_as_they_are_tie_out():
    assert run() == []


def test_each_check_fires():
    assert any("players" in p for p in run(readme=README.replace("2 to 10 (1 on each Saturn)", "2 to 10 (2 on each Saturn)")))
    bomb = next(i for i, g in enumerate(FEED) if g["disc"] == "SBBOMB")
    unplayed = dict(FEED[bomb]); unplayed.pop("played")
    assert any("played" in p for p in run(feed=FEED[:bomb] + [unplayed] + FEED[bomb + 1:]))
    assert any("Lite" in p for p in run(feed=FEED[:bomb] + [dict(FEED[bomb], lite=False)] + FEED[bomb + 1:]))
    wh = next(i for i, g in enumerate(FEED) if g["disc"] == "SBWC2")
    assert any("played" in p for p in run(feed=FEED[:wh] + [dict(FEED[wh], played="2026-12-14")] + FEED[wh + 1:]))
    assert any("written for" in p for p in run(feed=FEED + [dict(FEED[2], disc="SBVON", title="VIRTUAL ON", match_id="EFE3800B")]))
    assert any("helper's" in p for p in run(seats=lambda t, i=0: (8, HELPER.K_LOCKSTEP) if "BOMBERMAN" in t else HELPER.game_seats(t, i)))
    assert any("VibeMenu" in p for p in run(readme=README + "\nVibeMenu\n"))
    assert any("0.2" in p for p in run(readme=README + "\nAether 0.2\n"))
    assert any("not shown" in p for p in run(images=IMAGES | {"stale.webp"}))
    assert any("not there" in p for p in run(images=IMAGES - {"online-room.webp"}))
    assert any("Go online at start" in p for p in run(readme=README + "\nGo online at start\n", menu=""))
    assert any("Update helper" in p for p in run(readme=README + "\nUpdate helper\n", cm="Make Aether Online discs"))
    assert any("placeholders" in p for p in run(notes=NOTES + " {{COMMIT}}", final=True))
    assert run(notes=NOTES + " {{COMMIT}}") == []                   # a draft keeps them


def test_the_helpers_seats_match_the_feeds_three_games():
    for g in FEED:
        assert HELPER.game_seats(g["title"], int(g["match_id"], 16))[:2] == (g["seats"], HELPER.K_LOCKSTEP), g["title"]


def test_the_helpers_seats_are_read_by_match_id():
    """switchboard 022907f keys Die Hard and Winter Heat by match id only (ROOM_ID_ONLY): by title they read as relay."""
    by_title = lambda t, i=0: HELPER.game_seats(t)
    assert any("DIE HARD ARCADE" in p for p in run(seats=by_title))
    assert not any("seats" in p for p in run())
