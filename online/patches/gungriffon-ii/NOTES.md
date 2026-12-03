# Gungriffon II (Japan): two Saturns online on R11's lockstep wire (Aether Online)

Two consoles, one pilot each. Built on **Joe's Gungriffon II XBAND build G5** (Track 01 md5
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

`mkg5.py` refuses any Track 01 but G5's, checks every word it changes against G5's, changes only `/GAME2/0` (12 pool
words and the hook image) and the GAMEINFO title (`GUNGRIFFON II 2P`), then runs R11's `mkdisc.py --mailbox 06005FFC`.
The match id is mkdisc's CRC over GAMEINFO, the IP, the library and `/GAME2/0`, so it changes with every hook build.

**Needs the helper's 4-byte pads.** The helper takes pad widths 1, 2 and the 12-byte transport slot (2b757c6). G5 needs
4 bytes with pad rules (the quit strip on the first byte): `LS_WIDTHS` gains 4, `LS_SYNC[4] = 0xFFFFFFFF`,
`LS_ABSENT[4] = 0xFFFFFFFE`, and a `ROOM_GAMES` entry `("GUNGRIFFON II 2P", 2, K_LOCKSTEP, 4, 6)`. Everything else
in the helper is width-generic. Without the entry the helper relays the disc and it stops at its stub.

## What G5 is (measured from the disc, scratch disassembly)

- `/GAME2/0` (64 KB, loaded at 0x06009000): Joe's stub (0x0000), retail `/0` (0x1000, at 0x0600A000), his glue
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

| G5 (Joe's transport) | here |
|---|---|
| the stub's record check reads XBAND OS's record | `g5_record`: START's seed `4C53 02 04` in the mailbox (0x06005FF8/FC, read before the stub's IP copy wipes it); the record Joe's layer reads (+0x28 network game); anything else stops at the stub, as G5 offline |
| connect, master from XBAND OS | `g5_conn` (masked): the session starts and a hello finds this console's seat (seat 1, the room's host, is master) |
| open(8, depth), Joe's pipeline depth | `g5_open`: depth 0; the helper's delay replaces it |
| `0x002ED4F0` per exchange | `g5_xbattle` / `g5_xmenu` / `g5_xconfig`: one run each; this console's 4-byte word up, both seats' words back, rebuilt into the two 8-byte packets Joe's layer checks |
| his VBL service | `g5_vbl`: drains the FIFO, an old-run STALL every 15 fields without a step |

- **Words** (`g5_logic.h`): the low byte's bits 2..1 are the kind (menu, battle, control); a slot of another kind is an
  idle pad, so bundles still in flight across a phase change are harmless. Battle: held | presses (presses never use
  bits 2..0). Menu: both words inverted (active-high on the wire), the ready flag in an unused bit. The first byte is
  R L D U St A C B for both, so the helper's A+B+C+Start strip sees the quit.
- **Seat:** a lockstep launch tells no console its seat (front end `main.c`, helper START). Each console sends a hello
  with a nonce (FRC and poll counts); the first bundle with both of the current round's hellos and different nonces
  tells each its seat; equal nonces go to the next round on both at the same run (8 rounds, then a fatal).
- **Config:** at round 0 the hook streams this console's whole table (33 bytes, one indexed byte a run, with a stream
  generation) and takes the other's; every round then answers from it (and checks the table did not move).
- **Checks:** Joe's frame/tag/count checks run on the rebuilt packets; the battle check word goes to the helper as the
  aux hash (all 16 bits folded into 6) instead of the glue's FCF0, so a desync is the helper's to see.
- **Session end:** the helper's RESET (a quit, a switch, the other console left), or DCD lost in a wait: SMPC SYSRES,
  back to the front end.
- **Memory:** the hook (3.7 KB) is linked at 0x002EC400 in Joe's transport code (0x002EC400-0x002EE1FF), which nothing
  calls once the 12 pool words point at the hook. Ledger (`mkg5.verify`, run on every build): every pool word or branch
  in the stub and the kept glue that points into that range is one of the 12 sites, at its entry, or one of 4 named
  G5 words that are data (`KNOWN`). The glue's variables (0x002EC000-0x002EC3FF) and game layer stay.
- **D25:** `-mhitachi`; the only multiplies (the nonce) save and restore MACL (hook.lst).

## Evidence

