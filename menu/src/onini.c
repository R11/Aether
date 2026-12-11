/* menu/src/onini.c -- see onini.h. BSD-3-Clause. */
#include <string.h>
#include "onini.h"
#include "sd.h"

void om_onini_defaults(om_onini *i)
{
    memset(i, 0, sizeof *i);
    i->pop_all = 1;
}

static int key(const char *t, uint32_t n, const char *k, char *v)
{
    uint32_t m = (uint32_t)strlen(k);
    if (n < m + 2u || memcmp(t, k, m) || t[m] != '=') return 0;
    if (n > m + 2u && t[m + 2] != '\n' && t[m + 2] != '\r') return 0;
    *v = t[m + 1];
    return 1;
}

void om_onini_parse(om_onini *i, const char *t, uint32_t n)
{
    uint32_t at = 0;
    char v;
    while (at < n) {
        const char *l = t + at;
        uint32_t len = 0;
        while (at + len < n && l[len] != '\n') len++;
        if (key(l, len, "at_start", &v) && (v == '0' || v == '1')) i->at_start = (uint8_t)(v - '0');
        else if (key(l, len, "pop_all", &v) && (v == '0' || v == '1')) i->pop_all = (uint8_t)(v - '0');
        else if (key(l, len, "ret", &v) && (v == '0' || v == '1')) i->ret = (uint8_t)(v - '0');
        else if (key(l, len, "dte", &v) && (v == '4' || v == '8')) i->dte = (uint8_t)(v - '0');
        else if (key(l, len, "modem", &v) && (v == '0' || v == '4' || v == '8')) i->modem = (uint8_t)(v - '0');
        at += len + 1u;
    }
}

static char *put(char *o, const char *k, uint8_t v)
{
    while (*k) *o++ = *k++;
    *o++ = '=';
    *o++ = (char)('0' + v);
    *o++ = '\n';
    return o;
}

uint32_t om_onini_compose(const om_onini *i, char *out)
{
    char *o = out;
    o = put(o, "at_start", i->at_start);
    o = put(o, "pop_all", i->pop_all);
    o = put(o, "ret", i->ret);
    if (i->dte) o = put(o, "dte", i->dte);
    o = put(o, "modem", i->modem);
    return (uint32_t)(o - out);
}

int om_onini_load(om_onini *i)
{
    uint32_t w[OM_ONINI_MAX / 4u], n;
    om_onini_defaults(i);
    if (om_sd_read_all(OM_ONINI_PATH, w, sizeof w, &n)) return -1;
    om_onini_parse(i, (const char *)w, n);
    return 0;
}

int om_onini_save(const om_onini *i)
{
    uint32_t w[OM_ONINI_MAX / 4u];
    return om_sd_replace(OM_ONINI_PATH, w, om_onini_compose(i, (char *)w)) ? -1 : 0;
}
