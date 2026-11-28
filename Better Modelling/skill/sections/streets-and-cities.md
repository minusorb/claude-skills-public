## Streets and cities

What the street taught (`scripts/street.py` is the example):

- Build one place the camera can stand in, with real parts, and let plain blocks, hills and haze carry the distance. A whole city of boxes looks like nothing from anywhere.
- Near the camera a window is a hole: reveals, a sill, glass set back, a frame (`Wall.window`). Shop fronts get tall glass, a sign band with a name on it (a text object, invented names only, no real brands), an awning. Far away a tiling pattern is enough.
- Balance the sun against the sky before anything else. If cast shadows are faint, the sky is too strong: here sun 22 with sky 0.05. Then make sure the sun actually reaches the road: a low sun across a street leaves all of it in shade, so light along the street.
- A flat sky kills the picture. Put streaks of cloud over the sky texture (`clouds`).
- A car is a cage lofted through cross-sections, welded and rounded by subdivision with creased shoulder and sill lines, or it turns into a pebble (`car`, `rounded`). Then the second level, which is what people look at: axles a metre in from each end, rims with a lip and spokes, dark arches, mirrors, door handles, plates, a pillar between the doors, and door seams and dark lower cladding drawn in the paint shader from the car's own coordinates (`car_paint`).
- Everything within about 130 m of a camera is a real building, also behind the front row: one plain block showing through a gap is the first thing people point at (`block`).
- Distant blocks still need a head and a foot: a plain ground floor, whole rows of windows fitted to the wall, then a solid band and a parapet above the roof. A window pattern running to the very top edge is the first thing people see (`plain_block`).
- Each kind of thing near the camera needs its second level: buildings get drainpipes, fire escapes, roof tanks; the kerb gets benches, signs with text, bus shelters; the road gets manhole covers and darker repairs.
- Low planting from loose leaf cards looks like litter. Use clipped hedges and planters with many small cards.
- In Cycles use node materials (`paint`, `courses`); the kit's `facade` and `pbr` materials come out black there.
- Check argument order on every helper that takes corners: one swapped call put slabs across the crossing.
- Keep trees, meters and parked cars clear of each camera.
