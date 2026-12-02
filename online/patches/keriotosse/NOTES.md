# Keriotosse! (Japan): four Saturns online (Aether Online, R11's lockstep)

Four consoles, one player each: console k's pad is P*k*. Built on **LikeAGFeld's Keriotosse XBAND port K10a**
(xbandpatcher, `keriotosse_k10a2.yaml`: Joe's K10 plus the atan2(0,0) fix; disc Track 01 md5
`d0fc4bbcf3741c69739ef2a160dfa4fd`). The lockstep wire and the hook pattern are **R11's** (switchboard,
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
GAME1-9), `ker_cdda.h`, `ker_asm.S`, `ker_abi.h` are copied verbatim from `direct-k10/glue/ports/keriotosse`.

| K10a (XBAND, 2 consoles) | Here (lockstep, 1-4 consoles) |
|---|---|
| xbp glue + XBLIBNET exchange, once per hooked slSynch | `ls_step()` once per hooked slSynch: this console's pad up, this run's bundle in (R11's wire, 2-byte pads) |
| P1/P3 on DIAL, P2/P4 on WAIT | seat k (console k, its first valid pad) is P*k*; seats past the session, or absent at run 0, are CPU players |
| DIAL's RNG and flag byte adopted at bring-up | RNG = the helper's session seed; flag byte \|= 0x20 (CHEK sets 0x80 and clears 0x40 on every console: CHEK 0x0601D0D0, unconditional) |
| load barriers (H9 trampoline) | none: a slower load only makes the others wait at the next step |
| XBVBLTask on the VBL vector | V-Blank-IN chained (K10a's synthetic-RTE ISR): drains the UART every field, sends an old run every 30 fields while loading |
| post-match Main Menu / pause Quit -> XBAND OS | the same exits, and P1's A+B+C+Start in a bundle: every console does SMPC SYSRES at that run (back to its switchboard) |

- **Saves:** none online (K10's own rule): each MENU entry copies MENU's 92-byte defaults (0x0603F94C) over the
  record; flag 0x20 keeps both writers from running. No backup RAM access online.
- **Mailbox 0x060F3BF8/0x060F3BFC** (session seed, START seed `4C53 <seats> 02`). K10a's stub zeroes
  0x060EF000-0x060F3C00 after its copies (its zero table, measured from the K10a disc); mkker4 cuts 16 bytes off that
  entry. The default 0x06005FFC lies inside the kernel load (0x06004000-0x060170E8). The hook reads both words in
  the kernel's first call and clears them.
- **Stub data:** the K10a stub copied the frontend's dial strings into the old glue's buffer at 0x060FA9A0 (inside
  the hook now); mkker4 sets its rebase flag to 0.
- **Hook memory:** 0x060F6000-0x060F81E8 (code, data, bss, shipped as zeros), inside K10a's glue segment
  (0x060F6000-0x060FB790; the stub zeroes from 0x060FB790, so `hook.ld` asserts the end).
- **Session end:** P1's A+B+C+Start (the room creator takes seat 1; the hook has no other notion of "host"), the
  helper's RESET (LEAD 0x40 says we take it), or carrier lost while waiting: SYSRES.
- **D24/D25:** every game routine is called through a volatile pointer; every entry saves MACH/MACL; built with
  `-mhitachi`.

## Evidence

- `test_hook.py`: 10 logic cases (bundles, spans, rate, reset, bad packets, packets vs `ls_up`, send rule, seed,
  local pad, pad map, quit) against `sbhelper.py`'s own encoders; 12 mutants, each fails its case.
  With `KER4_DISC`/`KER4_K10A`/`KER4_SWB` set it also checks the built disc's layout and that mkker4 refuses a
  /KERI/0 that is not K10a's.
- Emulator rig (2026-12-02; not in this folder): four Windows modem-kit Beetle consoles booting this disc cold, each
  switchboard dialling its own Aether sbhelper (session file, P1-P4, pad 2; the kit's modeled CONNECT; bytes into
  each Saturn paced at 16 per 2 emulated fields at 14400 baud spacing). Every switchboard launched the game and every
  hook took the mailbox (session from frame 1287-1289); VS select, then a four-fighter GAME1 match; 0 desyncs (the
  host's RNG hash compare) and the same bundle digest on all four helpers to bundles 0-3599; 0 rx errors, 0
  go-backs. P1 holding A+B+C+Start: all four consoles reset at the same run (0x42D) and came back to the switchboard.
  An earlier run without the rig's pacing (the helper paces by wall time; the rig ran at 0.4x real time) overran
  the kit's 16-byte FIFO 1,000-2,000 times per console and logged desyncs: the 8-bit check let corrupted bundles
  through. On a real line the helper's pacing keeps the FIFO from overrunning; not measured on hardware.

## Open

- Real hardware: not run.
- GAME5's VBL-registered lightning hook draws slRandom per VBL (K11's R1 finding); K10a, and so this disc, does not
  carry K11's fix. A four-console GAME5 can desync.
- "Only one Saturn left ends the game" needs the helper to send RESET to the last console (it does not yet).
- The Satiator's behaviour after SYSRES under Aether (back to the switchboard image, or to the menu) is not measured.
