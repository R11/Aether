# Changelog

## 0.3 (unreleased)

### Aether Online (experimental)
- Lobby and rooms over a NetLink modem and a DreamPi or PC (14,400 bps): everyone starts together and returns to the room afterwards.
- Games: Saturn Bomberman, Winter Heat 4P, Die Hard Arcade 2P, Guardian Heroes (R11's switchboard discs).
- Play, watch or wait for the next game; public or private rooms; a phone page for seat swaps.
- No dialling at power-on unless **Go online at start** is on.
- The lobby keeps one waiting entry on the community matchmaker instead of one per player; when that player leaves, the next takes over within seconds.
- A room offers only the games everyone in it has (a Lite disc has just its own game), and a start that seats someone without the game is refused with their name.
- Every player shows what they are doing: In the lobby, In someone's room, Loading or Playing a game, Returning..., Reconnecting... or Offline.
- Cards and discs from Beta 5 and 6 still work in rooms beside this version (they show players as before), and a Lite disc counts as owning its own game even when it sends no game list.
- In a room, **Z** (on a Lite disc, **C**) shows the room list without leaving your room; **B** goes back.
- Online discs boot through Aether's own loader and launcher; a launch, from the disc or from the Satiator, waits for a CD drive that has spun down after minutes in a room.
- **Run connection test** in the room (the host): every console in the room runs it from the disc it is on, Lite discs included, with no other disc to load. Each tests its link to its own modem at four serial speeds (Standard, Fast, Faster, Fastest) with checked data both ways, plus each helper to every other, then all play the **Paint test** together: 30 seconds of mashing buttons in lockstep, as in a game, where every press colours a block of the same picture. One table on every screen says what works per player, whether the picture came out identical on all consoles, the input delay the helper picked, and how long each console stalled. An auto-mash option presses for everyone, so runs can be compared. The room's game is back afterwards.
- The connection test's paint test now runs for 2 minutes and shows, every 10 seconds, how far behind it is and its stalls. The host can also run a test plan: **Test speeds x edge/adaptive** (Standard and Fastest, each host-adaptive and edge) or **Test sync methods** (adaptive, fixed, at breaks and edge, at Standard), with a 30-second quick version. Every console calls again at each run's speed first (one whose modem refused it plays at its best speed, and the table says so), and one table at the end shows each run's delay, time against the ideal, stalls and whether the picture matched, on every TV and the helper's page.
- **Diagnostics** in the room (one row) opens the diagnostics app on every console. The host builds the test plan on its own TV: a preset (One paint test, Speeds x edge/adaptive, Sync methods, or Quick: two 30-second runs), each run's serial speed (Fastest, Faster, Fast, Standard, or each console's best) and sync (adaptive, fixed, at breaks or edge), how the consoles press (auto-mash, fighter bursts, shooter held, puzzle sparse, or the players), and each run's length (30 seconds, 2 or 5 minutes). Run it, read the table, edit and run again; **Leave diagnostics** takes everyone back to the room. The others see the plan, the progress and the tables. The four-speed check runs only when a run needs Fastest or Best (or when asked), once, and its results serve later plans. The helper's page and `sbhelper.py ctl diag` reach the same controls, and every plan's results are saved as a file beside the helper's state.
- A plan's second paint run no longer ends at once on every console.
- A fourth delay choice for the room, **Per player (edge)**: each console decides its own delay for the next game, with no helper restart. When a playing helper cannot, the game plays the room's previous delay choice and the room's news names who could not.
- Test plans from the helper's page (or its API) can now set, per run: the delay method and its settings, a fixed delay up to 30, how the consoles press (new: idle, bursts and breaks, heavy mash, or a script of four patterns), the length (30 seconds to 8 minutes), and a slower, jittery or lossy network for chosen players, so a few consoles can stand in for bad lines. A sweep (methods x press patterns x network conditions, up to 64 runs) is one request. The results say, per run, how far behind the game fell and how fast it was falling in its last minute, each player's stalled frames and delay, and are saved and served as files.
- A console sitting in the Aether menu now joins a test plan (it is told to load the diagnostics disc), and a console that comes in late plays from the next run.
- The host can switch the delay method while a game plays (Adaptive, At breaks, Fixed 6 to 16 on the page; any fixed delay through the API); every console changes at the same frame. The page shows the method, each player's delay and stalls, and each switch and a 10-second log of the game are saved beside the helper's state. Per player (edge) is still picked before the game starts.
- New delay options to compare against the current ones (off unless a test asks): At breaks can raise at once and still lower only at breaks; Adaptive can lower one frame at a time; edge can use a new estimator (a 20-frame cap, a 20-second window, raises at once, lowers only after its path has sat 2 frames under for 10 seconds, and raises a player whose inputs keep the others waiting).
- Winter Heat now follows the room's delay choice like every other game (it kept a fixed 7 before); `--game-delay` on the helper brings the fixed 7 back.

### On the console
- The game list updates itself at start-up, including games inside folders.
- Faster start-up and launches; long names scroll.

### Aether Card Manager
- **Set up Aether Online** installs and updates the helper on a DreamPi or this computer.
- **Make Aether Online discs...** makes a game's online disc from your own image, straight onto the SD card, and shows **Update available** when a patch changes.
- Classic Online and Online Homebrew folders.

## 0.2 (2026-11-30)

