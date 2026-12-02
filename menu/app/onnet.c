/* menu/app/onnet.c -- ONLINE.BIN's entry (onabi.h; online.ld puts .onhdr first): the call table the menu's hook
 * (online.c) uses. Built only into the overlay (tools/sbuild.py ONLINE_APP), never into the menu. Stubs for now: the
 * link glue to R11's client (online/sbc.c, nlc.c over saturn-io) and the screens (menu/src/on*.c) fill them.
 * BSD-3-Clause. */
#include <stdbool.h>
#include <stdint.h>
#include "onabi.h"
#include "nlc.h"

extern char __on_img_len[], __on_bss_start[], __on_bss_end[];
static int n_init(void);
static void n_tick(uint32_t frame);
static uint32_t n_press(uint16_t press, uint16_t rep);
static void n_draw(uint16_t vis, uint32_t frame);
static void n_prelaunch(void);
static void n_shutdown(void);

__attribute__((section(".onhdr"), used)) const om_on_hdr om_on_header = {
    OM_ON_MAGIC, OM_ON_VERSION, (uint32_t)__on_img_len, (uint32_t)__on_bss_start, (uint32_t)__on_bss_end,
    n_init, n_tick, n_press, n_draw, n_prelaunch, n_shutdown };

/* the client's frame clock (nlc.h: switchboard's main.c owns it there) */
uint32_t g_frames, g_fps = 60;
void tick(void) { }
void tick_quiet(void) { }
bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }

static int n_init(void) { return 0; }
static void n_tick(uint32_t frame) { g_frames = frame; }
static uint32_t n_press(uint16_t press, uint16_t rep) { (void)press; (void)rep; return 0; }
static void n_draw(uint16_t vis, uint32_t frame) { (void)vis; (void)frame; }
static void n_prelaunch(void) { }
static void n_shutdown(void) { }
