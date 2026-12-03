/*
 * hook.c -- Keriotosse! (Japan) for four Saturns on R11's lockstep system (Aether Online).
 *
 * Built on LikeAGFeld's Keriotosse XBAND port K10a (xbandpatcher, keriotosse_k10a2.yaml: Joe's K10 plus the atan2(0,0)
 * fix): the same three kernel hooks, the same orig-verified RAM patches of every module (ker_patches.h), the same
 * frame (one step per hooked slSynch), CD-DA countdown, VS-select timer and online boot to the VS select. What
 * changes is the transport: in place of the XBAND library and the xbp glue, each step sends this console's pad to its
 * helper and waits for the step's bundle of all four seats (R11's wire, ls_wire.h), as R11's lockstep hooks do.
 * NOTES.md has the rules and the evidence.
 *
 * Offline (no lockstep START seed in the mailbox) it is K10a played locally: no VBL hook, no UART access.
 */
#include "keriotosse.h"
#include "ker_patches.h"
#include "ker_cdda.h"
#include "ker_abi.h"
#include "ker4_logic.h"

/* The switchboard's lockstep launch leaves START's seed here and the session seed in the word before (mkdisc.py
 * --mailbox 060F3BFC). The stub keeps 0x060F3BF0-0x060F3BFF (mkker4.py); the hook reads both at the kernel's first
 * call and clears them. */
#define MAILBOX     ((volatile u32 *)0x060F3BF8UL)

#define UART        ((volatile u8 *)0x25895001UL)      /* 16550, registers 4 bytes apart */
#define QUIRK       (*(volatile u8 *)0x2582503DUL)     /* written after every access (W16, R11's hooks) */
#define RBR 0
#define THR 0
#define IER 4
#define LCR 12
#define MCR 16
#define LSR 20
#define MSR 24
#define BIOS_SETUINT (*(void (*volatile *)(u32, void *))0x06000300UL)
#define VEC_VBLANK_IN 0x40u
#define UART_VECTOR   0x5Cu     /* the A-bus vector the XBAND hand-off left set (K10a xb_uart_retire_handoff) */

/* ------------------------------------------------------------ state ---- */

struct ker_perdig ker_rec[KER_NREC];
void *ker_per_ptr;                 /* = ker_rec online (read as *(Smpc_Peripheral)) */
u8 ker_pc1 = 1;                    /* Per_Connect1 as seen by redirected readers */
u8 ker_zero8 = 0;                  /* Per_Connect1 as seen by the kernel blanking fn online */

static struct ls L;                /* the wire */
static u32 k4_seed, k4_sseed;      /* START's seed and the session seed, from the mailbox */
static u32 k4_active;              /* in a lockstep session */
static u32 k4_present_mask;        /* seats with a console: their players are human */
static volatile u32 k4_fields;     /* VBL-IN count (the hook's own clock) */
static volatile u32 k4_quiet;      /* fields since our last packet */
static volatile u32 k4_in_wait;
static volatile u16 k4_acc;        /* every button held in a field since the last step */
static u32 k4_stalls;
static u16 ker_prev[4];
static kl_u32 ker_session_tried;
static struct ker_cdda ker_cd;
static u32 ker_cold_pending;
static u32 ker_sel_lock;
volatile u32 ker_sel_loc;
static u32 ker_last_idx = 0xFFu;
void (*volatile ker_vbl_orig)(void);
void ker_vbl_isr(void);            /* below */

