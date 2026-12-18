/* paintlogic.h - the paint test's picture, its end and its report (helper/sbhelper.py PaintModel is the other
 * implementation and must stay identical). Pure: the host tests build it too. */

#ifndef PAINTLOGIC_H
#define PAINTLOGIC_H

#include <stdint.h>
#include <string.h>

#define PT_W        40
#define PT_H        26
#define PT_NCOL     61          /* prime: a press maps each colour one-to-one, so no press is ever erased */
#define PT_RUNS     1800        /* runs of painting per length unit: 30 s at 60 */
#define PT_LEN_SHIFT 28         /* seed bits 28-31: the length, PT_RUNS x (1 + that) runs */
#define PT_PRESS_SHIFT 24       /* seed bits 24-26: the auto presses' pattern (PT_MASH ...) */
#define PT_SCRIPT_SHIFT 12      /* PT_SCRIPT: seed bits 12-23 are four patterns, one per quarter of the length */
enum { PT_MASH, PT_FIGHTER, PT_SHOOTER, PT_PUZZLE, PT_IDLE, PT_BURSTY, PT_HEAVY, PT_SCRIPT };
#define PT_CUTOFF   300         /* runs a console waits for a seat that never says it is done */
#define PT_REPORT_RUNS 24       /* the report goes three times */
#define PT_SEATS    10
#define PT_REP      8           /* report bytes: picture CRC-32, fields painting, stalls (big-endian) */
#define PT_MARK     0x8000u     /* a pad with it is a marker, never presses (bit 15 is no paint button) */
#define PT_DONE_PAD 0x8D00u
#define PT_SENT_PAD 0x8E00u
#define PT_SYNC     0xFFFFu     /* lsnet's pads no player sends */
#define PT_ABSENT   0xFFFEu

typedef struct {
    uint8_t  pic[PT_H][PT_W];
    uint16_t prev[PT_SEATS];
    uint8_t  rep[PT_SEATS][PT_REP], have[PT_SEATS], sent[PT_SEATS], marked[PT_SEATS];
    uint8_t  mine[PT_REP];
    uint32_t seed, runs, frozen_run, done_run, crc;
    uint8_t  seats, frozen, done;
} pt_state_t;

static inline uint32_t pt_mix(uint32_t seed, uint32_t run, uint32_t seat, uint32_t button)
{
    uint32_t h = seed ^ (run * 0x9E3779B1u) ^ (seat * 0x85EBCA77u) ^ (button * 0xC2B2AE3Du);
    h ^= h >> 16; h *= 0x7FEB352Du;
    h ^= h >> 15; h *= 0x846CA68Bu;
    h ^= h >> 16;
    return h;
}

