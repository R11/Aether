/* menu/src/onhint.c -- see onhint.h. BSD-3-Clause. */
#include "onhint.h"
#include <string.h>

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
    if (u->dl != OM_DL_NONE) {
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "OK");
        return u->dl == OM_DL_GO_ONLINE ? put(out, n, OM_HK_B, OM_HT_PLAIN, "Cancel") : n;   /* F1.2 */
    }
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
        if (u->hl.kind == OM_HL_PEER) {                    /* F2.1: "A Invite JOE" */
            static char t[8 + OM_NAME_MAX];
            strcpy(t, "Invite ");
            strcat(t, u->hl.name);
            n = put(out, n, OM_HK_A, OM_HT_PLAIN, t);
        } else
            n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Open");
        n = put(out, n, OM_HK_X, OM_HT_PLAIN, "Players");   /* "All players" cut the Lobby bar's B Library off (hardware 2026-12-02) */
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
            n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Ready");    /* F5.3, F6.3 (Y still seats) */
            n = put(out, n, OM_HK_X, OM_HT_PLAIN, "Watch");
        }
        n = put(out, n, OM_HK_R, OM_HT_PLAIN, "Help");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Leave");
    case OM_SC_ROOMS:
        if (u->sel == 0) {                                 /* F3.1 */
            n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Create");
            return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
        }
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Join");
        n = put(out, n, OM_HK_X, OM_HT_PLAIN, "Watch");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_PLAYERS:
        if (u->sess.in_room) {                             /* F3.5 */
            n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Invite");
            return put(out, n, OM_HK_B, OM_HT_PLAIN, "Done");
        }
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Open");
        n = put(out, n, OM_HK_Y, OM_HT_PLAIN, "Free only");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_SETTINGS:                                   /* F1.b6; G.3 on a row that opens */
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, u->sel == 3 || u->sel == 4 ? "Open" : "Change");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_PLAYER:                                     /* F2.3 */
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "OK");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_TERMS:                                      /* G.4 */
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_CLASSIC:                                    /* F11.2 */
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Play");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_CONNECT:
        if (u->sess.st != OM_SS_OFF) return put(out, n, OM_HK_B, OM_HT_PLAIN, "Cancel");
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Try again");      /* a step failed */
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_ROOM_SETTINGS:
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Change");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    case OM_SC_NAME:
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Next");
        n = put(out, n, OM_HK_ST, OM_HT_GREEN, "Done");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, u->sess.st == OM_SS_ONLINE ? "Cancel" : "Back");   /* F1.b7 */
    default:
        n = put(out, n, OM_HK_A, OM_HT_PLAIN, "Pick");
        return put(out, n, OM_HK_B, OM_HT_PLAIN, "Back");
    }
}
