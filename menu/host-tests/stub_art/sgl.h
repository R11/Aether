/* menu/host-tests/stub_art/sgl.h -- SGL's types as menu/ui/art.c and vdp1tex.h use them, for test_artonline (host).
 * BSD-3-Clause. */
#ifndef OM_STUB_ART_SGL_H
#define OM_STUB_ART_SGL_H
#include <stdint.h>
typedef uint8_t Uint8;
typedef int8_t Sint8;
typedef uint16_t Uint16;
typedef int16_t Sint16;
typedef uint32_t Uint32;
typedef int32_t Sint32;
typedef int32_t FIXED;
typedef struct { Uint16 Hsize, Vsize, CGadr, HVsize; } TEXTURE;
#endif
