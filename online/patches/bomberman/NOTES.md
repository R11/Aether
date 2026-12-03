# Saturn Bomberman (USA): R11's lockstep hook, Aether's variant

The hook is **R11's** (switchboard `patches/bomberman`, main `6b8b0e6`, hook.c unchanged there since 91c29b7): the
offline multitap battle played by up to ten Saturns in lockstep. His NOTES.md there explains every patch site; his
`mkbomb.py` and `mkonline.py` build the disc. One change here:

- **The call gone while the hook waits for a bundle:** R11's hook then played on as the stock disc (one console,
  frozen pads for the others). Here it resets the console (SMPC SYSRES), as on the helper's RESET. On a Satiator
  that is the way back to the menu that launched the disc (hardware 2026-12-02: a SYSRES from the Keriotosse 4P hook
  came back to Aether), so a dropped line no longer leaves the player in a game nobody else plays.

The hook is 160 bytes shorter, so its entry points, its state `_S` and 0KRNL.BIN's literals move: the disc's match id
is not R11's (built with the eeaa35f front end: match id 98DA3526, Track 01 md5 4589fc01448ca5e8965cfe4942db547e;
with R11's hook the same build is E5C67C32, 7a5c1ad2db222640b80cb591f7d692ec). `_S` is at 0x06005CF8 (`S.run`
0x06005D14; R11's 0x06005D98 / 0x06005DB4).

## Build

```sh
./build.sh          # build/hook.bin and build/hook.sym (R11's switchboard-build image); unchanged source -> R11's md5
```

Then in a checkout of R11's switchboard: copy `build/hook.bin` and `build/hook.sym` into its
`patches/bomberman/build/`, our front end (`online/front`, `build.sh`) to its `build/switchboard.bin`, and run
`python mkonline.py SBBOMB "Saturn Bomberman (USA) (1S).cue" OUT --lib XBAND_LIB`.

## Measured

- R11's hook.c built here: hook.bin md5 7df04cdd0bc5f8e63510aef2838ef355, his kit's; this change: 55952d7b...
- The return cases on two emulated Saturns: see the commit that adds this folder.
