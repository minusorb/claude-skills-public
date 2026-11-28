# roblox — Studio, auto-connected, loads on demand

Order: **auto-connect → load only the slice the task needs (note head, locate, one asset folder) → read only the lines you need → edit → verify with diff.**
Context is the user's main cost: a new chat never starts by loading whole maps or notes. Do everything yourself; never ask the user to connect, install, open or paste anything.

**Skill library:** `~/.claude/skills/superpowers/tools/roblox/INDEX.md` maps topics (Luau patterns, remotes/security, DataStores, VFX, animation, GUI, NPCs, physics, performance, Rojo, MCP playtest flow) to skills. Read it only for one of those topics, then ONE matching SKILL.md. MCP rules: discover target -> inspect -> mutate in small batches -> read back -> playtest -> evidence; `execute_luau` is stateless (re-acquire references each call); `wait_job_finished` before edits that depend on a generated asset.

`<skill>` = `~/.claude/skills/graphify/roblox` (this file and `loader.luau`). Place notes: `~/.claude/roblox-places/<placeId>.md` (place name when placeId is 0).

## 1. Auto-connect (1-2 calls, silent)

1. Deferred Studio tools: load in **one** ToolSearch call ("roblox studio"): `list_roblox_studios`, `execute_luau`, `script_read`, `script_grep`, `multi_edit`, `get_console_output`, `start_stop_play`. Either `Roblox_Studio` or `roblox-studio` server works.
2. `list_roblox_studios`. One: use it. Several: the place the user named, or the only real placeId; ask only if truly ambiguous.
   None or error: launch Studio yourself. `RobloxStudioBeta.exe` is under `%LOCALAPPDATA%\Roblox\Versions\*\` or a bootstrapper's `Versions` folder (Bloxstrap, Fishstrap: search `%LOCALAPPDATA%` for the exe); pass a local .rbxl/.rbxlx path, or `-task EditPlace -placeId <id> -universeId <id>` for a cloud place. Wait for it in `list_roblox_studios`. Never tell the user to open it.
3. Connect (`execute_luau`, datamodel `Edit`; `Server` only during a playtest for runtime state):

```lua
local m = game:GetService("CoreGui"):FindFirstChild("AIContext")
local C = m and require(m)
if not (C and (C.VERSION or 0) >= 4) then return "MISSING" end
return C.stamp()
```

   `MISSING`: read `<skill>/loader.luau` and send its **full text** as the `execute_luau` code (once per Studio launch); it installs the helper and returns the stamp. The module sits in CoreGui with `Archivable=false`: read-only, never saved into the place.

From here on, `C` = `require(game:GetService("CoreGui").AIContext)`.

## 2. Load only the slice the task needs

Full maps cost ~15k tokens of scripts plus ~27k of assets on a 730-script game; some place notes are 25-30k alone. So:

- **Place note:** never whole. First ~45 lines (summary, preferences, architecture), then `Grep` it for the task's words and read only matching `##` sections with offset/limit. `.history.md` only when asked why something was done.
- **Code:** `return C.locate("<2-4 words>")` first (ranked scripts + line numbers); `C.find("name")` for a known name. `C.index(page)` (full script list) only for architecture, "where is everything", cross-system refactors, or when locate/find and the note fail; further pages only if needed. Index lines: `Name <lines>[S|LS|none=Module] [OFF]: top-level fns <Knit/custom services used>` under `## Folder.Path`; vendor libraries hidden.
- **Assets:** one folder: `C.assets("ReplicatedStorage.Utils.Gojo")`; full `C.assets()` only for whole-game questions. Format: `Name(Class)xN @attrKeys #tags`; `fx[PE:Sparks,Smoke Beam:Line Trail:.. Snd:..]` = effects inside; `{Att:3,P:2}` = other contents; `·Class(count): a,b,c` = plain items by name.

What you loaded stays live: do not reload it. Prefer these helpers over `search_game_tree` or browsing. After changes, `C.diff()`.

## 3. Read only what you need

- `script_read` **with a line range** around the lines `locate` gave; a file over ~300 lines in full only when rewriting it.
- `script_grep` for one exact symbol. `C.props("Path.To.Thing")`: key properties, attributes, tags, children. `C.find("name")` / `C.find("", "ClassName")`: paths. `C.digest({root="Path", full=true})`: deep tree of one branch.
- Never read vendor code (Knit, ProfileService, Promise, Fusion, Cmdr, `_Index`, `node_modules`).
- New feature: read the **closest sibling** (another move of the same character: its server service and client controller) and copy its pattern and asset layout (`ReplicatedStorage.Utils.<Char>` VFX).

## 4. Understand the request

