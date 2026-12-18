/* paint.c - the paint test: patches/common/lsnet.h at 10 seats and 2-byte pads, as the game hooks build it; each run's
 * bundle paints the shared picture (paintlogic.h), so every console shows the same one. */

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include "labclk.h"
#include "labwire.h"
#include "ltio.h"
#include "paint.h"
#include "paintlogic.h"
#include "sbc.h"
#include "screen.h"
#include "smpcpad.h"

#define LS_SEATS 10
#define LS_PADW  2
#define LS_NO_GUARD                 /* never reset from here: the run takes the console back itself */
#include "patches/common/lsnet.h"

extern uint32_t g_frames, g_fps;
void tick_quiet(void);
bool before(uint32_t deadline);

static pt_state_t P;

static unsigned long ls_hash(void) { return ls_fold(lw_crc32(0, &P.pic[0][0], PT_W * PT_H)); }

static uint32_t fields(void) { return lab_clk_on ? lab_fields : g_frames; }

static void next_field(void)
{
    uint32_t f = fields();
    while (fields() == f) tick_quiet();
}

/* smpcpad's order to lsnet's (Start A C B in bits 11-8: A+B+C+Start is lsnet's leave); bit 15 stays free. */
static uint16_t to_ls(uint16_t p)
{
    return (uint16_t)((p & 0x7F) << 8 | (p >> 8 & 0xFB) | (p & 0x80 ? 0x04 : 0));
}

/* After the picture is final: the bundle waited for at most 5 s, so a session the host ended never holds us. */
static int next_bounded(void)
{
    uint32_t t = fields();
    unsigned n = 0;
    ls_poll();
    ls_offer();
    while (!ls_have()) {
        tick_quiet();
        ls_poll();
        if (!(ls_rd(LS_MSR) & 0x80) || fields() - t > 5u * g_fps) return 0;
        if (++n == 0x2000) { n = 0; ls_send_up(LS_STALL | LS_CAPS); }
    }
    return 1;
}

static void draw_pic(void)
{
    for (int y = 0; y < PT_H; y++)
        for (int x = 0; x < PT_W; x++) scr_paint(y, x, P.pic[y][x]);
}

static void status(int colour, const char* a, const char* b)
{
    scr_row(PT_H, 0, colour, a);
    scr_row(PT_H + 1, 0, C_DIM, b);
}

static void hex8(char* o, uint32_t v)
{
    for (int i = 7; i >= 0; i--, v >>= 4) o[i] = "0123456789ABCDEF"[v & 15];
    o[8] = 0;
}

static void final_status(void)
{
    char a[41], h[9];
    int reported = 0, same = 0;
    for (int s = 0; s < P.seats; s++) {
        uint32_t c;
        uint16_t f, k;
        if (!pt_report(&P, s, &c, &f, &k)) continue;
        reported++;
        same += c == P.crc;
    }
    hex8(h, P.crc);
    lt_fmt(a, sizeof(a), "Picture %s: %s on %d of %d", h, same == reported && reported == P.seats ? "same" : "DIFFERS",
           same, P.seats);
    status(same == reported && reported == P.seats ? C_GREEN : C_RED, a, "Results next: the helper checks them");
}

int paint_run(uint32_t me)
{
    char name[13], a[41];
    sb_state_t st;
    sb_start_t start;
    uint8_t next;
    memset(&st, 0, sizeof(st));
    scr_clear();
    status(C_YELLOW, "PAINT TEST: joining the other consoles", "A+B+C+START: leave");
    if (!sbc_hello_as(SB_CAPS | SB_CAP_CONNTEST, 4, PAINT_MATCH, "PAINT TEST", name)) return PAINT_NO_CALL;
    uint32_t end = g_frames + 90u * g_fps, poll_at = g_frames;
    for (;;) {
        tick_quiet();
        if (lt_combo()) return PAINT_LEFT;
        if (!before(end)) return PAINT_NO_START;
        if (before(poll_at)) continue;
        poll_at = g_frames + g_fps / 2u;
        int r = sbc_poll(&st, &start, 0, false, &next);
        if (r == 2 && start.game == PAINT_MATCH && start.master == SB_LOCKSTEP) break;
        if (!r && sbc_error == SB_E_CALL_ENDED) return PAINT_NO_CALL;
    }
    memset(&S, 0, sizeof(S));                   /* a fresh session: lsnet's run, queue and v2/v3 never carry over */
    if (!ls_take_seed(start.seed) || !sbc_go(start.idx, start.game)) return PAINT_NO_START;
    pt_init(&P, start.seed2, S.seats);
    bool aut = (start.seed2 & 1) != 0;
    ls_arm();
    static const char* const k_auto[8] = { "PAINT TEST: auto-mash", "PAINT TEST: fighter bursts",
                                            "PAINT TEST: shooter held", "PAINT TEST: puzzle sparse",
                                            "PAINT TEST: idle", "PAINT TEST: bursts and breaks",
                                            "PAINT TEST: heavy mash", "PAINT TEST: scripted presses" };
    status(C_CYAN, aut ? k_auto[start.seed2 >> PT_PRESS_SHIFT & 7u] : "PAINT TEST: mash any button!",
           "A+B+C+START: leave");
    uint32_t f0 = fields(), fpaint = 0, shown = 0;
    unsigned len_s = (unsigned)(P.runs / 60u);
    int out = PAINT_CUT;
    while (!P.done) {
        next_field();
        if (lt_combo()) { out = PAINT_LEFT; break; }
        uint16_t b = aut ? pt_auto(P.seed, me, S.run) : to_ls(lt_held());
        S.local = pt_local(&P, S.run, b);
        if (!P.frozen) ls_next();
        else if (!next_bounded()) break;
        if (!S.seats) break;                    /* the call ended in a wait */
        uint16_t pads[PT_SEATS];
        for (int s = 0; s < P.seats; s++) pads[s] = ls_pad_of(s);
        bool was = P.frozen;
        pt_row(&P, S.run, pads);
#ifdef PAINT_DESYNC
        if (S.run == PAINT_DESYNC) pt_press(&P, S.run, 0, 0);     /* bench build only: this picture differs */
#endif
        if (S.run + 1 == P.runs) fpaint = fields() - f0;
        if (!was && P.frozen) pt_set_mine(&P, (uint16_t)(fpaint ? fpaint : fields() - f0), S.aux[LS_STALLS]);
        S.run++;
        draw_pic();
        uint32_t el = fields() - f0;
        if (!P.frozen && (S.run == 1 || el - shown >= 10u * g_fps)) {
            int behind = (int)(el * 10u / g_fps) - (int)(S.run * 10u / 60u);     /* tenths of a second */
            if (behind < 0) behind = 0;
            shown = el;
            lt_fmt(a, sizeof(a), "%u s of %u:%u%u, %d.%d s behind, %u stalls", (unsigned)(S.run / 60u), len_s / 60u,
                   len_s % 60u / 10u, len_s % 10u, behind / 10, behind % 10, (unsigned)S.aux[LS_STALLS]);
            scr_row(PT_H, 0, C_CYAN, a);
        }
    }
    if (P.done) {
        out = PAINT_DONE;
        final_status();
    }
    for (uint32_t t = g_frames + 5u * g_fps; before(t);) { tick_quiet(); ls_rx(); }   /* the picture stays a while */
    S.seats = 0;
    S.armed = 0;
    return out;
}
