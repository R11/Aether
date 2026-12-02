/* screen.c - the panel's screen on VDP1: saturn-libs glyph-sprite text and the Satiator menu's window box.
 * VDP2 shows only the back screen. No SGL and no interrupts.
 * Aether's variant: Aether's colours, and over a small window (connecting, starting, messages) the Aether mark and
 * AETHER ONLINE, with R11's credit below; the panel (panel/panel.c) is R11's, unchanged. */

#include <string.h>

#include <saturn_base/fonts.h>
#include <saturn_vdp1.h>
#include <saturn_vdp1/regs.h>
#include <saturn_vdp1/text.h>

#include "aether_mark.h"
#include "screen.h"

#define R16(a)        (*(volatile uint16_t*)(a))
#define VDP1_VRAM     0x25C00000u
#define VDP1_TVMR     R16(0x25D00000u)
#define VDP1_FBCR     R16(0x25D00002u)
#define VDP1_PTMR     R16(0x25D00004u)
#define VDP1_EWDR     R16(0x25D00006u)
#define VDP1_EWLR     R16(0x25D00008u)
#define VDP1_EWRR     R16(0x25D0000Au)
#define VDP2_VRAM     0x25E00000u
#define VDP2_CRAM     0x25F00000u
#define VDP2_REG(off) R16(0x25F80000u + (off))

#define RGB(r, g, b)  ((uint16_t)(0x8000u | ((b) << 10) | ((g) << 5) | (r)))
#define HEX(x)        RGB(((x) >> 19) & 31u, ((x) >> 11) & 31u, ((x) >> 3) & 31u)     /* 0xRRGGBB */

/* Aether's launcher colours (menu/launcher/lgfx.c): background, accents, text */
#define AE_BG    HEX(0x04081Au)
#define AE_BOX   HEX(0x0A1438u)
#define AE_EDGE  HEX(0x1C3C8Cu)
#define AE_ACC   HEX(0x409CFFu)
#define AE_ACC2  HEX(0x78C8FFu)
#define AE_TEXT  HEX(0xE8EEF8u)
#define AE_INK   HEX(0xC9D3EAu)
#define AE_DIM   HEX(0x6F86B8u)

#define TITLE       "AETHER ONLINE"
#define TITLE_LEN   13
#define TITLE_W     (TITLE_LEN * 16)                /* drawn at twice the 8x8 font */
#define CREDIT      "switchboard by R11"
#define MARK_X      ((320 - AETHER_MARK_W) / 2)
#define MARK_Y      12
#define TITLE_Y     (MARK_Y + AETHER_MARK_H + 6)
#define HEAD_END    (TITLE_Y + 16 + 4)             /* a window from here down leaves room for the header */
#define MARK_BYTES  (AETHER_MARK_H * AETHER_MARK_W / 2)
#define TITLE_BYTES (16 * TITLE_W / 2)

static struct { int x, y, w, h; } s_box;
static struct { int16_t x, y; uint16_t colour; char s[40]; } s_text[12];
static int s_ntext;
static panel_row_t s_rows[PANEL_LIST_ROWS];
static int s_nrows, s_list_x, s_list_y, s_cursor;

/* The iapetus font8x8 glyph 0x10: the Satiator menu's list cursor. */
static const uint8_t k_cursor_bits[8] = { 0x80, 0xE0, 0xF8, 0xFE, 0xF8, 0xE0, 0x80, 0x00 };
static const saturn_font_desc_t k_cursor_font = { "cursor", k_cursor_bits, 8, 8, 8, 0x10, 1, 1 };
static int s_cursor_font;
static uint32_t s_mark_tex, s_title_tex;

static uint16_t colour(int c)
{
    return c == PANEL_CAPTION ? AE_TEXT : c == PANEL_GREY ? AE_DIM : AE_INK;
}