- `test_hook.py`: 14 logic cases against `sbhelper.py`'s own encoders at width 4 (bundles, spans, rate, reset, bad
  packets, packets vs `ls_up`/`LsUpParser`, send rule, START seed, the words and the helper's quit strip, every kind
  decoding the others as idle, the hash reaching all 16 check bits, the hello, the config stream) and two two-console
  models of the helper's relay (delays 0-12, a repeated bundle, a dropped equal frame; a forced equal first round;
  identical entropy giving up on both consoles at one run; two config streams back to back). 26 mutants, each fails
  its case. With the built disc: the read-back (only the 12 sites, the hook and the title changed; the ledger) and
  mkg5 refusing a G5 with one bit changed at a site. Track 01: 88 sectors differ from G5's (/GAME2/0 7, GAMEINFO 1,
  XBAND.BIN 79, its directory 1).
- Emulator rig (2026-12-02, scratch, not in this folder: `rigg5.py`): two Windows modem-kit Beetle consoles booting
  the disc cold, each front end (eeaa35f, dialling 7926) on its own Aether sbhelper, a scratch copy of HEAD's with the
  four width-4 lines above; SAT1 makes the room, SAT2 joins, SAT1 starts; pads: the relay rig's G5 script (Start and
  A taps for 6000 fields, then random directions and buttons) on both. Rig-tier: emulated drive timing, a shared PC.
  Run r4 (this hook; disc match id 09FE2240):
  - both hooks read the mailbox (seed 4C530204, the canary) at fields 1002-1006; seats 0 and 1 at run 19-21;
  - menus at one exchange a field, the config stream (runs - menu exchanges = 56), the battle at one exchange every
    3 fields (20 a second);
  - the battle on screen, each console on its own pilot: SAT2's pilot left the combat area, SAT1 got MISSION
    COMPLETE and COMBAT RESULT: WINNER; the helpers' bundle digests equal at all 9 checkpoints, 0 desyncs (host; the
    detector itself is not yet proven to fire on G5: the `--mutate` self-test has not run);
  - the encoding's assumptions measured: the menu words' unused low bits read 7 in every one of 5,302 and 5,307 menu
    exchanges (`G5_MENU_LOW`), presses bits 2..0 and held bit 2 never set over 510 and 496 battle exchanges;
  - the game's own reset (ROBSYS 0x060140E8: SYS_CHGSYSCK, then SMPC 0x18) is armed by the console's Reset button
    (SMPC SR bit 0x10 three times, 0x0600E848-0x0600E868), not by the pad: A+B+C+Start is left to the helper;
  - found and fixed on the way: the hello runs masked, where the wait's resend clock (a poll count) was far too slow,
    so a lost bundle was never asked for again (r1); the battle program reprograms the SH-2 FRT, so the FRC alone is
    no clock either (r2): the wait now counts fields from the VBL, else the FRC, else polls; the program loads keep
    the VBL off 20-120 fields, longer than the helper's 1.5 s quiet rule on the rig (r2, r3): the keepalive is now an
    old-run STALL, which gives 6 s.

## Open

- **The session ends at the combat result screen (rig r4, RED).** After the battle the result program runs with
  Joe's VBL chain silent (the hook's field count frozen 2,000+ fields while the screen changes), so no keepalive
  goes and the helper's quiet rule ends the game; SAT2 was reset into its front end, SAT1 stayed on COMBAT RESULT.
  Not yet known whether VBlank-IN is masked there or the vector is set around Joe's SETSINT wrapper (candidate: the
  BIOS 0x06000320 call in /4's display setup, /4 being the only program that both calls it and installs handlers).
  The next run (`rigg5.py ... --fields 11000`, queued, not run: the PC was taken by other rigs) peeks the VBlank-IN
  vector, the BIOS SETSINT/GETSINT/0x320 pointers and Joe's F800/F804/F828/F82C/F830/F834 every field.
- **UART overruns at program switches** (rig r4: 52 and 36 at the versus start, 144 on SAT1 after the session
  ended): the VBL is off 20-40 fields there and the helper's bundles fill the 16-byte FIFO. The go-backs recovered
  every time (rx errors 0, digests equal), but 3DD's fix (drain the FIFO in the masked read loop) is not done.
- Not run on the rig yet: a long run, quit both ways, the line drop (MODELED in the scratch kit: DCD low), the
  desync self-test (`--mutate`: the check word on one console must raise the host's desync count).
- The poll-count clock's rate (`g5.polls`) is not yet calibrated (the VBL and FRC clocks come first).
- The next run also peeks F838 (counted at every entry of Joe's VBL service, before its F800 test) and F814 (after
  the service): F838 frozen = Joe's ISR is not entered at all; F838 moving with F814 frozen = his gate. The two need
  different fixes; none is made until that run says which.
- Real hardware: not run.
- Inherited from G5, not audited here: the gameplay desync rows, backup RAM ("read-only controls"), Joe's halter.
