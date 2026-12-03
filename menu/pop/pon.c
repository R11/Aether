/* menu/pop/pon.c -- the Aether Online popup's entry points (popabi.h OM_POP_ONLINE), in DIAG.BIN: open / key / draw /
 * close around its model (ponline.h) and its tiles' art. DIAG.BIN is a quarter of POPUP.BIN's size, so this popup opens
 * faster than the others, and POPUP.BIN keeps its room (popup.c loads the image a popup's kind needs).
 *
 * The art: each online folder's FOLDER art in ART.PAK (spec §5.2 folder art: key "F" + FNV-1a-32 of the folder's path,
 * disc 0, a 160 x 160 big-endian RGB555 hero, artjob.c's), read from the card while the popup is open -- the art job
 * cannot run then, its stage is under this overlay (popup.h) -- a sector a frame into the lent decode canvas, and
 * each 64 x 64 output row written to VDP1 VRAM (a 2 x 2 average at 2.5:1) as soon as its source rows are in: the tile
 * fills in from the top. The blob's CRC is checked at its end (art.c's rule): a bad one shows the drawn tile instead.
 * ART.PAK is the one file open besides the music (the 2-file rule: om_art_lend closed the art job's before the open),
 * refilled between the reads, and closed when the art is in or the popup closes. BSD-3-Clause. */
#include <string.h>
#include "audio.h"
#include "omlayout.h"
#include "pdraw.h"
#include "ponline.h"
#include "popabi.h"
#include "satiator.h"
#include "sd.h"
#include "v1.h"

static om_pon s_on;                         /* the model and the tiles (pdraw.h); .bss, zeroed by the menu at open */
static const uint8_t *s_canvas;             /* the lent decode canvas: one hero at a time */
static int s_fd;                            /* ART.PAK while the art is read; -1 closed (set at open) */
static uint32_t s_at, s_got, s_crc;         /* the read's position (sd.h om_sd_read_seq), bytes in, their CRC */
static uint8_t s_cur;                       /* the tile being read; 0xFF none (set at open) */

#define HERO_W 160u
#define HERO_BYTES (HERO_W * HERO_W * 2u)
#define SECTORS_A_FRAME 1u                  /* a 2 KB read can take 7-8 ms on a real card (b7fb582): one a frame, as the art job */

static void close_art(void)
{
    if (s_fd >= 0) s_close(s_fd);
    s_fd = -1;
}

int om_pon_open(const om_pop_req *r, char *why, uint32_t why_cap)
{
    om_pon *o = &s_on;
    uint8_t have[OM_PO_NT];
    uint16_t games[OM_PO_NT];
    uint32_t t;
    s_fd = -1;
    s_cur = 0xFF;
    for (t = 0; t < OM_PO_NT; t++) {
        uint16_t f = r->bucket[t];
        have[t] = f && r->tree && f < r->tree->nfolders;
        games[t] = have[t] && r->lib ? om_po_games(r->lib->table, r->lib->count, r->tree->parent, r->tree->nfolders, f) : 0;
    }
    om_po_open(&o->m, r->online, have, games);
    if (!r->tables || r->tables_cap < HERO_BYTES || ((uintptr_t)r->tables & 3u) || om_pd_online_open(r, o) != 0) {
        strncpy(why, "Popup: no memory", why_cap - 1);
        return OM_E_FULL;
    }
    s_canvas = r->tables;
    for (t = 0; t < OM_PO_NT; t++) {                 /* the art each folder has: read in the key calls that follow */
        char key[10];
        if (!have[t] || !r->art) continue;
        om_folder_key(r->tree->fpath[r->bucket[t]], key);
        if (om_artpak_find(r->art, key, 0, &o->e[t]) && (o->e[t].flags & OM_ART_HERO) && o->e[t].hero_w == HERO_W &&
            o->e[t].hero_h == HERO_W && om_art_check(r->art, &o->e[t]) == OM_OK) {
            o->art[t] = OM_PON_LOADING;
            o->pos[t] = om_art_blob_pos(r->art, o->e[t].hero_sec);
        }
    }
    return 0;
}

/* output row y of tile t from the canvas: each pixel the average of the 2 x 2 source pixels at (2.5x, 2.5y); a dimmed
 * folder's art at 3/8 over the panel's colour */
