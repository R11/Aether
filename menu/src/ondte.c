/* menu/src/ondte.c -- see ondte.h. BSD-3-Clause. */
#include <string.h>
#include "ondte.h"

static const char *const k_fast[] = { "SEGA NetLink Adapter MP1.00" };

uint8_t om_dte_other(uint8_t div) { return div == OM_DTE_FAST ? OM_DTE_SLOW : OM_DTE_FAST; }

int om_dte_is_netlink(const char *ati)
{
    uint32_t i, n;
    while (*ati == ' ') ati++;
    for (n = (uint32_t)strlen(ati); n && ati[n - 1u] == ' '; n--) {}
    for (i = 0; i < sizeof k_fast / sizeof k_fast[0]; i++)
        if (n && strlen(k_fast[i]) == n && !memcmp(k_fast[i], ati, n)) return 1;
    return 0;
}

uint8_t om_dte_decide(uint8_t modem, const char *ati, char *src)
{
    if (modem == OM_DTE_FAST || modem == OM_DTE_SLOW) { *src = 'M'; return modem; }
    if (om_dte_is_netlink(ati)) { *src = 'A'; return OM_DTE_FAST; }
    *src = 'D';
    return OM_DTE_SLOW;
}

void om_dte_ati_keep(char *dst, const char *line)
{
    uint32_t n = 0;
    while (*line == ' ') line++;
    for (; *line && n < OM_ATI_MAX; line++)
        dst[n++] = *line == '+' || *line == '}' || *line < 0x20 || *line > 0x7E ? '?' : *line;
    while (n && dst[n - 1u] == ' ') n--;
    dst[n] = 0;
}

static char *put_u(char *o, unsigned v)
{
    char b[6];
    int n = 0;
    do b[n++] = (char)('0' + v % 10u); while ((v /= 10u) && n < 5);
    while (n) *o++ = b[--n];
    return o;
}

static int end(char *out, char *o)
{
    static const char hx[] = "0123456789ABCDEF";
    unsigned sum = 0;
    const char *q;
    for (q = out; q < o; q++) sum += (uint8_t)*q;
    *o++ = ' '; *o++ = hx[(sum >> 4) & 15u]; *o++ = hx[sum & 15u];
    *o++ = '\r'; *o++ = '\n';
    return (int)(o - out);
}

int om_dte_line(char *out, uint8_t div, char src, uint8_t tries, uint16_t pre)
{
    char *o = out;
    memcpy(o, "SBDTE ", 6); o += 6;
    o = put_u(o, div);
    *o++ = ' '; *o++ = src; *o++ = ' ';
    o = put_u(o, tries);
    *o++ = ' ';
    o = put_u(o, pre);
    return end(out, o);
}

int om_dte_ati_line(char *out, const char *ati)
{
    uint32_t n = (uint32_t)strlen(ati);
    memcpy(out, "SBATI ", 6);
    memcpy(out + 6, ati, n);
    return end(out, out + 6 + n);
}
