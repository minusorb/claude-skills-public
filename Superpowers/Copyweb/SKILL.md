---
name: copyweb
description: "Copy a website exactly, or rebuild an animation from a video."
argument-hint: "<url | video | gif> [pages]"
---

Copy the site in `$ARGUMENTS` so it looks and behaves exactly like the original, running locally. Animations (CSS, GSAP, scroll, canvas, three.js / WebGL) are copied, then measured against the original.

Adapted from jcodesmore/ai-website-cloner-template (MIT): recon screenshot, exact values, visual check at the end; but nothing is rebuilt, the site's own CSS, JS, shaders, models and animations are kept. Animation measuring (step 5) is the reanimate skill by Niaz Morshed (MIT), in `reanimate/`.

1. Capture, in the user's project folder (or a new folder named after the site):
   `python "C:/Users/ladr0k/.claude/skills/copyweb/copyweb.py" <url> --out copyweb-<site>` (`--pages 5` also copies up to 5 linked pages).
   Chrome opens it at 1440, 1024, 768 and 390 px (`--also ""` skips the extra sizes), scrolls fully each time so lazy images and scroll animations load, and saves every file under `site/<host>/...` (incl. `.glb/.gltf`, textures, `.wasm`, shader and draco files), plus `original.png` (full page) and `snapshot.html` (as drawn, scripts removed).
   It then hovers every clickable thing and fetches files not yet loaded (click-only sounds and videos, hover images, other srcset sizes, fonts and files named in scripts), and writes every touch behaviour to `interactions.md` (sounds, hover/press/focus CSS, keyframes, transitions, JS events, libraries, parallax, gate, clipboard, scroll reveals). Read it before step 2.
2. Check: `python ".../copyweb.py" --compare copyweb-<site>` serves the copy and compares it with the live site:
   - full page: `compare.png` (original left, copy right; a live-only banner is lined up first) and a match percent;
   - behaviour: both scrolled to 0/20/40/60/80 % (`scroll-compare.png`) and JS errors per side (`behaviour.json`; a copy-only error is a bug).
   Read both pictures closely. POST/PUT requests recorded at capture are answered by the copy's server; videos seek (byte ranges).
3. Fix differences before handing over: missing fonts or images are in the failed list; a runtime-built file still pointing at the live server goes into `site/<host>/<path>`. `--compare` again; report the final match percent and what still differs.
4. Open it in the browser pane narrow and wide; no broken images. Walk `interactions.md` in the copy (hover, press, click sounds, mouse parallax); anything that reacts differently is a bug. Serve with `python ".../copyweb.py" --serve copyweb-<site>` and open the printed URL (`http://localhost:8790/`, or the next free port); `index.html` from disk does not work for most sites.
5. Animations and 3D (motion that matters: hero entrance, scroll animation, hover effect, canvas, WebGL/three.js scene, 3D viewer, or proof wanted): read `C:/Users/ladr0k/.claude/skills/copyweb/reanimate/REANIMATE.md` and the one reference needed in `reanimate/references/` (`capture.md`, `analysis.md`, `implementation.md`, `verify.md`, `webgl.md`). Node 22.6+ (first time: `node ".../reanimate/scripts/setup.cjs"`, ~250 MB once).
   - Film both with the same flags: `node ".../reanimate/scripts/capture.ts" --url <live> --out ref ...`, the same with `--url http://localhost:8790/ --out copy`, then `node ".../reanimate/scripts/compare.ts" --ref ref/frames --clone copy/frames --out compare-1` (`sheet.ts` for side-by-side sheets; read them). Fix the biggest difference, film again, 2-5 rounds.
   - 3D / canvas / WebGL: add `--clock virtual --gl --assets` to both captures (exact frames, repeatable particles); `gl.ts summary ref` lists shaders, uniforms, scene, textures, models; `gl.ts compare --ref ref --clone copy` checks channel by channel. The trace also gives shader sources and scene JSON if the effect should be rebuilt in the user's code.
   - A video, recording or gif instead of a URL: `frames.ts --in file --out ref/frames` (see `capture.md`), read the sheets, write the motion spec (start, duration, easing per element), rebuild it in CSS, GSAP or three.js, then film and compare as in REANIMATE.md.
   - Report numbers (timing error, mismatch percent, differing channels), never "looks the same".

Notes:
- Logins, carts and forms posting to the real server do not work in a copy; say so if expected.
- JS that refuses to run off its own domain: `snapshot.html` is the exact static look (CSS animations still play).
- WebGL runs in software in the test browser (SwiftShader): slower, pixel-identical everywhere.
- Someone else's site is for study; their text, images, models, shaders and brand are not the user's to publish. Mention once when the site is not theirs.
