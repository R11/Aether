/* menu/app/onglue.c -- see onglue.h. BSD-3-Clause. */
#include <string.h>
#include "onglue.h"
#include "nlc.h"                           /* g_frames: the client's frame clock (the POLL's round trip) */

typedef char dm_agree[(int)SB_DM_ADAPTIVE == (int)OM_DM_ADAPTIVE && (int)SB_DM_FIXED == (int)OM_DM_FIXED &&
                      (int)SB_DM_BREAKS == (int)OM_DM_BREAKS ? 1 : -1];   /* the helper's delay modes */

void om_glue_init(om_glue *g) { memset(g, 0, sizeof *g); }

void om_glue_set_games(om_glue *g, const uint32_t *ids, uint8_t n) { g->ids = ids; g->n_ids = n; }

uint8_t om_glue_players(const om_glue *g)
{   /* the players online: the helper's STATE lists the others; we are one too (hardware 2026-12-02: "Online 0") */
    return g->st == OM_GS_ONLINE ? (uint8_t)(g->state.n + 1) : 0;
}

static void emit(om_onui *u, uint8_t kind, uint8_t step, const char *who)
{
    om_lev e;
    memset(&e, 0, sizeof e);
    e.kind = kind;
    e.step = step;
    if (who) { strncpy(e.who, who, 12); strncpy(e.room, who, 12); }
    om_onui_event(u, &e);
}

static void hang_up(om_glue *g)
{
    om_nh_hangup();
    g->st = OM_GS_OFF;
}

/* a connect step failed: the checklist shows it; while reconnecting, the next try (onui counts them too) */
static void fail(om_glue *g, om_onui *u, uint8_t step)
{
    hang_up(g);
    emit(u, OM_LE_STEP_FAIL, step, 0);
    if (g->again && ++g->tries < OM_RECONNECT_TRIES) g->st = OM_GS_MODEM;
}

static void lost(om_glue *g, om_onui *u)
{
    hang_up(g);
    emit(u, OM_LE_LINK_LOST, 0, 0);
    g->again = 1;
    g->tries = 0;
    g->st = OM_GS_MODEM;
}

static void ok_step(om_glue *g, om_onui *u, uint8_t step)
{
    if (!g->again) emit(u, OM_LE_STEP_OK, step, 0);
}

void om_glue_room_of(const sb_room_t *s, om_room *r)
{
    om_game_rules gr = r->g;
    int i, j;
    memset(r, 0, sizeof *r);
    r->g = gr;
    {   /* the game's seats (the helper's used: Bomberman 10); the room's other places watch or wait (hardware
         * 2026-12-02: the room's 12 showed as seats) */
        uint8_t n = s->used ? s->used : s->seats;
        r->g.seats = n < OM_SEATS_MAX ? n : OM_SEATS_MAX;
    }
    if (!r->g.min_players) r->g.min_players = 2;
    if (!r->g.per_saturn) r->g.per_saturn = 1;
    r->priv = (s->flags & SB_RF_PRIVATE) != 0;
    r->phase = s->phase == SB_PH_PLAYING ? OM_PH_PLAYING : OM_PH_ROOM;
    r->dmode = s->dmode < OM_DM_COUNT ? s->dmode : OM_DM_ADAPTIVE;   /* SB_DM_NONE (an older helper): adaptive */
    for (i = 0; i < s->n && i < SB_ROOM_ROWS; i++) {
        const sb_member_t *w = &s->row[i];
        om_member *m;
        if ((j = om_room_find(r, w->name)) < 0) {          /* one member a Saturn: its seats in one row */
            if (r->n >= OM_ROOM_SLOTS) continue;
            j = r->n++;
            m = &r->m[j];
            strncpy(m->name, w->name, OM_NAME_MAX);
            m->role = w->seat == SB_SEAT_INVITED ? OM_RM_INVITED : w->seat == SB_SEAT_NONE ? OM_RM_WATCHER
                                                                                            : OM_RM_PLAYER;
        }
        m = &r->m[j];
        if (w->seat < OM_SEATS_MAX) {
            m->role = OM_RM_PLAYER;
            m->seats |= (uint16_t)(1u << w->seat);
        } else if (w->seat == SB_SEAT_NONE && m->role == OM_RM_WATCHER) {
            m->queue = w->line;
            if (w->line > r->qseq) r->qseq = w->line;
        }
        m->st = r->phase == OM_PH_PLAYING && m->role == OM_RM_PLAYER ? OM_ST_PLAYING : OM_ST_NOT_READY;
        m->ping = w->ping;
        if (w->flags & SB_M_HOST) r->host = (uint8_t)j;
    }
}

/* the rooms that invite us: each announced once (an invite answered or gone, then sent again, is announced again) */
static void invites(om_glue *g, om_onui *u)
{
    uint8_t now[SB_MAX_ROOMS], n = 0, i, k;
    for (i = 0; i < g->rooms.n && i < SB_MAX_ROOMS; i++) {
        const sb_room_entry_t *e = &g->rooms.room[i];
        if (!(e->flags & SB_RF_INVITED)) continue;
        now[n++] = e->handle;
        for (k = 0; k < g->n_inv && g->inv[k] != e->handle; k++) ;
        if (k == g->n_inv) {
            g->inv_handle = e->handle;
            emit(u, OM_LE_INVITE, 0, e->host_name);
        }
    }
    memcpy(g->inv, now, n);
    g->n_inv = n;
}