/* Game routines through volatile pointers: never a constant cast at the call (D24, K10 ker_val5). */
static void (*volatile const g_slsynch)(void) = (void (*)(void))KER_SLSYNCH;
static kl_u32 (*volatile const g_slrandom)(void) = (kl_u32 (*)(void))KER_SLRANDOM;
static void (*volatile const g_early)(void) = (void (*)(void))KER_EARLY_INIT;
static void (*volatile const g_intfunc)(void *) = (void (*)(void *))KER_SLINTFUNC;
static void (*volatile const g_module)(void) = (void (*)(void))KER_MODULE;
static u32 (*volatile const g_slinit)(u32, u32, u32) = (u32 (*)(u32, u32, u32))KER_SLINITSYS;
static void (*volatile const g_bupinit)(void) = (void (*)(void))KER_MENU_BUPINIT;
static u32 (*volatile const g_select)(void) = (u32 (*)(void))KER_VS_SELECT;
static u32 (*volatile const g_cdplay)(u32) = (u32 (*)(u32))KER_CDPLAY;
static u32 (*volatile const g_cdstat)(u32) = (u32 (*)(u32))KER_CDSTAT;
static kl_u32 (*volatile const g_shl)(kl_u32, kl_u32) = (kl_u32 (*)(kl_u32, kl_u32))KER_SHL;

/* ----------------------------------------------------------- SH-2 / UART -- */

static u32 mask_irq(void)
{
    u32 sr;
    __asm__ volatile("stc sr,%0" : "=r"(sr));
    __asm__ volatile("ldc %0,sr" : : "r"(sr | 0xF0) : "memory");
    return sr;
}

static void restore_irq(u32 sr)
{
    __asm__ volatile("ldc %0,sr" : : "r"(sr) : "memory");
}

static u32 get_vbr(void)
{
    u32 v;
    __asm__ volatile("stc vbr,%0" : "=r"(v));
    return v;
}

static u8 __attribute__((noinline)) rd(int r)
{
    u8 v = UART[r];
    QUIRK = 0;
    return v;
}

static void __attribute__((noinline)) wr(int r, u8 v)
{
    UART[r] = v;
    QUIRK = 0;
}

/* SMPC SYSRES, as the console's own reset (R11's hooks); never returns. */
static void __attribute__((noinline, noreturn)) sysres(void)
{
    int i;

    __asm__ volatile("stc sr,r0\n\tor #0xF0,r0\n\tldc r0,sr" : : : "r0", "memory");
    for (i = 400000; i && (*(volatile u8 *)0x20100063 & 1); i--)
        ;
    *(volatile u8 *)0x20100063 = 1;
    *(volatile u8 *)0x2010001F = 0x0D;
    for (;;)
        ;
}

/* Masked or in the VBL interrupt only: the parser's state is never shared with an unmasked context. */
static void rx_all(void)
{
    int n = 48;
    u8 s;

    while (n-- && ((s = rd(LSR)) & 1)) {
        if (s & 2)
            L.rx_bad++;
        ls_rx_byte(&L, rd(RBR));
    }
    if (L.reset)
        sysres();                   /* the helper's RESET: a switch, a restart, or the session's end */
}

/* Masked or in the VBL interrupt only. */
static void send_pkt(u32 run, u16 pad, u8 info)
{
    u8 p[8];
    u32 i, n = ls_packet(&L, run, pad, info, p);

    for (i = 20000; i && !(rd(LSR) & 0x20); i--)
        ;
    for (i = 0; i < n; i++)
        wr(THR, p[i]);
    k4_quiet = 0;
}

static void send_up(u16 pad, u8 info)
{
    u32 v = *(volatile u32 *)KER_RNG;

    ls_take(&L, pad);
    v ^= v >> 16;
    v ^= v >> 8;
    send_pkt(L.run, L.up_pad, info & LS_STALL ? info : (u8)(info | ls_info(L.run, v, k4_stalls, 0, L.rx_bad)));
}

/* This console's pad: the first valid SGL record (K10 ker_flex.h's ids), active high. */
static u16 local_pad(void)
{
    const volatile struct ker_perdig *r = *(const volatile struct ker_perdig *const volatile *)KER_SMPC_PP;
    u32 i;

    if (!r)
        return 0;
    for (i = 0; i < KER_NREC; i++)
        if (k4_valid_id(r[i].id))
            return (u16)(~r[i].data & K4_BUTTONS);
    return 0;
}

/* -------------------------------------------------------------- VBL ---- */

