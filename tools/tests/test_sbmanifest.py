"""omsat.sbmanifest: every Aether Online entry's match id is in switchboard's pinned games.json (or is one of
Aether's own ports), the kept copy is the pinned commit's file, and the pin is the Card Manager's."""
import json
import re
import urllib.error
import urllib.request

import pytest

from omsat import sbmanifest as S


def test_every_aether_entry_is_in_the_pinned_manifest_or_an_own_port():
    games = json.loads(S.GAMES.read_text(encoding="utf-8"))
    problems, notes = S.check(games, json.loads(S.KEPT.read_text(encoding="utf-8")))
    assert problems == []
    assert sum("own port" in n for n in notes) == len(S.OWN_PORTS)
    assert any("SATURN BOMBERMAN: per_saturn 2 here, 1" in n and n.endswith("kept") for n in notes)


def test_a_missing_id_or_an_unkept_disagreement_is_flagged():
    manifest = {"discs": [{"disc": "SBX", "match_id": "00000001", "method": "lockstep", "seats": 4, "min_players": 2,
                           "players_per_saturn": 1}]}
    games = {"games": [{"match_id": "00000001", "title": "X", "seats": 2, "min_players": 2, "per_saturn": 1},
                       {"match_id": "00000002", "title": "NEW", "seats": 2, "min_players": 2, "per_saturn": 1}]}
    problems, _ = S.check(games, manifest)
    assert len(problems) == 2
    assert "seats 2 here, 4" in problems[0]
    assert "00000002 NEW: match id not in" in problems[1]


def test_the_lists_pin_is_a_commit_and_the_manifest_follows_it(monkeypatch):
    games = json.loads(S.GAMES.read_text(encoding="utf-8"))
    assert re.match(r"^[0-9a-f]{7,40}$", games["switchboard"])
    assert S.pin_of({"games": []}) == S.PIN
    assert S.manifest_for({"switchboard": S.PIN}) == json.loads(S.KEPT.read_text(encoding="utf-8"))
    asked = []

    class Body:
        def __init__(self, url): asked.append(url)
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"schema":1,"discs":[]}'

    monkeypatch.setattr(S.urllib.request, "urlopen", lambda url, timeout=0: Body(url))
    assert S.manifest_for({"switchboard": "abcdef1"}) == {"schema": 1, "discs": []}
    assert asked == ["https://raw.githubusercontent.com/R11/switchboard/abcdef1/games.json"]


def test_the_pin_is_the_card_managers():
    cs = (S.ROOT / "manager" / "VibeMenuCardManager.Core" / "Online" / "SwitchboardManifest.cs").read_text(encoding="utf-8")
    assert re.search(r'Commit = "([0-9a-f]+)"', cs).group(1) == S.PIN


def test_the_kept_copy_is_the_pinned_commits_file():
    try:
        with urllib.request.urlopen(S.URL, timeout=15) as r:
            body = r.read()
    except (urllib.error.URLError, OSError) as e:
        pytest.skip("offline: %s" % e)
    assert body == S.KEPT.read_bytes()
