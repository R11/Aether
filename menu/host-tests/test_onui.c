/* menu/host-tests/test_onui.c -- Aether Online: the screen flow against the canvas. BSD-3-Clause. */
#include "th.h"
#include "onui.h"
#include "onlink.h"
#include "onlink_fake.h"

static void ev(om_onui *u, uint8_t kind, uint8_t step)
{
    om_lev e;
    memset(&e, 0, sizeof e);
    e.kind = kind; e.step = step;
    om_onui_event(u, &e);
}

static const om_ongame k_card[] = {
    { "Bomberman", 1, { 10, 2, 1 }, { 0 } },
    { "Sega Rally Plus", 2, { 2, 2, 1 }, { "USA", "Japan", 0 } },
};

static void go_online(void)
{
    om_onui u;
    om_onui_init(&u, "");                                         /* first time: no name yet */
    CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.sel, 0);          /* F1.1: the Online row is first */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_GO_ONLINE);                             /* F1.2 "Go online?" */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    CHECK_INT(u.sc, OM_SC_NAME);                                  /* F1.4: first time only */
    ev(&u, OM_LE_NAME_TAKEN, 0);
    CHECK_INT(u.dl, OM_DL_NAME_TAKEN);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_NAME);
    ev(&u, OM_LE_STEP_OK, OM_STEP_NAME);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.st, OM_SS_ONLINE);   /* F1.5 */
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.sess.st, OM_SS_ONLINE); /* F2.b5: B = library, still online */
    CHECK_INT(om_onui_launch(&u, OM_LK_NORMAL), 0);
    CHECK_INT(u.dl, OM_DL_DISCONNECT_TO_PLAY);                    /* F2.b8 */
    om_onui_press(&u, OM_PK_B);                                    /* Cancel */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    u.sel = 0; om_onui_press(&u, OM_PK_A);                         /* the Online row while online: the Lobby */
    CHECK_INT(u.sc, OM_SC_LOBBY);
    om_onui_press(&u, OM_PK_C);
    CHECK_INT(u.dl, OM_DL_DISCONNECT);                            /* F2.b6 */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.sess.st, OM_SS_OFF);    /* F2.b7 */
    om_onui_init(&u, "GARY");                                     /* named: no name step; a failed step */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_FAIL, OM_STEP_PC);
    CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(u.check_step, OM_STEP_PC); CHECK_INT(u.sess.st, OM_SS_OFF);
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_LIBRARY);                               /* F1.b2: back, offline */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_B);  /* cancel while connecting */
    CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.sess.st, OM_SS_OFF);    /* F1.b3 */
    CHECK_INT(om_onui_launch(&u, OM_LK_CLASSIC), 1);              /* offline: a classic game launches */
}

static void rooms(void)
{
    om_onui u;
    om_onui_set_card(k_card, 2);
    om_onui_init(&u, "GARY");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    CHECK_INT(u.sc, OM_SC_LOBBY);
    u.sel = 0; om_onui_press(&u, OM_PK_A);                         /* "Create a room" */
    CHECK_INT(u.sc, OM_SC_PICK_GAME);
    om_onui_press(&u, OM_PK_A);                                    /* a game with one version: no version step */
    CHECK_INT(u.sc, OM_SC_ROOM_SETTINGS);
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_PICK_GAME);
    u.sel = 1; om_onui_press(&u, OM_PK_A);                         /* row 1 = a game with 2 versions (test card) */
    CHECK_INT(u.sc, OM_SC_PICK_VERSION);                           /* F4.2 */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_ST);       /* pick, then Start = open the room */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1); CHECK_INT(u.sess.in_room, 1);
    CHECK_STR(om_room_host(&u.room), "GARY");
    om_onui_press(&u, OM_PK_X);
    CHECK_INT(u.sc, OM_SC_PLAYERS);                                /* host X = Invite: the player list */
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_ROOM);
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.dl, OM_DL_LEAVE_ROOM);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.in_room, 0);
}

