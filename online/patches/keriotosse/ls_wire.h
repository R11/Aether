/*
 * ls_wire.h -- R11's lockstep wire (switchboard notes/design.md "Lockstep sessions"; the receiver and sender of
 * patches/guardian-heroes/hook.c), 2-byte pads, at most 4 seats, as pure logic: no addresses or I/O, so
 * host_test.c builds the same code the Saturn runs.
 *
 * Down (helper -> Saturn):  A5 | frame | seat mask | each changed pad (high byte first) | chk     a bundle
 *                           A7 | frame | n | chk     n bundles equal to the last (n 0: the helper takes A6)
 *                           A8 | frame | runs | chk  send a run every `runs` runs; from then on our packets are A4
 *                           A9 | 52 | 53 | chk       reset the console (we set LEAD 0x40, so the helper may send it)
 * Up (Saturn -> helper):    A5/A6 | run | pad hi | pad lo | info | chk,  A4 | run | pad hi | pad lo | info | LEAD | chk
 *                           LEAD 0x80: our player leaves (R11's lsnet.h LS_LEAVING, switchboard becbe1f)
 * chk: c = 5A; for each byte after the sync: c = rol8(c) ^ b.
 */
#ifndef LS_WIRE_H
#define LS_WIRE_H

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
#define LS_LEAVING  0x80        /* LEAD: our player held A+B+C+Start: the helper idles our pad, then ends our game */
#define LS_STALL    0x80        /* info: a repeat while waiting for this run's bundle */
#define LS_VALID    0x40        /* info: the low 6 bits carry aux (by run % 4: hash, stalls, drops, rx errors) */
#define LS_QN       32          /* bundles held; the helper never sends one LS_QN or more past our run */
#define LS_UPK      5           /* an unchanged pad goes up every LS_UPK runs (helper LS_UPK) */
#define LS_NP       4           /* seats */
#define LS_BARRIER  0xFFFFu     /* helper LS_SYNC[2]: a sync point (never sent by this hook) */
#define LS_ABSENT   0xFFFEu     /* helper LS_ABSENT[2]: no console in this seat at the start */

struct ls {
    ls_u8 seats, st, rem, k, c, extra, v2, v3;
    ls_u8 every, rate, lo, waited, upk, reset, leave;
    ls_u16 rx_bad, up_pad;
    ls_u32 run, rx_next, up_run;
    ls_u16 q[LS_QN][LS_NP], last[LS_NP], cur[LS_NP];
};

static inline ls_u8 ls_chk(ls_u8 a, ls_u8 b)
{
    return (ls_u8)(((a << 1) | (a >> 7)) ^ b);
}

static inline void ls_init(struct ls *s, ls_u32 seats)
{
    ls_u8 *p = (ls_u8 *)s;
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
        for (i = 0; i < LS_NP; i++)
            s->cur[i] = s->last[i];
        s->k = 0;
        s->st = b ? 3 : 5;
    } else if (s->st == 3 || s->st == 4) {  /* a changed pad, high byte then low */
        while (!(s->rem & 1)) {
            s->rem >>= 1;
            s->k++;
        }
        s->c = ls_chk(s->c, b);
        if (s->st == 3) {
            s->cur[s->k] = (ls_u16)(b << 8);
            s->st = 4;
        } else {
            s->cur[s->k++] |= b;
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
            for (i = 0; i < LS_NP; i++)
                s->q[s->rx_next % LS_QN][i] = s->last[i] = s->cur[i];
            s->rx_next++;
        } else if (s->rate) {
            s->v2 = s->v3 = 1;
            s->every = s->k == 1;
        } else {
            if (!s->k)
                s->v2 = 1;
            for (; s->k && s->rx_next - s->run < LS_QN; s->k--, s->rx_next++)
                for (i = 0; i < LS_NP; i++)
                    s->q[s->rx_next % LS_QN][i] = s->last[i];
        }
    }
}

/* This run's bundle is in. */
static inline ls_u32 ls_have(const struct ls *s)
{
    return s->rx_next > s->run;
}

/* Must this run's pad go up now? (v1: every run; v2/v3: a change, every LS_UPK runs, after a wait, or before one) */
static inline ls_u32 ls_due(const struct ls *s, ls_u16 pad)
{
    return !s->v2 || s->every || !s->upk || pad != s->up_pad || s->waited || s->rx_next <= s->run;
}

/* The pad a run carries: the first packet for a run fixes it (the helper takes a run's first packet only). */
static inline void ls_take(struct ls *s, ls_u16 pad)
{
    if (s->up_run != s->run) {
        s->up_run = s->run;
        s->up_pad = pad;
        s->waited = 0;
    }
}

/* An up packet for run `run` into out[7]; returns its length. A v3 packet carries LEAD (and resets lo); once our
 * player is leaving (s->leave, sticky) every one says so: the helper acts on the first it parses. */
static inline ls_u32 ls_packet(struct ls *s, ls_u32 run, ls_u16 pad, ls_u8 info, ls_u8 *out)
{
    ls_u32 i, n = 6;

    out[0] = s->v3 ? LS_UPSYNC3 : s->v2 ? LS_UPSYNC : LS_SYNC;
    out[1] = (ls_u8)run;
    out[2] = (ls_u8)(pad >> 8);
    out[3] = (ls_u8)pad;
    out[4] = info;
    if (s->v3) {
        out[5] = (ls_u8)(s->lo | (s->every ? LS_EVERY : 0) | LS_RESETS | (s->leave ? LS_LEAVING : 0));
        s->lo = LS_NONE;
        n = 7;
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

/* The info byte of a run's first packet: VALID and aux by run % 4. */
static inline ls_u8 ls_info(ls_u32 run, ls_u32 hash, ls_u32 stalls, ls_u32 drops, ls_u32 rx_bad)
{
    ls_u32 v = (run & 3) == 0 ? hash : (run & 3) == 1 ? stalls : (run & 3) == 2 ? drops : rx_bad;

    return (ls_u8)(LS_VALID | (v & 0x3F));
}

#endif
