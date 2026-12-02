/* menu/src/onui.h -- Aether Online: the screens as a portable state machine (canvas F1-F11 + Glossary): which screen
 * shows, what is highlighted, the open dialog, and what each press does, driven by onroom / onver / onsess / onterms
 * and the link's events. The view draws it (no drawing here). BSD-3-Clause. */
#ifndef OM_ONUI_H
#define OM_ONUI_H
#include <stdint.h>
#include "onroom.h"
#include "onsess.h"
#include "onlink.h"

enum { OM_SC_LIBRARY, OM_SC_CONNECT, OM_SC_NAME, OM_SC_LOBBY, OM_SC_PLAYERS, OM_SC_PLAYER, OM_SC_ROOMS,
       OM_SC_PICK_GAME, OM_SC_PICK_VERSION, OM_SC_ROOM_SETTINGS, OM_SC_ROOM, OM_SC_CLASSIC, OM_SC_SETTINGS,
       OM_SC_TERMS };
enum { OM_DL_NONE, OM_DL_GO_ONLINE, OM_DL_DISCONNECT, OM_DL_DISCONNECT_TO_PLAY, OM_DL_INVITE, OM_DL_JOIN,
       OM_DL_CANT_JOIN, OM_DL_LEAVE_ROOM, OM_DL_HELP, OM_DL_NAME_TAKEN, OM_DL_RECONNECT_FAILED };
enum { OM_PK_A = 1, OM_PK_B = 2, OM_PK_C = 4, OM_PK_X = 8, OM_PK_Y = 16, OM_PK_Z = 32, OM_PK_R = 64,
       OM_PK_ST = 128, OM_PK_UP = 256, OM_PK_DOWN = 512, OM_PK_LEFT = 1024, OM_PK_RIGHT = 2048 };
#define OM_ONUI_BLANK ' '                  /* the name editor's empty place: trailing ones are dropped, inner ones refused */

typedef struct om_onui {
    uint8_t sc, dl, dl_sel, sel, badge;   /* badge: invites waiting (the library's Online row) */
    om_sess sess;
    om_room room;
    char me[OM_NAME_MAX + 1];
    uint8_t is_host;
    const char *dl_title, *dl_line;        /* the open dialog's words (constants) */
    uint8_t check_step;                    /* OM_STEP_* reached while connecting */
    uint8_t game;                          /* the card row picked for a new room */
    char inv[OM_NAME_MAX + 1];             /* the room (its host) of the invite waiting */
    om_lact act;                           /* the press's request for the link (OM_LA_NONE: none); the glue clears it */
    char edit[OM_NAME_MAX + 1];            /* the name editor (OM_SC_NAME): Up / Down change the letter at cur through
                                            * A-Z 0-9 _ and a blank, Left / Right move; Right past the end adds a blank,
                                            * Left off a trailing blank drops it; A takes it when om_name_valid */
    uint8_t cur;
} om_onui;

/* the card's online games; ver: the versions' names (NULL: "Version n") */
typedef struct { const char *title; uint8_t versions; om_game_rules g; const char *ver[3]; } om_ongame;
void om_onui_set_card(const om_ongame *games, uint8_t n);
const om_ongame *om_onui_card(uint8_t *n);   /* what om_onui_set_card gave (NULL, 0: none) */

void om_onui_init(om_onui *u, const char *name);   /* "" = first time online (adds the name step) */
void om_onui_press(om_onui *u, uint16_t pk);
void om_onui_event(om_onui *u, const om_lev *e);
int om_onui_launch(om_onui *u, uint8_t kind);       /* OM_LK_*: 1 = may launch now, 0 = a dialog is shown */
#endif