static void reset_vdp(void)
{
    volatile uint16_t* p;
    uint32_t i;
    for (i = 0; i < 0x200; i += 2) VDP2_REG(i) = 0;     /* also TVMD: display off */
    VDP1_PTMR = 0;
    for (p = (volatile uint16_t*)VDP1_VRAM, i = 0; i < 0x40000; i++) p[i] = 0;
    *(volatile uint16_t*)VDP1_VRAM = 0x8000;            /* draw end */
    VDP1_TVMR = 0;                                       /* 16 bpp */
    VDP1_FBCR = 0;                                       /* erase and change every field */
    VDP1_EWDR = 0;
    VDP1_EWLR = 0;
    VDP1_EWRR = (320 / 8) << 9 | 223;
    VDP2_REG(0xE0) = 0x0020;                             /* SPCTL: sprite pixels palette or RGB by MSB */
    VDP1_PTMR = 2;                                       /* draw the list at every frame change */
    for (p = (volatile uint16_t*)VDP2_VRAM, i = 0; i < 0x40000; i++) p[i] = 0;
    for (p = (volatile uint16_t*)VDP2_CRAM, i = 0; i < 0x800; i++) p[i] = 0;
    VDP2_REG(0xAC) = 0x0003;                             /* back screen: the last VRAM word, Aether's */
    VDP2_REG(0xAE) = 0xFFFF;
    *(volatile uint16_t*)(VDP2_VRAM + 0x7FFFEu) = AE_BG;
    for (i = 0x010; i <= 0x01E; i += 2) VDP2_REG(i) = 0xFFFF;   /* VRAM cycle patterns: no access */
    VDP2_REG(0x010) = 0x15EE;
    VDP2_REG(0x012) = 0x44EE;
    VDP2_REG(0x020) = 0;                                 /* BGON: no backgrounds */
    for (i = 0xF0; i <= 0xF6; i += 2) VDP2_REG(i) = 0x0101;     /* sprite priorities */
}

/* The mark's layers, then AETHER ONLINE at twice the font's size, as 4bpp sprites after the fonts. */
static void upload_header(void)
{
    static uint8_t one[16 * TITLE_W / 8], four[TITLE_BYTES > MARK_BYTES ? TITLE_BYTES : MARK_BYTES];
    const saturn_font_desc_t* f = &saturn_font_default;
    s_mark_tex = saturn_vdp1_text_tex_end();
    for (int k = 0; k < AETHER_MARK_LAYERS; k++) {
        for (int y = 0; y < AETHER_MARK_H; y++)
            saturn_font_convert_row_wide(&aether_mark_bits[k][y * AETHER_MARK_W / 8], &four[y * AETHER_MARK_W / 2],
                                         AETHER_MARK_W / 8, 1);
        (void)saturn_vdp1_upload(s_mark_tex + (uint32_t)k * MARK_BYTES, four, MARK_BYTES);
    }
    s_title_tex = s_mark_tex + AETHER_MARK_LAYERS * MARK_BYTES;
    memset(one, 0, sizeof(one));
    for (int i = 0; i < TITLE_LEN; i++) {
        int g = saturn_font_index(f, (unsigned char)TITLE[i]);
        if (g < 0) continue;
        for (int r = 0; r < 8 && r < f->cell_height; r++) {
            uint8_t b = f->data_1bpp[((uint32_t)g * f->cell_height + (uint32_t)r) * f->bytes_per_row_1bpp];
            uint16_t w = 0;
            for (int x = 0; x < 8; x++)
                if (b & (0x80u >> x)) w |= (uint16_t)(0xC000u >> (2 * x));
            for (int d = 0; d < 2; d++) {
                one[(2 * r + d) * (TITLE_W / 8) + 2 * i] = (uint8_t)(w >> 8);
                one[(2 * r + d) * (TITLE_W / 8) + 2 * i + 1] = (uint8_t)w;
            }
        }
    }
    for (int y = 0; y < 16; y++)
        saturn_font_convert_row_wide(&one[y * (TITLE_W / 8)], &four[y * (TITLE_W / 2)], TITLE_W / 8, 1);
    (void)saturn_vdp1_upload(s_title_tex, four, TITLE_BYTES);
}

void screen_init(void)
{
    reset_vdp();
    saturn_vdp1_register_regs_pal();
    saturn_vdp1_init(320, 224);
    saturn_vdp1_text_reset();
    saturn_vdp1_font_add(&saturn_font_default);
    s_cursor_font = saturn_vdp1_font_add(&k_cursor_font);
    upload_header();
    saturn_vdp1_begin_frame();
    saturn_vdp1_end_frame();
    VDP2_REG(0x000) = 0x8000;                            /* TVMD: display on, 320x224 */
}

void screen_off(void)
{
    VDP1_PTMR = 0;
    *(volatile uint16_t*)VDP1_VRAM = 0x8000;
    for (uint32_t i = 0xF0; i <= 0xF6; i += 2) VDP2_REG(i) = 0;
}

static void d_begin(void* u)
{
    (void)u;
    s_box.w = 0;
    s_ntext = s_nrows = 0;
    s_cursor = -1;
}

static void d_window(void* u, int x, int y, int w, int h)
{
    (void)u;
    s_box.x = x; s_box.y = y; s_box.w = w; s_box.h = h;
}

