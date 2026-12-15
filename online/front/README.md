# Aether Online front end

Our Aether-styled variant of Rudger's switchboard front end (from switchboard 91c29b7); credit Rudger (CREDITS.md).
The look differs: the status screen is the Aether card (`screen.c`: the menu's gradient, the Aether mark, the game,
the step and who it waits for in the menu's anti-aliased type, fitted inside the TV's safe area, fading in and out
with a pulsing indicator; `aether_mark.c` from `mkmark.py`); the lobby and room lists keep Rudger's 8x8 window inside
the safe area (`ui.c`, `ui.h`). `main.c` drives the card from its frame clock (`screen_vblank()`, also during the
Satiator's CD waits in `satlaunch.c`) and fades it out before a game starts, so nothing of it shows over the game's
load. One behaviour differs: "Back to the Satiator menu" leaves through `sathome.c` (Aether's in-game reset sequence:
stop the emulation, then SMPC SYSRES; the Satiator menu autoboots Aether). The same way back serves Rudger's menu return
(`SB_CAP_MENU_RETURN`: after the player left a game the helper sends LOAD of `SB_PICK_LOBBY`). The rest is his,
unchanged. `build.sh` builds `build/switchboard.bin`; the switchboard's `mkonline.py` (online/tools) puts it on a disc. Host tests:
`sh online/front/tests/run.sh` (sathome.c) and `python online/front/tests/test_dialcode.py [DISC.cue ...]` (the
helper's number, 7926, one `#define`).
