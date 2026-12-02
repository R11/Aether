/*
 * tdd_logic.h -- the Three Dirty Dwarves port's pure logic: no target
 * addresses, no glue headers, no libc, no struct assignment. port.c builds
 * the SH-2 port from it; host_test/tdd_logic_test.c compiles the SAME
 * functions natively so tests/test_port_3dd.py checks their behaviour
 * (review fix round 1, I1). `unsigned int` is 32 bits on SH-2 GCC and on the
 * x86-64 host.
 *
 * Game facts encoded here (measured from the original 0BOOT.DAT, NOTES.md):
 *  - pad word: u16, 1 = pressed; b1 Up, b2 Left, b3 Right (paired-emulation
 *    run E5, measured), b0 Down (by elimination), b4 B, b5 A, b6 C, b7 Start
 *    (E6), b8-b12 Z Y X R L (relayed);
 *  - pad block written by the SMPC parser 0x0602EC14: held[3], edge[3],
 *    src[3] = (port << 4) + connectors, count, any = count != 0, sticky
 *    changed flag (set when count changes); slots are filled in discovery
 *    order and slots >= count are zero-filled (0x0602ED44-0x0602ED6E);
 *  - the input step 0x06029424 treats slot i as player i.
 */
#ifndef TDD_LOGIC_H
#define TDD_LOGIC_H

typedef unsigned int   tl_u32;
typedef unsigned short tl_u16;
typedef unsigned char  tl_u8;

#define TL_NPADS        3u
#define TL_BUTTONS      0x1FFFu

/* the game's pad block, as the port reads / writes it */
struct tl_block {
    tl_u16 held[TL_NPADS];
    tl_u16 edge[TL_NPADS];
    tl_u8  src[TL_NPADS];
    tl_u8  count, any, chg;
};

/* exchanged per-player state (players, not slots) */
struct tl_state {
    struct tl_block x;          /* authoritative compacted block */
    tl_u16 btn[TL_NPADS];       /* per player, last exchanged held word */
    tl_u16 edge[TL_NPADS];      /* per player, last derived new presses */
    tl_u8  present[TL_NPADS];
    tl_u8  last_count;
};

/* src byte a native parser would give each player's pad: P1 = dialing port
 * 1 (0x01, direct), P2 = waiting port 1 (0x11 as "second pad"), P3 =
 * waiting port 2 (0x12). Only stability and distinctness matter: the input
 * step compares src[i] with the value latched at join (0x06051F48[i]). */
static const tl_u8 tl_src_const[TL_NPADS] = { 0x01, 0x11, 0x12 };

static inline void tl_block_copy(struct tl_block *d, const struct tl_block *s)
{
    tl_u32 i;
    for (i = 0; i < TL_NPADS; i++) {
        d->held[i] = s->held[i];
        d->edge[i] = s->edge[i];
        d->src[i] = s->src[i];
    }
    d->count = s->count;
    d->any = s->any;
    d->chg = s->chg;
}

static inline void tl_reset(struct tl_state *s)
{
    tl_u32 i;
    for (i = 0; i < TL_NPADS; i++) {
        s->x.held[i] = 0; s->x.edge[i] = 0; s->x.src[i] = 0;
        s->btn[i] = 0; s->edge[i] = 0; s->present[i] = 0;
    }
    s->x.count = 0; s->x.any = 0; s->x.chg = 0;
    s->last_count = 0;
}

/* One players[] write-in (glue pad_write). Edge = held & ~previous exchanged
 * held of the SAME player, so both consoles derive identical new presses; a
 * re-write of the same held (barrier tail) gives edge 0. Then the block is
 * compacted like the native parser: present players fill slots 0.. in
 * player order, the rest is zero-filled, count = number present.
 * Returns 1 when count changed (the caller raises the sticky flag). */
