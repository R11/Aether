/*
 * ker_logic.h -- the Keriotosse port's pure logic: no target addresses, no
 * glue headers, no libc. port.c builds the SH-2 port from it, and
 * host_test/ker_logic_test.c compiles the SAME functions natively so that
 * tests/test_port_keriotosse.py can check their behaviour (review fix 2).
 *
 * Types: `unsigned int` is 32 bits on SH-2 GCC and on the x86-64 host.
 */
#ifndef KER_LOGIC_H
#define KER_LOGIC_H

typedef unsigned int   kl_u32;
typedef unsigned short kl_u16;
typedef unsigned char  kl_u8;

/* runtime patch table entry (ker_patches.h) */
struct ker_patch {
    kl_u32 addr;
    kl_u32 orig;
    kl_u32 val;
    kl_u32 width;              /* 2 or 4 */
};

/* SGL PerDigital (SL_DEF.H l.1404-1411): 24 B */
struct ker_perdig {
    kl_u8  id, ext;
    kl_u16 data, push, pull;   /* active-low */
    kl_u32 dummy2[4];
};


typedef kl_u32 (*ker_rd_fn)(kl_u32 addr, kl_u32 width);
typedef void   (*ker_wr_fn)(kl_u32 addr, kl_u32 width, kl_u32 val);

/* Verify the whole table, then write every entry. Returns 0 when written,
 * else the address of the first entry whose current value is neither
 * `orig` nor `val`; in that case NOTHING is written. The write is
 * unconditional (review fix 4): an entry that reads as already patched is
 * written again, so a stale cached read cannot skip it. */
static inline kl_u32 ker_apply_core(const struct ker_patch *t, kl_u32 n,
                                    ker_rd_fn rd, ker_wr_fn wr)
{
    kl_u32 i, cur;
    for (i = 0; i < n; i++) {
        cur = rd(t[i].addr, t[i].width);
        if (cur != t[i].orig && cur != t[i].val)
            return t[i].addr;
    }
    for (i = 0; i < n; i++)
        wr(t[i].addr, t[i].width, t[i].val);
    return 0;
}

/* One exchanged player's buttons (active-high PER_DGT bits) -> the SGL
 * record: data = held, push = newly pressed, pull = newly released, all
 * active-low. An absent pad arrives as 0 buttons (glue: present ? b : 0),
 * i.e. all released. No button combination has any other effect (user
 * directive: no A+B+C+Start disconnect online). */
static inline void ker_pad_encode(struct ker_perdig *r, kl_u16 *prev, kl_u32 buttons)
{
    kl_u32 now = buttons & 0xFFFFu, was = *prev;
    r->data = (kl_u16)~now;
    r->push = (kl_u16)~(now & ~was);
    r->pull = (kl_u16)~(was & ~now);
    *prev = (kl_u16)now;
}

/* Online module-index remap (H11): LOGO 0 / CHEK 1 / DEMO 2 / RECD 9 /
 * STFF 10 -> 3 (LOGO's own successor); everything else unchanged. */
static inline kl_u32 ker_remap(kl_u32 idx)
{
    if (idx <= 2 || idx == 9 || idx == 10)
        return 3;
    return idx;
}

/* Which online table a module index uses: 1 MENU (3..7), 2 STORY (8),
 * 10+n GAME(n+1) (11..19), 0 none (online = halt). */
static inline kl_u32 ker_online_kind(kl_u32 idx)
{
    if (idx >= 3 && idx <= 7)
        return 1;
    if (idx == 8)
        return 2;
    if (idx >= 11 && idx <= 19)
        return 10 + (idx - 11);
    return 0;
}