static void d_text(void* u, int x, int y, int c, const char* s)
{
    (void)u;
    if (s_ntext == (int)(sizeof(s_text) / sizeof(s_text[0]))) return;
    s_text[s_ntext].x = (int16_t)x;
    s_text[s_ntext].y = (int16_t)y;
    s_text[s_ntext].colour = colour(c);
    strncpy(s_text[s_ntext].s, s, sizeof(s_text[0].s) - 1);
    s_text[s_ntext].s[sizeof(s_text[0].s) - 1] = '\0';
    s_ntext++;
}

static void d_list(void* u, int x, int y, const panel_row_t* rows, int n, int cursor)
{
    (void)u;
    if (n > PANEL_LIST_ROWS) n = PANEL_LIST_ROWS;
    memcpy(s_rows, rows, sizeof(*rows) * (size_t)n);
    s_nrows = n;
    s_list_x = x;
    s_list_y = y;
    s_cursor = cursor;
}

/* The command list is redrawn by VDP1 every field; it is rewritten only when the screen changes. */
static void d_end(void* u)
{
    const uint16_t fill = AE_BOX, light = AE_ACC, dark = AE_EDGE, bar = AE_EDGE;
    (void)u;
    saturn_vdp1_begin_frame();
    if (s_box.w) {
        int x = s_box.x, y = s_box.y, w = s_box.w, h = s_box.h;
        saturn_vdp1_submit_quad((int16_t)x, (int16_t)y, (uint16_t)w, (uint16_t)h, fill);
        saturn_vdp1_submit_quad((int16_t)x, (int16_t)y, (uint16_t)w, 1, light);
        saturn_vdp1_submit_quad((int16_t)x, (int16_t)y, 1, (uint16_t)h, dark);
        saturn_vdp1_submit_quad((int16_t)x, (int16_t)(y + h - 1), (uint16_t)w, 1, dark);
        saturn_vdp1_submit_quad((int16_t)(x + w - 1), (int16_t)y, 1, (uint16_t)h, dark);
        saturn_vdp1_submit_quad((int16_t)(x + 2), (int16_t)(y + 2), (uint16_t)(w - 4), 12, bar);
        saturn_vdp1_submit_quad((int16_t)(x + 2), (int16_t)(y + 14), (uint16_t)(w - 4), 1, AE_ACC2);
        if (w < 300 && y >= HEAD_END) {          /* a small window: the mark and AETHER ONLINE above it */
            for (int k = 0; k < AETHER_MARK_LAYERS; k++)
                saturn_vdp1_submit_glyph(MARK_X, MARK_Y, AETHER_MARK_W, AETHER_MARK_H,
                                         s_mark_tex + (uint32_t)k * MARK_BYTES, HEX(aether_mark_rgb[k]));
            saturn_vdp1_submit_glyph((320 - TITLE_W) / 2, TITLE_Y, TITLE_W, 16, s_title_tex, AE_ACC2);
        } else if (w < 300 && y >= 26) {
            saturn_vdp1_draw_text((320 - 8 * TITLE_LEN) / 2, (int16_t)(y - 14), TITLE, AE_ACC2);
        }
        if (w < 300 && y + h <= 204) saturn_vdp1_draw_text((320 - 8 * 18) / 2, 208, CREDIT, AE_DIM);
        int cap = 0;                             /* the full window: AETHER ONLINE at the title bar's right */
        for (int i = 0; i < s_ntext; i++)
            if (s_text[i].y == y + 4 && s_text[i].x < x + 16) cap = (int)strlen(s_text[i].s);
        int tx = x + w - 6 - 8 * TITLE_LEN;
        if (w >= 300 && x + 6 + 8 * cap + 16 <= tx) saturn_vdp1_draw_text((int16_t)tx, (int16_t)(y + 4), TITLE, AE_ACC2);
    }
    for (int i = 0; i < s_ntext; i++) saturn_vdp1_draw_text(s_text[i].x, s_text[i].y, s_text[i].s, s_text[i].colour);
    for (int r = 0; r < s_nrows; r++) {
        int16_t y = (int16_t)(s_list_y + 8 * r);
        saturn_vdp1_draw_text((int16_t)s_list_x, y, s_rows[r].text, colour(s_rows[r].grey ? PANEL_GREY : PANEL_INK));
        if (r == s_cursor) {
            saturn_vdp1_font_select(s_cursor_font);
            saturn_vdp1_draw_text((int16_t)(s_list_x - 16), y, "\x10", AE_ACC2);
            saturn_vdp1_font_select(0);
        }
    }
    saturn_vdp1_end_frame();
}

const panel_draw_t screen_ops = { 0, d_begin, d_window, d_text, d_list, d_end };
