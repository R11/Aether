/* menu/host-tests/test_onnet.c -- Aether Online's link (menu/app/onglue.c) against R11's real client (online/sbc.c,
 * sbframe.c) over a fake UART: the helper's side is scripted here, frame by frame, in sbc.c's own wire format (the
 * pattern of R11's online/sbhelper/tests/csbc_main.c, with its saturn_io stub header). The screens are the real onui.
 * BSD-3-Clause. */
#include "th.h"
#include <saturn_io/net.h>
#include "nlc.h"
#include "sbframe.h"
#include "onglue.h"

/* the client's clock and the UART (csbc_main.c's stand-ins) */
uint32_t g_frames, g_fps = 60;
void tick_quiet(void) { g_frames++; }
bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }
void nlc_drain(void) { }

static uint8_t s_rx[8192];
static int s_rx_at, s_rx_n;
static int s_dcd = 1;
int saturn_io_modem_dcd(void) { return s_dcd; }
int saturn_io_read_raw(uint8_t *buf, int max)
{
    int n = s_rx_n - s_rx_at < max ? s_rx_n - s_rx_at : max;
    memcpy(buf, s_rx + s_rx_at, (size_t)n);
    s_rx_at += n;
    if (s_rx_at == s_rx_n) s_rx_at = s_rx_n = 0;
    return n;
}

/* the modem (om_nh_*): found or not; the call up after 3 steps, or failing */
static int s_modem = 1, s_call = 1, s_dial_steps, s_hangups, s_dials;
int om_nh_modem(void) { return s_modem ? 0 : -1; }
int om_nh_dial_begin(void) { s_dial_steps = 0; s_dials++; return 0; }
int om_nh_dial_step(void) { return !s_call ? -1 : ++s_dial_steps >= 3 ? 1 : 0; }
void om_nh_hangup(void) { s_hangups++; }
static int s_handovers, s_loadings, s_loadings_at_handover;
static uint8_t s_loading[5];                                  /* the last LOADING's body: the game, failed */
int om_nh_handover(void) { s_handovers++; s_loadings_at_handover = s_loadings; return 1; }

/* --- the helper ---------------------------------------------------------------------------------------------- */
static sb_decoder_t s_hd;
static int s_silent, s_taken;
static uint32_t s_caps = SB_CAPS | SB_CAP_MENU | SB_CAP_ROOMS;
static uint8_t s_players = 3, s_rooms_gen = 1, s_room_gen = 1, s_load;
static uint8_t s_hello[64], s_name[16];
static int s_hello_n, s_name_n;
static uint32_t s_poll_at[512];
static int s_polls;
static uint8_t s_do[32][6];
static int s_dos, s_byes;
/* the rooms list: one room by RUDGER (handle 5) when s_invited; ROOM: RUDGER P1 host, GARY watching and first in
 * the wait line, MAYU P2 */
static int s_invited, s_in_room;
static uint8_t s_sent[16][2];                                  /* HELLO and POLL frames as they came: type, seq */
static int s_nsent;

static void reply(uint8_t type, uint8_t seq, const uint8_t *body, int n)
{
    uint8_t f[SB_FRAME_MAX];
    int len = sb_encode(type, seq, body, n, f);
    memcpy(s_rx + s_rx_n, f, (size_t)len);
    s_rx_n += len;
}

static int lenstr(uint8_t *o, const char *s)
{
    int n = (int)strlen(s);
    o[0] = (uint8_t)n;
    memcpy(o + 1, s, (size_t)n);
    return 1 + n;
}

