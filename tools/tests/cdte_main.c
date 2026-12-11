/* cdte_main.c -- Aether's ONLINE.INI and SBDTE/SBATI lines (menu/src/onini.c, ondte.c) against the vendored
 * switchboard's own reader (online/switchboard/sbdte.c), for test_dial_divisor.py.
 *   ini AT POP RET DTE MODEM   ONLINE.INI composed by Aether, then read by sb_dte_read: "<div> <src>"
 *   dte DIV SRC TRIES PRE      Aether's SBDTE line, CR LF as "\r\n"
 *   ati TEXT                   Aether's SBATI line of the modem line TEXT ("-": none) */
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <saturn_io/uart.h>
#include "sbdte.h"
#include "satcmd.h"
#include "onini.h"
#include "ondte.h"

int om_sd_read_all(const char *path, void *dst, uint32_t cap, uint32_t *len) { (void)path; (void)dst; (void)cap; (void)len; return -1; }
int om_sd_replace(const char *path, const void *data, uint32_t len) { (void)path; (void)data; (void)len; return -1; }

static char f_file[128];
static uint32_t f_len;
int satc_api(void) { return 1; }
void satc_cd_mode(void) { }
int satc_str_call(uint8_t op, const char *s, uint16_t flags, uint32_t *out)
{
    (void)flags;
    if (op != 0xA0 || strcmp(s, OM_ONINI_PATH)) return -4;
    *out = 3;
    return 0;
}
int satc_call(uint8_t op, uint8_t fd, uint16_t flags, uint32_t len, uint32_t *out)
{
    (void)fd; (void)flags;
    if (op == 0xA3 && out) *out = f_len < len ? f_len : len;
    return 0;
}
int satc_buf_read(void *o, uint32_t len) { memcpy(o, f_file, len); return 0; }
uint8_t saturn_uart_reg_read(const saturn_uart16550_t *u, int reg) { (void)u; (void)reg; return 0; }
void saturn_uart_reg_write(const saturn_uart16550_t *u, int reg, uint8_t v) { (void)u; (void)reg; (void)v; }

static void show(const char *t, int n)
{
    int i;
    for (i = 0; i < n; i++)
        if (t[i] == '\r') fputs("\\r", stdout);
        else if (t[i] == '\n') fputs("\\n", stdout);
        else putchar(t[i]);
    putchar('\n');
}

int main(int argc, char **argv)
{
    char t[OM_DTE_LINE_MAX], a[OM_ATI_MAX + 1u];
    if (argc == 7 && !strcmp(argv[1], "ini")) {
        om_onini i;
        sb_dte_t d;
        om_onini_defaults(&i);
        i.at_start = (uint8_t)atoi(argv[2]); i.pop_all = (uint8_t)atoi(argv[3]); i.ret = (uint8_t)atoi(argv[4]);
        i.dte = (uint8_t)atoi(argv[5]); i.modem = (uint8_t)atoi(argv[6]);
        f_len = om_onini_compose(&i, f_file);
        sb_dte_read(&d);
        printf("%u %c\n", (unsigned)d.div, d.src);
    } else if (argc == 6 && !strcmp(argv[1], "dte")) {
        show(t, om_dte_line(t, (uint8_t)atoi(argv[2]), argv[3][0], (uint8_t)atoi(argv[4]), (uint16_t)atoi(argv[5])));
    } else if (argc == 3 && !strcmp(argv[1], "ati")) {
        om_dte_ati_keep(a, strcmp(argv[2], "-") ? argv[2] : "");
        show(t, om_dte_ati_line(t, a));
    } else
        return 2;
    return 0;
}
