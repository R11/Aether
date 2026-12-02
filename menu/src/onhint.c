/* menu/src/onhint.c -- see onhint.h. BSD-3-Clause. */
#include "onhint.h"

static uint8_t put(om_hint *o, uint8_t n, uint8_t key, uint8_t tone, const char *label)
{
    o[n].key = key;
    o[n].tone = tone;
    o[n].label = label;
    return (uint8_t)(n + 1);
}

uint8_t om_hints(const om_onui *u, om_hint out[7])
{
    uint8_t n = 0;
    if (u->dl == OM_DL_HELP) {
        n = put(out, n, OM_HK_R, OM_HT_PLAIN, "Close");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Close");
    }
    if (u->dl != OM_DL_NONE) return put(out, n, OM_HK_A, OM_HT_PLAIN, "OK");
    switch (u->sc) {
    case OM_SC_LIBRARY:
        if (u->sel == 0 && u->sess.st == OM_SS_OFF) {
            n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Go online");
            n = put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
            return put(out, n, OM_HK_ST, OM_HT_PLAIN, "Settings");
        }
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, u->sel == 0 ? "Open" : "Play");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_LOBBY:
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Open");
        n = put(out, n, OM_HK_X, OM_HT_PLAIN, "All players");
        n = put(out, n, OM_HK_C, OM_HT_RED, "Disconnect");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Library");
    case OM_SC_ROOM:
        if (u->is_host) {
            n = put(out, n, OM_HK_ST, OM_HT_GREEN, "Start");
            n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Player");
            n = put(out, n, OM_HK_Y, OM_HT_PLAIN, "Seat");
            n = put(out, n, OM_HK_X, OM_HT_PLAIN, "Invite");
            n = put(out, n, OM_HK_Z, OM_HT_PLAIN, "Settings");
        } else {
            n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Ready");
            n = put(out, n, OM_HK_Y, OM_HT_PLAIN, "Seat");
            n = put(out, n, OM_HK_X, OM_HT_PLAIN, "Watch");
        }
        n = put(out, n, OM_HK_R, OM_HT_PLAIN, "Help");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Leave");
    case OM_SC_ROOMS:
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Join");
        n = put(out, n, OM_HK_X, OM_HT_PLAIN, "Watch");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_PLAYERS:
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Open");
        n = put(out, n, OM_HK_Y, OM_HT_PLAIN, "Free only");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_SETTINGS:
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Change");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_CONNECT:
        if (u->sess.st != OM_SS_OFF) return put(out, n, OM_HK_B, OM_HT_PLAIN, "Cancel");
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Try again");      /* a step failed */
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_ROOM_SETTINGS:
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Change");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_NAME:
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Done");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    default:
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Pick");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    }
}