static void helper(uint8_t type, uint8_t seq, const uint8_t *b, int n)
{
    uint8_t r[SB_MAX_BODY];
    int k = 0;
    memset(r, 0, sizeof r);
    if ((type == SB_T_HELLO || type == SB_T_POLL) && s_nsent < 16) {
        s_sent[s_nsent][0] = type;
        s_sent[s_nsent++][1] = seq;
    }
    if (s_silent) return;
    switch (type) {
    case SB_T_HELLO:
        memcpy(s_hello, b, (size_t)n); s_hello_n = n;
        r[k++] = SB_VERSION;
        r[k++] = (uint8_t)(s_caps >> 24); r[k++] = (uint8_t)(s_caps >> 16); r[k++] = (uint8_t)(s_caps >> 8);
        r[k++] = (uint8_t)s_caps;
        r[k++] = 0;                                        /* no stored name */
        reply(SB_T_WELCOME, seq, r, k);
        break;
    case SB_T_SET_NAME:
        memcpy(s_name, b, (size_t)n); s_name_n = n;
        if (s_taken) { r[0] = SB_E_BAD_NAME; reply(SB_T_ERROR, seq, r, 1); }
        else reply(SB_T_OK, seq, r, 2);
        break;
    case SB_T_POLL:
        s_poll_at[s_polls < 512 ? s_polls++ : 511] = g_frames;
        if (s_load) {                                      /* a LOAD instead of the STATE */
            r[0] = 0x12; r[1] = 0x34; r[2] = 0x56; r[3] = 0x78; r[4] = 2; k = 5;
            k += lenstr(r + k, "SEGA RALLY");
            k += lenstr(r + k, "RUDGER");
            s_load = 0;
            reply(SB_T_LOAD, seq, r, k);
            break;
        }
        r[0] = 0; r[1] = 0;                                /* flags, rows */
        k = 2;
        r[k++] = s_players; r[k++] = 0; r[k++] = SB_LB_IN; r[k++] = 0;   /* total, page, lobby, partner */
        k += 4; r[k++] = 0; r[k++] = 0;                    /* want, want_flags, games_gen */
        r[k++] = s_rooms_gen; r[k++] = s_room_gen; r[k++] = 0xFF;
        reply(SB_T_STATE, seq, r, k);
        break;
    case SB_T_ROOMS_Q:
        r[0] = s_rooms_gen; r[1] = (uint8_t)s_invited; r[2] = 0; r[3] = (uint8_t)s_invited; k = 4;
        if (s_invited) {
            r[k++] = 5; r[k++] = SB_RF_INVITED; r[k++] = 0x12; r[k++] = 0x34; r[k++] = 0x56; r[k++] = 0x78;
            r[k++] = 2; r[k++] = 1; r[k++] = 1; r[k++] = 3; /* seats, taken, members, host idx */
            r[k++] = 1; r[k++] = 3;                        /* idx: RUDGER */
            k += lenstr(r + k, "RUDGER");
        }
        reply(SB_T_ROOMS, seq, r, k);
        break;
    case SB_T_ROOM_Q:
        r[0] = s_room_gen; r[1] = s_in_room ? 5 : 0; r[2] = 0; r[3] = 0x12; r[4] = 0x34; r[5] = 0x56; r[6] = 0x78;
        r[7] = 2; r[8] = SB_SEAT_NONE; r[9] = 3; r[10] = 0; r[11] = s_in_room ? 3 : 0; r[12] = 0;
        r[13] = s_in_room ? 3 : 0; k = 14;
        if (s_in_room) {
            r[k++] = 3; r[k++] = 0; r[k++] = SB_M_HOST; r[k++] = SB_SEAT_NONE; k += lenstr(r + k, "RUDGER");
            r[k++] = 0; r[k++] = SB_SEAT_NONE; r[k++] = 0; r[k++] = SB_SEAT_NONE; k += lenstr(r + k, "GARY");
            r[k++] = 7; r[k++] = 1; r[k++] = 0; r[k++] = SB_SEAT_NONE; k += lenstr(r + k, "MAYU");
            r[k++] = SB_PH_IDLE; r[k++] = 2; r[k++] = 0; r[k++] = 0;   /* phase, used, news seq, news "" */
            r[k++] = 0xFF; r[k++] = SB_DM_ADAPTIVE;                    /* next host, delay mode */
            r[k++] = 3; r[k++] = 0; r[k++] = 1; r[k++] = 0;            /* each row's place in the wait line */
        }
        reply(SB_T_ROOM, seq, r, k);
        break;
    case SB_T_ROOM_DO:
        if (s_dos < 32) memcpy(s_do[s_dos++], b, 6);
        reply(SB_T_OK, seq, r, 2);
        break;
    case SB_T_LOADING:
        if (n == 5) memcpy(s_loading, b, 5);
        s_loadings++;
        reply(SB_T_OK, seq, r, 2);
        break;
    case SB_T_BYE:
        s_byes++;
        reply(SB_T_OK, seq, r, 2);
        break;
    default:
        reply(SB_T_OK, seq, r, 2);
        break;
    }
}

