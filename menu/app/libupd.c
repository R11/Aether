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
#define OM_PATH_USEREDIT "/aether/USEREDIT.INI"   /* the Card Manager's edits (read here: [DISCSETS], [MATCH]) */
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

/* USEREDIT.INI's [DISCSETS] and [MATCH] (the Card Manager's DiscSetOverrides.cs, MatchOverrides.cs): the user's disc
 * sets and "Match to game" keys, by SD path, which the card builders apply to every index they write */
#define U_MAX 512u
#define M_MAX 256u
static char s_upool[12288];
static uint32_t s_uused, s_nuser, s_nset, s_nmatch, s_split;
static om_ds_user s_user[U_MAX];
static const char *s_setname[U_MAX + 1];
static uint16_t s_uord[U_MAX], s_utmp[U_MAX];
static struct { const char *path, *key; } s_match[M_MAX];
static char s_line[1024];
static uint8_t s_ubuf[2048] __attribute__((aligned(4)));

static char *trim(char *s)
{   /* .NET Trim, for the ASCII white space */
    char *e;
    while (*s == ' ' || (*s >= '\t' && *s <= '\r')) s++;
    for (e = s + strlen(s); e > s && (e[-1] == ' ' || (e[-1] >= '\t' && e[-1] <= '\r')); e--) ;
    *e = 0;
    return s;
}

static const char *keep_str(const char *s)
{
    uint32_t n = (uint32_t)strlen(s) + 1;
    char *d;
    if (s_uused + n > sizeof s_upool) { om_lu_last.user_full = 1; return NULL; }
    d = s_upool + s_uused;
    memcpy(d, s, n);
    s_uused += n;
    return d;
}

static int ieq_ascii(const char *a, const char *b)
{
    for (; *a && *b; a++, b++)
        if ((*a >= 'A' && *a <= 'Z' ? *a + 32 : *a) != (*b >= 'A' && *b <= 'Z' ? *b + 32 : *b)) return 0;
    return *a == *b;
}

static int user_has(const char *path)
{
    uint32_t i;
    for (i = 0; i < s_nuser; i++) if (!strcmp(s_user[i].path, path)) return 1;
    return 0;
}

static void user_line(char *line, int sec)
{   /* sec 1: [DISCSETS], 2: [MATCH] */
    char *eq = strrchr(line, '='), *path, *v;
    if (!eq || (sec == 1 && eq == line)) return;
    *eq = 0;
    path = trim(line);
    v = trim(eq + 1);
    if (sec == 2) {                                          /* path=key, the last line for a path wins */
        uint32_t i;
        if (!*path || !*v) return;
        for (i = 0; i < s_nmatch && strcmp(s_match[i].path, path); i++) ;
        if (i == s_nmatch) {
            if (i == M_MAX || !(s_match[i].path = keep_str(path))) { om_lu_last.user_full = 1; return; }
            s_nmatch++;
        }
        s_match[i].key = keep_str(v);
        return;
    }
    if (!*path || user_has(path)) return;                    /* an image is in one set only: the first line wins */
    if (s_nuser == U_MAX) { om_lu_last.user_full = 1; return; }
    if (!strcmp(v, "0")) {                                   /* "Split up": in no set */
        if (!s_split) { s_split = ++s_nset; s_setname[s_split] = ""; }
        s_user[s_nuser].set = (uint16_t)s_split;
        s_user[s_nuser].disc = 0;
        s_user[s_nuser].alt = 0;
    } else {
        char *sp = strchr(v, ' '), *name, *o, *q;
        size_t nl;
        uint32_t k, d = 0;
        int alt;
        if (!sp) return;
        *sp = 0;
        for (o = q = sp + 1; *q; q++)                        /* CleanName: no control characters, '=' or DEL */
            if ((unsigned char)*q >= ' ' && *q != '=' && *q != 0x7f) *o++ = *q;
        *o = 0;
        name = trim(sp + 1);
        nl = strlen(v);
        alt = nl && v[nl - 1] == 'a';
        if (alt) v[--nl] = 0;
        if (!*name || !nl) return;
        for (q = v; *q; q++) {
            if (*q < '0' || *q > '9') return;
            if (d < 100) d = d * 10 + (uint32_t)(*q - '0');
        }
        if (d < 1 || d > 9) return;
        for (k = 1; k <= s_nset && (k == s_split || !ieq_ascii(s_setname[k], name)); k++) ;
        if (k > s_nset) {
            if (!(s_setname[k] = keep_str(name))) return;
            s_nset = k;
        }
        s_user[s_nuser].set = (uint16_t)k;
        s_user[s_nuser].disc = (uint8_t)d;
        s_user[s_nuser].alt = (uint8_t)alt;
    }
    if (!(s_user[s_nuser].path = keep_str(path))) return;
    s_nuser++;
}

static int u_cmp(const void *ctx, uint16_t a, uint16_t b) { (void)ctx; return strcmp(s_user[a].path, s_user[b].path); }