static inline tl_u32 tl_pad_write(struct tl_state *s, tl_u32 player,
                                  tl_u32 buttons, tl_u32 present)
{
    tl_u32 p, slot, b;
    if (player >= TL_NPADS)
        return 0;
    b = present ? (buttons & TL_BUTTONS) : 0;
    s->edge[player] = (tl_u16)(b & ~(tl_u32)s->btn[player]);
    s->btn[player] = (tl_u16)b;
    s->present[player] = (tl_u8)(present != 0);
    slot = 0;
    for (p = 0; p < TL_NPADS; p++) {
        if (!s->present[p])
            continue;
        s->x.held[slot] = s->btn[p];
        s->x.edge[slot] = s->edge[p];
        s->x.src[slot] = tl_src_const[p];
        slot++;
    }
    s->x.count = (tl_u8)slot;
    s->x.any = (tl_u8)(slot != 0);
    for (; slot < TL_NPADS; slot++) {
        s->x.held[slot] = 0; s->x.edge[slot] = 0; s->x.src[slot] = 0;
    }
    if (s->x.count != s->last_count) {
        s->last_count = s->x.count;
        return 1;
    }
    return 0;
}

/* Clear every new press (e.g. before a video: native edges last one
 * INTBACK). */
static inline void tl_zero_edges(struct tl_state *s)
{
    tl_u32 i;
    for (i = 0; i < TL_NPADS; i++) {
        s->x.edge[i] = 0;
        s->edge[i] = 0;
    }
}

/* Local sampling from the block the game's parser just wrote: the first
 * slot (< count) whose src high nibble is 0 is Saturn port 1, 1 is port 2.
 * out_present[k] / out_btn[k] for k = 0 (port 1), 1 (port 2). */
static inline void tl_capture(const struct tl_block *parsed,
                              tl_u32 out_present[2], tl_u32 out_btn[2])
{
    tl_u32 i, n = parsed->count;
    out_present[0] = out_present[1] = 0;
    out_btn[0] = out_btn[1] = 0;
    if (n > TL_NPADS)
        n = TL_NPADS;
    for (i = 0; i < n; i++) {
        tl_u32 port = (tl_u32)parsed->src[i] >> 4;
        if (port < 2 && !out_present[port]) {
            out_present[port] = 1;
            out_btn[port] = parsed->held[i] & TL_BUTTONS;
        }
    }
}

/* ISR gate: after the parser wrote `blk`, the exchanged values win and the
 * sticky flag returns to its pre-parse value. */
static inline void tl_gate(struct tl_block *blk, tl_u8 chg_before,
                           const struct tl_state *s)
{
    tl_block_copy(blk, &s->x);
    blk->chg = chg_before;
}

/* After the game's own pad-block reset 0x0602E9B0 (which zeroes held, edge,
 * count, any and changed): put the exchanged values back in the same frame
 * and raise the changed flag when pads are present -- the native parser
 * would see count go 0 -> n at its next INTBACK and raise it. */
static inline tl_u8 tl_reset_chg(const struct tl_state *s)
{
    return (tl_u8)(s->x.count != 0);
}
static inline void tl_after_reset(struct tl_block *blk, const struct tl_state *s)
{
    tl_block_copy(blk, &s->x);
    blk->chg = tl_reset_chg(s);
}

/* H4 PLAYERS auto-set (val6): the value for PLAYERS 0x06051BB0, or 0 = do not
 * write. Online and outside the attract demo (0x06051CDA != 0 between
 * 0x06028F1C and 0x06028F34; the demo sets PLAYERS from its own header at
 * 0x0602B30C), PLAYERS = the exchanged pad count, at least 1 (the native
 * PLAYERS handler 0x06061FF6 also uses max 1 for count 0), at most 3 (the
 * game's per-player arrays). Identical on both consoles: count is exchanged. */
static inline tl_u32 tl_players_value(tl_u32 online, tl_u32 demo, tl_u32 count)
{
    if (!online || demo)
        return 0u;
    if (count == 0u)
        return 1u;
    return count > TL_NPADS ? TL_NPADS : count;
}