int saturn_io_write_raw(const uint8_t *buf, int len)
{
    int i;
    for (i = 0; i < len; i++)
        if (sb_dec_feed(&s_hd, buf[i])) helper(sb_type(&s_hd), sb_seq(&s_hd), sb_body(&s_hd), sb_body_len(&s_hd));
    return len;
}

/* --- the tests ----------------------------------------------------------------------------------------------- */
static om_glue g;
static om_onui u;

static void frames(int n)
{
    while (n-- > 0) { g_frames++; om_glue_step(&g, &u, g_frames); }
}

static void reset(const char *name)
{
    s_rx_at = s_rx_n = 0; s_silent = s_taken = 0; s_modem = s_call = 1; s_polls = s_dos = s_byes = 0;
    s_invited = s_in_room = 0; s_hangups = s_dials = 0; s_load = 0;
    s_handovers = s_loadings = s_loadings_at_handover = 0;
    s_caps = SB_CAPS | SB_CAP_MENU | SB_CAP_ROOMS;
    sb_dec_reset(&s_hd);
    om_glue_init(&g);
    om_onui_init(&u, name);
}

static void go_online(void)
{
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);       /* "Go online?" A */
    frames(20);
}

static void connect(void)
{
    static const uint8_t hello[] = { SB_VERSION, 0, 0, 3, 0x5F, 0, 0, 0, 0, 6, 'A', 'E', 'T', 'H', 'E', 'R' };
    reset("GARY");
    go_online();
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(s_dials, 1);
    CHECK_INT(s_hello_n, (int)sizeof hello); CHECK(!memcmp(s_hello, hello, sizeof hello));   /* caps 0x35F, AETHER */
    CHECK_INT(s_name_n, 5); CHECK(!memcmp(s_name, "\x04GARY", 5));
    CHECK_INT(om_glue_players(&g), 4);                            /* the 3 others in STATE, and us */
    {   /* a POLL at least every 2 s (120 frames at 60 Hz) */
        int i, worst = 0;
        frames(1200);
        CHECK(s_polls >= 10);
        for (i = 1; i < s_polls; i++)
            if ((int)(s_poll_at[i] - s_poll_at[i - 1]) > worst) worst = (int)(s_poll_at[i] - s_poll_at[i - 1]);
        CHECK(worst <= 100);
    }
    om_onui_press(&u, OM_PK_C); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);   /* Disconnect */
    frames(1);
    CHECK_INT(s_byes, 1); CHECK_INT(s_hangups, 1); CHECK_INT(g.st, OM_GS_OFF);
    CHECK_INT(u.sess.st, OM_SS_OFF);
    {   /* offline: nothing goes out */
        int p = s_polls;
        frames(300);
        CHECK_INT(s_polls, p);
    }
}

static void failures(void)
{
    reset("GARY"); s_modem = 0;                                    /* no modem */
    go_online();
    CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(u.check_step, OM_STEP_MODEM); CHECK_INT(u.sess.st, OM_SS_OFF);
    CHECK_INT(g.st, OM_GS_OFF);
    reset("GARY"); s_call = 0;                                     /* the call failed */
    go_online();
    CHECK_INT(u.check_step, OM_STEP_PC); CHECK_INT(u.sess.st, OM_SS_OFF); CHECK(s_hangups >= 1);
    reset("GARY"); s_silent = 1;                                   /* nobody answers HELLO */
    go_online();
    frames(600);
    CHECK_INT(u.check_step, OM_STEP_LOBBY); CHECK_INT(u.sess.st, OM_SS_OFF);
    reset("GARY"); s_caps = SB_CAPS | SB_CAP_MENU;                 /* a helper with no rooms: too old */
    go_online();
    CHECK_INT(u.check_step, OM_STEP_LOBBY); CHECK_INT(u.sess.st, OM_SS_OFF);
    reset("GARY"); s_taken = 1;                                    /* the name is taken: the name step */
    go_online();
    CHECK_INT(u.sc, OM_SC_NAME); CHECK_INT(u.dl, OM_DL_NAME_TAKEN); CHECK_INT(g.st, OM_GS_NAME);
    om_onui_press(&u, OM_PK_A);
    s_taken = 0;
    strcpy(u.me, "GARY2");
    u.act.kind = OM_LA_NAME;                                       /* the name step's OK (plan Task 6 edits it) */
    frames(2);
    CHECK_INT(s_name_n, 6); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    CHECK_INT(g.st, OM_GS_ONLINE);
}

