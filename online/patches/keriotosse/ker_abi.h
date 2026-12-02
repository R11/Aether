/*
 * ker_abi.h -- SHC -> GCC entry rule for every glue function the Keriotosse
 * game (SHC-built kernel and modules) calls through a redirected pool
 * literal or the H9 load trampoline (desync checklist D25, final review 1 M1).
 *
 * SHC treats MACH/MACL as callee-saved (SHCCOMP.PDF sec. 2 Table 2-5,
 * unverified here: relayed from the WarCraft II Task 2 review); GCC's SH
 * ABI treats them as call-clobbered, and the glue paths below run real
 * multiplies (xb_sample, xb_exchange_checked, ker_pad_write, ker_cdplay_wrap,
 * ker_sel_frame: objdump of ker_val5, final review 1). So every entry saves
 * MACH/MACL first and restores both before every return; the -S output at
 * the shipping flags is gated by tests/test_port_keriotosse.py
 * (test_d25_mac_saved_in_every_entry). Same macros as warcraft2/wc2_abi.h.
 * Native host builds compile them to nothing.
 */
#ifndef KER_ABI_H
#define KER_ABI_H

#if defined(__sh__)
#define KER_MAC_SAVE \
    u32 ker_mach_, ker_macl_; \
    __asm__ volatile ("sts mach,%0\n\tsts macl,%1" : "=r"(ker_mach_), "=r"(ker_macl_) :: "memory")
#define KER_MAC_RESTORE \
    __asm__ volatile ("lds %0,mach\n\tlds %1,macl" :: "r"(ker_mach_), "r"(ker_macl_) : "memory")
#else
#define KER_MAC_SAVE    do { } while (0)
#define KER_MAC_RESTORE do { } while (0)
#endif

#endif
