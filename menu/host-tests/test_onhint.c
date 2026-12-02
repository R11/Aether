/* menu/host-tests/test_onhint.c -- Aether Online: button bars match the canvas. BSD-3-Clause. */
#include "th.h"
#include "onui.h"
#include "onhint.h"

static void bar(om_onui *u, const char *want)   /* want = "A Go online|B Back|ST Settings" (red/green marked !/+) */
{
    om_hint h[7];
    char got[160] = "", one[40];
    uint8_t i, n = om_hints(u, h);
    static const char *const k[] = { "A", "B", "C", "X", "Y", "Z", "R", "ST" };
    for (i = 0; i < n; i++) {
        snprintf(one, sizeof one, "%s%s%s %s", i ? "|" : "", h[i].tone == OM_HT_RED ? "!" : h[i].tone == OM_HT_GREEN ? "+" : "",
                 k[h[i].key], h[i].label);
        strcat(got, one);
    }
    CHECK_STR(got, want);
}

int main(void)
{
    om_onui u;
    om_onui_init(&u, "GARY");
    u.sc = OM_SC_LIBRARY; u.sel = 0;                          /* the Online row, offline */
    bar(&u, "A Go online|B Back|ST Settings");
    u.sel = 1;                                                /* a game row: the library's own bar */
    bar(&u, "A Play|B Back");
    u.sess.st = OM_SS_ONLINE; u.sc = OM_SC_LOBBY;
    bar(&u, "A Open|X All players|!C Disconnect|B Library");
    u.sc = OM_SC_ROOM; u.is_host = 1;
    bar(&u, "+ST Start|A Player|Y Seat|X Invite|Z Settings|R Help|B Leave");
    u.is_host = 0;
    bar(&u, "A Ready|Y Seat|X Watch|R Help|B Leave");
    u.sc = OM_SC_ROOMS;
    bar(&u, "A Join|X Watch|B Back");
    u.sc = OM_SC_PLAYERS;
    bar(&u, "A Open|Y Free only|B Back");
    u.sc = OM_SC_SETTINGS;
    bar(&u, "A Change|B Back");
    u.sc = OM_SC_CONNECT;                                     /* connecting, then a failed step */
    bar(&u, "B Cancel");
    u.sess.st = OM_SS_OFF;
    bar(&u, "A Try again|B Back");
    u.sc = OM_SC_NAME;
    bar(&u, "A Done|B Back");
    u.sc = OM_SC_ROOM_SETTINGS;
    bar(&u, "A Change|B Back");
    u.sc = OM_SC_ROOM; u.dl = OM_DL_HELP;
    bar(&u, "R Close|B Close");
    u.dl = OM_DL_DISCONNECT;                                  /* any other dialog: A OK */
    bar(&u, "A OK");
    return th_done("test_onhint");
}