static void rooms(void)
{
    static const om_ongame card[] = { { "Sega Rally Plus", 1, { 2, 2, 1 }, { 0 } } };
    static const uint32_t ids[] = { 0x12345678u };
    int i;
    reset("GARY");
    om_onui_set_card(card, 1);
    om_glue_set_games(&g, ids, 1);
    go_online();
    s_invited = 1; s_rooms_gen++;                                  /* RUDGER invites */
    frames(120);
    CHECK_INT(u.badge, 1); CHECK_INT(u.dl, OM_DL_INVITE); CHECK_STR(u.inv, "RUDGER");
    frames(240);
    CHECK_INT(u.badge, 1);                                         /* announced once */
    om_onui_press(&u, OM_PK_A);                                    /* Accept */
    frames(1);
    CHECK(s_dos >= 1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_ANSWER); CHECK_INT(s_do[s_dos - 1][1], 5); CHECK_INT(s_do[s_dos - 1][5], 1);
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.is_host, 0);
    CHECK_STR(om_room_host(&u.room), "RUDGER");
    i = om_room_find(&u.room, "GARY");
    CHECK(i >= 0); CHECK_INT(u.room.m[i].role, OM_RM_WATCHER); CHECK_INT(u.room.m[i].queue, 1);
    i = om_room_find(&u.room, "MAYU");
    CHECK(i >= 0); CHECK_INT(om_member_seat(&u.room.m[i]), 2);
    CHECK_INT(u.room.g.seats, 2);
    u.sel = (uint8_t)(u.room.g.seats + 0); om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);   /* our place
                                                                   * (watching): Leave the wait line (ROOM_DO 18) */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_UNWAIT);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);       /* Join the wait line (17) */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_WAIT);
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);   /* Leave */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_LEAVE);
    s_in_room = 0; s_room_gen++;
    frames(120);
    u.sel = 0; om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);   /* Rooms, Create,
                                                                   * the game: its settings */
    u.sel = 1; om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);   /* Input delay: at breaks */
    om_onui_press(&u, OM_PK_ST);
    frames(1);
    CHECK(s_dos >= 3);
    CHECK_INT(s_do[s_dos - 3][0], SB_RO_CREATE); CHECK_INT(s_do[s_dos - 3][1], 0);
    CHECK_INT(s_do[s_dos - 2][0], SB_RO_GAME);
    CHECK_INT(s_do[s_dos - 2][2], 0x12); CHECK_INT(s_do[s_dos - 2][5], 0x78);   /* the game's id */
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_DELAY); CHECK_INT(s_do[s_dos - 1][1], SB_DM_BREAKS);   /* ROOM_DO 16 */
    u.sel = 1; om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);   /* P2 open: Take this seat: SEAT 1, us */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_SEAT); CHECK_INT(s_do[s_dos - 1][1], 1); CHECK_INT(s_do[s_dos - 1][5], 0);
    om_onui_press(&u, OM_PK_ST);
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_START);
    u.act.kind = OM_LA_INVITE; u.act.a = 0; u.act.b = 9;           /* the player's peer idx goes as it is */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_INVITE); CHECK_INT(s_do[s_dos - 1][1], 9);
    u.act.kind = OM_LA_JOIN; u.act.a = 3; u.act.b = 1;             /* join room 3 to watch: JOIN, then SEAT none */
    frames(1);
    CHECK_INT(s_do[s_dos - 2][0], SB_RO_JOIN); CHECK_INT(s_do[s_dos - 2][1], 3);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_SEAT); CHECK_INT(s_do[s_dos - 1][1], OM_LA_SEAT_NONE);
    s_load = 1;                                                    /* the helper: mount it */
    frames(120);
    CHECK_INT(g.load.game, 0x12345678); CHECK_STR(g.load.title, "SEGA RALLY");
}

