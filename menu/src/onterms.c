/* menu/src/onterms.c -- see onterms.h. BSD-3-Clause. */
#include "onterms.h"
#include <string.h>

static const om_term k_terms[] = {
    { "Lobby", "Where you land online. Rooms left, free players right." },
    { "Room", "Up to 12 people. The game sets how many play; the rest watch." },
    { "Host", "Picks the game, starts and ends it, can remove players." },
    { "Seat", "A player slot in this game. Pick your own with Y." },
    { "Ready", "Set to start." },
    { "Watching", "In the room, not playing this game. Needs the game." },
    { "Private", "Invite only." },
    { "Ping", "Time for a press to reach a player and back. Lower is better." },
    { "Bars", "Link quality: 3 good, 1 laggy." },
    { "Input delay", "Frames each press waits so every Saturn stays in step." },
    { "Adaptive delay", "Rises when a link slows, falls slowly when it is steady." },
    { "Fixed delay", "Measured in the first minute of a game, then kept." },
    { "Delay at breaks", "Changes only when play pauses, like between rounds." },
    { "Host's save", "The game uses the host's save. Yours isn't touched." },
    { "Other version", "Your online version doesn't match the host's." },
    { "End for all", "Host's A+B+C+Start ends the game for everyone." },
    { "Leave", "Anyone else's A+B+C+Start leaves. The game goes on." },
    { "Idle", "A dropped player's character stands still." },
    { "Online version", "A game patched for online play." },
    { "Classic games", "Patched NetLink / XBAND games, for players not on Aether." },
};

uint8_t om_term_count(void) { return (uint8_t)(sizeof k_terms / sizeof k_terms[0]); }

const om_term *om_term_at(uint8_t i) { return i < om_term_count() ? &k_terms[i] : 0; }

const char *om_term_line(const char *term)
{
    uint8_t i;
    for (i = 0; i < om_term_count(); i++)
        if (!strcmp(k_terms[i].term, term)) return k_terms[i].line;
    return "";
}
