/*
 * g5_logic.h -- the Gungriffon II G5 hook's pure logic (no addresses, no I/O): the 4-byte words one console sends
 * per run for each of the glue's three exchanges, how a bundle's slots turn back into the 8-byte packets Joe's game
 * layer checks, the in-band seat discovery and the config stream. host_test.c builds this with ls_wire.h on the host.
 *
 * A word, b0 first on the wire; its low byte's bits 2..1 are its kind (0: none, 1: menu, 2: battle, 3: control).
 *   battle  held(16) | presses(16): the game's own pad words (ROBSYS 0x060100B4-0x0601010A), b0 = R L D U St A C B
 *           (so the helper sees A+B+C+Start); presses never use bits 2..0 there, so they carry the kind.
 *   menu    ~w0(16) | ~w1(16) (the menu's words are active-low): b0 = R L D U St A C B; ~w1's bits 2..0 (unused
 *           pad bits) are replaced by the kind and bit 0, the ready flag (the glue's tag LSB, F84C == 2).
 *   control C0+round | nonce(16) | 06: hello (seat discovery); C1 | gen<<6 | index | data byte | 06: one config byte.
 * The helper's sync and no-console marks (FFFFFFFF, FFFFFFFE) and its start-up idle (0) are no kind we decode.
 */
#ifndef G5_LOGIC_H
#define G5_LOGIC_H

#include "ls_wire.h"

#define G5_SEED_2P      0x4C530204u     /* START's seed: 4C53 <2 seats> <4-byte pads> */
#define G5_K_NONE       0u
#define G5_K_MENU       1u
#define G5_K_BATTLE     2u
#define G5_K_CTRL       3u
#define G5_MENU_LOW     7u              /* the menu words' unused low bits as the pad code leaves them (active-low) */
#define G5_HELLO        0xC0u
#define G5_CFGB         0xC1u
#define G5_ROUNDS       8u              /* hello rounds before the console gives up */
#define G5_CFG_N        33u             /* config bytes: the 8 table entries (4 bytes each), then the mode byte */
#define G5_QUIT         0x0F00u         /* St A C B in a pad word: the helper's A+B+C+Start (its quit, never a pad) */

static inline ls_u32 g5_seats(ls_u32 seed)
{
    return seed == G5_SEED_2P ? 2u : 0u;
}

static inline ls_u32 g5_kind(ls_u32 w)
{
    return (w >> 1) & 3u;
}

/* ---- battle: [held, presses, frame, check] ---- */

/* With all four of A+B+C+Start held, they leave the presses half too: the helper strips them from the held half, and
 * no console's game may see a part of the combination (rig q1: one console aborted its mission, the other paused). */
/* quit: this console's pad has St, A, C and B down right now (its raw pad, read by the hook): the four go in the
 * held half so the helper sees the combination held run after run (rig q1, q2: the game's own words did not carry
 * it for 20 runs), and the helper takes them out again. */
static inline ls_u32 g5_battle_word(ls_u16 held, ls_u16 presses, ls_u32 quit)
{
    if (quit)
        held |= G5_QUIT;
    if ((held & G5_QUIT) == G5_QUIT)
        presses &= (ls_u16)~G5_QUIT;
    return (ls_u32)held << 16 | (presses & 0xFFF8u) | G5_K_BATTLE << 1;
}

/* A slot's held and presses; a slot of another kind is an idle pad. */
static inline void g5_battle_slot(ls_u32 w, ls_u16 *held, ls_u16 *presses)
{
    if (g5_kind(w) == G5_K_BATTLE) {
        *held = (ls_u16)(w >> 16);
        *presses = (ls_u16)(w & 0xFFF8u);
    } else {
        *held = 0;
        *presses = 0;
    }
}

/* The check word goes up as the helper's aux hash (6 bits every 4 runs): every bit of it reaches the 6. */
static inline ls_u32 g5_hash6(ls_u32 chk)
{
    chk &= 0xFFFFu;
    return (chk ^ chk >> 6 ^ chk >> 12) & 0x3Fu;
}

/* ---- menu: [w0, w1, 6D00 | ready, count] ---- */

static inline ls_u32 g5_menu_word(ls_u16 w0, ls_u16 w1, ls_u32 ready, ls_u32 quit)
{
    if (quit)                                       /* the menu's first word is its edge word: held, as above */
        w0 &= (ls_u16)~G5_QUIT;
    if ((~w0 & G5_QUIT) == G5_QUIT)                 /* active-low: as the battle word, out of the second word too */
        w1 |= G5_QUIT;
    return (ls_u32)(ls_u16)~w0 << 16 | ((ls_u16)~w1 & 0xFFF8u) | G5_K_MENU << 1 | (ready & 1u);
}

/* A slot's words and ready flag; another kind is nothing pressed (FFFF) and not ready. */
static inline void g5_menu_slot(ls_u32 w, ls_u16 *w0, ls_u16 *w1, ls_u32 *ready)
{
    if (g5_kind(w) == G5_K_MENU) {
        *w0 = (ls_u16)~(w >> 16);
        *w1 = (ls_u16)((~w & 0xFFF8u) | G5_MENU_LOW);
        *ready = w & 1u;
    } else {
        *w0 = 0xFFFFu;
        *w1 = 0xFFFFu;
        *ready = 0;
    }
}