static void our_room(om_glue *g, om_onui *u)
{
    if (!g->room.handle) return;                           /* not in a room (onui has left it already) */
    om_glue_room_of(&g->room, &u->room);
    u->is_host = g->room.host == 0;
    u->sess.in_room = 1;
    emit(u, OM_LE_ROOM, 0, 0);
}

static void poll_reads(om_glue *g, om_onui *u, uint32_t frame)
{
    sb_start_t start;
    sb_load_t load;
    uint8_t next = 0;
    uint32_t f0 = frame;
    int r = sbc_poll_menu(&g->state, &start, &load, g->page, false, &next);
    if (r) g->rtt = (uint8_t)(g_frames - f0 > 255u ? 255u : g_frames - f0);   /* nlc.h's frame clock */
    if (!r) {
        if (sbc_error == SB_E_PENDING) { g->next_poll = frame; return; }   /* unanswered: its next try next frame */
        if (sbc_error == SB_E_CALL_ENDED || ++g->misses >= OM_GLUE_MISSES) { lost(g, u); return; }
        g->next_poll = frame + 30u;                        /* again soon */
        return;
    }
    g->misses = 0;
    g->page = next;
    g->next_poll = frame + (next ? 1u : OM_GLUE_POLL);    /* the rest of the players' pages next frame */
    if (r == 3) {                                          /* LOAD: the room's game, to be mounted (plan Task 7) */
        g->load = load;
        emit(u, OM_LE_START, 0, load.title);
        return;
    }
    if (r != 1) { emit(u, OM_LE_START, 0, start.name); return; }
    if ((!(g->have & 1) || sbc_rooms_gen != g->rooms_gen) && sbc_rooms(&g->rooms)) {
        g->have |= 1;
        g->rooms_gen = sbc_rooms_gen;
        invites(g, u);
    }
    if ((!(g->have & 2) || sbc_room_gen != g->room_gen) && sbc_room(&g->room)) {
        g->have |= 2;
        g->room_gen = sbc_room_gen;
        our_room(g, u);
    }
}

/* the lobby's reads one try a call (sbc_step): the screen goes on drawing while the helper is silent; a ROOMS or ROOM
 * left unanswered is read again at the next POLL */
static void poll(om_glue *g, om_onui *u, uint32_t frame)
{
    sbc_step = true;
    poll_reads(g, u, frame);
    sbc_step = false;
}

/* onui's request: the call, the name, or a room operation (ROOM_DO); the next POLL comes at once to show its result */
static void act(om_glue *g, om_onui *u, uint32_t frame)
{
    om_lact a = u->act;
    const char *b_name = (a.kind == OM_LA_MOVE || a.kind == OM_LA_KICK) && a.b < u->room.n ? u->room.m[a.b].name : 0;
    memset(&u->act, 0, sizeof u->act);
    if (a.kind == OM_LA_CONNECT) {
        if (g->st != OM_GS_OFF) hang_up(g);
        g->st = OM_GS_MODEM;
        g->again = g->tries = g->misses = 0;
        return;
    }
    if (a.kind == OM_LA_DISCONNECT) {
        if (g->st >= OM_GS_HELLO) sbc_bye(0);
        if (g->st != OM_GS_OFF) hang_up(g);
        return;
    }
    if (g->st < OM_GS_NAME) return;
    switch (a.kind) {
    case OM_LA_NAME:
        if (!sbc_set_name(u->me)) { emit(u, OM_LE_NAME_TAKEN, 0, 0); return; }
        if (g->st == OM_GS_NAME) { g->st = OM_GS_ONLINE; emit(u, OM_LE_STEP_OK, OM_STEP_NAME, 0); }
        break;
    case OM_LA_CREATE:
        if (sbc_room_do(SB_RO_CREATE, a.a, 0) >= 0) {
            sbc_room_do(SB_RO_GAME, 0, g->ids && a.b < g->n_ids ? g->ids[a.b] : a.b);
            if (u->dmode != OM_DM_ADAPTIVE) sbc_room_do(SB_RO_DELAY, u->dmode, 0);   /* the room's input delay */
        }
        break;
    case OM_LA_ANSWER: sbc_room_do(SB_RO_ANSWER, g->inv_handle, a.b); break;
    case OM_LA_LEAVE: sbc_room_do(SB_RO_LEAVE, 0, 0); break;
    case OM_LA_INVITE: sbc_room_do(SB_RO_INVITE, (uint8_t)a.b, 0); break;   /* b: the player's peer idx */
    case OM_LA_JOIN:                                       /* a: the room's handle; b 1: then watch */
        if (sbc_room_do(SB_RO_JOIN, a.a, 0) >= 0 && a.b) sbc_room_do(SB_RO_SEAT, OM_LA_SEAT_NONE, 0);
        break;
    case OM_LA_SEAT: sbc_room_do(SB_RO_SEAT, a.a, 0); break;   /* b's low byte: the peer, 0 = this Saturn */
    case OM_LA_MOVE:                                       /* the host's: member b to seat a (none: watching) */
    case OM_LA_KICK: {
        int i;
        uint8_t peer = 0xFFu;
        for (i = 0; i < g->room.n && i < SB_ROOM_ROWS; i++)
            if (b_name && !strcmp(g->room.row[i].name, b_name)) peer = g->room.row[i].idx;
        if (peer == 0xFFu) break;
        if (a.kind == OM_LA_MOVE) sbc_room_do(SB_RO_SEAT, a.a, peer);
        else sbc_room_do(SB_RO_KICK, peer, 0);
        break;
    }
    case OM_LA_START: sbc_room_do(SB_RO_START, 0, 0); break;
    case OM_LA_WAIT: sbc_room_wait(true); break;
    case OM_LA_UNWAIT: sbc_room_wait(false); break;
    default: return;
    }
    g->next_poll = frame;
}

