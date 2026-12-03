# XBAND builds behind the Aether front end (relay discs)

The XBAND builds of Die Hard Arcade (H8), Winter Heat (W17), Gungriffon II (G5) and WarCraft II (RC2) boot our
Aether front end (`online/front`, R11's switchboard restyled) where XBAND OS used to be. The game, its XBAND port and
Sega's network library (XBLIBNET, dispatch lib+0x80) run unchanged; the call goes through the Aether helper's relay.
The front end and the launch it does are **R11's** (switchboard `xos_launch.c`, `notes/h7-handover.md`); the XBAND
builds of H8, W17 and G5 are **eaudunord's**.

## Build

```sh
python mkrelay.py "Die Hard XBAND H8.cue" OUT --switchboard SWITCHBOARD_CHECKOUT    # OUT/<the list's folder>/
python mkrelay.py --check OUT.cue SRC.cue --switchboard SWITCHBOARD_CHECKOUT        # read-back only
```

Takes only a Track 01 the games list (`online/games/aether_online_games.json`) names as a relay build. R11's
`mkdisc.py` (unmodified, `--image` only, as his `mkonline.py` does for a relay disc) writes the front end and its
payload (the disc's own XBLIBNET, game IP and FLD_KNL) over `XBAND/XBAND.BIN`'s extent; then the read-back R1-R7
(`mkrelay.py` docstring). On the source disc itself R1, R2 and R5 go RED.

## What XBAND OS did at game start, and what replaces it

| XBAND OS (H7 XBAND.BIN 0x06027904 / 0x060A34EC) | Here |
|---|---|
| boot: LOADER `0` loads XBAND.BIN to 0x06006000 | the same LOADER loads the front end from the same file |
| dial, PPP/TCP exchange with the peer's XBAND OS (names, seed, versus screen) | the front end calls the helper (7926), the room is made on the helper, START gives the role (master = the helper's pick) and seed; the two front ends agree over the relay (role, seed, names, match id) |
| the opponent's address / the route `#1nn#` | none needed: each console's call ends at its own helper; the helpers relay the bytes |
| XBLIBNET at 0x06002F00, the 0x80-byte record (+0x00 seed, +0x04 GameID, +0x1C redial string on the master, +0x20/+0x24 names, +0x28 = 2 network game, +0x29 master, +0x2A hang up, +0x2B redials, +0x2C init string), entries 1..n of the dispatch table stubbed | `xos_build_record` writes the same record from the disc's own XBLIBNET; the redial/init strings at 0x002E2F80/0x002E2E00 (XBAND OS's heap) dial the helper again |
| SCU masked, vectors 0x40-0x42/0x4D and 4..31 cleared, UART left online | the same (`xos_launch`) |
| IP to 0x06002000, BIOS IP copies, 0x06000CCC boot dir (track, dir FID), FLD_KNL to 0x00200000, `jsr 0x06002100` | the same |

What each build reads from the record (measured from the discs: `/RALLY/0` or `/GAME2/0`, the file FLD_KNL loads to
0x06009000): H8 and W17 have H7's stub head byte for byte (one literal 0x06002F00: the 0x80-byte save); RC2 is an xbp
`stub_loader` (reads +0x1C/+0x20/+0x24/+0x28/+0x2C); G5 has its own 64 KB first file with literals into
0x06002F00/08/24/54/58/5C/74/78. All four took the front end's record on the rig.

## Evidence (emulator rig, 2026-12-02; the rig is not in this folder)

Two modem-kit Beetle consoles booting the relay disc cold; each front end dials, the rig gives the kit's modelled
CONNECT and pipes the UART to that console's own Aether sbhelper (bytes in at 16 per 2 fields, 14400-baud spacing,
16-byte RX FIFO); the helpers meet on a local matchmaker; SAT1 makes the room and picks the game through its helper's
companion page, SAT2 joins, SAT1 starts. Gate: both helpers begin the relay and never end it, 0 UART overruns, traffic
both ways in every 600-field window of the run's second half; screenshots every 600 fields.

| disc | runs (fields) | gate | reached, the same on both screens |
|---|---|---|---|
| DIE HARD XBAND H8 | 1 (16,000) | GREEN, 0 overruns, 26 KB each way | the game's NEGOTIATING, a two-player stage, a continue, the next area |
| WINTER HEAT XBAND W17 | 5 (12,000-16,000) | 3 GREEN; 2 RED on overruns only (55 + 81 in one run, 2 at the game's negotiation in another) | Speed Skiing 1P vs 2P; in one run a race to the finish (the same times and speeds on both) and the next event (Ski Jumping); the others wait at SET or FLYING for the rig's pad script |
| GUNGRIFFON II XBAND G5 | 1 (16,000) | GREEN, 0 overruns, 62 KB each way | menus, then versus battles, round timers running |
| WARCRAFT II XBAND (RC2) | 3 (13,000-16,000) | 2 GREEN; 1 RED on 4 overruns (slave, while loading, before the lobby) | the game's network lobby ("Waiting for host to start" on the slave); with the host's Start Game: SYNCHRONIZING WITH OPPONENT, then the map |

Every run: both helpers began the relay and kept it to the end, traffic both ways in every late window. W17 sends
14 B every 2 fields each way in play (4,200 B per 600 fields): 87% of the rig's 16 B per 2 fields, about 66% of the
helper's pacing on a real line (16 B per 1.5 fields).

Negative control (H8): SAT2's call cut 3,000 fields after GO: RED (both relays held, then ended: "the game did not
call back"; 5 overruns), and the game put up its own error screen (DIE HARD H8, ERROR FFFFFE66).

## Open

- Real hardware: not run.
- XBAND/XBAND.DAT, XBAND/DRAMDB.BIN, GAMEINFO.BIN and the XBAND OS route strings stay on the disc, unread by the front
  end; the disc is made on the user's machine from the user's own XBAND build, and nothing of Sega's is in this folder.
- Quit / game over: each build's way back to XBAND OS (SYS_Exit's IP check and run) now boots the disc's IP, LOADER,
  and so the front end; not measured on the rig.
- The relay's call-back: the master's redial string dials the helper (ATS91=15S92=15DT7926 in the rig's modem log);
  the rig cannot drop carrier, so a game's redial after a carrier loss is not measured.
- UART overruns (W17, RC2): the 16-byte FIFO overflowed in 3 of 10 runs, at negotiation or loading (where known), and the games
  carried on in step (how they recovered is not measured). Inferred, not measured: a relay delivers bytes that were in flight when a
  console starts a load, more than a direct modem call has; the rig's down-pace is also tighter than the helper's.
- The rig's pace is not real time; the helper paces by wall time on a real line.
