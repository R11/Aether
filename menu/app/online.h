/* menu/app/online.h -- the menu's side of Aether Online (onabi.h): ONLINE.BIN read from the menu's own disc image into
 * OM_LW_ONLINE, checked against the CRC-32 tools/sbuild.py patched into om_online_crc, then called through its header.
 * Its window is its own (omlayout.h), so a loaded copy stays while the library runs; only a launch overwrites it.
 * BSD-3-Clause. */
#ifndef OM_ONLINE_H
#define OM_ONLINE_H
#include <stdint.h>
#include "onabi.h"

#define OM_ON_CRC_UNSET 0x4F4E4C21u       /* "ONL!": om_online_crc before tools/sbuild.py patches it */
extern volatile uint32_t om_online_crc;    /* patched by tools/sbuild.py: CRC-32 of this build's ONLINE.BIN */

/* ONLINE.BIN loaded (unless the copy in OM_LW_ONLINE is intact), .bss zeroed, init called. scratch: 4-aligned,
 * >= 8 KB (the disc's directory; the card-scan work area). 0, or < 0: popup.h OM_POP_E_NONE / OM_POP_E_BUILD, an rc,
 * or init's. Once open it stays open (om_online_reload after a launch). */
int om_online_open(uint8_t *scratch);
uint32_t om_online_flags(void);            /* OM_ON_F_* of the last tick or press; 0 when not open */
uint32_t om_online_tick(uint32_t frame);   /* every frame while OM_ON_F_ON */
uint32_t om_online_press(uint16_t press, uint16_t rep);   /* OM_ON_KEY_ROW: A on the Online row (opens it first) */
void om_online_draw(const om_style *s, uint16_t vis, uint32_t frame, uint32_t fps);   /* while OM_ON_F_SCREEN; s: the
                                                     * theme; fps as om_pop_req.fps (0: Animations Off) */
const char *om_online_badge(void);         /* the Online row's line ("OFF" when not open) */
/* a game or tool (onsess.h OM_LK_*) about to start, before LAUNCHER.BIN's body (and any SD read) is read: OM_ON_F_LAUNCH
 * set = go (online, the overlay's prelaunch is done: LOADING, the UART quiet, the call kept; onabi.h); clear = Online
 * asks "Disconnect to play this?" (OM_ON_F_SCREEN): the menu waits for the answer, then asks again if Online is off
 * (its A hung up) */
uint32_t om_online_launch(uint8_t kind);
/* after a failed launch: the overlay in OM_LW_ONLINE may be gone; if it was open it is read and started again */
int om_online_reload(uint8_t *scratch);
#endif
