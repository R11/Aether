/*
 * hook.c -- Three Dirty Dwarves (USA) for three Saturns on R11's lockstep system (Aether Online).
 *
 * Built on LikeAGFeld's and Joe's Three Dirty Dwarves XBAND port val12 (xbandpatcher 146db3d,
 * glue/ports/three_dirty_dwarves): the same pool-word hooks on the same sites, the same game addresses (every one
 * measured there from the original disc), Joe's pad block logic (tdd_logic.h, verbatim), the H8 lockstep VBL counter,
 * the cdgate CD poll, the R1 fade fix and the val7 title/continue/soft-reset rules. What changes is the transport: in
 * place of the XBAND library and the xbp glue, each step sends this console's pad to its helper and waits for the
 * step's bundle of all three seats (R11's wire, ls_wire.h), as R11's lockstep hooks and our Keriotosse 4P hook do.
 * NOTES.md has the rules and the evidence.
 *
 * Offline (no lockstep START seed in the mailbox) it is the stock game: every hook calls the original, BUP included.
 */
#include "tdd3_logic.h"

typedef unsigned char  u8;
typedef unsigned short u16;
typedef unsigned int   u32;
typedef int            s32;
typedef short          s16;

#define REG8(a)  (*(volatile u8 *)(a))
#define REG16(a) (*(volatile u16 *)(a))
#define REG32(a) (*(volatile u32 *)(a))

/* The switchboard's lockstep launch leaves START's seed at 0x060FC0FC and the session seed in the word before
 * (mkdisc.py --mailbox 060FC0FC): val12's carved region B, below this hook; mk3dd.py cuts it out of the stub's zero
 * pass. The first FS-init call reads both and clears them. */
#define MAILBOX     ((volatile u32 *)0x060FC0F8UL)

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
#define FRT_FRCH     (*(volatile u8 *)0xFFFFFE12UL)    /* SH-2 free-running counter: read H, then L (via TEMP) */
#define FRT_FRCL     (*(volatile u8 *)0xFFFFFE13UL)
#define FRT_TCR      (*(volatile u8 *)0xFFFFFE16UL)    /* CKS1-0: phi/8, /32, /128, external (SH7604 manual 11.2.6) */
#define FIELD_TICKS8 55983u     /* FRC ticks a field at phi/8: 26.8435 MHz / 8 / 59.94 (the 352 dot clock: 6% more) */
#define UART_VECTOR  0x5Cu      /* the A-bus vector the XBAND hand-off left set (val12 XB_W16_UART_VECTOR) */

/* ------------------------------------------------------ game addresses (val12 port.c, measured there) --- */
#define TDD_FRAME_SYNC   0x06040AACUL  /* frame sync, once per frame by 0x0602E830 */
#define TDD_FSINIT       0x06034624UL  /* GFS_Init wrapper (main, SR masked) */
#define TDD_LOAD         0x060347FCUL  /* load-by-name(r4 = name, r5 = dest) */
#define TDD_VBL_HANDLER  0x0602E910UL  /* the game's VBLANK-IN handler (SYS_SETUINT 0x40) */
#define TDD_DUK_VBL      0x060604E0UL  /* DUKSEGA.BIN's own VBLANK-IN handler */
#define TDD_POST_VIDEO   0x060315D4UL  /* first call after the video returns */
#define TDD_PARSER       0x0602EC14UL  /* SMPC INTBACK result parser (in the SMPC ISR) */
#define TDD_VBLCNT       0x0605870CUL  /* free-running VBL counter */
#define TDD_VBLCNT_POOL  0x0602E95CUL  /* the ISR's only pointer to it */
#define TDD_RNG_STATE    0x0604B6BCUL
#define TDD_PAD_SRC      0x06058710UL  /* u8 [3] */
#define TDD_PAD_EDGE     0x06058720UL  /* u16[3] */
#define TDD_PAD_HELD     0x06058728UL  /* u16[3] */
#define TDD_PAD_COUNT    0x0605872EUL  /* u8 */
#define TDD_PAD_ANY      0x06058736UL  /* u8 */
#define TDD_PAD_CHANGED  0x06058737UL  /* u8 sticky count-changed flag */
#define TDD_BUP_VECTOR   0x06000354UL
#define TDD_PAD_RESET    0x0602E9B0UL
#define TDD_ENDING_PC    0x06028DACUL  /* return address of the LOGO load after the ending video */
#define TDD_BIOS_EXECDMP 0x0600026CUL
#define TDD_PAUSE_SOUND  0x060351CCUL
#define TDD_DEMO_FLAG    0x06051CDAUL
#define TDD_CONTINUE     0x0602AD80UL
#define TDD_EXIT_REQUEST 0x0602A4FCUL
#define TDD_PLAYERS      0x06051BB0UL
#define TDD_FADE0        0x06058CA8UL
#define TDD_FADE1        0x06058CC4UL
#define TDD_PAUSE_FLAG   0x06051B90UL
#define TDD_EXIT_WORD    0x06051CD8UL  /* s16: the scene-exit request (0x0602A4FC writes it and the main state) */
#define TDD_MAIN_STATE   0x06051F40UL  /* u8: main's next state after a scene exit (0 CONTINUE, 1 next stage) */
#define TDD_STAGE_INDEX  0x06051D98UL  /* s32 */
#define TDD_GFS_NWEXECONE 0x06037AFCUL
#define TDD_GFS_NWGETSTAT 0x06037A50UL
#define TDD_STR_STOP     0x06034CA0UL
#define TDD_STR_SERVER   0x06034A28UL
#define TDD_STR_BUSY     0x0605A7B4UL
#define TDD_LOAD_SIZE    0x0605A7ACUL
#define TDD_BUSY_POOL    0x06021844UL  /* state-3 literal holding 0x0605A7B4 */
#define TDD_NPADS        3u
#define TDD_VBL_PER_FRAME 1u           /* val12 default (its NOTES R5) */
#define TDD_NWEXEC_MAX_VBL 1800u       /* a CD read stuck 30 s: this console stops (its helper drops the seat) */
#define TDD_RNG_SEED     0xAA55AA55UL  /* the game's own seed (0x06028A84, 0x0602A092, LOGO 0x0606151E) */

