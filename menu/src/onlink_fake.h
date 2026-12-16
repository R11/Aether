/* menu/src/onlink_fake.h -- Aether Online: a scripted queue of link events, for tests and the fake build.
 * BSD-3-Clause. */
#ifndef OM_ONLINK_FAKE_H
#define OM_ONLINK_FAKE_H
#include "onlink.h"
#define OM_LFAKE_MAX 32
typedef struct { om_lev q[OM_LFAKE_MAX]; uint8_t head, n; } om_lfake;
void om_lfake_init(om_lfake *f);
int om_lfake_push(om_lfake *f, const om_lev *e);   /* 0, or -1 when full */
int om_lfake_pop(om_lfake *f, om_lev *e);          /* 1 and *e, or 0 when empty */
#endif
