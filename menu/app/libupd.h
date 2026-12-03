/* menu/app/libupd.h -- a card whose LIBRARY.IDX is stale or missing (card.c): LIBUPD.BIN, an overlay the menu reads from
 * its own disc into LWRAM (OM_LW_ONLINE: Aether Online's window, free while the card loads; libupd.ld) only on such a
 * start-up. It brings LIBRARY.IDX up to date and writes it (sdwrite.h's write-then-replace): the stale index's entries
 * for the root names still on the card kept as they are (the Card Manager's titles, keys, disc sets), the new names
 * scanned, the result ordered as the Card Manager's own index (menu/src/libfix.h). The next start-up reads it. A card
 * scan, the stale index kept for a card too big to scan, and LIBRARY.IDX.NEW's recovery live here too. On the host the
 * menu's call runs it directly. BSD-3-Clause. */
#ifndef OM_LIBUPD_H
#define OM_LIBUPD_H
#include <stdint.h>
#include "card.h"

#define OM_LU_MAGIC    "OMSATLUP"
#define OM_LU_VERSION  1u
#define OM_LU_ISO_NAME "LIBUPD.BIN"        /* in the menu disc's root directory */
#define OM_LU_CRC_UNSET 0x4C555021u        /* om_libupd_crc's placeholder; sbuild writes LIBUPD.BIN's CRC there */

typedef int (*om_lu_fn)(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx);
typedef struct {
    char magic[8];
    uint32_t version, img_len, bss_start, bss_end;   /* .bss zeroed by the menu before run */
    om_lu_fn run;
} om_lu_hdr;

/* what the last run did (tests; LIBUPD.BIN's own .bss on the console) */
typedef struct {
    uint32_t added, removed, kept, scanned, len, reread;   /* reread: kept images' IP.BIN read again (disc sets) */
    int incremental, recovered, wrote, write_rc, fallback, user_full;   /* user_full: USEREDIT.INI past the room kept */
    uint32_t checked, changed, gone, next;   /* folder rows listed, changed inside, gone; LIBCHK.BIN's next row */
    int cut;                                 /* the clock stopped the listings: the rest at the next start-up */
} om_lu_stats;
extern om_lu_stats om_lu_last;

/* the menu's: c, b as om_card_load left them (LIBRARY.IDX read into b->lib and opened when c->idx_rc is 0) */
int om_libupd(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx);
int om_libupd_run(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx);
#endif
