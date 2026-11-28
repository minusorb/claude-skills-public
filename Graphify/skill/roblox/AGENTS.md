<!-- Generic copy of SKILL.md for other AI tools (Cursor, Codex, Gemini CLI, Windsurf...). Put next to loader.luau. -->
# minus-claude — Roblox Studio, auto-connected, knows the whole game

Work in this order: **auto-connect → load the full map (scripts + assets) → read only the lines you need → edit → verify with diff.**
Do everything on your own. Never ask the user to connect, install, open anything, or paste anything.

`<skill>` = this skill's folder (holds this file and `loader.luau`).
Place notes: `.roblox-places/<placeId>.md` (use the place name when placeId is 0).

## 1. Auto-connect (1-2 calls, silent)

1. If the Roblox Studio MCP tools are deferred, load them in **one** ToolSearch call. Search "roblox studio" and take `list_roblox_studios`, `execute_luau`, `script_read`, `script_grep`, `multi_edit`, `get_console_output` and `start_stop_play` together. If both `Roblox_Studio` and `roblox-studio` servers exist, use either one.
2. `list_roblox_studios`. One studio: use it. Several: pick by the place the user named, or the only one with a real placeId; ask only if it is truly ambiguous.
   None or an error: tell the user in one line to open Studio with the MCP plugin enabled, then stop.
3. Connect and learn in the same call (`execute_luau`, datamodel `Edit`; use `Server` only when a playtest is running and the task is about runtime state):

```lua
local m = game:GetService("CoreGui"):FindFirstChild("AIContext")
local C = m and require(m)
if not (C and (C.VERSION or 0) >= 4) then return "MISSING" end
return C.stamp() .. "\n" .. C.index()
```

   If it returns `MISSING`, read `<skill>/loader.luau` and send its **full text** as the `execute_luau` code. It installs the helper module and returns the same thing (stamp + script index page 1).
   The module lives in CoreGui with `Archivable=false`: it is read-only and never saved into the place.

From here on, `C` = `require(game:GetService("CoreGui").AIContext)`.

## 2. Know the whole game (once per conversation)

- **Scripts:** the index header says `p1/N`. Fetch the remaining pages `C.index(2)` … `C.index(N)` in parallel calls.
  Each line reads `Name <lines>[S|LS|none=Module] [OFF]: top-level fns <Knit/custom services used>`, grouped under `## Folder.Path`. Vendor libraries are hidden.
- **Assets:** also load `C.assets()` and its pages `C.assets(2)` … in parallel. This covers every model, part, VFX part, sound, animation and UI element, grouped by folder.
  - `Name(Class)xN @attrKeys #tags` identifies a thing.
  - `fx[PE:Sparks,Smoke Beam:Line Trail:.. Snd:..]` names the effects inside it.
  - `{Att:3,P:2}` shows the other contents.
  - `·Class(count): a,b,c` lists plain items (sounds, animations, simple parts) by name.
  - For one area in detail: `C.assets("ReplicatedStorage.Utils.Gojo")`.
- Then read the place note if it exists.

After this you **know** where every script, effect, sound and model is. Plan and answer from this map. Do not browse, grep or `search_game_tree` to find things.
Both maps are generated live, so they are never stale. Keep them in mind for the whole conversation and do not reload them. After changes, call `C.diff()`.
(Size: a 730-script / 60k-instance game is ~15k tokens of scripts plus ~27k of assets. Still far cheaper than exploring.)

## 3. Read only what you need

- The maps give **which file / which asset**. `return C.locate("<2-4 words>")` gives **which lines**: ranked scripts with the line numbers where the words appear.
- `script_read` **with a line range** around those lines. Do not read a file over ~300 lines in full unless you are rewriting it.
- `script_grep` for one exact symbol.
- `C.props("Path.To.Thing")` gives key properties (size, color, ids, text…), attributes, tags and children.
- `C.find("name")` / `C.find("", "ClassName")` returns paths by name or class.
- `C.digest({root="Path", full=true})` gives a deep tree of one branch with values and attributes.
- Never read vendor code (Knit, ProfileService, Promise, Fusion, Cmdr, `_Index`, `node_modules`).
- New feature: read the **closest sibling** (for example another move of the same character, both its server service and client controller) and copy its pattern and its asset layout (for example `ReplicatedStorage.Utils.<Char>` VFX).

## 4. Understand what the user means

Requests are short and casual, often in Turkish. Map them onto this game's systems (framework, moveset layout, VFX folders, remotes, data), which the maps and note already show.
- "X'e skill ekle": X's server service + client controller + X's VFX/sound folders, following an existing skill of X.
- "bozuk" / bug: `get_console_output` first, then `locate` the error's script and read around the line.
- Decide and act. Ask only when a wrong guess would destroy work or it is a real design fork. State assumptions in one line. Reply in the user's language.

## 5. Edit

- Scripts: `multi_edit` with small exact replacements. Never rewrite a whole file to change a few lines.
- Instances (parts, VFX, UI, sounds): one `execute_luau` that creates or clones everything and returns a short confirmation. Reuse existing assets from the asset map instead of inventing new ones.
- Match the existing style (naming, Knit patterns, folder placement).
- Never delete or overwrite anything the user did not ask about.

## 6. Verify

- `return C.diff()` confirms exactly what changed and nothing else.
- Runtime: `start_stop_play`, then `get_console_output`, then stop. Use `screen_capture` only for visual checks.

## 7. Place note (memory across conversations)

Write or refresh `.roblox-places/<placeId>.md` (under 40 lines) after the first session and when the architecture changes:
framework, folder conventions (server moves, client controllers, VFX, sounds, remotes, data), vendor list, and a **feature map** (feature → files + line hints) that grows each time you work on something.

## Token rules

- Never use `search_game_tree` or `inspect_instance` on a service root. The maps already cover it.
- Never print a whole script or subtree "to look". Every call answers a specific question.
- Batch independent reads. Return strings from Luau instead of using `print`.
