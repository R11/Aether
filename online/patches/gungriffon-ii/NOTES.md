# Gungriffon II (Japan): two Saturns online on R11's lockstep wire (Aether Online)

Two consoles, one pilot each. Built on **eaudunord's Gungriffon II XBAND build G5** (Track 01 md5
`3525980b0686cd79bc37107a49f887ed`, the games list's relay build), on Gungriffon II (Japan) T-4511G V1.001. The
lockstep wire and the hook pattern are **R11's** (switchboard, `notes/design.md` "Lockstep sessions"); the templates
are our Three Dirty Dwarves 3P and Keriotosse 4P ports. Max consoles: 2 (G5's protocol has two pilots; no watchers, no
live swaps).

## Build

```sh
./build.sh                       # build/hook.bin in R11's switchboard-build image (SaturnSDK GCC)
python test_hook.py              # pure logic vs the helper's encoders, with mutants (Docker gcc)
python mkg5.py G5.cue OUT --switchboard SWITCHBOARD_CHECKOUT --image FRONT.bin      # OUT/SBGG2/
G5_DISC=OUT/SBGG2/*.cue G5_SRC=G5.cue G5_SWB=SWITCHBOARD_CHECKOUT python test_hook.py   # + read-back
```

`mkg5.py` refuses any Track 01 but G5's, checks every word it changes against G5's, and changes only `/GAME2/0` (12
pool words, the IP's CD wait and the hook image), the game's own soft resets (4 stores in `ROBSYS.BIN`, one branch each
in `/2` and `/1`) and the GAMEINFO title (`GUNGRIFFON II 2P`), then runs R11's `mkdisc.py --mailbox 06005FFC`. The
match id is mkdisc's CRC over GAMEINFO, the IP, the library and `/GAME2/0` (not ROBSYS, /2 or /1), so it changes with
every hook build; the Track 01 md5 names the disc.

**The helper's room entry.** R11's 2-byte pads (START `4C53 02 02`); a helper takes the disc as lockstep by its title:
`ROOM_GAMES` needs `("GUNGRIFFON II 2P", 2, K_LOCKSTEP, 2, 6)`. That one line is all R11's helper (main 871b520) and
ours need; without it the helper relays the disc and it stops at its stub.

## What G5 is (measured from the disc, scratch disassembly)

- `/GAME2/0` (64 KB, loaded at 0x06009000): eaudunord's stub (0x0000), retail `/0` (0x1000, at 0x0600A000), his glue
  (0x4000, copied to 0x002EC000), and retail's IP block (0x8000, copied over 0x06002000-0x06009FFF after the record
  check; the IP is 0x7C00 bytes, so 0x06002F00 holds retail IP code in play, not XBLIBNET).
- The glue is an XBLIBNET look-alike (dispatch table 0x002EC080, entry 7 the exchange): 0x002EC000-0x002EE1FF his own
  reliable windowed modem transport (UART 0x25895001); 0x002EE200-0x002EEC9F his game layer; 0x002EF000-0x002EF5A0
  trampolines into the game; 0x002EFA00 his halter page.
