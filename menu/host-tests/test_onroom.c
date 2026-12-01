/* menu/host-tests/test_onroom.c -- Aether Online: one room's members, seats and rules. BSD-3-Clause. */
#include "th.h"
#include "onroom.h"

static const om_member *who(const om_room *r, const char *n)
{
    int i = om_room_find(r, n);
    return i < 0 ? 0 : &r->m[i];
}

static void seats_and_watchers(void)
{
    static const om_game_rules bomber = { 10, 2, 1 };   /* 10 seats, 2 to start, 1 per Saturn */
    om_room r;
    char nm[8];
    int k;
    om_room_init(&r, "GARY", &bomber, 0);
    CHECK_INT(om_room_in_room(&r), 1);
    CHECK_INT(om_member_seat(who(&r, "GARY")), 1);                /* the host starts on P1 */
    CHECK_INT(om_room_join(&r, "RUDGER", 0), OM_RR_OK);
    CHECK_INT(om_member_seat(who(&r, "RUDGER")), 2);              /* Join takes the lowest free seat */
    CHECK_INT(om_room_join(&r, "DAN", 1), OM_RR_OK);              /* Watch */
    CHECK_INT(who(&r, "DAN")->role, OM_RM_WATCHER);
    CHECK_INT(om_member_seat(who(&r, "DAN")), 0);
    CHECK_INT(om_room_players(&r), 2);
    CHECK_INT(om_room_in_room(&r), 3);
    CHECK_INT(om_room_join(&r, "DAN", 0), OM_RR_BAD);             /* already in */
    CHECK_INT(om_room_take_seat(&r, "DAN", 2), OM_RR_TAKEN);      /* RUDGER's */
    CHECK_INT(om_room_take_seat(&r, "DAN", 11), OM_RR_BAD);       /* past the game's 10 seats */
    CHECK_INT(om_room_take_seat(&r, "DAN", 6), OM_RR_OK);         /* a watcher picks a free seat */
    CHECK_INT(who(&r, "DAN")->role, OM_RM_PLAYER);
    CHECK_INT(om_room_take_seat(&r, "RUDGER", 3), OM_RR_OK);      /* one per Saturn: a player moves */
    CHECK_INT(om_member_seat_count(who(&r, "RUDGER")), 1);
    CHECK_INT(om_room_free_seat(&r), 2);
    CHECK_INT(om_room_watch(&r, "DAN"), OM_RR_OK);
    CHECK_INT(om_member_seat(who(&r, "DAN")), 0);
    CHECK_INT(om_room_set_ready(&r, "RUDGER", 1), OM_RR_OK);
    CHECK_INT(who(&r, "RUDGER")->st, OM_ST_READY);
    CHECK_INT(om_room_set_ready(&r, "DAN", 1), OM_RR_BAD);        /* watchers don't ready up */
    CHECK_INT(om_room_take_seat(&r, "RUDGER", 4), OM_RR_OK);
    CHECK_INT(who(&r, "RUDGER")->st, OM_ST_NOT_READY);            /* a seat change clears Ready */
    CHECK_INT(om_room_take_seat(&r, "NOBODY", 4), OM_RR_BAD);
    for (k = 0; om_room_in_room(&r) < 12; k++) {                  /* fill the room */
        nm[0] = 'W'; nm[1] = (char)('A' + k); nm[2] = 0;
        CHECK_INT(om_room_join(&r, nm, 0), OM_RR_OK);
    }
    CHECK_INT(om_room_players(&r), 10);                           /* seats ran out: the rest watch */
    CHECK_INT(om_room_join(&r, "LATE", 1), OM_RR_FULL);
}

static void two_per_saturn(void)
{
    static const om_game_rules multi = { 10, 2, 2 };     /* a patch with 2 players per Saturn */
    om_room r;
    om_room_init(&r, "GARY", &multi, 0);
    CHECK_INT(om_room_take_seat(&r, "GARY", 2), OM_RR_OK);        /* adds P2: GARY now has P1 and P2 */
    CHECK_INT(om_member_seat_count(who(&r, "GARY")), 2);
    CHECK_INT(om_room_take_seat(&r, "GARY", 3), OM_RR_FULL);      /* 2 per Saturn */
    CHECK_INT(om_room_players(&r), 2);                            /* PLAYERS counts seats */
    CHECK_INT(om_room_in_room(&r), 1);                            /* the room counts people */
    CHECK_INT(om_room_give_up_seat(&r, "GARY", 1), OM_RR_OK);
    CHECK_INT(om_member_seat(who(&r, "GARY")), 2);
    CHECK_INT(om_room_give_up_seat(&r, "GARY", 1), OM_RR_BAD);    /* not GARY's any more */
}

int main(void)
{
    seats_and_watchers();
    two_per_saturn();
    return th_done("test_onroom");
}
