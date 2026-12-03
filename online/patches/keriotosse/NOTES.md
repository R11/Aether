# Keriotosse! (Japan): four Saturns online (Aether Online, R11's lockstep)

Four consoles, one player each: console k's pad is P*k*. Built on **LikeAGFeld's Keriotosse XBAND port K10a**
(xbandpatcher, `keriotosse_k10a2.yaml`: Joe's K10 plus the atan2(0,0) fix; disc Track 01 md5
`d0fc4bbcf3741c69739ef2a160dfa4fd`), plus the user's **K11 R1 fix** (xbandpatcher 33210b3, see "GAME5 lightning").
The lockstep wire and the hook pattern are **R11's** (switchboard,
`patches/guardian-heroes`, `notes/design.md` "Lockstep sessions").

## Build

```sh
./build.sh                                   # build/hook.bin, R11's switchboard-build image (SaturnSDK GCC 9.3.0)
python test_hook.py                          # pure logic vs the helper's encoders, with mutants (Docker gcc)
python mkker4.py "K10A.cue" OUT --switchboard SWITCHBOARD_CHECKOUT --image switchboard.bin   # OUT/SBKER4/
```

`mkker4.py` changes only `/KERI/0` (same size, same extent), the title in `GAMEINFO.BIN` (`KERIOTOSSE 4P`), then runs
R11's `mkdisc.py --mailbox 060F3BFC` for `XBAND/XBAND.BIN`. It refuses any other Track 01.

## What it hooks, and why

K10a's three kernel pool words now point at the hook (`/KERI/0` kernel image): 0x060040A4 (first kernel call,
was 0x060F9384), 0x060042E0 (main-loop slIntFunction, 0x060F93C8), 0x060042FC (module dispatch, 0x060F9468).
Everything else is K10a's, unchanged: `ker_logic.h`, `ker_patches.h` (orig-verified RAM patches of MENU, STORY,
GAME1-9), `ker_cdda.h`, `ker_asm.S`, `ker_abi.h` are copied verbatim from `direct-k10/glue/ports/keriotosse`, plus
K11's two GAME5 entries and `ker_g5_rand` under `-DKER_R1_FIX`.

