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
same 45 as its yaml). mk3dd points each at this hook, keeps it, or puts the original word back, and changes one word
val12 left alone (the sync read loop's, below): 46 sites.

| val12 site(s) | here |
|---|---|
| frame sync 0x0602E8F4, VBL-IN 0x0602904C, SMPC parser 0x0602EC0C, FS init 0x06028E54 | hook entries: bring-up at the first frame, one `ls_step` per frame, the VBL drains the UART and keeps the line alive, the parser gate (Joe's `tl_gate`) |
| 11 load-by-name words, LOGO load 0x06028E7C, DUKSEGA load/post-video | one old-run STALL before each load; the ending quit; the INTRO skip (val12 `tl_video_skip`) |
| (not val12's) 0x06037818, GFS_NwExecOne in the sync read loop 0x060377B4 (every GFS_Load/Fread: the stage and DUKSEGA loads, all with SR.I = 15) | the masked-field clock: the FIFO read and a keepalive every 15 fields however long the load (below) |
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
| quit to XBAND (ending, CONTINUE No) | the same exits (every console does SMPC SYSRES at that run); a player's A+B+C+Start is R11's leave (below) |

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
- **Keepalive:** an old run every 15 fields while not stepping (the template used 30). Videos and the loading screens
  keep the VBL, so the VBL sends it. The game reads files with SR.I = 15, so there the sync read loop's GFS_NwExecOne
  (pool 0x06037818, its only reference) polls the SH-2 FRC (SH7604 manual 11.2.1/11.3: FRCH then FRCL, masked; TCR's
  clock, phi/8 by default, 55,983 ticks a field at 26.8435 MHz) and does the VBL's work for each whole field that went
  by: the FIFO is read on every poll and a keepalive goes every 15 fields, whatever the drive's speed. Polls come
  about 50 a field in a load (measured), far inside the FRC's 19.5 ms wrap. VDP2's TVSTAT VBLANK is no clock here: it
  reads 1 for the whole load (measured: 66 polls a field, all 1). The game uses the FRT only for its slave's input
  capture (TIER, FTCSR at 0x0602B9xx): over the 18 code images (exe, 16 overlays, DUKSEGA) no pool word reaches
  FRC, TCR or TOCR (the 32-bit 0xFFFFFE1x scan and the mov.w literal scan; two 0xFE12/0xFE17 halfwords are data no
  instruction loads). The hook reads TCR's clock at every poll anyway, and a write to FRC costs one field's count.
- **Pause:** the pause loops step once a field (they have no frame wait: unpaced they stepped as fast as bundles came).
- **A step's pad:** the presses since the last step, but after more than 8 fields without a step (a load, the loading
  and STAGE CLEARED screens, a video) only the pad now: presses spread over seconds added up to A+B+C+Start and ended
  a rig session (below).
- **Leaving (R11's leave, switchboard becbe1f):** Start, A, C and B held together in one parse of this console's own
  pad (`t3_field` in the SMPC parser; presses in different parses are no leave, though a step's pad may carry them all)
  set `L.leave`, and from then on every A4 packet says LEAD 0x80 (`ls_wire.h` LS_LEAVING, as R11's lsnet.h). R11's
  helper idles that pad from that packet on, so the press never reaches a bundle; the host's leave ends the game for
  everyone (every console stops at one frame and takes the helper's RESET), anyone else's takes only that console out
  (RESET) and the others play on with an idle pad in its seat. The hook no longer ends anything on a bundle's pads
  (P1's A+B+C+Start once reset every console itself). The game's own soft reset stays off online (val12's rules: the
  title's SYS_EXECDMP does nothing, `tl_softreset_action`; the in-game exit request is inert, `tl_exitreq_action`).
  THREE DIRTY DWARVES 3P is not in R11's ROOM_GAMES (becbe1f), so his helper launches it from a room as a relay game;
  a session file (pad 2) runs it in lockstep, as the rig below does.
- **Session end:** the helper's RESET (LEAD 0x40 says we take it: a leave, a switch, a restart), the ending, CONTINUE
  No / timeout, or carrier lost while waiting: SYSRES. R11's helper sees the ending and CONTINUE No as the line going,
  not as a leave.
- **D24/D25:** every game routine is called through a volatile pointer; every entry the game calls goes through val12's
  MACH/MACL/PR thunk, or is val12's own register-only asm (R1); built with `-mhitachi`.

## Evidence

- `test_hook.py`: 14 logic cases (the 12 below, the masked-field clock, a step's pad) against `sbhelper.py`'s own
  encoders; 25 mutants, each fails its case (the clock and pad cases were RED against stubs first, measured). With
  `TDD3_DISC`/`TDD3_VAL12`/`TDD3_SWB` set it checks the built disc's 46 sites, stub tables, hook image and title, that
  mk3dd refuses a val12 file with one bit changed, and that build/hook.sym has none of the rig-only build's symbols
  (and build/dbg's has them). The 12: wire bundles, spans, rate, reset, bad packets, packets vs `ls_up`, send rule,
  seed 1-3 seats, the pad-word mapping over all 8,192 words, local pad, pad map, leave (Start A C B in one parse says
  LEAD 0x80, sticky, the pad unchanged; spread over parses, or three of the four, does not; no LEAD byte before the
  rate), a bundle through `tl_pad_write`. `Leave`: ls_step has no end on a bundle's pads (its check fails on the old
  quit put back), and the parser judges each parse.
- Offline smoke (one kit Beetle console, LOADER boot with Start held): the SEGA logo, then the title at frame 2400 (no
  INTRO before it), then STAGE1 play; BUP works offline (F54 = 1). Offline, a STAGE1 clear (the exit request written)
  shows STAGE CLEARED, waits for Start (pressed 280 or 900 frames in: both go on) and loads STAGE2 (PIT BULLY).
- Emulator rig (2026-12-02, scratch, not in this folder: `rig3dd2.py`, `metrics.py`): three (or two) Windows modem-kit
  Beetle consoles booting the disc cold, each switchboard dialling its own Aether sbhelper (session file, pad 2, the
  kit's modeled CONNECT, 16 bytes into each Saturn every 2 emulated fields at 14400-baud spacing). Every number below
  is rig-tier: emulated drive timing, a shared PC at 100% CPU. Two rig options make runs comparable: every console held
  to 20 fields per wall second, and the helpers run as a copy with 10x Saturn-silence limits (15/60/30 s), because
  host stalls of several seconds ended sessions with the stock 1.5 s rule in both builds alike; the hook's own silence
  is then measured in emulated fields. Base = commit 703d8b2's disc, run at the same time as the new one:

  | 12,000 frames, P2 pauses at session frame 3000 and 3200 | base (093B70B6) | new |
  |---|---|---|
  | longest stretch the hook's field count stood still (masked) | 164 fields (STAGE1 load) | 25 (a copy after the load, no read) |
  | longest stretch a console sent nothing | 149 fields | 29 |
  | UART overruns in the session (P1/P2/P3) | 24/0/0 | 0/0/0 |
  | runs per field in the pause (most, any 120 fields) | 2.0-2.3 (earlier runs 4.2-5.3) | 1.0 |
  | sticky "every 5 runs" switch (helpers) | 2 of 3 | 0 of 3 |
  | input delay (host, frame-weighted median / at the end) | 28 / 27 | 9 / 10 |
  | desyncs / bundle digests | 0 / equal to 8999 | 0 / equal to 7799 |

  Why the delay was high: the masked STAGE1 load overran the FIFO and stretched the helper's round-trip samples, and
  the unpaced pause flooded the line (round trips 534-880 ms, then the helper's session-long switch to a pad every 5
  runs adds 4 frames); with both fixed the round trips were 319-417 ms and the delay matched Keriotosse's rig (8-10).
  Base under the stock helper and the same load: one run lost a console to a 6.0 s silence in the STAGE1 load (the
  old open risk, seen), others to the pause flood.
  The final build (match B7F17C39, the pad rule below added) alone on the same rig: 12,000 frames, 0 desyncs, digests
  equal to bundle 7799, delay median 8 (17 at the end after one late raise), 0 overruns, longest silence 29 fields.
- Masked loads measured by the hook (fields counted masked, the longest load of each stage, in the order the game
  played them): STAGE1 126, STAGE2 92, STAGE3 119, STAGE6 78, STAGE4 123, STAGE13 60, STAGE5 114, STAGE12 53, STAGE11 80,
  STAGE8 100, STAGE7 114, STAGE15 94, STAGE10 77, STAGE9 101, STAGE14 99: at most 126 fields (2.1 s) on Beetle's CD
  timing. A real drive's seeks and retries are slower; that now only lengthens the load.
- Stages, CONTINUE, ending (the rig-only build: `./build.sh debug`, `TDD3_DEBUG`, never shipped; the rig writes an op
  and a run ahead into every console and each applies it inside that run's step: 1 the stage is won as
  0x0602A4FC(60, 1), 2 everyone is down as (60, 0)): STAGE1 cleared online, STAGE CLEARED, P1's Start, a video
  (DUKSEGA, 22 fields), the PIT BULLY loading screen, STAGE2 play on all three consoles, digests equal. CONTINUE: the
  countdown ran out and all three consoles reset at one run (2275); with P1 taking Yes the stage reloaded and play
  went on, and the next CONTINUE's timeout reset all three at one run (2621).
  All 15 stages in one session (16 ops; each stage played ~20 runs, then won; P1's Start on each STAGE CLEARED): every
  stage loaded on all three consoles, digests equal at all 20 checkpoints to bundle 11999, 0 desyncs, 0 overruns.
  After the last stage main state 4 (the ending), the ending video played online on every console (Cinepak frames on
  screen, 15,202-15,434 fields with no step; the longest silence in that window 18-23 fields), then the LOGO load
  at 0x06028DAC ended the session: consoles 2 and 3 reset there (run 12167); console 1, slower in wall time on the rig,
  was still in its video and took the helper's RESET when the others left (consoles run at one speed on hardware).
  Videos between stages ran 22 fields: the rig's random presses skip them (native).
  Found and fixed on the way: presses during a load or a loading screen (no steps for seconds) were OR'ed into the next
  step's pad; the rig's P1 pressed A, B, C and Start at different moments and the first step after the STAGE2 load
  carried A+B+C+Start, which ended the session on all three consoles at one run (1374; the rig-only build's reason
  word said "quit"). A step's pad now drops presses older than 8 fields (`t3_up_pad`).
- Two consoles (a 2-seat session, P3 unplugged; match 52C97C11, the build before the pad rule): 9,000 frames with P2's pause, 0 desyncs, digests equal to bundle
  4799, delay median 10, 0 overruns.
- Earlier (703d8b2, paths unchanged since): P1's A+B+C+Start reset all three at one run (2260); with two consoles
  stopped the host reset the last one (run 1757).
- R11's leave, with R11's UNMODIFIED helper (switchboard becbe1f `helper/`, `git archive`, sbhelper.py md5
  0ea7aca3041906667845a2e7bf3625f2), 2026-12-03: three modem-kit Beetle consoles boot the scrubbed disc
  (mkpatches --scrub: Track 01 md5 c7734f671867ce240c438fb87415eb8a, match 2F940729) cold on the 7926 front end
  (422d699); a session file (seats SAT1-SAT3, pad 2: R11's ROOM_GAMES has no THREE DIRTY DWARVES 3P, so a room would
  start it as relay). A press is A+B+C+Start held 30 fields from 3,000 fields after the hook armed, in stage play (screenshots).
  The rig is `leave/rigleave.py` in the agent's scratch. 0 UART overruns on every console in every run below.
  - Guest leaves alone: SAT2's hook set its leave at run 1763; its helper "pressed A+B+C+Start at run 1762: leaving",
    "our player leaves; the others play on", RESET; SAT2 reset 15 fields after its leave flag and dialled again. The host
    played seat 2 as an idle pad; SAT1 and SAT3 played on to runs 5294/5301, the same bundle digest on both helpers at
    all 8 checkpoints (to bundle 4799), 0 desyncs.
  - Host ends for all: SAT1's leave at run 1758; "every console stops at frame 1771", "every console is at frame 1771
    after 0.45 s"; all three reset at run 1771 and dialled again; every helper "left its game for the room: room, seat
    and lobby held 240 s".
  - Line drop: SAT3's DCD low and its call closed at run 1730 (MODELED): its hook reset 20 fields later and dialled
    again; SAT1 and SAT2 played on to runs 5257/5253, digests equal at all 8 checkpoints, 0 desyncs. (A first drop run
    lost SAT2 before the drop: its emulator, on the shared PC, ran 26 fields in over 6 s of wall time while it waited
    for a bundle, so its helper's "silent 6.0 s" rule took it out; not this hook's doing.)
  - Before (A/B, the previous disc B7F17C39 on the same helper): SAT2's held A+B+C+Start told its helper nothing, went
    into the bundles and did nothing in the game (the game's soft reset is off; digests equal to bundle 3599); SAT1's
    reset all three consoles by themselves at run 3789 with no stop frame: the helpers saw their Saturns go quiet, and
    none said "back to the room".

## Open

- Real hardware: not run.
- Inherited from val12, not re-measured here: R5 (counter +1 per step), R6 (fade spins without a step), R13, the
  heap carve's high-water (R1 of its NOTES). Every stage was reached, but each was won by the rig-only build ~20 runs
  in: the bosses, a natural win and STAGE14's boss race (val12's fix #3) were not played.
- "Only one Saturn left ends the game": the hook takes the helper's RESET (case `reset`; live on the rig above).
  sbhelper.py's working tree (edited alongside this port) resets the last Saturn on the host (`seat_left` ->
  `end(LS_ALONE, reset=True)`) and on a non-host when the room's game ends (`end` -> `_reset_saturn` when `over` and
  the room's session); only the host path was exercised. In a room game the host's Saturn leaving ends the game for
  everyone, however many remain: the host helper is the relay.
- Masked work outside the read loop is not covered: after the STAGE1 load the game copies for 25 fields with no read
  (fixed CPU work, 0.4 s, inside the helper's 1.5 s). The longest load on a real drive is not measured.
- The Satiator's behaviour after SYSRES under Aether (back to the switchboard image, or to the menu) is not measured.

## Credits

LikeAGFeld (the user) and Joe: the Three Dirty Dwarves XBAND port (val12), its hook sites, pad logic, cdgate and R1
fixes, reused here. R11: the switchboard, the lockstep wire and the hook pattern.
