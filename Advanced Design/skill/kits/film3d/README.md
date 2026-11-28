# film3d: 3D films in Three.js, no Blender

A scene, shots with camera keys, styles that change on a cut, atmosphere, a lens, a grade; rendered frame by frame to MP4 by `../motionmaxxing/scripts/render.mjs`. Every frame is a pure function of `t`.

Worked example (24 s reel: a typewriter types prompts, the film turns from blockout to cinematic, gains atmosphere, goes toon, cranes up to the punchline, ends on a brand line, Turkish voice-over and sound): `examples/typewriter/index.html`. Copy it and change the scene, `LINES`, `SHOTS`, `styleAt`.

## Render

```
K=~/.claude/skills/advanced-design/kits
node $K/motionmaxxing/scripts/render.mjs page.html --width 1080 --height 1920 --still 1.5,9.5,18.9 stills     # look first
node $K/motionmaxxing/scripts/render.mjs page.html video.mp4 --width 1080 --height 1920 --fps 30 --crf 17      # ~1 fps
python $K/film3d/scripts/sound.py plan.json mix.wav       # sound from video.mp4.events.json + voice files (see its docstring)
ffmpeg -i video.mp4 -i mix.wav -c:v copy -c:a aac -b:a 192k -shortest final.mp4
```
Always pass `--width/--height` (the page is otherwise rendered 1920x1080 and a vertical canvas gets cropped). The page sets `window.__ready` to a promise and resolves it after `await film.ready()`.

## API (`film3d.js`, ES module)

- `F.film({canvas, width, height, duration, fps, fov, background})` -> `film`; sets `window.__seek/__duration/__events`.
- `film.mesh(geometry, spec)`: one material per style. spec: `color rough metal map roughMap bump clearcoat clearcoatRough emissive emissiveMap emissiveIntensity transparent opacity side`, per-style overrides `toon toonMap clay clayMap rawMap`, `outline:false` for flat things (paper, screens, leaves).
- `film.light(light, {raw:1, cinematic:1, toon:0, clay:.8, noir:1})`: intensity multiplier per style (0 = off). `light.userData.shadow = true` to cast shadows; `light.userData.flicker` multiplies.
- `film.frame((t, f) => {...})`: set `f.style`, move things, `f.cam(pos, look, fov?)`, `f.post.{focus, aperture, maxblur, flash, fade, bloom, grain, outline}`.
- `film.mark(t, type, label)`: events for sound (`key space ret whip hit click cut`).
- Styles (`F.STYLES`): `raw` blockout (flat light, no maps, no post: the "before"), `cinematic` (ACES, shadows, DoF, bloom, warm lift, grain, vignette, chromatic edge), `toon` (cel ramp, ink outlines, posterize), `clay`, `noir`.
- Helpers: `rng(seed) noise fbm clamp lerp smooth ease kf(keys,t) shotAt(shots,t) shake(t,amp)`, textures `woodTex plasterTex blindsTex canvasTex`, `RoundedBoxGeometry`, `THREE`.
- Atmosphere: `F.dust(film, {count, box, size, lightDir, slats})`, `F.steam(film, {at, h, w})`, `F.shaft(film, {from, to, width, slats, strength})`; each returns `{set(t, amount)}`. Window light with blinds: a `SpotLight` with `map = F.blindsTex(10)`, decay 0, intensity ~4. Haze: `scene.fog = new THREE.FogExp2(color, density)` per frame.

## Craft notes (learned on the typewriter film)

- Shot lists per time with camera keys; each key may name the ease of the segment ending there (`'in'` for a crane that accelerates to the punchline). Focus follows a point (`focusAt`): `f.post.focus = camera.position.distanceTo(point)`.
- Vertical frames are narrow (about 22 deg horizontal at fov 38): to fit a 1.5-unit line of text the camera must be about 4.3 units away.
- Style changes land on a whip (fast yaw for 0.2 s each side) with a 2-frame flash; the sound gets a whoosh there.
- Cinematic spots blow out white paper: paper albedo about #e2dacb, bloom threshold 0.93, sun about 4.
- A desk in shadow reads as a void and objects look like they float: keep a warm practical point light on the work surface and a warm hemisphere fill.
- Atmosphere must be in frame to count: put the steaming mug in the foreground of the atmosphere shot, dust size about 0.07, shaft strength about 0.2.
- Canvas textures (typed paper, a laptop screen) are redrawn only when their content key changes.
