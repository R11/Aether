/*
 * hook.c -- Gungriffon II (Japan) for two Saturns on R11's lockstep system (Aether Online).
 *
 * Built on eaudunord's Gungriffon II XBAND build G5: its glue (/GAME2/0 file 0x4000-0x7FFF, copied to 0x002EC000) is an
 * XBLIBNET look-alike whose game layer (0x002EE200-0x002EEC9F) makes three 8-byte exchanges through its own modem
 * transport: battle (0x002EE498, once a ROBSYS frame), menu (0x002EE6D8, every /2 pad read) and config (0x002EE83C, the
 * loadouts at a versus start). eaudunord's game layer, his trampolines into the game and every check of his stay; what
 * changes is the transport: each exchange is one lockstep run, this console's 2-byte word up and both seats' words
 * back in the run's bundle (R11's wire, ls_wire.h), turned back into the two 8-byte packets his layer checks
 * (g5_logic.h). The hook lives in his transport's code, which nothing calls any more (mkg5.py's ledger).
 *
 * Entries (each called through a pool word mkg5.py repoints; contexts measured from the glue):
 *   g5_record  the stub's record check (0x060090EC), masked, before the stub copies the IP over the mailbox
 *   g5_conn    connect (0x002EE480), masked by 0x002EE3E0: session start and the seat hello run masked
 *   g5_open    open (4 pool words): no transport to open; the glue's pipeline depth stays 0 (the helper delays)
 *   g5_xbattle / g5_xmenu / g5_xconfig  the three exchanges, unmasked
 *   g5_pump    the glue's wait loops (config, barrier), unmasked
 *   g5_vbl     the VBL service (0x002EE3D8), in eaudunord's VBL interrupt chain once connected
 *   g5_cdwait  the IP's CD wait (0x060037BC, jumped to from its first instruction), masked or not
 * NOTES.md has the rules and the evidence.
 */
#include "g5_logic.h"

typedef unsigned char  u8;
typedef unsigned short u16;
typedef unsigned int   u32;

#define REG8(a)  (*(volatile u8 *)(a))
#define REG16(a) (*(volatile u16 *)(a))
#define REG32(a) (*(volatile u32 *)(a))

/* R11's default mailbox (mkdisc.py --mailbox 06005FFC): the switchboard writes it after the library copy; the stub
 * calls g5_record before it copies the IP block over 0x06002000-0x06009FFF, which then wipes it. */
#define MAILBOX     ((volatile u32 *)0x06005FF8UL)     /* [0] the session seed, [1] START's seed */

#define UART        ((volatile u8 *)0x25895001UL)      /* 16550, registers 4 bytes apart (3DD/Keriotosse hooks) */
#define QUIRK       (*(volatile u8 *)0x2582503DUL)     /* written after every access (W16, R11's hooks) */
#define RBR 0
#define THR 0
#define LSR 20
#define MSR 24
#define FRT_FRCH     (*(volatile u8 *)0xFFFFFE12UL)    /* SH-2 free-running counter: read H, then L (SH7604 11.2.1) */
#define FRT_FRCL     (*(volatile u8 *)0xFFFFFE13UL)
#define FIELD_TICKS8 55983u     /* FRC ticks a field at phi/8 (the default TCR): 26.8435 MHz / 8 / 59.94 (3DD NOTES) */

/* ---------------------------------------------------- glue addresses (G5 /GAME2/0, measured: NOTES.md) --- */
#define G5_REC          0x202EC000UL    /* the launch record the glue keeps (cache-through) */
#define G5_REC_NET      (G5_REC + 0x28) /* 2: a network game */
#define G5_REC_MASTER   (G5_REC + 0x29) /* 1: master (P1's loadout table, the first packet) */
#define G5_DEPTH        0x202EC248UL    /* the transport's pipeline depth, read by the game layer */
#define G5_MAGIC        0x202EF840UL    /* 'GG21': the record check's mark */
#define G5_CFG_TABLE    0x26010740UL    /* /2's local loadout table, 8 entries of two halfwords (0x002EE8C2) */
#define G5_PAD_NOW      0x26052880UL    /* ROBSYS: this frame's pad (active-high; its soft-reset test, 0x0600FF30) */
#define G5_P1_RAW       0x26023B60UL    /* /2: port 1 block 0x06023B58 +8, the raw pad (its soft-reset test reads
                                           byte 2: St A C B active-low, 0x06023B22) */

typedef struct { u16 w[4]; } pkt;

static struct ls L;
static struct g5_hello Hl;
static struct g5_cfg Cf;
static struct g5_edges Eb, Em;     /* each seat's last battle / menu slot: presses and releases */
static u8 Tmine[32];               /* this console's loadout table as it streamed */
static u32 t_row[LS_NP];

