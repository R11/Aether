/* host_test.c -- the hook's pure logic (ls_wire.h, tdd3_logic.h over val12's tdd_logic.h) on the host, driven by
 * test_hook.py: one command per line on stdin, one answer line per command on stdout. */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "tdd3_logic.h"

static struct ls S;
static struct tl_state T;

static unsigned hexbyte(const char *p)
{
    unsigned v;
    sscanf(p, "%2x", &v);
    return v;
}

static void read_row(const char *line, int skip, unsigned *a, ls_u16 *row)
{
    unsigned v[8] = {0};
    int i;
    const char *fmt[] = {"%*s %x %x %x %x %x", "%*s %x %x %x %x %x %x"};
    if (skip)
        sscanf(line, fmt[1], &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]);
    else
        sscanf(line, fmt[0], &v[0], &v[1], &v[2], &v[3], &v[4]);
    for (i = 0; i < 1 + skip; i++)
        a[i] = v[i];
    for (i = 0; i < 4; i++)
        row[i] = (ls_u16)v[1 + skip + i];
}

int main(void)
{
    char line[4096], cmd[32];
    unsigned a[8];
    unsigned i, n;

    while (fgets(line, sizeof line, stdin)) {
        if (sscanf(line, "%31s", cmd) != 1)
            continue;
        if (!strcmp(cmd, "init")) {
            sscanf(line, "%*s %u", &a[0]);
            ls_init(&S, a[0]);
            puts("ok");
        } else if (!strcmp(cmd, "rx")) {
            const char *p = strchr(line, ' ');
            for (p = p ? p + 1 : line; p[0] && p[1] && p[0] != '\n'; p += 2)
                ls_rx_byte(&S, (ls_u8)hexbyte(p));
            puts("ok");
        } else if (!strcmp(cmd, "setrun")) {
            sscanf(line, "%*s %u", &a[0]);
            S.run = a[0];
            puts("ok");
        } else if (!strcmp(cmd, "state")) {
            printf("rx_next %u run %u v2 %u v3 %u every %u rx_bad %u reset %u\n", S.rx_next, S.run, S.v2, S.v3,
                   S.every, S.rx_bad, S.reset);
        } else if (!strcmp(cmd, "row")) {
            sscanf(line, "%*s %u", &a[0]);
            for (i = 0; i < LS_NP; i++)
                printf("%04x%c", S.q[a[0] % LS_QN][i], i + 1 < LS_NP ? ' ' : '\n');
        } else if (!strcmp(cmd, "pkt")) {
            ls_u8 out[8];
            sscanf(line, "%*s %u %x %x %x", &a[0], &a[1], &a[2], &a[3]);
            S.lo = (ls_u8)a[3];
            n = ls_packet(&S, a[0], (ls_u16)a[1], (ls_u8)a[2], out);
            for (i = 0; i < n; i++)
                printf("%02x", out[i]);
            putchar('\n');
        } else if (!strcmp(cmd, "due")) {
            sscanf(line, "%*s %x %u %u", &a[0], &a[1], &a[2]);
            S.upk = (ls_u8)a[1];
            S.waited = (ls_u8)a[2];
            printf("%u\n", ls_due(&S, (ls_u16)a[0]));
        } else if (!strcmp(cmd, "seats")) {
            sscanf(line, "%*s %x", &a[0]);
            printf("%u\n", t3_seats(a[0]));
        } else if (!strcmp(cmd, "towire")) {
            sscanf(line, "%*s %x", &a[0]);
            printf("%04x\n", t3_to_wire(a[0]));
        } else if (!strcmp(cmd, "fromwire")) {
            sscanf(line, "%*s %x", &a[0]);
            printf("%04x\n", t3_from_wire(a[0]));
        } else if (!strcmp(cmd, "roundtrip")) {   /* every 13-bit game word there and back; distinct wire words */
            static unsigned char seen[65536];
            unsigned bad = 0, dup = 0, w;
            memset(seen, 0, sizeof seen);
            for (i = 0; i < 0x2000; i++) {
                w = t3_to_wire(i);
                bad += t3_from_wire(w) != i;
                dup += seen[w]++ != 0;
                bad += w == LS_BARRIER || w == LS_ABSENT;
            }
            printf("bad %u dup %u\n", bad, dup);
        } else if (!strcmp(cmd, "local")) {
            tl_u32 pres[2], btn[2];
            sscanf(line, "%*s %u %x %u %x", &a[0], &a[1], &a[2], &a[3]);
            pres[0] = a[0]; btn[0] = a[1]; pres[1] = a[2]; btn[1] = a[3];
            printf("%04x\n", t3_local(pres, btn));
        } else if (!strcmp(cmd, "present")) {
            ls_u16 row[4];
            sscanf(line, "%*s %u %u %x %x %x %x %x", &a[0], &a[1], &a[2], &a[3], &a[4], &a[5], &a[6]);
            for (i = 0; i < 4; i++)
                row[i] = (ls_u16)a[2 + i];
            printf("%x\n", t3_present(a[0], a[1], row, a[6]));
        } else if (!strcmp(cmd, "buttons")) {
            ls_u16 row[4];
            read_row(line, 0, a, row);
            for (i = 0; i < 3; i++)
                printf("%04x%c", t3_buttons(row, a[0], i), i < 2 ? ' ' : '\n');
        } else if (!strcmp(cmd, "field")) {     /* field <this parse's pad, game format>: leave after it */
            sscanf(line, "%*s %x", &a[0]);
            t3_field(&S, a[0]);
            printf("%u\n", S.leave);
        } else if (!strcmp(cmd, "clk")) {      /* clk <ticks> <frc>[m] ...: polls (m: masked); total fields counted */
            struct t3_clk C;
            const char *p = strchr(line, ' ');
            unsigned ticks, frc, k = 0;
            int used;
            memset(&C, 0, sizeof C);
            sscanf(p, " %u%n", &ticks, &used);
            p += used;
            while (sscanf(p, " %x%n", &frc, &used) == 1) {
                p += used;
                if (*p == 'r') {            /* r: a load begins (the clock restarts) */
                    t3_clk_restart(&C);
                    p++;
                }
                k += t3_masked_fields(&C, frc, *p == 'm', ticks);
                if (*p == 'm')
                    p++;
            }
            printf("%u\n", k);
        } else if (!strcmp(cmd, "uppad")) {    /* uppad <acc> <local> <fields since the last step> */
            sscanf(line, "%*s %x %x %u", &a[0], &a[1], &a[2]);
            printf("%04x\n", t3_up_pad(a[0], a[1], a[2]));
        } else if (!strcmp(cmd, "treset")) {
            tl_reset(&T);
            puts("ok");
        } else if (!strcmp(cmd, "apply")) {     /* apply <present> <row x4>: the game's pad block after this step */
            ls_u16 row[4];
            unsigned chg;
            read_row(line, 0, a, row);
            chg = t3_apply(&T, row, a[0]);
            printf("chg %u count %u any %u held %04x %04x %04x edge %04x %04x %04x src %02x %02x %02x\n", chg,
                   T.x.count, T.x.any, T.x.held[0], T.x.held[1], T.x.held[2], T.x.edge[0], T.x.edge[1], T.x.edge[2],
                   T.x.src[0], T.x.src[1], T.x.src[2]);
        } else {
            printf("? %s\n", cmd);
        }
        fflush(stdout);
    }
    return 0;
}
