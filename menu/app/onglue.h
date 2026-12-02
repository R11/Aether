/* menu/app/onglue.h -- Aether Online's link (in ONLINE.BIN): R11's switchboard client (online/sbc.c) driven for the
 * screens (menu/src/onui.c). Connecting: the modem, the call to the helper's code, HELLO (caps 0x35F, title
 * "AETHER"), SET_NAME; then a POLL at least every 2 s. STATE / ROOMS / ROOM / LOAD become onui events, onui's requests
 * (om_onui.act) become ROOM_DO calls. Portable: the modem side is the om_nh_* calls (onnet.c on the Saturn, fakes
 * in menu/host-tests/test_onnet.c). HELLO, POLL, ROOMS and ROOM wait one try (1 s) at most a call
 * (sbc_step: an unanswered HELLO or POLL is resent next frame with its seq); a press's request (SET_NAME, ROOM_DO,
 * BYE) and the launch's LOADING keep R11's tries in one call. A reply is read as it streams in, so a request holds
 * the frame for its round trip: the UART is polled (16-byte FIFO, ~11 ms at 14,400 bps), the menu's frame would
 * overrun it.
 * BSD-3-Clause. */
#ifndef OM_ONGLUE_H
#define OM_ONGLUE_H
#include <stdint.h>
#include "sbc.h"
#include "onui.h"

#define OM_GLUE_CODE   "199469"             /* the helper's number (netlink_config.ini [server:199469]) */
#define OM_GLUE_CAPS   (SB_CAPS | SB_CAP_LOADS_DISCS | SB_CAP_ROOMS)   /* 0x35F: a menu client that shows rooms */
#define OM_GLUE_TITLE  "AETHER"
#define OM_GLUE_DIAL_S 30u                  /* the call's time limit, s */
#define OM_GLUE_POLL   90u                  /* frames between POLLs: under 2 s at 50 and 60 Hz */
#define OM_GLUE_MISSES 3u                   /* unanswered POLLs in a row: the link is lost */

/* the modem (onnet.c): 0 found and its UART set up, < 0 none; the call: AT, ATZ, then the XBAND profile's init and
 * dial (OM_GLUE_DIAL_S), stepped once a frame: 0 calling, 1 up (data mode), < 0 failed; hang up and let the UART go */
int om_nh_modem(void);
int om_nh_dial_begin(void);
int om_nh_dial_step(void);
void om_nh_hangup(void);
int om_nh_handover(void);                   /* the UART quiet and let go, the call left up for the game: 1 = up */

enum { OM_GS_OFF, OM_GS_MODEM, OM_GS_DIAL, OM_GS_CALLING, OM_GS_HELLO, OM_GS_NAME, OM_GS_ONLINE };
typedef struct {
    uint8_t st, again, tries, misses;       /* again: reconnecting (RECONNECTED, not the checklist) */
    uint8_t rtt;                            /* the last POLL's round trip in frames (Connection test) */
    uint8_t page, have, rooms_gen, room_gen, inv_handle, n_inv;
    uint8_t inv[SB_MAX_ROOMS];              /* the rooms whose invite was announced */
    uint32_t next_poll;
    const uint32_t *ids;                    /* the card's game rows' ids (om_glue_set_games); NULL: the row */
    uint8_t n_ids;
    sb_state_t state;
    sb_rooms_t rooms;
    sb_room_t room;
    sb_load_t load;                         /* the last LOAD (the game to mount) */
} om_glue;

void om_glue_init(om_glue *g);
void om_glue_set_games(om_glue *g, const uint32_t *ids, uint8_t n);
/* once a frame: the press's request (u->act, then cleared), then the link's next step */
void om_glue_step(om_glue *g, om_onui *u, uint32_t frame);
uint8_t om_glue_players(const om_glue *g);  /* online, as the helper counts them */
/* before LAUNCHER.BIN's body is read (plan Task 7): LOADING for the game starting (the helper's LOAD, else our
 * room's; none: no LOADING), then the UART let go with the call up (om_nh_handover); the link is off after it.
 * *game: the LOADING game (0: none). 1: a call was left up */
int om_glue_prelaunch(om_glue *g, uint32_t *game);
/* sbc's ROOM as onui's room: names, seats (0-based there, 1-based here), watchers and their place in the wait line,
 * the invited, the host; the game's min players / per-Saturn kept from r */
void om_glue_room_of(const sb_room_t *s, om_room *r);
#endif