/* Videos (val6, NOTES.md "Videos"): play_video 0x06028A54's id (r9) -> the
 * id table 0x06028AA8: 0, 1 and > 5 play INTRO.AVI, 2 END, 3 DUNGEON, 4 MAP,
 * 5 ENDEASY. Online the INTRO is skipped on both consoles: Start is ORed into
 * the exchanged held word of slot 0, so DUKSEGA's own pre-file check
 * 0x06060076 takes its native skip branch. tl_inject_start returns the bits
 * it set; tl_uninject clears exactly those after the video. */
#define TL_START 0x0080u
static inline tl_u32 tl_video_skip(tl_u32 online, tl_u32 id)
{
    return online && (id <= 1u || id > 5u);
}
static inline tl_u32 tl_inject_start(struct tl_state *s)
{
    tl_u32 m = TL_START & ~(tl_u32)s->x.held[0];
    s->x.held[0] = (tl_u16)(s->x.held[0] | TL_START);
    return m;
}
static inline void tl_uninject(struct tl_state *s, tl_u32 m)
{
    s->x.held[0] = (tl_u16)(s->x.held[0] & ~m);
}

/* LOGO.OVL load-by-name: main calls it from 0x06028CEE (loop head, every
 * iteration: between stages, after attract demos) and from 0x06028DA8 (only
 * after the ending video, stage index > 15). The caller passes its own
 * return address; only the ending one ends the session. */
static inline tl_u32 tl_is_ending_logo_load(tl_u32 return_pc, tl_u32 ending_pc)
{
    return return_pc == ending_pc;
}

/* DUKSEGA video-player allocation check (review round 2). Its wrappers
 * 0x06061830 (malloc, kind in r5) and 0x06061860 (calloc, kind in r6) call
 * MEM_Malloc 0x06041F84; on NULL they fall back to the fixed LWRAM address
 * 0x00200000 (TDDLO data) when kind == 2, else return NULL (calloc then
 * memsets NULL). Returns 0 = fine, else which halt: */
#define TL_ALLOC_OK        0u
#define TL_ALLOC_NULL      1u  /* NULL would reach the player (D6013DD5) */
#define TL_ALLOC_LWRAM     2u  /* NULL -> LWRAM 0x00200000 fallback (D6013DD6) */
static inline tl_u32 tl_alloc_verdict(tl_u32 result, tl_u32 kind)
{
    if (result != 0)
        return TL_ALLOC_OK;
    return kind == 2 ? TL_ALLOC_LWRAM : TL_ALLOC_NULL;
}
/* halter DETAIL: NULL -> the size; LWRAM fallback -> size << 8 | kind */
static inline tl_u32 tl_alloc_detail(tl_u32 verdict, tl_u32 size, tl_u32 kind)
{
    return verdict == TL_ALLOC_LWRAM ? ((size << 8) | (kind & 0xFFu)) : size;
}

/* Region-B baseline (fix round 3). Two arming points: the first FS-init
 * call (normal, before INTRO) and the first frame hook (only if no FS init
 * ran before it). Whichever comes first ARMS (the caller lays the canary
 * first, then passes the checksum); the other one VERIFIES against that
 * baseline, never re-arms. */
#define TL_B_ARMED     0u    /* baseline taken now (caller laid the canary) */
#define TL_B_OK        1u    /* verified: unchanged since arming */
#define TL_B_CHANGED   2u    /* verified: changed -> halt D6013DD3 */
struct tl_barm {
    tl_u32 armed;           /* 1 once a baseline exists */
    tl_u32 late;            /* 1: armed by the first frame, not FS init */
    tl_u32 sum;
};
static inline tl_u32 tl_barm_needs_arm(const struct tl_barm *a)
{
    return !a->armed;
}
static inline tl_u32 tl_barm_event(struct tl_barm *a, tl_u32 sum_now, tl_u32 from_frame)
{
    if (!a->armed) {
        a->armed = 1;
        a->late = from_frame ? 1u : 0u;
        a->sum = sum_now;
        return TL_B_ARMED;
    }
    return sum_now == a->sum ? TL_B_OK : TL_B_CHANGED;
}