static void link_lost(void)
{
    int k;
    reset("GARY");
    go_online();
    s_silent = 1;                                                  /* OM_GLUE_MISSES POLLs go unanswered */
    for (k = 0; k < 2000 && u.sess.st != OM_SS_RECONNECTING; k++) frames(1);
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING); CHECK_INT(u.sc, OM_SC_LOBBY);   /* the screen is kept */
    CHECK_INT(s_hangups, 1);
    s_silent = 0;
    frames(60);
    CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(g.st, OM_GS_ONLINE);
    CHECK_INT(s_dials, 2);
    s_dcd = 0; s_silent = 1;                                       /* the call drops (DCD), and redials fail */
    s_call = 0;
    frames(1200);
    s_dcd = 1; s_silent = 0;
    CHECK_INT(u.sess.st, OM_SS_OFF); CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(g.st, OM_GS_OFF);
    k = s_dials;
    frames(300);
    CHECK_INT(s_dials, k);                                         /* no more redials */
    CHECK_INT(k, 2 + OM_RECONNECT_TRIES);
}

/* plan Task 7: a silent helper holds the menu's frame for one try (g_fps frames) at most, not the request's every try;
 * the next frame resends the same frame with its seq (R11's resend), and the request fails when its tries run out */
static int step_frames(void)
{
    uint32_t f0 = g_frames;
    frames(1);
    return (int)(g_frames - f0);
}

static void stepping(void)
{
    int k, worst = 0, n;
    reset("GARY"); s_silent = 1;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);       /* "Go online?" A */
    for (k = 0; k < 20 && g.st != OM_GS_HELLO; k++) frames(1);    /* the modem, the call */
    CHECK_INT(g.st, OM_GS_HELLO);
    s_nsent = 0;
    for (k = 0; k < 3; k++) {                                      /* HELLO's tries 1-3: one a frame */
        if ((n = step_frames()) > worst) worst = n;
        CHECK_INT(g.st, OM_GS_HELLO); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    }
    if ((n = step_frames()) > worst) worst = n;                    /* the 4th: the step fails */
    CHECK_INT(worst, (int)g_fps + 1);
    CHECK_INT(u.check_step, OM_STEP_LOBBY); CHECK_INT(u.sess.st, OM_SS_OFF); CHECK_INT(g.st, OM_GS_OFF);
    CHECK_INT(s_nsent, 4);
    for (k = 0; k < s_nsent; k++) {
        CHECK_INT(s_sent[k][0], SB_T_HELLO); CHECK_INT(s_sent[k][1], s_sent[0][1]);   /* one seq */
    }
    /* online, then the helper falls silent: each POLL try a frame, resent with its seq; a POLL whose tries all go
     * unanswered is one miss, OM_GLUE_MISSES of them the link lost; the rest of the screen ran in between */
    reset("GARY");
    go_online();
    CHECK_INT(g.st, OM_GS_ONLINE);
    s_silent = 1; s_nsent = 0; worst = 0;
    for (k = 0; k < 400 && u.sess.st == OM_SS_ONLINE; k++)
        if ((n = step_frames()) > worst) worst = n;
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING);
    CHECK_INT(worst, (int)g_fps + 1);
    CHECK_INT(s_nsent, 2 * (int)OM_GLUE_MISSES);
    for (k = 0; k + 1 < s_nsent; k += 2) {
        CHECK_INT(s_sent[k][0], SB_T_POLL); CHECK_INT(s_sent[k + 1][1], s_sent[k][1]);   /* a try resent: its seq */
        if (k) CHECK(s_sent[k][1] != s_sent[k - 1][1]);                                  /* a new POLL: a new seq */
    }
    s_silent = 0;
}

/* plan Task 7: before LAUNCHER.BIN's body is read, LOADING names the game starting -- the helper's LOAD, else our
 * room's, none: no LOADING (never game 0) -- and only then is the UART let go with the call up; the link is off */
static uint32_t loading_game(void)
{
    return (uint32_t)s_loading[0] << 24 | (uint32_t)s_loading[1] << 16 | (uint32_t)s_loading[2] << 8 | s_loading[3];
}

