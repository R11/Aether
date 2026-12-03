/*
 * ls12.h -- R11's lockstep wire (switchboard notes/design.md "Lockstep sessions"; the receiver and sender of his
 * patches/guardian-heroes/hook.c, as our three-dirty-dwarves/ls_wire.h has them) at the transport width: a run carries
 * one 12-byte slot (chan.h), two seats. Pure logic: no addresses or I/O, so host_test.c builds the code the Saturn runs.
 *
 * Down (helper -> Saturn):  A5 | frame | seat mask | each changed slot | chk     a bundle (our own slot never comes:
 *                                                                               the helper leaves it out, sbhelper.py
 *                                                                               LsFeed.out at LS_TRANSPORT)
 *                           A7 | frame | n | chk     n bundles equal to the last (n 0: the helper takes A6)
 *                           A8 | frame | runs | chk  send a run every `runs` runs; from then on our packets are A4
 *                           A9 | 52 | 53 | chk       reset the console (LEAD 0x40 says we take it)
 * Up (Saturn -> helper):    A5/A6 | run | slot | info | chk,  A4 | run | slot | info | LEAD | chk
 *                           LEAD 0x80: our player leaves (R11's lsnet.h LS_LEAVING, switchboard becbe1f)
 * chk: c = 5A; for each byte after the sync: c = rol8(c) ^ b.
 */
#ifndef LS12_H
#define LS12_H

typedef unsigned char  ls_u8;
typedef unsigned short ls_u16;
typedef unsigned int   ls_u32;

#define LS_SYNC     0xA5
#define LS_UPSYNC   0xA6
#define LS_SPAN     0xA7
#define LS_RATE     0xA8
#define LS_RESET    0xA9
#define LS_UPSYNC3  0xA4
#define LS_NONE     31          /* LEAD: no step since the last packet */
#define LS_EVERY    0x20        /* LEAD: we send every run */
#define LS_RESETS   0x40        /* LEAD: we take RESET */
#define LS_LEAVING  0x80        /* LEAD: our player left the game: the helper idles our slot, then ends our game */
#define LS_STALL    0x80        /* info: a repeat while waiting for this run's bundle */
#define LS_VALID    0x40        /* info: the low 6 bits carry aux (by run % 4: hash, stalls, drops, rx errors) */
#define LS_QN       32          /* bundles held; the helper never sends one LS_QN or more past our run */
#define LS_UPK      5           /* an unchanged slot goes up every LS_UPK runs (helper LS_UPK) */
#define LS_NP       2           /* seats */
#define LS_W        12          /* bytes per slot: helper LS_TRANSPORT, the wire version in START's seed */
#define LS_WS       16          /* a slot's row in memory: a power of two, so indexing needs no multiply (MACL) */
#define LS_PKT_MAX  (5 + LS_W + 1)  /* an up packet: A4 run slot info LEAD chk */

struct ls {
    ls_u8 seats, st, rem, k, c, extra, v2, v3;
    ls_u8 every, rate, lo, waited, upk, reset, seen, b;
    ls_u16 rx_bad, masks;               /* masks: bundles with a slot in them (seat discovery) */
    ls_u8 leave;                        /* our player left (run.h run_leave): every packet says LS_LEAVING */
    ls_u32 run, rx_next, up_run;
    ls_u8 q[LS_QN][LS_NP][LS_WS], last[LS_NP][LS_WS], cur[LS_NP][LS_WS], up[LS_WS];
};

static inline ls_u8 ls_chk(ls_u8 a, ls_u8 b)
{
    return (ls_u8)(((a << 1) | (a >> 7)) ^ b);
}

static inline void ls_copy(volatile ls_u8 *d, const volatile ls_u8 *s, ls_u32 n)
{
    ls_u32 i;
    for (i = 0; i < n; i++)
        d[i] = s[i];
}

static inline ls_u32 ls_same(const volatile ls_u8 *a, const volatile ls_u8 *b, ls_u32 n)
{
    ls_u32 i;
    for (i = 0; i < n; i++)
        if (a[i] != b[i])
            return 0;
    return 1;
}

static inline void ls_init(struct ls *s, ls_u32 seats)
{
    volatile ls_u8 *p = (volatile ls_u8 *)s;
    ls_u32 i;

    for (i = 0; i < sizeof *s; i++)
        p[i] = 0;
    s->seats = (ls_u8)seats;
    s->extra = (ls_u8)(0xFFu << seats);
    s->up_run = ~0u;
    s->lo = LS_NONE;
}