### On the console
- Manage Saves can format a console memory or a cartridge that has never been formatted. The loading screen now tells you when that is needed, instead of skipping your saves without saying why.
- Save folders in Manage Saves show the game's name, as the game list does, instead of its product code.
- Import from Rings / Kai runs in the save manager's popup: pick the games, watch the progress and the folder being read, stop it with B, and see the result. Large cards no longer look frozen while it reads.
- The diagnostics screen (hold L+R, press Start) loads from its own file on the menu disc, DIAG.BIN, which leaves room for more in the popups. If it is missing, the menu says so and carries on. The first popup opened after a diagnostics visit takes a moment longer to load.
- Fixes: the import's first skipped save is shown in full, and the "Import…" label no longer shows as "???".
- **Cheats under JHL:** cheats now run with the JHL loader too, so games that need JHL (such as multi-disc sets) can use them. Only a game whose master code sits in its own program still needs CWX, and Launch Options says so.
- **Cheats for any game:** add your own codes to any game, not only the ones with a cheat list; they run through the standard master code.
- **Multi-disc games are one row:** a set shows once, named by its folder (or its first disc's name without "(Disc 1)"), with an "N discs" tag. Launch Options has a Disc row to pick which disc starts (alternate versions too), remembered per game. Favorites, Recently Played and the game count treat the set as one game. Y Sort has a new "Multi-disc" view that lists only multi-disc games.
- **A larger cheat list:** Pseudo Saturn Kai's full 2024 tables, each game's cheats going only to the disc version they were made for, plus the public Action Replay lists of libretro-database (CC-BY-SA-4.0), GameHacking.org, the erings emulator (GPL-3.0) and CMGSCCC.com's archived pages: 134 more games (598 in all); names with tabs or accented letters are cleaned instead of dropped, and more cheats for most others. A card update keeps your on/off choices, even for cheats the new list renames.
- **Cheat choices:** a public cheat that comes in many copies, one for each character, item or value, is now one cheat with a checklist: Dragon Force's 1,905 cheats become 69, each general a choice, and Panzer Dragoon Saga's 56 "50 of each item" cheats become one list. In the cheat list it shows "Have items · 4 on ›"; press A to open it, tick any number of choices, and for a count, use Left/Right to set the amount each one gives (1, 10, 50, 99 or the list's own). The Card Manager has the same checklist, with an Amount per item, Search, and Tick all / Clear. The launcher arms every ticked choice, within the 30-code limit. A card update keeps your ticks and amounts, and every cheat you had on before stays on.
- **Your own cheats, without a size limit:** up to 255 cheats and 512 codes on any game (every game keeps room for 50 of your own), and no limit on the cheat file. A save on the console only adds the one game's new list to the end of the file, so a power cut never loses what was saved before.
- Cheats and Manage Saves open only as popups now. The launcher's own copies of them are gone, so every game launch reads 26 KB less. If POPUP.BIN is missing from the menu's disc, the menu says so (copy Aether's files again) instead of opening nothing.

### Aether Card Manager
- **Disc sets:** a new editor for multi-disc games. Choose which image is which disc, and which of two versions of a disc launches. You can also tag discs whose headers carry no disc number. "Disc sets to review" lists the sets that need a look.
- **Organize on card:** a disc set can be gathered into one folder, with a "Disc N" folder for each disc. The files are moved, never copied, and nothing is deleted. A PC backup is taken first, and anything that goes wrong is undone, even after a power cut.
- **Saves:** see each game's saves on the card, by slot and generation, under the game's real name. Import saves from Rings and Kai on the PC, with the console's own rules: nothing on the card is ever overwritten, and you pick the games.
- **Cheats:** view, switch on and off, add and edit a game's cheats, with the same rules and checks as the console's cheat editor.
- **Disc info:** a window for each image with its disc header, tracks, file sizes and database entry, including the loader hint and compatibility notes.
- **Safer saves and updates:** Save changes, Prepare and Update check the card's free space and look for files open in other programs before writing anything, and say what to do. A progress bar shows each step, how many files are done, the current file and, when it can be measured, the time left. Cancel stops Save changes, Prepare and Update while that is still safe; it is greyed out while the new files are put in place.
- **Menu settings on the PC:** change the console menu's settings (theme, sound, sorting, filters, loader, saves, cheats, buttons and more) and each game's launch options (saves, save slot, cheats, in-game reset), with the menu's own choices and defaults.
- **Covers:** export every cover on the card to PNG files, or import a folder of images; they are matched to games by file name or product code.
- **Convert disc images:** turn CHD (with your own copy of chdman) and CloneCD images into CUE/BIN files the Satiator can play.
- **Themes:** make a menu theme from any picture, with a preview, and use it straight away.
- The cheat editor's messages read in normal sentence case.
- README: the macOS Sequoia steps for opening the app the first time.

## 0.1 (2026-11-27)

The first release.

- A game menu for the Satiator on the Sega Saturn, with cover art in the game list and on the loading screen.
- Launch Options for each game: loader (CWX or JHL, with Auto picking one per game), saves, save slot, cheats and In Game Reset.
- Saves kept per game on the SD card, with a save manager for the console, a cartridge and the card.
- Cheats, with an editor on the console for adding your own.
- In Game Reset: A+B+C+Start in a game goes back to Aether.
- Disc swapping with the console lid for multi-disc games.
- Plays games from any region.
- Themes, favorites, recently played, and sorting and filtering by name, genre, region and year.
- Aether Card Manager for Windows, macOS and Linux: sets up the SD card, and manages the game library, covers, names and database entries. It also keeps PC backups of your saves and settings, updates itself, and lets you send feedback.