static void prelaunch(void)
{
    uint32_t game = 1;
    /* online, in the lobby, no LOAD: no LOADING, the call kept up */
    reset("GARY");
    go_online();
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0); CHECK_INT(s_loadings, 0); CHECK_INT(s_handovers, 1); CHECK_INT(g.st, OM_GS_OFF);
    CHECK_INT(s_hangups, 0);                                       /* the call is the game's now */
    frames(300);
    CHECK_INT(s_polls, 1);                                         /* the link is off: no POLL after it */
    /* in a room: its game */
    reset("GARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(g.room.handle, 5);
    g.room.game = 0xAABBCCDDu;
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0xAABBCCDDu); CHECK_INT(s_loadings, 1); CHECK_INT(loading_game(), 0xAABBCCDDu);
    CHECK_INT(s_loading[4], 0);                                    /* loading, not failed */
    CHECK_INT(s_loadings_at_handover, 1);                          /* LOADING went out before the UART was let go */
    /* the helper's LOAD wins over the room's game */
    reset("GARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    g.room.game = 0xAABBCCDDu;
    s_load = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u);
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0x12345678u); CHECK_INT(loading_game(), 0x12345678u); CHECK_INT(s_loadings_at_handover, 1);
    /* offline: nothing sent, nothing to hand over */
    reset("GARY");
    CHECK_INT(om_glue_prelaunch(&g, &game), 0);
    CHECK_INT(s_loadings, 0); CHECK_INT(s_handovers, 0);
}

static void translate(void)
{
    sb_room_t s;
    om_room r;
    memset(&s, 0, sizeof s);
    memset(&r, 0, sizeof r);
    r.g.min_players = 3; r.g.per_saturn = 2;
    s.handle = 2; s.seats = 4; s.flags = SB_RF_PRIVATE; s.phase = SB_PH_PLAYING; s.n = 5;
    s.row[0].seat = 0; s.row[0].flags = SB_M_HOST; strcpy(s.row[0].name, "AL"); s.row[0].ping = 24;
    s.row[1].seat = 1; strcpy(s.row[1].name, "BO");
    s.row[2].seat = 2; strcpy(s.row[2].name, "BO");               /* a second seat, the same Saturn */
    s.row[3].seat = SB_SEAT_NONE; s.row[3].line = 2; strcpy(s.row[3].name, "CY");
    s.row[4].seat = SB_SEAT_INVITED; strcpy(s.row[4].name, "DI");
    om_glue_room_of(&s, &r);
    CHECK_INT(r.n, 4); CHECK_INT(r.g.seats, 4); CHECK_INT(r.g.min_players, 3); CHECK_INT(r.g.per_saturn, 2);
    CHECK_INT(r.priv, 1); CHECK_INT(r.phase, OM_PH_PLAYING); CHECK_STR(om_room_host(&r), "AL");
    CHECK_INT(r.m[0].role, OM_RM_PLAYER); CHECK_INT(om_member_seat(&r.m[0]), 1);
    CHECK_INT(r.m[1].role, OM_RM_PLAYER); CHECK_INT(r.m[1].seats, 6); CHECK_INT(om_member_seat_count(&r.m[1]), 2);
    CHECK_INT(r.m[2].role, OM_RM_WATCHER); CHECK_INT(r.m[2].queue, 2);
    CHECK_INT(r.m[3].role, OM_RM_INVITED);
    CHECK_INT(r.m[0].st, OM_ST_PLAYING);
    CHECK_INT(r.m[0].ping, 24);                                    /* the helper's ping for the row */
    s.dmode = SB_DM_NONE; om_glue_room_of(&s, &r); CHECK_INT(r.dmode, OM_DM_ADAPTIVE);   /* an older helper's: adaptive */
    s.dmode = SB_DM_FIXED; om_glue_room_of(&s, &r); CHECK_INT(r.dmode, OM_DM_FIXED);
    s.seats = 12; s.used = 10; om_glue_room_of(&s, &r);           /* hardware 2026-12-02: a Bomberman room is 12, */
    CHECK_INT(r.g.seats, 10);                                      /* its game 10 seats (the rest watch or wait) */
}

int main(void)
{
    translate();
    connect();
    failures();
    rooms();
    link_lost();
    stepping();
    prelaunch();
    return th_done("test_onnet");
}
