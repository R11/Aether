/* loader.c - the disc's root file `0`, the IP's first read at 0x00280000: reads the switchboard image (XBAND/XBAND.BIN)
 * to 0x06006000 and calls 0x06006002 with r4 = 0 and the stack at 0x06100000. */
#include <stdint.h>

#include "cdread.h"

#define ASR0  (*(volatile uint32_t *)0x25FE00B0u)
#define IMAGE 0x06006000u
#define EXECDMP (*(void (**)(void))0x0600026Cu)   /* Aether's guard when installed, else the BIOS's */

static int load(void)
{
    uint32_t lba, size;
    if (cd_start() || cd_root(&lba, &size)) return -1;
    if (cd_record(&lba, &size, "XBAND", 0) || cd_record(&lba, &size, "XBAND.BIN", 0) || !size) return -1;
    return cd_read(lba, (size + 2047u) / 2048u, (uint32_t *)IMAGE, size);
}

void loader_main(void)
{
    ASR0 = 0x00000021u;                                                 /* the A-bus as the modem needs it */
    if (!load()) ((void (*)(uint32_t))(IMAGE + 2u))(0);
    EXECDMP();
    for (;;) {}
}

__asm__(
    "    .section .text.start,\"ax\",@progbits\n"
    "    .global start\n"
    "start:\n"
    "    mov.l   1f,r15\n"
    "    mov.l   2f,r0\n"
    "    jmp     @r0\n"
    "    nop\n"
    "    .align 2\n"
    "1:  .long   0x06100000\n"
    "2:  .long   _loader_main\n"
    "    .text\n");
