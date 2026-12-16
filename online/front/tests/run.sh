#!/bin/sh
# Host tests for the front end's portable parts (repo root): sh online/front/tests/run.sh
# Host GCC in the omsat-build image (tools/hosttest.sh's). SATHOME_SRC: another sathome.c to test (mutation demo).
SRC="${SATHOME_SRC:-online/front/sathome.c}"
MSYS_NO_PATHCONV=1 exec docker run --rm -v "$(pwd -W 2>/dev/null || pwd):/work" -w /work omsat-build sh -c \
    "gcc -std=gnu99 -Wall -Wextra -Werror -O1 -fsanitize=undefined -fno-sanitize-recover=undefined \
     -DSATHOME_HOST_TEST -Ionline/front -o /tmp/test_sathome online/front/tests/test_sathome.c $SRC && /tmp/test_sathome"
