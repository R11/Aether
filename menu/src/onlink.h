/* menu/src/onlink.h -- Aether Online: the events a link delivers to the screens (onui). The real link (sbhelper over
 * the modem call) and the scripted fake (onlink_fake) both produce these. BSD-3-Clause. */
#ifndef OM_ONLINK_H
#define OM_ONLINK_H
#include <stdint.h>
enum { OM_LE_NONE, OM_LE_STEP_OK, OM_LE_STEP_FAIL, OM_LE_NAME_TAKEN, OM_LE_INVITE, OM_LE_ROOM, OM_LE_START,
       OM_LE_BACK, OM_LE_LINK_LOST, OM_LE_RECONNECTED };
enum { OM_STEP_MODEM, OM_STEP_PC, OM_STEP_LOBBY, OM_STEP_NAME };
typedef struct { uint8_t kind, step; char who[13]; char room[13]; } om_lev;   /* who = inviter, room = its host */
#endif
