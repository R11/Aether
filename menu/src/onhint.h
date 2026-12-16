/* menu/src/onhint.h -- Aether Online: the button bar for a screen state, labels and order as on the canvas.
 * BSD-3-Clause. */
#ifndef OM_ONHINT_H
#define OM_ONHINT_H
#include <stdint.h>
#include "onui.h"
enum { OM_HK_OK, OM_HK_BACK, OM_HK_C, OM_HK_X, OM_HK_Y, OM_HK_Z, OM_HK_R, OM_HK_ST };
enum { OM_HT_PLAIN, OM_HT_GREEN, OM_HT_RED, OM_HT_DIM };   /* DIM: the key does nothing yet */
typedef struct { uint8_t key, tone; const char *label; } om_hint;
uint8_t om_hints(const om_onui *u, om_hint out[7]);   /* -> how many */
#endif
