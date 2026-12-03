/* RC2's library slot: the stub copies 0x21B0 bytes of /RALLY/0 (+0xDBD6C) to 0x002D0200 and then restores the XOS
   header over its first 0x80 bytes (measured from RC2's stub tables; mkwc2.py checks them). The glue calls the table at
   lib + 0x80 and reads lib + 0x226/0x227 (lib.c lib_fixed). The bss lies in RC2's LWRAM free tail above the glue's
   _end (0x002E5DB0) and the mailbox, which the stub zeroes. */
SECTIONS
{
    .hdr 0x002D0200 : { BYTE(0); . = 0x80; }    /* the XOS header the stub restores here */
    .table 0x002D0280 : { KEEP(*(.table)) }
    .fixed 0x002D0400 : { KEEP(*(.fixed)) }
    .text 0x002D0430 : { *(.text*) *(.rodata*) }
    .data : { *(.data*) }
    _image_end = .;
    .bss 0x002E6000 (NOLOAD) : { *(.bss*) *(COMMON) }
    _bss_end = .;
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
ASSERT(_image_end <= 0x002D23B0, "library past RC2's library copy (0x002D0200 + 0x21B0)")
ASSERT(SIZEOF(.table) == 0x80, "dispatch table: 32 entries")
ASSERT(_bss_end <= 0x002F0000, "library bss past its share of the free tail")
