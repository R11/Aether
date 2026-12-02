# Three Dirty Dwarves (USA): three Saturns online (Aether Online, R11's lockstep)

Three consoles, one player each: console k's pad is P*k*. Built on **LikeAGFeld's and Joe's Three Dirty Dwarves
XBAND port val12** (xbandpatcher `146db3d`, `games/three_dirty_dwarves.yaml`, build_id 3DD1000C; disc Track 1 md5
`d90aadb743651196713b5780a5bb7639`, the same bytes as the user's card copy `!_NET LINK EXPERIMENTAL\ThreeDirtyDwarves
XBAND_val12`). val12 is the newest 3DD gameplay build: the only later 3DD disc (`3dd_xbl2`, branch `xblobby-return`)
adds XBANDSatiator lobby-return wiring only and is not on the card. The lockstep wire and the hook pattern are **R11's**
(switchboard, `patches/guardian-heroes`, `notes/design.md` "Lockstep sessions"); the template is our Keriotosse 4P port.

## Build

```sh
./build.sh                                   # build/hook.bin, R11's switchboard-build image (SaturnSDK GCC)
python test_hook.py                          # pure logic vs the helper's encoders, with mutants (Docker gcc)
python mk3dd.py "VAL12.cue" OUT --switchboard SWITCHBOARD_CHECKOUT --image switchboard.bin   # OUT/SBTDD3/
TDD3_DISC=OUT/SBTDD3/*.cue TDD3_VAL12=VAL12.cue TDD3_SWB=SWITCHBOARD_CHECKOUT python test_hook.py   # + layout
```

`mk3dd.py` refuses any Track 1 but val12's, checks every word it changes against val12's value, and changes only
/RALLY/0, LOGO.OVL, DUKSEGA.BIN, STAGE2/7/10/13/14.OVL (same sizes, same extents) and the GAMEINFO title
(`THREE DIRTY DWARVES 3P`), then runs R11's `mkdisc.py --mailbox 060FC0FC`. The match id is the CRC mkdisc takes over
GAMEINFO, the IP, the library and /RALLY/0, so it changes with every hook build.

## What it hooks, and why

val12 changed 45 words of the original game (measured: a byte diff of all 18 code images, original disc vs val12; the
same 45 as its yaml). mk3dd points each at this hook, keeps it, or puts the original word back:

| val12 site(s) | here |
|---|---|
| frame sync 0x0602E8F4, VBL-IN 0x0602904C, SMPC parser 0x0602EC0C, FS init 0x06028E54 | hook entries: bring-up at the first frame, one `ls_step` per frame, the VBL drains the UART and keeps the line alive, the parser gate (Joe's `tl_gate`) |
| 11 load-by-name words, LOGO load 0x06028E7C, DUKSEGA load/post-video | one old-run STALL before each load (the game loads masked); the ending quit; the INTRO skip (val12 `tl_video_skip`) |
| pause loops, CONTINUE, exit request, LOGO soft reset, pad resets, cdgate (0BOOT + STAGE14), R1 fade (0x0602E950/54) | val12's rules, unchanged |
| LOGO's 5 BUP words | no backup RAM online (below) |
| DUKSEGA VBL 0x060605EC | VBL keepalive during videos |
| 3 heap-top words | kept: val12's 16,384 B carve, the hook lives above it |
| 3 name-resolve words, DUKSEGA present x3, audio push, malloc/calloc guards | original words back: no barriers, no foreground keepalives, no halter in lockstep |

| val12 (XBAND, 2 consoles) | here (lockstep, 1-3 consoles) |
|---|---|
| XBLIBNET exchange per frame, DIAL port 1 = P1, WAIT ports 1/2 = P2/P3 | `ls_step()` per frame: this console's pad (port 1, else port 2) up, the run's bundle in (R11's wire, 2-byte pads); seat k is P*k*; a seat absent at run 0 or past the session is an unplugged pad |
| DIAL's RNG, counter, BUP record adopted at bring-up | RNG = the helper's session seed, VBL counter = 0, pads reset, on every console |
| load / name / CD-outcome barriers, video long ops | none: a slower load only makes the others wait at the next step; the CD poll still completes inside the step (cdgate) |
| quit to XBAND (ending, CONTINUE No) | the same exits, and P1's A+B+C+Start in a bundle: every console does SMPC SYSRES at that run |

- **Pads on the wire:** the game's word (b0 Down .. b7 Start .. b12 L, val12 NOTES "Input") is mapped one to one to the
  design's two bytes (R L D U St A C B | R X Y Z L), so A+B+C+Start is 0x0F00 as for every 2-byte hook.
- **Saves:** none online. From the mailbox read (first FS init, before LOGO) Stat answers BUP_NON (1) and Read the
  same, Write writes nothing. LOGO(1)'s boot path then takes its own no-save branch (measured, LOGO.OVL disassembly:
  Stat nonzero at 0x06060256 -> F54 = 0 -> 0x060602C0 -> defaults 0x06062FA8), the same on every console; F54 = 0
  keeps LOGO's later save paths off (10 F54 readers in LOGO).
- **Mailbox 0x060FC0F8/0x060FC0FC** (session seed, START seed `4C53 <seats> 02`): in val12's carve, below the hook.
  mk3dd cuts 16 bytes off the stub's 0x060EF000 zero range for it. The switchboard writes it after its own copies
  (`xos_launch.c`: FLD at 0x00200000, library at 0x06002F00); the hook reads and clears it at the first FS init.
- **Hook memory:** 0x060FC100-0x060FF968 (val12's XBLIBNET + halter file area, one copy now; code, data, bss shipped as
  zeros; `hook.ld` asserts the end); the stub zeroes 0x060FF968-0x06100000 and restores the XOS header to 0x060FC000
  (zeroed after it). val12's old glue in region A stays on the disc, unreferenced.
- **Keepalive:** an old run every 15 fields while not stepping (the template used 30): 3DD plays videos and loads
  masked for long stretches, and the rig runs slower than real time against the helper's 1.5 s wall-clock rule.
- **Session end:** P1's A+B+C+Start (the room creator takes seat 1; the hook has no other notion of "host"), the
  ending, CONTINUE No / timeout, the helper's RESET (LEAD 0x40 says we take it), or carrier lost while waiting: SYSRES.
- **D24/D25:** every game routine is called through a volatile pointer; every entry the game calls goes through val12's
  MACH/MACL/PR thunk, or is val12's own register-only asm (R1); built with `-mhitachi`.

## Evidence

- `test_hook.py`: 12 logic cases (wire bundles, spans, rate, reset, bad packets, packets vs `ls_up`, send rule, seed
  1-3 seats, the pad-word mapping over all 8,192 words, local pad, pad map, quit, a bundle through Joe's
  `tl_pad_write`) against `sbhelper.py`'s own encoders; 16 mutants, each fails its case. Written first: against a stub
  `tdd3_logic.h` 6 cases were RED (measured). With `TDD3_DISC`/`TDD3_VAL12`/`TDD3_SWB` set it also checks the built
  disc's 45 sites, stub tables, hook image and title, and that mk3dd refuses a val12 file with one bit changed.
- Offline smoke (one kit Beetle console, LOADER boot with Start held): the SEGA logo, then the title at frame 2400 (no
  INTRO before it), then STAGE1 play; BUP works offline (F54 = 1).
- Emulator rig (2026-12-02; R11-style `rignet.py` adapted, in the scratch dir, not in this folder): three Windows
  modem-kit Beetle consoles booting the built disc cold, each switchboard dialling its own Aether sbhelper (session
  file P1-P3, pad 2, the kit's modeled CONNECT, bytes paced 16 per 2 emulated fields at 14400-baud spacing). All three
  hooks took the mailbox (session from frame 1468 on each); P1's Start took the title to STAGE1 with three dwarves;
  P2's Start paused the game (PAUSE on screen at frame 4500, runs advancing in the pause loop). 12,000 frames per console: 0 desyncs (the host's hash compare) and the
  same bundle digest on all three helpers for bundles 0-9599 (`840ff84ed465f32c`); 0 rx errors, 0 bad packets,
  2-3 go-backs per helper. The session ended only when the rig stopped the emulators. Quit run: P1 holding
  A+B+C+Start, all three consoles left the session at the same run (2260) and reset; helpers logged "our Saturn was
  reset". That run logged 24/43/73 kit FIFO overruns and at most 1 rx error per console with 0 desyncs (bundles 0-1799 equal).
  Seat-drop run: consoles 2 and 3 stopped at session frame 3000; the host logged "only one Saturn is left playing;
  our Saturn's hook resets the console at run 1757" and console 1 left the session (run 1761) within a second.
  The rig's input delay settled at 18-29 frames (Keriotosse's rig: 8-10).
  Stages past STAGE1, CONTINUE and the ending were not reached by any run; no run checked a video played online; no
  two-console session (seat 3 absent) was run.

## Open

- Real hardware: not run.
- Inherited from val12, not re-measured here: R5 (counter +1 per step), R6 (fade spins without a step), R13, the
  heap carve's high-water (R1 of its NOTES), STAGE4-7/9-15 never reached by a run.
- "Only one Saturn left ends the game": the hook takes the helper's RESET (case `reset`; live on the rig above).
  sbhelper.py's working tree (edited alongside this port) resets the last Saturn on the host (`seat_left` ->
  `end(LS_ALONE, reset=True)`) and on a non-host when the room's game ends (`end` -> `_reset_saturn` when `over` and
  the room's session); only the host path was exercised. In a room game the host's Saturn leaving ends the game for
  everyone, however many remain: the host helper is the relay.
- Masked loads: one old-run STALL before each load buys the helper's 6 s; a stage load longer than that on a real
  drive would end the console's session. FIFO overruns during masked phases are recovered by the helper's go-back
  (measured above), not prevented.
- The Satiator's behaviour after SYSRES under Aether (back to the switchboard image, or to the menu) is not measured.

## Credits

LikeAGFeld (the user) and Joe: the Three Dirty Dwarves XBAND port (val12), its hook sites, pad logic, cdgate and R1
fixes, reused here. R11: the switchboard, the lockstep wire and the hook pattern.
