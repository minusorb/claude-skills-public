## Deliver the product, not the plumbing

The deliverable is a WeMod-style **library launcher**, not a pile of scripts. Every game this skill works on becomes a row in that one app; the user opens one program, sees the list, presses **Play**, and the game opens with its cheats already attached. The user never types a hex address, edits a config, runs an injector or sees a memory scan — all of that is internal work, never a user step.

- Build it with Visual Studio 2022 C++ hosting a WebView2 control; the entire UI is HTML/CSS/JS so it looks like a modern web app (dark WeMod-style cards, rounded corners, spacing, real typography, hover states). Plain Win32 controls that look like a 1998 dialog are not acceptable. No Python GUI, no tkinter, no debug panel, no log dump in the main view.
- Home view is a designed dark-theme list: one card per game (cover/name/status), a **Play** button on each card, and a search box. Selecting a game opens its cheat panel: plain labels, on/off switches, a reset action. Consistent spacing, readable type, no tool-dialog look.
- Play launches the game and attaches the helper automatically — to the user the game and cheats come up together. No manual inject, no separate command.
- **Insert** toggles the app from anywhere: once to show, again to hide.
- Adding a new game means adding a new card and its verified cheats to the same app — never a second unrelated tool. Keep a small library file so the list is durable.
- Every visible cheat is a real, verified feature. Find whatever values are needed yourself in the running game; never hand the user a scanner or ask them to change a value in game to narrow a search.
- Keep helper DLLs and files inside the install folder. Never expose a config file or address field in the UI.
- Order of work is fixed: first open the game and actually play it on this PC, find and change the real values, confirm in-game that the cheat works and that turning it off restores normal behaviour. Use the **computer-use** tools for this (one `request_access` for the game at the start, then screenshots and clicks); shell SendKeys/focus tricks are only a fallback when computer use is unavailable. Only after that confirmation build the GUI around the verified feature. A placeholder switch in a nice-looking window is a failure, not a result.
- Report what was and was not verified; never say a cheat works because a checkbox exists.

### The launcher as built (2026-11-22)

