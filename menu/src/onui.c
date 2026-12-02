/* menu/src/onui.c -- see onui.h. BSD-3-Clause. */
#include "onui.h"
#include "onterms.h"
#include <string.h>

static const om_ongame *s_card;
static uint8_t s_ncard;

void om_onui_set_card(const om_ongame *games, uint8_t n) { s_card = games; s_ncard = n; }
const om_ongame *om_onui_card(uint8_t *n) { *n = s_ncard; return s_card; }

static void copy_name(char *d, const char *s)
{
    uint8_t i = 0;
    while (s[i] && i < OM_NAME_MAX) { d[i] = s[i]; i++; }
    d[i] = 0;
}

void om_onui_init(om_onui *u, const char *name)
{
    memset(u, 0, sizeof *u);
    om_sess_init(&u->sess);
    copy_name(u->me, name);
    u->sc = OM_SC_LIBRARY;
}

static void request(om_onui *u, uint8_t kind, uint8_t a, uint32_t b)
{
    u->act.kind = kind;
    u->act.a = a;
    u->act.b = b;
}

static void dialog(om_onui *u, uint8_t dl, const char *title, const char *line)
{
    u->dl = dl;
    u->dl_sel = 0;
    u->dl_title = title;
    u->dl_line = line;
}

static void to_library(om_onui *u)
{
    u->sc = OM_SC_LIBRARY;
    u->sel = 0;
}

static void offline(om_onui *u)
{
    om_sess_disconnect(&u->sess);
    u->is_host = 0;
    to_library(u);
}

static void enter_room(om_onui *u, int host)
{
    u->is_host = (uint8_t)host;
    u->sess.in_room = 1;
    u->sc = OM_SC_ROOM;
    u->sel = 0;
}

static void accept_invite(om_onui *u)
{
    static const om_game_rules dflt = { 2, 2, 1 };   /* replaced by the room's own state (OM_LE_ROOM) */
    om_room_init(&u->room, u->inv, s_ncard ? &s_card[0].g : &dflt, 0);
    om_room_join(&u->room, u->me, 0);
    if (u->badge) u->badge--;
    enter_room(u, 0);
}

static void connect(om_onui *u)
{
    om_sess_connect(&u->sess);
    request(u, OM_LA_CONNECT, 0, 0);
    u->check_step = OM_STEP_MODEM;
    u->sc = OM_SC_CONNECT;
}

static const char k_cycle[] = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_";   /* Up goes right, Down left, wrapping */

static void press_name(om_onui *u, uint16_t pk)
{
    uint8_t n = (uint8_t)strlen(u->edit), i;
    if (!n) { u->edit[0] = 'A'; u->edit[1] = 0; u->cur = 0; n = 1; }
    if (u->cur >= n) u->cur = (uint8_t)(n - 1);
    if (pk & (OM_PK_UP | OM_PK_DOWN)) {
        const char *p = strchr(k_cycle, u->edit[u->cur]);
        i = p ? (uint8_t)(p - k_cycle) : 0;
        i = (uint8_t)((i + ((pk & OM_PK_UP) ? 1u : sizeof k_cycle - 2u)) % (sizeof k_cycle - 1u));
        u->edit[u->cur] = k_cycle[i];
    } else if (pk & OM_PK_RIGHT) {
        if (u->cur + 1u < n) u->cur++;
        else if (n < OM_NAME_MAX) { u->edit[n] = OM_ONUI_BLANK; u->edit[n + 1] = 0; u->cur++; }
    } else if (pk & OM_PK_LEFT) {
        if (!u->cur) return;
        if (u->cur == n - 1u && u->edit[u->cur] == OM_ONUI_BLANK) u->edit[u->cur] = 0;
        u->cur--;
    } else if (pk & OM_PK_A) {
        char nm[OM_NAME_MAX + 1];
        strcpy(nm, u->edit);
        while (n && nm[n - 1] == OM_ONUI_BLANK) nm[--n] = 0;
        if (!om_name_valid(nm)) return;
        strcpy(u->me, nm);
        request(u, OM_LA_NAME, 0, 0);
    }
}

