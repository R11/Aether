/* aether_mark.h - made by mkmark.py; do not edit. The mark as 1bpp layers (MSB first), dim to bright. */
#ifndef AETHER_MARK_INCLUDED
#define AETHER_MARK_INCLUDED

#include <stdint.h>

#define AETHER_MARK_W 72
#define AETHER_MARK_H 44
#define AETHER_MARK_LAYERS 3

extern const uint32_t aether_mark_rgb[AETHER_MARK_LAYERS];   /* 0xRRGGBB */
extern const uint8_t aether_mark_bits[AETHER_MARK_LAYERS][AETHER_MARK_H * AETHER_MARK_W / 8];

#endif