/* Called by ker_vbl_isr (ker4_asm in this file) before the game's own V-Blank-IN handler, every field. */
u32 ker_vbl_core(void)
{
    k4_fields++;
    if (!k4_active)
        return 0;
    k4_acc = (u16)k4_field(&L, k4_acc, local_pad());
    rx_all();                       /* the 16-byte FIFO, once a field (the helper's pacing assumes it) */
    if (!k4_in_wait && ++k4_quiet >= (L.v2 ? 30u : 8u) && L.run >= 2)
        send_pkt(L.run - 2, 0, 0);  /* alive while it loads: an old run the helper ignores */
    return 0;
}

/* VECTOR-mode V-Blank-IN ISR (xbp glue_asm.S xb_vbl_isr, by LikeAGFeld): the saved registers sit under two reserved
 * words that become a [handler][SR] frame, so RTE enters the game's own handler with its [PC][SR] frame intact. */
__asm__(".text\n"
        ".align 2\n"
        ".global _ker_vbl_isr\n"
        "_ker_vbl_isr:\n"
        "  add #-8,r15\n"
        "  mov.l r0,@-r15\n  mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n"
        "  mov.l r4,@-r15\n  mov.l r5,@-r15\n  mov.l r6,@-r15\n  mov.l r7,@-r15\n"
        "  sts.l pr,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n"
        "  mov.l 1f,r0\n"
        "  jsr @r0\n"
        "  nop\n"
        "  lds.l @r15+,macl\n  lds.l @r15+,mach\n  lds.l @r15+,pr\n"
        "  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n  mov.l @r15+,r4\n"
        "  mov.l @r15+,r3\n  mov.l @r15+,r2\n"
        "  mov.l 2f,r0\n"
        "  mov.l @r0,r0\n"
        "  tst r0,r0\n"
        "  bt 3f\n"
        "  mov.l r0,@(8,r15)\n"
        "  stc sr,r0\n"
        "  mov.l r0,@(12,r15)\n"
        "  mov.l @r15+,r1\n"
        "  mov.l @r15+,r0\n"
        "  rte\n"
        "  nop\n"
        "3:\n"
        "  mov.l @r15+,r1\n"
        "  mov.l @r15+,r0\n"
        "  add #8,r15\n"
        "  rte\n"
        "  nop\n"
        "  .align 2\n"
        "1: .long _ker_vbl_core\n"
        "2: .long _ker_vbl_orig\n");

/* Chain in front of whatever V-Blank-IN handler is set (SGL's; slInitSystem and module loads set it again). */
static void vbl_install(void)
{
    u32 sr = mask_irq(), slot = get_vbr() + (VEC_VBLANK_IN << 2);
    u32 cur = *(volatile u32 *)XB_CT(slot);

    if (cur != (u32)ker_vbl_isr) {
        ker_vbl_orig = (void (*)(void))cur;
        *(volatile u32 *)slot = (u32)ker_vbl_isr;
        *(volatile u32 *)XB_CT(slot) = (u32)ker_vbl_isr;
    }
    restore_irq(sr);
}

/* ------------------------------------------------------- patch engine -- */

static kl_u32 prd(kl_u32 a, kl_u32 w)
{
    return w == 2 ? (kl_u32)*(volatile u16 *)XB_CT(a) : (kl_u32)*(volatile u32 *)XB_CT(a);
}

static void pwr(kl_u32 a, kl_u32 w, kl_u32 v)
{
    if (w == 2)
        *(volatile u16 *)a = (u16)v;
    else
        *(volatile u32 *)a = v;
}

volatile u32 ker_fatal_code, ker_fatal_detail;

/* A module that is not the expected file: stop here (every console runs the same disc, so all stop alike); the
 * helper sees the silence and plays the seat as an idle pad. */
static void __attribute__((noreturn)) fatal(u32 code, u32 detail)
{
    ker_fatal_code = code;
    ker_fatal_detail = detail;
    mask_irq();
    for (;;)
        ;
}

static void ker_apply(const struct ker_patch *t, u32 n)
{
    kl_u32 bad = ker_apply_core(t, n, prd, pwr);
    if (bad)
        fatal(0xD6014B01UL, bad);
}

