# WarCraft II (USA): two Saturns online (Aether Online, R11's lockstep)

Two consoles, one player each, as in Joe's XBAND build. Built on **Joe's and LikeAGFeld's WarCraft II XBAND port RC2**
(xbandpatcher `ba6dc0b`, `games/warcraft2.yaml`, `glue/ports/warcraft2`; disc Track 1 md5
`5c03a0c3748e338d2cadc5173dd3dbe6`, the games list's RC2, built at `W:\xbp_wc2_rc2\out`). The card's
`WarCraft II XBAND RC1` folder is an earlier build (`55f01ab`), not RC2. The lockstep wire and the hook pattern are
**R11's** (switchboard, `notes/design.md` "Lockstep sessions"); the UART, reset and wait code follow our
three-dirty-dwarves hook.

## Build

```sh
./build.sh                                   # build/lib.bin, R11's switchboard-build image (SaturnSDK GCC)
python test_hook.py                          # pure logic vs the helper's own code, with mutants (Docker gcc)
python mkwc2.py RC2.cue OUT --switchboard SWITCHBOARD_CHECKOUT --image online/front/build/switchboard.bin   # OUT/SBWC2/
WC2_DISC=OUT/SBWC2/*.cue WC2_RC2=RC2.cue WC2_SWB=SWITCHBOARD_CHECKOUT python -m unittest test_hook.Layout
```

`mkwc2.py` refuses any Track 1 but RC2's, checks /RALLY/0's md5, stub words, copy and zero tables and the library
segment's md5 before changing anything, and changes only /RALLY/0 (the library segment and one zero-table entry, same
size) and GAMEINFO (title `WARCRAFT II 2P`, text), then runs R11's `mkdisc.py --mailbox 002E5DBC`.

## What changes, and why: the library, not the game

RC2 needs no game hook for this: Joe's glue reaches the network only through XBLIBNET's dispatch table at lib + 0x80
(`glue/xband_api.h`, R29), and every network step it takes is one XBExchangeGameData: the bring-up barriers, the
setup handshake, load barriers, port syncs, keepalives, the exit protocol and WarCraft II's own message stream (8-byte
slices, `wc2_net.h`). So `lib.c` takes XBLIBNET's place (the 0x21B0 bytes the stub copies to 0x002D0200) and answers
the same calls over R11's wire. The game, the port and the glue are byte for byte RC2's: Joe's game logic, his desync
checks (tag, echo and check word on every exchange; `wc2_desync.h`), his halter and his quit are all unchanged.

| XBLIBNET call | here |
|---|---|
| XBInitXBAND | network game when the front end's mailbox holds a 2-seat transport START (`4C53 02 0C`); the seat comes from the bundles (the helper never sends a seat its own slot, so the one that changes is the other); else local (offline play). If the other console never shows (600 runs of bundles without it, or 3 minutes of fields), SYSRES: the glue's watchdog is not armed yet, so nothing else would end the wait |
| XBLocalIsMaster | seat 1 (the room's host) is DIAL |
| XBOpenSession(12, rate) | checks the size; the glue paces its own calls |
| XBExchangeGameData | our packet k goes up as run k's slot; the pair of exchange k - 8 comes back (gameDataQueueSize 8); before that, the pair of exchange 0, as XBLIBNET primes its queue with each side's first packet (glue/lockstep.c) |
| XBGetInfo | queue 8, packet size 12, counters; inside the library span as the glue checks |
| XBVBLTask | the 16-byte FIFO is read and the up packets drain once a field |
| XBCloseSession, XBHangupModem | after Close (the glue's quit, both consoles past its END barrier): R11's leave (below), then the helper's RESET, back to the front end; Hangup alone (the halter): DTR off, the screen stays |
| (every run) | 30 runs in a row with the other console's slot the helper's idle pad (zeros: the host gave up on that seat, "it plays on as an idle pad"): SYSRES. A live console's slot always has a kind, and a run the helper never got is replayed as the run before, never as zeros |

- **The wire (helper `LS_TRANSPORT`, 2b757c6).** A run carries a 12-byte slot: the packet's tag low byte (its
  sequence), pad_a, pad_b, kind (bit 7: NAK), info, check, and an ack (the next sequence expected from the other
  console). The width is the wire version in START's seed, so hooks with 1- or 2-byte pads never see it. The helper
  leaves a seat's own slot out of the bundles it sends it, so a bundle is 16 bytes: one FIFO window per run.
- **Nothing lost, repeated or reordered (`chan.h`).** R11's wire plays a run the helper never got as the run before,
  and a delay change repeats bundles; XBLIBNET's callers expect neither. Each console's packets are a numbered stream:
  the receiver takes the expected one only (a repeat is dropped); one ahead means one was lost on the way up, so it
  sets NAK until it comes, and the sender goes back to the ack; a sender that hears nothing goes back once its oldest
  unacked packet is twice the longest ack old (plus 8 runs).
- **No keepalive.** The helper's 1.5 s / 6 s "Saturn went quiet" rules arm only after a hook's first old-run
  keepalive (`LsFeed.keepalive`), and this library sends none, so WarCraft II's masked loads can last as long as the
  glue's own bounds allow. A reset console is seen by its helper through the call (a reset front end calls again).
- **Mailbox 0x002E5DB8/BC** (session seed, START seed): right above the glue's `_end` (0x002E5DB0), in RC2's LWRAM
  free tail (canary-checked intact through boot, a session and 6000 menu fields: warcraft2.yaml). mkwc2 starts the
  stub's zero entry for that tail 16 bytes later. Between the front end's write and XBInitXBAND only the stub, the
  1.BIN boot and the 2.BIN load run; the 2.BIN load ends at 0x002D0000 and the 0x06004008 clear at 0x002D00B0
  (warcraft2.yaml).
- **Library memory:** code and data 0x002D0200-0x002D132E (4,399 of RC2's 8,624 bytes; the stub restores the XOS
  header over the first 0x80, which the library never reads); the table at lib + 0x80; XBGetInfo's struct at
  lib + 0x200 and the receive count the glue's masked-load drain reads at lib + 0x226/0x227. Bss 0x002E6000-0x002E732C,
  in the stub-zeroed free tail. Rows are 16 bytes, so no index needs a multiply: `build.sh` refuses any multiply or
  MACH/MACL use in the compiler's assembly (Joe's glue may keep MACL across a call; built `-mhitachi` too).
