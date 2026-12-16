/* menu/src/onlink_fake.c -- see onlink_fake.h. BSD-3-Clause. */
#include "onlink_fake.h"
#include <string.h>

void om_lfake_init(om_lfake *f) { memset(f, 0, sizeof *f); }

int om_lfake_push(om_lfake *f, const om_lev *e)
{
    if (f->n >= OM_LFAKE_MAX) return -1;
    f->q[(f->head + f->n) % OM_LFAKE_MAX] = *e;
    f->n++;
    return 0;
}

int om_lfake_pop(om_lfake *f, om_lev *e)
{
    if (!f->n) return 0;
    *e = f->q[f->head];
    f->head = (uint8_t)((f->head + 1) % OM_LFAKE_MAX);
    f->n--;
    return 1;
}
