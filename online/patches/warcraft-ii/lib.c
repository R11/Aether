/*
 * lib.c -- WarCraft II (USA) for two Saturns on R11's lockstep system (Aether Online): an XBAND game library.
 *
 * Built on Joe's and LikeAGFeld's WarCraft II XBAND port RC2 (xbandpatcher ba6dc0b, glue/ports/warcraft2): the game,
 * the port and Joe's glue run byte for byte as RC2 has them. The glue reaches the network only through XBLIBNET's
 * dispatch table at lib + 0x80 (glue/xband_api.h, R29), so this file takes the library's place at 0x002D0200 and
 * answers the same calls: every exchange the glue makes (bring-up, barriers, port syncs, keepalives, the exit protocol,
 * the game's own message stream) goes up to the console's Aether helper as one slot of R11's wire and comes back in
 * the bundles (ls12.h), in order and whole (chan.h). The wire and the hook pattern are R11's (switchboard,
 * notes/design.md "Lockstep sessions"); the UART, reset and wait code follow our three-dirty-dwarves hook.
 *
 * Offline (no lockstep START seed in the mailbox) XBInitXBAND says local game and the glue never calls again.
 */
#include "run.h"

typedef unsigned char  u8;
typedef unsigned short u16;
typedef unsigned int   u32;
typedef int            s32;

#define REG8(a)  (*(volatile u8 *)(a))
#define REG32(a) (*(volatile u32 *)(a))

/* The front end's lockstep launch leaves START's seed at MAILBOX + 4 and the session seed at MAILBOX (mkdisc.py
 * --mailbox 002E5DBC): right above the glue's _end, in RC2's LWRAM free tail; mkwc2.py cuts those 16 bytes out of
 * the stub's zero pass. XBInitXBAND reads and clears them. */
#define MAILBOX      ((volatile u32 *)0x002E5DB8UL)
#define START_SEED   0x4C53020CUL      /* helper ls_start_seed(2 seats, LS_TRANSPORT) */
#define LIB_Q        8u                /* gameDataQueueSize: the pair of exchange k comes back at exchange k + LIB_Q */
#define SEAT_RUNS    8u                /* bundles with the other console's slot before its seat is taken as known */
#define SEAT_ALONE   600u              /* runs whose bundles never carry the other console: it is gone, reset */
#define SEAT_FIELDS  (3u * 3600u)      /* fields for the whole seat handshake (3 minutes): reset */
#define GONE_RUNS    30u               /* runs in a row with the other console's slot the helper's idle pad: it left */
#define LEAVE_FIELDS 720u              /* after the close: the helper's RESET within 12 s (its host waits 8 s at most
                                          for every console's stop frame, LS_STOP_S), or SYSRES */

#define UART        ((volatile u8 *)0x25895001UL)      /* 16550, registers 4 bytes apart (glue/uart.h, measured) */
#define QUIRK       (*(volatile u8 *)0x2582503DUL)     /* written after every access (W16, R11's hooks) */
#define RBR 0
#define THR 0
#define MCR 16
#define LSR 20
#define MSR 24

/* XBANDLIB.H (glue/xband_api.h) */
#define XB_NETWORK_GAME     2
#define XB_LOCAL_GAME       0
#define XB_SESSION_CLOSED   (-405)
#define XB_MISMATCHED_SIZES (-713)
#define XB_ENTRIES          32

struct xb_info {
    u16 gameDataQueueSize, roundTripLatency, packetSize, errorRecoveriesCount, badPacketCount, noDataCount,
        redialCount, overrunErrorCount, parityErrorCount, frameErrorCount;
    u32 bytesReadCount, bytesWrittenCount, packetCount;
};

/* At lib + 0x200 (lib.ld): XBGetInfo's struct must lie inside the library span (the glue checks), and the glue's
 * masked-load drain reads lib + 0x226 / 0x227 as the library's receive ring indices (glue/barrier.c drain_rx, BUG-E):
 * here a count of every byte received, and the same count (the ring is never full). */
