/* In eaudunord's G5 glue (/GAME2/0 file 0x4000-0x7FFF, copied by its stub to 0x002EC000): the hook replaces his modem
   transport's code, 0x002EC400-0x002EE1FF, which nothing calls once mkg5.py repoints the game layer's pool words
   (the transport's variables 0x002EC000-0x002EC3FF and the game layer from 0x002EE200 stay). The stub copies the
   whole file region every boot, so the bss ships as zeros. */
SECTIONS
{
    . = 0x002EC400;
    .text : { *(.text*) *(.rodata*) }
    .data : { *(.data*) }
    .bss : { *(.bss*) *(COMMON) }
    _hook_end = .;
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
ASSERT(_hook_end <= 0x002EE200, "hook past eaudunord's transport code (0x002EC400-0x002EE1FF)")