#define APPLY(t) ker_apply((t), KER_N(t))

/* --------------------------------------------------------------- pads -- */

static void ker_pad_write(u32 player, u32 buttons, u32 present)
{
    if (player >= 4)
        return;
    if (ker_sel_lock)              /* the VS select's timer ran out: same step on every console */
        buttons = 0;
    ker_rec[player].id = present ? KER_PER_ID_STNPAD : KER_PER_ID_NONE;
    ker_pad_encode(&ker_rec[player], &ker_prev[player], present ? buttons : 0);
}

static void ker_bind_players(void)
{
    u32 i;
    for (i = 0; i < 4; i++)
        ((struct ker_perdig *volatile *)KER_PTRTBL)[i] = k4_present_mask & (1u << i) ? &ker_rec[i] : 0;
}

static void ker_recs_init(void)
{
    u32 i;
    for (i = 0; i < KER_NREC; i++) {
        ker_rec[i].id = (u8)(i < 4 && (k4_present_mask & (1u << i)) ? KER_PER_ID_STNPAD : KER_PER_ID_NONE);
        ker_rec[i].ext = 0;
        ker_rec[i].data = ker_rec[i].push = ker_rec[i].pull = 0xFFFF;
    }
    for (i = 0; i < 4; i++)
        ker_prev[i] = 0;
    ker_per_ptr = ker_rec;
    ker_bind_players();
}

/* ------------------------------------------------------------ session -- */

/* At the first LOGO or MENU dispatch (after CHEK), as K10a's session start. Every console reaches it with the same
 * code behind it; what each console's own boot left (RNG, the save, CHEK's backup-RAM result) is set here alike. */
static void ker_session_start(void)
{
    u32 n = k4_seats(k4_seed);

    if (!n)
        return;
    ls_init(&L, n);
    k4_present_mask = (1u << n) - 1;
    APPLY(ker_kernel_online);
    ker_recs_init();
    *(volatile u32 *)KER_RNG = k4_sseed ? k4_sseed : 1;       /* the helper's session seed, the same on every seat */
    *(volatile u8 *)KER_FLAGS |= KER_FLAG_NOSAVE;            /* CHEK set 0x80 and cleared 0x40 on every console */
    {
        u32 sr = mask_irq();
        while (rd(LSR) & 1)
            (void)rd(RBR);
        restore_irq(sr);
    }
    k4_active = 1;
    vbl_install();
}

/* K10a's post-match Main Menu / pause Quit (from the bundles, so every console is here at the same run), or the call
 * is gone: each console resets into its disc's switchboard. A player's A+B+C+Start is no end here: it is our LEAD's
 * leave, and the helper ends the game and resets the consoles (R11's leave, switchboard becbe1f). */
static void __attribute__((noreturn)) ker_end(void)
{
    sysres();
}

static void wait_bundle(u16 pad)
{
    u32 sr, t0, spins = 0;

    k4_stalls++;
    sr = mask_irq();
    L.lo = 0;
    send_up(pad, LS_STALL);                     /* this run's first packet, if none went yet */
    L.waited = 1;
    restore_irq(sr);
    k4_in_wait = 1;
    t0 = k4_fields;
    for (;;) {
        u32 got, dcd;
        sr = mask_irq();
        rx_all();
        got = ls_have(&L);
        if (got && L.v2)
            send_pkt(L.run, L.up_pad, 0);       /* the bundle came: the helper times its round trip */
        dcd = rd(MSR) & 0x80;
        restore_irq(sr);
        if (got)
            break;
        if (!dcd)
            ker_end();                          /* the call is gone: this console is alone */
        if (++spins >= 0x40000u) {              /* the VBL clock stopped: count polls instead */
            spins = 0;
            k4_fields++;
        }
        if (k4_fields - t0 >= (L.v2 ? 30u : 2u)) {
            t0 = k4_fields;
            sr = mask_irq();
            send_up(L.up_pad, LS_STALL);
            restore_irq(sr);
        }
    }
    k4_in_wait = 0;
}