static void events(void)
{
    om_onui u;
    om_lev e;
    om_onui_init(&u, "GARY");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    om_onui_press(&u, OM_PK_B);                                    /* in the library, online */
    memset(&e, 0, sizeof e); e.kind = OM_LE_INVITE; strcpy(e.who, "RUDGER"); strcpy(e.room, "RUDGER");
    om_onui_event(&u, &e);
    CHECK_INT(u.badge, 1); CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.dl, OM_DL_NONE);   /* F6.1: toast + badge only */
    u.sel = 0; om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_INVITE);                                 /* F6.2 from the Online row */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.badge, 0); CHECK_INT(u.is_host, 0);
    om_onui_press(&u, OM_PK_R);
    CHECK_INT(u.dl, OM_DL_HELP); CHECK(u.dl_line && u.dl_line[0]);  /* Glossary G.1: a term line */
    om_onui_press(&u, OM_PK_R);
    CHECK_INT(u.dl, OM_DL_NONE);
    ev(&u, OM_LE_LINK_LOST, 0);
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING); CHECK_INT(u.sc, OM_SC_ROOM);   /* F9.b2: seat held */
    ev(&u, OM_LE_RECONNECTED, 0);
    CHECK_INT(u.sess.st, OM_SS_ONLINE);
    ev(&u, OM_LE_LINK_LOST, 0);
    { int k; for (k = 0; k < OM_RECONNECT_TRIES; k++) ev(&u, OM_LE_STEP_FAIL, OM_STEP_LOBBY); }
    CHECK_INT(u.sess.st, OM_SS_OFF); CHECK_INT(u.sc, OM_SC_LIBRARY);   /* F9.b3: offline, main menu */
}

static void fake_link(void)
{
    om_lfake f;
    om_lev e, out;
    int k;
    om_lfake_init(&f);
    CHECK_INT(om_lfake_pop(&f, &out), 0);                         /* empty */
    memset(&e, 0, sizeof e);
    for (k = 0; k < OM_LFAKE_MAX; k++) { e.step = (uint8_t)k; CHECK_INT(om_lfake_push(&f, &e), 0); }
    CHECK_INT(om_lfake_push(&f, &e), -1);                          /* full */
    CHECK_INT(om_lfake_pop(&f, &out), 1);
    CHECK_INT(out.step, 0);                                        /* first in, first out */
    CHECK_INT(om_lfake_push(&f, &e), 0);                           /* wraps */
    for (k = 1; k < OM_LFAKE_MAX; k++) { om_lfake_pop(&f, &out); CHECK_INT(out.step, k); }
}

/* plan (Saturn) Task 5: each press that means a link request leaves it in u.act (one slot, taken by the glue) */
static void act_is(om_onui *u, uint8_t kind, uint8_t a, uint32_t b)
{
    CHECK_INT(u->act.kind, kind); CHECK_INT(u->act.a, a); CHECK_INT(u->act.b, b);
    memset(&u->act, 0, sizeof u->act);
}

static void actions(void)
{
    om_onui u;
    om_lev e;
    om_onui_set_card(k_card, 2);
    om_onui_init(&u, "GARY");
    CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);     /* "Go online?" only */
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_CONNECT, 0, 0);
    om_onui_press(&u, OM_PK_B); act_is(&u, OM_LA_DISCONNECT, 0, 0);   /* cancel while connecting */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_CONNECT, 0, 0);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    CHECK_INT(u.sc, OM_SC_LOBBY);
    u.sel = 0; om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);   /* the game list */
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);     /* Bomberman: its settings */
    om_onui_press(&u, OM_PK_ST); act_is(&u, OM_LA_CREATE, 0, 0);  /* the room opens: card row 0, public */
    om_onui_press(&u, OM_PK_ST); act_is(&u, OM_LA_START, 0, 0);   /* host Start */
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_LEAVE, 0, 0);
    CHECK_INT(u.sc, OM_SC_LOBBY);
    memset(&e, 0, sizeof e); e.kind = OM_LE_INVITE; strcpy(e.who, "RUDGER"); strcpy(e.room, "RUDGER");
    om_onui_event(&u, &e);
    CHECK_INT(u.dl, OM_DL_INVITE);
    om_onui_press(&u, OM_PK_B); act_is(&u, OM_LA_ANSWER, 0, 0);   /* Decline */
    om_onui_event(&u, &e);
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_ANSWER, 0, 1);   /* Accept: a guest in RUDGER's room */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 0);
    om_onui_press(&u, OM_PK_X); act_is(&u, OM_LA_SEAT, OM_LA_SEAT_NONE, 0);   /* Watch */
    om_onui_press(&u, OM_PK_Y); act_is(&u, OM_LA_SEAT, 1, 0);     /* Seat: the first free one, P2 (0-based 1) */
    CHECK_INT(om_member_seat(&u.room.m[om_room_find(&u.room, "GARY")]), 2);
    om_onui_press(&u, OM_PK_X);
    u.room.g.seats = 2;                                            /* a 2-seat game (OM_LE_ROOM sets the rules) */
    om_room_join(&u.room, "MAYU", 0);                              /* both seats taken now */
    CHECK_INT(om_room_free_seat(&u.room), 0);
    memset(&u.act, 0, sizeof u.act);
    om_onui_press(&u, OM_PK_Y); act_is(&u, OM_LA_WAIT, 0, 0);     /* no free seat: the wait line (ROOM_DO 17) */
    om_onui_press(&u, OM_PK_Y); act_is(&u, OM_LA_UNWAIT, 0, 0);   /* again: out of it (18) */
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_LEAVE, 0, 0);
    om_onui_press(&u, OM_PK_C); om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_DISCONNECT, 0, 0);
    CHECK_INT(u.sess.st, OM_SS_OFF);
}

