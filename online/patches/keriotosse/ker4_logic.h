/*
 * ker4_logic.h -- the four-console rules as pure logic (no addresses), shared by hook.c and host_test.c.
 *
 * One player per Saturn: each console sends its own pad; the helper puts console k's pad in seat k, and every console
 * plays seat k's pad as player k (P1..P4). A seat with no console at the start (the helper sends LS_ABSENT at run 0)
 * and every seat past the session's count is a CPU player for the session, as K10a's missing pads. A player who holds
 * A+B+C+Start leaves (R11's leave, switchboard becbe1f): our packets say LEAD 0x80, and the helper ends the game for
 * everyone when that player is its host, else takes only this console out; either way it resets the console.
 */
#ifndef KER4_LOGIC_H
#define KER4_LOGIC_H

#include "ls_wire.h"

#define K4_MAGIC      0x4C53u   /* START's seed: 4C53 <seats> <pad bytes> (helper ls_start_seed) */
#define K4_WIDTH      2u
#define K4_BUTTONS    0xFFF8u   /* SGL PER_DGT: R L D U St A C B | R X Y Z L (K10a button_mask) */
#define K4_START      0x0800u
#define K4_A          0x0400u
#define K4_C          0x0200u
#define K4_B          0x0100u
#define K4_LEAVE      (K4_START | K4_A | K4_B | K4_C)

/* Seats in a lockstep START seed for this disc, 0 if it is not one (offline: the stock K10a game). */
static inline ls_u32 k4_seats(ls_u32 seed)
{
    ls_u32 n = (seed >> 8) & 0xFF;

    if ((seed >> 16) != K4_MAGIC || (seed & 0xFF) != K4_WIDTH || n < 1 || n > LS_NP)
        return 0;
    return n;
}

/* The pad records SGL accepts as a pad (K10 ker_flex.h ker_valid: digital, 3D pad, wheel, mission stick, mouse). */
static inline ls_u32 k4_valid_id(ls_u32 id)
{
    return id == 0x02 || id == 0x13 || id == 0x15 || id == 0x16 || id == 0x34;
}

/* This console's pad: the first valid record (port 1 first, then port 2), active high, or 0 with none. ids[i] and
 * data[i] are record i's id and active-low data. */
static inline ls_u16 k4_local(const ls_u8 *ids, const ls_u16 *data, ls_u32 n)
{
    ls_u32 i;

    for (i = 0; i < n; i++)
        if (k4_valid_id(ids[i]))
            return (ls_u16)(~data[i] & K4_BUTTONS);
    return 0;
}

/* Seats present from the start: one bit per seat of the session, less any seat the run-0 bundle marks absent. */
static inline ls_u32 k4_present(ls_u32 seats, ls_u32 run, const ls_u16 *row, ls_u32 present)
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

/* Player i's buttons from a bundle: no buttons for a seat not present, a sync mark or an absent mark. */
static inline ls_u32 k4_buttons(const ls_u16 *row, ls_u32 present, ls_u32 i)
{
    if (i >= LS_NP || !(present & (1u << i)) || row[i] == LS_BARRIER || row[i] == LS_ABSENT)
        return 0;
    return row[i] & K4_BUTTONS;
}

/* One field of this console's own pad (active high): every press is kept for the next step's pad (returned), and
 * St A C B held together in this one field means our player leaves (s->leave, sticky; ls_packet's LEAD says it). */
static inline ls_u32 k4_field(struct ls *s, ls_u32 acc, ls_u32 pad)
{
    if ((pad & K4_LEAVE) == K4_LEAVE)
        s->leave = 1;
    return acc | pad;
}

/* A step's pad: k4_field over the step's own field, then never St A C B unless our player is leaving. Presses from
 * different fields (a load, a slow frame) must not add up to a combo nobody held: a bundle pad with all four ends the
 * game for every console (measured on the previous disc; the path in the game is not located), and R11's helper idles
 * only a pad whose LEAD says leaving. */
static inline ls_u32 k4_step_pad(struct ls *s, ls_u32 acc, ls_u32 pad)
{
    ls_u32 p = k4_field(s, acc, pad);

    if (!s->leave && (p & K4_LEAVE) == K4_LEAVE)
        p &= ~K4_LEAVE;
    return p;
}

#endif