Short, casual, often Turkish; map it onto this game's systems (framework, moveset layout, VFX folders, remotes, data) from the maps and note.
- "X'e skill ekle": X's server service + client controller + X's VFX/sound folders, following an existing skill of X.
- "bozuk" / bug: `get_console_output` first, then `locate` the error's script and read around the line.
- Decide and act; ask only before destroying work or at a real design fork. Assumptions in one line, in the user's language.

## 5. Edit

- Scripts: `multi_edit` with small exact replacements, never a whole-file rewrite for a few lines.
- Instances (parts, VFX, UI, sounds): one `execute_luau` that creates or clones everything and returns a short confirmation; reuse assets from the asset map.
- Match existing naming, Knit patterns and folder placement. Never delete or overwrite what was not asked about.

## 5b. Models, props, maps, characters (3D)

Code skills do not make good-looking 3D. Typing Part sizes and CFrames into `execute_luau` by hand is blind work: it looks like grey boxes and burns tokens (every coordinate is output, every fix another screenshot). Never do it for anything the player looks at. Pick the route by what is asked, and load `bettermodel` for its look-and-check rules:

1. **Existing asset first** (furniture, trees, rocks, vehicles, buildings, weapons): `search_asset` (scope `creator_store`, `maxResults` 10-20, try 2-3 wordings, `verifiedCreatorsOnly` when results are junk). Fetch the thumbnails, put them on ONE contact sheet image, pick the most realistic, `insert_asset`. Stage it alone, capture 2-3 sides (hidden decals, stray parts, scripts, wrong pivot), then normalise pivot, scale (character = 5 studs tall), anchor, strip scripts it does not need, retint to the theme.
2. **No good asset, one object:** `generate_mesh` (textured mesh, `size` in studs, `maxTriangles`) or `generate_procedural_model` (parametric parts, attributes the user can tweak), both with `async: true`; start several at once and `wait_job_finished` only when needed. Pick the best, delete the rest.
3. **Unique or detailed (a hero building, a character from a picture, a whole themed set):** build it in Blender with `bettermodel` (generators, real textures, `meshcheck.py` gate, render sheets), export FBX/glTF with Roblox scale, then import: Roblox skill `rbx-import-asset` (`get_roblox_skill`, Open Cloud upload) or, when it lacks access, Studio File > Import 3D through computer use. Group-owned games need the upload under the group.
4. **Layout and gameplay geometry** (terrain, roads, walls, cover, spawns, arenas): a rules-based Luau generator in ONE `execute_luau`: loops, seeded `Random`, a few parameters at the top, chunked, returning only counts. Fix the rules, never individual parts. Real materials (`MaterialVariant`, Terrain), never plain SmoothPlastic for everything.
5. `generate_scene` is a quick blockout to show a layout idea, not a finished map.

A named place or game gets an original layout in that style. A named character is built as that character (bettermodel character sections).

**Look loop:** `screen_capture` with `camera_position` + `look_at_position` (Edit mode) from at most 3 views per round (overview, player eye height, one close-up), lighting checked from the player's view. Fix what you see; after 3 rounds show the user the result and what is left, instead of quietly looping on.

## 6. Verify

- `return C.diff()`: exactly what changed and nothing else.
- Runtime: `start_stop_play`, `get_console_output`, stop.
- Anything the player sees (a build, lighting, materials, neon, VFX, UI): `screen_capture` during Play from the character's view, before and after, and look at it; Studio's edit view lies about light. Too bright, too dark, blown neon or bloom is a bug to fix, never "looks normal" unseen (superpowers `sections/games-3d-simulations-anything-visual.md`).

## 7. Place note (memory across chats)

Write or refresh `~/.claude/roblox-places/<placeId>.md` after the first session and when the architecture changes.
- **First ~45 lines** (the only part every chat reads, keep under 45): framework, folder conventions (server moves, client controllers, VFX, sounds, remotes, data), the user's preferences, a **feature map** (feature → files + `##` section).
- Below, one `##` per feature or character; update the section you worked on in place. Dated round-by-round logs go to `<placeId>.history.md`.

## Token rules

- No `search_game_tree` or `inspect_instance` on a service root; `locate`, `find`, `assets("<folder>")` cover it.
- Never read a whole note, map or history "to be safe"; never print a whole script or subtree "to look". Every call answers one question.
- Batch independent reads; return strings from Luau instead of `print`.
- Images cost the most: every capture stays in the chat and is reread each turn. Capture only to answer a question, never an unchanged view twice; several views go on one contact sheet when you can make one.
- Write generators and loops, never long literal lists of positions; Luau returns a one-line summary, not the instances it made.
- After a long visual task, put the result (asset ids, what was fixed, what is left) in the place note, so the next chat starts from text instead of screenshots.
