"""ONLINE.MAN (omsat.onlineman): the card's switchboard discs for R11's lab mode, /aether/ONLINE.MAN on an Aether card,
/ONLINE.MAN at the root of a card without /aether. contract/fixtures/online_man.json holds this and the Card Manager's
OnlineManifest.cs (CliParityTests) to the same bytes."""
import base64
import hashlib
import json
import zlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from omsat import onlineman, online_idx
from test_online_idx import make_disc

FIX = Path(__file__).resolve().parents[2] / "contract" / "fixtures" / "online_man.json"
NOW = datetime(2026, 12, 4, 17, 23, 32, tzinfo=timezone.utc)


def md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def t1(folder: Path, stem: str) -> Path:
    return folder / (stem + " (Track 01).bin")


def aether_card(tmp_path: Path) -> Path:
    card = tmp_path / "card"
    (card / "aether").mkdir(parents=True)
    return card


def games(*discs) -> dict:
    return {"schema": 2, "discs": [dict(zip(("disc", "match_id", "track01_md5", "track01_md5_aether"), d)) for d in discs]}


def parsed(card: Path, g: dict, **kw) -> dict:
    return json.loads(onlineman.build(card, NOW, g, aether="0.3-abc1234", commit="6218c4e", **kw))


def test_the_fixture_card_gives_the_same_bytes_as_the_card_manager(tmp_path):
    f = json.loads(FIX.read_text(encoding="utf-8"))
    now = datetime.strptime(f["written"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    for k, c in enumerate(f["cases"]):
        card = tmp_path / str(k)
        for rel, v in c["files"].items():
            p = card.joinpath(*rel.split("/"))
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(v["text"].encode("ascii") if "text" in v else zlib.decompress(base64.b64decode(v["zlib_b64"])))
        (card / "aether").mkdir(exist_ok=True)
        if c["expect"] is None:
            with pytest.raises(onlineman.ManifestError):
                onlineman.build(card, now, c["games_json"], commit=f["commit"])
        else:
            assert onlineman.build(card, now, c["games_json"], commit=f["commit"]).decode("ascii") == c["expect"], c["name"]


def test_fields_sorting_and_the_md5_of_the_file_on_the_card(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "Saturn Bomberman", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "Link Test", "SBLINK", 0x4C4E4B54, "LINK TEST")
    make_disc(on / "Guardian Heroes", "GH", 0xE7558C56, "GUARDIAN HEROES")
    g = games(("SBLINK", "4c4e4b54", md5(t1(on / "Link Test", "SBLINK")), None),
              ("SBBOMB", "885D2558", md5(t1(on / "Saturn Bomberman", "SBBOMB")), None),
              ("SBGH", "E7558C56", "f" * 32, None))      # games.json's md5 is not the card's: the card's is written
    m = parsed(card, g)
    assert list(m) == ["format", "front", "aether_build", "switchboard_commit", "games_json_schema", "written", "discs"]
    assert (m["format"], m["front"], m["aether_build"], m["switchboard_commit"], m["games_json_schema"], m["written"]) == \
        (1, "switchboard", "0.3-abc1234", "6218c4e", 2, "2026-12-04T17:23:32Z")
    assert [d["disc"] for d in m["discs"]] == ["SBBOMB", "SBGH", "SBLINK"]
    gh = m["discs"][1]
    assert gh == {"disc": "SBGH", "match_id": "E7558C56", "cue": "/AetherOnlineGames/Guardian Heroes/GH.cue",
                  "track01": "/AetherOnlineGames/Guardian Heroes/GH (Track 01).bin",
                  "track01_md5": md5(t1(on / "Guardian Heroes", "GH"))}
    # compact, ASCII, no newline
    raw = onlineman.build(card, NOW, g, aether="x", commit="y")
    assert raw == json.dumps(json.loads(raw), separators=(",", ":")).encode("ascii")
    assert not raw.endswith(b"\n")
    # md5 read at write time: change the file, the manifest follows
    with open(t1(on / "Guardian Heroes", "GH"), "ab") as fh:
        fh.write(b"\0")
    assert parsed(card, g)["discs"][1]["track01_md5"] == md5(t1(on / "Guardian Heroes", "GH"))


def test_the_front_every_known_disc_agrees_on(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "A", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "B", "SBLINK", 0x4C4E4B54, "LINK TEST")
    a, b = md5(t1(on / "A", "SBBOMB")), md5(t1(on / "B", "SBLINK"))
    assert parsed(card, games(("SBBOMB", "885D2558", "0" * 32, a), ("SBLINK", "4C4E4B54", "1" * 32, b)))["front"] == "aether"
    assert parsed(card, games(("SBBOMB", "885D2558", a, None), ("SBLINK", "4C4E4B54", b, None)))["front"] == "switchboard"
    # one unknown Track 01 does not vote
    assert parsed(card, games(("SBBOMB", "885D2558", "0" * 32, None), ("SBLINK", "4C4E4B54", "1" * 32, b)))["front"] == "aether"
    with pytest.raises(onlineman.ManifestError, match="different fronts"):
        parsed(card, games(("SBBOMB", "885D2558", a, None), ("SBLINK", "4C4E4B54", "1" * 32, b)))
    with pytest.raises(onlineman.ManifestError, match="no disc's Track 01"):
        parsed(card, games(("SBBOMB", "885D2558", "0" * 32, None), ("SBLINK", "4C4E4B54", "1" * 32, None)))


def test_a_disc_not_at_the_pin_and_sblobby_are_left_out(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "A", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "Mine", "MINE", 0x12345678, "MY OWN PORT")
    notes = []
    m = json.loads(onlineman.build(card, NOW, games(("SBBOMB", "885D2558", md5(t1(on / "A", "SBBOMB")), None),
                                                     ("SBLOBBY", None, "2" * 32, None)), aether="v", commit="c", log=notes.append))
    assert [d["disc"] for d in m["discs"]] == ["SBBOMB"]
    assert any("12345678" in n for n in notes)


def test_over_4096_bytes_is_refused_and_an_old_file_removed(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    entries = []
    for k in range(20):
        mid = 0x10000000 + k
        name = "A Rather Long Online Game Folder Name %02d" % k
        make_disc(on / name, "D%02d" % k, mid, "GAME %d" % k)
        entries.append(("SBD%02d" % k, "%08X" % mid, md5(t1(on / name, "D%02d" % k)), None))
    out = card / "aether" / "ONLINE.MAN"
    out.write_bytes(b"{}")
    with pytest.raises(onlineman.ManifestError, match="over the 4096"):
        onlineman.write(card, NOW, games(*entries))
    assert not out.exists()
    # under the limit it is written whole
    assert len(onlineman.write(card, NOW, games(*entries[:5]))) <= onlineman.MAX
    assert json.loads(out.read_bytes())["format"] == 1


def test_a_non_ascii_path_is_refused(tmp_path):
    card = aether_card(tmp_path)
    on = card / "AetherOnlineGames"
    make_disc(on / "Bomberman é", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    with pytest.raises(onlineman.ManifestError, match="ASCII"):
        parsed(card, games(("SBBOMB", "885D2558", md5(t1(on / "Bomberman é", "SBBOMB")), None)))


def test_the_root_fallback_on_a_card_without_aether(tmp_path):
    card = tmp_path / "sbcard"
    on = card / "online"
    make_disc(on / "SBBOMB", "SBBOMB", 0x885D2558, "SATURN BOMBERMAN")
    make_disc(on / "SBLINK", "SBLINK", 0x4C4E4B54, "LINK TEST")
    g = games(("SBBOMB", "885D2558", md5(t1(on / "SBBOMB", "SBBOMB")), None), ("SBLINK", "4C4E4B54", md5(t1(on / "SBLINK", "SBLINK")), None))
    assert onlineman.path_of(card) == card / "ONLINE.MAN"
    onlineman.write(card, NOW, g)
    m = json.loads((card / "ONLINE.MAN").read_bytes())
    assert [d["cue"] for d in m["discs"]] == ["/online/SBBOMB/SBBOMB.cue", "/online/SBLINK/SBLINK.cue"]
    assert not (card / "aether").exists()
    # an Aether card never writes the root one, and reads AetherOnlineGames, not /online
    (card / "aether").mkdir()
    assert onlineman.path_of(card) == card / "aether" / "ONLINE.MAN"
    assert onlineman.write(card, NOW, g) is None and not (card / "aether" / "ONLINE.MAN").exists()


def test_no_discs_removes_the_file(tmp_path):
    card = aether_card(tmp_path)
    (card / "aether" / "ONLINE.MAN").write_bytes(b"{}")
    assert onlineman.write(card, NOW, games()) is None
    assert not (card / "aether" / "ONLINE.MAN").exists()


def test_aether_build_comes_from_the_cards_autoboot_iso(tmp_path):
    iso = tmp_path / "autoboot.iso"
    iso.write_bytes(b"\0junk Aether 0.3 007dafb-dirty 2026-11-30\0")
    assert onlineman.build_of_iso(iso) == "0.3-007dafb"
    iso.write_bytes(b"\0Aether 0.3 dev\0")
    assert onlineman.build_of_iso(iso) == "0.3-dev"
    iso.write_bytes(b"\0nothing\0")
    assert onlineman.build_of_iso(iso) is None
    assert onlineman.aether_build(tmp_path).startswith("0.3-")       # no build string: this checkout's


def test_online_idx_writes_it_with_online_idx(tmp_path):
    """The shipped pin's games.json (schema 1): a disc whose Track 01 is not the pin's is refused, ONLINE.IDX written."""
    card = aether_card(tmp_path)
    make_disc(card / "AetherOnlineGames" / "SBLINK", "SBLINK", 0x4C4E4B54, "LINK TEST")
    assert online_idx.main([str(card)]) == 1
    assert (card / "aether" / "ONLINE.IDX").read_bytes().startswith(b"4C4E4B54 ")
    assert not (card / "aether" / "ONLINE.MAN").exists()


def test_a_full_switchboard_card_and_the_4096_limit(tmp_path, monkeypatch, capsys):
    """Every disc of the pinned games.json with a match id, laid out as switchboard makes them (/online/<DISC>/<DISC>.cue,
    Track 01 "<source cue stem> SWITCHBOARD (Track 01).bin": the DISC for a hooked disc, the image name for a relay
    one): its size is printed, and the writer refuses it exactly when it is over the limit."""
    pinned = json.loads(onlineman.sbmanifest.KEPT.read_text(encoding="utf-8"))
    card = tmp_path / "full"
    on = card / "online"
    for d in pinned["discs"]:
        if not d.get("match_id"):
            continue
        folder = on / d["disc"]
        make_disc(folder, d["disc"], int(d["match_id"], 16), d["disc"])
        stem = d["source"]["image"].split(",")[0] if d.get("method") == "relay" and d.get("source") else d["disc"]
        name = stem + " SWITCHBOARD (Track 01).bin"
        t1(folder, d["disc"]).rename(folder / name)
        (folder / (d["disc"] + ".cue")).write_bytes(b'FILE "%s" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n' % name.encode())
        d["track01_md5"] = md5(folder / name)
    monkeypatch.setattr(onlineman, "MAX", 1 << 20)
    size = len(onlineman.build(card, NOW, pinned))
    with capsys.disabled():
        print("\nfull switchboard card at %s: %d discs, ONLINE.MAN %d bytes (limit 4096)" % (
            onlineman.sbvendor.short(), sum(1 for d in pinned["discs"] if d.get("match_id")), size))
    monkeypatch.setattr(onlineman, "MAX", 4096)
    if size > 4096:
        with pytest.raises(onlineman.ManifestError, match="over the 4096"):
            onlineman.build(card, NOW, pinned)
    else:
        assert len(onlineman.build(card, NOW, pinned)) == size