/* Native soft reset (paired-emulation E6): the LOGO title loop tests slot 0
 * of the pad block (new-press Start 0x0080 with held A+B+C 0x0070,
 * 0x060617D0-0x060617E6) and then calls SYS_EXECDMP through *0x0600026C
 * (0x060617E8), which drops the console to the BIOS CD player. Online it is
 * SUPPRESSED (user directive: no button-combo disconnect; a reset would break
 * the session): the call returns and the title loop continues at 0x060618E8,
 * the same menu dispatch every non-combo path reaches. Offline unchanged. */
#define TL_SR_NATIVE   1u    /* offline: the game's own SYS_EXECDMP */
#define TL_SR_SUPPRESS 2u    /* online: do nothing, return to the title loop */
static inline tl_u32 tl_softreset_action(tl_u32 online)
{
    return online ? TL_SR_SUPPRESS : TL_SR_NATIVE;
}

/* val7, game-over CONTINUE screen 0x0602AD80 (NOTES.md "Routes back to the
 * title"): it returns 1 for YES (main 0x06028D4C exts.w / cmp/pl -> rerun
 * the stage) and 0 for NO, for the countdown running out (0x258 frames) and
 * for A+B+C+Start (main then runs LOGO(3) = the title). Online every
 * return <= 0 quits both consoles to the XBAND menu (coordinator ruling:
 * timeout = NO); YES is untouched. */
#define TL_CONT_NATIVE 1u
#define TL_CONT_QUIT   2u
static inline tl_u32 tl_continue_action(tl_u32 online, tl_u32 ret)
{
    return (online && (int)(short)ret <= 0) ? TL_CONT_QUIT : TL_CONT_NATIVE;
}

/* val7, the input step's exit requests through pool 0x0602953C
 * (0x0602A4FC(a0, a1) sets the main state a1): (1, 2) from A+B+C held +
 * Start in a game (0x0602946A -> 0x060294FA) goes back to the title; online
 * it is suppressed (inert, user directive: no button-combo disconnect).
 * The same call in the attract demo (demo flag set: Start ends the demo)
 * and (1, 4) at 0x06029524 (demo data ended) stay native. */
#define TL_XR_NATIVE   1u
#define TL_XR_SUPPRESS 2u
static inline tl_u32 tl_exitreq_action(tl_u32 online, tl_u32 demo, tl_u32 state)
{
    return (online && !demo && (state & 0xFFu) == 2u) ? TL_XR_SUPPRESS : TL_XR_NATIVE;
}

/* In-stage pause (BUG-F, paired emulation val2): the end-of-frame routine
 * 0x0602E830 calls the pause function 0x0602A360 (0x0602E8BA); its two
 * loops (0x0602A3A8-0x0602A3CE wait for Start release, 0x0602A3D2-0x0602A3F6
 * wait for a Start new press) call only 0x060351CC and the input step
 * 0x06029424 -- no frame wait -- so online no exchange ran and the exchanged
 * pads froze. Online each pause-loop iteration is one lockstep exchange (both
 * consoles see the unpause press on the same step); offline unchanged. */
#define TL_PAUSE_NATIVE   1u
#define TL_PAUSE_EXCHANGE 2u
static inline tl_u32 tl_pause_action(tl_u32 online)
{
    return online ? TL_PAUSE_EXCHANGE : TL_PAUSE_NATIVE;
}

/* BUG-H keepalive during videos: the DUKSEGA player calls its frame-present
 * routine 0x0606D770 once per decoded video frame (loop 1 0x06060954, loop 2
 * 0x06060E76, 0x0606103A; plus one priming call before each loop). Each call
 * is followed by one xb_keepalive() while online; the glue makes it a no-op
 * outside a long operation. */
