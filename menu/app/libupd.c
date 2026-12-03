/* menu/app/libupd.c -- LIBUPD.BIN (libupd.h). Built only into the overlay (tools/sbuild.py), never into the menu; the
 * host tests link it directly. Memory, all free while the card loads: the stale index in b->lib, the new names' scan
 * and the IP.BIN product numbers in OM_LW_STAGE, the merged index built in the card-scan work area (its first b->lib_cap
 * bytes; the merge's tables after them) and copied into b->lib. BSD-3-Clause. */
#include <string.h>
#include "libupd.h"
#include "libfix.h"
#include "msort.h"
#include "omlayout.h"
#include "satfs.h"
#include "satiator.h"
#include "sd.h"
#include "sdwrite.h"
#include "yield.h"

#ifdef __sh__
#define STAGE ((uint8_t *)OM_CT(OM_LW_STAGE))
extern char __lu_img_len[], __lu_bss_start[], __lu_bss_end[];
__attribute__((section(".luhdr"), used)) const om_lu_hdr om_lu_header = {
    OM_LU_MAGIC, OM_LU_VERSION, (uint32_t)__lu_img_len, (uint32_t)__lu_bss_start, (uint32_t)__lu_bss_end,
    om_libupd_run };
#else
static uint8_t s_stage[OM_LW_STAGE_MAX] __attribute__((aligned(4)));
#define STAGE s_stage
int om_lu_fail_load;                       /* tests: the menu's load of LIBUPD.BIN fails with this rc (libupdld.c) */
int om_libupd(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx)
{
    return om_lu_fail_load ? om_lu_fail_load : om_libupd_run(c, b, st, ctx);
}
#endif

om_lu_stats om_lu_last;

/* OM_LW_STAGE: the products (0..32K), the stale index's keep bytes (32K..40K), the new root names' listing
 * (40K..60K), then the new names' scan (60K..); before the scan the root names' pointers and sort use 60K.. */
#define PROD_MAX  2048u
#define KEEP_OFF  0x8000u
#define KEEP_MAX  0x2000u
#define LIST_OFF  0xA000u
#define NEW_OFF   0xF000u
#define FALLBACK  1                         /* incremental(): do a whole card scan instead */
typedef char lu_list_fits[(LIST_OFF + sizeof(om_listing) <= NEW_OFF) ? 1 : -1];

typedef struct { uint32_t crc; char product[12]; } prod_rec;
typedef struct { const om_scan_fs *base; const om_listing *root; uint32_t nprod; } wctx;

static int w_list(void *ctx, const char *path, om_listing *out)
{   /* the card root: the new names only (incremental); any other folder as it is */
    wctx *w = (wctx *)ctx;
    if (!path[0] && w->root) { memcpy(out, w->root, sizeof *out); return 0; }
    return w->base->list(w->base->ctx, path, out);
}

static int w_sysid(void *ctx, const char *path, om_sysid *out)
{   /* the IP.BIN read the scan makes anyway: its product number kept for the disc sets (DiscSets.cs Items) */
    wctx *w = (wctx *)ctx;
    int rc = w->base->sysid(w->base->ctx, path, out);
    if (!rc && w->nprod < PROD_MAX) {
        prod_rec *r = (prod_rec *)(void *)STAGE + w->nprod++;
        r->crc = om_crc32(0, path, (uint32_t)strlen(path));
        memcpy(r->product, out->product, 11);
        r->product[11] = 0;
    }
    return rc;
}

static int w_cue(void *ctx, const char *path, char *out, uint32_t cap)
{
    wctx *w = (wctx *)ctx;
    return w->base->cue_files ? w->base->cue_files(w->base->ctx, path, out, cap) : 0;
}

static void w_progress(void *ctx, uint32_t dirs, uint32_t images)
{
    wctx *w = (wctx *)ctx;
    if (w->base->progress) w->base->progress(w->base->ctx, dirs, images);
}