struct lib_fixed {
    struct xb_info info;
    u8 pad[0x26 - sizeof(struct xb_info)];
    volatile u8 widx, ridx;
};
_Static_assert(sizeof(struct xb_info) == 32, "XBInfo per XBANDLIB.H");
__attribute__((section(".fixed"))) struct lib_fixed lib_fixed;

/* ------------------------------------------------------------ state ---- */

static struct ls L;
static struct ch C;
static u32 t_game;                 /* XBInitXBAND's answer, once taken */
static u32 t_init, t_open, t_closed;
static volatile u32 t_active;      /* in a session: the VBL task reads the UART */
static u32 t_seat, t_peer;         /* 0 = seat 1, the room's host: DIAL (master) */
static u32 t_sseed;
volatile u32 t_fields;             /* VBL task calls */
static u32 t_stalls, t_xchg, t_rx_bytes, t_tx_bytes, t_overruns, t_gone;
static void (*t_errcb)(u32);
static u8 t_txq[64];               /* bytes for the UART: an up packet is 18 bytes, the FIFO takes 16 at a time */
static volatile u32 t_txh, t_txt;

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

/* SMPC SYSRES, as the console's own reset (R11's hooks): the Satiator's menu, then the front end; never returns. */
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

/* Masked or in the VBL task: the FIFO's free room takes up to 16 bytes once it says empty. */
static void tx_pump(void)
{
    u32 n = 16;

    if (t_txh == t_txt || !(rd(LSR) & 0x20))
        return;
    while (n-- && t_txh != t_txt) {
        wr(THR, t_txq[t_txt & 63]);
        t_txt++;
        t_tx_bytes++;
    }
}

/* Masked or in the VBL task: the parser's state is never shared with an unmasked context. */
static void rx_all(void)
{
    int n = 48;
    u8 s;

    while (n-- && ((s = rd(LSR)) & 1)) {
        if (s & 2) {
            L.rx_bad++;
            t_overruns++;
        }
        ls_rx_byte(&L, rd(RBR));
        t_rx_bytes++;
        lib_fixed.widx = lib_fixed.ridx = (u8)t_rx_bytes;
    }
    if (L.reset)
        sysres();                       /* the helper's RESET: the other console left, a switch, a restart */
}

/* Masked. */
static void tx_put(const u8 *p, u32 n)
{
    u32 i, spins;

    for (i = 0; i < n; i++) {
        for (spins = 0; t_txh - t_txt >= sizeof t_txq && spins < 200000u; spins++) {
            tx_pump();
            rx_all();
        }
        t_txq[t_txh & 63] = p[i];
        t_txh++;
    }
    tx_pump();
}

/* ------------------------------------------------------------- runs ---- */

static void wait_bundle(void)
{
    u8 p[LS_PKT_MAX];
    u32 sr, t0, spins = 0;

    t_stalls++;
    sr = mask_irq();
    tx_put(p, run_stall(&L, 1, p));
    restore_irq(sr);
    t0 = t_fields;
    for (;;) {
        u32 got, dcd;
        sr = mask_irq();
        rx_all();
        tx_pump();
        got = ls_have(&L);
        if (got)
            tx_put(p, run_came(&L, p));
        dcd = rd(MSR) & 0x80;
        restore_irq(sr);
        if (got)
            break;
        if (!dcd)
            sysres();                           /* the call is gone */
        if (++spins >= 0x40000u) {              /* the VBL task stopped (a masked caller): count polls instead */
            spins = 0;
            t_fields++;
        }
        if (t_fields - t0 >= (L.v2 ? 30u : 2u)) {
            t0 = t_fields;
            sr = mask_irq();
            tx_put(p, run_stall(&L, 0, p));
            restore_irq(sr);
        }
    }
}

