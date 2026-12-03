# R11's lockstep Die Hard Arcade and Winter Heat on the Aether front end

Aether Online plays **R11's** lockstep ports of Die Hard Arcade (`DIE HARD ARCADE 2P`, his SBDHL) and Winter Heat
(`WINTER HEAT 4P`, his SBWH4) in place of eaudunord's XBAND relay builds (H8, W17), as R11's own switchboard did (his
`9bde8da`, merged in `56618c7`: the relay discs SBDH and SBWHEAT retired for these). The hooks, the disc layouts and
the tools that make the discs are R11's (switchboard `patches/die-hard`, `patches/winter-heat`, `patches/common`,
`mkonline.py`, `mkdisc.py`), unmodified; the only change is our front end (`online/front`) in place of his switchboard
image, as for Saturn Bomberman. No change was needed to work with our helper. His NOTES.md in each patch folder
describe the hooks, the game facts and his own measurements.

## Build

```sh
python mkr11.py SWITCHBOARD_CHECKOUT online/front/build/switchboard.bin H2H_LIB OUT \
    --dh "Die Hard Arcade (USA).cue" --wh "Winter Heat (USA).cue"          # OUT/online/SBDHL/, OUT/online/SBWH4/
```

- SWITCHBOARD_CHECKOUT: R11's switchboard at `6b8b0e6` (main after `56618c7`; the hooks on `patches/common/lsnet.h`).
  `mkr11.py` builds both hooks in his toolchain image (`switchboard-build`, his `patches/common/hook.mk`) and refuses
  any other bytes: die-hard `0fa8f7603b12fab7ccd1828e2e12bb30`, winter-heat `7ba95d6972aaca64f60cd1e770021057`. His
  `mkonline.py` REF_IMAGES still name the 2026-11-27 kit's hooks (before `lsnet.h`), so they are not the check here.
- Front end: `online/front` at `eeaa35f`, `switchboard.bin` md5 `cffa24de9096fee5a43523368cb8f35e` (the image the
  Bomberman and relay patches were made with; rebuilt from HEAD it is the same bytes).
- H2H_LIB: Sega's XBAND H2H library files (LOADER.BIN, FLD_KNL.BIN, XBLIBUS.BIN, XBAND.BIN, DRAMDB.BIN, XBAND.DAT,
  GAMEINFO.BIN, XBMAP.BIN), the md5s in R11's `docs/patch-your-own.md` and in `mkr11.py`. Sega's, never committed.
- Sources: Die Hard Arcade (USA) MK-81057 V1.001, Track 01 md5 `cf92e7e4283e4b00a74855d5ec98a35f`; Winter Heat (USA)
  MK-81129 V1.001, Track 01 md5 `3a10f37b8fec880a0981868242809b28` (the images R11's tools require; Redump).
- Then `tools/omsat/mkpatches.py make --scrub` (XBAND.DAT, DRAMDB.BIN and 282 sectors no file uses zeroed: the patch
  carries no XBAND interface). The rig ran the scrubbed discs.

| | DIE HARD ARCADE 2P | WINTER HEAT 4P |
|---|---|---|
| match id (read as the helper reads it) | CB20CFE2 | 67FB02E0 |
| Track 01 md5, built / scrubbed | c9f4d62f... / e4812521999ea72f4fc97054157f3655 | b600a600... / e4a9aaf4aa600c4604fbf8b612939713 |
| scrubbed Track 01 (CRC32, size) | 3145A67C, 68,685,456 B | 4BB4463B, 60,051,264 B |
| seats / per Saturn | 2 / 1 | 4 / 1 |
| our helper (online/sbhelper) | ROOM_GAMES: 2 lockstep seats, 2-byte pads, delay 6; TITLE_START | 4 seats, the same; TITLE_START |

The match id is the CRC of the game's own files (the hook lives in the game's IP), not of the front end: these discs
play against R11's own `6b8b0e6` discs. His older (17f87e0) hooks gave 90BFC757 / 1242C543.

## Emulator rig (2026-12-02/03; the rig is scratch, not in this folder)

