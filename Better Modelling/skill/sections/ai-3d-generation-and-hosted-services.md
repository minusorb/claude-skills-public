## AI 3D generation: image prep, hygiene, hosted services (Tripo, Meshy, Rodin, Higgsfield)

Learned from public skills (BogieDaKat/tripo3d-image-prep-skills, MIT; CXP-2024/cxp-character-forge; Lida-V/3DCharaMakeSkills-Lida; meshy-dev/meshy-3d-agent; DeemosTech/rodin3d-skills; MeterLong/tripo-skills). Ideas rewritten here, nothing copied. The local route (`img3d_hy21.py` Hunyuan3D-2.1, then `img3d_texture.py`, see `2-run.md`) stays first: it is free, private and tested on this PC.

### Prepare the input image (any image-to-3D, local or hosted)
- One character, neutral pose (A-pose or T-pose), arms and legs clear of the body, plain flat background, even light, no cast shadows, nothing in front of the body. A clean reference matters more than the model choice.
- Turnaround sheet (front, side, back, optionally 3/4): every view in its own cell with wide empty gutters; ears, tails, hair, coats and weapons must not touch or overlap a neighbouring view. If they need room, shrink every view or widen the canvas.
- When a part comes out wrong (long ears, tail, hair, hands, boots, hats), make a separate close-up reference of that part instead of re-rolling the whole body. Underclothes-only body base helps when a coat hides the silhouette; outer-clothes-only sheet helps when layers are confusing.
- Depth maps only after a clean reference exists, and they must match that reference's composition exactly.
- To produce missing views, a consistent-character image tool (Higgsfield Soul ID, an image model with the source image attached) can draw them. Higgsfield is an image and video service, not a mesh generator, and its API is paid: only with a key the user supplies.

### Generation hygiene
- Generate the WHOLE character in one job; do not make head and body separately. One job at a time, no re-rolling for luck: read the result, fix the input, then run again.
- Look at the grey mesh first. Before spending time on textures, test that the parts you must separate (head, hair and fringe, accessories, skirt) can actually be cut apart. If they cannot, regenerate from a better input rather than patching.
- A generated mesh is a draft: run `mesh-qa` / `meshcheck.py`, then retopo and UV (`blender-retopology-uv`), then bake (`blender-texture-baking`), rig, export (`blender-export-pipelines`).
- Rig check: quick-rig and play one simple motion; skeleton nodes and weights that fail there are fixed before any texture work.

### Texturing a generated character, part by part
- Pick the method per component: hosted or local re-texture for a constrained single part, multi-view redraw then projection bake, texture generated from the geometry, or plain flat colour (hair, metal, simple cloth). Hosted re-texture does not promise to keep patterns, topology, scale or axis: check the returned mesh before moving anything to the original.
- Work on a copy. Lock what is out of scope (face shape, skin tone, outfit silhouette). Keep the original UV and pattern positions; never re-draw "a similar border" in place of an upscale.
- Diagnose with three same-pose views: neutral grey (geometry and normals), unlit base colour (patch chain, no lighting), final shading. Grey blotches in the unlit view are baked shadow, a bad patch mask, a UV mismatch or islands bleeding; seams and fragments are face ownership or UV problems; holes or crossed surfaces in the grey view are geometry and cannot be fixed by texture.
- A repair mask must stick to the surface (baked into the UV, or stored as per-face-corner data that follows the skin). A mask keyed to world X/Y/Z stays in space and paints other body parts when the character moves. Test with the real animation (translate, turn head, raise arms, bend elbows), not only a camera orbit.
- Judge every part from front, back, both sides and 3/4, plus close-ups of face/neck, shoulders, wrists, waist, hem and shoes; hide hair or bows temporarily to inspect what is beneath. Parts not looked at are reported as not checked.

### Hosted services (optional, only with the user's own account)
- Tripo, Meshy and Rodin (Hyper3D) generate from text or images through paid APIs; each needs an account and an API key, which only the user can create and put in an environment variable. Never create the account, enter a key or buy credits for them. Higgsfield is the same for images and video.
- If the user has a key and asks for it, use the service's own installable skill rather than writing API calls from memory: `meshy-dev/meshy-3d-agent` (generate, rig, animate, print prep), `DeemosTech/rodin3d-skills` (Rodin Gen-2, image or text to 3D), `MeterLong/tripo-skills` (Tripo). Treat their output like any generated mesh: gate, retopo, UV, bake.
- None of these hosted routes has been tested by this skill. Say so; do not claim their quality or availability.

### Open models not tried here yet
TRELLIS.2 (Microsoft, MIT licence), Step1X-3D, Pixal3D and newer Hunyuan3D releases are candidates when Hunyuan3D-2.1 is not enough. Check the GPU memory and the missing page file before installing; try one on one reference and compare with `refcheck.py` before adopting it.
