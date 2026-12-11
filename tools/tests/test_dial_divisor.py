"""Each console dials at its own UART divisor (menu/src/ondte.h); switchboard's discs re-attach at ONLINE.INI's dte=."""
import re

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