static void out_row(uint32_t t, uint32_t y)
{
    const om_pon *o = &s_on;
    uint16_t row[OM_PO_ART], bg = o->bg;
    uint32_t x, sy = y * 5u / 2u, dim = !om_po_ready(&o->m, t);
    for (x = 0; x < OM_PO_ART; x++) {
        const uint8_t *p = s_canvas + (sy * HERO_W + x * 5u / 2u) * 2u;
        uint32_t k, r = 0, g = 0, b = 0, n = 0;
        for (k = 0; k < 4; k++) {
            const uint8_t *q = p + (k & 1u) * 2u + (k >> 1) * HERO_W * 2u;
            uint32_t c = (uint32_t)q[0] << 8 | q[1];
            if (!(c & 0x8000u)) continue;              /* 0x0000: transparent (spec §5.2) */
            r += c & 31u; g += c >> 5 & 31u; b += c >> 10 & 31u; n++;
        }
        if (!n) { row[x] = 0; continue; }
        if (n == 4u) { r = (r + 2u) >> 2; g = (g + 2u) >> 2; b = (b + 2u) >> 2; }   /* opaque art: no division */
        else { r = (r + n / 2u) / n; g = (g + n / 2u) / n; b = (b + n / 2u) / n; }
        if (dim) {
            r = (r * 3u + (bg & 31u) * 5u) >> 3;
            g = (g * 3u + (bg >> 5 & 31u) * 5u) >> 3;
            b = (b * 3u + (bg >> 10 & 31u) * 5u) >> 3;
        }
        row[x] = (uint16_t)(0x8000u | b << 10 | g << 5 | r);
    }
    om_v1_write(o->tex[t] + y * OM_PO_ART * 2u, row, OM_PO_ART);
}

/* one frame's share of the art: up to SECTORS_A_FRAME sectors of the tile being read, and every output row they
 * complete */
static void art_step(void)
{
    om_pon *o = &s_on;
    uint32_t k;
    if (s_cur == 0xFF) {                             /* the next tile to read */
        for (k = 0; k < OM_PO_NT && o->art[k] != OM_PON_LOADING; k++) {}
        if (k == OM_PO_NT) { close_art(); return; }
        if (s_fd < 0) {
            s_fd = om_sd_open(OM_PATH_ARTPAK);
            s_at = OM_SD_AT_NONE;
            if (s_fd < 0) { for (k = 0; k < OM_PO_NT; k++) if (o->art[k] == OM_PON_LOADING) o->art[k] = OM_PON_NONE; return; }
        }
        s_cur = (uint8_t)k;
        s_got = s_crc = 0;
        o->rows[k] = 0;
    }
    for (k = 0; k < SECTORS_A_FRAME && s_got < HERO_BYTES; k++) {
        uint32_t n = HERO_BYTES - s_got > OM_SECTOR ? OM_SECTOR : HERO_BYTES - s_got;
        if (om_sd_read_seq(s_fd, &s_at, o->pos[s_cur] + s_got, (uint8_t *)s_canvas + s_got, n) != 0) {
            o->art[s_cur] = OM_PON_NONE;               /* the drawn tile; the next folder's art still tried */
            s_cur = 0xFF;
            return;
        }
        s_crc = om_crc32(s_crc, s_canvas + s_got, n);
        s_got += n;
        om_audio_tick();                               /* the music's refill between the reads */
    }
    /* output row y needs source rows up to 2.5y + 1 */
    while (o->rows[s_cur] < OM_PO_ART && (o->rows[s_cur] * 5u / 2u + 2u) * HERO_W * 2u <= s_got)
        out_row(s_cur, o->rows[s_cur]++);
    if (s_got == HERO_BYTES) {
        /* folder art is a hero alone (spec §5.2), so the staged bytes are the hero's: art.c's CRC rule */
        o->art[s_cur] = (o->e[s_cur].flags & (OM_ART_THUMB | OM_ART_JP)) || s_crc == o->e[s_cur].blob_crc
                        ? OM_PON_READY : OM_PON_NONE;
        s_cur = 0xFF;
    }
}

uint32_t om_pon_key(uint16_t press, uint16_t rep)
{
    om_pon *o = &s_on;
    uint16_t k = press;
    uint32_t f;
    if ((rep & press) & (OM_PO_K_L | OM_PO_K_R)) k |= OM_PO_K_REP;
    art_step();                                      /* every frame (the menu calls key every frame a popup is open) */
    if (!press) return 0;
    f = om_po_key(&o->m, (uint16_t)(k & (OM_PO_K_U | OM_PO_K_D | OM_PO_K_L | OM_PO_K_R | OM_PO_K_A | OM_PO_K_B |
                                         OM_PO_K_REP)));
    if (f & OM_PO_DENIED) return OM_POP_SFX_ERR;
    if (f & OM_PO_CONNECT) return OM_POP_CLOSED | OM_POP_GO_ONLINE | OM_POP_SFX_OK;
    if (f & OM_PO_OPEN) return OM_POP_CLOSED | OM_POP_GO_FOLDER | (uint32_t)(o->m.sel - 1u) << 8 | OM_POP_SFX_OK;
    if (f & OM_PO_CLOSE) return OM_POP_CLOSED | OM_POP_SFX_BACK;
    return (f & OM_PO_MOVED) ? OM_POP_SFX_MOVE : 0;
}

void om_pon_draw(uint16_t vis, uint32_t frame) { om_pd_online_draw(&s_on, vis, frame); }

void om_pon_close(void) { close_art(); }
