## Character accuracy loop (any character from a picture: named, fan art, genderbend, OC)

What makes character-from-a-picture jobs land after "cursed" rounds (fan art, OCs, VTubers). Use it for every character picture.

**0. The picture on disk first.** A picture pasted in chat is not always saved: if no `[Image: source: ...]` path exists, ask once for it to be pasted again (that saves it) before building. Every comparison below needs the real file; work from a written description only when the user refuses.

**1. Source order: real model, franchise model, then a base.**
- Named character: download the real model (section "A named character").
- Genderbend / fan art of a named character: download that character's model for outfit and hair (Sketchfab API search, then the user's signed-in Chrome for login-only downloads), put them on a female/male base of the right build.
- Fandom OC ("X OC", "Serial Designation", a series name on the sheet): get a model FROM THAT SERIES and re-dress it (Murder Drones: alexandrstariy's Sketchfab models link full .blend files on Google Drive in the description; `python -m gdown <id>` downloads them without login). A generic anime base for a fandom OC was rejected ("aşırı kötü", hair wrong).
- Only then a VRoid base; image-to-3D last.

**2. Inventory against the picture, every round.** Crop the picture into regions (face, eyes, mouth, collar, chest, sleeves, belt/obi, cut-outs, hem, feet) and put the same crops of the render side by side at full size (a before / now / picture strip). Read every pair and write what differs. The user spots exactly the small things: a flat disc tongue, a lone off-centre button, slits that read as holes, a long black line from the eye to the ear, a dot on the cheek.
- Measure colours from the picture (dark/mid/light per region) instead of guessing; write them as sRGB.
- When the user crops a spot, find what it really is before changing anything (ray-pick from the review camera, hide candidates one by one): the "dot in the eye" was an earring at eye height, the "mole" was a pupil's cast shadow.

**3. Never delete what the user flags: fix it to look like the picture.** Removing the tongue made it worse ("sil demedim fixle dedim"). Ask with a picture of the reference detail only when it is truly ambiguous.

**4. Faces.**
- Keep 3D eyes. Painting the picture's eyes onto the face (warp + decal) looked "ultra cursed"; a painted mouth looked good from the front but "decal" from the side. Use 3D: shape keys for the expression (half-lidded EYE_Close ~0.6, smirk MTH_A/Fun), a real 3D tongue shaped like the drawing (pointed V, tip down, piercing ball + white glint), open the mouth enough that the inside shows above the tongue.
- Eye details are their own small meshes on the face, all with `visible_shadow = False`: dark pupil ellipsoids low in the visible part of the iris (the lid covers the top), a lid-shadow band from the eyelash card's top edge placed just behind the lash line, a short lash flick that stops where the face surface ends (ray-cast every point; drop the rest), an under-eye band touching the lower lid. Recolour brows to the picture (VRoid brows are near-white). Keep the model's own lashes.
- Earrings go on the real lobe (search the head vertices below the ear for the outermost one), never at eye height.

**5. Clothes.**
- Flat cel colour like the drawing: generated weave noise reads as dots ("texture gene olmamış").
- Dark cloth gets crushed by the view transform: a #4b525e base rendered near-black; raise the base until the render matches the picture's dark tone. Image pixels for byte images are sRGB: write hex/255, not `srgb()` linear values (that turned pale hair dark green).
- Procedural hair shaders (tint multiplies, glossy shine bands) override a recoloured texture: neutralise the multiply tints and the shine ramp too.
- Cut-outs follow the picture's construction (a shirt yoke ending in an edge, hip openings at the side seam), cut with `bisect_plane` along the edge, never by deleting faces by centre (stair steps). Long sleeves grow out of the shoulder (section scaled up over the first ~9 cm), never start with a hard box edge.

**6. Report like the user reads it.** Send before/after crops with a NEW file name each round (the same name looked unchanged), the full 8-view turnaround and face from front and both sides when asked to "show it fully". A subagent's PASS is not done: crop-review its model the same way before showing it.
