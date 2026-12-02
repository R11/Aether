/* menu/host-tests/test_onterms.c -- Aether Online: the help terms. BSD-3-Clause. */
#include "th.h"
#include "onterms.h"

int main(void)
{
    uint8_t i;
    CHECK_INT(om_term_count(), 20);
    CHECK_STR(om_term_at(0)->term, "Lobby");
    CHECK(om_term_at(20) == 0);
    CHECK_STR(om_term_line("Fixed delay"), "Measured in the first minute of a game, then kept.");
    CHECK_STR(om_term_line("Watching"), "In the room, not playing this game. Needs the game.");
    CHECK_STR(om_term_line("Seat"), "A player slot in this game. Pick your own with Y.");
    CHECK_STR(om_term_line("Relayed"), "");                 /* no relay: never a term */
    for (i = 0; i < om_term_count(); i++) {
        CHECK(strlen(om_term_at(i)->line) <= 64);           /* one line on a 320-wide screen */
        CHECK(strstr(om_term_at(i)->line, "helper") == 0);  /* never named in the UI */
    }
    return th_done("test_onterms");
}
