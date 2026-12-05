# Aether Online games

`aether_online_games.json` lists the Aether Online games and `patches/` holds one `.bps` patch for each. Both come
with the Card Manager, so Make Aether Online discs works offline. At start-up, and from **Check for new games**, the
Card Manager also reads this folder from the feed (`OnlineGames.Feed`, now this repo's `main`). A new game's patch is
downloaded the first time someone makes that disc, checked against its CRC32 and kept. No game data is included or
downloaded: players use their own disc images.

`patches/` also keeps the patches of Keriotosse 4P, Gungriffon II 2P, WarCraft II 2P and Three Dirty Dwarves 3P, which
are not listed: they were made from XBAND builds, and Aether Online games are switchboard discs made from retail images.
They come back when they are re-ported onto retail discs (then take their titles out of `WITHDRAWN` in
`tools/omsat/online_idx.py` and `OnlineIndex.Withdrawn`, which keep their discs out of `ONLINE.IDX` meanwhile).

The list's `revision` (a UTC timestamp, written by `mkpatches`) decides which copy the Card Manager uses: the newest of
the built-in, kept and fetched lists. A fetched list older than the one in use is ignored.

The list's `switchboard` field pins R11's switchboard `games.json` at a commit. The Card Manager fetches that commit's
file once and keeps it. The `games.json` of the vendored switchboard (`online/switchboard/`, pinned in
`online/switchboard.json`) is the copy at the app's own pin, used when the pinned file can't be had. The Card Manager matches it to our list by
match id and takes seats, minimum players and players per Saturn from it, except for any field an entry lists under
`keep`. Switchboard discs with no patch here show as "Coming soon".

## Publishing a new online game

1. The game must be one of switchboard's discs at Aether's pin (`online/switchboard/games.json`). Make that disc with
   switchboard's own tools (run from `tools/`): `python -m omsat online-discs kit` once (switchboard's build in its
   Docker toolchain image), then `python -m omsat online-discs make DISC=SOURCE.cue --out OUT [--lib H2H_LIB]`, which
   runs its `mkonline.py` and checks `mkmanifest.py`'s entry against the pinned `games.json`.
2. Make the patch and its list entry from your retail image and that disc:
   `python -m omsat.mkpatches make --title "..." --base RETAIL.cue --built OUT/online/DISC/DISC.cue --scrub --dat redump.dat`.
   A disc whose Track 01 is not the pinned `games.json`'s is refused. This writes `patches/<game>.bps`, the entry's
   `patches` and `build` blocks, and a new `revision`. After editing the list by hand, run `python -m omsat.mkpatches stamp` for a new revision.
3. Run `python -m omsat.mkpatches check` and `python -m omsat.sbmanifest check` (every entry's match id in the
   pinned switchboard manifest).
4. Commit to `main`. Every Card Manager picks up the game the next time it starts (when update checks are on), or when
   you click **Check for new games**. You don't need a new release. The menu needs no change either, because the Card
   Manager writes `ONLINE.IDX` on Save.

A new lockstep game also needs a room entry in the helper (`ROOM_GAMES` in switchboard's `helper/sbhelper.py`): it comes with
switchboard, and reaches players when Aether's switchboard pin moves (`python -m omsat.sbvendor vendor`).

## Moving the switchboard pin

1. `python -m omsat.sbvendor vendor SWITCHBOARD_CLONE COMMIT`: `online/switchboard` becomes that commit's tree and
   `online/switchboard.json` its pin (the helper the service updates to moves with it).
2. `python -m omsat.mkpatches stamp --switchboard <short commit>`, and `SwitchboardManifest.Commit` in the Card Manager.
3. A game whose disc changed (its Track 01 md5 or match id in the new `games.json`) gets its disc and patch made again
   (Publishing, steps 1 and 2). `python -m omsat.sbmanifest check` and the tools' tests say which.
4. Commit them together. A Card Manager that has the new list but can't download the new patch won't make the old
   disc: it says the game was updated and asks you to connect once.
