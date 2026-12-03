/* host_test.c -- the library's pure logic (run.h over chan.h and ls12.h) on the host, two consoles in one process,
 * driven by test_hook.py: one command per line on stdin, one answer line per command on stdout. Hex is lower case. */
#include <stdio.h>
#include <string.h>
#include "run.h"

static struct ls L[2];
static struct ch C[2];

static void hexout(const ls_u8 *p, unsigned n)
{
    unsigned i;
    for (i = 0; i < n; i++)
        printf("%02x", p[i]);
}

static unsigned hexin(const char *p, ls_u8 *out, unsigned max)
{
    unsigned n = 0, v;
    while (p[0] && p[1] && p[0] != '\n' && p[0] != ' ' && n < max && sscanf(p, "%2x", &v) == 1) {
        out[n++] = (ls_u8)v;
        p += 2;
    }
    return n;
}

static const char *arg(const char *line, int k)
{
    while (k--) {
        line = strchr(line, ' ');
        if (!line)
            return "";
        line++;
    }
    return line;
}

int main(void)
{
    char line[8192], cmd[32];
    unsigned c, a, b;
    ls_u8 buf[256], m[LS_W], s[LS_W];

    setvbuf(stdout, NULL, _IOLBF, 0);
    while (fgets(line, sizeof line, stdin)) {
        if (sscanf(line, "%31s %u", cmd, &c) < 1)
            continue;
        c &= 1;
        if (!strcmp(cmd, "init")) {
            ls_init(&L[c], LS_NP);
            ch_init(&C[c]);
            puts("ok");
        } else if (!strcmp(cmd, "rx")) {
            unsigned n = hexin(arg(line, 2), buf, sizeof buf), i;
            for (i = 0; i < n; i++)
                ls_rx_byte(&L[c], buf[i]);
            printf("ok %u\n", ls_have(&L[c]));
        } else if (!strcmp(cmd, "state")) {
            printf("run %u rx_next %u v2 %u v3 %u every %u rx_bad %u reset %u seen %u masks %u seat %u leave %u\n",
                   L[c].run, L[c].rx_next, L[c].v2, L[c].v3, L[c].every, L[c].rx_bad, L[c].reset, L[c].seen,
                   L[c].masks, ls_seat(&L[c], 8), L[c].leave);
        } else if (!strcmp(cmd, "chan")) {
            const struct ch *h = &C[c];
            printf("count %u next_tx %u sent_hi %u acked %u exp %u base %u nak %u lat %u rewinds %u gaps %u dups %u "
                   "full %u\n", h->count, h->next_tx, h->sent_hi, h->acked, h->exp, h->base, h->nak, h->lat,
                   h->rewinds, h->gaps, h->dups, h->full);
        } else if (!strcmp(cmd, "setrun")) {
            sscanf(line, "%*s %*u %u", &a);
            L[c].run = a;
            puts("ok");
        } else if (!strcmp(cmd, "have")) {
            printf("%u\n", ls_have(&L[c]));
        } else if (!strcmp(cmd, "begin")) {            /* begin c stalls */
            sscanf(line, "%*s %*u %u", &a);
            hexout(buf, run_begin(&L[c], &C[c], a, buf));
            puts(" .");
        } else if (!strcmp(cmd, "stall")) {            /* stall c first */
            sscanf(line, "%*s %*u %u", &a);
            hexout(buf, run_stall(&L[c], a, buf));
            puts(" .");
        } else if (!strcmp(cmd, "leave")) {            /* leave c again */
            sscanf(line, "%*s %*u %u", &a);
            hexout(buf, run_leave(&L[c], a, buf));
            puts(" .");
        } else if (!strcmp(cmd, "came")) {
            hexout(buf, run_came(&L[c], buf));
            puts(" .");
        } else if (!strcmp(cmd, "end")) {              /* end c peer */
            sscanf(line, "%*s %*u %u", &a);
            run_end(&L[c], &C[c], a);
            puts("ok");
        } else if (!strcmp(cmd, "idle")) {             /* idle c peer: after end */
            sscanf(line, "%*s %*u %u", &a);
            printf("%u\n", run_peer_idle(&L[c], a));
        } else if (!strcmp(cmd, "row")) {              /* row c run: the bundle's two slots */
            sscanf(line, "%*s %*u %u", &a);
            hexout(L[c].q[a % LS_QN][0], LS_W);
            putchar(' ');
            hexout(L[c].q[a % LS_QN][1], LS_W);
            putchar('\n');
        } else if (!strcmp(cmd, "put")) {
            hexin(arg(line, 2), buf, LS_W);
            ch_put(&C[c], buf);
            printf("%u\n", ch_room(&C[c]));
        } else if (!strcmp(cmd, "room")) {
            printf("%u\n", ch_room(&C[c]));
        } else if (!strcmp(cmd, "ready")) {
            sscanf(line, "%*s %*u %u", &a);
            printf("%u\n", ch_ready(&C[c], a));
        } else if (!strcmp(cmd, "pair")) {             /* pair c k master */
            sscanf(line, "%*s %*u %u %u", &a, &b);
            ch_pair(&C[c], a, b, m, s);
            hexout(m, LS_W);
            putchar(' ');
            hexout(s, LS_W);
            putchar('\n');
        } else if (!strcmp(cmd, "slot")) {             /* slot c run: ch_tick + ch_slot alone */
            sscanf(line, "%*s %*u %u", &a);
            ch_tick(&C[c], a);
            ch_slot(&C[c], a, buf);
            hexout(buf, LS_W);
            putchar('\n');
        } else if (!strcmp(cmd, "peer")) {             /* peer c run slot */
            sscanf(line, "%*s %*u %u", &a);
            hexin(arg(line, 3), buf, LS_W);
            ch_peer(&C[c], a, buf);
            puts("ok");
        } else {
            puts("?");
        }
    }
    return 0;
}
