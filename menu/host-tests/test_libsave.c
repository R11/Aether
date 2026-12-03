/* menu/host-tests/test_libsave.c -- the menu keeps its scan's index (user report 2026-12-02: games added or removed
 * since the Card Manager last wrote /aether/LIBRARY.IDX made every start-up slow -- the menu rescanned the card on each
 * boot, as it never wrote an index itself, until the card was indexed again on the PC). The scan's index is written as
 * /aether/LIBSCAN.IDX and read when LIBRARY.IDX is stale or missing; LIBRARY.IDX is never written by the menu (the Card
 * Manager's renamed titles live only there, and its "new games on the card" check reads it).
 * The REAL om_card_load (card.c, satfs.c, sd.c, sdwrite.c) over fake_satiator.c, on contract/fixtures/scan_tree.json
 * written out as a card: its scan_tree.library.idx is what the Card Manager writes for that tree (CardScannerTests
 * Scan_of_scan_tree_writes_exactly_the_golden_library_idx), so the menu's LIBSCAN.IDX is compared with it byte for byte
 * (the build date aside: the menu writes 0). The next start-up reads it with no scan (one root listing, for the
 * fingerprint). BSD-3-Clause. */
#include <sys/stat.h>
#include <unistd.h>
#include "th.h"
#include "card.h"
#include "libidx.h"
#include "satiator.h"
#include "sd.h"
#include "sdwrite.h"
#include "cases.inc"

extern uint64_t fake_us;
extern int fake_paths, fake_c_opendir, fake_c_write;
extern int fake_fail_op, fake_fail_skip, fake_fail_times, fake_fail_rc;
static uint8_t gdb[300000], art[140000], lib[220000] __attribute__((aligned(4))), vrt[16384];
static om_scan_work work;
static char root[] = "/tmp/omsat_libsave_XXXXXX";
static int lines;

static void st(void *ctx, const char *line) { (void)ctx; (void)line; lines++; }

static void put(const char *rel, const void *data, uint32_t n)
{
    char p[600];
    FILE *f;
    snprintf(p, sizeof p, "%s/%s", root, rel);
    f = fopen(p, "wb");
    if (n) fwrite(data, 1, n, f);
    fclose(f);
}

static uint8_t *get(const char *rel, uint32_t *n)
{
    char p[600];
    snprintf(p, sizeof p, "%s/%s", root, rel);
    return th_load(p, n);
}

static int exists(const char *rel)
{
    char p[600];
    struct stat sb;
    snprintf(p, sizeof p, "%s/%s", root, rel);
    return stat(p, &sb) == 0;
}

static void field(uint8_t *b, int off, int n, const char *s)
{
    size_t k = strlen(s);
    memcpy(b + off, s, k < (size_t)n ? k : (size_t)n);
}

static void sysid_file(const char *rel, int i)
{   /* the same bytes as test_scan.c's f_sysid (omsat.iphdr.make_system_id) */
    uint8_t b[2048];
    memset(b, ' ', 0xD0); memset(b + 0xD0, 0, sizeof b - 0xD0);
    field(b, 0, 16, "SEGA SEGASATURN ");
    field(b, 0x20, 10, ST_SYS[i].product); field(b, 0x38, 8, ST_SYS[i].device);
    field(b, 0x40, 10, ST_SYS[i].area); field(b, 0x60, 112, ST_SYS[i].title);
    put(rel, b, sizeof b);
}

/* scan_tree.json as a card on disk: its folders and files; each image with a System ID gets those bytes, a .cue its FILE
 * lines (ST_CUES; a cue the fixture gives none reads its System ID from "<name>.bin", not an image), the cue's first FILE
 * the cue's System ID */
