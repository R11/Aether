/* menu/host-tests/test_artonline.c -- Aether Online's cover through the menu's art loader (menu/ui/art.c, the real
 * file): om_art_want_lib loads and shows a LIBRARY.IDX entry's cover in place of the library's selection, with no
 * prefetch for the library while set; om_art_hold stops every SD command from art (no job start, read step, cancel or
 * prefetch) while a started VRAM upload still finishes. The art job (artjob.c) and the theme are faked here: the job
 * records what it was started on and how often it was stepped. VDP1 VRAM is a mapping at its cache-through address.
 * BSD-3-Clause. */
#include <sys/mman.h>
#include "th.h"
#include "art.h"
#include "artjob.h"
#include "card.h"
#include "omlayout.h"
#include "uitext.h"
#include "vdp2theme.h"

/* --- fakes: the art job, the UI pool, the theme ------------------------------------------------------------------- */
static int s_starts, s_steps, s_cancels, s_need = 2;      /* s_need: steps until a job is done */
static char s_started[256];
static int s_left;
void om_artjob_start(om_artjob *j, const om_artpak *art, const om_lib_entry *e, const char *folder_path, uint8_t *stage,
                     uint32_t cap)
{
    (void)art; (void)stage; (void)cap;
    memset(j, 0, sizeof *j);
    j->fd = -1;
    j->hero_src = OM_HERO_PAK;
    j->tall = 1;
    snprintf(s_started, sizeof s_started, "%s", e ? e->path : folder_path);
    s_starts++;
    s_left = s_need;
}
int om_artjob_step(om_artjob *j, om_art_out *out, uint32_t max_reads)
{
    (void)j; (void)out; (void)max_reads;
    s_steps++;
    return --s_left <= 0;
}
void om_artjob_cancel(om_artjob *j) { (void)j; s_cancels++; }
void om_artjob_release(void) {}
int om_ut_pool_cap(uint32_t end) { (void)end; return -1; }
static om_theme s_th;
const om_theme *om_v2_theme(void) { return &s_th; }
int om_tv_is_pal(void) { return 0; }

static om_card c;
static om_tree t;
static uint32_t frames(const om_item *sel, int n)
{   /* n menu frames of the art tick; how many of them showed no art for the wanted item */
    uint32_t loading = 0;
    while (n-- > 0) { om_art_tick(&c, &t, sel); loading += (uint32_t)om_art_loading(); }
    return loading;
}
static const char *path_of(uint32_t i)
{
    static om_lib_entry e;
    om_libidx_entry(&c.lib, i, &e);
    return e.path;
}
static int shown(void)
{
    uint32_t tex;
    int w, h, tall;
    return !om_art_loading() && om_art_hero(&tex, &w, &h, &tall) && tall;
}

int main(void)
{
    uint32_t n, s0, st0;
    uint8_t *fl = th_load(FIX("tiny.library.idx"), &n);
    om_item lib_sel = { OM_IT_GAME, 0 }, items[3] = { { OM_IT_GAME, 0 }, { OM_IT_GAME, 1 }, { OM_IT_GAME, 2 } };
    void *vram = mmap((void *)(uintptr_t)OM_CT(OM_VDP1_VRAM), 0x80000u, PROT_READ | PROT_WRITE,
                      MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
    if (vram != (void *)(uintptr_t)OM_CT(OM_VDP1_VRAM)) { printf("FAIL cannot map VDP1 VRAM\n"); return 2; }
    CHECK_INT(om_libidx_open(&c.lib, fl, n), OM_OK);
    CHECK(c.lib.count >= 3);
    c.art_rc = 1;                                          /* no ART.PAK table: the fake job does not read one */
    om_art_init();

    /* the library's selection loads as before */
    frames(&lib_sel, 40);
    CHECK_INT(s_starts, 1);
    CHECK_STR(s_started, path_of(0));
    CHECK(shown());

    /* an Online screen wants entry 1: it loads with the library's selection still on entry 0 */
    s0 = om_art_serial();
    om_art_want_lib = 2;
    frames(&lib_sel, 40);
    CHECK_INT(s_starts, 2);
    CHECK_STR(s_started, path_of(1));
    CHECK(shown());
    CHECK(om_art_serial() != s0);                          /* the view's fade-in runs for it */

    /* no prefetch for the library under an Online screen */
    s0 = (uint32_t)s_starts;
    for (n = 0; n < 60; n++) { om_art_tick(&c, &t, &lib_sel); om_art_prefetch(&c, &t, items, 3, 0); }
    CHECK_INT(s_starts, s0);

    /* hold: nothing starts while the link waits; the job starts on the first quiet frame after it */
    om_art_want_lib = 3;
    om_art_hold = 1;
    st0 = (uint32_t)s_steps;
    CHECK_INT(frames(&lib_sel, 60), 60);
    CHECK_INT(s_starts, s0);
    CHECK_INT(s_steps, st0);
    om_art_hold = 0;
    frames(&lib_sel, 1);
    CHECK_INT(s_starts, s0 + 1);
    CHECK_STR(s_started, path_of(2));
    CHECK_INT(s_steps, st0 + 1);                           /* started and stepped once in that frame */

    /* hold mid-job: no read step, no cancel when the wanted cover changes; the job goes on once quiet */
    om_art_hold = 1;
    st0 = (uint32_t)s_steps;
    om_art_want_lib = 2;                                   /* entry 1 again (cached): the hit shows, the job is kept */
    frames(&lib_sel, 30);
    CHECK_INT(s_steps, st0);
    CHECK_INT(s_cancels, 0);
    CHECK(shown());                                        /* a cache hit needs no SD command */
    om_art_want_lib = 3;
    om_art_hold = 0;
    frames(&lib_sel, 40);
    CHECK_INT(s_starts, s0 + 1);                           /* the same job finished: no second start */
    CHECK(shown());

    /* a started upload (VRAM only) finishes under hold */
    s_need = 1;
    om_art_want_lib = 1;                                   /* entry 0 is cached: shown at once */
    frames(&lib_sel, 1);
    lib_sel.idx = 0;
    om_art_want_lib = 0;
    {   /* entry 3 if the library has one, through the library's own selection */
        om_item sel3 = { OM_IT_GAME, (uint16_t)(c.lib.count > 3 ? 3 : 2) };
        uint32_t a = (uint32_t)s_starts;
        int k = 0;
        while ((uint32_t)s_starts == a && k++ < 40) om_art_tick(&c, &t, &sel3);   /* to the frame its job starts */
        om_art_hold = 1;
        frames(&sel3, 8);                                  /* the upload's 4 chunks and its entry */
        CHECK(shown());
        om_art_hold = 0;
    }

    /* an entry past the library shows no art and starts nothing */
    s0 = (uint32_t)s_starts;
    om_art_want_lib = (uint16_t)(c.lib.count + 1u);
    frames(&lib_sel, 40);
    CHECK_INT(s_starts, s0);
    {
        uint32_t tex;
        int w, h, tall;
        CHECK_INT(om_art_hero(&tex, &w, &h, &tall), 0);
    }

    /* back in the library: its selection's cover from the cache, no read */
    om_art_want_lib = 0;
    frames(&lib_sel, 2);
    CHECK_INT(s_starts, s0);
    CHECK(shown());

    printf("test_artonline: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
