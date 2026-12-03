/* menu/host-tests/test_onpriv.c -- private rooms (user request 2026-12-03: every room was public). New room's row 0
 * "Private room" toggles with A (On / Off) and the room is created by invite only (OM_LA_CREATE a = 1, the helper's
 * RO_CREATE a = private); inside the room the host's own place offers "Make private" / "Make public" (OM_LA_PRIVATE,
 * RO_PRIVATE); a private room refuses a join that was not invited and lets an invited player in. Symptom when RED: a
 * room created as private is open to everyone, or the host cannot close it. BSD-3-Clause. */
#include "th.h"
#include "onui.h"

static const om_ongame k_game = { "Bomberman", 1, { 10, 2, 1 }, { 0 } };

int main(void)
{
    om_onui u;
    om_room *r = &u.room;
    int i;
    om_onui_init(&u, "FARKUS");
    om_onui_set_card(&k_game, 1);
    u.sess.st = OM_SS_ONLINE;
    u.sc = OM_SC_ROOM_SETTINGS;
    u.game = 0;

    /* row 0: A toggles it; created private */
    u.sel = 0;
    CHECK_INT(u.priv, 0);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.priv, 1);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.priv, 0);
    om_onui_press(&u, OM_PK_A);
    u.sel = 2;                                             /* "Open the room" */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_ROOM);
    CHECK_INT(u.act.kind, OM_LA_CREATE);
    CHECK_INT(u.act.a, 1);                                 /* RO_CREATE a = private */
    CHECK_INT(r->priv, 1);

    /* not invited: refused; invited: in */
    CHECK_INT(om_room_join(r, "RUDGER", 0), OM_RR_PRIVATE);
    CHECK_INT(om_room_find(r, "RUDGER"), -1);
    CHECK_INT(om_room_invite(r, "FARKUS", "MAYU"), OM_RR_OK);
    CHECK_INT(om_room_join(r, "MAYU", 0), OM_RR_OK);
    i = om_room_find(r, "MAYU");
    CHECK(i >= 0 && r->m[i].role == OM_RM_PLAYER);

    /* the host's own place: "Make public", then "Make private" again, each sent to the helper */
    memset(&u.act, 0, sizeof u.act);
    u.sel = 0;                                             /* seat P1: ours */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_ROOM_ACT);
    CHECK_INT(u.acts[u.n_acts - 1], OM_RA_PUBLIC);
    CHECK_STR(om_onui_ra_name(OM_RA_PUBLIC), "Make public");
    u.dl_sel = (uint8_t)(u.n_acts - 1);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.act.kind, OM_LA_PRIVATE);
    CHECK_INT(u.act.a, 0);
    CHECK_INT(r->priv, 0);
    CHECK_INT(om_room_join(r, "RUDGER", 0), OM_RR_OK);     /* open now */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.acts[u.n_acts - 1], OM_RA_PRIVATE);
    CHECK_STR(om_onui_ra_name(OM_RA_PRIVATE), "Make private");
    u.dl_sel = (uint8_t)(u.n_acts - 1);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.act.a, 1);
    CHECK_INT(r->priv, 1);

    /* a guest's own place has no such action */
    u.is_host = 0;
    u.dl = OM_DL_NONE;
    strcpy(u.me, "MAYU");
    u.sel = 1;
    om_onui_press(&u, OM_PK_A);
    for (i = 0; i < u.n_acts; i++) CHECK(u.acts[i] != OM_RA_PRIVATE && u.acts[i] != OM_RA_PUBLIC);
    return th_done("test_onpriv");
}