/* One byte from the helper. A RESET sets s->reset; the caller resets the console. */
static inline void ls_rx_byte(struct ls *s, ls_u8 b)
{
    ls_u32 i;

    if (s->st == 0 || s->st == 1 || s->st == 6) {
        if (s->st && b == (ls_u8)s->rx_next && s->rx_next - s->run < LS_QN) {
            s->c = ls_chk(0x5A, b);
            s->st = s->st == 1 ? 2 : 7;
        } else {
            s->st = b == LS_SYNC ? 1 : b == LS_SPAN || b == LS_RATE ? 6 : b == LS_RESET ? 9 : 0;
            s->rate = b == LS_RATE;
        }
    } else if (s->st >= 9) {                /* RESET 52 53 check */
        s->st = b == (s->st == 9 ? 0x52 : s->st == 10 ? 0x53 : 0x9E) ? s->st + 1 : 0;
        if (s->st == 12) {
            s->reset = 1;
            s->st = 0;
        }
    } else if (s->st == 2) {                /* the mask of changed seats */
        s->st = 0;
        if (b & s->extra) {
            s->rx_bad++;
            return;
        }
        s->rem = b;
        s->c = ls_chk(s->c, b);
        ls_copy(&s->cur[0][0], &s->last[0][0], sizeof s->cur);
        s->k = 0;
        s->b = 0;
        s->st = b ? 3 : 5;
    } else if (s->st == 3) {                /* a changed slot's bytes */
        while (!(s->rem & 1)) {
            s->rem >>= 1;
            s->k++;
        }
        s->c = ls_chk(s->c, b);
        s->cur[s->k][s->b++] = b;
        if (s->b == LS_W) {
            s->b = 0;
            s->k++;
            s->rem >>= 1;
            s->st = s->rem ? 3 : 5;
        }
    } else if (s->st == 7) {                /* a span's count, or a rate's runs */
        s->k = b;
        s->c = ls_chk(s->c, b);
        s->st = 8;
    } else {                                /* the check: 5 a bundle, 8 a span or a rate */
        i = s->st;
        s->st = 0;
        if (b != s->c) {
            s->rx_bad++;
            return;
        }
        if (i == 5) {
            ls_u32 m = 0;
            for (i = 0; i < LS_NP; i++)
                if (!ls_same(s->cur[i], s->last[i], LS_W))
                    m |= 1u << i;
            if (m) {
                s->seen |= (ls_u8)m;
                s->masks++;
            }
            ls_copy(&s->last[0][0], &s->cur[0][0], sizeof s->last);
            ls_copy(&s->q[s->rx_next % LS_QN][0][0], &s->cur[0][0], sizeof s->cur);
            s->rx_next++;
        } else if (s->rate) {
            s->v2 = s->v3 = 1;
            s->every = s->k == 1;
        } else {
            if (!s->k)
                s->v2 = 1;
            for (; s->k && s->rx_next - s->run < LS_QN; s->k--, s->rx_next++)
                ls_copy(&s->q[s->rx_next % LS_QN][0][0], &s->last[0][0], sizeof s->last);
        }
    }
}

/* This run's bundle is in. */
static inline ls_u32 ls_have(const struct ls *s)
{
    return s->rx_next > s->run;
}

/* Must this run's slot go up now? (v1: every run; v2/v3: a change, every LS_UPK runs, after a wait, or before one) */
static inline ls_u32 ls_due(const struct ls *s, const ls_u8 *slot)
{
    return !s->v2 || s->every || !s->upk || !ls_same(slot, s->up, LS_W) || s->waited || s->rx_next <= s->run;
}

/* The slot a run carries: the first packet for a run fixes it (the helper takes a run's first packet only). */
static inline void ls_take(struct ls *s, const ls_u8 *slot)
{
    if (s->up_run != s->run) {
        s->up_run = s->run;
        ls_copy(s->up, slot, LS_W);
        s->waited = 0;
    }
}

/* An up packet for run `run` into out[LS_PKT_MAX]; returns its length. A v3 packet carries LEAD (and resets lo). */
static inline ls_u32 ls_packet(struct ls *s, ls_u32 run, const ls_u8 *slot, ls_u8 info, ls_u8 *out)
{
    ls_u32 i, n = 4 + LS_W;

    out[0] = s->v3 ? LS_UPSYNC3 : s->v2 ? LS_UPSYNC : LS_SYNC;
    out[1] = (ls_u8)run;
    for (i = 0; i < LS_W; i++)
        out[2 + i] = slot[i];
    out[2 + LS_W] = info;
    if (s->v3) {
        out[3 + LS_W] = (ls_u8)(s->lo | (s->every ? LS_EVERY : 0) | LS_RESETS | (s->leave ? LS_LEAVING : 0));
        s->lo = LS_NONE;
        n++;
    }
    out[n - 1] = 0x5A;
    for (i = 1; i < n - 1; i++)
        out[n - 1] = ls_chk(out[n - 1], out[i]);
    return n;
}

/* The run's step is about to read its bundle: count LEAD (fewest bundles held at a step). */
static inline void ls_lead(struct ls *s)
{
    if (s->rx_next - s->run < s->lo)
        s->lo = (ls_u8)(s->rx_next - s->run);
}

/* The info byte of a run's first packet: aux by run % 4, never the hash (run % 4 == 0): a transport game's consoles
 * each run their own side of the game, so the helper's hash compare would only report false desyncs. */
static inline ls_u8 ls_info(ls_u32 run, ls_u32 stalls, ls_u32 drops, ls_u32 rx_bad)
{
    ls_u32 k = run & 3, v = k == 1 ? stalls : k == 2 ? drops : rx_bad;

    return k ? (ls_u8)(LS_VALID | (v & 0x3F)) : 0;
}

/* Which seat we are, from the bundles: the helper never sends a seat its own slot, so the only seat that changes in
 * our bundles is the other one. 0 / 1: our seat; 2: not decided yet; 3: both seats change (a watcher). */
static inline ls_u32 ls_seat(const struct ls *s, ls_u32 need)
{
    if (s->seen == 3)
        return 3;
    if (s->masks < need || !s->seen)
        return 2;
    return s->seen == 1 ? 1 : 0;
}

#endif