static int has_user_data(const om_libidx *l)
{   /* a title (only LIBRARY.IDX holds it) or a disc set: never lost by writing a scan over them */
    uint32_t i;
    for (i = 0; i < l->count; i++)
        if (om_be16(l->table + 32 * i + 0x1A) & (uint16_t)~OM_LIB_BOX) return 1;
    return 0;
}

static uint32_t align4(uint32_t n) { return (n + 7u) & ~7u; }   /* 8: the host's pointers too */

/* the merge into the work area, copied into b->lib (c->lib opened on it). nprod[i]: nw's entry i's product. */
static int merge(om_card *c, const om_card_bufs *b, const om_libidx *old, const uint8_t *keep, const om_libidx *nw,
                 uint32_t nprods, int root_box, uint32_t *len)
{
    uint8_t *w = (uint8_t *)b->work, *arena;
    uint32_t cap = b->lib_cap - 4, off = align4(b->lib_cap), i, k;
    const char **np;
    om_lf_in in;
    int rc;
    if (off + 4096 > sizeof *b->work) return OM_E_FULL;
    np = (const char **)(void *)(w + off);
    k = nw ? nw->count : 0;
    off += align4((uint32_t)sizeof *np * k + 4);
    if (off > sizeof *b->work) return OM_E_FULL;
    for (i = 0; i < k; i++) {
        const char *path = nw->pool + om_be32(nw->table + 32 * i + 0x14);
        uint32_t crc = om_crc32(0, path, (uint32_t)strlen(path)), j;
        const prod_rec *r = (const prod_rec *)(const void *)STAGE;
        np[i] = "";
        for (j = 0; j < nprods; j++)
            if (r[j].crc == crc) { np[i] = r[j].product; break; }
    }
    arena = w + off;
    in.old = old; in.keep = keep; in.nw = nw; in.nprod = np; in.root_box = root_box; in.fp = c->card_fp;
    if ((rc = om_lf_merge(&in, w, cap, len, arena, (uint32_t)sizeof *b->work - off)) != OM_OK) return rc;
    memcpy(b->lib, w, *len);
    return om_libidx_open(&c->lib, b->lib, *len);
}

static void save(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx, uint32_t len)
{   /* only a list with GAMES.DB's keys and every folder read; write-then-replace (a power cut keeps one whole file) */
    om_sdw_stats ws;
    if (c->db_rc || c->scan.list_errors) return;
    st(ctx, "Saving LIBRARY.IDX");
    memset(&ws, 0, sizeof ws);
    c->idx_wr_rc = om_sdw_replace(OM_PATH_LIBIDX, b->lib, len, STAGE, om_sd_gap, &ws);
    om_lu_last.wrote = !c->idx_wr_rc;
    om_lu_last.write_rc = c->idx_wr_rc;
    om_lu_last.len = len;
}

static uint32_t s_dir[76];                 /* 4-aligned: s_stat's answer */
static int is_dir(const char *name)
{
    char p[260];
    int rc;
    p[0] = '/';
    strncpy(p + 1, name, 258);
    p[259] = 0;
    om_yield();
    rc = s_stat(om_sd_path(p), (s_stat_t *)s_dir, (int)sizeof s_dir - 4);
    return rc >= 0 && (((s_stat_t *)s_dir)->attrib & AM_DIR);
}

typedef struct { const char *const *nm; } rn_ctx;
static int rn_cmp(const void *ctx, uint16_t a, uint16_t b)
{
    const rn_ctx *r = (const rn_ctx *)ctx;
    return strcmp(r->nm[a], r->nm[b]);
}

/* the card root's names, as om_satfs_root_fp left them in the work area (om_fpacc; it ends them with an empty name),
 * sorted into idx; -1 when they are not the listing whose fingerprint is the card's */