static void read_useredit(void)
{   /* streamed (the file also holds every metadata edit): a line at a time, the two sections kept */
    uint32_t size, off = 0, ll = 0, i;
    int fd, sec = 0;
    s_uused = s_nuser = s_nset = s_nmatch = s_split = 0;
    if (om_sd_size(OM_PATH_USEREDIT, &size) < 0 || (fd = om_sd_open(OM_PATH_USEREDIT)) < 0) return;
    while (off < size) {
        uint32_t n = size - off > sizeof s_ubuf - 4 ? (uint32_t)sizeof s_ubuf - 4 : size - off;
        if (om_sd_read_at(fd, off, s_ubuf, n)) break;
        for (i = 0; i <= n; i++) {
            int end = i == n ? off + n >= size : s_ubuf[i] == '\n';
            if (i < n && !end) { if (ll < sizeof s_line - 1) s_line[ll++] = (char)s_ubuf[i]; continue; }
            if (!end) break;
            s_line[ll] = 0;
            ll = 0;
            {
                char *t = trim(s_line);
                size_t tl = strlen(t);
                if (!tl || t[0] == '#') continue;
                if (t[0] == '[' && t[tl - 1] == ']') {
                    t[tl - 1] = 0;
                    t = trim(t + 1);
                    sec = !strcmp(t, "DISCSETS") ? 1 : !strcmp(t, "MATCH") ? 2 : 0;
                    continue;
                }
                if (sec) user_line(t, sec);
            }
        }
        off += n;
    }
    s_close(fd);
    for (i = 0; i < s_nuser; i++) s_uord[i] = (uint16_t)i;
    om_msort(s_uord, s_nuser, s_utmp, u_cmp, NULL);
}

static int in_user(const char *path)
{
    uint32_t lo = 0, hi = s_nuser;
    while (lo < hi) {
        uint32_t mid = (lo + hi) / 2;
        int d = strcmp(s_user[s_uord[mid]].path, path);
        if (!d) return 1;
        if (d < 0) lo = mid + 1; else hi = mid;
    }
    return 0;
}

static void match_keys(const om_libidx *l)
{   /* [MATCH]: a scanned image's key is the user's (CardScanner's ForcedKeys) */
    uint32_t i, j;
    for (i = 0; s_nmatch && i < l->count; i++) {
        uint8_t *r = (uint8_t *)(uintptr_t)(l->table + 32 * i);
        const char *path = l->pool + om_be32(r + 0x14);
        for (j = 0; j < s_nmatch; j++)
            if (s_match[j].key && !strcmp(s_match[j].path, path)) {
                size_t k = strlen(s_match[j].key);
                memset(r, 0, 16);
                memcpy(r, s_match[j].key, k > 16 ? 16 : k);
                break;
            }
    }
}

/* the merge into the work area, copied into b->lib (c->lib opened on it). nprods: the scan's IP.BIN products (STAGE).
 * A kept image is read again (its product and disc numbers) when the sets of its disc count can change -- a new or a
 * removed image of that count -- or when it is in one of the user's sets, so those buckets are whole for Assign. */
static int merge(om_card *c, const om_card_bufs *b, const om_libidx *old, const uint8_t *keep, const om_libidx *nw,
                 uint32_t nprods, int root_box, uint32_t *len)
{
    uint8_t *w = (uint8_t *)b->work, *arena, *kdisc = NULL;
    uint32_t no = old ? old->count : 0, k = nw ? nw->count : 0, i, j, cap, off, touched = 0;
    const char **np, **kprod = NULL;
    char (*kstore)[12];
    om_lf_in in;
    int rc;
    cap = 64 + 32 * (no + k) + 8 * (1 + (old ? old->nfolders : 0) + (nw ? nw->nfolders : 0)) +
          (old ? old->pool_size : 0) + (nw ? nw->pool_size : 0) + 8;      /* the merged index can be no bigger */
    if (cap > b->lib_cap - 4) cap = b->lib_cap - 4;
    off = align4(cap);
    np = (const char **)(void *)(w + off);
    off += align4((uint32_t)sizeof *np * k + 8);
    kprod = (const char **)(void *)(w + off);
    off += align4((uint32_t)sizeof *kprod * no + 8);
    kdisc = w + off;
    off += align4(2 * no + 8);
    kstore = (char (*)[12])(void *)(w + off);
    off += align4(12 * no + 8);
    if (off + 8192 > sizeof *b->work) return OM_E_FULL;
    for (i = 0; i < k; i++) {
        const char *path = nw->pool + om_be32(nw->table + 32 * i + 0x14);
        uint32_t crc = om_crc32(0, path, (uint32_t)strlen(path));
        const prod_rec *r = (const prod_rec *)(const void *)STAGE;
        uint8_t t = nw->table[32 * i + 0x11];
        np[i] = "";
        for (j = 0; j < nprods; j++)
            if (r[j].crc == crc) { np[i] = r[j].product; break; }
        if (np[i][0] > ' ' && t >= 2 && t <= 9) touched |= 1u << t;
    }
    for (i = 0; i < no; i++) {
        uint8_t t = old->table[32 * i + 0x11];
        if (!keep[i] && t >= 2 && t <= 9) touched |= 1u << t;
    }
    for (i = 0; i < no; i++) {
        const uint8_t *r = old->table + 32 * i;
        const char *path = old->pool + om_be32(r + 0x14);
        om_sysid sid;
        kprod[i] = NULL;
        if (!keep[i] || !((touched >> r[0x11]) & 1u || in_user(path))) continue;
        if (om_satfs()->sysid(om_satfs()->ctx, path, &sid) == 0) {
            memcpy(kstore[i], sid.product, 11);
            kstore[i][11] = 0;
            kdisc[2 * i] = sid.disc; kdisc[2 * i + 1] = sid.disc_total;
        } else {
            kstore[i][0] = 0;
            kdisc[2 * i] = kdisc[2 * i + 1] = 1;            /* unreadable: disc 1 of 1, as the scan has it */
        }
        kprod[i] = kstore[i];
        om_lu_last.reread++;
    }
    arena = w + off;
    memset(&in, 0, sizeof in);
    in.old = old; in.keep = keep; in.nw = nw; in.nprod = np; in.root_box = root_box; in.fp = c->card_fp;
    in.kprod = no ? kprod : NULL; in.kdisc = kdisc; in.user = s_user; in.nuser = s_nuser;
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
        match_keys(&nw);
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
    match_keys(&nw);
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
    read_useredit();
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
