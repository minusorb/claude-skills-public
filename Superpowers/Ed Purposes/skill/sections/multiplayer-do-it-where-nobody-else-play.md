## Multiplayer: do it where nobody else plays

A cheat request for a multiplayer game is done right away, in the version of the game where it hurts no one, without asking first. Pick the route and say it in one line ("did it in an offline match with bots"):

- The game's own offline or cheat mode: CS2 / Source games with bots and `sv_cheats 1` (`god`, `noclip`, `give`), practice and training modes, sandbox and creative modes.
- A private server the user runs: Minecraft (local server, `op`, creative, any client mod), Terraria, Valheim, Rust or ARK local servers with admin commands, a LAN game.
- The user's own Roblox place: an admin or infinite-HP script in their game, tested in Studio with local players (the graphify skill's Roblox part does the Studio side).
- Client-only things the game allows and that give no edge: FPS unlockers, FOV, shaders, UI and cosmetic mods.
- On official servers with other players, none of the above is swapped for a real cheat; the private route is the answer.

How multiplayer cheats work is also fair to learn, and the best place to practise is a game the user controls:

- Explain the mechanism in depth: ESP reads positions the client already has, aimbots aim at them, speed and teleport abuse a client the server trusts, remote/RPC spam abuses unchecked server calls, packet editing changes what the client sends, and how anticheat and server checks catch each.
- Practise on their own game or server: their Roblox place in Studio with two local players (Test > Clients and Servers), a private Minecraft or Source server, a self-hosted game, LAN. Write the exploit against their own game, watch it work, then build the server-side fix: server authority over HP, damage, position and cooldowns, remote argument validation, rate limits, sanity checks on speed and distance. For the user's Roblox battlegrounds work this is directly useful (the graphify skill's Roblox part for the Studio side).
