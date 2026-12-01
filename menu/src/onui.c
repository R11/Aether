/* menu/src/onui.c -- see onui.h. BSD-3-Clause. */
#include "onui.h"
#include <string.h>

void om_onui_init(om_onui *u, const char *name)
{
    uint8_t i = 0;
    memset(u, 0, sizeof *u);
    om_sess_init(&u->sess);
    while (name[i] && i < OM_NAME_MAX) { u->me[i] = name[i]; i++; }
    u->me[i] = 0;
    u->sc = OM_SC_LIBRARY;
}

void om_onui_press(om_onui *u, uint16_t pk) { (void)u; (void)pk; }
void om_onui_event(om_onui *u, const om_lev *e) { (void)u; (void)e; }
int om_onui_launch(om_onui *u, uint8_t kind) { (void)u; (void)kind; return 1; }