static inline uint32_t pt_crc32(uint32_t crc, const uint8_t* p, int n)
{
    crc = ~crc;
    while (n-- > 0) {
        crc ^= *p++;
        for (int k = 0; k < 8; k++) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

/* One press: each cell of a block of up to 8x8 becomes 3 x its colour + c (mod PT_NCOL): order matters, nothing lost. */
static inline void pt_press(pt_state_t* st, uint32_t run, uint32_t seat, uint32_t button)
{
    uint32_t h = pt_mix(st->seed, run, seat, button);
    int w = 1 + (int)(h & 7), hh = 1 + (int)((h >> 3) & 7);
    int x = (int)((h >> 6) % PT_W), y = (int)((h >> 12) % PT_H);
    uint8_t c = (uint8_t)(1u + (h >> 20) % (PT_NCOL - 1));
    for (int j = y; j < y + hh && j < PT_H; j++)
        for (int i = x; i < x + w && i < PT_W; i++) st->pic[j][i] = (uint8_t)((st->pic[j][i] * 3u + c) % PT_NCOL);
}

static inline void pt_init(pt_state_t* st, uint32_t seed, int seats)
{
    memset(st, 0, sizeof(*st));
    st->seed = seed;
    st->runs = PT_RUNS * (1u + (seed >> PT_LEN_SHIFT & 15u));
    st->seats = (uint8_t)(seats < PT_SEATS ? seats : PT_SEATS);
}

static inline int pt_is_mark(uint16_t p) { return (p & PT_MARK) != 0; }

/* Run's bundle row (a pad per seat): its presses, then whether the picture is final and the reports are in. */
static inline void pt_row(pt_state_t* st, uint32_t run, const uint16_t* pads)
{
    int all_marked = 1;
    for (int s = 0; s < st->seats; s++) {
        uint16_t p = pads[s];
        if (!pt_is_mark(p)) {
            all_marked = 0;
            if (!st->frozen) {
                uint16_t down = (uint16_t)(p & ~st->prev[s]);
                for (int b = 0; b < 15; b++)
                    if (down & (1u << b)) pt_press(st, run, (uint32_t)s, (uint32_t)b);
                st->prev[s] = p;
            }
            continue;
        }
        if (p == PT_SYNC || p == PT_ABSENT) continue;
        st->marked[s] = 1;
        int k = (p >> 8) & 0x7F;
        if (k < PT_REP) { st->rep[s][k] = (uint8_t)p; st->have[s] |= (uint8_t)(1u << k); }
        if (p == PT_SENT_PAD) st->sent[s] = 1;
    }
    if (!st->frozen && run >= st->runs && (all_marked || run >= st->runs + PT_CUTOFF)) {
        st->frozen = 1;
        st->frozen_run = run;
        st->crc = pt_crc32(0, &st->pic[0][0], PT_W * PT_H);
    }
    if (st->frozen && !st->done && run > st->frozen_run) {
        int all_sent = 1;
        for (int s = 0; s < st->seats; s++)
            if (st->marked[s] && !st->sent[s]) all_sent = 0;
        if (all_sent || run >= st->frozen_run + PT_REPORT_RUNS + PT_CUTOFF) { st->done = 1; st->done_run = run; }
    }
}

/* This console's report, once frozen: its picture's CRC, the fields its painting took, its stalls. */
static inline void pt_set_mine(pt_state_t* st, uint16_t fields, uint16_t stalls)
{
    uint8_t* m = st->mine;
    m[0] = (uint8_t)(st->crc >> 24); m[1] = (uint8_t)(st->crc >> 16); m[2] = (uint8_t)(st->crc >> 8);
    m[3] = (uint8_t)st->crc;
    m[4] = (uint8_t)(fields >> 8); m[5] = (uint8_t)fields; m[6] = (uint8_t)(stalls >> 8); m[7] = (uint8_t)stalls;
}

/* The pad this console sends at run: its buttons while painting (bit 15 cleared), then the markers and its report. */
static inline uint16_t pt_local(const pt_state_t* st, uint32_t run, uint16_t buttons)
{
    if (run < st->runs) return (uint16_t)(buttons & 0x7FFFu);
    if (!st->frozen || run <= st->frozen_run) return PT_DONE_PAD;
    uint32_t k = run - st->frozen_run - 1;
    if (k < PT_REPORT_RUNS) return (uint16_t)(PT_MARK | (k % PT_REP) << 8 | st->mine[k % PT_REP]);
    return PT_SENT_PAD;
}

/* The auto presses, the same for a seed and a player on every console (sbhelper.py pt_auto): mash, a button about
 * every fourth run; fighter, bursts; shooter, fire held and a direction; puzzle, about one press a second; idle,
 * none; bursty, 2 s of mash in every 6; heavy, a button every run; script, a pattern per quarter of the length. */
static inline uint16_t pt_auto_k(uint32_t s, uint32_t k, uint32_t me, uint32_t run)
{
    if (k == PT_IDLE) return 0;
    if (k == PT_BURSTY && run % 360u >= 120u) return 0;
    if (k == PT_FIGHTER) {
        if (pt_mix(s, run >> 5, me, 30) & 3) return 0;
        return (run & 3) < 2 ? (uint16_t)(1u << ((pt_mix(s, run >> 2, me, 31) >> 8) % 15)) : 0;
    }
    if (k == PT_SHOOTER) return (uint16_t)(((run & 63) < 60 ? 1u : 0u) | 1u << (4 + pt_mix(s, run >> 5, me, 29) % 4));
    uint32_t h = pt_mix(s, run, me, 31);
    if (k == PT_HEAVY) return (uint16_t)(1u << ((h >> 8) % 15));
    if (k == PT_PUZZLE) return (h & 63) ? 0 : (uint16_t)(1u << ((h >> 8) % 15));
    return (h & 3) ? 0 : (uint16_t)(1u << ((h >> 8) % 15));
}

static inline uint16_t pt_auto(uint32_t seed, uint32_t me, uint32_t run)
{
    uint32_t s = seed ^ 0x5A5A5A5Au, k = seed >> PT_PRESS_SHIFT & 7u;
    if (k == PT_SCRIPT) {
        uint32_t q = run * 4u / (PT_RUNS * (1u + (seed >> PT_LEN_SHIFT & 15u)));
        k = seed >> (PT_SCRIPT_SHIFT + 3u * (q < 3u ? q : 3u)) & 7u;
        if (k == PT_SCRIPT) k = PT_IDLE;
    }
    return pt_auto_k(s, k, me, run);
}

/* Seat s's report: 1 with its CRC, fields and stalls when every byte came. */
static inline int pt_report(const pt_state_t* st, int s, uint32_t* crc, uint16_t* fields, uint16_t* stalls)
{
    if (st->have[s] != 0xFF) return 0;
    const uint8_t* r = st->rep[s];
    *crc = (uint32_t)r[0] << 24 | (uint32_t)r[1] << 16 | (uint32_t)r[2] << 8 | r[3];
    *fields = (uint16_t)(r[4] << 8 | r[5]);
    *stalls = (uint16_t)(r[6] << 8 | r[7]);
    return 1;
}

#endif