static void press_dialog(om_onui *u, uint16_t pk)
{
    uint8_t dl = u->dl;
    if (dl == OM_DL_HELP) {
        if (pk & (OM_PK_R | OM_PK_B)) u->dl = OM_DL_NONE;
        return;
    }
    if (pk & OM_PK_B) {
        if (dl == OM_DL_INVITE) {                         /* Decline */
            if (u->badge) u->badge--;
            request(u, OM_LA_ANSWER, 0, 0);
        }
        u->dl = OM_DL_NONE;
        return;
    }
    if (!(pk & OM_PK_A)) return;
    u->dl = OM_DL_NONE;
    switch (dl) {
    case OM_DL_GO_ONLINE:
        connect(u);
        break;
    case OM_DL_DISCONNECT:
    case OM_DL_DISCONNECT_TO_PLAY:
        offline(u);
        request(u, OM_LA_DISCONNECT, 0, 0);
        break;
    case OM_DL_INVITE:
        accept_invite(u);
        request(u, OM_LA_ANSWER, 0, 1);
        break;
    case OM_DL_LEAVE_ROOM:
        om_room_leave(&u->room, u->me);
        request(u, OM_LA_LEAVE, 0, 0);
        u->sess.in_room = 0;
        u->is_host = 0;
        u->sc = OM_SC_LOBBY;
        u->sel = 0;
        break;
    default:
        break;
    }
}

/* Y Seat (host and guest): out of the wait line if in it, else the first free seat, else into the wait line */
static void press_seat(om_onui *u)
{
    int i = om_room_find(&u->room, u->me);
    uint8_t s = om_room_free_seat(&u->room);
    if (i < 0) return;
    if (u->room.m[i].queue) {
        if (om_room_unwait(&u->room, u->me) == OM_RR_OK) request(u, OM_LA_UNWAIT, 0, 0);
    } else if (s && om_room_take_seat(&u->room, u->me, s) == OM_RR_OK)
        request(u, OM_LA_SEAT, (uint8_t)(s - 1u), 0);      /* the link's seats are 0-based */
    else if (om_room_wait(&u->room, u->me) == OM_RR_OK)
        request(u, OM_LA_WAIT, 0, 0);
}

static void press_room(om_onui *u, uint16_t pk)
{
    if (pk & OM_PK_B) { dialog(u, OM_DL_LEAVE_ROOM, "Leave the room?", ""); return; }
    if (pk & OM_PK_R) { dialog(u, OM_DL_HELP, "Seat", om_term_line("Seat")); return; }
    if (pk & OM_PK_Y) { press_seat(u); return; }
    if (u->is_host) {
        if (pk & OM_PK_X) { u->sc = OM_SC_PLAYERS; u->sel = 0; }
        else if (pk & OM_PK_ST) { om_room_start(&u->room, u->me); request(u, OM_LA_START, 0, 0); }
        return;
    }
    if (pk & OM_PK_X) {
        if (om_room_watch(&u->room, u->me) == OM_RR_OK) request(u, OM_LA_SEAT, OM_LA_SEAT_NONE, 0);
    } else if (pk & OM_PK_A) {
        int i = om_room_find(&u->room, u->me);
        if (i >= 0) om_room_set_ready(&u->room, u->me, u->room.m[i].st != OM_ST_READY);
    }
}