/* One run: this run's slot goes up, this run's bundle comes in, the other console's slot goes to the channel. */
static void __attribute__((noinline)) run_once(void)
{
    u8 p[LS_PKT_MAX];
    u32 sr;

    sr = mask_irq();
    rx_all();
    tx_put(p, run_begin(&L, &C, t_stalls, p));
    restore_irq(sr);
    if (!ls_have(&L))
        wait_bundle();
    sr = mask_irq();
    run_end(&L, &C, t_peer);
    restore_irq(sr);
    t_gone = run_peer_idle(&L, t_peer) ? t_gone + 1 : 0;
    if (t_gone >= GONE_RUNS)
        sysres();                               /* the other console left: back to the front end, as its helper does */
}

/* ------------------------------------------------------- the library ---- */

static u32 x_nop(void)
{
    return 0;
}

/* XBInitXBAND: a network game when the front end left a 2-seat transport START; the seat comes from the bundles. */
static u32 x_init(void)
{
    u32 seed, sr, st, t0;

    if (t_init)
        return t_game;
    t_init = 1;
    t_sseed = MAILBOX[0];
    seed = MAILBOX[1];
    MAILBOX[0] = MAILBOX[1] = 0;                /* a reset must not find it again */
    t_game = XB_LOCAL_GAME;
    if (seed != START_SEED)
        return t_game;
    ls_init(&L, LS_NP);
    ch_init(&C);
    sr = mask_irq();
    while (rd(LSR) & 1)
        (void)rd(RBR);
    restore_irq(sr);
    t_active = 1;
    t0 = t_fields;
    while ((st = ls_seat(&L, SEAT_RUNS)) == 2) {
        if ((!L.masks && L.run >= SEAT_ALONE) || t_fields - t0 >= SEAT_FIELDS)
            sysres();                           /* the glue's watchdog is not armed yet: never wait here for good */
        run_once();
    }
    if (st == 3) {                              /* a watcher: this game has no watching console */
        t_active = 0;
        return t_game;
    }
    t_seat = st;
    t_peer = st ^ 1u;
    t_game = XB_NETWORK_GAME;
    return t_game;
}

static u32 x_master(void)
{
    return t_game == XB_NETWORK_GAME && t_seat == 0;
}

static u32 x_open(u32 size, u32 rate)
{
    (void)rate;                                 /* the glue paces its own calls (XB_PORT.exchange_rate) */
    if (t_game != XB_NETWORK_GAME)
        return (u32)XB_SESSION_CLOSED;
    if (size != LS_W)
        return (u32)XB_MISMATCHED_SIZES;
    t_open = 1;
    return 0;
}

/* XBExchangeGameData: our packet k goes in, and the pair of exchange k - LIB_Q comes back; before that, the pair of
 * exchange 0 (XBLIBNET primes its queue with copies of each side's first packet, glue/lockstep.c: the bring-up's
 * HELLO barrier ends on it and the sync after it skips it as HELLO's tail). Blocks, as XBLIBNET does, until the other
 * console's packet is here. */
static u32 x_exchange(u32 local, u32 m, u32 s)
{
    u32 k = C.count, sr;

    if (!t_open || t_closed)
        return (u32)XB_SESSION_CLOSED;
    while (!ch_room(&C))
        run_once();
    sr = mask_irq();
    ch_put(&C, (const u8 *)local);
    restore_irq(sr);
    t_xchg++;
    run_once();
    k = k < LIB_Q ? 0 : k - LIB_Q;
    while (!ch_ready(&C, k))
        run_once();
    ch_pair(&C, k, t_seat == 0, (u8 *)m, (u8 *)s);
    return 0;
}

static u32 x_info(void)
{
    struct xb_info *i = &lib_fixed.info;

    i->gameDataQueueSize = LIB_Q;
    i->roundTripLatency = (u16)((C.lat << 1) + 2);
    i->packetSize = LS_W;
    i->errorRecoveriesCount = (u16)C.rewinds;
    i->badPacketCount = L.rx_bad;
    i->noDataCount = (u16)t_stalls;
    i->overrunErrorCount = (u16)t_overruns;
    i->bytesReadCount = t_rx_bytes;
    i->bytesWrittenCount = t_tx_bytes;
    i->packetCount = t_xchg;
    return (u32)i;
}

