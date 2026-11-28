# Motion and video edit

Most AI animation is slop for one reason: nobody decided what each move is for, so everything fades and slides at the same speed. Decide, then measure.

## Route

| Request | Use |
| --- | --- |
| UI / website interactions, hovers, menus, page transitions | this file + `references/motion/emil/` (animate, choreograph, animation-vocabulary, animation-performance, break-ui) |
| Scroll-driven site, pinned sections, text splits | GSAP: `references/motion/gsap/` (core, timeline, scrolltrigger, plugins, react, performance). GSAP and all plugins are free |
| A real 3D scene on a page | Three.js: `references/motion/threejs/` (fundamentals, materials, lighting, shaders, postprocessing, performance, r3f) |
| A motion-graphics film, promo, launch video, kinetic type | `kits/motionmaxxing/SKILL.md` (director method, measured curves, render + scripted gates; `SKILL` in it means that folder) |
| Editing real footage, captions, sound effects, music cuts | "Video edit" below |
| Timing / easing / personality depth | `references/motion/motion-design/` (LottieFiles) |

## Decide first (write it down, 5 lines)

1. What the viewer should feel, and one personality for the whole piece: Playful (150-300 ms, back-out, 10-20 % overshoot), Premium (350-600 ms, `cubic-bezier(.4,0,.2,1)`, no overshoot), Corporate (200-400 ms, `cubic-bezier(.2,0,0,1)`), Energetic (100-250 ms, expo-out, 15-30 %).
2. Signature easing for 80 % of moves, three durations (quick / standard / slow), one entrance pattern.
3. The hero element of each moment; secondary and ambient layers support it, never compete.
4. What each move tells the person (it came from here, it is loading, it worked, look here). A move that tells nothing is cut.
5. Style, when it is a visual piece: one from the catalogue below, held everywhere.

## The 19 laws (UI and web)

- Timing: feedback under 100 ms (hover) / 150 ms (press); most UI moves under 300 ms; enter 30-50 % longer than exit; distance scales duration (200 px = 1.3x, 400 px = 1.6x). Respond within 400 ms (Doherty) or show progress.
- Slow in, slow out: entrances decelerate (ease-out), exits accelerate (ease-in), never linear except loops and progress.
- Origin awareness: things grow from where they were clicked or from their trigger (`transform-origin` at the button), never from the screen centre.
- Staggering: items arrive one after another (30-60 ms apart, total under ~400 ms), not all at once and not a slow parade.
- Anticipation: a tiny wind-up before a big move; Follow-through: details settle a beat after the main body stops; Secondary action: one small flourish backs the main one.
- Squash and stretch on impact and speed, subtle in UI (2-6 %); Arcs: natural things move on curves, not straight lines.
- Rubber banding: dragging past an edge stretches with resistance and springs back.
- Interruptible: every animation can be reversed mid-way (springs or GSAP timelines, never a locked CSS keyframe for interactive state).
- Exaggeration only at the peak moment (success, reward); Peak-end rule: spend the craft on the best moment and the ending.
- Frequency of use: the more often something happens, the less it animates (a menu opened 50 times a day gets 120 ms, no flourish).
- Solid drawing: flat things get depth from light, shadow and layering, not from glow.
- Fitts and Hick: important targets big and close; fewer choices animate in, not more.
- Von Restorff: one thing moves differently so it is noticed; if everything moves, nothing is.
- Only `transform` and `opacity` (and `filter` sparingly) are animated; never width, height, top, left, margins or big blurs. Name the properties (`transition: transform .2s, opacity .2s`), never `all`. Respect `prefers-reduced-motion` (replace movement with a fade, keep meaning).

Never ship: fade-up on every section, parallax on text, looping pulse/shimmer on things that are not live, `hover:scale-105` on cards, bouncy springs in serious products, scroll-jacking, three things animating for no reason at once.

## Style catalogue (pick one; build it, do not decorate with it)

Particles, liquid morph, holographic, neon glow, wireframe 3D, glassmorphism, kinetic type, isometric, clay 3D, ASCII art, gradient mesh, comic book, split-flap display, retro VHS, halftone, Bauhaus, pixel art, blueprint, art deco, neo-brutalism. Painterly scenes (35 painting styles), hand-drawn doodle loops, formula-driven (Manim) and frame-by-frame copies of a reference animation are also on the table. A named style gets its five or six real traits written down first (palette, line, texture, timing, typography, camera), the same way advanced-design treats named looks.

Tools for it, all free: GSAP, three.js + three.quarks (particles/VFX), `@react-three/postprocessing` (bloom, depth of field, film grain), Tweakpane (sliders to tune every value live while building), Lottie, Remotion (React video; `npx skills add remotion-dev/skills` for its rules), HyperFrames (HTML to MP4), Manim (maths animation, `pip install manim`).

## Video edit

Real footage in, finished MP4 out. ffmpeg and ffprobe are on PATH.

1. Hear and see it first: `/watch` on the source (frames + speech) and `python ~/.claude/skills/watch/listen.py <file>` (speech segments, music-only stretches, hits, beat, silent gaps, loudness). Never edit sound you have not listened to.
2. Transcript-driven cuts: whisper word timings (`watch.py --stt` gives lines; for word-level, `faster_whisper` with `word_timestamps=True`). Cut filler, dead air over 0.6 s, false starts; keep breaths short, not gone.
3. Cut on hits and beats from `listen.md`; J- and L-cuts (sound leads or trails the picture by 4-12 frames) instead of hard cuts everywhere.
4. Captions: word-accurate, 1-2 lines, 32-42 characters, burned with ffmpeg `subtitles=` and a styled ASS file; the active word highlighted only if the style calls for it.
5. Sound: music ducked 10-15 dB under speech (sidechain or volume keys), speech peaks near -6 dBFS, final loudness about -14 LUFS for social (`loudnorm`), no clipping. Sound effects on the frame the motion lands (whoosh starts 2-4 frames before), from a licensed bank or synthesised; never a guess, check it with `listen.py` after mixing.
6. Picture: consistent colour across clips (`eq`, `colorbalance`, or a LUT), safe areas for 9:16 (keep text out of the bottom 20 % and right 15 % on Reels/TikTok), 30 or 60 fps, H.264 `-crf 18 -preset slow -pix_fmt yuv420p -movflags +faststart`.
7. Check the export like the viewer: run `/watch` and `listen.py` on the final file, read every sheet, listen to the report; fix anything off (black frames, jump cuts mid-word, music masking speech, caption overlaps, audio drift). Then hand it over.

## Check (every animation, before handing over)

Record it (Playwright video or frame capture at 60 fps), look at the frames: no jank (dropped frames, layout shift), easing reads as intended, stagger order makes sense, reduced-motion version works, it can be interrupted. For films, the motionmaxxing gates (`kits/motionmaxxing`).

Based on: Motion Design Skill by LottieFiles (MIT), Emil Kowalski's skills (MIT), GSAP skills by GreenSock (MIT), Three.js skills by CloudAI-X (MIT); motionmaxxing by Tejash Makwana (Apache-2.0) is in `kits/`.
