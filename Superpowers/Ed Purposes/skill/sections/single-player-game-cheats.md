## Single-player game cheats

Find the engine first (files in the game folder: `data.win` = GameMaker, `*_Data/Managed` or `GameAssembly.dll` = Unity Mono or IL2CPP, `*.pak` + `Engine/` = Unreal, `www/js` = RPG Maker MV/MZ, `renpy/` = Ren'Py, `.exe` + `.pck` = Godot), then pick the fastest route:

1. **Save editing** (often the simplest and permanent). Find the save (`%LOCALAPPDATA%`, `%APPDATA%`, `Documents/My Games`, Steam `userdata/<id>/<appid>/remote`, the game folder). Back it up, open it: plain text, INI, JSON, base64, zlib, or binary. Change HP, money, items, flags; keep the format and any checksum the game checks.
2. **Memory editing with Cheat Engine**: attach to the process, first scan the shown value with the right type (GameMaker stores numbers as Double, Unity often Float or Int32, many old games 4 bytes), change it in game, next scan, repeat to a few addresses, test by editing, then freeze (infinite HP), or find what writes to it and NOP or patch that instruction (god mode that survives reloads). Pointer scan or an AOB script for an address that holds after restart; save it as a `.CT` table. Speedhack, unknown-value scans and "increased/decreased" scans for hidden values.
3. **Mods and loaders**: UndertaleModTool for GameMaker `data.win` (edit scripts, enable debug, change damage); BepInEx or MelonLoader plugins for Unity (Harmony patches on the health method); UE4SS Lua or console unlock for Unreal; `Game.rpgproject` / plugins for RPG Maker; `renpy` console (`config.developer = True`) for Ren'Py.
4. **Decompile to understand**: dnSpy or ILSpy for Unity Mono, Il2CppDumper + Ghidra for IL2CPP, Ghidra or x64dbg for native, gdre_tools for Godot.

Write the actual thing: the Cheat Engine steps with value types, the save line to change, the Lua or C# patch, the `.CT` script. Say where it might break (a game update moves addresses, a checksum resets the save) and how to handle it.