static int32_t root_names(const om_card *c, const om_card_bufs *b, const char **nm, uint16_t *idx, uint16_t *tmp,
                          uint32_t max)
{
    om_fpacc a;
    uint32_t n = 0, pos = 0, i, crc = 0;
    rn_ctx r;
    om_fpacc_init(&a, b->work, (uint32_t)sizeof *b->work);
    while (pos < a.cap && a.buf[pos]) {
        if (n >= a.max || n >= max || a.off[n] != pos) return -1;
        nm[n++] = a.buf + pos;
        pos += (uint32_t)strlen(a.buf + pos) + 1;
    }
    r.nm = nm;
    for (i = 0; i < n; i++) idx[i] = (uint16_t)i;
    om_msort(idx, n, tmp, rn_cmp, &r);
    for (i = 0; i < n; i++) {
        if (i) crc = om_crc32(crc, "\n", 1);
        crc = om_crc32(crc, nm[idx[i]], (uint32_t)strlen(nm[idx[i]]));
    }
    return crc == c->card_fp ? (int32_t)n : -1;
}

static int find_top(const char *const *nm, const uint16_t *idx, uint32_t n, const char *path)
{   /* the root name path starts with (its first component), by binary search over the sorted names */
    const char *sl = strchr(path, '/');
    size_t tl = sl ? (size_t)(sl - path) : strlen(path);
    uint32_t lo = 0, hi = n;
    while (lo < hi) {
        uint32_t mid = (lo + hi) / 2;
        const char *s = nm[idx[mid]];
        int d = strncmp(s, path, tl);
        if (!d) d = s[tl] ? 1 : 0;
        if (!d) return idx[mid];
        if (d < 0) lo = mid + 1; else hi = mid;
    }
    return -1;
}

static int incremental(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx)
{
    const om_libidx *old = &c->lib;
    uint8_t *keep = STAGE + KEEP_OFF, *known;
    om_listing *add = (om_listing *)(void *)(STAGE + LIST_OFF);
    const char **nm = (const char **)(void *)(STAGE + NEW_OFF);
    uint32_t maxn = (uint32_t)((OM_LW_STAGE_MAX - NEW_OFF) / (sizeof(char *) + 5u)), n, i, len = 0, nlen = 0;
    uint16_t *idx = (uint16_t *)(void *)(nm + maxn), *tmp = idx + maxn;
    int32_t got;
    int root_box = 0, rc;
    om_libidx nw;
    wctx w;
    om_scan_fs fs;
    known = (uint8_t *)(tmp + maxn);
    if (old->count + old->nfolders > KEEP_MAX) return FALLBACK;
    if ((got = root_names(c, b, nm, idx, tmp, maxn)) < 0) return FALLBACK;
    n = (uint32_t)got;
    memset(known, 0, n);
    for (i = 0; i < old->count + old->nfolders; i++) {    /* the stale index's entries and folders still on the card */
        const char *p = i < old->count ? old->pool + om_be32(old->table + 32 * i + 0x14)
                                       : old->pool + om_be32(old->fold + 8 * (i - old->count));
        int r = i == old->count ? -2 : find_top(nm, idx, n, p);   /* the root folder is always kept */
        keep[i] = r != -1;
        if (r >= 0) known[r] = 1;
        else if (r == -1 && i < old->count) om_lu_last.removed++;
    }
    om_listing_reset(add);
    for (i = 0; i < n; i++) {                             /* the names the stale index does not know: scanned */
        if (!strcmp(nm[i], "BOX.TGA")) root_box = 1;
        if (known[i]) continue;
        if (om_listing_add(add, nm[i], is_dir(nm[i])) != 0 || add->overflow) return FALLBACK;
        om_lu_last.added++;
    }
    memset(&w, 0, sizeof w);
    w.base = om_satfs();
    w.root = add;
    fs.ctx = &w; fs.list = w_list; fs.sysid = w_sysid; fs.progress = w_progress; fs.cue_files = w_cue;
    if (add->n) {
        st(ctx, "LIBRARY.IDX: scanning the new games");
        rc = om_scan(&fs, c->db_rc ? NULL : &c->db, b->work, 0, STAGE + NEW_OFF, OM_LW_STAGE_MAX - NEW_OFF, &nlen,
                     &c->scan);
        if (rc == OM_E_FULL) return FALLBACK;
        if (rc) return rc;
        if ((rc = om_libidx_open(&nw, STAGE + NEW_OFF, nlen)) != OM_OK) return rc;
        om_lu_last.scanned = nw.count;
    }
    st(ctx, "LIBRARY.IDX: updating");
    rc = merge(c, b, old, keep, add->n ? &nw : NULL, w.nprod, root_box, &len);
    if (rc == OM_E_FULL) return FALLBACK;
    if (rc) return rc;
    om_lu_last.incremental = 1;
    om_lu_last.kept = c->lib.count - om_lu_last.scanned;
    c->lib_source = OM_LIB_UPDATED;
    save(c, b, st, ctx, len);
    return OM_OK;
}