typedef void (*fn0)(void);
typedef u32 (*fn4)(u32, u32, u32, u32);

/* Game routines through volatile pointers: never a constant cast at the call (D24). */
static fn0 volatile const g_sync = (fn0)TDD_FRAME_SYNC;
static fn4 volatile const g_fsinit = (fn4)TDD_FSINIT;
static fn4 volatile const g_load = (fn4)TDD_LOAD;
static fn0 volatile const g_vbl = (fn0)TDD_VBL_HANDLER;
static fn0 volatile const g_dukvbl = (fn0)TDD_DUK_VBL;
static fn4 volatile const g_postvideo = (fn4)TDD_POST_VIDEO;
static u32 (*volatile const g_parser)(void) = (u32 (*)(void))TDD_PARSER;
static fn0 volatile const g_padreset = (fn0)TDD_PAD_RESET;
static fn0 volatile const g_pausesnd = (fn0)TDD_PAUSE_SOUND;
static fn4 volatile const g_continue = (fn4)TDD_CONTINUE;
static fn4 volatile const g_exitreq = (fn4)TDD_EXIT_REQUEST;
static s32 (*volatile const g_nwexec)(u32) = (s32 (*)(u32))TDD_GFS_NWEXECONE;
static void (*volatile const g_nwstat)(u32, tl_s32 *, tl_s32 *) = (void (*)(u32, tl_s32 *, tl_s32 *))TDD_GFS_NWGETSTAT;
static fn0 volatile const g_strstop = (fn0)TDD_STR_STOP;
static fn0 volatile const g_strserver = (fn0)TDD_STR_SERVER;
static s32 (*volatile const g_ldexec)(u32) = (s32 (*)(u32))TDD_GFS_NWEXECONE;   /* the sync read loop's call */

/* MACH/MACL-safe thunks (val12 port.c): every entry the game calls saves MACH, MACL and PR, calls the C body with
 * r4-r7 untouched and returns its r0 (D25; the game is SHC-built). */
__asm__("\t.text\n\t.align 2\n"
        "_tdd_thunk_common:\n"
        "\tsts.l mach,@-r15\n\tsts.l macl,@-r15\n\tsts.l pr,@-r15\n"
        "\tjsr @r0\n\tnop\n"
        "\tlds.l @r15+,pr\n\tlds.l @r15+,macl\n"
        "\trts\n\tlds.l @r15+,mach\n");