/* What the rig reads (hook.sym _g5): the mailbox as read, the seat, the run, the stalls, the fields counted, the
 * pad words' unused bits as the game left them (or'ed, and'ed), the last check word, a fatal's code, the config
 * stream's runs, the exchanges made. */
struct g5_state {
    u32 seed, sseed, seats, active, seat, run, stalls, fields;
    u32 menu_low_or, menu_low_and, press_low_or, held_b2_or, chk, fatal, fatal_detail, cfg_runs, battles, menus;
    u32 rx_bad, rx_next, resends, polls, cdw_calls, cdw_keep, held_or, menu_quits;
};
volatile struct g5_state g5 = { .menu_low_and = 7 };

static u32 t_in_wait, t_quiet, t_polls;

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

static u32 frc(void)
{
    u32 h = FRT_FRCH;
    return h << 8 | FRT_FRCL;
}

/* SMPC SYSRES, as the console's own reset (R11's hooks): the Satiator's menu, then Aether, or the switchboard. */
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

/* A rule of the wire broke (no seat after G5_ROUNDS hellos, a foreign hello, a config table that moved): the session
 * cannot go on. The rig-only build holds here, masked, for the rig to read g5.fatal; a release console resets into
 * its front end, as at any other end. */
static void __attribute__((noinline, noreturn)) fatal(u32 code, u32 detail)
{
    g5.fatal = code;
    g5.fatal_detail = detail;
#ifdef G5_DEBUG
    mask_irq();
    for (;;)
        ;
#else
    sysres();
#endif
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
        sysres();                           /* the helper's RESET: a quit, a switch, or the other Saturn left */
}

/* Masked or in the VBL interrupt only. */
static void send_pkt(u32 run, u32 pad, u8 info)
{
    u8 p[12];
    u32 i, n = ls_packet(&L, run, pad, info, p);

    for (i = 20000; i && !(rd(LSR) & 0x20); i--)
        ;
    for (i = 0; i < n; i++)
        wr(THR, p[i]);
    t_quiet = 0;
}

static void send_up(u32 word, u32 hash, u8 info)
{
    ls_take(&L, word);
    send_pkt(L.run, L.up_pad, info & LS_STALL ? info : (u8)(info | ls_info(L.run, hash, g5.stalls, 0, L.rx_bad)));
}

/* A wait for this run's bundle: a STALL repeat every 30 fields asks the helper to go back and resend what this console
 * missed (a FIFO overrun while the game had the VBL off). Its clock: the VBL's field count when it runs; else the SH-2
 * FRC (the hello waits masked); else a poll count (the battle program reprograms the FRT: measured, rig r2). */
static void wait_bundle(u32 word, u32 hash)
{
    u32 sr, last = frc(), ticks = 0, fields = 0, vbl = g5.fields, polls = 0;

    g5.stalls++;
    sr = mask_irq();
    L.lo = 0;
    send_up(word, hash, LS_STALL);              /* this run's first packet, if none went yet */
    L.waited = 1;
    restore_irq(sr);
    t_in_wait = 1;
    for (;;) {
        u32 now;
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
            sysres();                           /* the call is gone: back to the front end */
        g5.polls = ++t_polls;
        now = frc();
        ticks += (now - last) & 0xFFFFu;
        last = now;
        if (g5.fields != vbl) {                 /* the VBL runs: it is the clock */
            vbl = g5.fields;
            fields++;
            ticks = polls = 0;
        } else if (ticks >= FIELD_TICKS8) {
            ticks -= FIELD_TICKS8;
            fields++;
            polls = 0;
        } else if (++polls >= 0x4000u) {        /* neither moves: a last resort (g5.polls: the rig's rate) */
            polls = 0;
            fields++;
        }
        if (fields >= (L.v2 ? 30u : 2u)) {
            fields = 0;
            g5.resends++;
            sr = mask_irq();
            send_up(L.up_pad, hash, LS_STALL);
            restore_irq(sr);
        }
    }
    t_in_wait = 0;
}

/* One run: this console's word up, the run's bundle in; t_row holds both seats' words. */
static const u32 *__attribute__((noinline)) step(u32 word, u32 hash)
{
    u32 sr = mask_irq();

    rx_all();
    ls_lead(&L);
    if (ls_due(&L, word))
        send_up(word, hash, 0);
    if (++L.upk == LS_UPK)
        L.upk = 0;
    restore_irq(sr);
    if (!ls_have(&L))
        wait_bundle(word, hash);
    sr = mask_irq();
    t_row[0] = L.q[L.run % LS_QN][0];
    t_row[1] = L.q[L.run % LS_QN][1];
    L.run++;
    g5.run = L.run;
    g5.rx_bad = L.rx_bad;
    g5.rx_next = L.rx_next;
    restore_irq(sr);
    return t_row;
}

