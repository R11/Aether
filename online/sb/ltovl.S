! The link test overlay's bytes (build/ltovl.bin), for main.c pn_conntest.
    .section .rodata.ltovl
    .align 4
    .global _ltovl_start
    .global _ltovl_end
_ltovl_start:
    .incbin "ltovl.bin"
_ltovl_end:
