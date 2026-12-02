/* menu/src/onsmpc.h -- Aether Online's turn at the SMPC (pure sequencer; SGL and the SMPC registers come in through
 * om_onsmpc_ops, bound by menu/app/onnet.c in ONLINE.BIN, faked by menu/host-tests/test_onsmpc.c). BSD-3-Clause.
 *
 * saturn-io powers the NetLink modem with raw SMPC commands (NEOFF 0BH, NEON 0AH: saturn_io/uart.h) that SGL's command
 * queue cannot carry (SL_DEF.H enum SmpcCommand has neither), while SGL's per-frame INTBACK (main.c's slGetStatus,
 * HWF-40) owns the SMPC. The menu's way for a raw command (slaveoff.h, menu/launcher/sshoff.h) is followed:
 *  1. slIntBackCancel(), retried a V-blank apart (it fails while SGL's SMPC semaphore is held);
 *  2. OM_ONSMPC_SETTLE V-blanks: the INTBACK in flight ends (SMPC_Manual.txt:2032-2034); one still waiting for its
 *     continue or break (SR bit 5) is broken (IREG0 bit 6, SMPC_Manual.txt:2007-2010);
 *  3. the caller's work; each command it issues waits for the issue window first (om_onsmpc_window: never within
 *     300 us of V-BLANK-IN, SMPC_Manual.txt:885-893; om_intback_wait, smpcwait.h), saturn-io's issue hook;
 *  4. slGetStatus(): SGL's INTBACK back, on every path.
 * If the cancel never succeeds the work is not run (OM_ONSMPC_E_BUSY): no raw command while SGL may issue one. */
#ifndef OM_ONSMPC_H
#define OM_ONSMPC_H

#define OM_ONSMPC_CANCEL_TRIES 4     /* slIntBackCancel attempts, a V-blank apart (slaveoff.h's) */
#define OM_ONSMPC_SETTLE       2     /* V-blanks between the cancel and the work (slaveoff.h's) */
#define OM_ONSMPC_WINDOWS      3     /* fields tried for a command's issue window (sshoff.h's) */
#define OM_ONSMPC_E_BUSY     -71     /* SGL's INTBACK could not be cancelled: nothing was run */

typedef struct {
    int  (*cancel)(void);            /* slIntBackCancel(): 0 = OK */
    void (*vblank)(void);            /* until the next V-blank (the music refilled meanwhile) */
    void (*status)(void);            /* slGetStatus(): SGL's per-frame INTBACK on again */
    int  (*pending)(void);           /* SMPC SR bit 5: an INTBACK waits for its continue or break */
    void (*brk)(void);               /* IREG0 = 40H: break it */
    int  (*window)(void);            /* om_intback_wait: 0 = inside the issue window now */
} om_onsmpc_ops;

/* steps 1-4 around work(ctx); returns work's result, or OM_ONSMPC_E_BUSY (work not run) */
int om_onsmpc_run(const om_onsmpc_ops *o, int (*work)(void *ctx), void *ctx);
/* step 3's wait, before each command: 1 = inside the window, 0 = none found in OM_ONSMPC_WINDOWS fields (not issued) */
int om_onsmpc_window(const om_onsmpc_ops *o);
#endif
