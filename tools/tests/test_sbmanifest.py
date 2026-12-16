import json
import re

from omsat import sbmanifest as S


def test_check_wants_every_offered_game_lockstep_in_the_manifest_with_its_seats():
    m = {"schema": 2, "discs": [{"disc": "SBWH4", "match_id": "5AD43FB7", "method": "lockstep", "seats": 4, "min_players": 2, "players_per_saturn": 1},
                                {"disc": "SBLB", "match_id": "EFE3800B", "method": "relay", "seats": 2, "min_players": 2, "players_per_saturn": 1}]}
    ok = {"disc": "SBWH4", "match_id": "5ad43fb7", "seats": 4, "min_players": 2, "players_per_saturn": 1}
    assert S.check([ok], m) == []
    got = S.check([dict(ok, seats=3), {"disc": "SBLB", "match_id": "EFE3800B", "seats": 2, "min_players": 2, "players_per_saturn": 1},
                   {"disc": "SBX", "match_id": "00000001"}], m)
    assert len(got) == 3 and "seats 3" in got[0] and "relay" in got[1] and "not in" in got[2]


def test_there_is_no_pin_in_the_card_manager():
    cs = (S.ROOT / "manager" / "VibeMenuCardManager.Core" / "Online" / "SwitchboardManifest.cs").read_text(encoding="utf-8")
    assert not re.search(r'Commit = "', cs)


def test_the_games_list_is_onlines_and_built_from_names_its_switchboard_commit():
    assert S.KEPT == S.ROOT / "online" / "games.json"
    assert S.BUILT == json.loads(S.KEPT.read_text(encoding="utf-8"))["switchboard"]["commit"]
    assert S.built_from({"switchboard": {"commit": "008fe16"}}) == "008fe16"
    for bad in ({}, {"switchboard": {}}, {"switchboard": {"commit": "not hex"}}, {"switchboard": "008fe16"}):
        assert S.built_from(bad) is None


def test_schema_1_and_2_are_read_and_another_is_refused(monkeypatch):
    assert S.taken({"schema": 1, "discs": []}) == {"schema": 1, "discs": []}
    assert S.taken({"schema": 2, "discs": []}) == {"schema": 2, "discs": []}
    for bad in ({"schema": 3, "discs": []}, {"discs": []}, {"schema": "2", "discs": []}, {"schema": True}, []):
        try:
            S.taken(bad)
        except S.SchemaError:
            continue
        raise AssertionError(bad)


def test_at_pin_is_games_jsons_one_track01_md5():
    d = {"track01_md5": "4ba5756164abb5ec76b5134e475f79e9"}
    assert S.at_pin(d, "4ba5756164abb5ec76b5134e475f79e9") and S.at_pin(d, "4BA5756164ABB5EC76B5134E475F79E9")
    assert not S.at_pin(d, "0" * 32) and not S.at_pin(d, None) and not S.at_pin(d, "")
    assert not S.at_pin({"track01_md5": None}, "4ba5756164abb5ec76b5134e475f79e9") and not S.at_pin({}, "0" * 32)


def test_the_pinned_games_json_has_one_build_of_every_disc():
    discs = S.taken(json.loads(S.KEPT.read_text(encoding="utf-8")))["discs"]
    assert all(re.fullmatch(r"[0-9a-f]{32}", d["track01_md5"]) for d in discs if d.get("match_id"))
    assert not any("track01_md5_aether" in d for d in discs)