- **Match id**: mkdisc's CRC over GAMEINFO, the IP, GAMEINFO's XBLIBNET.BIN and the game's first file /RALLY/0, which
  holds the library: it changes with every library build.
- **Watchers:** none (WarCraft II has no observer): a console that sees both seats change plays offline.

## Leaving (R11's leave, switchboard becbe1f)

R11's hooks say a player's A+B+C+Start as LEAD 0x80 on their up packets (lsnet.h LS_LEAVING); the helper then idles
that console's pad and ends the game: for everyone when that player is the host (one stop frame, every console reset,
"back to the room"), else for that console alone. A 12-byte slot holds no pad, so here it is LEAD alone: once the
glue's quit is done (XBCloseSession: A+B+C+Start, the pause menu's End Scenario or the Rematch prompt's Quit, all
exchanged by Joe's exit protocol, so both consoles are past its END barrier), `leave()` says LEAD 0x80 on every packet,
steps through the runs the helper still bundles (`run_leave`: the host's stop frame is reached at once), and waits for
the helper's RESET; the call gone or 720 fields without one (12 s; the host's helper waits at most LS_STOP_S, 8 s, for
the stop frame) is SYSRES as before. Never before the close: the helper idles a leaving console's slot, which would cut
the exchanged EXIT short. In a 2-seat game a guest's leave and the host's end the same way (Joe's quit takes both
consoles out). The game's own A+B+C+Start reset is already Joe's exchanged quit online (RC2's H-X shim on the
V-Blank-IN SYS_EXECDMP word and H-END; xbandpatcher glue/ports/warcraft2 NOTES), so no soft reset runs in a session.

**R11's unmodified helper cannot run this disc** (becbe1f, read from its code): LS_WIDTHS is (1, 2), its session file
refuses pad 12, and ROOM_GAMES has no WARCRAFT II 2P (a room starts it as relay). LS_TRANSPORT (2b757c6) is in the
Aether helper only. The rig below ran on the Aether helper, which carries R11's leave code (efcb58e).

## Evidence