| K10a (XBAND, 2 consoles) | Here (lockstep, 1-4 consoles) |
|---|---|
| xbp glue + XBLIBNET exchange, once per hooked slSynch | `ls_step()` once per hooked slSynch: this console's pad up, this run's bundle in (R11's wire, 2-byte pads) |
| P1/P3 on DIAL, P2/P4 on WAIT | seat k (console k, its first valid pad) is P*k*; seats past the session, or absent at run 0, are CPU players |
| DIAL's RNG and flag byte adopted at bring-up | RNG = the helper's session seed; flag byte \|= 0x20 (CHEK sets 0x80 and clears 0x40 on every console: CHEK 0x0601D0D0, unconditional) |
| load barriers (H9 trampoline) | none: a slower load only makes the others wait at the next step |
| XBVBLTask on the VBL vector | V-Blank-IN chained (K10a's synthetic-RTE ISR): drains the UART every field, sends an old run every 30 fields while loading |
| post-match Main Menu / pause Quit -> XBAND OS | the same exits (every console does SMPC SYSRES at that run, back to its switchboard); a player's A+B+C+Start is R11's leave (below) |

- **Saves:** none online (K10's own rule): each MENU entry copies MENU's 92-byte defaults (0x0603F94C) over the
  record; flag 0x20 keeps both writers from running. No backup RAM access online.
- **Mailbox 0x060F3BF8/0x060F3BFC** (session seed, START seed `4C53 <seats> 02`). K10a's stub zeroes
  0x060EF000-0x060F3C00 after its copies (its zero table, measured from the K10a disc); mkker4 cuts 16 bytes off that
  entry. The default 0x06005FFC lies inside the kernel load (0x06004000-0x060170E8). The hook reads both words in
  the kernel's first call and clears them.
- **Stub data:** the K10a stub copied the frontend's dial strings into the old glue's buffer at 0x060FA9A0 (inside
  the hook now); mkker4 sets its rebase flag to 0.
- **Hook memory:** 0x060F6000-0x060F8244 (code, data, bss, shipped as zeros), inside K10a's glue segment
  (0x060F6000-0x060FB790; the stub zeroes from 0x060FB790, so `hook.ld` asserts the end).
- **Leaving (R11's leave, switchboard becbe1f):** St A C B held together in one field of this console's own pad
  (`k4_field`, judged in the VBL and at each step) sets `L.leave`, and from then on every A4 packet says LEAD 0x80 (`ls_wire.h` LS_LEAVING, as R11's lsnet.h).
  R11's helper idles that pad from that packet on, so the press never reaches a bundle; the host's leave ends the game
  for everyone (every console stops at one frame and takes the helper's RESET), anyone else's takes only that console
  out (RESET) and the others play on with an idle pad in its seat. A step's pad never carries all four unless we are
  leaving (`k4_step_pad`): presses from different fields since the last step (a load, a slow frame) are OR'ed into it,
  and on the previous disc a bundle pad holding all four, from a guest, reset every console at one run (rig below; the
  path in the game is not located, the kernel's own combo is gated). The hook no longer ends anything on a bundle's pads
  (P1's A+B+C+Start once reset every console itself). The game's own A+B+C+Start reset stays gated off online
  (K10a's `ker_kernel_online` 0x06004448 -> `ker_zero8`, xbandpatcher glue/ports/keriotosse NOTES "Pads, kernel
  blanking function").
- **Session end:** the helper's RESET (LEAD 0x40 says we take it: a leave, a switch, a restart), K10a's post-match Main
  Menu / pause Quit, or carrier lost while waiting: SYSRES. R11's helper sees the last two as the line going, not as
  a leave.
- **D24/D25:** every game routine is called through a volatile pointer; every entry saves MACH/MACL; built with
  `-mhitachi`.

## GAME5 lightning (K11's R1 fix)

GAME5 registers a V-blank function, 0x06022478, that runs a lightning flash. Every 30 VBLs it draws `slRandom`
(0x06012270), whose state 0x060FFF3C is the lockstep RNG and the check word (xbandpatcher
docs/ports/keriotosse-d28-audit.md section 4). The lockstep wait makes the number of VBLs per step differ between
consoles, so the draws land on different steps and the consoles fork. K11 (xbandpatcher 33210b3, the d28 audit's fix B)
points the hook's two `slRandom` pool words, 0x0602260C (loader 0x060225C0) and 0x060226D0 (loader 0x06022670), at
`ker_g5_rand`. That is the same LCG and return shaping on a private word (`ker_g5_seed`), with no call and MACL kept,
so only lockstep code draws the RNG. Ported as K11 has it: two `ker_game5_online` entries and `ker_asm.S`
`ker_g5_rand`, both behind `-DKER_R1_FIX` (Makefile, both rules). The lightning and thunder still run per VBL on
each console, at different moments on each. That is cosmetic: the flash state 0x06048AD8..0x06048AE8 has no reader
outside the hook (audit 4.1).

GAME5 is reachable online: K10a's `ker_menu_always` makes MENU's stage select read 5 for the unlock byte
(0x06020B0E), so VS offers 8 stages and Up x4 from the first stage is GAME5 (MENU 0x06020AE8 returns the stage,
module index = stage + 11).

## Evidence

- `test_hook.py`: R1Fix cases: the GAME5 table holds both redirects with orig 0x06012270; the Makefile builds both
  objects with the flag; `ker_g5_rand` in build/hook.lst has no jsr/bsr/jmp/braf/bsrf/trapa, no MACH/GBR, MACL
  saved then restored, the state word `_ker_g5_seed`, not 0x060FFF3C; with `KER4_K10A`, both pool words read
  0x06012270 on the K10a disc and each has exactly one mov.l @(disp,PC) loader in GAME5.BIN (all 267,120 halfwords).
  7 mutants (an entry dropped, a wrong orig, the asm rule without the flag, MACL not restored, a call, the unfixed
  image, a wrong loader) each fail a case. 19 tests in all.
- `test_hook.py`: 10 logic cases (bundles, spans, rate, reset, bad packets, packets vs `ls_up`, send rule, seed,
  local pad, pad map, leave, step pad) against `sbhelper.py`'s own encoders; 17 mutants, each fails its case. `leave`: St A C B in
  one field says LEAD 0x80 (parsed by the helper's LsUpParser), sticky, the pad unchanged; the four in four fields, or
  three of them, do not; before the rate no LEAD byte, after it the bit. `Leave`: ls_step has no end on a bundle's pads
  (its check fails on the old quit put back), and the VBL and the step both judge the field. `steppad`: four buttons
  OR'ed from different fields never go up together unless leaving. 22 tests in all.
  With `KER4_DISC`/`KER4_K10A`/`KER4_SWB` set it also checks the built disc's layout and that mkker4 refuses a
  /KERI/0 that is not K10a's.
- Emulator rig (2026-12-02; not in this folder): four Windows modem-kit Beetle consoles booting this disc cold, each
  switchboard dialling its own Aether sbhelper (session file, P1-P4, pad 2; the kit's modeled CONNECT; bytes into
  each Saturn paced at 16 per 2 emulated fields at 14400 baud spacing). Every switchboard launched the game and every
  hook took the mailbox (session from frame 1287-1289); VS select, then a four-fighter GAME1 match; 0 desyncs (the
  host's RNG hash compare) and the same bundle digest on all four helpers to bundles 0-3599; 0 rx errors, 0
  go-backs. P1 holding A+B+C+Start: all four consoles reset at the same run (0x42D; the helper of that date) and came back to the switchboard.
  An earlier run without the rig's pacing (the helper paces by wall time; the rig ran at 0.4x real time) overran
  the kit's 16-byte FIFO 1,000-2,000 times per console and logged desyncs: the 8-bit check let corrupted bundles
  through. On a real line the helper's pacing keeps the FIFO from overrunning; not measured on hardware.
- GAME5, four consoles (2026-12-02, the same rig, the 7926 front end md5 cffa24de, P1 picks stage 5 with Up x4 then A;
  the rig in the agent's scratch, not in this folder):
  - **Without the fix** (match 59224F10): all four entered GAME5 at run 535. The host's hash compare logged
    653 desyncs, the first at lockstep frame 620 (seat 2's hash differed from the other three). The lockstep RNG,
    sampled at each run's first field, differed between consoles on 2,571 of 4,008 GAME5 runs. The hook's
    VBL counter 0x06048AE4 differed on 3,924 of them.
  - **With the fix** (match 5E9B64AE): all four entered GAME5 at run 551 (field ~3,345) and played 4,971 runs there, to field
    14,000. 0 desyncs, the same bundle digest on all four helpers (bundles 0-5399), and the lockstep RNG equal on
    every run. 0 rx errors, 0 go-backs. The hook's VBL counter still differed on 4,618 of 4,971 runs (the phase
    difference is still there). `ker_g5_seed` moved 339 times on console 1 and differed between consoles on
    443 runs, so the lightning drew its private word and stayed out of the check.
  - Fixed disc, the other checks: VS GAME1 for 10,000 fields with 0 desyncs and the same digest on all four helpers
    (bundles 0-3599). P1's A+B+C+Start: P1's console reset at the quit run and the helper ended the session for
    the other three. The unfixed disc behaves the same on the current helper.
- R11's leave, with R11's UNMODIFIED helper (switchboard becbe1f `helper/`, `git archive`, sbhelper.py md5
  0ea7aca3041906667845a2e7bf3625f2; its ROOM_GAMES has KERIOTOSSE 4P as a 4-seat lockstep game), 2026-12-03: four
  modem-kit Beetle consoles boot the scrubbed disc (mkpatches --scrub: Track 01 md5 d0f0b50c8184f55c6fed0c7e67ba3ec0,
  match A7EE8FB3) cold on the 7926 front end (422d699), SAT1 makes the room and picks the game, the others join, SAT1
  starts (the rig `leave/rigleave.py`, in the agent's scratch). A press is A+B+C+Start held 30 fields from 3,000
  fields after the hook armed, in a match (screenshots). 0 UART overruns on every console in every run.
  - Guest leaves alone: SAT2's hook set its leave at run 781; its helper "pressed A+B+C+Start at run 780: leaving",
    "our player leaves; the others play on", RESET; SAT2 reset 13 fields after its leave flag and its front end dialled
    again. The host played seat 2 as an idle pad ("left at frame 784"); SAT1, SAT3 and SAT4 played on to runs
    2592-2599, the same bundle digest on all three helpers at 600/1200/1800/2400, 0 desyncs (the host's hash compare).
  - Host ends for all: SAT1's leave at run 789 (its helper: pressed at run 788); "the host, ends the game for everyone", "every console stops at frame
    796", "every console is at frame 796 after 0.52 s", all four consoles reset at run 796 and dialled again; every
    helper "left its game for the room: room, seat and lobby held 240 s".
  - Line drop: SAT3's DCD low and its call closed (MODELED): its hook reset 20 fields later (carrier lost while
    waiting) and its front end dialled again; the host played seat 3 as an idle pad from frame 790, the other three
    played on to runs 2550-2553, digests equal, 0 desyncs.
  - The same three on the build before the step-pad rule (E71CB224, scrubbed and unscrubbed): the same outcomes. In the host run one console's
    emulator stalled 1.5 s of wall time (the shared PC) and its helper left at run 710 ("our Saturn silent 1.5 s");
    the other three stopped at frame 797 and reset as above.
  - Before (A/B, the previous disc 5E9B64AE on the same helper): SAT2's A+B+C+Start said nothing to its helper; the
    pad went into the bundles, and all four consoles reset at run 856 by themselves with no stop frame: each helper
    saw its Saturn go and gave the seats up ("seats given up [2, 3, 4]"), and no "back to the room".

## Open

- Real hardware: not run.
- "Only one Saturn left ends the game" needs the helper to send RESET to the last console (it does not yet).
- The Satiator's behaviour after SYSRES under Aether (back to the switchboard image, or to the menu) is not measured.
