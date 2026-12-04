# Aether Online games

`aether_online_games.json` lists the Aether Online games and `patches/` holds one `.bps` patch for each. Both come
with the Card Manager, so Make Aether Online discs works offline. At start-up, and from **Check for new games**, the
Card Manager also reads this folder from the feed (`OnlineGames.Feed`, now this repo's `main`). A new game's patch is
downloaded the first time someone makes that disc, checked against its CRC32 and kept. No game data is included or
downloaded: players use their own disc images.

The list's `revision` (a UTC timestamp, written by `mkpatches`) decides which copy the Card Manager uses: the newest of
the built-in, kept and fetched lists. A fetched list older than the one in use is ignored.

The list's `switchboard` field pins R11's switchboard `games.json` at a commit. The Card Manager fetches that commit's
file once and keeps it. The `games.json` of the vendored switchboard (`online/switchboard/`, pinned in
`online/switchboard.json`) is the copy at the app's own pin, used when the pinned file can't be had. The Card Manager matches it to our list by
match id and takes seats, minimum players and players per Saturn from it, except for any field an entry lists under
`keep`. Switchboard discs with no patch here show as "Coming soon".

## Publishing a new online game

1. Make the patch and its list entry from your retail image and the built online disc:
   `python -m omsat.mkpatches make --title "..." --base RETAIL.cue --built BUILT.cue --dat redump.dat` (run from `tools/`).
   This writes `patches/<game>.bps` and the entry's `patches` block, and a new `revision`. After editing the list by
   hand, run `python -m omsat.mkpatches stamp` for a new revision.
2. Run `python -m omsat.mkpatches check` and `python -m omsat.sbmanifest check`. The second one flags a match id that is
   missing from the pinned switchboard manifest. For one of Aether's own ports, add it to `OWN_PORTS` there and in
   `SwitchboardManifestTests`.
3. Commit to `main`. Every Card Manager picks up the game the next time it starts (when update checks are on), or when
   you click **Check for new games**. You don't need a new release. The menu needs no change either, because the Card
   Manager writes `ONLINE.IDX` on Save.

A new lockstep game also needs a room entry in the helper (`ROOM_GAMES` in switchboard's `helper/sbhelper.py`): it comes with
switchboard, and reaches players when Aether's switchboard pin moves (`python -m omsat.sbvendor vendor`).

## Moving the switchboard pin

Run `python -m omsat.mkpatches stamp --switchboard <commit>`, then `python -m omsat.sbmanifest check`, and commit to
`main`. No release is needed.

A disc's match id changes when its hook changes. Saturn Bomberman's changes when R11's switchboard PR #6 merges. When
that happens, rebuild that game's patch, move the pin, and commit both together. A Card Manager that has the new list
but can't download the new patch won't make the old disc: it says the game was updated and asks you to connect once.