Everything below is emulator-tier (Beetle, the modem kit's modelled 16550 and CONNECT); not run on hardware.

- `test_hook.py`: 10 cases against the helper's own code: its bundles, spans, rates and RESET into our parser; our up
  packets through its parser (A5, A6, A4 with LEAD 0x40, no hash at run % 4 == 0); the seat from the bundles (and a
  watcher); the channel (repeat, gap, NAK, ack, silent go-back, master first); and five two-console sessions through
  the helper's real `LsRelay` and `LsFeed` on one virtual clock, every pair checked on both consoles: clean (320
  exchanges, past the tag's low byte; 2.07 fields per exchange against the glue's 2), up packets lost, the delay raised
  and lowered (repeated bundles, pad frames left out), down bytes lost (the helper's go-back), and the other console
  leaving (seen within 30 runs, and never in the other sessions). The packets are the glue's shape, with stretches of
  the game's idle stream slices (zero padding) between random ones. One mutant per rule (23), each must fail a case. The leave case: no
  leave before the close in a 40-exchange session; the close says LEAD 0x80 (and 0x40) at once, steps every held
  bundle, the helper's own LsFeed takes it as leaving, nothing more goes until a bundle comes, then the next run
  with the bit. `Leave`: XBHangupModem after the close goes to leave(), which reads the UART (RESET), watches DCD and
  is bounded (its check fails with the old SYSRES put back).
- Layout (`test_hook.Layout`): against RC2, only the library segment, 8 bytes of the zero table and GAMEINFO's text
  changed; mkwc2 refuses RC2 with one bit changed. The built disc carries 7926 and no 199469.
- Emulator rig (scratch, not in this folder: `rigwc2.py`, adapted from xbfront/rigrelay.py and r11dh_wh/rigls.py): two
  modem-kit Beetle consoles booting the disc cold, each front end dialling 7926 to its own Aether sbhelper; SAT1 makes
  the room and picks WARCRAFT II 2P on its helper's companion API, SAT2 joins, SAT1 starts. Peeks every field: the
  library's state, the glue's `xb_g` (halted, phase, step). Bytes into each Saturn 16 every 2 fields at 14400 spacing.
  - The first build halted both consoles at step 29 with FD1A DETAIL 4 (SEED barrier, check words differ): its
    prefill returned each console's own packet as both sides, so the 'O' sync ended on a fake pair and WAIT adopted its
    own seed. The glue's header says XBLIBNET primes its queue with copies of each side's first packet; with that, the
    same point passes.
  - Lobby, 30,000 fields: both consoles in WarCraft II's network lobby (SAT1 the host's Custom Scenario, SAT2 "Waiting
    for host to start"), 12,777 exchanges each (one per 2 fields, the glue's pace), no halt, 0 UART overruns, 0 lost
    slots (rewinds 0, gaps 0); the helpers went back on the down line 1 and 6 times, recovered.
  - Play: SAT1 takes Start Game (C confirms), SYNCHRONIZING WITH OPPONENT, then the map on both, play to field 21,000
    (7,700 exchanges), no halt, 0 overruns in play.
  - Quit, both ways: SAT1's A+B+C+Start at field 18,237 (one run), SAT2's at 21,209 (another): Joe's exit protocol
    took both consoles to his quit (phase 9) within 60-90 fields, the library's Close then Hangup reset both (memory
    cleared), and both front ends re-attached to their helpers, back in the room ("SAT1 ended the game - back to the
    room"). The overruns these runs show are all after the quit press, in the reset's boot.
  - Line drop: the first drop run (before the idle rule) halted the survivor: its helper played the cut seat on as an
    idle pad (the 2-console last-seat reset did not fire: "seat 2 (SAT2): left ... it plays on as an idle pad") and
    Joe's stall watchdog halted SAT1 960 fields later (phase 15). With the idle rule (the final build, match id
    9173E2B8): SAT2's call cut and its console stopped at field 6,213 (551 exchanges into the lobby), SAT1 reset 60
    fields later, its front end re-attached ("ended (our Saturn re-attached)"), no halt, 0 overruns in play.
  - Final build (match id 9173E2B8), play and quit: lobby, Start Game, SYNCHRONIZING, the map on both, play to SAT1's
    A+B+C+Start at field 10,773 (2,741 exchanges): both consoles reset at 10,896 / 10,908, no halt, 0 overruns in play.
  - Builds: the 30,000-field lobby run and the first SAT1 quit used the build with the prefill fix; the SAT2-quit run
    added the seat handshake's bound; the drop run and the play-and-quit run above are the final build (adds the idle
    rule).
  - Rig options: `--tolerant` (R11's: helpers with 10x silence limits) only on the SAT2-quit run, after a run on a
    starved PC lost SAT2's helper to "silent 3 s" before its game booted.
- R11's leave (2026-12-03, the Aether helper at efcb58e, which has R11's leave; R11's own cannot run this disc, above):
  two consoles boot the scrubbed disc (mkpatches --scrub: Track 01 md5 51201ea030a8402c8392c9684778d361, match
  F3F51529, was 9173E2B8) cold on the 7926 front end (422d699), room start, play to 7,500 fields after the library went
  active, then a console holds A+B+C+Start (the rig `leave/rigwc2leave.py`, in the agent's scratch; the modem kit's
  worker takes the helper's hang-up as DCD low).
  - The host's press (SAT1, field 10,881): Joe's exit protocol, then both libraries' leave (fields 10,937 / 10,990, run
    2780); SAT1's helper "the host, ends the game for everyone", every console at the stop frame within 0.7 s; both
    consoles reset 20-21 fields after their leave (the helper's RESET, not the 720-field bound), every helper "left
    its game for the room", and both front ends dialled again into the room. No halt, 0 UART overruns in play.
  - The guest's press (SAT2, field 10,801): the same, its helper "our player leaves", SAT1's "the host, ends the game";
    both reset 20-24 fields after their leave and dialled again. No halt, 0 UART overruns in play.
  - The library's VBL count went on after the close (it ticked through the wait), so the 720-field bound is 12 s.
  - Line drop (SAT2's call cut and its emulator stopped 7,500 fields in): SAT1 reset 58 fields later (the idle rule),
    back to its front end, no halt.

## Open

- Real hardware: not run. Latency on a real line is unmeasured (the rig's round trips were 370-900 ms; LIB_Q is 8
  exchanges, 16 fields).
- The helper's last-seat reset did not fire for a 2-seat transport game whose other console's call dropped; the
  library resets itself now, but the helper rule is worth a look by its owner.
