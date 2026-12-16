/* bc_logic.h on the host: one command per input line, one answer per line (test_bc.py).
 *   local ID HI LO         this console's wire pad from an SGL record (hex bytes)
 *   game PAD               the game's pad for a bundle pad (hex)
 *   record K SEATS PAD     record K of the session's table (24 hex bytes)
 */
#include <stdio.h>
#include <string.h>

#include "bc_logic.h"

int main(void)
{
    char cmd[32];
    unsigned int a, b, c;
    unsigned char r[BC_REC];
    int i;

    while (scanf("%31s", cmd) == 1) {
        if (!strcmp(cmd, "local") && scanf("%x %x %x", &a, &b, &c) == 3) {
            memset(r, 0x5A, sizeof r);
            r[0] = (unsigned char)a;
            r[2] = (unsigned char)b;
            r[3] = (unsigned char)c;
            printf("%04x\n", (unsigned)bc_local(r));
        } else if (!strcmp(cmd, "game") && scanf("%x", &a) == 1)
            printf("%04x\n", (unsigned)bc_game((unsigned short)a));
        else if (!strcmp(cmd, "record") && scanf("%x %x %x", &a, &b, &c) == 3) {
            memset(r, 0x5A, sizeof r);
            bc_record(r, (int)a, (int)b, (unsigned short)c);
            for (i = 0; i < BC_REC; i++)
                printf("%02x", r[i]);
            printf("\n");
        } else
            printf("?\n");
    }
    return 0;
}