/* ---- control words ---- */

static inline ls_u32 g5_hello_word(ls_u32 round, ls_u32 nonce)
{
    return (G5_HELLO + (round & 7u)) << 24 | (nonce & 0xFFFFu) << 8 | G5_K_CTRL << 1;
}

static inline ls_u32 g5_cfg_word(ls_u32 gen, ls_u32 idx, ls_u32 data)
{
    return G5_CFGB << 24 | ((gen & 3u) << 6 | (idx & 0x3Fu)) << 16 | (data & 0xFFu) << 8 | G5_K_CTRL << 1;
}

static inline ls_u32 g5_is_hello(ls_u32 w)
{
    return g5_kind(w) == G5_K_CTRL && (w >> 24 & 0xF8u) == G5_HELLO && (w & 0xFFu) == (G5_K_CTRL << 1);
}

static inline ls_u32 g5_is_cfg(ls_u32 w)
{
    return g5_kind(w) == G5_K_CTRL && w >> 24 == G5_CFGB && (w & 0xFFu) == (G5_K_CTRL << 1);
}

/* ---- seat discovery: each console sends a hello with a nonce; the first bundle holding both seats' hellos of the
 * current round with different nonces tells each console which seat is its own. Equal nonces: both consoles see the
 * same bundle, so both go to the next round at the same run with new nonces. ---- */

struct g5_hello {
    ls_u32 round, seat;
    ls_u16 nonce[G5_ROUNDS];
};

/* A nonce from the previous one and this console's entropy (the poll count and the FRC when a bundle came). */
static inline ls_u16 g5_nonce(ls_u32 prev, ls_u32 entropy)
{
    ls_u32 x = (prev + 0x9E37u) * 1103515245u + entropy * 2654435761u;

    x ^= x >> 15;
    return (ls_u16)(x >> 8 ? x >> 8 : 1u);
}

#define G5_HELLO_WAIT    0u
#define G5_HELLO_REROLL  1u
#define G5_HELLO_SEAT    2u
#define G5_HELLO_LOST    3u     /* neither seat holds our nonce: a stale or foreign word (never expected) */

/* One bundle's row during discovery. REROLL: the caller draws h->nonce[h->round] (the round has moved on). */
static inline ls_u32 g5_hello_row(struct g5_hello *h, const ls_u32 *row)
{
    ls_u32 ra, na, nb;

    if (!g5_is_hello(row[0]) || !g5_is_hello(row[1]))
        return G5_HELLO_WAIT;
    ra = row[0] >> 24 & 7u;
    if ((row[1] >> 24 & 7u) != ra || ra != (h->round & 7u))
        return G5_HELLO_WAIT;
    na = row[0] >> 8 & 0xFFFFu;
    nb = row[1] >> 8 & 0xFFFFu;
    if (na == nb) {
        h->round++;
        return G5_HELLO_REROLL;
    }
    if (na == h->nonce[h->round % G5_ROUNDS]) {
        h->seat = 0;
        return G5_HELLO_SEAT;
    }
    if (nb == h->nonce[h->round % G5_ROUNDS]) {
        h->seat = 1;
        return G5_HELLO_SEAT;
    }
    return G5_HELLO_LOST;
}

/* ---- config: the 33 bytes stream through control words, each with its index and the stream's generation (a word
 * of an earlier stream still in flight is not this one's); the stream ends at the first bundle by which both seats'
 * 33 bytes have been seen (the same bundle on both consoles). ---- */

struct g5_cfg {
    ls_u32 next, left, gen;
    ls_u8 mine[G5_CFG_N], peer[G5_CFG_N];
    ls_u8 seen[LS_NP][G5_CFG_N];
};

static inline void g5_cfg_start(struct g5_cfg *c, const ls_u8 *mine)
{
    ls_u32 i, s;

    for (i = 0; i < G5_CFG_N; i++) {
        c->mine[i] = mine[i];
        c->peer[i] = 0;
        for (s = 0; s < LS_NP; s++)
            c->seen[s][i] = 0;
    }
    c->next = 0;
    c->left = LS_NP * G5_CFG_N;
    c->gen = (c->gen + 1u) & 3u;
}

/* This run's word (the last byte repeats once all have gone). */
static inline ls_u32 g5_cfg_up(struct g5_cfg *c)
{
    ls_u32 k = c->next < G5_CFG_N ? c->next++ : G5_CFG_N - 1;

    return g5_cfg_word(c->gen, k, c->mine[k]);
}

/* One bundle's row; returns 1 when the stream is complete. */
static inline ls_u32 g5_cfg_row(struct g5_cfg *c, const ls_u32 *row, ls_u32 me)
{
    ls_u32 s, k;

    for (s = 0; s < LS_NP; s++) {
        if (!g5_is_cfg(row[s]))
            continue;
        k = row[s] >> 16 & 0x3Fu;
        if ((row[s] >> 22 & 3u) != c->gen || k >= G5_CFG_N || c->seen[s][k])
            continue;
        c->seen[s][k] = 1;
        c->left--;
        if (s != me)
            c->peer[k] = (ls_u8)(row[s] >> 8);
    }
    return c->left == 0;
}

#endif
