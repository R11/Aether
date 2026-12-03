# Aether Online games

`aether_online_games.json` lists the Aether Online games and `patches/` holds one `.bps` patch for each. Both come
with the Card Manager, so Make Aether Online discs works offline. At start-up, and from **Check for new games**, the
Card Manager also reads this folder from the feed (`OnlineGames.Feed`, now this repo's `main`). A new game's patch is
downloaded the first time someone makes that disc, checked against its CRC32 and kept. No game data is included or
downloaded: players use their own disc images.

`switchboard_games.json` is R11's switchboard `games.json` at a pinned commit (`SwitchboardManifest.Commit`, also
`PIN` in `tools/omsat/sbmanifest.py`). The Card Manager matches it to our list by match id. It takes seats, minimum
players and players per Saturn from it, except for any field an entry lists under `keep`. Switchboard discs with no
patch here show as "Coming soon".

## Publishing a new online game

1. Make the patch and its list entry from your retail image and the built online disc:
   `python -m omsat.mkpatches make --title "..." --base RETAIL.cue --built BUILT.cue --dat redump.dat` (run from `tools/`).
   This writes `patches/<game>.bps` and the entry's `patches` block.
2. Run `python -m omsat.mkpatches check` and `python -m omsat.sbmanifest check`. The second one flags a match id that is
   missing from switchboard's pinned manifest. For one of Aether's own ports, add it to `OWN_PORTS` there and in `SwitchboardManifestTests`.
3. Commit to `main`. Every Card Manager picks up the game the next time it starts (when update checks are on), or when you click **Check for new
   games**. You don't need a new release. The menu needs no change either, because the Card Manager writes `ONLINE.IDX`
   on Save.

A new lockstep game also needs a room entry in the helper (`ROOM_GAMES` in `online/sbhelper/sbhelper.py`), which reaches
players through the helper's own updates.

A disc's match id changes when its hook changes. Saturn Bomberman's changes when R11's switchboard PR #6 merges, so
when that happens, move the switchboard pin, rebuild that game's patch and commit them together.
