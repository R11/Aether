/* menu/src/framepace.h -- when a loading screen that draws between pieces of blocking work (the start-up's interstitial,
 * yield.h) should draw its next frame. A frame's slSynch returns at the V-blank after it was submitted (ST-238-R1
 * slSynch: it waits for the next unit of V-blanks), so a frame started too close to a V-blank misses it: the screen
 * holds a V-blank and the time-based comet then jumps two steps (the stutter, measured on Mednafen: the old rule, "9 ms
 * since the last frame", started frames 15-22 ms in during the library's 2 KB reads, after the V-blank). Each chance to
 * draw (om_yield) asks: would the next chance come too late? -- the time into this frame, plus the longest stretch
 * between two chances so far in this frame, plus the longest recent frame build, plus a margin, against the V-blank
 * period. If not, the work goes on, so slSynch's idle wait stays short. A frame already late (a V-blank passed) is not
 * drawn at once (slSynch would then wait a whole frame, measured: it always returns at the V-blank after the call) but
 * paced against the frame now running. One long stretch (a single SD command over a frame) cannot be split here and
 * still shows as a held frame; a stretch longer than any so far in the frame can make one late.
 * Host-tested by menu/host-tests/test_framepace.c over the real card load on fake_satiator's virtual clock.
 * BSD-3-Clause. */
#ifndef OM_FRAMEPACE_H
#define OM_FRAMEPACE_H
#include <stdint.h>

#define OM_FPACE_MARGIN_US 500u    /* slSynch's own return after the V-blank (Mednafen: ~25 us) and the clock's rounding */
#define OM_FPACE_NTSC_US   16683u  /* one V-blank, 59.94 Hz */
#define OM_FPACE_PAL_US    20000u

typedef struct {
    uint16_t at;                   /* us into the frame at the last chance */
    uint16_t step;                 /* the longest stretch between two chances in this frame so far, us */
    uint16_t cost;                 /* the longest recent frame build, us (decays an eighth a frame) */
} om_fpace;

/* since_us: from the last frame's slSynch return to now; late: V-blanks begun since then (0 = none). 1 = draw now. */
static inline int om_fpace_due(om_fpace *p, uint32_t since_us, uint32_t late, uint32_t period_us)
{
    uint32_t d, in;
    if (late >= 3u) return 1;                          /* the FRC difference may have wrapped (not trusted) */
    in = since_us > late * period_us ? since_us - late * period_us : 0;   /* into the frame now running */
    d = since_us > p->at ? since_us - p->at : 0;       /* the stretch since the last chance */
    p->at = (uint16_t)(since_us < 0xFFFFu ? since_us : 0xFFFFu);
    if (d > p->step) p->step = (uint16_t)(d < 0xFFFFu ? d : 0xFFFFu);
    return in + p->step + p->cost + OM_FPACE_MARGIN_US >= period_us;
}

/* after a frame was drawn: cost_us its build (the chance to its slSynch call) */
static inline void om_fpace_drawn(om_fpace *p, uint32_t cost_us)
{
    uint16_t c = (uint16_t)(cost_us < 0xFFFFu ? cost_us : 0xFFFFu);
    p->at = 0;
    p->step = 0;
    p->cost = (uint16_t)(p->cost - (p->cost >> 3));
    if (c > p->cost) p->cost = c;
}
#endif