#define TDD_THUNK(name, body)                                   \
    __asm__("\t.text\n\t.align 2\n\t.global _" #name "\n"       \
            "_" #name ":\n"                                     \
            "\tmov.l 1f,r0\n\tbra _tdd_thunk_common\n\tnop\n"   \
            "\t.align 2\n1:\t.long _" #body "\n")

/* ------------------------------------------------------------ state ---- */

volatile u32 t_active;             /* in a lockstep session: struct-free word the R1 asm reads (val12 xb_g.active) */
static struct ls L;                /* the wire */
static struct tl_state tl;         /* exchanged pad state (Joe's tdd_logic.h) */
static u32 t_seed, t_sseed;        /* START's seed and the session seed, from the mailbox */
static u32 t_seats;                /* seats from START's seed: 0 offline */
static u32 t_present;              /* seats with a console: their players have a pad */
static u32 t_tried;                /* bring-up done (first frame hook) */
static u32 t_cnt_owned;            /* the VBL-counter pointer is swapped */
static volatile u32 t_gate;        /* the SMPC ISR restores the exchanged block */
static volatile u32 t_scratch;     /* the game's VBL ISR counts here once the counter is lockstepped */
volatile u32 t_fields;             /* VBL-IN count (the hook's own clock) */
volatile u32 t_quiet;              /* fields since our last packet */
static volatile u32 t_in_wait;
static volatile u16 t_local, t_acc; /* this console's pad (game format): the last parse, and every press since a step */
static u32 t_stalls;
static u32 t_in_video, t_inj;      /* the DUKSEGA bracket; Start bits injected for a skipped INTRO */
volatile u32 t_fatal_code, t_fatal_detail;
volatile u32 tdd_fstep_ok;         /* R1: written and read inside one VBL-IN */
static struct t3_clk t_clk;        /* the masked-field clock (the FRC) */
static u32 t_step_field;           /* t_fields at the last step's end: the pause loops step once a field */
volatile u32 t_ld_cur, t_ld_max;   /* masked fields since the last load-by-name began, the most in any (diagnostics) */
extern const u32 tdd_busy0;        /* cdgate: always 0 (below) */

/* ----------------------------------------------------------- SH-2 / UART -- */

static u32 mask_irq(void)
{
    u32 sr;
    __asm__ volatile("stc sr,%0" : "=r"(sr));
    __asm__ volatile("ldc %0,sr" : : "r"(sr | 0xF0) : "memory");
    return sr;
}

static u32 __attribute__((unused)) get_sr(void)
{
    u32 sr;
    __asm__ volatile("stc sr,%0" : "=r"(sr));
    return sr;
}

static void restore_irq(u32 sr)
{
    __asm__ volatile("ldc %0,sr" : : "r"(sr) : "memory");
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

#ifdef TDD3_DEBUG
/* Rig-only: why the console left the session (1 unused since R11's leave, 2 the ending, 3 CONTINUE No, 4 carrier, 5 helper RESET),
 * held for a moment before the reset so the rig can read it. */
volatile u32 t_dbg_why;
#define WHY(n) (t_dbg_why = (n), dbg_hold())
static void dbg_hold(void)
{
    volatile u32 i;
    for (i = 0; i < 3000000u; i++)
        ;
}
#else
#define WHY(n) ((void)0)
#endif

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

/* This console cannot go on (a CD read that never ends, a BUP entry nobody calls): stop here, masked and silent; its
 * helper hears nothing and leaves the game, and the host plays the seat as an idle pad. */
static void __attribute__((noinline, noreturn)) fatal(u32 code, u32 detail)
{
    t_fatal_code = code;
    t_fatal_detail = detail;
    mask_irq();
    for (;;)
        ;
}

/* The game ends for everyone at this run (the ending, the CONTINUE screen's No: both from bundles, so every console is
 * here at the same run), or the call is gone: each console resets into its switchboard. A player's A+B+C+Start is no
 * end here: it is our LEAD's leave, and the helper ends the game and resets the consoles (R11's leave, becbe1f). */
static void __attribute__((noreturn)) t_end(void)
{
    sysres();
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
        WHY(5), sysres();                   /* the helper's RESET: a switch, a restart, or one Saturn left */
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
    t_quiet = 0;
}

/* val12 tdd_check_word: the RNG state, and once the counter is lockstepped the counter, both fade counters, the pause
 * flag and the exit timer (no RNG draw). */
static u32 check_word(void)
{
    u32 w = REG32(TDD_RNG_STATE);

    if (t_cnt_owned) {
        const volatile s16 *f = (const volatile s16 *)TDD_FADE0;
        w = tl_check_word(w, 1, REG32(TDD_VBLCNT), (u32)f[0], (u32)f[(TDD_FADE1 - TDD_FADE0) / 2],
                          REG8(TDD_PAUSE_FLAG), (u32)*(const volatile s16 *)TDD_EXIT_WORD);
    }
    return w;
}

static void send_up(u16 pad, u8 info)
{
    u32 v = check_word();

    ls_take(&L, pad);
    v ^= v >> 16;
    v ^= v >> 8;
    send_pkt(L.run, L.up_pad, info & LS_STALL ? info : (u8)(info | ls_info(L.run, v, t_stalls, 0, L.rx_bad)));
}

/* ------------------------------------------------------------- VBL ---- */

/* Every field, from the game's VBL-IN (through tdd_vbl) or DUKSEGA's (through tdd_duk_vbl). */
static void vbl_core(void)
{
    t_fields++;
    if (!t_active)
        return;
    rx_all();                       /* the 16-byte FIFO, once a field (the helper's pacing assumes it) */
    if (!t_in_wait && ++t_quiet >= (L.v2 ? 15u : 8u) && L.run >= 2)
        send_pkt(L.run - 2, 0, 0);  /* alive while it loads or plays a video: an old run the helper ignores */
}

void tdd_vbl_c(void)
{
    vbl_core();
    g_vbl();
}

void tdd_duk_vbl_c(void)
{
    vbl_core();
    g_dukvbl();
}

/* Polled where the VBL interrupt may be masked (the sync read loop, the paced pause step). Masked, the fields the FRC
 * says went by get the VBL's work here (the FIFO read, a keepalive every 15), so a load keeps the line alive whatever
 * the drive's speed; the FIFO is read at every masked poll as well. Unmasked, the VBL interrupt counts. Only the FRC is
 * read (the game uses the FRT's input capture for its slave CPU and never sets TCR or the counter); reads are masked,
 * so TEMP is ours between the two byte reads. */
static void poll_field(void)
{
    u32 sr = mask_irq(), n, frc, cks;

    if ((sr & 0xF0u) == 0xF0u && t_active) {
        frc = (u32)FRT_FRCH << 8;
        frc |= FRT_FRCL;
        cks = FRT_TCR & 3u;
        n = t3_masked_fields(&t_clk, frc, 1, !cks ? FIELD_TICKS8 : cks == 1u ? FIELD_TICKS8 / 4u : cks == 2u ? FIELD_TICKS8 / 16u : 0u);
        rx_all();
        while (n--) {
            if (++t_ld_cur > t_ld_max)
                t_ld_max = t_ld_cur;
            vbl_core();
        }
    } else {
        t3_masked_fields(&t_clk, 0, 0, 0);
    }
    restore_irq(sr);
}

/* --------------------------------------------------------- pad block ---- */

static void block_read(struct tl_block *b)
{
    u32 i;
    for (i = 0; i < TDD_NPADS; i++) {
        b->held[i] = REG16(TDD_PAD_HELD + 2 * i);
        b->src[i] = REG8(TDD_PAD_SRC + i);
    }
    b->count = REG8(TDD_PAD_COUNT);
}

/* The one writer of the game's block online (val12 put_x): caller masks, or is the SMPC ISR. */
static void __attribute__((noinline)) put_x(u32 chg)
{
    const struct tl_block *b = &tl.x;
    u32 i;
    for (i = 0; i < TDD_NPADS; i++) {
        REG16(TDD_PAD_HELD + 2 * i) = b->held[i];
        REG16(TDD_PAD_EDGE + 2 * i) = b->edge[i];
        REG8(TDD_PAD_SRC + i) = b->src[i];
    }
    REG8(TDD_PAD_COUNT) = b->count;
    REG8(TDD_PAD_ANY) = b->any;
    REG8(TDD_PAD_CHANGED) = (u8)chg;
}

static void __attribute__((noinline)) commit(u32 raise_chg)
{
    u32 sr = mask_irq();
    put_x(raise_chg ? 1u : REG8(TDD_PAD_CHANGED));
    restore_irq(sr);
}

/* H7: the parser the SMPC ISR calls (SR.I = 15): the native parse is this console's pad; online the exchanged block
 * goes back over it (val12 tl_gate). */
u32 tdd_parse_c(void)
{
    struct tl_block b;
    tl_u32 pres[2], btn[2];
    u8 chg = REG8(TDD_PAD_CHANGED);
    u32 n = g_parser();
    u16 p;

    block_read(&b);
    tl_capture(&b, pres, btn);
    p = t3_local(pres, btn);
    t_local = p;
    t_acc |= p;
    if (t_active)
        t3_field(&L, p);                        /* this console's own pad: A+B+C+Start held is our player's leave */
    if (t_gate)
        put_x(chg);
    return n;
}

/* 0x0602E9B0 pad-block reset (LOGO, DUKSEGA): online the exchanged block is put back in the same frame. */
void tdd_padreset_c(void)
{
    g_padreset();
    if (t_gate)
        commit(tl_reset_chg(&tl));
}

static void players_auto(void)
{
    u32 v = tl_players_value(1, REG8(TDD_DEMO_FLAG), tl.x.count);
    if (v)
        REG8(TDD_PLAYERS) = (u8)v;
}

/* ------------------------------------------------------------ session -- */

/* H8: the game's VBL ISR counts into t_scratch; the real counter moves once per step, from 0 on every console. */
static void counter_take(void)
{
    u32 sr = mask_irq();
    if (REG32(TDD_VBLCNT_POOL) != TDD_VBLCNT) {
        restore_irq(sr);
        fatal(0xD6013DD1UL, REG32(TDD_VBLCNT_POOL));
    }
    t_scratch = REG32(TDD_VBLCNT);
    REG32(TDD_VBLCNT_POOL) = (u32)&t_scratch;
    REG32(TDD_VBLCNT) = 0;
    t_cnt_owned = 1;
    restore_irq(sr);
}

/* At the first frame hook (LOGO's title loop: the first point where the VBL provably runs, val12). Every console
 * gets here through the same code; what each one's boot left (the counter, the RNG, the pads) is set alike. Backup
 * RAM was never touched online (tdd_bup_*), so the boot options are the game's defaults everywhere. */
static void session_start(void)
{
    u32 sr;

    ls_init(&L, t_seats);
    t_present = (1u << t_seats) - 1;
    counter_take();
    REG32(TDD_RNG_STATE) = t_sseed ? t_sseed : TDD_RNG_SEED;    /* the session seed, the same on every seat */
    tl_reset(&tl);
    tl_zero_edges(&tl);
    commit(0);
    t_gate = 1;
    sr = mask_irq();
    while (rd(LSR) & 1)
        (void)rd(RBR);
    t_acc = 0;
    restore_irq(sr);
    t_active = 1;
}

static void wait_bundle(u16 pad)
{
    u32 sr, t0, spins = 0;

    t_stalls++;
    sr = mask_irq();
    L.lo = 0;
    send_up(pad, LS_STALL);                     /* this run's first packet, if none went yet */
    L.waited = 1;
    restore_irq(sr);
    t_in_wait = 1;
    t0 = t_fields;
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
            WHY(4), t_end();                            /* the call is gone: this console is alone */
        if (++spins >= 0x40000u) {              /* the VBL clock stopped (masked caller): count polls instead */
            spins = 0;
            t_fields++;
        }
        if (t_fields - t0 >= (L.v2 ? 30u : 2u)) {
            t0 = t_fields;
            sr = mask_irq();
            send_up(L.up_pad, LS_STALL);
            restore_irq(sr);
        }
    }
    t_in_wait = 0;
}

#ifdef TDD3_DEBUG
/* Rig-only build (never shipped; test_hook.py checks the release image has none of it): the rig writes an op and a
 * run here on every console, far enough ahead that no console has reached it, and each applies it inside that run's
 * step, so the change lands at the same run everywhere. 1: the stage is won, as 0x0602A4FC(60, 1) (or, if a request
 * is already in flight with main state 0, that state becomes 1: val12's fix #3 for the STAGE14 boss); 2: everyone is
 * down, 0x0602A4FC(60, 0) (the CONTINUE screen). */
volatile u32 t_dbg_op, t_dbg_run, t_dbg_done, t_dbg_last;
volatile u32 t_ld_run, t_ld_n, t_ld_log[64];
volatile u32 t_ldx_calls, t_ldx_vb;   /* sync-read polls, those masked (SR.I 15) */

static void dbg_step(void)
{
    u32 op = t_dbg_op;

    if (!op || L.run != t_dbg_run)
        return;
    if (!REG16(TDD_EXIT_WORD)) {
        REG16(TDD_EXIT_WORD) = 60;
        REG8(TDD_MAIN_STATE) = op == 1;
    } else if (op == 1 && !REG8(TDD_MAIN_STATE)) {
        REG8(TDD_MAIN_STATE) = 1;
    }
    t_dbg_last = op | L.run << 8;
    t_dbg_done++;
    t_dbg_op = 0;
}
#endif

/* One lockstep step (the frame hook and the pause loops): this run's pad goes up, this run's bundle comes in, the
 * three players' pads go into the game's block, the lockstep counter ticks. */
static void __attribute__((noinline)) ls_step(void)
{
    u32 sr, chg;
    u16 pad, *row;

    sr = mask_irq();
    pad = t3_up_pad(t_acc, t_local, t_fields - t_step_field);
    t_acc = 0;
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
    if (L.run == 0)
        t_present = t3_present(L.seats, 0, row, t_present);
    chg = t3_apply(&tl, row, t_present);
    put_x(chg ? 1u : REG8(TDD_PAD_CHANGED));
    players_auto();
#ifdef TDD3_DEBUG
    dbg_step();
#endif
    L.run++;
    restore_irq(sr);
    if (t_cnt_owned)
        REG32(TDD_VBLCNT) += TDD_VBL_PER_FRAME;
    t_step_field = t_fields;
}

/* -------------------------------------------------------------- hooks -- */

/* H3/H13: both FS-init calls in main, SR.I = 15 (val12). The first one, before LOGO and any load: the mailbox, and
 * online the UART the switchboard left is retired (no interrupts; DTR and RTS stay, so the call stays up). */
u32 tdd_fsinit_c(u32 a0, u32 a1, u32 a2, u32 a3)
{
    static u32 done;

    if (!done) {
        done = 1;
        t_seed = MAILBOX[1];
        t_sseed = MAILBOX[0];
        MAILBOX[0] = MAILBOX[1] = 0;            /* a reset must not find it again */
        t_seats = t3_seats(t_seed);
        if (t_seats) {
            u32 sr = mask_irq();
            wr(LCR, rd(LCR) & 0x7F);
            wr(IER, 0);
            wr(MCR, rd(MCR) & 0xF7);            /* OUT2 off */
            BIOS_SETUINT(UART_VECTOR, 0);
            restore_irq(sr);
        }
    }
    return g_fsinit(a0, a1, a2, a3);
}

/* H4: the frame sync's only per-frame call (0x0602E886 in 0x0602E830, exe and all 16 overlays). */
void tdd_frame_c(void)
{
    g_sync();
    if (!t_tried) {
        t_tried = 1;
        if (t_seats)
            session_start();
    }
    if (t_active) {
        REG32(TDD_BUSY_POOL) = (u32)&tdd_busy0;   /* cdgate hazard 2 (val12): online the state-3 busy test reads 0 */
        ls_step();
    }
}

/* Every load-by-name (11 pool words, val12 H9). The game loads the stage overlay and DUKSEGA with SR.I = 15, so no
 * VBL keeps the helper's line alive: one STALL for an old run first gives the helper LS_QUIET_WAIT_S (6 s) of quiet
 * in place of LS_QUIET_S (1.5 s); the next keepalive clears it. */
static void load_note(void)
{
    if (t_active && L.run >= 2) {
        u32 sr = mask_irq();
        send_pkt(L.run - 2, 0, LS_STALL);
        restore_irq(sr);
    }
}

u32 tdd_load_c(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;

    load_note();
    t_ld_cur = 0;
    t3_clk_restart(&t_clk);
    r = g_load(a0, a1, a2, a3);
#ifdef TDD3_DEBUG
    t_ld_log[t_ld_n++ % 64] = REG32(TDD_STAGE_INDEX) << 16 | (t_ld_cur & 0xFFFF);
    t_ld_run = L.run;
#endif
    return r;
}

/* The sync read loop's GFS_NwExecOne (0x060377B4, pool 0x06037818: every GFS_Load / GFS_Fread of the game, the stage
 * and DUKSEGA loads among them, all with SR.I = 15): online each pass polls the field clock first, so a load keeps
 * the FIFO read and the line alive whatever the drive's speed. */
u32 tdd_ldexec_c(u32 h)
{
#ifdef TDD3_DEBUG
    t_ldx_calls++;
    t_ldx_vb += (get_sr() & 0xF0u) == 0xF0u;
    if (t_active)
#else
    if (t_active)
#endif
        poll_field();
    return (u32)g_ldexec(h);
}

/* The LOGO.OVL load: after the ending video (return PC 0x06028DAC) the game ends for everyone (val12 Quit). */
u32 tdd_logo_load_c(u32 a0, u32 a1, u32 a2, u32 ret_pc)
{
    if (t_active && tl_is_ending_logo_load(ret_pc, TDD_ENDING_PC))
        WHY(2), t_end();
    return tdd_load_c(a0, a1, a2, 0);
}

/* The DUKSEGA load (play_video, id in r7): online an idle-title INTRO is skipped through DUKSEGA's own pre-file Start
 * check, the same on every console (val12 tl_video_skip). No steps run inside a video; the VBL keeps the line up. */
u32 tdd_duk_load_c(u32 a0, u32 a1, u32 a2, u32 id)
{
    u32 r;

    if (t_active)
        tl_zero_edges(&tl), commit(0);
    r = tdd_load_c(a0, a1, a2, 0);
    if (t_active) {
        t_in_video = 1;
        if (tl_video_skip(1, id)) {
            t_inj = tl_inject_start(&tl);
            commit(0);
        }
    }
    return r;
}

u32 tdd_post_video_c(u32 a0, u32 a1, u32 a2, u32 a3)
{
    if (t_in_video) {
        t_in_video = 0;
        tl_uninject(&tl, t_inj);
        t_inj = 0;
        commit(0);
    }
    return g_postvideo(a0, a1, a2, a3);
}

/* BUG-F (val12): the in-stage pause loops run one step per iteration online. They have no frame wait of their own,
 * so each iteration first waits for the next field: one step a field, as in play (unpaced they stepped as fast as
 * bundles came, 2.5 runs a field on the rig, and flooded the line). */
void tdd_pause_tick_c(void)
{
    g_pausesnd();
    if (tl_pause_action(t_active) == TL_PAUSE_EXCHANGE) {
        while (t_fields == t_step_field)
            poll_field();
        ls_step();
    }
}

/* val7: CONTINUE No, its countdown, or its own A+B+C+Start: the game ends for everyone; Yes is native. */
u32 tdd_continue_c(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r = g_continue(a0, a1, a2, a3);
    if (tl_continue_action(t_active, r) == TL_CONT_QUIT)
        WHY(3), t_end();
    return r;
}

/* val7: the in-game A+B+C+Start exit request (1, 2) is inert online (P1's ends the game in ls_step first). */
u32 tdd_exitreq_c(u32 a0, u32 a1, u32 a2, u32 a3)
{
    if (tl_exitreq_action(t_active, REG8(TDD_DEMO_FLAG), a1) == TL_XR_SUPPRESS)
        return 0;
    return g_exitreq(a0, a1, a2, a3);
}

/* The title's native soft reset (SYS_EXECDMP) does nothing online. */
void tdd_softreset_c(void)
{
    if (tl_softreset_action(t_active) == TL_SR_SUPPRESS)
        return;
    (*(fn0 volatile *)TDD_BIOS_EXECDMP)();
}

/* --------------- cdgate (val12): the async CD read completes on the same step on every console ------------- */
const u32 tdd_busy0 = 0;

static tl_s32 cd_exec(tl_u32 h)
{
    return (tl_s32)g_nwexec(h);
}

static void cd_stat(tl_u32 h, tl_s32 *amode, tl_s32 *ndata)
{
    g_nwstat(h, amode, ndata);
}

u32 tdd_nwexec_c(u32 h)
{
    tl_s32 r;
    tl_u32 o, t;

    if (!t_active)
        return (u32)cd_exec(h);
    o = tl_cd_poll(1, h, TDD_NWEXEC_MAX_VBL, cd_exec, cd_stat, (const volatile tl_s32 *)TDD_LOAD_SIZE,
                   (const volatile tl_u32 *)&t_fields, &r, &t);
    if (o == TL_CD_STUCK)
        fatal(0xD6013DD9UL, 1);
    return (u32)r;
}

void tdd_strstop_c(void)
{
    u32 t0 = t_fields;

    if (t_active)
        while (REG32(TDD_STR_BUSY)) {
            g_strserver();
            if (t_fields - t0 > TDD_NWEXEC_MAX_VBL)
                fatal(0xD6013DD9UL, 2);
        }
    g_strstop();
}

/* R1 (val12, verbatim but for the online word): STAGE9's fade engine steps once per frame request online, every
 * pending VBL offline. r0-r2 and T only; called from VBL-IN 0x0602E910 through pools 0x0602E950 / 0x0602E954. */
__asm__("\t.text\n\t.align 2\n"
        "\t.global _tdd_fchg\n_tdd_fchg:\n"
        "\tmov.l 1f,r1\n\tmov.l @r1,r1\n"                /* t_active */
        "\ttst r1,r1\n\tmovt r2\n"                       /* r2 = offline */
        "\tmov.l 2f,r1\n\tmov.l @r1,r1\n"                /* [0x0604B6E8]: first pending VBL */
        "\tor r2,r1\n\tmov.l 3f,r2\n"
        "\tmov.l 4f,r0\n\tjmp @r0\n"                     /* the frame change; PR = the caller's */
        "\tmov.l r1,@r2\n"                               /* (delay slot) tdd_fstep_ok */
        "\t.global _tdd_fstep\n_tdd_fstep:\n"
        "\tmov.l 3f,r1\n\tmov.l @r1,r1\n"
        "\ttst r1,r1\n\tbt 9f\n"                         /* not a stepping VBL: return */
        "\tmov.l 5f,r0\n\tjmp @r0\n\tnop\n"              /* the fade step; PR = the caller's */
        "9:\trts\n\tnop\n"
        "\t.align 2\n"
        "1:\t.long _t_active\n2:\t.long 0x0604B6E8\n3:\t.long _tdd_fstep_ok\n"
        "4:\t.long 0x06040B38\n5:\t.long 0x0602F4F8\n");

/* ---------------------------------------------- H10 backup RAM: none online ---- */
/* LOGO's 5 BUP pool words point at tdd_bup_vec (val12). Offline every entry is the real one. Online no backup RAM is
 * read or written: Stat says no device (BUP_NON, 1), so LOGO(1) takes its own no-save path (0x06060258 -> F54 = 0 ->
 * 0x060602C0: the defaults 0x06062FA8) on every console; Read says the same, Write writes nothing. */
static fn4 bup_real(u32 off)
{
    return *(fn4 *)(REG32(TDD_BUP_VECTOR) + off);
}

u32 tdd_bup_stat_c(u32 a, u32 b, u32 c, u32 d)
{
    return t_seats ? 1u : bup_real(12)(a, b, c, d);
}

u32 tdd_bup_write_c(u32 a, u32 b, u32 c, u32 d)
{
    return t_seats ? 0u : bup_real(16)(a, b, c, d);
}

u32 tdd_bup_read_c(u32 a, u32 b, u32 c, u32 d)
{
    return t_seats ? 1u : bup_real(20)(a, b, c, d);
}

/* entries nobody reaches through these pool words (val12 test_bup_unused_entries_unreachable) */
static u32 bup_other(u32 a, u32 b, u32 c, u32 d)
{
    (void)a; (void)b; (void)c; (void)d;
    fatal(0xD6013DD7UL, 0);
}

TDD_THUNK(tdd_bup_stat, tdd_bup_stat_c);
TDD_THUNK(tdd_bup_write, tdd_bup_write_c);
TDD_THUNK(tdd_bup_read, tdd_bup_read_c);
extern u32 tdd_bup_stat(u32, u32, u32, u32);
extern u32 tdd_bup_write(u32, u32, u32, u32);
extern u32 tdd_bup_read(u32, u32, u32, u32);

static fn4 const tdd_bup_tbl[10] = {
    bup_other, bup_other, bup_other, tdd_bup_stat, tdd_bup_write,
    tdd_bup_read, bup_other, bup_other, bup_other, bup_other,
};
const u32 tdd_bup_vec = (u32)tdd_bup_tbl;

/* ------------------------------------------------------------ thunks ---- */
TDD_THUNK(tdd_frame, tdd_frame_c);
TDD_THUNK(tdd_fsinit, tdd_fsinit_c);
TDD_THUNK(tdd_vbl, tdd_vbl_c);
TDD_THUNK(tdd_duk_vbl, tdd_duk_vbl_c);
TDD_THUNK(tdd_parse, tdd_parse_c);
TDD_THUNK(tdd_load, tdd_load_c);
TDD_THUNK(tdd_padreset, tdd_padreset_c);
TDD_THUNK(tdd_softreset, tdd_softreset_c);
TDD_THUNK(tdd_pause_tick, tdd_pause_tick_c);
TDD_THUNK(tdd_continue, tdd_continue_c);
TDD_THUNK(tdd_exitreq, tdd_exitreq_c);
TDD_THUNK(tdd_post_video, tdd_post_video_c);
TDD_THUNK(tdd_ldexec, tdd_ldexec_c);
extern void tdd_softreset(void);
const u32 tdd_softreset_vec = (u32)tdd_softreset;   /* the game reads *vec */
/* tdd_logo_load: like TDD_THUNK, plus r7 = the caller's PR (return address) */
__asm__("\t.text\n\t.align 2\n\t.global _tdd_logo_load\n"
        "_tdd_logo_load:\n"
        "\tsts pr,r7\n\tmov.l 1f,r0\n\tbra _tdd_thunk_common\n\tnop\n"
        "\t.align 2\n1:\t.long _tdd_logo_load_c\n");
/* tdd_duk_load: like TDD_THUNK, plus r7 = play_video's r9 (the video id) */
__asm__("\t.text\n\t.align 2\n\t.global _tdd_duk_load\n"
        "_tdd_duk_load:\n"
        "\tmov r9,r7\n\tmov.l 1f,r0\n\tbra _tdd_thunk_common\n\tnop\n"
        "\t.align 2\n1:\t.long _tdd_duk_load_c\n");
