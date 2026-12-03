/* menu/src/ldtext.h -- where the loading screen's text slots live in VDP1 VRAM (2026-12-03). Not in the menu's UI pool
 * (OM_VRAM_UI): only the loading screen draws them, and it rasterises them while black, so they sit in the boot-only
 * range after the loading screen's reflection, up to the version tag's LUT. The pool's top is then free for the cover
 * cache's fifth slot (OM_VRAM_CACHE2, menu/ui/art.c om_art_cache_claim). The range's other tenants (the boot animation,
 * the interstitial, the saver, the popups' and Online's pools) never draw while the loading screen is up; they do write
 * it in between, so the screen forgets its slots' contents at every run. A slot's size is uitext.c om_ut_alloc's.
 * BSD-3-Clause. */
#ifndef OM_LDTEXT_H
#define OM_LDTEXT_H
#include <stdint.h>
#include "omlayout.h"

#define OM_LDT_REFL      OM_VRAM_BOOTANIM               /* the reflection's 8 bpp texture, <= 160 x 32 = 5,120 B */
#define OM_LDT_REFL_MAX  5120u
#define OM_LDT_BASE      (OM_LDT_REFL + OM_LDT_REFL_MAX)
#define OM_LDT_END       OM_VRAM_VERTAG_L

static inline uint32_t om_ldt_slot(uint32_t cap, uint32_t h)
{   /* om_ut_alloc's bytes: LUT, the 4 bpp texture on 32 B, three band LUTs when marquee-capable */
    cap = (cap + 7u) & ~7u;
    if (cap > 504u) cap = 504u;
    if (h > 21u) h = 21u;
    return 32u + ((cap / 2u * h + 31u) & ~31u) + (cap >= 128u ? 96u : 0u);
}

/* the screen's slots: the label, two title and two meta lines, the three steps plain and in progress, the hint, the
 * status line and the NO ART text (loading.c om_loading_alloc, in this order) */
static inline uint32_t om_ldt_bytes(uint32_t hl, uint32_t hh, uint32_t hs)
{
    return om_ldt_slot(128u, hl) + 2u * (om_ldt_slot(504u, hh) + om_ldt_slot(504u, hs)) + 6u * om_ldt_slot(176u, hs) +
           om_ldt_slot(168u, hs) + om_ldt_slot(504u, hs) + om_ldt_slot(40u, hs);
}
#endif