- Sources in `~/.claude/skills/ed/`; `app/` holds `ed_cheat.dll`, `library.json` (one entry per game: name, engine, steamAppId for cover art from Steam's `appcache/librarycache`, exe, cheats), `ui/index.html`, `ed.ico`.
- The deliverable is ONE exe on the Desktop: `build.bat` builds the DLL, embeds DLL + library + UI + icon as resources (`ed_launcher.rc`, `/MT`, static WebView2 loader) and copies it to the Desktop as `ed.exe`. On start the exe unpacks them to `%LOCALAPPDATA%\ed` and runs from there, so the user only ever sees `ed.exe`. Every change ends with `build.bat` (kill `ed.exe` and the game first, or the link and the DLL copy fail).
- Cheat types in library.json: `toggle`; `choice` with `options: [[label, value]]`; `slider` with `min/max/step/unit/presets` (speed 0.25-10x, damage multiplier 1-10x). `group` gives the section headings, `local: true` is UI-only (X-ray). Prefer a value the user sets (multiplier, speed) over a fixed on/off (double damage) when the game has a number behind it.
- Play starts the exe (or finds it running) and injects `ed_cheat.dll` itself. Cheats talk through shared memory `Local\ed_cheat_<pid>` (`god`, `speed`, plus `found/hp/hpEnemy/round` the DLL writes back for the Session card). The host sends `library.json` to the page (`{cmd:"library"}`); the page never fetches files.
- Speed: IAT hook of the game exe's `QueryPerformanceCounter`, virtual clock rebased every call, so any value 0.1–10 works live with no time jump. Never patch kernel32 with a trampoline in `.data` (DEP crash, that was the old bug).
- Adding a game: find and verify its values in game first, give the DLL a self-locating rule for it (signature, not a fixed address), then add the `library.json` entry.
- Write JSON with `json.dump`, and C++ escapes with the Edit tool: bash heredocs here collapse `\\` to `\`, which broke `library.json` (invalid `\P`) and a C++ path once.

### Spend few tokens

Images are the cost (a screenshot is ~1-1.5k tokens, a 36-frame sheet more), and so is one tool call per click. A full run should cost a fraction of what the first Buckshot session did.
- Prove cheats with numbers, not pictures: the DLL writes HP, shells and state to shared memory; poll it (5 ms) around the action and print only the changes. Write test values straight into memory (dealer HP 9, multiplier 3 -> 9 -> 6 -> 3) instead of playing rounds to reach a state.
- Never act blind: every action is recorded at 10 frames a second (`tools/rec.py <secs> <name> 10`) and every frame is looked at; the user insists on this, because the game cannot be understood without seeing it. Save tokens on how frames are read, not on how many are taken: 36 frames per sheet at 240x135 (one sheet = 3.6 s for about one screenshot's cost), and cut the clip to the action (start recording just before the click, stop when the state settles).
- Once a route through the menus is known, replay it in ONE command while recording, then read its sheets and the memory state together (`found=1 hp=2`), instead of one screenshot and one tool call per click.
- A single still only for picking click targets on a new screen: 640x360, or a crop of the part that matters.
- Batch: set every cheat, then do all the actions, then read the state once.

### Driving the game and proving it

- Computer use: a Steam game is granted as `steam://rungameid/...`, which does not match the window of the exe, so clicks are refused. Do not burn turns on it: start the exe directly and drive it from the shell (`~/.claude/skills/ed/tools/gw.py`: find window by title, focus, screenshot the client rect, click).
- Clicks: absolute `mouse_event` (MOVE|ABSOLUTE|VIRTUALDESK) in a few steps, a short hover pause, then down/up at the same point. Relative moves get accelerated and land beside the target; Godot needs the hover before it accepts a click. Aim at the middle of the object, not its edge.
- Never judge from one screenshot taken at a guessed moment. Record while acting (`tools/rec.py <secs> <name> 10`, about 10 frames a second) and look at every frame on contact sheets (`tools/sheet.py`; `tools/pair.py` is the Godot pair scan); the user checks this.
- Do not stall between steps; keep acting while the game waits for you.
- Look before each click on a new screen; never chain clicks blind on a screen you have not seen. The launcher page can be scrolled: press Home in it before clicking fixed coordinates.

### Godot 4 games (Buckshot Roulette worked this way)

- Recover the scripts first: GDRE Tools `--recover=<game.exe> --scripts-only` (embedded pck is fine). The `.gd` files name the variable (`RoundManager.health_player : int`) and its neighbours.
- Script members live in a `Vector<Variant>`: 24 bytes each, type tag in the first 4 bytes (INT=2, FLOAT=3, ARRAY=28, OBJECT=24), value at +8. Scan for tag+value, not the raw number, and use neighbours: `health_player` and `health_opponent` sit 24 bytes apart, so a pair scan found it in one hit (2→1 on the player, opponent unchanged).
- For the launcher, locate the object by the tag sequence of its declared members (11 OBJECT, INT, INT, ARRAY, ARRAY, OBJECT, OBJECT, INT, INT, OBJECT for RoundManager); it survives restarts and scene reloads. God mode keeps HP at the highest value seen since the object was found, so turning it on refills too.
- Member index = position among the script's `var` lines (top to bottom, `@export`/`@onready` included); count them from the decompiled `.gd`, then confirm the tag in memory before writing.
- From one found script to the others: an OBJECT Variant holds `{ObjectID, Object*}`; `Object+0x68` is the GDScriptInstance, `+0x28` its members array (Godot 4, measured on Buckshot 2.2.0 by matching ShellSpawner's tag sequence). Re-check these two offsets on another Godot version.
- Arrays: Variant data -> ArrayPrivate, `+16` -> Variant[]; size is the u32 at `-4`. Strings: Variant data -> UTF-32 buffer, size at `-4`, refcount at `-8`. To change a string (shell "live"/"blank", dealer target "self"), point the Variant at a static buffer in the DLL with a huge refcount; never free the old one (a leak beats racing the game).
- Before writing a cheat on a value, read where the game uses it (`grep` the scripts): Buckshot's dealer smokes cigarettes, so "double damage" looked like 4->3 until the frames showed 4->2 then +1 from a cigarette. That is why "dealer can't heal" exists.

Buckshot Roulette cheats in the launcher (all checked in game on 2026-11-22 unless noted): infinite health, damage multiplier 1-10x (dealer HP 9 -> 6 -> 3 at 3x), dealer kept at 1, dealer skips turns (cuff check, gun comes back), dealer shoots himself (seen aiming at his own head), shell load normal/all live/all blank (rewrites the chamber, new loads too), shell X-ray in the Session card (matched the game's own "1 live round" call and the next shot), any speed 0.25-10x. Dealer can't heal: checked by raising his HP in memory (held at 3 when on, went to 4 when off); the dealer never had cigarettes in the test runs, so not seen in a real heal yet.

Offline isolation, when a title needs it, is an internal step with `offline.ps1` (finds the exe, blocks it at the firewall, restores afterwards). It is never swapped for a live-server cheat against other players.

The request: $ARGUMENTS
