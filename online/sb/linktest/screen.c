/* screen.c - see screen.h; the register setup is ui.c's. */

#include <stdint.h>

#include <saturn_base/font_8x8.h>

#include "screen.h"

#define VDP2_REG(off) (*(volatile uint16_t*)(0x25F80000u + (off)))
#define VRAM16        ((volatile uint16_t*)0x25E00000u)
#define CRAM16        ((volatile uint16_t*)0x25F00000u)
#define CHAR_OFF 0x0000u
#define PNT_OFF  0x4000u
#define BACK_OFF 0x6000u
#define RGB(r, g, b) ((uint16_t)(0x8000u | ((b) << 10) | ((g) << 5) | (r)))
#define PAINT_TILE 0x100u           /* 14 solid tiles, tile t all colour t + 1, after the font */
#define PAINT_PAL  6                /* palettes 6-10: the paint colours, 14 a palette */

static uint16_t s_shadow[SCR_ROWS * SCR_COLS];

void scr_init(void)
{
    static const uint16_t fg[6] = { RGB(28, 30, 31), RGB(31, 28, 12), RGB(14, 16, 20), RGB(12, 28, 31),
                                    RGB(8, 28, 10), RGB(31, 10, 8) };
    VDP2_REG(0x00) = 0;
    for (uint32_t off = 0; off < 0x120; off += 2) VDP2_REG(off) = 0;
    for (uint32_t i = 0; i < 0x7000u / 2; i++) VRAM16[i] = 0;
    for (int i = 0; i < 6 * 16; i++) CRAM16[i] = 0;
    for (int b = 0; b < 6; b++) CRAM16[b * 16 + 15] = fg[b];
    saturn_font_to_4bpp(15, (uint8_t*)(0x25E00000u + CHAR_OFF));
    for (uint32_t t = 0; t < 14; t++) {
        uint16_t v = (uint16_t)((t + 1) * 0x1111u);
        for (uint32_t i = 0; i < 16; i++) VRAM16[(CHAR_OFF + (PAINT_TILE + t) * 32u) / 2 + i] = v;
    }
    for (uint32_t c = 1; c <= 60; c++) {
        uint32_t r = 6 + (c * 7) % 26, g = 6 + (c * 13) % 26, b = 6 + (c * 23) % 26;
        CRAM16[(PAINT_PAL + (c - 1) / 14) * 16 + 1 + (c - 1) % 14] = RGB(r, g, b);
    }
    VRAM16[BACK_OFF / 2] = RGB(2, 3, 9);
    for (int i = 0; i < SCR_ROWS * SCR_COLS; i++) s_shadow[i] = 0;
    VDP2_REG(0x10) = 0x0044;   /* CYCA0: T0-T1 NBG0 names, T2-T3 NBG0 characters */
    for (uint32_t off = 0x12; off <= 0x1E; off += 2) VDP2_REG(off) = 0xFFFF;
    VDP2_REG(0x28) = 0x0000;   /* CHCTLA: NBG0 16 colours, cells, 1x1 */
    VDP2_REG(0x30) = 0x8000;   /* PNCN0: 1-word names */
    VDP2_REG(0x40) = (uint16_t)((PNT_OFF / 0x2000u) << 8 | (PNT_OFF / 0x2000u));
    VDP2_REG(0x42) = VDP2_REG(0x40);
    VDP2_REG(0x78) = 0x0001;
    VDP2_REG(0x7C) = 0x0001;
    VDP2_REG(0xAC) = 0x0000;
    VDP2_REG(0xAE) = (uint16_t)(BACK_OFF / 2);
    VDP2_REG(0xF8) = 0x0007;
    VDP2_REG(0x20) = 0x0001;   /* BGON: NBG0 */
    VDP2_REG(0x00) = 0x8000;   /* display on, 320x224 */
}

void scr_row(int row, int col, int colour, const char* s)
{
    if (row < 0 || row >= SCR_ROWS) return;
    for (int c = col; c < SCR_COLS; c++) {
        int ch = *s ? (unsigned char)*s++ : ' ';
        int idx = ch - SATURN_FONT_FIRST_CHAR;
        uint16_t w = (idx <= 0 || idx >= SATURN_FONT_CHAR_COUNT) ? 0 : (uint16_t)((colour & 0xF) << 12 | idx);
        int k = row * SCR_COLS + c;
        if (w != s_shadow[k]) {
            VRAM16[PNT_OFF / 2 + row * 64 + c] = w;
            s_shadow[k] = w;
        }
    }
}

void scr_clear(void)
{
    for (int k = 0; k < SCR_ROWS * SCR_COLS; k++) {
        VRAM16[PNT_OFF / 2 + (k / SCR_COLS) * 64 + k % SCR_COLS] = 0;
        s_shadow[k] = 0;
    }
}

void scr_paint(int row, int col, int colour)
{
    uint16_t w = colour <= 0 || colour > 60 ? 0 : (uint16_t)((PAINT_PAL + (colour - 1) / 14) << 12 |
                                                              (PAINT_TILE + (colour - 1) % 14));
    int k = row * SCR_COLS + col;
    if (row < 0 || row >= SCR_ROWS || col < 0 || col >= SCR_COLS || w == s_shadow[k]) return;
    VRAM16[PNT_OFF / 2 + row * 64 + col] = w;
    s_shadow[k] = w;
}
