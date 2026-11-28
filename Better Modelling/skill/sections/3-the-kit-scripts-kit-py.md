## 3. The kit (`scripts/kit.py`)

- `sc = Scene(seed)`. Materials: `sc.flat(name, rgb)`, `sc.surface(name, kind)` (asphalt, paving, grass, sand, water, tiles, planks...), `sc.facade(name, wall, glass, ...)` for tiling windows, `sc.pbr(name, albedo, rough, height, emit)` for any texture set made with numpy, `sc.fbm()` for tileable noise.
- Shapes, in metres with Z up: `ground`, `box`, `prism` (any convex outline), `cyl` (also cones and posts), `blob` (crowns, bushes, rocks), `gable` (a house), `grid` (terrain from a height function), `face` (anything else).
- `sc.build()`, then `daylight(elevation, azimuth, sun, sky, haze, exposure)`, `look(name, at, target, lens, ortho)`, `render(path, engine='CYCLES')` for photoreal or plain `render(path)` for fast, `export(path)` for .glb, .blend, .fbx or .obj.

Everything of one material becomes one mesh, so a million triangles is about fifty objects. `scripts/forest.py` and `scripts/city.py` are the worked examples; copy their patterns.
