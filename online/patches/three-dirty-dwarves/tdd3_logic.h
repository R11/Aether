/*
 * tdd3_logic.h -- the three-console rules as pure logic (no addresses), shared by hook.c and host_test.c.
 *
 * One player per Saturn: each console sends its own pad; the helper puts console k's pad in seat k, and every console
 * plays seat k's pad as player k (P1..P3) through val12's tl_pad_write (tdd_logic.h), so the game's pad block is
 * compacted exactly as val12 writes it. A seat with no console at the start (the helper sends LS_ABSENT at run 0) and
 * every seat past the session's count is an unplugged pad for the session. A player who holds A+B+C+Start leaves
 * (R11's leave, switchboard becbe1f): our packets say LEAD 0x80, and the helper ends the game for everyone when that
 * player is its host, else takes only this console out; either way it resets the console.
 *
 * On the wire a pad is two bytes in the design's layout (R L D U St A C B | R X Y Z L 0 0 0, active high); the game's
 * own word (val12 NOTES.md "Input": b0 Down b1 Up b2 Left b3 Right b4 B b5 A b6 C b7 Start b8 Z b9 Y b10 X b11 R
 * b12 L) is mapped one to one, so the helper's Start detection reads the bit it expects. The exchange does not depend
 * on the labels being right: the mapping is a bijection over the 13 bits (test_hook.py case wire).
 */
#ifndef TDD3_LOGIC_H
#define TDD3_LOGIC_H

#include "ls_wire.h"
#include "tdd_logic.h"

#define T3_MAGIC   0x4C53u      /* START's seed: 4C53 <seats> <pad bytes> (helper ls_start_seed) */
#define T3_WIDTH   2u
#define T3_SEATS   3u           /* the game has three pads */
#define T3_LEAVE   0x0F00u      /* wire St A C B */

/* wire bit of game bit i */
static const ls_u16 t3_wire_bit[13] = {
    0x2000u, 0x1000u, 0x4000u, 0x8000u,             /* Down Up Left Right */
    0x0100u, 0x0400u, 0x0200u, 0x0800u,             /* B A C Start */
    0x0010u, 0x0020u, 0x0040u, 0x0080u, 0x0008u,    /* Z Y X R L */
};

/* Seats in a lockstep START seed for this disc, 0 if it is not one (offline: the stock val12 game). */
static inline ls_u32 t3_seats(ls_u32 seed)
{
    ls_u32 n = (seed >> 8) & 0xFF;

    if ((seed >> 16) != T3_MAGIC || (seed & 0xFF) != T3_WIDTH || n < 1 || n > T3_SEATS)
        return 0;
    return n;
}

static inline ls_u16 t3_to_wire(ls_u32 g)
{
    ls_u32 i, w = 0;

    for (i = 0; i < 13; i++)
        if (g & (1u << i))
            w |= t3_wire_bit[i];
    return (ls_u16)w;
}

static inline ls_u16 t3_from_wire(ls_u32 w)
{
    ls_u32 i, g = 0;

    for (i = 0; i < 13; i++)
        if (w & t3_wire_bit[i])
            g |= 1u << i;
    return (ls_u16)g;
}

/* This console's pad in the game's format: Saturn port 1's, else port 2's (val12's tl_capture of the parsed block). */
static inline ls_u16 t3_local(const tl_u32 pres[2], const tl_u32 btn[2])
{
    return (ls_u16)((pres[0] ? btn[0] : pres[1] ? btn[1] : 0) & TL_BUTTONS);
}

/* The pad a step sends, in the game's format: the presses parsed since the last step (so a tap between steps is not
 * lost) and the pad now; after a stretch with no step (a load, the loading and stage-cleared screens, a video) only the
 * pad now, or presses spread over seconds (A, then B, then C, then Start) would add up to a combo nobody held, such as
 * A+B+C+Start (measured: the rig's P1 ended a session that way after a stage load). */
#define T3_ACC_FIELDS 8u     /* a frame can take a few fields; a load or a screen takes seconds */

static inline ls_u16 t3_up_pad(ls_u32 acc, ls_u32 local, ls_u32 fields_since_step)
{
    return t3_to_wire((fields_since_step <= T3_ACC_FIELDS ? acc : 0u) | local);
}

/* Seats present from the start: one bit per seat of the session, less any seat the run-0 bundle marks absent. */
static inline ls_u32 t3_present(ls_u32 seats, ls_u32 run, const ls_u16 *row, ls_u32 present)
{
    ls_u32 i;

    if (run == 0) {
        present = (1u << seats) - 1;
        for (i = 0; i < seats; i++)
            if (row[i] == LS_ABSENT)
                present &= ~(1u << i);
    }
    return present;
}

/* Player i's wire word from a bundle: 0 for a seat not present, a sync mark or an absent mark. */
static inline ls_u32 t3_wire_buttons(const ls_u16 *row, ls_u32 present, ls_u32 i)
{
    if (i >= T3_SEATS || !(present & (1u << i)) || row[i] == LS_BARRIER || row[i] == LS_ABSENT)
        return 0;
    return row[i];
}

/* Player i's buttons in the game's format. */
static inline ls_u32 t3_buttons(const ls_u16 *row, ls_u32 present, ls_u32 i)
{
    return t3_from_wire(t3_wire_buttons(row, present, i));
}

/* One parse of this console's own pad (game format): Start, A, C and B held together in it mean our player leaves
 * (s->leave, sticky; ls_packet's LEAD says it). Presses in different parses never add up to a leave. */
static inline void t3_field(struct ls *s, ls_u32 local)
{
    if ((t3_to_wire(local) & T3_LEAVE) == T3_LEAVE)
        s->leave = 1;
}

/* The hook's field clock while the VBL interrupt cannot run (the game loads files with SR.I = 15). The caller polls
 * the SH-2 free-running counter (FRC, 16 bits, SH7604 manual 11.2.1) and passes it with whether it is masked and the
 * FRC ticks in a field: returns the whole fields since the last poll, which the caller counts (and does the VBL's UART
 * work for). Unmasked polls count nothing (the interrupt counts) and restart the clock, as does t3_clk_restart; polls
 * must come less than 65,536 ticks apart (the FRC wraps), or a field goes uncounted. (VDP2's TVSTAT VBLANK is no clock
 * here: it reads 1 throughout the game's loads, measured.) */
struct t3_clk {
    ls_u32 last, acc, on;
};

static inline void t3_clk_restart(struct t3_clk *c)
{
    c->on = 0;      /* a load begins */
}

static inline ls_u32 t3_masked_fields(struct t3_clk *c, ls_u32 frc, ls_u32 masked, ls_u32 ticks)
{
    ls_u32 n = 0;

    if (!masked || !ticks) {
        c->on = 0;
        return 0;
    }
    if (c->on) {
        c->acc += (frc - c->last) & 0xFFFFu;
        while (c->acc >= ticks) {
            c->acc -= ticks;
            n++;
        }
    } else {
        c->on = 1;
        c->acc = 0;
    }
    c->last = frc;
    return n;
}

/* A bundle into the exchanged block: every player through tl_pad_write. Returns 1 when the pad count changed (the
 * caller raises the game's sticky count-changed flag, as val12's commit). */
static inline ls_u32 t3_apply(struct tl_state *s, const ls_u16 *row, ls_u32 present)
{
    ls_u32 p, chg = 0;

    for (p = 0; p < T3_SEATS; p++)
        chg |= tl_pad_write(s, p, t3_buttons(row, present, p), (present >> p) & 1u);
    return chg;
}

#endif