/* ----------------------------------------------------------------- entries -- */

/* The stub's record check. A lockstep launch (START's seed 4C530202 in the mailbox): the record eaudunord's layer reads,
 * as a network game; the seat comes from the hello. Anything else is not this disc's launch: the stub stops (as G5
 * does without XBAND OS's record). */
u32 g5_record(u32 lib)
{
    u32 i;

    (void)lib;
    g5.seed = MAILBOX[1];
    g5.sseed = MAILBOX[0];
    g5.seats = g5_seats(g5.seed);
    if (!g5.seats)
        return 1;
    for (i = 0; i < 0x80; i += 4)
        REG32(G5_REC + i) = 0;
    REG32(G5_REC) = g5.sseed;
    REG8(G5_REC_NET) = 2;
    REG8(G5_REC_MASTER) = 0;
    REG32(G5_MAGIC) = 0x47473231u;
    return 0;
}

/* Connect: once, the session starts and the hello tells this console its seat (seat 1, the room's host, is master).
 * Called masked: the VBL does not run, the waits count polls. */
u32 g5_conn(void)
{
    const u32 *row;
    u32 r;

    if (!g5.seats)
        fatal(1, 0);
    if (g5.active)
        return 2;
    ls_init(&L, LS_NP);
    while (rd(LSR) & 1)
        (void)rd(RBR);
    g5.active = 1;
    Hl.nonce[0] = g5_nonce(g5.sseed, frc() ^ g5.fields << 16);
    for (;;) {
        row = step(g5_hello_word(Hl.round, Hl.nonce[Hl.round % G5_ROUNDS]), 0);
        r = g5_hello_row(&Hl, row);
        if (r == G5_HELLO_SEAT)
            break;
        if (r == G5_HELLO_LOST)
            fatal(2, row[0]);
        if (r == G5_HELLO_REROLL) {
            if (Hl.round >= G5_ROUNDS)
                fatal(3, Hl.round);
            Hl.nonce[Hl.round % G5_ROUNDS] = g5_nonce(Hl.nonce[(Hl.round - 1) % G5_ROUNDS], t_polls ^ frc() << 12);
        }
    }
    g5.seat = Hl.seat;
    REG8(G5_REC_MASTER) = Hl.seat == 0;
    return 2;
}

u32 g5_open(u32 size, u32 depth)
{
    (void)size;
    (void)depth;
    REG8(G5_DEPTH) = 0;
    return 0;
}

static pkt *slot_pkt(pkt *mo, pkt *so, u32 s)
{
    return s == 0 ? mo : so;
}

/* Battle: [held, presses, frame, check]. The held word goes up; every console takes each seat's presses from its
 * battle slots (g5_battle_slot). The check goes to the helper as the aux hash; each seat's packet gets this console's
 * frame and check (lockstep keeps both the same; a difference is the helper's desync, not the glue's). */
u32 g5_xbattle(const pkt *tx, pkt *mo, pkt *so)
{
    const u32 *row;
    u32 s;

    g5.held_b2_or |= tx->w[0] & 4u;
    g5.held_or |= tx->w[0];
    g5.chk = tx->w[3];
    g5.battles++;
    row = step(g5_battle_word(tx->w[0], (REG16(G5_PAD_NOW) & G5_QUIT) == G5_QUIT), g5_hash6(tx->w[3]));
    for (s = 0; s < LS_NP; s++) {
        pkt *p = slot_pkt(mo, so, s);
        g5_battle_slot(&Eb, s, row[s], &p->w[0], &p->w[1]);
        p->w[2] = tx->w[2];
        p->w[3] = tx->w[3];
    }
    return 0;
}

/* Menu: [presses, releases (active low), 6D00 | ready, count]. The raw pad goes up; every console takes each seat's
 * edges from its menu slots (g5_menu_slot), as the game's own pad routine takes them from consecutive polls. */
u32 g5_xmenu(const pkt *tx, pkt *mo, pkt *so)
{
    const u32 *row;
    u32 s, ready;
    u16 raw = REG16(REG32(G5_P1_RAW) + 2);

    g5.menu_low_or |= raw & 7u;
    g5.menu_low_and &= raw & 7u;
    g5.menus++;
    if (!(raw & G5_QUIT))
        g5.menu_quits++;
    row = step(g5_menu_word(raw, tx->w[2] & 1u, !(raw & G5_QUIT)), 0);
    for (s = 0; s < LS_NP; s++) {
        pkt *p = slot_pkt(mo, so, s);
        g5_menu_slot(&Em, s, row[s], &p->w[0], &p->w[1], &ready);
        p->w[2] = (u16)((tx->w[2] & ~1u) | ready);
        p->w[3] = tx->w[3];
    }
    return 0;
}

