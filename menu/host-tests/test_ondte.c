/* menu/host-tests/test_ondte.c -- the divisor Aether dials at, and the SBDTE / SBATI lines (ondte.c). BSD-3-Clause. */
#include "th.h"
#include "ondte.h"

static void rule(void)
{
    char s = 0;
    CHECK_INT(om_dte_decide(0, "SEGA NetLink Adapter MP1.00", &s), 4); CHECK_INT(s, 'A');
    CHECK_INT(om_dte_decide(0, "  SEGA NetLink Adapter MP1.00 ", &s), 4); CHECK_INT(s, 'A');
    CHECK_INT(om_dte_decide(0, "", &s), 8); CHECK_INT(s, 'D');               /* no answer */
    CHECK_INT(om_dte_decide(0, "RC144ACL", &s), 8); CHECK_INT(s, 'D');       /* another modem */
    CHECK_INT(om_dte_decide(0, "NetLink", &s), 8);                           /* the list's exact entries only */
    CHECK_INT(om_dte_decide(0, "SEGA NetLink Adapter MP1.01", &s), 8);
    CHECK_INT(om_dte_decide(0, "SEGA NetLink Adapter MP1.00 EXTRA", &s), 8);
    CHECK_INT(om_dte_decide(8, "SEGA NetLink Adapter MP1.00", &s), 8); CHECK_INT(s, 'M');   /* the setting wins */
    CHECK_INT(om_dte_decide(4, "", &s), 4); CHECK_INT(s, 'M');
    CHECK_INT(om_dte_other(4), 8); CHECK_INT(om_dte_other(8), 4);
}

static void ati_keep(void)
{
    char a[OM_ATI_MAX + 1u];
    om_dte_ati_keep(a, "  SEGA NetLink Adapter MP1.00  ");
    CHECK_STR(a, "SEGA NetLink Adapter MP1.00");
    om_dte_ati_keep(a, "+++ATH}\x01\x7F\xC3");
    CHECK_STR(a, "???ATH????");
    om_dte_ati_keep(a, "0123456789012345678901234567890123456789ABC");
    CHECK_INT(strlen(a), OM_ATI_MAX);
}

static unsigned sum(const char *t, int n)
{
    unsigned s = 0;
    int i;
    for (i = 0; i < n; i++) s += (uint8_t)t[i];
    return s & 0xFFu;
}

static void lines(void)
{
    char t[OM_DTE_LINE_MAX], hx[3];
    int n = om_dte_line(t, 4, 'A', 0, 37);
    CHECK_INT(n, 19);
    CHECK_INT(memcmp(t, "SBDTE 4 A 0 37 ", 15), 0);
    snprintf(hx, sizeof hx, "%02X", sum(t, 14));
    CHECK_INT(memcmp(t + 15, hx, 2), 0);
    CHECK_INT(memcmp(t + 17, "\r\n", 2), 0);
    n = om_dte_line(t, 8, 'C', 2, 65535);
    CHECK_INT(memcmp(t, "SBDTE 8 C 2 65535 ", 18), 0);
    n = om_dte_ati_line(t, "");
    CHECK_INT(n, 11);
    CHECK_INT(memcmp(t, "SBATI  ", 7), 0);                           /* no answer: two spaces */
    snprintf(hx, sizeof hx, "%02X", sum(t, 6));
    CHECK_INT(memcmp(t + 7, hx, 2), 0);
    n = om_dte_ati_line(t, "0123456789012345678901234567890123456789");
    CHECK(n <= (int)OM_DTE_LINE_MAX);
}

int main(void)
{
    rule();
    ati_keep();
    lines();
    return th_done("test_ondte");
}
