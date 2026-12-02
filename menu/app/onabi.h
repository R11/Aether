/* menu/app/onabi.h -- Aether Online's overlay: what the menu (online.c, HWRAM) and ONLINE.BIN (menu/app/onnet.c with
 * R11's client online/ and saturn-io, and the screens menu/src/on*.c, linked to run in LWRAM at OM_LW_ONLINE) agree on.
 * ONLINE.BIN is built in the menu's own --app step against menu.elf's symbols and shipped in the menu's disc image;
 * tools/sbuild.py patches its CRC-32 into the menu's om_online_crc word, so a menu only ever runs the overlay it was
 * built with. A launch overwrites 0x200000.., so the overlay is never assumed alive after one. BSD-3-Clause. */
#ifndef OM_ONABI_H
#define OM_ONABI_H
#include <stdint.h>

#define OM_ON_MAGIC    "OMSATONL"
#define OM_ON_VERSION  1u
#define OM_ON_ISO_NAME "ONLINE.BIN"         /* in the menu disc's root directory */

typedef struct {
    char magic[8];
    uint32_t version;
    uint32_t img_len;                       /* bytes of the file: header, code, data */
    uint32_t bss_start, bss_end;            /* zeroed by the menu before init */
    int (*init)(void);                      /* < 0: Online could not start */
    void (*tick)(uint32_t frame);           /* once a frame while online (the link's poll) */
    uint32_t (*press)(uint16_t press, uint16_t rep);   /* one frame's fresh presses (SGL PER_DGT_* bits) */
    void (*draw)(uint16_t vis, uint32_t frame);         /* inside the menu's frame */
    void (*prelaunch)(void);                /* before LAUNCHER.BIN's body is read: LOADING sent, the UART quiet */
    void (*shutdown)(void);                 /* hang up, the UART released */
} om_on_hdr;
#endif
