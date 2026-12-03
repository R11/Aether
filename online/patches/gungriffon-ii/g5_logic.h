/*
 * g5_logic.h -- the Gungriffon II G5 hook's pure logic (no addresses, no I/O): the 2-byte word one console sends per run
 * for each of the glue's three exchanges, how a bundle's slots turn back into the 8-byte packets eaudunord's game layer
 * checks, the in-band seat discovery and the config stream. host_test.c builds this with ls_wire.h on the host.
 *
 * A word, high byte first on the wire (R11's 2-byte pads: R L D U St A C B | R X Y Z L 0 0 0, active high); its bits
 * 2..1 are its kind (0: none, 1: menu, 2: battle, 3: control).
 *   battle   the game's held pad word (0x0605288E; its bits 2..0 are never set, ROBSYS 0x060100B4-0x0601010A); the
 *            presses go nowhere: every console takes a seat's presses as its held bits not held in that seat's last
 *            battle word (the same rows in the same order on every console, so the same presses everywhere).
 *   menu     the port's raw pad (active high; the low bits 2..0 are unused, measured: 7 active low), bit 0 the ready
 *            flag (the glue's tag LSB). The menu's own words are the raw pad's edges (/2 0x06023AF0-0x06023B1A:
 *            presses at block +12, releases at +16, active low), so every console derives both from consecutive rows.
 *   control  bit 11 is always 0 (no control word can look like a held A+B+C+Start to a helper), bit 0 the subtype:
 *            hello  nonce bits 10..4 and 15..12 | round parity bit 3 | 6
 *            config data nibble 15..12 | index 10..5 (0..63) | generation 4..3 | 7
 * The helper's sync and no-console marks (FFFF, FFFE) and its start-up idle (0) are no kind this hook sends.
 * A+B+C+Start: with this console's raw pad holding St A C B, a pad word carries the four in its first byte (Aether's
 * helper takes them out and counts the runs) and the packet's LEAD has bit 80 (R11's helper: leaving).
 */
#ifndef G5_LOGIC_H
#define G5_LOGIC_H

#define LS_LEAVE_OF(w) g5_leaving(w)
static inline unsigned int g5_leaving(unsigned int w);
#include "ls_wire.h"

#define G5_SEED_2P      0x4C530202u     /* START's seed: 4C53 <2 seats> <2-byte pads> */
#define G5_K_NONE       0u
#define G5_K_MENU       1u
#define G5_K_BATTLE     2u
#define G5_K_CTRL       3u
#define G5_MENU_LOW     7u              /* the menu words' unused low bits as the pad code leaves them (active-low) */
#define G5_ROUNDS       8u              /* hello rounds before the console gives up */
#define G5_CFG_N        64u             /* config nibbles: the 8 table entries, 4 bytes each, high nibble first */
#define G5_QUIT         0x0F00u         /* St A C B in a pad word: A+B+C+Start, a helper's leave, never a pad */

static inline ls_u32 g5_seats(ls_u32 seed)
{
    return seed == G5_SEED_2P ? 2u : 0u;
}

static inline ls_u32 g5_kind(ls_u32 w)
{
    return (w >> 1) & 3u;
}

/* This packet's pad holds A+B+C+Start (a pad word with the four in its first byte): R11's LEAD bit 80. */
static inline unsigned int g5_leaving(unsigned int w)
{
    ls_u32 k = g5_kind(w);
    return (k == G5_K_MENU || k == G5_K_BATTLE) && (w & G5_QUIT) == G5_QUIT;
}

/* ---- battle: [held, presses, frame, check] ---- */

/* quit: this console's raw pad has St, A, C and B down now: the four go in, the helper takes them out again. */
static inline ls_u32 g5_battle_word(ls_u16 held, ls_u32 quit)
{
    if (quit)
        held |= G5_QUIT;
    return (ls_u32)(held & 0xFFF8u) | G5_K_BATTLE << 1;
}

struct g5_edges {
    ls_u16 prev[LS_NP];
};

/* A slot's held and presses; a slot of another kind is an idle pad. prev: the seat's held in its last battle row. */
static inline void g5_battle_slot(struct g5_edges *e, ls_u32 s, ls_u32 w, ls_u16 *held, ls_u16 *presses)
{
    ls_u16 h = g5_kind(w) == G5_K_BATTLE ? (ls_u16)(w & 0xFFF8u) : 0;

    *held = h;
    *presses = (ls_u16)(h & ~e->prev[s]);
    e->prev[s] = h;
}

/* The check word goes up as the helper's aux hash (6 bits every 4 runs): every bit of it reaches the 6. */
static inline ls_u32 g5_hash6(ls_u32 chk)
{
    chk &= 0xFFFFu;
    return (chk ^ chk >> 6 ^ chk >> 12) & 0x3Fu;
}

/* ---- menu: [presses, releases (active low), 6D00 | ready, count] ---- */

/* raw: the port's raw pad, active low (its unused low bits are 1s). */
static inline ls_u32 g5_menu_word(ls_u16 raw, ls_u32 ready, ls_u32 quit)
{
    ls_u16 on = (ls_u16)~raw;

    if (quit)
        on |= G5_QUIT;
    return (ls_u32)(on & 0xFFF8u) | G5_K_MENU << 1 | (ready & 1u);
}

