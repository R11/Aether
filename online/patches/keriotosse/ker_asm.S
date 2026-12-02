/*
 * ker_asm.S -- Keriotosse port: the replay thunk for the H9 entry trampoline
 * on the kernel load routine 0x06004BE8. (_XB_LIB_BASE is linked by xbp from
 * lib.base.)
 *
 * ker_load_orig: the trampoline (ker_patches.h ker_boot) overwrote the 12
 * bytes 0x06004BE8..0x06004BF3 = six pushes (measured: 2F86 2F96 2FA6 2FB6
 * 2FE6 4F22). Replay them, then continue at 0x06004BF4 (mov r15,r14). r4-r7
 * (the arguments) and PR (the return address into xb_load_hook) are not
 * touched; r0 is free at entry (caller-saved, and the original reloads it at
 * 0x06004BFA before any use).
 */
        .text
        .align  2
        .global _ker_load_orig
_ker_load_orig:
        mov.l   r8, @-r15
        mov.l   r9, @-r15
        mov.l   r10, @-r15
        mov.l   r11, @-r15
        mov.l   r14, @-r15
        sts.l   pr, @-r15
        mov.l   1f, r0
        jmp     @r0
        nop
        .align  2
1:      .long   0x06004BF4

/*
 * ker_sel_synch: online slSynch of the VS select loop (MENU 0x060207EC, pool
 * 0x06020850). The select keeps its locals at its frame pointer r14, still
 * live here (callee-saved): call ker_sel_frame(r14), then ker_synch().
 */
        .align  2
        .global _ker_sel_synch
_ker_sel_synch:
        sts.l   pr, @-r15
        sts.l   mach, @-r15             /* D25: the SHC caller keeps MACH/MACL */
        sts.l   macl, @-r15
        mov.l   2f, r0
        jsr     @r0
        mov     r14, r4
        mov.l   3f, r0
        jsr     @r0
        nop
        lds.l   @r15+, macl
        lds.l   @r15+, mach
        lds.l   @r15+, pr
        rts
        nop
        .align  2
2:      .long   _ker_sel_frame
3:      .long   _ker_synch

#ifdef KER_ATAN2_FIX
/* K10a2: entered from the patched first 12 bytes of a GAME module's atan2 with
 * r0 = atan2+0xC (mova), r1 = this address, r4/r5 = the arguments, PR = the game
 * caller. atan2(0,0) returns 0 (the original divides by 0 and reads its angle table
 * out of range: a per-console value). Otherwise replay the 6 replaced instructions
 * (cmp/pz r4; bt/s; mov #0,r1; neg r4,r4; mov #4,r1; cmp/pz r5) and continue at
 * atan2+0xC with the same r1, r4 and T. No call, no MACH/MACL use, ISR-free. */
        .align  2
        .global _ker_atan2_thunk
_ker_atan2_thunk:
        mov     r4, r1
        or      r5, r1
        tst     r1, r1
        bf      1f
        rts
        mov     #0, r0
1:      mov     #0, r1
        cmp/pz  r4
        bt      2f
        neg     r4, r4
        mov     #4, r1
2:      jmp     @r0
        cmp/pz  r5
#endif
