/* menu/host-tests/test_onini.c -- /aether/ONLINE.INI (onini.c) over the fake card. BSD-3-Clause. */
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#include "th.h"
#include "onini.h"

static void compose_layout(void)
{
    om_onini i;
    char b[OM_ONINI_MAX];
    om_onini_defaults(&i);
    i.at_start = 1; i.ret = 1; i.dte = 4; i.modem = 8;
    CHECK_INT(om_onini_compose(&i, b), 41);
    CHECK_INT(memcmp(b, "at_start=1\npop_all=1\nret=1\ndte=4\nmodem=8\n", 41), 0);
    CHECK_INT(b[9], '1'); CHECK_INT(b[19], '1'); CHECK_INT(b[25], '1');   /* where older builds read them */
    i.dte = 0;                                                       /* never dialled: no dte= line */
    CHECK_INT(om_onini_compose(&i, b), 35);
    CHECK_INT(memcmp(b, "at_start=1\npop_all=1\nret=1\nmodem=8\n", 35), 0);
}

static void parse_old_and_bad(void)
{
    om_onini i;
    om_onini_defaults(&i);
    CHECK_INT(i.pop_all, 1); CHECK_INT(i.dte, 0); CHECK_INT(i.modem, 0);
    om_onini_parse(&i, "at_start=1\npop_all=0\n", 21);                 /* the 21- and 27-byte files of older builds */
    CHECK_INT(i.at_start, 1); CHECK_INT(i.pop_all, 0); CHECK_INT(i.ret, 0); CHECK_INT(i.dte, 0);
    om_onini_defaults(&i);
    om_onini_parse(&i, "at_start=0\npop_all=1\nret=1\n", 27);
    CHECK_INT(i.ret, 1);
    om_onini_defaults(&i);
    om_onini_parse(&i, "dte=6\nmodem=2\nret=11\nxdte=4\ndte=\n", 33);
    CHECK_INT(i.dte, 0); CHECK_INT(i.modem, 0); CHECK_INT(i.ret, 0);
    om_onini_defaults(&i);
    om_onini_parse(&i, "dte=8\r\nmodem=4\r\n", 16);
    CHECK_INT(i.dte, 8); CHECK_INT(i.modem, 4);
    om_onini_defaults(&i);
    om_onini_parse(&i, "dte=4", 5);                                    /* a last line with no newline */
    CHECK_INT(i.dte, 4);
}

static void round_trip(void)
{
    om_onini a, b;
    char t[OM_ONINI_MAX];
    uint32_t n;
    om_onini_defaults(&a);
    a.pop_all = 0; a.dte = 8; a.modem = 4; a.ret = 1;
    n = om_onini_compose(&a, t);
    om_onini_defaults(&b);
    om_onini_parse(&b, t, n);
    CHECK_INT(memcmp(&a, &b, sizeof a), 0);
}

static void on_the_card(void)
{   /* each writer loads, changes its own key and saves: dte survives the settings' and the room return's writes */
    om_onini a, b;
    char root[] = "/tmp/omsat_onini_XXXXXX", p[512];
    CHECK(mkdtemp(root) != NULL);
    setenv("FAKE_SD_ROOT", root, 1);
    snprintf(p, sizeof p, "%s/aether", root);
    mkdir(p, 0755);
    CHECK_INT(om_onini_load(&a), -1); CHECK_INT(a.dte, 0); CHECK_INT(a.pop_all, 1);
    a.dte = 4;
    CHECK_INT(om_onini_save(&a), 0);
    CHECK_INT(om_onini_load(&b), 0); CHECK_INT(b.dte, 4);
    b.at_start = 1; b.modem = 8;                                     /* Online settings */
    CHECK_INT(om_onini_save(&b), 0);
    CHECK_INT(om_onini_load(&a), 0);
    a.ret = 1;                                                       /* a room's game launches */
    CHECK_INT(om_onini_save(&a), 0);
    CHECK_INT(om_onini_load(&b), 0);
    CHECK_INT(b.dte, 4); CHECK_INT(b.at_start, 1); CHECK_INT(b.modem, 8); CHECK_INT(b.ret, 1);
}

int main(void)
{
    compose_layout();
    parse_old_and_bad();
    round_trip();
    on_the_card();
    return th_done("test_onini");
}
