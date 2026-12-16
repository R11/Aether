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
                        ":!online/service"],   # the service's opt-in "aether" source still reads the old pin on main
                       capture_output=True, text=True, encoding="utf-8")
    assert r.stdout == "", "still reads the vendored switchboard or its pin:\n" + r.stdout


def test_the_card_managers_games_list_is_onlines():
    csproj = (ROOT / "manager" / "VibeMenuCardManager.Core" / "VibeMenuCardManager.Core.csproj").read_text(encoding="utf-8")
    assert r'..\..\online\games.json' in csproj
    assert r'..\..\online\helper\sbhelper.py' in csproj


def test_no_client_fetches_from_r11s_repository():
    """The feed, its patches and the helper come from Aether through the channel (online/channel.json on main). Rudger's
    repository is named only as the archive (credits, online/README.md) and where the lab's pins and the service's
    opt-in r11 source point."""
    r = subprocess.run(["git", "-C", str(ROOT), "grep", "-n", "-I", "-E", r"(github\.com|githubusercontent\.com)/R11/switchboard",
                        "--", ".", ":!tools/tests/test_switchboard_merged.py", ":!CREDITS.md", ":!online/README.md",
                        ":!online/helper/lab/sbtest.sh", ":!online/helper/tests/test_sbtest.py",   # pinned to his commits
                        ":!online/service/test_service.py"],                                         # the opt-in sources
                       capture_output=True, text=True, encoding="utf-8")
    assert r.stdout == "", "fetches from R11/switchboard:\n" + r.stdout


def test_the_channel_file_names_the_spec_layout():
    import json
    c = json.loads((ROOT / "online" / "channel.json").read_text(encoding="utf-8"))
    assert c == {"format": 1, "branch": "AO", "feed": "online/aether/games.json", "patches": "online/aether/patches/",
                 "helper": "online/helper/sbhelper.py", "games": "online/games.json"}
    for k in ("feed", "helper", "games"):
        assert (ROOT / c[k]).is_file(), k
    assert (ROOT / c["patches"]).is_dir()


def test_rudger_not_r11_where_people_look():
    """Rudger is credited by name: no "R11" in the README or CREDITS (his repository's address aside), in the Card
    Manager's text, the menu's About rows or what the helper service and the installers print."""
    import re
    for doc in ("README.md", "CREDITS.md"):
        text = re.sub(r"R11/switchboard", "", (ROOT / doc).read_text(encoding="utf-8"))
        assert not re.search(r"\bR11\b", text), doc
    strings = re.compile(r'"(?:[^"\\]|\\.)*"')

    def literals(path):
        """The string literals of a C or C# file, line by line, comments (two spaces, then //) cut off first."""
        for line in path.read_text(encoding="utf-8").splitlines():
            yield from strings.findall(line.split("  //")[0].split("  /*")[0])
    for d in ("manager/VibeMenuCardManager.UI", "manager/VibeMenuCardManager.Core", "manager/VibeMenuCardManager.Cli"):
        for p in (ROOT / d).rglob("*.cs"):
            if "obj" in p.parts or "bin" in p.parts:
                continue
            for s in literals(p):
                assert not re.search(r"\bR11\b", s.replace("R11/switchboard", "")), "%s: %s" % (p.name, s)
    for s in literals(ROOT / "menu" / "pop" / "pabout.c"):
        assert "R11" not in s, s
    for p in sorted((ROOT / "online" / "sb").rglob("*.c")):            # what a Lite disc shows
        if "tests" in p.parts:
            continue
        for s in literals(p):
            assert not re.search(r"\bR11\b", s), "%s: %s" % (p.name, s)
    for p in ("online/service/aether_service.py", "online/dreampi/install.sh", "online/service/install.sh",
              "online/service/install.ps1"):
        for line in (ROOT / p).read_text(encoding="utf-8").splitlines():
            if re.search(r"\b(log\.\w+|say|print|Write-Host|echo)\b", line):
                assert not re.search(r"\bR11'?s?\b", line.replace("R11_", "")), "%s: %s" % (p, line.strip())