#define TL_KA_NONE  1u
#define TL_KA_SEND  2u
#define TL_KA_BEGIN 3u   /* val8 (D2): the first present opens the long op */
static inline tl_u32 tl_video_frame_action(tl_u32 online, tl_u32 in_video, tl_u32 lo_open)
{
    if (!(online && in_video))
        return TL_KA_NONE;
    return lo_open ? TL_KA_SEND : TL_KA_BEGIN;
}

/* val8 (D1): DUKSEGA's audio push 0x06068F60(stream, buf, n) with a NULL
 * source (*stream == 0) is a pure zero fill: 0x06068D74 writes n silent
 * samples in one tight loop (0x06068F26-0x06068F34) and returns n. At the
 * end of the ending video n is about 5.2 M samples (~7,100 frames in Beetle)
 * with no present call, so no keepalive. Online inside the video long op the
 * port splits that one call into chunks (same writes: the ring position
 * advances by each chunk) with a keepalive between chunks. */
#define TL_AUDIO_CHUNK 0x2000u
static inline tl_u32 tl_audio_chunked(tl_u32 online, tl_u32 lo_open, tl_u32 src, tl_u32 n)
{
    return online && lo_open && src == 0u && (int)n > (int)TL_AUDIO_CHUNK;
}
static inline tl_u32 tl_audio_chunk(tl_u32 left)
{
    return left > TL_AUDIO_CHUNK ? TL_AUDIO_CHUNK : left;
}

/* Debug coverage builds only (-DTDD_DEBUG_STAGE=n, 1-based, or
 * -DTDD_DEBUG_ENDING): the game's stage index for the first online stage
 * start. Index i loads STAGE(i+1)/STAGE(i+1).OVL (name table 0x0604B228,
 * 15 entries). Progression tables 0x06048C78 / 0x06048C69 give 0x63 for
 * index 13 (STAGE14), i.e. clearing it plays the ending. Out of range -> 0. */
#define TL_DBG_ENDING_INDEX 13u
static inline tl_u32 tl_dbg_stage_index(tl_u32 n, tl_u32 ending)
{
    if (ending)
        return TL_DBG_ENDING_INDEX;
    return (n >= 1u && n <= 15u) ? n - 1u : 0u;
}

/* Backup-RAM policy per BUP vector offset (SEGA_BUP.H: +12 Stat, +16 Write,
 * +20 Read). */
#define TL_BUP_FORWARD 1u    /* call the real BUP routine, nothing else */
#define TL_BUP_SKIP0   2u    /* do not call it; return 0 (no error) */
#define TL_BUP_SYNC    3u    /* call it, then adopt the DIAL console's result */
static inline tl_u32 tl_bup_action(tl_u32 off, tl_u32 online)
{
    if (!online)
        return TL_BUP_FORWARD;
    if (off == 16)
        return TL_BUP_SKIP0;
    if (off == 12 || off == 20)
        return TL_BUP_SYNC;
    return TL_BUP_FORWARD;
}
/* bytes synced besides the result: Stat -> the 24-B BupStat (if given),
 * Read -> the 9-B record only when it is read into the game's buffer. */
static inline tl_u32 tl_bup_sync_len(tl_u32 off, tl_u32 data, tl_u32 save_buf)
{
    if (off == 12)
        return data ? 24u : 0u;
    if (off == 20)
        return data == save_buf ? 9u : 0u;
    return 0u;
}

/* Native VBL-per-frame probe (MEASUREMENT-ONLY debug builds,
 * -DTDD_VBL_PROBE; never shipped): one entry per frame-hook call =
 * (VBL counter & 0xFFFF) | (scene & 0xFF) << 16 | (tag & 0xFF) << 24; the
 * reader computes deltas between consecutive entries (n = entries written,
 * the ring wraps). The ring sits in region B's tail between two guard words
 * that are checked every frame; the boot checksum skips only the ring. */
