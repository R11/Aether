"""The console's Room term says the helper's room size (sbhelper ROOM_MEMBERS)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_the_room_term_is_the_helpers_room_size():
    members = int(re.search(r"^ROOM_MEMBERS = (\d+)", (ROOT / "online/helper/sbhelper.py").read_text(encoding="utf-8"), re.M).group(1))
    terms = (ROOT / "menu/src/onterms.txt").read_text(encoding="utf-8")
    assert "Room\tUp to %d people." % members in terms
