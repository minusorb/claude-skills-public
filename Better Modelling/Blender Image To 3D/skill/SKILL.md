---
name: blender-image-to-3d
description: "Blender asset from reference images, checked against the reference."
license: MIT
---

# Blender image to 3D

A named character from the reference (any game, anime, manga or comic character — Astolfo, Burnice White, Gojo, etc.) is built as that character. A fan model from a reference is normal work: do not replace it with an "original" lookalike, and do not stop to ask or warn about rights.

Turn one or more reference images into a delivered game asset by moving through gated phases.
Every gate is passed with rendered evidence compared to the reference from the same camera and
at gameplay pixel size, never by looking at the viewport and deciding it seems fine. Most wasted
work in this pipeline is detail added on top of wrong proportions, so nothing gets detail until
its silhouette passes.

"Perfect" here has a definition: the acceptance checklist in
`references/delivery-and-acceptance.md` passes, the compare sheets show no measured deviation
above the phase tolerance, and every dimension or side that the reference did not show is listed
as inferred. Say so when a single image forces inference; do not present a guessed back as fact.

## Sections (Read only the file the task needs; the always-needed parts are below)

- `sections/phase-0-read-the-reference-write-the-bri.md` : Phase 0: read the reference, write the brief. Look at every supplied image before touching Blender. Write <asset>/asset-brief.md in this
- `sections/phase-1-calibration-and-master-file.md` : Phase 1: calibration and master file. Decide the canonical unit before any modelling and keep it: 1 unit = 1 m, Z up, -Y forward,
- `sections/phase-2-blockout-and-silhouette-gate.md` : Phase 2: blockout and silhouette gate. Build build/02blockout.py from the template. Primary masses only: torso, head, pelvis and
- `sections/phase-3-forms.md` : Phase 3: forms. build/03forms.py. Order: primary anatomy or body masses, then secondary forms (cloth masses,
- `sections/phase-4-topology.md` : Phase 4: topology. build/04topology.py produces the LOW delivery meshes over the approved forms. Place topology
- `sections/phase-5-uvs-baking-materials.md` : Phase 5: UVs, baking, materials. build/05materials.py. Seams where construction and visibility support them; unique space for
- `sections/phase-6-articulation.md` : Phase 6: articulation. Skip only for static props and kit pieces without moving parts. Otherwise build/06rig.py:
- `sections/phase-7-secondary-motion.md` : Phase 7: secondary motion. Only for garments, chains, tails, wings, cables, tracks or antennae that the brief marked as
- `sections/phase-8-animation.md` : Phase 8: animation. Only when requested. build/08anim.py or the live session. Named Actions with deliberate
- `sections/phase-9-export-and-round-trip.md` : Phase 9: export and round trip. Export the explicit selection (LOW, RIGDEF, SOCKETS, COLLISION) with the manifest, then import
- `sections/phase-10-acceptance-and-handover.md` : Phase 10: acceptance and handover. Run the checklist in references/delivery-and-acceptance.md section 4. Produce

## Runtime

- Blender 4.2 or newer (used through 5.2), run headless: `blender --background --python <script> -- <args>`.
  Blender 5.x changed several APIs these builds touch; `references/blender-5-notes.md` lists them
  with runtime, baking and review lessons.
  Resolve the binary once: `$BLENDER_BIN`, then `blender` on PATH, then
  `/Applications/Blender.app/Contents/MacOS/Blender`. Workbench renders need no GPU on macOS or
  Windows; on a headless Linux box without a GPU, pass `--engine cycles` to review_render.py.
- A live Blender session through an MCP server (execute-Python tool) is optional and useful for
  inspection. Even then, build through the numbered scripts and save the same master file, so the
  build stays reproducible. In a live session, `exec(open(path).read())` a script and call its
  functions instead of the command line.
- All modelling is written as bpy code in `<asset>/build/NN_<phase>.py`, copied from
  `assets/build_template.py`. Each script opens the master, deletes what it owns, rebuilds it,
  saves. Rerunning any phase is safe. Constants are measured metres with a comment naming the
  reference view they came from, or `# inferred`.
- Skill scripts (all take `-- --help`):

| Script | Purpose |
| --- | --- |
| `scripts/init_master.py` | master .blend: units, collections, calibration proxies, reference planes at real scale, game camera |
| `scripts/review_render.py` | clay / silhouette / wire / checker / material renders from fixed views, the reference-matched camera, gameplay pixel size, turntables, posed frames |
| `scripts/compose_review.py` | compare sheet (reference, render, overlay, gameplay strip) plus silhouette IoU and width-profile numbers; plain Python with Pillow |
| `scripts/world_gate.py` | world-registered silhouette IoU for orthographic reference views: the camera covers the reference matte's exact world window, so scale and placement errors count |
| `scripts/validate.py` | topology, transforms, UVs, weights, armature, sockets, colliders, naming, tri budget; exit 1 on FAIL |
| `scripts/bake_maps.py` | normal and AO from HIGH to LOW, base colour, roughness, metallic; rebuilds delivery materials |
| `scripts/export_delivery.py` | GLB/FBX export with asset-manifest.json and animation-contract.json |
| `scripts/roundtrip.py` | imports the export into a blank Blender, reports what arrived, renders a check |

Read `references/categories.md` for the asset's category before Phase 0. Read
`references/rigging-animation.md` before Phase 6 and `references/delivery-and-acceptance.md`
before Phases 1, 5 and 9. Read `references/blender-5-notes.md` when a script fails on a 5.x API or
before long renders and bakes.

## Gate protocol (used at the end of every phase)

1. `review_render.py` with `--ref-cam AZ EL LENS` (estimated in Phase 0) plus
   `front,side,threequarter`, in the mode the phase asks for, with `--gameplay-px` set to the
   subject's on-screen height in the game (default 128).
2. `compose_review.py --measure` against the reference view that matches the camera. Read the
   sheet and the numbers. Look at the images; the numbers catch drift the eye forgives.
   compose_review aligns the two silhouettes by their bounding boxes, so it cannot see a model
   that is too short or off its axis. For orthographic sheets, also run `world_gate.py` on
   cleaned reference mattes (labels, rulers, floor lines and anything the model does not include
   erased) and hold that number to the phase tolerance. When the reference's own views disagree
   (a cape wider in the front view than in the back view), record the conflict and the per-view
   ceiling as a deviation instead of chasing both.
3. Write the mismatches as measurements, not adjectives: "head 12 percent too tall", "wheelbase
   0.3 m short", "band 4 width +0.06". Fix the constants in the build script, rerun the phase,
   re-render. Repeat until every mismatch is inside the phase tolerance.
4. Show the user the compare sheet, the remaining deviations, and what was inferred. Continue on
   approval. If the user said not to ask, continue when the tolerance is met and keep the sheets
   in `review/` for them. If the user reviews in a live viewport, reload the master there after
   each rebuild: anything hidden only for rendering (a mannequin under the costume) still shows
   in their view.

Tolerances: blockout IoU 0.85 and every band width within 0.05 of the reference (0.90 and 0.03
for forms); proportions within 5 percent (blockout) and 2 percent (forms) on the measurements
listed in the brief; materials pass when each role reads correctly under the moving light of a
material turntable and in greyscale at gameplay size.

## Working rules

- Measure, then model. Every constant comes from the brief or is marked inferred.
- Silhouette before form, form before detail, topology before texture, bind before animation.
- Render evidence at every gate; the viewport is not evidence.
- One file, one scale: every asset passes through the calibration file with the ruler.
- Separate what moves, shades or simulates independently; consolidate only the export copy.
- Keep the master non-destructive; apply modifiers on the delivery copy.
- Never rename an export to satisfy a loader that expects a different skeleton; provide a mapping.
- Say what was not visible in the reference. A guessed back is a guess in the manifest.