/* ---- the boot intro movie (K1, user hardware test of ker_val3) ----
 * LOGO.BIN (index 0) streams MOVI.AVI; its skip test 0x0601E84C reads the RAW
 * SGL record 0 (Start), and both the skip and the natural end leave through
 * the same cleanup to LOGO's only index store, `*0x06018C01 = 3`
 * (0x0601D0B8). LOGO's entry also does `*0x06018C00 &= 0xE7` (0x0601D00C).
 * Online the movie is never played: at LOGO's dispatch (after CHEK, which
 * stays pre-session and native) the session starts, and on both consoles the
 * port performs exactly those two writes instead of calling LOGO, so the
 * kernel loop loads the title (index 3) through the load barrier. */
#define KER_IDX_LOGO      0u
#define KER_LOGO_NATIVE   3u      /* LOGO 0x0601D0BA mov #3 (the title) */
#define KER_LOGO_FLAGMASK 0xE7u   /* LOGO 0x0601D00C and #0xE7 */

/* ---- online boot goes straight to the VS select (user decision A) ----
 * MENU index 6 is the game's own "back to the VS character select" entry:
 * GAME1-8's exit table maps result kind 4 (post-match "Character Select") to
 * 6; MENU's entry case 6/7 (0x0601D1BC) loads MENU.SCL and OTHER.SPR, sets
 * flag 0x08 and enters 0x0601EB40, which for index 6 calls the VS flow
 * 0x06020E08 -> the select 0x060202C4. Its only cold-boot gap is the kernel
 * list: list 6 loads MENU.BIN alone, MENU.SPR (LWRAM 0x00200000) only comes
 * with lists 3/4/5. So for the first entry only, the kernel's list pointer 6
 * (0x06016D10) is pointed at list 5 (MENU.SPR + MENU.BIN, both native files),
 * and restored at that dispatch, before MENU runs. */
#define KER_LOGO_NEXT     6u      /* online successor: the VS select */
#define KER_IDX_MAINMENU  5u      /* GAME exit kind 1 -> 5 (sign menu) */

static inline kl_u32 ker_is_game(kl_u32 idx)
{
    return idx >= 11 && idx <= 19;
}

/* ---- post-match "Main Menu" / pause "Quit" quits to XBAND (user decision B)
 * GAME1-8 map exit kind 1 to index 5 (table 0x0603E4F0 & co: 0,5,0,7,6,8,10,0);
 * kind 1 is written by the post-match menu's 4th entry (GAME1 0x06024AA4,
 * cursor 3 = Main Menu) and the pause menu's quit (0x06026176); both read the
 * EXCHANGED pad of the player they belong to. GAME9 writes 5 itself
 * (0x0601D172). Online, a GAME module that returns with next index 5 means
 * "Main Menu": both consoles then take the glue's quit at the same main-loop
 * top. Every other exit (rematch inside GAME, 6 character select, 7 arena
 * select, 0/3 title, 8 STORY, 10 credits) stays native. */
static inline kl_u32 ker_quit_on(kl_u32 prev_idx, kl_u32 next_idx)
{
    return ker_is_game(prev_idx) && next_idx == KER_IDX_MAINMENU;
}

static inline kl_u8 ker_logo_flags(kl_u8 flags)
{
    return (kl_u8)(flags & KER_LOGO_FLAGMASK);
}

struct ker_dispatch_ops {
    kl_u32 *session_tried;
    void   (*session_start)(void);
    kl_u32 (*active)(void);
    void   (*apply_menu_always)(void);
    void   (*apply_online)(kl_u32 idx);   /* halts when kind == 0 */
    void   (*vbl_reinstall)(void);
    void   (*call_module)(void);
    void   (*logo_exit)(void);            /* LOGO's own exit writes, no movie */
};

/* Dispatch order: session start (first LOGO or MENU dispatch) -> AR unlock
 * (MENU, always) -> online: LOGO's exit instead of LOGO, else the online
 * table + VBL re-install -> the module. Offline nothing else changes. */