/* MY_GAMES' entries: the card's online games (om_glue_set_games' ids, om_onui_set_card's titles) */
static const om_glue *s_mg;
static const char *game_at(int i, uint32_t *id)
{
    uint8_t n;
    const om_ongame *c = om_onui_card(&n);
    *id = s_mg->ids[i];
    return i < n ? c[i].title : "";
}

static void hello(om_glue *g, om_onui *u)
{
    char name[13];
    bool ok;
    sbc_step = true;                                       /* one try a frame: the connect screen goes on */
    ok = sbc_hello_as(OM_GLUE_CAPS, 4, 0, OM_GLUE_TITLE, name);
    sbc_step = false;
    if (!ok && sbc_error == SB_E_PENDING) return;          /* unanswered: again next frame, its seq kept */
    if (!ok || !(sbc_helper_caps & SB_CAP_ROOMS)) {
        fail(g, u, OM_STEP_LOBBY);                         /* no answer, or a helper too old for rooms */
        return;
    }
    if (!u->me[0] && name[0]) strncpy(u->me, name, OM_NAME_MAX);   /* the name the helper keeps for us */
    if ((sbc_helper_caps & SB_CAP_MENU) && g->ids && g->n_ids) {   /* the room games this card can load (R11's
                                                                    * integrating-a-menu.md step 4); the helper's LOAD
                                                                    * names one of them */
        s_mg = g;
        (void)sbc_my_games(1, g->n_ids, game_at);
    }
    g->have = 0;
    g->n_inv = 0;
    g->page = 0;
    if (u->me[0] && !sbc_set_name(u->me)) {               /* taken: the name step, then its dialog */
        if (g->again) { fail(g, u, OM_STEP_LOBBY); return; }
        u->me[0] = 0;
        g->st = OM_GS_NAME;
        emit(u, OM_LE_STEP_OK, OM_STEP_LOBBY, 0);
        emit(u, OM_LE_NAME_TAKEN, 0, 0);
        return;
    }
    g->st = u->me[0] ? OM_GS_ONLINE : OM_GS_NAME;          /* no name yet: the name step (OM_LA_NAME) */
    if (g->again) emit(u, OM_LE_RECONNECTED, 0, 0);
    else emit(u, OM_LE_STEP_OK, OM_STEP_LOBBY, 0);
    g->again = g->tries = 0;
}

void om_glue_step(om_glue *g, om_onui *u, uint32_t frame)
{
    int r;
    if (u->act.kind != OM_LA_NONE) act(g, u, frame);
    switch (g->st) {
    case OM_GS_MODEM:
        if (om_nh_modem() < 0) { fail(g, u, OM_STEP_MODEM); break; }
        ok_step(g, u, OM_STEP_MODEM);
        g->st = OM_GS_DIAL;
        break;
    case OM_GS_DIAL:
        if (om_nh_dial_begin() < 0) { fail(g, u, OM_STEP_PC); break; }
        g->st = OM_GS_CALLING;
        break;
    case OM_GS_CALLING:
        if ((r = om_nh_dial_step()) < 0) { fail(g, u, OM_STEP_PC); break; }
        if (!r) break;
        ok_step(g, u, OM_STEP_PC);
        g->st = OM_GS_HELLO;
        break;
    case OM_GS_HELLO:
        hello(g, u);
        g->next_poll = frame + 1u;                         /* the lobby at once */
        break;
    case OM_GS_NAME:
    case OM_GS_ONLINE:
        if ((int32_t)(frame - g->next_poll) >= 0) poll(g, u, frame);
        break;
    default:
        break;
    }
}

int om_glue_prelaunch(om_glue *g, uint32_t *game)
{
    int up = 0;
    *game = g->load.game ? g->load.game : g->room.handle ? g->room.game : 0;
    if (g->st >= OM_GS_NAME && *game) sbc_loading(*game, false);
    if (g->st >= OM_GS_HELLO) up = om_nh_handover();
    g->st = OM_GS_OFF;
    return up;
}
