/* menu/app/online.h -- the menu's side of Aether Online (onabi.h): ONLINE.BIN read from the menu's own disc image into
 * OM_LW_ONLINE, checked against the CRC-32 tools/sbuild.py patched into om_online_crc. BSD-3-Clause. */
#ifndef OM_ONLINE_H
#define OM_ONLINE_H
#include <stdint.h>
#include "onabi.h"

#define OM_ON_CRC_UNSET 0x4F4E4C21u       /* "ONL!": om_online_crc before tools/sbuild.py patches it */
extern volatile uint32_t om_online_crc;    /* patched by tools/sbuild.py: CRC-32 of this build's ONLINE.BIN */
#endif
