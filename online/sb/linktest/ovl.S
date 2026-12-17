! The link test as the switchboard's overlay: called at its link address on the switchboard's stack, it zeroes its
! own bss, runs ovl_main and returns to the switchboard.

    .section .text.start
    .global _ovl_start
_ovl_start:
    sts.l   pr, @-r15
    mov.l   .Lbss_start, r1
    mov.l   .Lbss_end, r2
    mov     #0, r0
1:  cmp/hs  r2, r1
    bt      2f
    mov.l   r0, @r1
    bra     1b
    add     #4, r1
2:  mov.l   .Lmain, r0
    jsr     @r0
    nop
    lds.l   @r15+, pr
    rts
    nop

    .align 2
.Lbss_start:    .long __bss_start
.Lbss_end:      .long __bss_end
.Lmain:         .long _ovl_main