static void make_card(void)
{
    char p[600], rel[400];
    uint32_t i, k, s;
    for (i = 0; i < ST_NDIRS; i++) {
        if (ST_DIRS[i].path[0]) { snprintf(p, sizeof p, "%s/%s", root, ST_DIRS[i].path); mkdir(p, 0755); }
        for (k = 0; k < ST_DIRS[i].nf; k++) {
            snprintf(rel, sizeof rel, "%s%s%s", ST_DIRS[i].path, ST_DIRS[i].path[0] ? "/" : "", ST_DIRS[i].files[k]);
            put(rel, "x", 1);
        }
    }
    for (s = 0; s < ST_NSYS; s++) {
        const char *path = ST_SYS[s].path;
        size_t n = strlen(path);
        if (n > 4 && !strcmp(path + n - 4, ".cue")) {
            char text[600] = "", dir[400], track[400];
            const char *sl = strrchr(path, '/');
            size_t dl = sl ? (size_t)(sl - path) + 1 : 0;
            int found = 0;
            memcpy(dir, path, dl); dir[dl] = 0;
            for (i = 0; i < ST_NCUES; i++)
                if (!strcmp(ST_CUES[i].path, path)) {
                    found = 1;
                    for (k = 0; k < ST_CUES[i].n; k++) {
                        strcat(text, "FILE \""); strcat(text, ST_CUES[i].names[k]); strcat(text, "\" BINARY\r\n");
                    }
                    snprintf(track, sizeof track, "%s%s", dir, ST_CUES[i].names[0]);
                }
            if (!found) {                    /* Homebrew/autoboot.cue: no FILE names in the fixture */
                snprintf(track, sizeof track, "%.*s.bin", (int)(n - 4), path);
                strcat(text, "FILE \""); strcat(text, strrchr(track, '/') + 1); strcat(text, "\" BINARY\r\n");
            }
            strcat(text, "  TRACK 01 MODE1/2048\r\n");
            put(path, text, (uint32_t)strlen(text));
            sysid_file(track, (int)s);
        } else
            sysid_file(path, (int)s);
    }
}

/* an index like the golden, through the menu's own writer: entries dropped by drop(), each path's title and set bits
 * from title_of / sets_of, the fingerprint fp. Returns its length. */
typedef const char *(*title_fn)(const char *path);
typedef uint16_t (*sets_fn)(const char *path);
typedef int (*drop_fn)(const char *path);
static om_lib_entry s_ent[64];
static uint16_t s_ord[64];
static om_lib_folder s_fold[64];
static char s_pool[16384];
static uint32_t mk_index(const uint8_t *gold, uint32_t gn, drop_fn drop, title_fn title_of, sets_fn sets_of, uint32_t fp,
                         uint8_t *out, uint32_t cap)
{
    om_libidx g;
    om_libw w;
    om_lib_entry e;
    om_lib_folder f;
    uint32_t i, len = 0;
    if (om_libidx_open(&g, gold, gn)) return 0;
    om_libw_init(&w, s_ent, 64, s_ord, s_fold, 64, s_pool, sizeof s_pool);
    for (i = 0; i < g.nfolders; i++) { om_libidx_folder(&g, i, &f); om_libw_folder(&w, f.path, f.parent); }
    for (i = 0; i < g.count; i++) {
        om_libidx_entry(&g, i, &e);
        if (drop && drop(e.path)) continue;
        if (title_of) e.title = title_of(e.path);
        if (sets_of) e.flags = (uint16_t)((e.flags & OM_LIB_BOX) | sets_of(e.path));
        if (om_libw_entry(&w, &e)) return 0;
    }
    if (om_libw_finish(&w, 1, fp, ST_BUILD_DATE, out, cap, &len)) return 0;
    return len;
}

static const char *title_loose(const char *p) { return !strcmp(p, "loose.iso") ? "My Alien Trilogy" : ""; }
static uint16_t sets_grandia(const char *p) { return (uint16_t)(strstr(p, "RPG/Grandia/") == p ? 7u << 4 : 0u); }

static om_card c;
static int s_gaps;
static void rm(const char *rel)
{
    char p[600];
    snprintf(p, sizeof p, "%s/%s", root, rel);
    remove(p);
}
static void count_gap(void) { s_gaps++; }

static void boot(const om_card_bufs *b, const char *what)
{
    int rc;
    lines = 0;
    rc = om_card_load(&c, b, st, NULL);
    if (rc) printf("test_libsave: %s: om_card_load rc %d\n", what, rc);
    CHECK_INT(rc, OM_OK);
}

int main(void)
{
    uint32_t gn, n, xn, on;
    uint8_t *gold, *f, *expect, *old;
    om_card_bufs b = { gdb, sizeof gdb, art, sizeof art, lib, sizeof lib, &work, vrt, sizeof vrt };
    om_lib_entry e;
    char sum[3][41];
    uint64_t t0;
    int op0, w0;

    CHECK(mkdtemp(root) != NULL);
    setenv("FAKE_SD_ROOT", root, 1);
    make_card();
    {
        char p[600];
        snprintf(p, sizeof p, "%s/aether", root); mkdir(p, 0755);
    }
    f = th_load(FIX("tiny.games.db"), &n); put("aether/GAMES.DB", f, n); free(f);
    f = th_load(FIX("tiny.art.pak"), &n); put("aether/ART.PAK", f, n); free(f);
    gold = th_load(FIX("scan_tree.library.idx"), &gn);
    expect = (uint8_t *)malloc(gn);
    memcpy(expect, gold, gn);
    om_put32(expect + 0x20, 0);                                 /* the build date: the menu has none to write */
    old = (uint8_t *)malloc(65536);

    /* 1. the Card Manager's own index, fresh: read, no scan, nothing written */
    put("aether/LIBRARY.IDX", gold, gn);
    boot(&b, "fresh");
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    CHECK_INT(c.lib.count, 9);
    CHECK(!exists("aether/LIBSCAN.IDX"));

    /* 2. stale (the root's names changed since; here its fingerprint): scan, then the scan's index kept -- byte for byte
     * the Card Manager's -- and LIBRARY.IDX untouched */
    on = mk_index(gold, gn, NULL, title_loose, sets_grandia, 0x12345678u, old, 65536);
    CHECK(on > gn);
    put("aether/LIBRARY.IDX", old, on);
    t0 = fake_us; w0 = fake_c_write;
    boot(&b, "stale");
    CHECK_INT(c.lib_source, OM_LIB_SCAN_STALE);
    f = get("aether/LIBSCAN.IDX", &n);
    CHECK_INT(n, gn);
    CHECK(n == gn && !memcmp(f, expect, gn));
    free(f);
    f = get("aether/LIBRARY.IDX", &n);
    CHECK(n == on && !memcmp(f, old, on));                      /* the renamed title and the set are still there */
    free(f);
    printf("test_libsave: stale scan + save: %u B in %d s_write; whole load %llu us model\n", (unsigned)gn,
           fake_c_write - w0, (unsigned long long)(fake_us - t0));
    /* 3. ... and the next start-up reads it: no scan (the root listing for the fingerprint is the only one), no write */
    op0 = fake_c_opendir; w0 = fake_c_write;
    boot(&b, "after");
    CHECK_INT(c.lib_source, OM_LIB_LAST_SCAN);
    CHECK_INT(fake_c_opendir - op0, 1);
    CHECK_INT(fake_c_write - w0, 0);
    CHECK_INT(c.lib.count, 9);
    {   /* the keys came through (test_scan: 4 of the 9 match tiny.games.db) */
        uint32_t k, nk = 0;
        for (k = 0; k < c.lib.count; k++) { om_libidx_entry(&c.lib, k, &e); nk += e.key[0] != 0; }
        CHECK_INT(nk, 4);
    }
    om_card_summary(&c, sum);
    CHECK_STR(sum[2], "SCAN (index stale): 9 games, 14 folders");

    /* 4. the Card Manager indexes the card again: its LIBRARY.IDX wins over the menu's last scan */
    put("aether/LIBRARY.IDX", gold, gn);
    boot(&b, "rebuilt");
    CHECK_INT(c.lib_source, OM_LIB_FROM_IDX);
    /* 5. the root changes again: both indexes are stale -> scan, LIBSCAN.IDX rewritten, then read */
    put("zz.iso", "x", 1);
    boot(&b, "changed again");
    CHECK_INT(c.lib_source, OM_LIB_SCAN_STALE);
    CHECK_INT(c.lib.count, 10);
    op0 = fake_c_opendir;
    boot(&b, "after changed");
    CHECK_INT(c.lib_source, OM_LIB_LAST_SCAN);
    CHECK_INT(fake_c_opendir - op0, 1);
    CHECK_INT(c.lib.count, 10);
    rm("zz.iso");

    /* 6. missing LIBRARY.IDX: scan, kept, then read */
    rm("aether/LIBRARY.IDX");
    boot(&b, "missing");
    CHECK_INT(c.lib_source, OM_LIB_SCAN_MISSING);
    f = get("aether/LIBSCAN.IDX", &n);
    CHECK(n == gn && !memcmp(f, expect, gn));
    free(f);
    CHECK(!exists("aether/LIBRARY.IDX"));
    op0 = fake_c_opendir;
    boot(&b, "after missing");
    CHECK_INT(c.lib_source, OM_LIB_LAST_SCAN);
    CHECK_INT(fake_c_opendir - op0, 1);

    /* 7. a cut write (a LIBSCAN.IDX that fails its CRC): scanned again and rewritten, never trusted */
    f = get("aether/LIBSCAN.IDX", &n);
    f[70] ^= 0x40;
    put("aether/LIBSCAN.IDX", f, n);
    free(f);
    boot(&b, "corrupt sidecar");
    CHECK_INT(c.lib_source, OM_LIB_SCAN_MISSING);
    f = get("aether/LIBSCAN.IDX", &n);
    CHECK(n == gn && !memcmp(f, expect, gn));
    free(f);

    /* 8. the write fails: the start-up goes on with the scan's list; the next start-up scans again */
    rm("aether/LIBSCAN.IDX");
    fake_fail_op = 'W'; fake_fail_skip = 0; fake_fail_times = 1000; fake_fail_rc = -FR_DISK_ERR;
    boot(&b, "write fails");
    fake_fail_op = 0; fake_fail_times = 0;
    CHECK_INT(c.lib_source, OM_LIB_SCAN_MISSING);
    CHECK_INT(c.lib.count, 9);

    /* 9. no GAMES.DB this start-up: a scan without keys is shown, never kept */
    rm("aether/LIBSCAN.IDX");
    f = get("aether/GAMES.DB", &xn);
    put("aether/GAMES.DB", "OMSATGDBgarbage", 15);
    boot(&b, "no db");
    CHECK(c.db_rc != OM_OK);
    CHECK_INT(c.lib_source, OM_LIB_SCAN_MISSING);
    CHECK(!exists("aether/LIBSCAN.IDX"));
    put("aether/GAMES.DB", f, xn); free(f);

    /* 10. the write's cost at a real card's size (test_bootgaps' 842-game index, 83,727 B), through card.c's call
     * (om_sd_write_buf): chunks, the V-blank gaps between them (main.c's sd_gap waits one V-blank each on the console)
     * and the model clock (fake_satiator.c: a command 1 ms, unmeasured on hardware) */
    {
        static uint8_t big[83727] __attribute__((aligned(4)));
        int p0 = fake_paths;
        memset(big, 0x5A, sizeof big);
        s_gaps = 0;
        om_sd_gap = count_gap;
        t0 = fake_us; w0 = fake_c_write;
        CHECK_INT(om_sd_write_buf("/aether/BIGTEST.IDX", big, sizeof big), 0);
        om_sd_gap = 0;
        CHECK(fake_c_write - w0 >= (int)((sizeof big + OM_SDW_CHUNK - 1) / OM_SDW_CHUNK) && fake_c_write - w0 <= 43);
        CHECK_INT(fake_paths - p0, 1);                          /* one open; om_sd_replace would add stat, unlink, rename */
        printf("test_libsave: cost of an 83,727 B save: %d writes, %d V-blank gaps (>= %d ms on NTSC), %d path command(s), "
               "%llu us model\n", fake_c_write - w0, s_gaps, s_gaps * 16683 / 1000, fake_paths - p0,
               (unsigned long long)(fake_us - t0));
        rm("aether/BIGTEST.IDX");
    }
    free(gold); free(expect); free(old);
    return th_done("test_libsave");
}