static u32 x_errcb(u32 cb)
{
    t_errcb = (void (*)(u32))cb;
    return 0;
}

/* XBVBLTask, every field from the glue's V-Blank-IN hook: the 16-byte FIFO is read once a field (the helper's pacing
 * assumes it) and the up packets drain. No keepalive: the helper's quiet rules (LS_QUIET_S) arm only after a hook's
 * first one, so a masked load of any length never ends the session. */
static u32 x_vbl(void)
{
    t_fields++;
    if (t_active) {
        rx_all();
        tx_pump();
    }
    return 0;
}

static u32 x_close(void)
{
    t_closed = 1;
    return 0;
}

/* After XBCloseSession (the glue's quit: A+B+C+Start, the pause menu's End Scenario or the Rematch prompt's Quit,
 * exchanged, so both consoles are past its END barrier): our player leaves the game the way R11's hooks say it (LEAD
 * LS_LEAVING, switchboard becbe1f; the leave cannot ride a 12-byte slot), and the helper ends the game, sets the room's
 * return and resets this console (its RESET, taken in rx_all). The call gone, or no RESET within LEAVE_FIELDS: SYSRES,
 * back to the front end as before. */
static void __attribute__((noreturn)) leave(void)
{
    u8 p[LS_PKT_MAX];
    u32 sr, dcd, t0 = t_fields, t1 = t_fields, spins = 0, again = 1;

    for (;;) {
        sr = mask_irq();
        rx_all();
        tx_put(p, run_leave(&L, again, p));
        tx_pump();
        dcd = rd(MSR) & 0x80;
        restore_irq(sr);
        again = 0;
        if (!dcd || t_fields - t0 >= LEAVE_FIELDS)
            sysres();
        if (t_fields - t1 >= 30u) {             /* say it again every 30 fields until the RESET */
            t1 = t_fields;
            again = 1;
        }
        if (++spins >= 0x40000u) {              /* the VBL task stopped (a masked caller): count polls instead */
            spins = 0;
            t_fields++;
        }
    }
}

/* After XBCloseSession: leave() (never returns). Otherwise (the glue's halter): the line goes, so the other console's
 * helper ends the game and resets it; this one keeps its halter screen for the photo. */
static u32 x_hangup(void)
{
    u32 sr;

    if (t_closed)
        leave();
    sr = mask_irq();
    wr(MCR, rd(MCR) & 0xFE);                    /* DTR off */
    t_active = 0;
    restore_irq(sr);
    return 0;
}

static u32 x_seed(void)
{
    return t_sseed;
}

static const char lib_name[] = "AETHER";

static u32 x_name(void)
{
    return (u32)lib_name;
}

/* lib + 0x80 (lib.ld), XBANDLIB.H's indices (glue/xband_api.h XBD_*). */
__attribute__((section(".table"))) u32 (*const lib_table[XB_ENTRIES])() = {
    [0] = x_nop, [1] = x_nop, [2] = x_nop, [3] = x_nop, [4] = x_nop, [5] = x_nop, [6] = x_nop,
    [7] = (u32 (*)())x_exchange, [8] = x_info, [9] = x_init,
    [10] = x_name, [11] = x_name, [12] = x_name, [13] = x_name,
    [14] = x_master, [15] = x_close, [16] = x_seed, [17] = x_nop, [18] = x_nop,
    [19] = (u32 (*)())x_errcb, [20] = x_nop, [21] = x_nop, [22] = x_nop, [23] = x_vbl, [24] = x_nop,
    [25] = x_nop, [26] = x_nop, [27] = x_nop, [28] = (u32 (*)())x_open, [29] = x_hangup, [30] = x_hangup,
    [31] = x_nop,
};
