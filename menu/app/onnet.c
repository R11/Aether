/* menu/app/onnet.c -- ONLINE.BIN's entry (onabi.h; online.ld puts .onhdr first): the call table the menu's hook
 * (online.c) uses, over the screens' state machine (menu/src/onui.c). Built only into the overlay (tools/sbuild.py
 * ONLINE_APP), never into the menu. The fake-card build has no modem: its link is a script of events (onlink_fake).
 * The drawing here is a placeholder (NBG0 text) until the screens are drawn (plan Task 6). BSD-3-Clause. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "sgl.h"
#include "onabi.h"
#include "onlink_fake.h"
#include "onui.h"
#include "nlc.h"
#include "text.h"
#include "vdp2theme.h"

extern char __on_img_len[], __on_bss_start[], __on_bss_end[];
static int n_init(void);
static uint32_t n_tick(uint32_t frame);
static uint32_t n_press(uint16_t press, uint16_t rep);
static void n_draw(uint16_t vis, uint32_t frame);
static const char *n_badge(void);
static void n_prelaunch(void);
static void n_shutdown(void);

__attribute__((section(".onhdr"), used)) const om_on_hdr om_on_header = {
    OM_ON_MAGIC, OM_ON_VERSION, (uint32_t)__on_img_len, (uint32_t)__on_bss_start, (uint32_t)__on_bss_end,
    n_init, n_tick, n_press, n_draw, n_badge, n_prelaunch, n_shutdown };

/* the client's frame clock (nlc.h: switchboard's main.c owns it there): V-blanks, so a request's wait ends */
uint32_t g_frames, g_fps = 60;
void tick(void) { g_frames = om_v2_vblanks(); }
void tick_quiet(void) { g_frames = om_v2_vblanks(); }
bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }

static om_onui s_u;
static char s_badge[24];
static uint8_t s_players;                   /* online, from the link (the badge's n) */

#ifdef OMSAT_FAKECARD
static om_lfake s_fk;                       /* the fake link: scripted events, one every FK_GAP frames */
static uint32_t s_fk_at;
#define FK_GAP 40u
static void fk_push(uint8_t kind, uint8_t step, const char *who)
{
    om_lev e;
    memset(&e, 0, sizeof e);
    e.kind = kind; e.step = step;
    strcpy(e.who, who); strcpy(e.room, who);
    om_lfake_push(&s_fk, &e);
}
static void fk_connect(void)
{
    om_lfake_init(&s_fk);
    fk_push(OM_LE_STEP_OK, OM_STEP_MODEM, "");
    fk_push(OM_LE_STEP_OK, OM_STEP_PC, "");
    fk_push(OM_LE_STEP_OK, OM_STEP_LOBBY, "");
    fk_push(OM_LE_INVITE, 0, "RUDGER");
    s_fk_at = g_frames + FK_GAP;
}
static void link_tick(void)
{
    om_lev e;
    if (!s_fk.n || before(s_fk_at) || !om_lfake_pop(&s_fk, &e)) return;
    om_onui_event(&s_u, &e);
    if (e.kind == OM_LE_STEP_OK && e.step == OM_STEP_LOBBY) s_players = 2;
    s_fk_at = g_frames + FK_GAP;
}
static void link_pressed(uint8_t st0)
{
    if (st0 == OM_SS_OFF && s_u.sess.st == OM_SS_CONNECTING) fk_connect();
    if (s_u.sess.st == OM_SS_OFF) { om_lfake_init(&s_fk); s_players = 0; }
}
#else
static void link_tick(void) { }
static void link_pressed(uint8_t st0) { (void)st0; }
#endif

static uint32_t flags(void)
{
    return (s_u.sc != OM_SC_LIBRARY || s_u.dl != OM_DL_NONE ? OM_ON_F_SCREEN : 0) |
           (s_u.sess.st != OM_SS_OFF ? OM_ON_F_ON : 0);
}

static int n_init(void)
{
#ifdef OMSAT_FAKECARD
    om_onui_init(&s_u, "AETHER");
#else
    om_onui_init(&s_u, "");                 /* the name: the helper's stored one, or the name step */
#endif
    g_frames = om_v2_vblanks();
    return 0;
}