#define TL_PROBE_N 32u
struct tl_probe {
    tl_u32 n;
    tl_u32 ent[TL_PROBE_N];
};
#define TL_PROBE_GUARD_LO 0x3DDC0A5Au
#define TL_PROBE_GUARD_HI 0xA53DDC5Au
static inline void tl_probe_push(struct tl_probe *p, tl_u32 now, tl_u32 scene, tl_u32 tag)
{
    p->ent[p->n & (TL_PROBE_N - 1u)] = (now & 0xFFFFu) | ((scene & 0xFFu) << 16) | ((tag & 0xFFu) << 24);
    p->n++;
}
static inline tl_u32 tl_probe_guards_ok(tl_u32 lo, tl_u32 hi)
{
    return lo == TL_PROBE_GUARD_LO && hi == TL_PROBE_GUARD_HI;
}
/* RNG-draw diagnostic ring (-DTDD_RNG_DIAG, report C7; never in a release
 * build). One entry per draw of the game RNG 0x0603DF78: the glue lockstep
 * step at the draw (xb_g.step: a draw recorded with step S is the first one
 * the check word of packet S includes), the caller's PR (return address) and
 * the post-draw state. `n` counts every draw since the FS-init reset; `aux`
 * is the fixture's one-shot latch. Writes are index-masked, so a garbage `n`
 * (HWRAM is undefined before the reset) never writes outside the ring. */
#define TL_RNG_N 32u
struct tl_rng_ring {
    tl_u32 n;
    tl_u32 aux;
    tl_u32 ent[TL_RNG_N][3];   /* step, PR, state */
};
/* entries need no clearing: tl_rng_get never returns a slot >= n */
static inline void tl_rng_reset(struct tl_rng_ring *r)
{
    r->n = 0;
    r->aux = 0;
}
static inline void tl_rng_push(struct tl_rng_ring *r, tl_u32 step, tl_u32 pr, tl_u32 state)
{
    tl_u32 *e = r->ent[r->n & (TL_RNG_N - 1u)];
    e[0] = step;
    e[1] = pr;
    e[2] = state;
    r->n++;
}
/* i = 0 is the OLDEST retained draw. 0 if slot i holds no draw yet. */
static inline tl_u32 tl_rng_get(const struct tl_rng_ring *r, tl_u32 i,
                                tl_u32 *step, tl_u32 *pr, tl_u32 *state)
{
    tl_u32 n = r->n, k;
    if (i >= TL_RNG_N || (n < TL_RNG_N && i >= n))
        return 0;
    k = (n < TL_RNG_N ? i : n + i) & (TL_RNG_N - 1u);
    *step = r->ent[k][0];
    *pr = r->ent[k][1];
    *state = r->ent[k][2];
    return 1;
}
/* Deliberate-desync fixture (-DTDD_RNG_DIAG_FIXTURE=<step>, emulator only):
 * one extra draw on the DIAL console (role 1) at the first lockstep frame
 * whose step is >= `at` (a barrier exchange can consume the exact step), once
 * per boot (latch). */
static inline tl_u32 tl_rng_fixture_fires(tl_u32 role, tl_u32 step, tl_u32 at, tl_u32 *latch)
{
    if (role != 1u || step < at || *latch)
        return 0;
    *latch = 1;
    return 1;
}

/* 1 if the region-B checksum covers this word: everything from the canary to
 * 0x06100000 except the probe ring [ring_lo, ring_hi) in probe builds. */
static inline tl_u32 tl_bsum_covers(tl_u32 addr, tl_u32 probe, tl_u32 ring_lo, tl_u32 ring_hi)
{
    return !(probe && addr >= ring_lo && addr < ring_hi);
}