static int full(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx, int user)
{
    uint32_t len;
    int rc;
    wctx w;
    om_scan_fs fs;
    om_libidx nw;
    c->lib_source = c->idx_rc ? OM_LIB_SCAN_MISSING : OM_LIB_SCAN_STALE;
    st(ctx, c->idx_rc ? "LIBRARY.IDX missing or bad: scanning card" : "LIBRARY.IDX stale: scanning card");
    memset(&w, 0, sizeof w);
    w.base = om_satfs();
    fs.ctx = &w; fs.list = w_list; fs.sysid = w_sysid; fs.progress = w_progress; fs.cue_files = w_cue;
    memset(&c->lib, 0, sizeof c->lib);                     /* the scan writes over b->lib, which c->lib pointed into */
    rc = om_scan(&fs, c->db_rc ? NULL : &c->db, b->work, 0, b->lib, b->lib_cap, &len, &c->scan);
    if (rc == OM_E_FULL && !c->idx_rc) {
        /* 2026-11-23: the card is too big for an on-console scan (a folder over the scan's listing, or the entry, path
         * or index caps). A stale index still lists the card: kept, and named in the menu's status line. */
        c->lib_source = OM_LIB_IDX_KEPT;
        st(ctx, "Too big to rescan: stale LIBRARY.IDX");
        if ((rc = om_sd_read_all(OM_PATH_LIBIDX, b->lib, b->lib_cap, &len)) != 0)
            return rc;
        return om_libidx_open(&c->lib, b->lib, len);
    }
    if (rc || (rc = om_libidx_open(&nw, b->lib, len)) != OM_OK)
        return rc;
    c->lib = nw;
    om_lu_last.scanned = nw.count;
    /* the disc sets, as the card builders add them; the list is shown either way, written only when it loses nothing */
    if (merge(c, b, NULL, NULL, &nw, w.nprod, 0, &len) != OM_OK) {
        c->lib = nw;
        return OM_OK;
    }
    if (!user)
        save(c, b, st, ctx, len);
    return OM_OK;
}

int om_libupd_run(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx)
{
    uint32_t len;
    int rc, user = 0;
    memset(&om_lu_last, 0, sizeof om_lu_last);
    if (c->idx_rc == OM_SD_NOFILE && om_sdw_read_file(OM_PATH_LIBIDX, b->lib, b->lib_cap, &len) == 0 &&
        om_libidx_open(&c->lib, b->lib, len) == OM_OK) {
        /* a save cut between its unlink and its rename: LIBRARY.IDX.NEW is the whole new file (sdwrite.h); renamed now */
        char from[sizeof OM_PATH_LIBIDX + 4];
        strcpy(from, OM_PATH_LIBIDX);
        strcat(from, ".NEW");
        om_yield();
        s_rename(from, OM_PATH_LIBIDX);
        om_lu_last.recovered = 1;
        c->idx_rc = OM_OK;
        if (c->lib.fingerprint == c->card_fp) {
            c->lib_source = OM_LIB_FROM_IDX;
            return OM_OK;
        }
    }
    if (!c->idx_rc) {
        user = has_user_data(&c->lib);
        c->lib_source = OM_LIB_SCAN_STALE;
        if ((rc = incremental(c, b, st, ctx)) != FALLBACK)
            return rc;
        om_lu_last.fallback = 1;                           /* b->lib and c->lib are still the stale index */
    }
    return full(c, b, st, ctx, user);
}
