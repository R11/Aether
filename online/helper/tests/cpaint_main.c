/* Host driver for linktest/paintlogic.h (test_paint.py): "seed S seats N" then "row RUN PAD..." lines in hex; prints
 * each local pad asked for ("local RUN BUTTONS"), and at "end" the state. */

#include <stdio.h>
#include <string.h>

#include "paintlogic.h"

int main(void)
{
    static pt_state_t st;
    char w[16];
    unsigned seed, seats, run, v;
    while (scanf("%15s", w) == 1) {
        if (!strcmp(w, "seed") && scanf("%x seats %u", &seed, &seats) == 2) {
            pt_init(&st, seed, (int)seats);
        } else if (!strcmp(w, "row") && scanf("%x", &run) == 1) {
            uint16_t pads[PT_SEATS];
            int was = st.frozen;
            for (unsigned s = 0; s < st.seats; s++) { if (scanf("%x", &v) != 1) return 1; pads[s] = (uint16_t)v; }
            pt_row(&st, run, pads);
            if (!was && st.frozen) pt_set_mine(&st, 1800, 7);
        } else if (!strcmp(w, "local") && scanf("%x %x", &run, &v) == 2) {
            printf("local %x %x\n", run, pt_local(&st, run, (uint16_t)v));
        } else if (!strcmp(w, "auto") && scanf("%x %x %x", &seed, &v, &run) == 3) {
            printf("auto %x\n", pt_auto(seed, v, run));
        } else if (!strcmp(w, "end")) {
            printf("frozen %d %x crc %08x done %d %x\n", st.frozen, st.frozen_run, st.crc, st.done, st.done_run);
            for (unsigned s = 0; s < st.seats; s++) {
                uint32_t c;
                uint16_t f, k;
                if (pt_report(&st, (int)s, &c, &f, &k)) printf("report %u %08x %x %x\n", s, c, f, k);
            }
            fflush(stdout);
        }
    }
    return 0;
}