static uint32_t n_tick(uint32_t frame)
{
    (void)frame;
    g_frames = om_v2_vblanks();
    link_tick();
    return flags();
}

static const struct { uint16_t pad, pk; } k_keys[] = {
    { PER_DGT_TA, OM_PK_A }, { PER_DGT_TB, OM_PK_B }, { PER_DGT_TC, OM_PK_C }, { PER_DGT_TX, OM_PK_X },
    { PER_DGT_TY, OM_PK_Y }, { PER_DGT_TZ, OM_PK_Z }, { PER_DGT_TR, OM_PK_R }, { PER_DGT_ST, OM_PK_ST },
    { PER_DGT_KU, OM_PK_UP }, { PER_DGT_KD, OM_PK_DOWN } };

static uint32_t n_press(uint16_t press, uint16_t rep)
{
    uint16_t pk = 0;
    uint8_t st0 = s_u.sess.st, i;
    uint32_t sfx = 0;
    (void)rep;
    if (press & OM_ON_KEY_ROW) {            /* the library's Online row */
        s_u.sc = OM_SC_LIBRARY;
        s_u.sel = 0;
        pk = OM_PK_A;
    } else
        for (i = 0; i < sizeof k_keys / sizeof k_keys[0]; i++)
            if (press & k_keys[i].pad) pk |= k_keys[i].pk;
    if (!(press & OM_ON_KEY_ROW) && (pk & (OM_PK_UP | OM_PK_DOWN)) && s_u.dl == OM_DL_NONE) {
        if ((pk & OM_PK_UP) && s_u.sel) s_u.sel--;          /* placeholder: the screens' rows (plan Task 6) */
        if ((pk & OM_PK_DOWN) && s_u.sel < 15) s_u.sel++;
        sfx = OM_ON_F_MOVE;
    }
    om_onui_press(&s_u, pk);
    link_pressed(st0);
    if (pk & OM_PK_B) sfx = OM_ON_F_BACK;
    else if (pk & (OM_PK_A | OM_PK_ST)) sfx = OM_ON_F_OK;
    return flags() | sfx;
}

/* placeholder (plan Task 6 draws the canvas): the screen, its dialog and the connect step on NBG0 */
static const char *const k_sc[] = { "LIBRARY", "CONNECTING", "YOUR NAME", "LOBBY", "PLAYERS", "PLAYER", "ROOMS",
                                    "PICK A GAME", "PICK A VERSION", "ROOM SETTINGS", "ROOM", "CLASSIC GAMES",
                                    "ONLINE SETTINGS", "ONLINE TERMS" };
static void n_draw(uint16_t vis, uint32_t frame)
{
    char l[24];
    (void)vis; (void)frame;
    om_text_put(2, 6, "AETHER ONLINE", 36);
    om_text_put(2, 8, s_u.sc < sizeof k_sc / sizeof k_sc[0] ? k_sc[s_u.sc] : "?", 36);
    om_text_put(2, 10, s_u.dl ? s_u.dl_title : "", 36);
    strcpy(l, "STEP 0  SEL 00");
    l[5] = (char)('0' + s_u.check_step);
    l[12] = (char)('0' + s_u.sel / 10); l[13] = (char)('0' + s_u.sel % 10);
    om_text_put(2, 12, s_u.sc == OM_SC_CONNECT ? l : l + 8, 36);
}

static char *put_u(char *o, uint32_t v)
{
    char t[10];
    int n = 0;
    do { t[n++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (n) *o++ = t[--n];
    *o = 0;
    return o;
}

static const char *n_badge(void)
{
    if (s_u.sess.st == OM_SS_OFF) return "OFF";
    if (s_u.badge) { strcpy(put_u(s_badge, s_u.badge), " INVITE"); return s_badge; }
    if (s_u.sess.st != OM_SS_ONLINE) return "CONNECTING";
    strcpy(s_badge, "ONLINE \xC2\xB7 ");
    put_u(s_badge + strlen(s_badge), s_players);
    return s_badge;
}

static void n_prelaunch(void) { }
static void n_shutdown(void) { }