- The game layer is pad lockstep, three 8-byte exchanges through `0x002ED4F0(tx, master's packet, slave's packet)`
  (dispatch entry 0x002EC0B8 = record +0x29, so the first out-buffer is always the master's):
  - battle `0x002EE498`, once a ROBSYS frame (trampoline 0x002EF180 from ROBSYS 0x060132E8): `[held 0x0605288E,
    presses 0x06052890, frame, check 0x06084ED0 ^ 0x06084C20]`; FCF0 on a frame/check mismatch; P1/P2 pads to
    0x06065188 (P1 = this console's own pilot).
  - menu `0x002EE6D8`, every `/2` pad read (trampoline 0x002EF200 in place of retail 0x0600F36C): two active-low pad
    words, a tag `6D00 | ready` and a count; mode 0 merges both consoles' pads, 1 keeps each console's own (local
    loadout), 2 is a barrier until both are ready.
  - config `0x002EE83C`, at a versus start (0x002EF100 in place of retail 0x0600F39E): 8 rounds of the local loadout
    table 0x26010740 (+ the mode byte), the other's into 0x26010720.
- Load addresses (retail `/0`'s table 0x0600B9A4): `/1`, `/2`, `/3`, `ROBSYS.BIN` at 0x0600E800; `2_1` 0x00202080.

## What the hook does

| G5 (eaudunord's transport) | here |
|---|---|
| the stub's record check reads XBAND OS's record | `g5_record`: START's seed `4C53 02 02` in the mailbox (0x06005FF8/FC, read before the stub's IP copy wipes it); the record eaudunord's layer reads (+0x28 network game); anything else stops at the stub, as G5 offline |
| connect, master from XBAND OS | `g5_conn` (masked): the session starts and a hello finds this console's seat (seat 1, the room's host, is master) |
| open(8, depth), eaudunord's pipeline depth | `g5_open`: depth 0; the helper's delay replaces it |
| `0x002ED4F0` per exchange | `g5_xbattle` / `g5_xmenu` / `g5_xconfig`: one run each; this console's 2-byte word up, both seats' words back, rebuilt into the two 8-byte packets eaudunord's layer checks |
| his VBL service | `g5_vbl`: drains the FIFO, an old-run STALL every 15 fields without a step |
| the IP's CD wait 0x060037BC (every program load reads through it, the VBL masked) | `g5_cdwait` (its first 12 bytes jump there): drains the FIFO; while the VBL has not moved for 16 calls, an old-run STALL; then the same 32,769 spins |

- **Words** (`g5_logic.h`, R11's 2-byte pads, active high): bits 2..1 are the kind (menu, battle, control); a slot of
  another kind is an idle pad, so bundles still in flight across a phase change are harmless. Battle: the held word
  (its bits 2..0 are never set, measured over 1,000+ exchanges); every console takes a seat's presses as its held bits
  not held in that seat's last battle row. Menu: the port's raw pad, the ready flag in bit 0; the game's own menu words
  are the raw pad's edges (/2 0x06023AF0-0x06023B1A), so every console derives presses and releases from consecutive
  rows. The same rows in the same order on every console give the same words everywhere. Control words keep bit 11 at
  0, so none reads as A+B+C+Start.
- **Leave (R11's, becbe1f):** with this console's raw pad holding St A C B (menus: /2's port block 0x06023B58+8; battle:
  ROBSYS's frame pad 0x06052880) the pad word carries the four and the packet's LEAD has bit 80. R11's helper idles the
  pad from that run and leaves (the room's host ends the game for all); ours takes the four out the same way. The
  game's own A+B+C+Start soft resets are off (mkg5 `HALFWORDS`): ROBSYS's four detectors (0x0600FCB0 sets the flag
  0x06084CD6 from the local raw pad and the peer's buffer, which 0x06011C8C/0x06011BEC turn into a mission abort) and
  the pad routine's jump through the soft-reset pointer in /2 (0x06023B20) and /1 (0x060106EC).
- **Seat:** a lockstep launch tells no console its seat (front end `main.c`, helper START). Each console sends a hello
  with a nonce (FRC and poll counts); the first bundle with both of the current round's hellos and different nonces
  tells each its seat; equal nonces go to the next round on both at the same run (8 rounds, then a fatal).
- **Config:** at round 0 the hook streams this console's whole table (32 bytes as 64 indexed nibbles, with a stream
  generation; 94 runs on the rig) and takes the other's; every round then answers from it (and checks the table did not
  move). The mode word is not sent: eaudunord's check (0x002EE928) requires the master's and the slave's to differ in bit 0
  only, so the other's is this one's with bit 0 flipped.
- **Checks:** eaudunord's frame/tag/count checks run on the rebuilt packets; the battle check word goes to the helper as the
  aux hash (all 16 bits folded into 6) instead of the glue's FCF0, so a desync is the helper's to see.
- **Session end:** the helper's RESET (a quit, a switch, the other console left), or DCD lost in a wait: SMPC SYSRES,
  back to the front end.
- **Memory:** the hook (4.0 KB) is linked at 0x002EC400 in eaudunord's transport code (0x002EC400-0x002EE1FF), which nothing
  calls once the 12 pool words point at the hook. Ledger (`mkg5.verify`, run on every build): every pool word or branch
  in the stub and the kept glue that points into that range is one of the 12 sites, at its entry, or one of 4 named
  G5 words that are data (`KNOWN`). The glue's variables (0x002EC000-0x002EC3FF) and game layer stay.
- **D25:** `-mhitachi`; the only multiplies (the nonce) save and restore MACL (hook.lst).

## Evidence

- `test_hook.py`: 16 logic cases against `sbhelper.py`'s own encoders at 2-byte pads (bundles, spans, rate, reset,
  bad packets, packets vs `ls_up`/`LsUpParser` with LEAD bit 80 exactly on pad words holding St A C B, send rule,
  START seed, the words, every console's edge derivation, every kind decoding the others as idle, the leave (no
  control word reads as one), the hash reaching all 16 check bits, the hello, the config stream) and two two-console
  models of the helper's relay (delays 0-12, a repeated bundle, a dropped equal frame; a forced equal first round;
  identical entropy giving up on both consoles at one run; two config streams back to back). 37 mutants, each fails
  its case. With the built disc: the read-back (only the 12 sites, the CD wait, the hook, the six soft-reset
  halfwords and the title changed; the ledger) and mkg5 refusing a G5 with one bit changed at a site.
- Emulator rig (2026-12-02/03, scratch, not in this folder: `rigg5.py`): two Windows modem-kit Beetle consoles
  booting the disc cold, each front end (eeaa35f, dialling 7926) on its own helper; SAT1 makes the room, SAT2 joins,
  SAT1 starts; pads: the relay rig's G5 script (Start and A taps for 6000 fields, then random directions and buttons)
  on both. MODELED: dial, carrier (a helper's hang-up drops it; `--drop` drops it), the line. Rig-tier: emulated drive
  timing, a shared PC. Helpers: ours (HEAD's sbhelper.py with the room entry at width 2) and R11's (his main 871b520,
  which has becbe1f, with only the room entry added: 4 lines of diff). Disc of the final hook (3c00cfc): match id
  C8B76425, Track 01 md5 e4f77a7eb59eb86849436c4a8936bb48.

  | run | helper | what | result |
  |---|---|---|---|
  | b1 | ours | cold boot to the room, menus, config (94 runs), a battle, the result screen, the next round's briefing on both | GREEN: digests equal at 10 checkpoints, 0 desyncs, 0 overruns, both at run 6224 |
  | q1 | ours | the host (SAT1) holds A+B+C+Start 150 fields in a battle | GREEN: both consoles back in their front ends, 0 desyncs |
  | q2 | ours | the guest (SAT2) holds it in the menus | as designed: SAT2's helper "our player pressed A+B+C+Start at run 2355: leaving the game", SAT2 back in its front end; SAT1 plays on against an idle pad (run 4590 at the end), 0 desyncs |
  | d1 | ours | SAT2's line drops in the menus (DCD low) | as designed: SAT2's hook resets it, back in its front end; SAT1 plays on (idle pad), 0 desyncs |
  | m1 | ours | SAT1's check word + 0x1234 at its 100th battle exchange (run 5474) | GREEN: the host's desync count rises, the first at frame 5480 |
  | rq2 | R11's | the guest's leave in the menus | his helper: "leaving the game" (run 2222), SAT2 back, SAT1 plays on, 0 desyncs |
  | rq1 | R11's | a battle, then the host's leave | his helper: "our player, the host, ends the game for everyone"; both stop at frame 5541, both back in their front ends, 0 desyncs |

  | long | ours | 22,000 fields: menus, config, battles (about 2,950 battle exchanges, 9,047-9,077 runs) | the same game throughout: digests equal at all 15 checkpoints (to bundle 8999), 0 desyncs, 0 overruns, longest silence 28 fields; the end is the rig's: SAT1 stopped at its field limit, its helper saw it go quiet and ended the game, which reset SAT2 |

  (q2 and d1 read RED under the rig's first gate, which wanted both consoles back; R11's rule takes only the leaving
  console out, and the rig's gate now says so. The long run reads RED on its seat check, which looks at the consoles
  after the rig's own end.)
- What the runs found and the hook fixes:
  - **the combat result screen** (r4: the session ended there). r5 peeked eaudunord's VBL wrapper's entry count
    (0x002EF838) every field: it froze ~200 fields when ROBSYS handed back to /2 while the VBlank-IN vector and his
    chain pointers stayed the same: a masked program load, not a rerouted vector. The same loads overran the FIFO at
    every program switch (36-216 overruns). They read through the IP's CD wait (0x060037BC; its 44 references are all
    in the IP); `g5_cdwait` there keeps the line: r6 and every run since, 0 overruns, longest silence 27-28 fields
    (309 before).
  - **the game's own A+B+C+Start** (q1, q2 on 4-byte builds): ROBSYS aborted the host's mission at the 20th held run
    while the guest played on (one desync per press), and /2 restarted the guest's game on its own. Both are off now
    (mkg5 `HALFWORDS`).
  - **A+B+C+Start never reached a helper as held**: the menu's own first word is an edge word (the combination showed
    in 1 of ~150 exchanges); the hook now reads the raw pad.
  - the hello runs masked, so the wait's resend clock counts fields from the VBL, else the FRC, else polls (r1, r2);
    the load keepalive is an old-run STALL, which gives the helper 6 s, not 1.5 (r2, r3).
- Measured assumptions: the menu words' unused low bits read 7 in every menu exchange (5,302-5,531 a run), held bit 2
  never set over every battle exchange (496-510 a run); the game's own console reset (ROBSYS 0x060140E8) is armed by the
  Reset button (SMPC SR bit 0x10), not the pad.

## Open

- Real hardware: not run.
- The poll-count clock's rate (`g5.polls`) is not calibrated (the VBL and FRC clocks come first).
- Every leave on the rig was by a console's own raw pad; a 3D pad (analog) is not tested.
- Inherited from G5, not audited here: the gameplay desync rows, backup RAM ("read-only controls"), eaudunord's halter.
