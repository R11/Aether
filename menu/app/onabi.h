/* menu/app/onabi.h -- Aether Online's overlay: what the menu (online.c, HWRAM) and ONLINE.BIN (menu/app/onnet.c with
 * R11's client online/ and saturn-io, and the screens menu/src/on*.c, linked to run in LWRAM at OM_LW_ONLINE) agree on.
 * ONLINE.BIN is built in the menu's own --app step against menu.elf's symbols and shipped in the menu's disc image;
 * tools/sbuild.py patches its CRC-32 into the menu's om_online_crc word, so a menu only ever runs the overlay it was
 * built with. A launch overwrites 0x200000.., so the overlay is never assumed alive after one. BSD-3-Clause. */
#ifndef OM_ONABI_H
#define OM_ONABI_H
#include <stdint.h>
#include "uiview.h"

#define OM_ON_MAGIC    "OMSATONL"
#define OM_ON_VERSION  3u          /* 3: draw takes the theme's colours (ondraw.c) */
#define OM_ON_ISO_NAME "ONLINE.BIN"         /* in the menu disc's root directory */

/* tick / press results */
#define OM_ON_F_SCREEN 1u                   /* an Online screen or dialog owns the keys and the picture */
#define OM_ON_F_ON     2u                   /* not offline: the menu ticks it every frame (the link's poll) */
#define OM_ON_F_MOVE   4u                   /* the press's sound */
#define OM_ON_F_OK     8u
#define OM_ON_F_BACK   16u
#define OM_ON_F_BODY   32u                  /* an Online screen covers the library (not a dialog over it): no panels */
#define OM_ON_F_ISTL   64u                  /* the connect screen: the start-up interstitial's scene (interstitial.h) */
#define OM_ON_KEY_ROW  0x0001u              /* press: A on the library's Online row (SGL's PER_DGT_* leave bit 0 free) */

typedef struct {
    char magic[8];
    uint32_t version;
    uint32_t img_len;                       /* bytes of the file: header, code, data */
    uint32_t bss_start, bss_end;            /* zeroed by the menu before init */
    int (*init)(void);                      /* < 0: Online could not start */
    uint32_t (*tick)(uint32_t frame);       /* once a frame while OM_ON_F_ON (the link's poll); OM_ON_F_* */
    uint32_t (*press)(uint16_t press, uint16_t rep);   /* fresh presses (SGL PER_DGT_* bits, or OM_ON_KEY_ROW) */
    void (*draw)(const om_style *s, uint16_t vis, uint32_t frame);   /* inside the menu's frame, while OM_ON_F_SCREEN */
    const char *(*badge)(void);             /* the Online row's line: "OFF", "ONLINE . n", "n INVITE" */
    void (*prelaunch)(void);                /* before LAUNCHER.BIN's body is read: LOADING sent, the UART quiet */
    void (*shutdown)(void);                 /* hang up, the UART released */
} om_on_hdr;
#endif