N Windows modem-kit Beetle consoles boot the scrubbed disc cold; each front end dials 7926, the rig gives the kit's
modelled CONNECT and pipes the UART to that console's own Aether sbhelper (`2b757c6`; bytes in at 16 per 2 fields,
14400-baud spacing, 16-byte RX FIFO); the helpers meet on a local matchmaker; SAT1 makes the room and picks the game
through its helper's companion page, the others join, SAT1 starts. Pads: R11's `rig/dh2.py` and `rig/whplay.py`
scripts, by emulated field. Witnesses: the host helper's desync count (its compare of every hook's game-state hash),
the bundle digests every 600 frames on every helper, screenshots. MODELED: the dial and carrier, the line (loopback),
the matchmaker. The PC was shared with other rigs: consoles ran at 6-23 fields/s, not 60.

DIE HARD ARCADE 2P, 2 consoles (its maximum: 2 seats):

| run | result |
|---|---|
| long, 26,000 fields per console | GREEN: both players in a co-op stage, the same screens; host desyncs 0 over runs 0-12,842; bundle digests equal on both helpers at all 21 checkpoints (0-12,599: 735080ff6ff86d91); 0 bad packets; kit FIFO overruns 74 / 53, rx errors 3 / 3, recovered by the helper's go-backs (5 / 8) |
| desync self-test: SAT2's RNG (0x060A0840) + 0x1234 at run 1,500 | RED, as it must be: host desyncs 2, the first at frame 1,500 |
| quit: SAT1's companion `end` at run 2,856 | GREEN: both helpers "the host ended the game; our Saturn's hook resets the console at run 2855", both consoles reset and back on the Aether front end |
| seat drop: SAT2's call cut and console stopped at run 2,149 | GREEN: host "only one Saturn is left playing; our Saturn's hook resets the console at run 2145", SAT1 back on the front end; 0 desyncs |

WINTER HEAT 4P, 4 consoles (its maximum: 4 seats, players 1-4 on a six-player tap's first four connectors):

| run | result |
|---|---|
| long, 20,000 fields per console | GREEN: 11 EVENT HEAT with four players: Speed Skiing heats 1P/2P then 3P/4P, Ski Jumping, the same screens; host desyncs 0 over runs 0-7,827; bundle digests equal on all four helpers at all 13 checkpoints (0-7,799: 40f2f11a3e08cb87); 0 bad packets; kit FIFO overruns 767-1,322 per console, rx errors 20-30, recovered by 9 go-backs each |
| desync self-test (2 consoles): SAT2's slRandom state (0x060FFF3C) + 0x1234 at run 1,500 | RED, as it must be: host desyncs 77, the first at frame 1,500 |
| quit: SAT1's companion `end` at run 1,645 (Speed Skiing) | GREEN: all four helpers "the host ended the game; our Saturn's hook resets the console" (runs 1,637-1,644), all four consoles reset and back on the Aether front end; 0 desyncs |
| seat drop: SAT4's call cut and console stopped at run 1,383 | GREEN: host "seat 4 (SAT4): left ... it plays on as an idle pad", seats given up [4]; the other three played on to run 2,541 (Speed Skiing 1P/2P racing on their screens), host desyncs 0, digests equal on the three helpers (0-2,399) |

After a reset the front end comes back and waits to dial again; the kit models no carrier loss, so its modem stays
"connected" and the redial is not exercised on the rig.

## Open

- Real hardware: not run (Beetle only, here and in R11's notes).
- Inherited from R11's notes: Die Hard pins the area code to US (a JP- or EU-set console not run); a CD read failure in
  a session leaves for the CD player as on the stock disc; Winter Heat's MiSTer stopped twice on a black screen in a
  load between heats (Beetle never did); Winter Heat's bobsled heap words.
- Kit FIFO overruns on the rig grow with four slow consoles; the helper's go-back recovered every one (0 desyncs). On a
  real line the helper paces by wall time; not measured on hardware.
- Winter Heat: events past Ski Jumping were not reached on this rig (R11's Beetle runs reached downhill, short track, skeleton, slalom and aerial's intro).

## Credits

R11 (Rudger): the Die Hard Arcade and Winter Heat lockstep ports (hooks, disc layouts, mkonline/mkdisc), the switchboard
front end ours restyles, and the lockstep wire.
