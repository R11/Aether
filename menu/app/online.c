/* menu/app/online.c -- see online.h. BSD-3-Clause. */
#include "online.h"

/* .data (a non-zero initializer: a zero one would go to .bss, outside 0.BIN): sbuild finds the word by its symbol and
 * writes this build's ONLINE.BIN CRC there; the placeholder itself never matches */
volatile uint32_t om_online_crc __attribute__((used)) = OM_ON_CRC_UNSET;
