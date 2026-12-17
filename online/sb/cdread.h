/* cdread.h - CD block sector reads and ISO 9660 lookups, polled, no library: the loader, the launcher and launch.c. */
#ifndef CDREAD_H
#define CDREAD_H
#include <stdint.h>

/* Every call returns 0 on success. */
int cd_start(void);                                               /* drive -> filter 0 -> partition 0, 2048 B sectors */
int cd_read(uint32_t lba, uint32_t n, uint32_t *dst, uint32_t bytes);   /* the last sector's tail past bytes dropped */
int cd_root(uint32_t *lba, uint32_t *size);
/* In the directory at (*lba, *size): the record `name` (no version), or with name 0 the record number `index` (0 is
 * "."); its extent replaces *lba and *size. */
int cd_record(uint32_t *lba, uint32_t *size, const char *name, uint32_t index);

#endif