/* Config: [6700 | round, mode, entry hw0, entry hw1]. Round 0 streams this console's whole table (32 bytes as 64
 * nibbles) and takes the other's; each round then answers from it. The table must not change under the stream. The
 * mode word is not sent: eaudunord's check (0x002EE928) requires the master's and the slave's to differ in bit 0 only, so the
 * other's is this one's with bit 0 flipped. */
u32 g5_xconfig(const pkt *tx, pkt *mo, pkt *so)
{
    u32 i = tx->w[0] & 7u, k, s;
    pkt *me, *peer;

    if (i == 0) {
        u8 mine[32];
        for (k = 0; k < 16; k++) {
            u16 v = REG16(G5_CFG_TABLE + 2 * k);
            mine[2 * k] = (u8)(v >> 8);
            mine[2 * k + 1] = (u8)v;
        }
        for (k = 0; k < 32; k++)
            Tmine[k] = mine[k];
        g5_cfg_start(&Cf, mine);
        for (k = 0;; k++) {
            if (g5_cfg_row(&Cf, step(g5_cfg_up(&Cf), 0), g5.seat))
                break;
            if (k > 4000u)
                fatal(4, k);
        }
        g5.cfg_runs = k + 1;
    }
    if (tx->w[2] != (u16)(Tmine[4 * i] << 8 | Tmine[4 * i + 1]) ||
        tx->w[3] != (u16)(Tmine[4 * i + 2] << 8 | Tmine[4 * i + 3]))
        fatal(5, i);
    s = g5.seat;
    me = slot_pkt(mo, so, s);
    peer = slot_pkt(mo, so, 1 - s);
    for (k = 0; k < 4; k++)
        me->w[k] = tx->w[k];
    peer->w[0] = tx->w[0];
    peer->w[1] = (u16)(tx->w[1] ^ 1u);
    peer->w[2] = (u16)(g5_cfg_peer_byte(&Cf, 4 * i) << 8 | g5_cfg_peer_byte(&Cf, 4 * i + 1));
    peer->w[3] = (u16)(g5_cfg_peer_byte(&Cf, 4 * i + 2) << 8 | g5_cfg_peer_byte(&Cf, 4 * i + 3));
    return 0;
}

/* The IP's CD wait (0x060037BC: 32,769 spins between the CD status polls of its read routine 0x06003630 and the
 * other CD calls; every program switch reads through it, with the VBL masked for 20-200+ fields: rig r4, r5). mkg5.py
 * points its first instruction here (jmp, the caller's PR kept). Each call drains the FIFO; while the VBL has not
 * moved for G5_CDW_KEEP calls, an old-run STALL tells the helper this console is alive and loading. Then the same
 * spin, and a positive r0 (0x06003786 tests it >= 0). Calls, not fields, are the clock: the FRT is the game's. */
#define G5_CDW_KEEP 16u
u32 g5_cdwait(void)
{
    static u32 vbl, still;
    u32 sr;
    volatile u32 i;

    if (g5.active && !t_in_wait) {
        sr = mask_irq();
        rx_all();
        if (g5.fields != vbl) {
            vbl = g5.fields;
            still = 0;
        } else if (++still >= G5_CDW_KEEP && L.run >= 2) {
            still = 0;
            g5.cdw_keep++;
            send_pkt(L.run - 2, 0, LS_STALL);
        }
        restore_irq(sr);
    }
    g5.cdw_calls++;
    for (i = 0; i <= 0x8000u; i++)
        ;
    return 0x8032u;
}

void g5_pump(void)
{
    u32 sr;

    if (!g5.active)
        return;
    sr = mask_irq();
    rx_all();
    restore_irq(sr);
}

/* Every field once connected (eaudunord's VBL chain, 0x002EF000 -> 0x002EE380). */
void g5_vbl(void)
{
    g5.fields++;
    if (!g5.active)
        return;
    rx_all();                       /* the 16-byte FIFO, once a field (the helper's pacing assumes it) */
    if (!t_in_wait && ++t_quiet >= (L.v2 ? 15u : 8u) && L.run >= 2)
        send_pkt(L.run - 2, 0, LS_STALL);   /* alive while it loads: an old run the helper ignores, as a STALL so the
                                               helper allows LS_QUIET_WAIT_S (6 s) of quiet, not 1.5 s: the game's
                                               program loads mask the VBL for 20-120 fields (rig r3) */
}
