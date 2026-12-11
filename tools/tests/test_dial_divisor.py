"""Each console dials at its own UART divisor (menu/src/ondte.h); switchboard's discs re-attach at ONLINE.INI's dte=."""
import re
import shutil
import subprocess
import sys

import pytest

from omsat import sbvendor as V


def body(path, head):
    return re.search(re.escape(head) + r"\n\{(.*?)\n\}", (V.ROOT / path).read_text(encoding="utf-8"), re.S).group(1)


def test_no_fixed_divisor_left_in_our_client():
    for p in ("online/sbc.h", "menu/app/onnet.c", "menu/app/onglue.c"):
        assert "SB_UART_DIVISOR" not in (V.ROOT / p).read_text(encoding="utf-8"), p


def test_io_init_takes_the_decided_divisor():
    assert "c.advanced.fixed_baud_divisor = div;" in body("menu/app/onnet.c", "static int io_init(uint8_t div)")


def test_dte_is_written_before_the_dial_at_its_divisor():
    b = body("menu/app/onnet.c", "int om_nh_dial_begin(void)")
    assert b.index("ini_save(") < b.index("saturn_io_session_begin(")
    assert "saturn_io_session_begin(s_div);" in b      # 0 is saturn-io's retail 8, whatever was decided


def test_aether_and_the_discs_share_the_default():
    sb = (V.ROOT / "online/switchboard/sbdte.h").read_text(encoding="utf-8")
    ae = (V.ROOT / "menu/src/ondte.h").read_text(encoding="utf-8")
    assert re.search(r"#define SB_DTE_DEFAULT (\d+)", sb).group(1) == re.search(r"#define OM_DTE_SLOW (\d+)u", ae).group(1) == "8"
    assert re.search(r"#define SB_DTE_FAST\s+(\d+)", sb).group(1) == re.search(r"#define OM_DTE_FAST (\d+)u", ae).group(1) == "4"


@pytest.fixture(scope="module")
def cdte(tmp_path_factory):
    cc = shutil.which("cc")
    if not cc:
        pytest.skip("no host cc")
    exe = tmp_path_factory.mktemp("cdte") / "cdte"
    sb, menu = V.ROOT / "online/switchboard", V.ROOT / "menu"
    subprocess.check_call([cc, "-std=gnu99", "-Wall", "-Wextra", "-Werror", "-I", str(sb / "helper/tests/stub"),
                           "-I", str(sb), "-I", str(menu / "src"), "-I", str(menu / "app"), "-o", str(exe),
                           str(V.ROOT / "tools/tests/cdte_main.c"), str(sb / "sbdte.c"), str(menu / "src/onini.c"),
                           str(menu / "src/ondte.c")])
    return lambda *a: subprocess.run([str(exe), *map(str, a)], capture_output=True, text=True, check=True).stdout.strip()


def test_the_discs_read_the_ini_aether_writes(cdte):
    assert cdte("ini", 1, 0, 1, 4, 8) == "4 F"
    assert cdte("ini", 0, 1, 0, 8, 0) == "8 F"
    assert cdte("ini", 1, 1, 1, 0, 4) == "8 B"     # no dte= yet: the discs' default, never the setting


@pytest.fixture(scope="module")
def diag():
    sys.path.insert(0, str(V.ROOT / "online/switchboard/helper"))
    import sbhelper
    return lambda line: sbhelper.DteDiag().feed(line.replace("\\r", "\r").replace("\\n", "\n").encode())


def test_the_helper_logs_aethers_lines(cdte, diag):
    assert diag(cdte("dte", 4, "A", 0, 37)) == ["dte: div 4 (ATI0), dialled here, pre-dial 37 fields"]
    assert diag(cdte("dte", 8, "C", 2, 0)) == ["dte: div 8 (cached), try 2, pre-dial 0 fields"]
    assert diag(cdte("dte", 8, "M", 0, 120)) == ["dte: div 8 (manual), dialled here, pre-dial 120 fields"]
    assert diag(cdte("ati", "SEGA NetLink Adapter MP1.00")) == ["ati: 'SEGA NetLink Adapter MP1.00'"]
    assert cdte("ati", "-").startswith("SBATI  ")                       # no answer: two spaces
    assert diag(cdte("ati", "-")) == ["ati: ''"]
    assert diag(cdte("ati", "+++ATH}" + "x" * 60)) == ["ati: '???ATH?" + "x" * 33 + "'"]
