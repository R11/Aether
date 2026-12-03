# Saturn Bomberman (USA): R11's lockstep hook, Aether's variant

The hook is **R11's** (switchboard `patches/bomberman`, main `becbe1f`: his 6672625 turns the game's own A+B+C+Start
soft resets off in a session, and A+B+C+Start on this console's pad is the leave, LEAD bit 80). `lsnet.h` is his
`patches/common/lsnet.h` at the same commit, beside the hook here; `Makefile` is his `patches/common/hook.mk` for this
one hook. His NOTES.md explains every patch site; his `mkbomb.py` and `mkonline.py` build the disc. One change here:

- **The call gone while the hook waits for a bundle:** R11's hook then plays on as the stock disc (one console,
  frozen pads for the others). Here it resets the console (`ls_sysres`, SMPC SYSRES), as on the helper's RESET. On a
  Satiator that is the way back to the menu that launched the disc (hardware 2026-12-02: a SYSRES from the Keriotosse
  4P hook came back to Aether), so a dropped line no longer leaves the player in a game nobody else plays.

The hook is shorter than his, so its entry points, its state `_S` and 0KRNL.BIN's literals move and the disc's match
id is not R11's. `_S` (and `S.run`) is at 0x06005D54 (his 0x06005D88).

## Build

```sh
./build.sh          # build/hook.bin and build/hook.sym (R11's switchboard-build image); his hook.c here -> his md5
```

Then in a checkout of R11's switchboard: copy `build/hook.bin` and `build/hook.sym` into its
`patches/bomberman/build/`, our front end (`online/front`, `build.sh`) to its `build/switchboard.bin`, and run
`python mkonline.py SBBOMB "Saturn Bomberman (USA) (1S).cue" OUT --lib XBAND_LIB`.

## Measured

- R11's hook.c at becbe1f built here: hook.bin md5 995ec2a0f34b68e408fa6d872951395c (3,057 B), as from his tree.
- hook.c and lsnet.h here are switchboard PR #6 at a73807b byte for byte (LS_DROP_RESETS in lsnet.h's ls_wait: the
  reset needs the carrier low on two reads in a row; wait_bundle() gone): hook.bin md5
  c4d3a6ab244d847b02d93da64a89d942 (3,025 B), the same as built in his tree. The disc's match id and Track 01 md5 for
  this hook are not measured yet (the earlier one-read build, 4a80945e, 3,005 B, made EBDB4E9D with the 422d699 front
  end).
- The return cases on two emulated Saturns: see the commit that brings this hook to becbe1f.

## In the games list

Until switchboard PR #6 (this change) is merged, Aether's games list carries R11's own becbe1f hook (match id
F12F3976, built by `online/patches/r11-lockstep/mkr11.py --bomb`), so Aether rooms match his discs. This hook's disc
goes back in once his main has it.
