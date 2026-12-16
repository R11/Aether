/* menu/src/onsmpc.c -- see onsmpc.h. BSD-3-Clause. */
#include "onsmpc.h"

int om_onsmpc_run(const om_onsmpc_ops *o, int (*work)(void *ctx), void *ctx)
{
    int i, rc = OM_ONSMPC_E_BUSY;
    for (i = 0; i < OM_ONSMPC_CANCEL_TRIES; i++) {             /* 1. SGL's INTBACK off */
        if (i) o->vblank();
        if (o->cancel() == 0) break;
    }
    if (i < OM_ONSMPC_CANCEL_TRIES) {
        for (i = 0; i < OM_ONSMPC_SETTLE; i++) o->vblank();     /* 2. the one in flight ends */
        if (o->pending()) o->brk();
        rc = work(ctx);                                         /* 3. */
    }
    o->status();                                                /* 4. on every path */
    return rc;
}

int om_onsmpc_window(const om_onsmpc_ops *o)
{
    int w;
    for (w = 0; w < OM_ONSMPC_WINDOWS; w++)
        if (o->window() == 0) return 1;
    return 0;
}
