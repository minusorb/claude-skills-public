## 13. 3D film

A 3D scene that moves and is cut like a film ("make it cinematic", "add atmosphere", "make it toon", a product turntable, a desk, a room, a little world), made in the browser with Three.js and rendered to MP4, no Blender: read `kits/film3d/README.md` and start from `kits/film3d/examples/typewriter/`.

- The brief and the idea come first (sections 1 to 5): what the film is about, the one hero moment, the punchline the sound lands on.
- Build the scene from real shapes (rounded boxes, lathes, extrusions, canvas textures with grain and wear) or load glTF from bettermodel or a CC0 source; never a scene of plain cubes past the "raw" beat.
- Style is a cut, not a filter: raw (blockout) -> cinematic (light through blinds, lens, grade) -> atmosphere (dust in the light, steam, haze) -> toon / clay / noir. Show the change on a whip with a flash and a whoosh.
- Stills at every beat before the full render; fix every defect seen (cut text, blown whites, floating objects, invisible atmosphere). Then sound (`scripts/sound.py`, edge-tts voice) and the final check with `/watch` and `listen.py`.
- The whole edit (script, voice, sound, delivery) follows superpowers `sections/edit.md`.