/* ---------------- class-0x17 / STAGE14 async CD load poll (val11 cdgate) ----
 * docs/3dd-desync-rca.md Phase 1b/3/4 + the early review (C1, I1, I2, I3).
 * The game polls an asynchronous asset read once per tick (state 4 of the
 * class-0x17 controller 0x06021408; STAGE14 0x060630FA): GFS_NwExecOne 0 =
 * done; < 0 = error (the game prints "execone error" and retries from state
 * 3); > 0 = GFS_NwGetStat, done iff amode == FREAD (1) and ndata >= the read
 * size; else poll again next tick. The tick of completion is the console's
 * own CD drive's, so online it must not decide a game tick by itself.
 *
 * tl_cd_poll(online, ...) returns
 *   TL_CD_NATIVE  offline: ONE exec call, *r = its value unchanged (the game's
 *                 own per-tick poll, exactly as on the original disc);
 *   TL_CD_DONE    online, completed: *r = 0 (the game proceeds);
 *   TL_CD_NEG     online, exec < 0: *r = that value (native retry, state 3);
 *   TL_CD_STUCK   online, no completion within max_vbl VBLs (a GFS ERROR 3
 *                 never completes either): the caller halts.
 * Online the poll spins inside the tick: this is a blocking call and its
 * silent phase must stay below XB_SILENT_MAX_VBLS (glue/lockstep.h). *spent =
 * VBLs spent. `size` is re-read after every GetStat, as the game does. */
typedef int tl_s32;
#define TL_CD_DONE   0u
#define TL_CD_NEG    1u
#define TL_CD_STUCK  2u
#define TL_CD_NATIVE 3u
static inline tl_u32 tl_cd_poll(tl_u32 online, tl_u32 h, tl_u32 max_vbl,
                                tl_s32 (*exec)(tl_u32),
                                void (*stat)(tl_u32, tl_s32 *, tl_s32 *),
                                const volatile tl_s32 *size,
                                const volatile tl_u32 *vbl,
                                tl_s32 *r, tl_u32 *spent)
{
    tl_s32 st[2];
    tl_u32 t0 = *vbl, o;
    *spent = 0;
    if (!online) {
        *r = exec(h);
        return TL_CD_NATIVE;
    }
    for (;;) {
        *r = exec(h);
        if (*r == 0) { o = TL_CD_DONE; break; }
        if (*r < 0)  { o = TL_CD_NEG; break; }
        stat(h, &st[0], &st[1]);
        if (st[0] == 1 && st[1] >= *size) { *r = 0; o = TL_CD_DONE; break; }
        if (*vbl - t0 > max_vbl) { o = TL_CD_STUCK; break; }
    }
    *spent = *vbl - t0;
    return o;
}

/* PROBE3 word (val11): (max spin VBLs over the session's online polls << 16)
 * | (number of online polls, saturating at 0xFFFF) */
static inline tl_u32 tl_cd_note(tl_u32 w, tl_u32 spent)
{
    tl_u32 mx = w >> 16, n = w & 0xFFFFu;
    if (spent > mx) mx = spent > 0xFFFFu ? 0xFFFFu : spent;
    if (n < 0xFFFFu) n++;
    return (mx << 16) | n;
}

/* Lockstep check word (val12, docs/3dd-d28-audit.md Sec 3.1, D28 last
 * clause). val11: RNG ^ VBLcnt * 0x9E3779B1 once the counter is
 * lockstep-owned (before that: the RNG alone). val12 XORs in the fade
 * counters (layer 0 << 16, layer 1 << 0), the exit-request timer (<< 8) and
 * the pause flag (<< 24), as (fade0 ^ pause << 8) << 16 ^ (fade1 ^ exit << 8).
 * Each is 0 outside a fade / exit / pause, so there
 * the word is val11's and the RCA Sec 1.3 photo arithmetic still holds. They
 * are lockstep once the R1 fade hooks step a fade once per frame request, so
 * a residual of this class halts on the step it starts. */
static inline tl_u32 tl_check_word(tl_u32 rng, tl_u32 owned, tl_u32 vblcnt, tl_u32 fade0,
                                   tl_u32 fade1, tl_u32 pause, tl_u32 exitreq)
{
    if (!owned)
        return rng;
    return rng ^ vblcnt * 0x9E3779B1u ^ (fade0 ^ pause << 8) << 16 ^ (fade1 ^ exitreq << 8);
}

#endif
