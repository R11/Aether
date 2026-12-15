"""The switchboard lives in Aether's online/ (Rudger's, imported with its history): no vendored copy, no pin, and every
build, tool and test reads it there."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_no_vendored_copy_or_pin_is_left():
    assert not (ROOT / "online" / "switchboard").exists()
    assert not (ROOT / "online" / "switchboard.json").exists()
    assert not (ROOT / "tools" / "omsat" / "sbvendor.py").exists()


def test_nothing_reads_the_vendored_copy_or_its_pin():
    r = subprocess.run(["git", "-C", str(ROOT), "grep", "-n", "-I", "-E",
                        r"online[/\\]switchboard([/\\.\"' ]|$)|\.\./switchboard/|switchboard\.json|sbvendor",
                        "--", ".", ":!tools/tests/test_switchboard_merged.py",
                        ":!online/service"],   # the service's opt-in "aether" source reads main's pin until the channel file
                       capture_output=True, text=True, encoding="utf-8")
    assert r.stdout == "", "still reads the vendored switchboard or its pin:\n" + r.stdout


def test_the_card_managers_games_list_is_onlines():
    csproj = (ROOT / "manager" / "VibeMenuCardManager.Core" / "VibeMenuCardManager.Core.csproj").read_text(encoding="utf-8")
    assert r'..\..\online\games.json' in csproj
    assert r'..\..\online\helper\sbhelper.py' in csproj
