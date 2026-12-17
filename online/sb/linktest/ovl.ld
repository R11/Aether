/* The link test overlay (switchboard main.c pn_conntest copies it here): above the switchboard's .bss, below its
   stack; the Makefile checks the end. */
OUTPUT_FORMAT("elf32-sh")
OUTPUT_ARCH(sh)
ENTRY(_ovl_start)

SECTIONS
{
    . = 0x060A0000;
    .text   : { KEEP(*(.text.start)) *(.text .text.*) }
    .rodata : { *(.rodata .rodata.*) }
    .data   : { *(.data .data.*) }
    . = ALIGN(4);
    __load_end = .;
    .bss (NOLOAD) : {
        __bss_start = .;
        *(.bss .bss.* COMMON)
        . = ALIGN(4);
        __bss_end = .;
    }
    /DISCARD/ : { *(.comment) }
}