static inline void ker_dispatch_core(kl_u32 idx, const struct ker_dispatch_ops *o)
{
    kl_u32 menu = ker_online_kind(idx) == 1;
    if (!*o->session_tried && (menu || idx == KER_IDX_LOGO)) {
        *o->session_tried = 1;
        o->session_start();
    }
    if (menu)
        o->apply_menu_always();
    if (o->active()) {
        if (idx == KER_IDX_LOGO) {
            o->logo_exit();
            return;
        }
        o->apply_online(idx);
        o->vbl_reinstall();
    }
    o->call_module();
}

/* ---- the save record: DIAL's on both consoles (coordinator audit) ----
 * MENU's entry 0x06021778 loads THIS console's backup-RAM record (or the
 * defaults) into 0x06018BA0..0x06018BA9; every game reader of those bytes
 * runs after it (NOTES.md "Backup RAM audit"). Online the port copies the 10
 * bytes out, lets `sync` replace them with DIAL's (xb_port_sync, DIAL
 * authoritative), and writes them back on both consoles. */
typedef void (*ker_sync_fn)(kl_u8 *buf, kl_u32 len);

static inline void ker_record_sync_core(volatile kl_u8 *rec, kl_u8 *buf, kl_u32 len,
                                        ker_sync_fn sync)
{
    kl_u32 i;
    for (i = 0; i < len; i++)
        buf[i] = rec[i];
    sync(buf, len);              /* KER_REC_SYNC */
    for (i = 0; i < len; i++)
        rec[i] = buf[i];
}

/* ---- CD-DA end as a lockstep countdown (fix round 2, controller N2) ----
 * Natively three screens advance when the CD reports PAUSE (CDC_ST_PAUSE =
 * 1, SEGA_CDC.H l.129) after their track: GAME1-8 post-round 0x0601D7C4,
 * MENU title loop 0x06021668, MENU 0x06020A88 (4 tracks). That event is
 * per-console CD timing. Online the port replaces it: each play request
 * (kernel 0x0600A8E0, a CdcPly per SEGA_CDC.H l.290-306) arms a countdown
 * of the track's length from the disc TOC (VBLs, ker_cdda.h), every
 * lockstep frame subtracts the frame's VBL count (SGL GBR+0x12), and the
 * status query reports PAUSE exactly when it reaches 0. Both consoles arm
 * and count at the same lockstep steps, so they see PAUSE at the same step. */
#define KER_CDC_ST_PAUSE 1u
#define KER_CDC_ST_PLAY  3u   /* SEGA_CDC.H l.131 */
#define KER_PTYPE_TNO    2u   /* CDC_PTYPE_TNO, SEGA_CDC.H l.151 */

struct ker_cdda {
    kl_u32 armed;             /* 1 = a finite play is running */
    kl_u32 left;              /* VBLs until PAUSE */
};

static inline kl_u32 ker_be32(const kl_u8 *p)
{
    return ((kl_u32)p[0] << 24) | ((kl_u32)p[1] << 16) | ((kl_u32)p[2] << 8) | p[3];
}

/* ply: CdcPly bytes (start.ptype @0, start.tno @4, end.ptype @8, end.tno @12,
 * pmode @16). tbl[n] = VBLs of track n (0 = not audio). Repeat count =
 * pmode & 0x7F (CDC_PM_REP mask, SEGA_CDC.H l.63-64); >= 15 is treated as
 * endless (the CD block's 0xF = infinite repeat, unverified). A play that is
 * not track/index-addressed, or names a non-audio track, never ends. */
static inline void ker_cdda_play(struct ker_cdda *c, const kl_u8 *ply,
                                 const kl_u16 *tbl, kl_u32 ntracks)
{
    kl_u32 s = ply[4], e = ply[12], rep = ply[16] & 0x7Fu, t, one = 0, total = 0, i;
    c->armed = 0;
    c->left = 0;
    if (ker_be32(ply) != KER_PTYPE_TNO || ker_be32(ply + 8) != KER_PTYPE_TNO)
        return;
    if (rep >= 15u || s == 0 || e < s || e >= ntracks)
        return;
    for (t = s; t <= e; t++) {
        if (tbl[t] == 0)
            return;
        one += tbl[t];
    }
    for (i = 0; i <= rep; i++)
        total += one;
    c->armed = 1;
    c->left = total;
}

