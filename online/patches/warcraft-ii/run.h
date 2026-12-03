/*
 * run.h -- one run of R11's wire with the channel in it: the steps lib.c's run_once and wait take, as pure logic, so
 * host_test.c drives exactly what the Saturn runs (only the UART and the waiting are lib.c's).
 */
#ifndef RUN_H
#define RUN_H

#include "chan.h"

/* The run begins: its slot is picked (a go-back first if one is due) and, if due, its first packet goes into out
 * (returns its length, 0 if this run's slot need not go up yet). */
static inline ls_u32 run_begin(struct ls *L, struct ch *C, ls_u32 stalls, ls_u8 *out)
{
    ls_u8 slot[LS_W];
    ls_u32 n = 0;

    ch_tick(C, L->run);
    ch_slot(C, L->run, slot);
    ls_lead(L);
    if (ls_due(L, slot)) {
        ls_take(L, slot);
        n = ls_packet(L, L->run, L->up, ls_info(L->run, stalls, C->rewinds, L->rx_bad), out);
    }
    if (++L->upk == LS_UPK)
        L->upk = 0;
    return n;
}

/* The run's bundle is not here: the run's packet as a STALL (the first, if none went; then every 30 fields, so the
 * helper goes back if it sent the bundle and we lost it). */
static inline ls_u32 run_stall(struct ls *L, ls_u32 first, ls_u8 *out)
{
    ls_u32 n;

    if (first)
        L->lo = 0;
    ls_take(L, L->up);
    n = ls_packet(L, L->run, L->up, LS_STALL, out);
    L->waited = 1;
    return n;
}

/* The bundle came after a wait: a v2 hook says so (the helper times its round trip). */
static inline ls_u32 run_came(struct ls *L, ls_u8 *out)
{
    return L->v2 ? ls_packet(L, L->run, L->up, 0, out) : 0;
}

/* Our player left (lib.c leave(): the glue's quit is done, XBCloseSession): from now on every packet says LEAD
 * LS_LEAVING (R11's leave, switchboard becbe1f), and the runs the helper still bundles are stepped through without
 * play, so the host's stop frame is reached at once. A packet for the run now when a run was stepped or `again` (its
 * length), else 0. */
static inline ls_u32 run_leave(struct ls *L, ls_u32 again, ls_u8 *out)
{
    ls_u32 stepped = 0;

    L->leave = 1;
    while (ls_have(L)) {
        L->run++;
        stepped = 1;
    }
    return stepped || again ? ls_packet(L, L->run, L->up, 0, out) : 0;
}

/* The run ends: the other console's slot from its bundle goes to the channel. */
static inline void run_end(struct ls *L, struct ch *C, ls_u32 peer)
{
    ch_peer(C, L->run, L->q[L->run % LS_QN][peer]);
    L->run++;
}

/* After run_end: the other console's slot in the run just ended is the helper's idle pad (all zeros: a seat it gave
 * up on plays on as an idle pad). A console's own slot always has a kind, and a run the helper never got is played as
 * the run before, never as zeros; so once the other console has shown, idle means it left. */
static inline ls_u32 run_peer_idle(const struct ls *L, ls_u32 peer)
{
    return L->masks && !L->q[(L->run - 1) % LS_QN][peer][5];
}

#endif
