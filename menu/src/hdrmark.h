/* menu/src/hdrmark.h -- which wordmark the menu's header shows (folders.c draw_header), from ONLINE.BIN's flags
 * (onabi.h). AETHER over ONLINE only while an Online screen or dialog is up; the library shows the plain AETHER mark,
 * online or not (hardware 2026-12-02: back in the game list from the Online screens the header kept the ONLINE mark,
 * as the library's status chip, OM_ON_F_CHIP, also selected it). Read every frame: nothing to restore after a popup
 * or the screensaver. BSD-3-Clause. */
#ifndef OM_HDRMARK_H
#define OM_HDRMARK_H
#include <stdint.h>
#include "onabi.h"

static inline int om_hdr_online_mark(uint32_t flags) { return (flags & (OM_ON_F_SCREEN | OM_ON_F_BODY)) != 0; }
#endif
