/* menu/host-tests/test_betatag.c -- a numbered beta build (tools/sbuild.py -DOM_BETA from manager/release/BETA;
 * this binary is built with -DOM_BETA=7, the Makefile): the startup tag and the build string carry it. BSD-3-Clause. */
#include "th.h"
#include "version.h"

int main(void)
{
    CHECK_STR(OM_VERSION_TAG, "FARKUS & RUDGER");                        /* the tag's first line: who */
    CHECK_STR(OM_VERSION_LINE2, VIBEMENU_VERSION " BETA 7");              /* its second: this build */
    CHECK_STR(OM_BUILD_STRING, "Aether " VIBEMENU_VERSION " dev beta7");   /* after the build id: every reader of
                                                                           * "Aether <ver> <sha>" still matches */
    CHECK_STR(OM_VERSION_LINE2_WIDEST, VIBEMENU_VERSION " BETA 99");
    return th_done("test_betatag");
}
