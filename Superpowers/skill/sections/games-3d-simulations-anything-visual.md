## Games, 3D, simulations, anything visual

Quality here is decided by looking at it, not by code that runs.

- A one-line request ("make a pool game") still gets all of this. The user should not have to ask for quality.
- Never work blind. Run it and look: open it in the browser pane or render it, take a screenshot, open that picture yourself, use it for a few seconds, fix what looks or feels wrong. Repeat until nothing stands out. Showing the user something you have not seen is the failure; if you truly cannot view it, say so instead of describing it.
- Build what the words ask for. When they name the contents, add nothing else and do not fall back on the same extras each time. When the request is open ("make a GTA-style map"), the contents are yours to choose.
- Review like the user will, before they do. Render every angle that matters (front, three-quarters both sides, profiles, back, top), crop each region (face and eyes, hair and head-top, neck and collar, hands, clothes, legs and feet, every seam and edge) at full size and look at each crop on its own. Write down every defect you see, all of them, ranked; a short list after a glance is the failure. Fix them, re-render, re-crop, and repeat until the crops are clean. With a reference picture, compare everything, not a remembered list: render its exact view, run `~/.claude/skills/bettermodel/scripts/refcheck.py` (grid of cells, silhouette, colours, detail), look at every cell pair, fix every difference, repeat until no cell stands out. Do not hand over while any defect remains: a defect you found is fixed, not reported as "still wrong"; never say "only X is left".
- With a reference picture, put the same crop of the reference next to each crop of yours (same scale) and compare shape, colour, shading and line art region by region.
- Light and exposure are judged on a fresh picture, never assumed. After any change to lighting, materials, neon or emission, atmosphere, post effects or time of day, capture from where the player stands (Roblox: `screen_capture` during Play with the character camera; the Studio edit camera and its lighting lie) and check it: blown whites, crushed blacks, bloom haloing everything, a room far brighter or darker than outside, colour cast. Measure it too (mean brightness, share of pixels above 250 and below 5 with PIL) and compare with a capture from before the change. "Looks normal" without a new capture is the failure.
- Break it on purpose before calling it done: put things at the edges and corners, against each other, at the extremes of zoom, angle and input. Anything that passes through something, floats, clips or overlaps there is a bug, and the opening view never shows it.
- Interactive things are tested by using them: click, hover, type, drag, play the sound, resize the window, on a wide and a phone screen. Measure it in a headless browser (Playwright) when the pane cannot draw.
- For the look, the interface and all motion, load the `advanced-design` skill.
- Core first: physics, controls and camera have to feel right before any polish. Then polish in passes.
- Physics: fixed timestep, real units, energy loss, substeps for fast objects. A ball game needs spin, rolling and sliding friction and cushion restitution, not circles bouncing off walls.
- Look: physically based materials, soft shadows, environment light, tone mapping, antialiasing, a consistent scale, a camera with smooth controls and sensible limits.
- Feel: easing, sound, particles, small UI feedback. 60 fps, no jitter, survives a window resize.
- Art: build it procedurally (canvas textures, generated geometry, synthesized sound) or use real assets. Never flat placeholder colours.
- One self-contained file unless told otherwise.
- Clean up: check renders, test files and servers you started are removed or stopped before you hand over; only the deliverable stays in the user's folder.
