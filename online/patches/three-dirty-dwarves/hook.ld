/* In val12's region B (the heap carve): the /RALLY/0 stub copies the hook to 0x060FC100 from where val12 kept
   XBLIBNET and the halter segment (0x3868 bytes of the file, bss included: mk3dd.py pads the image with zeros to
   _hook_end); the stub zeroes 0x060FF968-0x06100000 after its copies. The mailbox sits just below, 0x060FC0F8. */
SECTIONS
{
    . = 0x060FC100;
    .text : { *(.text*) *(.rodata*) }
    .data : { *(.data*) }
    .bss : { *(.bss*) *(COMMON) }
    _hook_end = .;
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
ASSERT(_hook_end <= 0x060FF968, "hook past val12's lib + halter file area (0x060FC100 + 0x3868)")
