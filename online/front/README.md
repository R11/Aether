# Aether Online front end

Our Aether-styled variant of R11's switchboard front end (from switchboard 91c29b7); credit R11 (CREDITS.md).
The look differs (`screen.c`, `ui.c`, `ui.h`, `main.c`'s titles, the mark from `mkmark.py`), and one behaviour: on a
Satiator it says it can go home (`SB_CAP_HOME`), and the helper's `LOAD_HOME` after a room's game, or "Back to the
Satiator menu", leaves through `sathome.c` (Aether's in-game reset sequence: stop the emulation, then SMPC SYSRES; the
Satiator menu autoboots Aether). The rest is his, unchanged. `build.sh` builds `build/switchboard.bin`; R11's
`mkonline.py` puts it on a disc. Host tests: `sh online/front/tests/run.sh` (sathome.c) and
`python online/front/tests/test_dialcode.py [DISC.cue ...]` (the helper's number, 7926, one `#define`).
