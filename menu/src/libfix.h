/* menu/src/libfix.h -- LIBRARY.IDX as the Card Manager writes it, from the console: the stale index's entries for the
 * card root's names that are still there (each kept as it is: key, title, disc numbers, disc set) merged with a scan of
 * the names that are new, ordered as one whole scan of the card would order them (folders in the scan's breadth-first
 * order, entries by folder then path), the disc sets numbered again (DiscSets.cs Assign for the new images; a kept set
 * that lost an image re-formed or dropped), and written with LibraryIndex.Write's string pool (every string once, in
 * first use order). With no stale index it is the card builders' scan + DiscSets.Apply, byte for byte. Portable; the
 * console runs it in LIBUPD.BIN (menu/app/libupd.c). BSD-3-Clause. */
#ifndef OM_LIBFIX_H
#define OM_LIBFIX_H
#include <stdint.h>
#include "libidx.h"

/* DiscSets.Assign (tools/omsat/discsets.py, contract/fixtures/discsets.json): flags[i] = set id << 4 | 4 for an
 * alternate, 0 in no set. scratch: about 300 B an image with a CD-n/m of 2..9 discs. OM_E_FULL when it does not fit. */
typedef struct { const char *path, *product; uint8_t disc, total; } om_ds_item;
int om_ds_assign(const om_ds_item *it, uint32_t n, uint16_t *flags, uint8_t *scratch, uint32_t cap);
/* the masked path (every disc number '#'); stem: cut just after its first disc token. out: strlen(s) + 1 bytes */
void om_ds_mask(const char *s, char *out, int stem);

typedef struct {
    const om_libidx *old;         /* the stale index; NULL: none */
    const uint8_t *keep;          /* old->count entry bytes then old->nfolders folder bytes: 1 = still on the card */
    const om_libidx *nw;          /* a scan of the new names only (its folder 0 is the card root); NULL: none */
    const char *const *nprod;     /* nw's entries' IP.BIN product numbers ("" or NULL: none) */
    int root_box;                 /* the card root has a BOX.TGA: the box flag of its loose images */
    uint32_t fp;                  /* the card root's fingerprint */
} om_lf_in;
/* out: the whole LIBRARY.IDX (build date 0). arena: about 24 B an entry and 12 B a folder, + 8 KB. OM_E_FULL: out or
 * arena too small, or past the scan's caps (2,048 entries, 1,024 folders). */
int om_lf_merge(const om_lf_in *in, uint8_t *out, uint32_t cap, uint32_t *len, uint8_t *arena, uint32_t arena_cap);
#endif
