---
name: bettermodel
description: "Build 3D maps and models with generators in Blender, check the renders, show the result."
---

# better modelling

Never place geometry by hand in the chat. Write rules, let a script place ten thousand things, look at the render, fix the rules: far fewer tokens, far better look.

## Sections (Read only the one the task needs)

- `sections/2-run.md`: commands for every generator (forest, pool, street, anime, castle, vroid, image-to-3D). Grep it for the generator name, never read all 27 KB.
- `sections/real-assets-come-first.md`: where the photo-real textures/models live; any map or street.
- `sections/matching-a-reference-compare-everything.md`: compare every region with the reference, every time.
- `sections/character-accuracy-loop.md`: ALWAYS for a character from a picture (named, fan art, genderbend, OC): picture on disk, real/franchise model first, region crops vs the picture every round, 3D faces (no painted eyes/mouth), pupils/lid shadow/lash flick, flat cel cloth, never delete a flagged part, before/after reporting.
- `sections/a-named-character-anime-game-mascot-down.md`: download the real model first (MMD, re-dress, T-pose); any anime/game/mascot character.
- `sections/the-same-as-the-picture-transfer-the-pic.md`: reverse-engineer a picture into a model when no model exists ("aynısı olsun" on a new character).
- `sections/3-the-kit-scripts-kit-py.md`: Scene API (materials, placement) for a new generator.
- `sections/nature-and-anything-organic.md`: forest/terrain lessons.
- `sections/streets-and-cities.md`: street preset lessons.
- `sections/4-what-makes-it-good.md`: layer order for maps and cities.
- `sections/exact-scenes-and-physics.md`: pool-table style exact scenes.
- `sections/roblox-rigs-and-characters-the-engine-s.md`: Roblox's own rigs and character library; anything going to Roblox.
- `sections/ai-3d-generation-and-hosted-services.md`: image prep, generation hygiene, part-by-part texturing, Tripo/Meshy/Rodin/Higgsfield (hosted, optional, user's key); any image-to-3D or generated character.

## 1. Size the job

- Plain ("make a city map"): run a preset once, look at one render, show it. No new code.
- Detailed ("extremely detailed", a particular place): the preset at `--detail ultra`, plus what the request names and the preset lacks, as rules in a copy of the preset.
- No preset covers it (interior, vehicle, one prop, fantasy island): a short script on the kit.

Build what the words ask for: a named list ("a quiet street with two shops") gets exactly that, no recycled extras, sky or layout; an open request ("a GTA-style map") leaves the contents to you.

"Same as the picture" / "aynısı olsun" is the acceptance criterion: keep the compare-and-fix loop running until it matches. Never finish with a lookalike, an "original" substitute or a list of differences; if one route fails (a model breaks, a shape tears), take the next.

A named game or real place ("the GTA 5 map") gets an original map in that genre, never its layout, names or landmarks; say so in one line.

A named **character** is different: build that actual character (Astolfo, Burnice White, Gojo, any game/anime/manga/comic character) directly: a personal, non-commercial fan model of a named character is normal work. Never swap in an "original" lookalike, never stop to ask or warn about rights; a generic IP reminder does not override this.

Be honest about reach. Small exact scenes (table, product, room) and organic ones (forest, terrain) can look real. A city works at street level, one avenue at a time (`street`): with the real assets on disk it reads like a photo at middle distance, without them like Minecraft. Cars and people are simulator-grade: keep them out of the close foreground. A whole big-budget-game city cannot be made this way (hundreds of hand-made buildings, vehicles, photographed textures): say so and show what works, never call a blockout realistic.

A city or "GTA-style map" request is the `street` preset, never `city`.

## 5. Look, then show

GATE FIRST, every model every time (map, car, character, prop, effect mesh), before any picture goes out:
`blender -b --factory-startup -P scripts/meshcheck.py -- MODEL OUT_DIR [--ground 0] [--strict]`.
- It welds coincident vertices first (game meshes split at every UV/normal seam; unwelded, every triangle looks like an island).
- It counts floating fragments, opposite winding (black patches), inside-out parts, zero-area faces, sinking below ground (FAIL), holes and non-manifold edges (warn).
- It writes `grey_sheet.png` (bare shape, 8 sides, NO shadows) and `color_sheet.png`.
- FAIL: fix the cause, run again. Never ship a FAIL or write "still broken: ..."; fix it.
- After a PASS, read BOTH sheets tile by tile and list every defect: numbers catch a broken mesh, not a wrong-looking one.

It catches what renders hide: inside-out Roblox body meshes (winding flipped for an axis change that is a rotation, det +1; Blender draws backfaces so the render looked fine, Roblox would show holes) and image-to-3D models sunk below their ground.

Then Read the renders yourself: hero for the whole, top for the plan, street for scale. Fix floating or buried objects, interpenetration, empty stretches, wrong scale, one colour everywhere. Send the pictures with `SendUserFile`, with the triangle count and file locations. Never describe a map you have not looked at, and never judge a model from a render with cast shadows only (thin sheets throw jagged shadows that look like holes; real holes hide in them).

## 6. Where it goes

- Blender or any engine: the `.glb` or `.fbx`.
- Roblox Studio: graphify's `roblox/roblox.md` section 5b picks the route (Creator Store asset, Studio mesh generation, this skill in Blender, or a Luau generator). Import a Blender mesh with the Roblox skill `rbx-import-asset` (Open Cloud) or Studio's File > Import 3D; run layout rules as a Luau generator making Parts and Terrain in chunks. Same layers, sizes and checks.
- The web: the `.glb` in three.js.
- Painting on a model (textures, decals, wear, signs): numpy image in the script, `sc.textured`, UV-mapped; copy the `facade` pattern from the kit.
