/* menu/host-tests/test_ajbudget.c -- M3 Task 17 carried forward: the art job's reads per frame
 * follow the measured SD rate. The user's card, firmware 163: 245-296 KB/s; one s_read is at most S_MAXBUF = 2,048 B
 * (HWF-22). Rule (M3 plan Task 17): floor(8 ms / t_read), at least 1, taken at the slow end. Since 2026-12-02 the rule
 * runs per frame on the read time artjob.c measures (OM_AJ_BUDGET_US, test_artjob's clocked cases); its constants
 * are pinned here. BSD-3-Clause. */
#include "th.h"
#include "artjob.h"

int main(void)
{
    const uint32_t kbps = 245u;                                          /* the slow end of the user's readings */
    uint32_t t_read_us = (2048u * 1000000u) / (kbps * 1024u);           /* 8,163 us */
    uint32_t want = OM_AJ_BUDGET_US / t_read_us;
    if (want < 1u) want = 1u;
    CHECK_INT(t_read_us, 8163);
    CHECK_INT(OM_AJ_BUDGET_US, 8000);
    CHECK_INT(want, 1);                                                  /* the user's card: one read a frame */
    CHECK(OM_AJ_READS_PER_STEP >= 1);
    CHECK(OM_AJ_EST_MIN_US > 0 && OM_AJ_EST_MIN_US < OM_AJ_BUDGET_US);
    return th_done("test_ajbudget");
}
