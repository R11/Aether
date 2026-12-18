/* paint.h - the paint test (the diagnostics run's last step): what the link test's main.c calls. */

#ifndef PAINT_H
#define PAINT_H

#include <stdint.h>

#define PAINT_MATCH 0x5041494Eu      /* helper PAINT_MATCH: the HELLO game of the paint test */

enum { PAINT_DONE, PAINT_CUT, PAINT_LEFT, PAINT_NO_START, PAINT_NO_CALL };

/* On the helper call in control mode: HELLO on the paint test, its START, then the lockstep session to its end. me:
 * this player's auto-mash pattern. Returns PAINT_*; the call is in control mode again unless PAINT_NO_CALL. */
int paint_run(uint32_t me);

#endif
