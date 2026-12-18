/* Burning Rangers' online Versus, shared by hook.c and host_vs.c (the user's, 2026-12-16): every hit counts for the
   other seat; the first to land 3 wins; the winner is declared for 3 s on both consoles, then both return to the room.
   Both reaching 3 on one step goes on to the next hit, so there is always one winner. Simulation state: both consoles
   step it from the same hits. */

#ifndef BR_STEPS_PER_S
#error "BR_STEPS_PER_S: the game's steps per second in a mission (NOTES.md)"
#endif

#define BR_VS_TO_WIN     3
#define BR_VS_SHOW_STEPS (3 * BR_STEPS_PER_S)
#define BR_VS_PLAYING    (-2)
#define BR_VS_SHOWING    (-1)
#define BR_VS_ROOM       2

typedef struct {
    unsigned short hits[2];             /* hits each seat landed */
    signed char winner;                 /* -1 until decided */
    unsigned short shown;               /* steps the winner has been on screen */
} br_vs;

static void br_vs_new(br_vs *m)
{
    m->hits[0] = m->hits[1] = 0;
    m->winner = -1;
    m->shown = 0;
}

static int br_vs_winner(const br_vs *m)
{
    return m->winner;
}

/* One step: hit0/hit1 say seat 0/1 was hit. BR_VS_PLAYING, BR_VS_SHOWING (the winner on screen) or BR_VS_ROOM. */
static int br_vs_step(br_vs *m, int hit0, int hit1)
{
    if (m->winner >= 0)
        return ++m->shown >= BR_VS_SHOW_STEPS ? BR_VS_ROOM : BR_VS_SHOWING;
    if (hit1 && m->hits[0] < 0xFFFF)
        m->hits[0]++;
    if (hit0 && m->hits[1] < 0xFFFF)
        m->hits[1]++;
    if (m->hits[0] >= BR_VS_TO_WIN && m->hits[0] > m->hits[1])
        m->winner = 0;
    else if (m->hits[1] >= BR_VS_TO_WIN && m->hits[1] > m->hits[0])
        m->winner = 1;
    return m->winner >= 0 ? BR_VS_SHOWING : BR_VS_PLAYING;
}

/* The arena's play camera (each console's own, Bo's smooth camera: Up looks up 45 degrees) kept inside the map, one
   cell from each side and the floor: below the map the camera's free-spot search has no cells and leaves it under the
   floor, where nothing is drawn. p: x, y, z in 16.16; the map is w x h x d cells of 64 units from x 0x1000 and y, z
   0x7000 downward (the cell query 0x0603D43E). */
#define BR_VS_CELL   0x400000L
#define BR_VS_MARGIN BR_VS_CELL

static long br_vs_clamp(long v, long lo, long hi)
{
    return v < lo ? lo : v > hi ? hi : v;
}

static void br_vs_box(long *p, int w, int h, int d)
{
    p[0] = br_vs_clamp(p[0], 0x10000000L + BR_VS_MARGIN, 0x10000000L + ((long)w << 22) - BR_VS_MARGIN);
    p[1] = br_vs_clamp(p[1], 0x70000000L - ((long)h << 22) + BR_VS_MARGIN, 0x70000000L - BR_VS_MARGIN);
    p[2] = br_vs_clamp(p[2], 0x70000000L - ((long)d << 22) + BR_VS_MARGIN, 0x70000000L - BR_VS_MARGIN);
}
