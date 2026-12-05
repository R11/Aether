/* menu/views/ovdraw.h -- draws the overlays (om_overlay: Settings, Filter, a game's Launch Options) as one centered
 * panel (layout.h OVERLAY) over the dimmed menu. BSD-3-Clause. */
#ifndef OM_OVDRAW_H
#define OM_OVDRAW_H
#include "overlay.h"
#include "uitext.h"
#include "uiview.h"
void om_ovdraw_style(const om_style *s);
void om_ovdraw_alloc(void (*alloc)(om_ut *t, int cap, int h));
void om_ovdraw_prewarm(void);                  /* rasterise the fixed strings once (review-13a round 2 b) */
/* the overlays' hint lines name the mapped buttons: rasterized at boot (prewarm, default map), after
 * SETTINGS.INI is read, and whenever the map changes (OM_OV_PAD) -- never per frame */
void om_ovdraw_hints(const om_remap *m);
/* what the per-game panel shows; folders.c owns the data */
typedef struct {
    const om_pergame *g;                       /* the panel's game (edited in place by om_overlay_key_game) */
    const char *loader;                        /* its Loader value (loader.h om_loader_panel) */
    const char *disc;                          /* its Disc value (2026-11-27: "Disc 1/2"; the row only with o->dn) */
    const char *pad_note;                      /* GAMES.DB's compat note (gamesdb.h om_gdb_compat), or
                                                 * NULL -- the panel's static OM_OGR_PAD row then falls back to
                                                 * "Default" (k_pg3[0], already in the UI pool: no new rodata) */
    uint8_t igr_def;                           /* om_igr_want's result for a Default In Game Reset (1 = on) */
    uint8_t ch_notice;                         /* 0.2: cheatpak.h OM_CPN_* (the JHL room; user wording 2026-11-30) */
    uint8_t ch_ok, ch_on, ch_n;                /* 2026-11-25: the game's CHEATS.PAK record, counted (cheats.h
                                                 * om_cheats_count): ch_ok 1 = read (ch_n 0: no cheats), 0 = unknown */
    uint8_t aonline;                           /* 2026-12-02 (user rule): an Aether Online Games disc (browse.h
                                                 * om_browse_room_only): row 0 reads "Aether Online" (its OM_OV_LAUNCH
                                                 * goes online, folders.c), there is no "Launch"; R11's link test
                                                 * disc (SB-LINK, a tool) keeps its "Launch" */
} om_ovgame;
/* The game's name after "Launch Options", rasterized once when the panel opens: with marquee, whole (a marquee when
 * wider than the room left of the panel's edge), else cut with a fade there */
void om_ovdraw_game_title(const char *title, int marquee);
extern const char om_ov_igr_note[];            /* 0.2: "In-game reset is off while cheats are on" (user wording) */
/* kind: what to draw (the overlay may be sliding out after it closed); dx: the slide's x offset (0 = in place); vis:
 * 0..256, its fade (text LUTs); marquee: 2 (Animations Full) every value wider than its box scrolls, 1 (Reduced) only
 * the selected row's and the game's name, 0 none (they fade-clip); pg: the game panel data (may be NULL for the other
 * overlays). */
void om_ovdraw(const om_overlay *o, uint8_t kind, const om_settings *s, const char *theme_name, const char *genre_name,
               const om_ovgame *pg, int dx, uint16_t vis, uint32_t frame, uint32_t fps_x100, int marquee);
#endif