/* One lockstep step, after the game's slSynch: this run's pad goes up, this run's bundle comes in, the four players'
 * records are written from it. */
static void ls_step(void)
{
    u32 sr, i;
    u16 pad, *row;

    sr = mask_irq();
    pad = (u16)k4_step_pad(&L, k4_acc, local_pad());
    k4_acc = 0;
    rx_all();
    ls_lead(&L);
    if (ls_due(&L, pad))
        send_up(pad, 0);
    if (++L.upk == LS_UPK)
        L.upk = 0;
    restore_irq(sr);
    if (!ls_have(&L))
        wait_bundle(pad);
    sr = mask_irq();
    row = L.q[L.run % LS_QN];
    if (L.run == 0) {
        k4_present_mask = k4_present(L.seats, 0, row, k4_present_mask);
        ker_bind_players();
    }
    for (i = 0; i < 4; i++)
        ker_pad_write(i, k4_buttons(row, k4_present_mask, i), (k4_present_mask >> i) & 1);
    L.run++;
    restore_irq(sr);
}

/* -------------------------------------------------------------- hooks -- */

void ker_early_init(void)
{
    KER_MAC_SAVE;
    k4_seed = MAILBOX[1];
    k4_sseed = MAILBOX[0];
    MAILBOX[0] = MAILBOX[1] = 0;                /* a reset must not find it again */
    if (k4_seats(k4_seed)) {                    /* the UART the switchboard left: no interrupts (K10a's retire) */
        u32 sr = mask_irq();
        wr(LCR, rd(LCR) & 0x7F);
        wr(IER, 0);
        wr(MCR, rd(MCR) & 0xF7);                /* OUT2 off; DTR and RTS stay: the call stays up */
        BIOS_SETUINT(UART_VECTOR, 0);
        restore_irq(sr);
    }
    g_early();
    KER_MAC_RESTORE;
}

void ker_main_top(void *fn)
{
    u32 idx, nidx;
    KER_MAC_SAVE;
    g_intfunc(fn);
    if (k4_active) {
        idx = *(volatile u8 *)KER_MODIDX;
        if (ker_quit_on(ker_last_idx, idx))
            ker_end();
        nidx = ker_remap(idx);
        if (nidx != idx)
            *(volatile u8 *)KER_MODIDX = (u8)nidx;
    }
    KER_MAC_RESTORE;
}

static void ker_apply_online(kl_u32 idx)
{
    static const struct ker_patch *const games[9] = {
        ker_game1_online, ker_game2_online, ker_game3_online, ker_game4_online,
        ker_game5_online, ker_game6_online, ker_game7_online, ker_game8_online,
        ker_game9_online,
    };
    static const u8 ngames[9] = {
        KER_N(ker_game1_online), KER_N(ker_game2_online), KER_N(ker_game3_online),
        KER_N(ker_game4_online), KER_N(ker_game5_online), KER_N(ker_game6_online),
        KER_N(ker_game7_online), KER_N(ker_game8_online), KER_N(ker_game9_online),
    };
    kl_u32 k = ker_online_kind(idx);
    if (k == 1)
        APPLY(ker_menu_online);
    else if (k == 2)
        APPLY(ker_story_online);
    else if (k >= 10)
        ker_apply(games[k - 10], ngames[k - 10]);
    else
        fatal(0xD6014B02UL, idx);
}

static kl_u32 ker_active(void) { return k4_active; }
static void ker_menu_always_apply(void) { APPLY(ker_menu_always); }
static void ker_call_module(void) { g_module(); }

static void ker_logo_exit(void)
{
    *(volatile u8 *)KER_FLAGS = ker_logo_flags(*(volatile u8 *)KER_FLAGS);
    APPLY(ker_cold_vs);
    ker_cold_pending = 1;
    *(volatile u8 *)KER_MODIDX = (u8)KER_LOGO_NEXT;
}

static const struct ker_dispatch_ops ker_ops = {
    &ker_session_tried, ker_session_start, ker_active, ker_menu_always_apply,
    ker_apply_online, vbl_install, ker_call_module, ker_logo_exit,
};

