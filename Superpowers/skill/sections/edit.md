## Edit (`/edit`)

`/edit <what>` (or "edit yap", "bunu editle", "o videodaki gibi yap", a reel plus "bunun gibi"): make a finished, watchable video. This is a router over the skills that already exist, not a skill of its own. Output: an MP4 (1080x1920 for reels unless the source or the user says otherwise) with sound, sent with SendUserFile, plus a short line on what is in it.

### 1. Pick the route (one, or several in a row)

| The ask | Route | Tools |
|---|---|---|
| "Like this video" with a link or file | Remake | `/watch` + `listen.py` on the source, then `tools/rea-video/skills/rea-video/SKILL.md` (shot list: filmed / AI / 3D / code, overlays, sound, pacing), then rebuild each shot with the route below that fits it |
| A 3D scene, product, desk, room, "make it cinematic", "add atmosphere", "change the style", "no Blender" | 3D film | advanced-design `kits/film3d/README.md` (Three.js film: shots, camera keys, styles raw/cinematic/toon/clay/noir, dust, steam, light shafts, DoF, grade) |
| Kinetic type, UI demo, launch / promo film, ad with words on screen | Motion-graphics film | advanced-design `kits/motionmaxxing/SKILL.md` |
| Their own footage: cut, captions, music, sound effects, zooms | Footage edit | advanced-design `references/motion.md` "Video edit" (ffmpeg pipeline) |
| A background, texture or look under any of the above | Grounds | advanced-design `kits/textures/README.md` (15 live textures) |
| A real 3D model or a map in the shot | Asset | `bettermodel` (render) or a CC0 download, then into the film as a glTF |

The look and the idea come from `advanced-design` (brief, Spent list, never the same twice). Read only the section the route names.

### 2. Script before pixels

Write `edit/SCRIPT.md` in five lines per beat: time, picture, what moves, words on screen, sound. Every beat buys something; the punchline or the brand line gets the hero moment and the loudest sound. Lines the user dictated (a slogan, a joke, a name) go in verbatim, spelled as they wrote it, even when crude.

### 3. Sound is half of it

- Voice: edge-tts, free, no key. `python -m edge_tts --voice tr-TR-AhmetNeural --rate=+4% --text "..." --write-media vo1.mp3` (Turkish: AhmetNeural / EmelNeural; English: en-US-AndrewNeural, en-US-AvaNeural; `--list-voices` for others). One file per line, trim silence with ffmpeg `silenceremove`. A line with a punchline gets its own take (pause, then the word) so the word can land on a picture event. Spell for the ear ("best ey ay" for "best AI" in a Turkish voice).
- Everything else: `python ~/.claude/skills/advanced-design/kits/film3d/scripts/sound.py plan.json mix.wav`: typewriter keys, bell, whooshes, hits, pads, plucks, risers, rain, all from the render's `events.json`, ducked under the voice. Works for any render.mjs film, not only 3D.
- Check it: `python ~/.claude/skills/watch/listen.py mix.wav`. No silent gaps (add room tone), voice above the bed (background under speech about -30 dBFS), hits on cuts, and its "Tone balance" line not BASS-HEAVY (synth hits and risers pile up below 150 Hz: lower or high-pass them until it is).
- Mux: `ffmpeg -i video.mp4 -i mix.wav -c:v copy -c:a aac -b:a 192k -shortest final.mp4`.

### Two looks people ask for

- **Explainer film** (a voiceover walks through a system: "nine agents, one team"): every spoken line is a beat and gets one picture event on its first stressed word. Holographic HUD world in Three.js (motionmaxxing + film3d): a central object (wireframe globe, core, logo) with orbit rings, nodes that light up and connect as they are named, labels that type on, product shots of a phone or laptop screen between beats, slow camera drift, glow and depth of field, one accent colour per role. Build each node from the script, never generic sci-fi filler.
- **Physics with sound on every hit** (a character or object falls, bounces, knocks things over): run a real physics engine in the film (cannon-es or Rapier on a fixed step, recorded once so every render frame is identical), write each contact to `events.json` as `{"type": "hit", "t": <seconds>, "gain": <dB from impulse, -18..0>}` (light touches `click`), and `sound.py` voices every one at that loudness. Never place hit sounds by hand. Captions word by word, the key word in the accent colour, timed to the voice.

### 4. Look before handing over

- Stills first: `render.mjs <page> --width 1080 --height 1920 --still t1,t2,...` and an `hstack` contact sheet; read it, list every defect (cut text, blown highlights, floating objects, empty frames, atmosphere not visible), fix, render again. Then the full render (1 fps for a 3D film: 24 s takes about 12 min; run it in the background and do the sound meanwhile).
- Last check on the final MP4: `/watch` it (frames) and `listen.py` it (sound). Only then send.
- Keep the film in a folder the user can open (`edit/` with index.html, SCRIPT.md, audio/, final.mp4); drafts and stills stay out of their way.

### 5. What it cannot do

Photoreal people and real filmed footage are not generated here; for those say so and use the user's footage, a CC0 asset or an AI video tool they have access to (Higgsfield's MCP with the MAGI 2 model makes motion graphics and UGC-style ads, paid after a trial, on their own account).
