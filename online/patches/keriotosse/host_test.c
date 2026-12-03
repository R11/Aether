/* host_test.c -- the hook's pure logic (ls_wire.h, ker4_logic.h) on the host, driven by test_hook.py: one command per
 * line on stdin, one answer line per command on stdout. The fixtures come from the helper's own encoders. */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "ker4_logic.h"

static struct ls S;

static unsigned hexbyte(const char *p)
{
    unsigned v;
    sscanf(p, "%2x", &v);
    return v;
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
        } else if (!strcmp(cmd, "take")) {
            sscanf(line, "%*s %x", &a[0]);
            ls_take(&S, (ls_u16)a[0]);
            printf("%04x\n", S.up_pad);
        } else if (!strcmp(cmd, "seats")) {
            sscanf(line, "%*s %x", &a[0]);
            printf("%u\n", k4_seats(a[0]));
        } else if (!strcmp(cmd, "local")) {
            ls_u8 ids[30];
            ls_u16 data[30];
            const char *p = line + 6;
            int k, used;
            for (n = 0; n < 30 && sscanf(p, "%x %x%n", &a[0], &a[1], &used) == 2; n++, p += used) {
                ids[n] = (ls_u8)a[0];
                data[n] = (ls_u16)a[1];
            }
            k = k4_local(ids, data, n);
            printf("%04x\n", k);
        } else if (!strcmp(cmd, "present")) {
            ls_u16 row[4];
            sscanf(line, "%*s %u %u %x %x %x %x %x", &a[0], &a[1], &a[2], &a[3], &a[4], &a[5], &a[6]);
            for (i = 0; i < 4; i++)
                row[i] = (ls_u16)a[2 + i];
            printf("%x\n", k4_present(a[0], a[1], row, a[6]));
        } else if (!strcmp(cmd, "buttons")) {
            ls_u16 row[4];
            sscanf(line, "%*s %x %x %x %x %x", &a[0], &a[1], &a[2], &a[3], &a[4]);
            for (i = 0; i < 4; i++)
                row[i] = (ls_u16)a[1 + i];
            for (i = 0; i < 4; i++)
                printf("%04x%c", k4_buttons(row, a[0], i), i < 3 ? ' ' : '\n');
        } else if (!strcmp(cmd, "step")) {      /* step <acc> <this field's pad>: the step's pad, and leave */
            sscanf(line, "%*s %x %x", &a[0], &a[1]);
            n = k4_step_pad(&S, a[0], a[1]);
            printf("%04x %u\n", n, S.leave);
        } else if (!strcmp(cmd, "field")) {     /* field <acc> <this field's pad>: the new acc, and leave */
            sscanf(line, "%*s %x %x", &a[0], &a[1]);
            n = k4_field(&S, a[0], a[1]);
            printf("%04x %u\n", n, S.leave);
        } else {
            printf("? %s\n", cmd);
        }
        fflush(stdout);
    }
    return 0;
}