static void presses(om_onui *u, uint16_t pk, int n) { while (n--) om_onui_press(u, pk); }

/* Task 6: the name editor (Up / Down letter, Left / Right move, A done), Try again after a failed step, and A on the
 * room settings' "Open the room" row */
static void editor(void)
{
    om_onui u;
    om_onui_set_card(k_card, 2);
    om_onui_init(&u, "");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    CHECK_INT(u.sc, OM_SC_NAME); CHECK_STR(u.edit, "A"); CHECK_INT(u.cur, 0);
    u.act.kind = OM_LA_NONE;
    presses(&u, OM_PK_UP, 6);                                     /* A -> G */
    om_onui_press(&u, OM_PK_RIGHT); CHECK_STR(u.edit, "G "); CHECK_INT(u.cur, 1);
    om_onui_press(&u, OM_PK_UP); CHECK_STR(u.edit, "GA");         /* the blank, then A */
    om_onui_press(&u, OM_PK_RIGHT); presses(&u, OM_PK_UP, 18); CHECK_STR(u.edit, "GAR");
    om_onui_press(&u, OM_PK_RIGHT); presses(&u, OM_PK_DOWN, 13); CHECK_STR(u.edit, "GARY");   /* down: _, 9..0, Z, Y */
    om_onui_press(&u, OM_PK_RIGHT); CHECK_STR(u.edit, "GARY "); CHECK_INT(u.cur, 4);
    om_onui_press(&u, OM_PK_LEFT); CHECK_STR(u.edit, "GARY"); CHECK_INT(u.cur, 3);   /* a trailing blank dropped */
    om_onui_press(&u, OM_PK_LEFT); CHECK_STR(u.edit, "GARY"); CHECK_INT(u.cur, 2);   /* a letter stays */
    CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_A);
    CHECK_STR(u.me, "GARY"); CHECK_INT(u.act.kind, OM_LA_NAME);
    ev(&u, OM_LE_STEP_OK, OM_STEP_NAME);
    CHECK_INT(u.sc, OM_SC_LOBBY);
    om_onui_init(&u, "");                                         /* a blank first place: A refuses it */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    u.act.kind = OM_LA_NONE;
    om_onui_press(&u, OM_PK_DOWN); CHECK_STR(u.edit, " ");
    om_onui_press(&u, OM_PK_A); CHECK_STR(u.me, ""); CHECK_INT(u.act.kind, OM_LA_NONE);
    presses(&u, OM_PK_RIGHT, 20); CHECK_INT((int)strlen(u.edit), 12);   /* 12 places at most */
    om_onui_init(&u, "GARY");                                     /* a failed step: A tries again */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_FAIL, OM_STEP_MODEM);
    CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(u.sess.st, OM_SS_OFF);
    u.act.kind = OM_LA_NONE;
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sess.st, OM_SS_CONNECTING); CHECK_INT(u.act.kind, OM_LA_CONNECT); CHECK_INT(u.check_step, OM_STEP_MODEM);
    om_onui_press(&u, OM_PK_A);                                   /* while connecting A does nothing */
    CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    u.sel = 0; om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);   /* Create a room, Bomberman */
    CHECK_INT(u.sc, OM_SC_ROOM_SETTINGS);
    u.sel = 1; om_onui_press(&u, OM_PK_A); CHECK_INT(u.sc, OM_SC_ROOM_SETTINGS);
    u.sel = 2; om_onui_press(&u, OM_PK_A);                        /* "Open the room" */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1);
}

int main(void)
{
    editor();
    fake_link();
    go_online();
    rooms();
    events();
    actions();
    return th_done("test_onui");
}