void om_onui_press(om_onui *u, uint16_t pk)
{
    if (u->dl != OM_DL_NONE) { press_dialog(u, pk); return; }
    switch (u->sc) {
    case OM_SC_LIBRARY:
        if (u->sel != 0 || !(pk & OM_PK_A)) return;
        if (u->sess.st == OM_SS_OFF) dialog(u, OM_DL_GO_ONLINE, "Go online?", "");
        else if (u->badge) dialog(u, OM_DL_INVITE, "Invite", u->inv);
        else { u->sc = OM_SC_LOBBY; u->sel = 0; }
        return;
    case OM_SC_CONNECT:
        if (pk & OM_PK_B) { offline(u); request(u, OM_LA_DISCONNECT, 0, 0); }
        else if ((pk & OM_PK_A) && u->sess.st == OM_SS_OFF) connect(u);   /* a step failed: Try again */
        return;
    case OM_SC_NAME:
        if (pk & OM_PK_B) { offline(u); request(u, OM_LA_DISCONNECT, 0, 0); }
        else press_name(u, pk);
        return;
    case OM_SC_LOBBY:
        if (pk & OM_PK_B) to_library(u);
        else if (pk & OM_PK_C) dialog(u, OM_DL_DISCONNECT, "Disconnect?", "");
        else if (pk & OM_PK_X) { u->sc = OM_SC_PLAYERS; u->sel = 0; }
        else if ((pk & OM_PK_A) && u->sel == 0) { u->sc = OM_SC_PICK_GAME; u->sel = 0; }
        return;
    case OM_SC_PLAYERS:
        if (pk & OM_PK_B) { u->sc = u->sess.in_room ? OM_SC_ROOM : OM_SC_LOBBY; u->sel = 0; }
        return;
    case OM_SC_PICK_GAME:
        if (pk & OM_PK_B) { u->sc = OM_SC_LOBBY; u->sel = 0; }
        else if ((pk & OM_PK_A) && u->sel < s_ncard) {
            u->game = u->sel;
            u->sc = s_card[u->game].versions > 1 ? OM_SC_PICK_VERSION : OM_SC_ROOM_SETTINGS;
            u->sel = 0;
        }
        return;
    case OM_SC_PICK_VERSION:
        if (pk & OM_PK_B) { u->sc = OM_SC_PICK_GAME; u->sel = u->game; }
        else if (pk & OM_PK_A) { u->sc = OM_SC_ROOM_SETTINGS; u->sel = 0; }
        return;
    case OM_SC_ROOM_SETTINGS:
        if (pk & OM_PK_B) { u->sc = OM_SC_PICK_GAME; u->sel = u->game; }
        else if ((pk & OM_PK_ST) || ((pk & OM_PK_A) && u->sel == 2)) {   /* row 2: "Open the room" */
            om_room_init(&u->room, u->me, &s_card[u->game].g, 0);
            enter_room(u, 1);
            request(u, OM_LA_CREATE, 0, u->game);
        }
        return;
    case OM_SC_ROOM:
        press_room(u, pk);
        return;
    default:
        if (pk & OM_PK_B) { u->sc = OM_SC_LOBBY; u->sel = 0; }
        return;
    }
}

static void step_ok(om_onui *u, uint8_t step)
{
    if (u->sess.st != OM_SS_CONNECTING) return;
    if (step == OM_STEP_LOBBY && !u->me[0]) {
        u->check_step = OM_STEP_NAME;
        u->sc = OM_SC_NAME;
        strcpy(u->edit, "A");
        u->cur = 0;
        return;
    }
    if (step == OM_STEP_LOBBY || step == OM_STEP_NAME) {
        om_sess_connected(&u->sess);
        u->sc = OM_SC_LOBBY;
        u->sel = 0;
        return;
    }
    u->check_step = (uint8_t)(step + 1);
}

void om_onui_event(om_onui *u, const om_lev *e)
{
    switch (e->kind) {
    case OM_LE_STEP_OK:
        step_ok(u, e->step);
        break;
    case OM_LE_STEP_FAIL:
        if (u->sess.st == OM_SS_CONNECTING) { om_sess_failed(&u->sess); u->check_step = e->step; }
        else if (u->sess.st == OM_SS_RECONNECTING) {
            om_sess_failed(&u->sess);
            if (u->sess.st == OM_SS_OFF) offline(u);
        }
        break;
    case OM_LE_NAME_TAKEN:
        dialog(u, OM_DL_NAME_TAKEN, "That name is taken", "");
        break;
    case OM_LE_INVITE:
        copy_name(u->inv, e->room);
        u->badge++;
        if (u->sc != OM_SC_LIBRARY) dialog(u, OM_DL_INVITE, "Invite", u->inv);
        break;
    case OM_LE_LINK_LOST:
        om_sess_link_lost(&u->sess);
        break;
    case OM_LE_RECONNECTED:
        om_sess_connected(&u->sess);
        break;
    default:
        break;
    }
}

int om_onui_launch(om_onui *u, uint8_t kind)
{
    if (!om_sess_needs_disconnect(&u->sess, kind)) return 1;
    dialog(u, OM_DL_DISCONNECT_TO_PLAY, "Disconnect to play this?", "");
    return 0;
}
