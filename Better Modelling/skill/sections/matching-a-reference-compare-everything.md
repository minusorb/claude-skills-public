## Matching a reference: compare everything, every time

Any job with a reference picture (a car, a character, a product, a room, a map) ends with this loop, not with a list of remembered rules. Nothing is "the plate" or "the eyes"; everything in the picture is checked.

1. Inventory: before building, cut the reference into a grid (`refcheck.py` makes it) and write, cell by cell, every visible thing: shapes, parts, materials, colours, text and markings, lights, reflections, ground, background, lighting direction and softness, camera height and lens. A part missing from the build is the commonest failure; the inventory is how it is not missed.
2. Same view: render the reference's own view: which side of the subject shows (a nose to the right shows the right side), camera height, distance and lens. A mirrored or higher camera makes every comparison wrong.
3. Exact masks: renders make their own silhouette (`car_studio.py --mask` writes `<view>_mask.png`); give the reference's cut-out with `--ref-mask` when there is one.
4. `python scripts/refcheck.py REF.png RENDER.png OUT --ref-mask ... --render-mask ...` aligns both, scores the silhouette (IoU), every grid cell (colour, brightness, saturation, detail, structure) and the palettes, and writes grid.png, tiles.png (worst cells side by side), cells/ (every cell pair), overlay.png and report.md.
5. Look at every cell pair, not only the worst: write what differs in each (shape, a part, a material, light, colour, text, background). Fix all of it: settings and materials first, then geometry, then a better asset when the asset itself is the wrong variant. Never stop at the first items.
6. Re-render the same view and run refcheck again; repeat until the silhouette is above 0.95, no cell stands out from the rest, and the palettes match within a few points. Then render the other views (the reference's backdrop only in its own view) and check those too.
7. Report the numbers before and after, and name what remains only when no setting, geometry or asset available here can fix it (for example: the downloaded model is a later variant).