static inline void ker_cdda_frame(struct ker_cdda *c, kl_u32 vbl_per_frame)
{
    if (vbl_per_frame == 0)
        vbl_per_frame = 1;
    if (c->armed && c->left)
        c->left = c->left > vbl_per_frame ? c->left - vbl_per_frame : 0;
}

static inline kl_u32 ker_cdda_state(const struct ker_cdda *c)
{
    return (c->armed && c->left == 0) ? KER_CDC_ST_PAUSE : KER_CDC_ST_PLAY;
}

/* ---- VS character select timer (user hardware report, ker_val5) ----
 * MENU 0x060202C4 (the VS select; called only from the VS flow 0x06020E5A).
 * Its locals live at its frame pointer r14: st[0..3] (+0..+12, per player;
 * 3 = not joined, Start -> 4 -> 5 = choosing, A/C -> 6 = load model -> 7 =
 * picked, A/C -> 8 done, B backs off), +16 the mask of hovered/picked
 * characters, +20 the count of players in 5/6, +28 the timer (frames, one
 * per loop iteration = one hooked slSynch = one lockstep step; shown as
 * timer/30 s), +32 the number of characters (6 + 3 x unlock: 21 with AR 5).
 * Native expiry (measured, see NOTES.md): the timer counts only once a
 * player has joined and a character is hovered; at 0 the only thing that
 * happens is CPU fill of slots still at 3, and only while +20 == 0. A
 * joined player still at 5 is never auto-picked, input stays live and a
 * late Start still joins: the select waits until every slot is > 6. */
#define KSL_TAKEN   4
#define KSL_CHOOSE  5
#define KSL_TIMER   7
#define KSL_NCHARS  8
#define KER_SEL_TIMER 1800u       /* 60 s x 30 select frames/s (MENU runs 2 VBL/frame) */

typedef kl_u32 (*ker_rand_fn)(void);           /* slRandom 0x06012270 (lockstep RNG) */
typedef kl_u32 (*ker_shl_fn)(kl_u32 v, kl_u32 n);  /* kernel 0x0600BB88: v << n */

/* Called once per select frame, before its slSynch. Returns 1 from the
 * frame the timer is 0 on (the port then sends no pad input to the select,
 * so a late Start cannot join and nothing can change). Every joined player
 * not yet picked (state 4/5) gets a random free character from the
 * lockstep RNG and goes to 6, the native "picked: load the model" state;
 * slots still at 3 are CPU-filled by the game itself on the next frame
 * (MENU 0x06020470, patched not to wait for +20). */
static inline kl_u32 ker_sel_expire(kl_u32 *loc, volatile kl_u8 *chars,
                                    ker_rand_fn rnd, ker_shl_fn shl)
{
    kl_u32 p, n, tries, c, taken;
    if (loc[KSL_TIMER] != 0)
        return 0;
    n = loc[KSL_NCHARS];
    if (n == 0 || n > 31)
        return 1;
    for (p = 0; p < 4; p++) {
        if (loc[p] != 4 && loc[p] != 5)
            continue;
        taken = loc[KSL_TAKEN] & ~shl(1, chars[p]);   /* release its own hover */
        c = 0;
        for (tries = 0; tries < 64; tries++) {
            c = ((rnd() & 0xFFFFu) * n) >> 16;        /* 0..n-1, no divide */
            if (!(taken & shl(1, c)))
                break;
        }
        if (taken & shl(1, c))                        /* bounded: first free */
            for (c = 0; c < n && (taken & shl(1, c)); c++)
                ;
        chars[p] = (kl_u8)c;
        loc[KSL_TAKEN] = taken | shl(1, c);
        if (loc[p] == 4)
            loc[KSL_CHOOSE] += 1;                     /* case 6 decrements it */
        loc[p] = 6;
    }
    return 1;
}

#endif
