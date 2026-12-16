/* menu/src/onsess.c -- see onsess.h. BSD-3-Clause. */
#include "onsess.h"

void om_sess_init(om_sess *s) { s->st = OM_SS_OFF; s->tries = 0; s->in_room = 0; }

void om_sess_connect(om_sess *s)
{
    if (s->st == OM_SS_OFF) { s->st = OM_SS_CONNECTING; s->tries = 0; }
}

void om_sess_connected(om_sess *s)
{
    if (s->st == OM_SS_CONNECTING || s->st == OM_SS_RECONNECTING) { s->st = OM_SS_ONLINE; s->tries = 0; }
}

void om_sess_disconnect(om_sess *s) { s->st = OM_SS_OFF; s->tries = 0; s->in_room = 0; }

void om_sess_failed(om_sess *s)
{
    if (s->st == OM_SS_CONNECTING) { om_sess_disconnect(s); return; }
    if (s->st != OM_SS_RECONNECTING) return;
    if (s->tries >= OM_RECONNECT_TRIES) om_sess_disconnect(s);
    else s->tries++;
}

void om_sess_link_lost(om_sess *s)
{
    if (s->st == OM_SS_ONLINE) { s->st = OM_SS_RECONNECTING; s->tries = 1; }
}

int om_sess_needs_disconnect(const om_sess *s, uint8_t kind)
{
    return s->st != OM_SS_OFF && kind != OM_LK_ROOM;
}

int om_name_valid(const char *name)
{
    int i;
    for (i = 0; name[i]; i++) {
        char c = name[i];
        if (i >= 12 || !((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_')) return 0;
    }
    return i > 0;
}

int om_sess_can_rename(const om_sess *s) { return !s->in_room; }