/* A slot's words and ready flag: presses and releases against the seat's last menu row (another kind: nothing down). */
static inline void g5_menu_slot(struct g5_edges *e, ls_u32 s, ls_u32 w, ls_u16 *w0, ls_u16 *w1, ls_u32 *ready)
{
    ls_u16 on = g5_kind(w) == G5_K_MENU ? (ls_u16)(w & 0xFFF8u) : 0;

    *w0 = (ls_u16)(~(on & ~e->prev[s]) & 0xFFF8u) | G5_MENU_LOW;
    *w1 = (ls_u16)(~(e->prev[s] & ~on) & 0xFFF8u) | G5_MENU_LOW;
    *ready = g5_kind(w) == G5_K_MENU ? (w & 1u) : 0;
    e->prev[s] = on;
}

/* ---- control words ---- */

static inline ls_u32 g5_hello_word(ls_u32 round, ls_u32 nonce)
{
    return (nonce & 0x780u) << 5 | (nonce & 0x7Fu) << 4 | (round & 1u) << 3 | G5_K_CTRL << 1;
}

static inline ls_u32 g5_hello_nonce(ls_u32 w)
{
    return (w >> 5 & 0x780u) | (w >> 4 & 0x7Fu);
}

static inline ls_u32 g5_cfg_word(ls_u32 gen, ls_u32 idx, ls_u32 nib)
{
    return (nib & 15u) << 12 | (idx & 63u) << 5 | (gen & 3u) << 3 | G5_K_CTRL << 1 | 1u;
}

static inline ls_u32 g5_is_hello(ls_u32 w)
{
    return (w & 0x807u) == (G5_K_CTRL << 1) && w <= 0xFFFFu;
}

static inline ls_u32 g5_is_cfg(ls_u32 w)
{
    return (w & 0x807u) == (G5_K_CTRL << 1 | 1u) && w <= 0xFFFFu;
}

/* ---- seat discovery: each console sends a hello with a nonce; the first bundle holding both seats' hellos of the
 * current round with different nonces tells each console which seat is its own. Equal nonces: both consoles see the
 * same bundle, so both go to the next round at the same run with new nonces. ---- */

struct g5_hello {
    ls_u32 round, seat;
    ls_u16 nonce[G5_ROUNDS];
};

/* An 11-bit nonce (never 0) from the previous one and this console's entropy (polls and the FRC). */
static inline ls_u16 g5_nonce(ls_u32 prev, ls_u32 entropy)
{
    ls_u32 x = (prev + 0x9E37u) * 1103515245u + entropy * 2654435761u;

    x ^= x >> 15;
    x = (x >> 8) & 0x7FFu;
    return (ls_u16)(x ? x : 1u);
}

#define G5_HELLO_WAIT    0u
#define G5_HELLO_REROLL  1u
#define G5_HELLO_SEAT    2u
#define G5_HELLO_LOST    3u     /* neither seat holds our nonce: a stale or foreign word (never expected) */

/* One bundle's row during discovery. REROLL: the caller draws h->nonce[h->round] (the round has moved on). */
static inline ls_u32 g5_hello_row(struct g5_hello *h, const ls_u32 *row)
{
    ls_u32 na, nb;

    if (!g5_is_hello(row[0]) || !g5_is_hello(row[1]))
        return G5_HELLO_WAIT;
    if ((row[0] >> 3 & 1u) != (h->round & 1u) || (row[1] >> 3 & 1u) != (h->round & 1u))
        return G5_HELLO_WAIT;
    na = g5_hello_nonce(row[0]);
    nb = g5_hello_nonce(row[1]);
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

/* ---- config: the table's 64 nibbles stream through control words, each with its index and the stream's generation
 * (a word of an earlier stream still in flight is not this one's); the stream ends at the first bundle by which both
 * seats' 64 nibbles have been seen (the same bundle on both consoles). ---- */

struct g5_cfg {
    ls_u32 next, left, gen;
    ls_u8 mine[G5_CFG_N], peer[G5_CFG_N];
    ls_u8 seen[LS_NP][G5_CFG_N];
};

/* mine: the 32 table bytes. */
static inline void g5_cfg_start(struct g5_cfg *c, const ls_u8 *mine)
{
    ls_u32 i, s;

    for (i = 0; i < G5_CFG_N; i++) {
        c->mine[i] = (ls_u8)(i & 1u ? mine[i >> 1] & 15u : mine[i >> 1] >> 4);
        c->peer[i] = 0;
        for (s = 0; s < LS_NP; s++)
            c->seen[s][i] = 0;
    }
    c->next = 0;
    c->left = LS_NP * G5_CFG_N;
    c->gen = (c->gen + 1u) & 3u;
}

/* This run's word (the last nibble repeats once all have gone). */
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
        k = row[s] >> 5 & 63u;
        if ((row[s] >> 3 & 3u) != c->gen || k >= G5_CFG_N || c->seen[s][k])
            continue;
        c->seen[s][k] = 1;
        c->left--;
        if (s != me)
            c->peer[k] = (ls_u8)(row[s] >> 12 & 15u);
    }
    return c->left == 0;
}

/* The other console's table byte i (0..31). */
static inline ls_u8 g5_cfg_peer_byte(const struct g5_cfg *c, ls_u32 i)
{
    return (ls_u8)(c->peer[2 * i] << 4 | c->peer[2 * i + 1]);
}

#endif