void ker_dispatch(void)
{
    u32 idx = *(volatile u8 *)KER_MODIDX;
    KER_MAC_SAVE;
    if (idx == 1)
        APPLY(ker_chek_splash_skip);
    if (ker_cold_pending && idx == KER_LOGO_NEXT) {
        APPLY(ker_cold_vs_restore);
        ker_cold_pending = 0;
    }
    ker_last_idx = idx;
    ker_dispatch_core(idx, &ker_ops);
    KER_MAC_RESTORE;
}

void ker_synch(void)
{
    KER_MAC_SAVE;
    g_slsynch();
    if (k4_active) {
        (void)g_slrandom();                     /* the draw ker_kernel_online moved out of _slSynch (K10a H5) */
        ls_step();
        ker_cdda_frame(&ker_cd, *(volatile u8 *)KER_SGL_VPF);
    }
    KER_MAC_RESTORE;
}

static __attribute__((noinline)) kl_u32 ker_rand(void)
{
    return g_slrandom();
}

static __attribute__((noinline)) kl_u32 ker_shl(kl_u32 v, kl_u32 n)
{
    return g_shl(v, n);
}

void ker_sel_frame(kl_u32 *loc)
{
    u32 p;
    ker_sel_loc = (u32)loc;
    if (!k4_active)
        return;
    for (p = 0; p < 4; p++)                     /* every human is in the select (K10) */
        if ((k4_present_mask & (1u << p)) && loc[p] == 3)
            loc[p] = 4;
    if (ker_sel_expire(loc, (volatile kl_u8 *)KER_SEL_CHARS, ker_rand, ker_shl))
        ker_sel_lock = 1;
}

u32 ker_select_wrap(void)
{
    u32 r;
    KER_MAC_SAVE;
    ker_sel_lock = 0;
    if (k4_active)
        ker_bind_players();                     /* MENU's init may have rebuilt the table (K10) */
    r = g_select();
    ker_sel_lock = 0;
    KER_MAC_RESTORE;
    return r;
}

u32 ker_slinit_wrap(u32 a0, u32 a1, u32 a2)
{
    u32 r;
    KER_MAC_SAVE;
    r = g_slinit(a0, a1, a2);
    if (k4_active)
        vbl_install();
    KER_MAC_RESTORE;
    return r;
}

/* Online: no save is read or written; every console starts each MENU from the game's own defaults (K10). */
void ker_menu_bup_wrap(void)
{
    u32 i;
    KER_MAC_SAVE;
    if (!k4_active) {
        g_bupinit();
        KER_MAC_RESTORE;
        return;
    }
    for (i = 0; i < KER_SAVE_LEN; i++)
        ((volatile u8 *)KER_SAVE_REC)[i] = ((const volatile u8 *)KER_SAVE_DEFAULTS)[i];
    *(volatile u8 *)KER_FLAGS |= KER_FLAG_NOSAVE;
    KER_MAC_RESTORE;
}

void ker_bup_msg_noop(u32 kind)
{
    (void)kind;
}

u32 ker_cdplay_wrap(u32 ply)
{
    u32 r;
    KER_MAC_SAVE;
    ker_cdda_play(&ker_cd, (const kl_u8 *)ply, ker_cdda_vbls, KER_CDDA_NTRACKS);
    r = g_cdplay(ply);
    KER_MAC_RESTORE;
    return r;
}

u32 ker_cdstat_wrap(u32 buf)
{
    KER_MAC_SAVE;
    (void)g_cdstat(buf);
    *(volatile u8 *)buf = (u8)ker_cdda_state(&ker_cd);
    KER_MAC_RESTORE;
    return 0;
}

/* ker_patches.h's ker_boot (K10a's load barrier trampoline) is not applied: lockstep needs no load barrier. */
u32 ker_load_wrap(u32 a0, u32 a1, u32 a2, u32 a3)
{
    return ker_load_orig(a0, a1, a2, a3);
}
