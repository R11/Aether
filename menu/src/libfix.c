/* menu/src/libfix.c -- see libfix.h. BSD-3-Clause. */
#include <string.h>
#include "libfix.h"
#include "msort.h"
#include "scan.h"
#include "yield.h"

/* ---- DiscSets (tools/omsat/discsets.py states the rule step by step) ---- */

static int al(unsigned char c) { return (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'); }
static int dg(unsigned char c) { return c >= '0' && c <= '9'; }
static int rom(unsigned char c) { return c == 'i' || c == 'v' || c == 'x' || c == 'I' || c == 'V' || c == 'X'; }

static int token(const char *s, size_t n, size_t i, size_t *a, size_t *b)
{   /* "disc 2", "Vol. IV", "CD3": the number's span */
    static const char *const words[] = { "volume", "vol.", "vol", "disc", "disk", "cd" };
    char low[7];
    size_t k, w, j, e;
    if (i && al((unsigned char)s[i - 1])) return 0;
    for (k = 0; k < 6 && i + k < n; k++) low[k] = (char)(s[i + k] >= 'A' && s[i + k] <= 'Z' ? s[i + k] + 32 : s[i + k]);
    low[k] = 0;
    for (w = 0; w < 6; w++) {
        size_t wl = strlen(words[w]);
        if (strncmp(low, words[w], wl)) continue;
        j = i + wl;
        while (j < n && s[j] == ' ') j++;
        for (e = j; e < n && dg((unsigned char)s[e]); e++) ;
        if (e - j < 1 || e - j > 2) {
            for (e = j; e < n && rom((unsigned char)s[e]); e++) ;
            if (e - j < 1 || e - j > 4) return 0;
        }
        if (e < n && al((unsigned char)s[e])) return 0;
        *a = j; *b = e;
        return 1;
    }
    return 0;
}

static int under(const char *s, size_t n, size_t i, size_t *a, size_t *b)
{   /* PHANTASM_1.cue: "_" + 1-2 digits + "." + 1-4 letters or digits ending the path */
    size_t j = i + 1, k, x;
    if (s[i] != '_') return 0;
    for (k = j; k < n && dg((unsigned char)s[k]); k++) ;
    if (k - j < 1 || k - j > 2 || k >= n || s[k] != '.' || n - (k + 1) < 1 || n - (k + 1) > 4) return 0;
    for (x = k + 1; x < n; x++) if (!al((unsigned char)s[x])) return 0;
    *a = j; *b = k;
    return 1;
}

void om_ds_mask(const char *s, char *out, int stem)
{
    size_t n = strlen(s), i = 0, o = 0, a, b;
    while (i < n) {
        if (token(s, n, i, &a, &b) || under(s, n, i, &a, &b)) {
            memcpy(out + o, s + i, a - i);
            o += a - i;
            out[o++] = '#';
            if (stem) break;
            i = b;
        } else
            out[o++] = s[i++];
    }
    out[o] = 0;
}

static void normp(const char *raw, char *o)
{
    int k = 0;
    for (; raw && *raw && k < 10; raw++) {
        unsigned char c = (unsigned char)*raw;
        if (c <= ' ') break;
        if (c >= 'a' && c <= 'z') c = (unsigned char)(c - 32);
        o[k++] = (char)((dg(c) || (c >= 'A' && c <= 'Z') || c == '_' || c == '-') ? c : '_');
    }
    o[k] = 0;
}

static uint32_t pop9(uint16_t m) { uint32_t n = 0; for (; m; m &= (uint16_t)(m - 1)) n++; return n; }

typedef struct { const char *sig; uint32_t first; uint16_t stem, bucket, size; } ds_clu;
typedef struct { const char *sig; uint32_t first; uint16_t stem, discs; uint8_t cnt[10]; } ds_set;

static void *take(uint8_t **p, uint32_t *left, uint32_t n)
{
    void *r;
    n = (n + 7u) & ~7u;                                      /* pointers' alignment on the host too */
    if (n > *left) return NULL;
    r = *p; *p += n; *left -= n;
    return r;
}

int om_ds_assign(const om_ds_item *it, uint32_t n, uint16_t *flags, uint8_t *scratch, uint32_t cap)
{
    uint8_t *p = scratch;
    uint32_t left = cap, i, j, nb = 0, nc = 0, ns = 0, sid = 0;
    uint16_t *bkt = take(&p, &left, 2 * n), *clu = take(&p, &left, 2 * n), *set = take(&p, &left, 2 * n);
    uint8_t *kk = take(&p, &left, n);
    char (*prod)[11] = take(&p, &left, 11 * n);
    uint32_t *bfirst = take(&p, &left, 4 * n);
    ds_clu *cl = take(&p, &left, (uint32_t)sizeof *cl * n);
    ds_set *gs = take(&p, &left, (uint32_t)sizeof *gs * n);
    uint16_t *ord = take(&p, &left, 2 * n);
    char *tmp = take(&p, &left, 260);
    if (!bkt || !clu || !set || !kk || !prod || !bfirst || !cl || !gs || !ord || !tmp) return OM_E_FULL;
    for (i = 0; i < n; i++) {                                /* 1: candidates, bucketed by (product, m) */
        flags[i] = 0;
        bkt[i] = 0xFFFF;
        normp(it[i].product, prod[i]);
        if (!prod[i][0] || it[i].total < 2 || it[i].total > 9 || it[i].disc < 1 || it[i].disc > it[i].total) continue;
        for (j = 0; j < nb; j++)
            if (it[bfirst[j]].total == it[i].total && !strcmp(prod[bfirst[j]], prod[i])) break;
        if (j == nb) bfirst[nb++] = i;
        bkt[i] = (uint16_t)j;
    }
    for (j = 0; j < nb; j++) {
        uint32_t c0 = nc, g0 = ns, c, x;
        for (i = 0; i < n; i++) {                            /* 2: clusters by the masked path */
            if (bkt[i] != j) continue;
            if (strlen(it[i].path) > 255) return OM_E_FIELD;
            om_ds_mask(it[i].path, tmp, 0);
            for (c = c0; c < nc && strcmp(cl[c].sig, tmp); c++) ;
            if (c == nc) {
                char *s = take(&p, &left, (uint32_t)strlen(tmp) + 1);
                if (!s) return OM_E_FULL;
                strcpy(s, tmp);
                cl[c].sig = s;
                cl[c].first = i;
                cl[c].bucket = (uint16_t)j;
                cl[c].size = 0;
                om_ds_mask(it[i].path, tmp, 1);
                cl[c].stem = (uint16_t)strlen(tmp);
                nc++;
            }
            clu[i] = (uint16_t)c;
            cl[c].size++;
        }
        for (c = c0; c < nc; c++) {                          /* 3: largest first, then by signature */
            uint16_t v = (uint16_t)c;
            for (x = c - c0; x > 0; x--) {
                const ds_clu *a = &cl[v], *b = &cl[ord[x - 1]];
                if (!(a->size > b->size || (a->size == b->size && strcmp(a->sig, b->sig) < 0))) break;
                ord[x] = ord[x - 1];
            }
            ord[x] = v;
        }
        for (x = 0; x < nc - c0; x++) {
            const ds_clu *k = &cl[ord[x]];
            uint16_t nums = 0;
            uint32_t g, tgt = 0xFFFFFFFFu, total = it[k->first].total;
            int same = 0;
            for (i = 0; i < n; i++) if (bkt[i] == j && clu[i] == ord[x]) nums |= (uint16_t)(1u << it[i].disc);
            for (g = g0; g < ns; g++)
                if (gs[g].stem == k->stem && !memcmp(gs[g].sig, k->sig, k->stem)) {
                    same = 1;
                    if (!(gs[g].discs & nums)) { tgt = g; break; }
                }
            if (tgt == 0xFFFFFFFFu && pop9(nums) < total && same) {
                long best = -1;
                for (g = g0; g < ns; g++)
                    if (gs[g].stem == k->stem && !memcmp(gs[g].sig, k->sig, k->stem)) {
                        long m = 0;
                        while (gs[g].sig[m] && gs[g].sig[m] == k->sig[m]) m++;
                        if (m > best) { best = m; tgt = g; }
                    }
            }
            if (tgt == 0xFFFFFFFFu) {
                tgt = ns++;
                memset(&gs[tgt], 0, sizeof gs[tgt]);
                gs[tgt].sig = k->sig;
                gs[tgt].stem = k->stem;
                gs[tgt].first = k->first;
            }
            for (i = 0; i < n; i++) {                        /* 4: the first image of a disc number is its primary */
                if (bkt[i] != j || clu[i] != ord[x]) continue;
                set[i] = (uint16_t)tgt;
                kk[i] = gs[tgt].cnt[it[i].disc]++;
                gs[tgt].discs |= (uint16_t)(1u << it[i].disc);
                if (i < gs[tgt].first) gs[tgt].first = i;
            }
        }
    }
    for (;;) {                                               /* 5: ids by each set's first image */
        uint32_t g, best = 0xFFFFFFFFu;
        for (g = 0; g < ns; g++)
            if (pop9(gs[g].discs) >= 2 && (best == 0xFFFFFFFFu || gs[g].first < gs[best].first)) best = g;
        if (best == 0xFFFFFFFFu || sid == 4095u) break;
        sid++;
        for (i = 0; i < n; i++)
            if (bkt[i] != 0xFFFF && set[i] == best) flags[i] = (uint16_t)(sid << 4 | (kk[i] ? 4u : 0u));
        gs[best].discs = 0;
    }
    return OM_OK;
}

/* ---- the merge ---- */

#define NB 0x8000u              /* an entry or folder code: bit 15 = the new scan's, else the stale index's */
typedef struct {
    const om_lf_in *in;
    uint16_t *ent, *efold, *cf;
} mctx;

static const om_libidx *src_of(const mctx *m, uint16_t code) { return code & NB ? m->in->nw : m->in->old; }
static const uint8_t *erow(const mctx *m, uint16_t e) { return src_of(m, e)->table + 32u * (e & 0x7FFFu); }
static const char *epath(const mctx *m, uint16_t e) { return src_of(m, e)->pool + om_be32(erow(m, e) + 0x14); }
static const char *etitle(const mctx *m, uint16_t e)
{
    const uint8_t *r = erow(m, e);
    return om_be16(r + 0x1A) & OM_LIB_TITLE ? src_of(m, e)->pool + om_be32(r + 0x1C) : "";
}
static const char *fpath(const mctx *m, uint16_t f)
{
    const om_libidx *l = src_of(m, f);
    return l->pool + om_be32(l->fold + 8u * (f & 0x7FFFu));
}
static uint16_t fparent(const mctx *m, uint16_t f)
{
    const om_libidx *l = src_of(m, f);
    return om_be16(l->fold + 8u * (f & 0x7FFFu) + 4);
}

static int cmp_fold(const void *ctx, uint16_t a, uint16_t b)
{
    const mctx *m = (const mctx *)ctx;
    return strcmp(fpath(m, m->cf[a]), fpath(m, m->cf[b]));
}

static int cmp_ent(const void *ctx, uint16_t a, uint16_t b)
{
    const mctx *m = (const mctx *)ctx;
    if (m->efold[a] != m->efold[b]) return m->efold[a] < m->efold[b] ? -1 : 1;
    return strcmp(epath(m, m->ent[a]), epath(m, m->ent[b]));
}

typedef struct { uint8_t *out; uint32_t cap, p_off, plen, nt, *toff; } pool;

/* LibraryIndex.Write's Add: "" is 0; any other string once, at its first use. Entry and folder paths are unique among
 * themselves, so only a title (or a path equal to an earlier title) can repeat one. */
static int put(pool *p, const char *s, int is_title, uint32_t n_rows, uint32_t *off)
{
    uint32_t i, l = (uint32_t)strlen(s);
    if (!l) { *off = 0; return OM_OK; }
    for (i = 0; i < p->nt; i++)
        if (!strcmp((const char *)p->out + p->p_off + p->toff[i], s)) { *off = p->toff[i]; return OM_OK; }
    if (is_title)
        for (i = 0; i < n_rows; i++) {
            uint32_t o = om_be32(p->out + 64 + 32 * i + 0x14);
            if (!strcmp((const char *)p->out + p->p_off + o, s)) { *off = o; return OM_OK; }
        }
    if (p->p_off + p->plen + l + 1 + 4 > p->cap) return OM_E_FULL;
    memcpy(p->out + p->p_off + p->plen, s, l + 1);
    *off = p->plen;
    if (is_title) p->toff[p->nt++] = p->plen;
    p->plen += l + 1;
    return OM_OK;
}

int om_lf_merge(const om_lf_in *in, uint8_t *out, uint32_t cap, uint32_t *len, uint8_t *arena, uint32_t arena_cap)
{   /* arena: 8-aligned */
    const om_libidx *o = in->old, *nw = in->nw;
    uint32_t no = o ? o->count : 0, nn = nw ? nw->count : 0, ofn = o ? o->nfolders : 0, nfn = nw ? nw->nfolders : 0;
    uint32_t F = 1 + ofn + nfn, NE = no + nn, i, j, k, n = 0, qn, sid = 0, nnew = 0;
    uint8_t *p = arena;
    uint32_t left = arena_cap;
    mctx m;
    uint16_t *ord, *tmp, *cpar, *cnew, *queue, *opos, *npos, *eflag, *setmap, *smap, *nfl, *nlist;
    uint8_t *lost;
    om_ds_item *items;
    pool pl;
    int rc;
    m.in = in;
    if (NE > 0xFFFFu || F > 0xFFFFu || no >= NB || nn >= NB) return OM_E_FULL;
    m.ent = take(&p, &left, 2 * NE); m.efold = take(&p, &left, 2 * NE); eflag = take(&p, &left, 2 * NE);
    ord = take(&p, &left, 2 * (NE > F ? NE : F)); tmp = take(&p, &left, 2 * (NE > F ? NE : F));
    m.cf = take(&p, &left, 2 * F); cpar = take(&p, &left, 2 * F); cnew = take(&p, &left, 2 * F);
    queue = take(&p, &left, 2 * F); opos = take(&p, &left, 2 * ofn + 2); npos = take(&p, &left, 2 * nfn + 2);
    setmap = take(&p, &left, 2 * 4096); lost = take(&p, &left, 4096);
    smap = take(&p, &left, 2 * nn + 2); nfl = take(&p, &left, 2 * nn + 2); nlist = take(&p, &left, 2 * nn + 2);
    items = take(&p, &left, (uint32_t)sizeof *items * nn + 4);
    pl.toff = take(&p, &left, 4 * NE + 4);
    if (!m.ent || !m.efold || !eflag || !ord || !tmp || !m.cf || !cpar || !cnew || !queue || !opos || !npos || !setmap ||
        !lost || !smap || !nfl || !nlist || !items || !pl.toff)
        return OM_E_FULL;
    /* folders: the card root, the stale index's still on the card, the new scan's; parents as positions */
    k = 0;
    m.cf[k] = o ? 0 : (uint16_t)NB; cpar[k++] = 0xFFFF;
    for (i = 1; i < ofn; i++)
        if (in->keep[no + i]) { opos[i] = (uint16_t)k; m.cf[k++] = (uint16_t)i; } else opos[i] = 0xFFFF;
    if (ofn) opos[0] = 0;
    for (i = 1; i < nfn; i++) { npos[i] = (uint16_t)k; m.cf[k++] = (uint16_t)(NB | i); }
    if (nfn) npos[0] = 0;
    for (i = 1; i < k; i++) {
        uint16_t par = fparent(&m, m.cf[i]);
        cpar[i] = m.cf[i] & NB ? npos[par] : opos[par];
        if (cpar[i] == 0xFFFF) return OM_E_FIELD;            /* a kept folder under one that is not */
    }
    if (k > OM_SCAN_MAXFOLD) return OM_E_FULL;
    /* the scan's folder ids: breadth first, each folder's subfolders by name */
    queue[0] = 0; cnew[0] = 0; qn = 1;
    for (i = 0; i < qn; i++) {
        uint32_t c = 0;
        for (j = 1; j < k; j++) {
            if (cpar[j] == queue[i]) ord[c++] = (uint16_t)j;
            if (!(j & 255u)) om_yield();
        }
        om_msort(ord, c, tmp, cmp_fold, &m);
        for (j = 0; j < c; j++) { cnew[ord[j]] = (uint16_t)qn; queue[qn++] = ord[j]; }
    }
    if (qn != k) return OM_E_FIELD;
    /* entries: the kept ones, then the new ones; ordered by folder, then path */
    for (i = 0; i < no; i++)
        if (in->keep[i]) {
            uint16_t f = om_be16(o->table + 32 * i + 0x18);
            if (f >= ofn || opos[f] == 0xFFFF) return OM_E_FIELD;
            m.ent[n] = (uint16_t)i; m.efold[n++] = cnew[opos[f]];
        }
    for (i = 0; i < nn; i++) {
        uint16_t f = om_be16(nw->table + 32 * i + 0x18);
        if (f >= nfn) return OM_E_FIELD;
        m.ent[n] = (uint16_t)(NB | i); m.efold[n++] = cnew[npos[f]];
    }
    if (n > OM_SCAN_MAXENT) return OM_E_FULL;
    for (i = 0; i < n; i++) ord[i] = (uint16_t)i;
    om_msort(ord, n, tmp, cmp_ent, &m);
    /* disc sets: Assign over the new images (in LIBRARY.IDX order); a kept set as it was, unless it lost an image */
    for (i = 0; i < n; i++) {
        uint16_t e = m.ent[ord[i]];
        if (!(e & NB)) continue;
        const uint8_t *r = erow(&m, e);
        items[nnew].path = epath(&m, e);
        items[nnew].product = in->nprod ? in->nprod[e & 0x7FFFu] : "";
        items[nnew].disc = r[0x10];
        items[nnew].total = r[0x11];
        nlist[nnew++] = (uint16_t)i;
    }
    if (nnew && (rc = om_ds_assign(items, nnew, nfl, p, left)) != OM_OK) return rc;
    memset(lost, 0, 4096);
    memset(setmap, 0, 2 * 4096);
    for (i = 0; i < no; i++)
        if (!in->keep[i]) lost[om_be16(o->table + 32 * i + 0x1A) >> 4] = 1;
    lost[0] = 0;
    for (i = 0; i < n; i++) {                                /* the box bit and the old set bits, per entry */
        uint16_t e = m.ent[ord[i]];
        const uint8_t *r = erow(&m, e);
        uint16_t fl = om_be16(r + 0x1A);
        const char *path = epath(&m, e);
        uint16_t box = (uint16_t)(fl & OM_LIB_BOX);
        if (!(e & NB) && m.efold[ord[i]] == 0 && !strchr(path, '/')) box = in->root_box ? OM_LIB_BOX : 0;
        eflag[i] = (uint16_t)(box | (e & NB ? 0 : (fl & 0xFFFCu)));
    }
    for (j = 1; j < 4096; j++) {                             /* a kept set that lost an image: as the rule re-forms it */
        uint16_t discs = 0, prim = 0;
        if (!lost[j]) continue;
        for (i = 0; i < n; i++)
            if ((eflag[i] >> 4) == j) {
                uint8_t d = erow(&m, m.ent[ord[i]])[0x10];
                if (d >= 1 && d <= 9) { discs |= (uint16_t)(1u << d); if (!(eflag[i] & 4u)) prim |= (uint16_t)(1u << d); }
            }
        for (i = 0; i < n; i++)
            if ((eflag[i] >> 4) == j) {
                uint8_t d = erow(&m, m.ent[ord[i]])[0x10];
                if (pop9(discs) < 2) eflag[i] &= OM_LIB_BOX;
                else if (d >= 1 && d <= 9 && !(prim & (1u << d))) { eflag[i] &= (uint16_t)~4u; prim |= (uint16_t)(1u << d); }
            }
    }
    for (i = 0; i <= nnew; i++) smap[i] = 0;
    for (i = 0, k = 0; i < n; i++) {                          /* ids again, by each set's first image */
        uint16_t e = m.ent[ord[i]], s, *slot;
        if (e & NB) {
            while (nlist[k] != i) k++;
            s = (uint16_t)(nfl[k] >> 4);
            slot = &smap[k];
            if (s) {                                         /* the new set's slot: its first image's */
                uint32_t x;
                for (x = 0; x < k && (nfl[x] >> 4) != s; x++) ;
                slot = &smap[x];
            }
            if (s && !*slot && sid < 4095u) *slot = (uint16_t)++sid;
            eflag[i] = (uint16_t)((eflag[i] & OM_LIB_BOX) | (s && *slot ? (*slot << 4) | (nfl[k] & 4u) : 0));
        } else {
            s = (uint16_t)(eflag[i] >> 4);
            if (s && !setmap[s] && sid < 4095u) setmap[s] = (uint16_t)++sid;
            eflag[i] = (uint16_t)((eflag[i] & (OM_LIB_BOX | 4u)) | (s && setmap[s] ? setmap[s] << 4 : 0));
            if (!(eflag[i] >> 4)) eflag[i] &= OM_LIB_BOX;
        }
    }
    /* LibraryIndex.Write */
    pl.out = out; pl.cap = cap; pl.nt = 0;
    pl.p_off = 64 + 32 * n + 8 * qn;
    if (pl.p_off + 1 + 4 > cap) return OM_E_FULL;
    memset(out, 0, pl.p_off + 1);
    pl.plen = 1;
    for (i = 0; i < n; i++) {
        uint16_t e = m.ent[ord[i]];
        const uint8_t *r = erow(&m, e);
        uint8_t *w = out + 64 + 32 * i;
        uint32_t po, to;
        const char *t = etitle(&m, e);
        if ((rc = put(&pl, epath(&m, e), 0, i, &po)) != OM_OK || (rc = put(&pl, t, 1, i, &to)) != OM_OK) return rc;
        memcpy(w, r, 0x14);                                  /* key, disc, disc total, area, image type */
        om_put32(w + 0x14, po);
        om_put16(w + 0x18, m.efold[ord[i]]);
        om_put16(w + 0x1A, (uint16_t)(eflag[i] | (*t ? OM_LIB_TITLE : 0)));
        om_put32(w + 0x1C, to);
        if (!(i & 63u)) om_yield();
    }
    for (i = 0; i < qn; i++) {
        uint8_t *w = out + 64 + 32 * n + 8 * i;
        uint32_t fo;
        uint16_t c = queue[i];
        if ((rc = put(&pl, fpath(&m, m.cf[c]), 0, n, &fo)) != OM_OK) return rc;
        om_put32(w, fo);
        om_put16(w + 4, c ? cnew[cpar[c]] : 0xFFFF);
        om_put16(w + 6, 0);
    }
    k = pl.p_off + pl.plen;
    om_put32(out + k, in->fp);
    memcpy(out, "OMSATLIB", 8);
    om_put16(out + 8, 1);
    om_put16(out + 10, 64);
    om_put32(out + 0x0C, n);
    om_put32(out + 0x10, 64);
    om_put32(out + 0x14, 32 * n);
    om_put32(out + 0x18, pl.p_off);
    om_put32(out + 0x1C, pl.plen);
    om_put32(out + 0x20, 0);
    om_put32(out + 0x24, om_crc32(0, out + 64, 32 * n));
    om_put32(out + 0x28, 64 + 32 * n); om_put32(out + 0x2C, 8 * qn);
    om_put32(out + 0x30, pl.p_off); om_put32(out + 0x34, pl.plen);
    om_put32(out + 0x38, k); om_put32(out + 0x3C, 4);
    *len = k + 4;
    return OM_OK;
}
