"""Render a real anime model (VRoid CC0 sample, VRM) in a natural pose, toon shaded with ink lines.

    blender -b --factory-startup -P vroid.py -- --model PATH.vrm --out DIR [--hair-hue 0.0] [--eye-hue 0.0]
                                                [--hair-color #ff8fc8] [--eye-color #b07cff] [--pose t|relaxed|hip|reach|braid] [--res 1080] [--bg #f7e8f0]

Models: ~/.claude/bettermodel/assets/vroid/*/ (from opengameart.org "VRoid Studio CC0 models", released CC0 by
the VRoid Project). VRM is glTF 2.0, so it is imported as .glb; its toon (MToon) material is rebuilt here from the
base colour textures: diffuse -> Shader to RGB -> two-tone ramp, alpha kept for lashes and hair tips, and
Freestyle silhouette lines. Hue shifts recolour hair / irises without new textures. Default pose is the T-pose;
--pose gives a stance only when one is asked for. Writes portrait.png, three_quarter.png, full.png and model.blend.

Reference matching example (Astolfo, painted costume pack, 2026-11-16; T-pose unless the reference pose is asked for):
    --model "sendagaya_shino/Sendagaya Shino.vrm" --hair-from avatarsample_f/AvatarSample_F.vrm
    --texture "Tops_01=Astolfo Shirt.png,Bottoms_01=Astolfo Skirt.png,Hair_00_HAIR=Main Hair.png" --uv-fit Tops_01:shino --bare torso,arms --loose 0.006
    --remap "HAIR=#f0acb0:0.78,Bottoms_01=#d8737a:0.6!,Tops_01=#cf6672:0.6!,Tops_01@486 416 550 524=#ee8f9e:0.45!" --hair-from-extend 1.5 --hair-flare 0.3
    --shade "hair=#e6a8ac,braid=#e6a8ac,bottoms=#ab829c,tops=#e8d2d8" --eye-color "#5a3068:#d6aedf:#f6d2ee@0.34" --lash-color "#5a3346" --no-ahoge yes
    --restripe "Tops_01:2:2:3" --restripe-skip "484 404 552 526;455 370 575 412" --braid L --braid-color "#eaa8ab" --bows head,braid --hide "Accessory_01,HAIR_03,HAIR_02$" --collar-under "#b4505e"
    --erase-white Bottoms_01 --skirt-stripes "#fbf2f4" --quality max --bg "#f4f2f6"
    reference pose: add --pose braid --braid-root back (fist round the braid, other fist lifting the hem)
Emilia-style: --model "sendagaya_shino/Sendagaya Shino.vrm" --hair-extend 1.7 --remap "Tops_01=#ffffff:0.95,Bottoms_01=#ffffff:0.93,Shoes_01=#f2f0f6:0.85,HAIR=#eceaf4:0.82"
    --eye-color "#ae90ea" --sleeveless yes --frills "#ffffff:#c9b8ec" --pose reach --pet "#b9b7c4" --hair-tie "#7b5cc0" --hide "Accessory_01,HAIR_02$"
    --stockings "#f7f6fb:0.68:#6a4a9a" --wide-sleeves "#ffffff:#5d3f93:#d9b45a" --crown-braid "#e6e3ef" --flower "#ffffff:#b89be6" --gem "#3fbf7f"
    --buttons "#25222c" --skirt-stripes "#b6a3dc" --quality max --light 12,58 --bg "#f4f2f7"
"""
import math
import os
import shutil
import sys
import tempfile

import bpy
from mathutils import Euler, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default

MODEL = arg("--model", "")
OUT = os.path.abspath(arg("--out", os.path.join(os.getcwd(), "vroid")))     # absolute: Blender writes relative render paths elsewhere
HAIR_HUE = float(arg("--hair-hue", "0"))
EYE_HUE = float(arg("--eye-hue", "0"))
HAIR_COLOR = arg("--hair-color", "")
EYE_COLOR = arg("--eye-color", "")                      # e.g. #b07cff: paints the iris (grey first, so its detail stays)                    # e.g. #ff8fc8: paints light hair (hue shifts cannot colour white)
POSE = arg("--pose", "t")           # t (default: T-pose, arms out) | relaxed | hip | reach | braid (the reference pose: hand holds the braid, other lifts the hem)
# outfit and accessory edits, so one base model can wear a reference's look:
REMAP = arg("--remap", "")          # "Tops_01=#ffffff:0.8,Bottoms=#c23a48:0.35": repaint a texture by brightness, floor keeps it light
BRAID = arg("--braid", "")          # L or R: a long braid over that shoulder, in the hair colour
BOWS = arg("--bows", "")            # "head,braid": black ribbon bows on both sides of the head and/or the braid's end
BOW_COLOR = arg("--bow-color", "#2b2530")   # not pure black, so the toon shadow shows the loops' shape
SAILOR = arg("--sailor", "")        # collar colour, e.g. #c43b4b: sailor collar with two white stripes and a scarf
SCARF = arg("--scarf", "")          # neckerchief colour: a tied scarf where the collar's V closes
HAIR_FROM = arg("--hair-from", "")  # another VRoid .vrm: wear its hair instead (VRoid heads share one size)
HAIR_KEEP = arg("--hair-keep", "")  # "yes": keep the own hair under the borrowed one (as back hair)
HAIR_LEN = arg("--hair-length", "") # metres below the neck where the own hair ends; longer strands fold up to it
HIDE = arg("--hide", "")            # "Accessory_01,...": drop the faces of those materials (a tie, a vest)
CROP = arg("--crop", "")            # metres below the neck where the top ends: a crop top, the midriff shows
CUFFS = arg("--cuffs", "")          # sleeve cuff colour, with a white stripe inside it
SKIRT_STRIPES = arg("--skirt-stripes", "")  # two stripes of this colour round the skirt hem
QUALITY = arg("--quality", "medium")                      # low | medium | high (3 tones, rim light) | max (+ hair shine, blush, ink lines, soft cast shadows)
QL = {"low": 0, "medium": 1, "high": 2, "max": 3}.get(QUALITY, 1)
RES = int(arg("--res", str((720, 1080, 1440, 2160)[QL])))
LIGHT = arg("--light", "30,62" if QL >= 2 else "")   # key light azimuth,elevation (degrees)
HAIR_EXT = float(arg("--hair-extend", "1"))  # >1 stretches the own hair below the neck (1.7 = hip length becomes thigh length)
STOCKINGS = arg("--stockings", "")  # "#f6f4fa:0.62[:#6a4a9a]": thigh-highs painted on the legs up to 0.62 m, with a top band
WIDE = arg("--wide-sleeves", "")    # "#ffffff[:#5a3d8c[:#d9b45a]]": long flared detached sleeves, lower part and lining, gold trim and emblem
CROWN = arg("--crown-braid", "")    # colour: a braid over the top of the head, ear to ear
FLOWER = arg("--flower", "")        # "#ffffff:#b89be6": flower on the left side of the head (petals:centre)
GEM = arg("--gem", "")              # colour of a gem at the collar
BUTTONS = arg("--buttons", "")      # colour of a double row of buttons down the bodice
LASH = arg("--lash-color", "")      # tint lashes and eye lines (silver-haired bases have silver lashes)
NO_AHOGE = arg("--no-ahoge", "")    # "yes": cut the antenna strands sticking up from the crown
SLEEVELESS = arg("--sleeveless", "")  # "yes": drop the top's sleeves, bare shoulders and arms
FRILLS = arg("--frills", "")        # "#upper:#lower": two ruffle layers under the skirt hem
PET = arg("--pet", "")              # colour: a small cat sitting on the outstretched hand (with --pose reach)
HAIR_TIE = arg("--hair-tie", "")
SIDE_BRAID = arg("--side-braid", "")
DONOR_EXT = float(arg("--hair-from-extend", "1"))  # stretch the borrowed hair's sides and back below the ears (1.5: bob -> shoulder length)
FLARE = float(arg("--hair-flare", "0"))   # push hair tips outward below the ears (0.3 = 3 cm per 10 cm): flicked, messy ends
HAIR_SHADE = arg("--hair-shade", "")
SHADE = {k.strip().lower(): v.strip() for k, v in (p.split("=") for p in arg("--shade", "").split(",") if "=" in p)}   # "bottoms=#b88aa3,tops=#ccb3b8": shadow tint per material, measured from the reference (palette.py)
if HAIR_SHADE:
    SHADE.setdefault("hair", HAIR_SHADE)      # shadow tint for hair, e.g. #e3a6b2 for rose shadows on pink hair
SCARF_KNOT = arg("--scarf-knot", "")
TEXTURE = arg("--texture", "")      # "Tops_01=shirt.png,Bottoms_01=skirt.png": wear painted textures made for VRoid's garment templates
UV_FIT = arg("--uv-fit", "")        # "Tops_01:shino": move that garment's UVs onto VRoid Studio's newer shirt template (for painted shirt textures)
COLLAR_UNDER = arg("--collar-under", "")   # colour painted on the shoulders under a painted sailor collar (no skin peeking out)
ERASE_WHITE = arg("--erase-white", "")   # "Bottoms_01": paint a texture's white stripes out (use --skirt-stripes for exact ones)
HOLD_AT = [float(v) for v in arg("--hold-at", "0.11,0.12,0.015").split(",")]   # --pose braid: holding hand from its shoulder, metres (out, forward, up)
LIFT_AT = [float(v) for v in arg("--lift-at", "0.27,0.1,-0.27").split(",")]    # --pose braid: hem-lifting hand from its shoulder (out, forward, up)
HEAD_TURN = [float(v) for v in arg("--head-turn", "6,6,7").split(",")]          # --pose braid: head nod, turn, tilt in degrees (turn/tilt toward the holding side)
BRAID_ROOT = arg("--braid-root", "side")  # side | back: with --pose braid the braid starts at the far side of the nape and runs behind the neck
RESTRIPE = arg("--restripe", "")   # "Tops_01:2:2:3": redraw a painted collar's/cuffs' stripes: width, gap, offset from the outer edge (1024-px units)
RESTRIPE_SKIP = arg("--restripe-skip", "")   # "x0 y0 x1 y1;..." (1024 px, top-down): leave these boxes as painted (a tie, a scarf knot)
BARE = arg("--bare", "")            # "torso,arms": paint skin back under a painted top whose cut-outs (crop, short sleeves) show the body
LOOSE = float(arg("--loose", "0"))        # metres: the top stands off the body (sleeves twice as much): a loose, puffed blouse
SHEEN = arg("--sheen", "bottoms" if QL >= 3 else "")   # material name parts that get a satin sheen highlight (skirt by default at max)      # colour of the neckerchief knot and its ends (default: the scarf colour)  # L or R: a thin braid from behind that ear down past the jaw    # colour: gather the long hair's end on the character's left and tie it
STREAK = arg("--streak", "")        # colour of a light streak through the front bangs (e.g. #fff4f6)
BLUSH = arg("--blush", "#ff8f9f" if QL >= 3 else "")   # cheek blush painted into the face texture
BG = arg("--bg", "#f7e8f0").lstrip("#")
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
glb = os.path.join(tempfile.mkdtemp(), "model.glb")
shutil.copyfile(MODEL, glb)
bpy.ops.import_scene.gltf(filepath=glb)

meshes = [o for o in scene.objects if o.type == "MESH"]
arm = next((o for o in scene.objects if o.type == "ARMATURE"), None)

import bmesh
import mathutils.kdtree
from mathutils import Matrix, kdtree


def rest_bone(a, name):
    b = a.data.bones.get(name)
    return a.matrix_world @ b.head_local if b else None


def edit_world(o, fn):
    """Run fn(world_co) -> new world_co over a mesh's rest vertices (shape keys included)."""
    mw, mi = o.matrix_world, o.matrix_world.inverted()
    keys = o.data.shape_keys.key_blocks if o.data.shape_keys else []
    for v in o.data.vertices:
        w = mw @ v.co
        n = fn(w)
        if n != w:
            d = mi @ n - v.co
            v.co += d
            for k in keys:
                k.data[v.index].co += d


def drop_faces(o, test):
    """Delete the faces where test(material_name, world_centre) is true."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    names = [(s.material.name.lower() if s.material else "") for s in o.material_slots]
    mw = o.matrix_world
    dead = [f for f in bm.faces if test(names[f.material_index] if f.material_index < len(names) else "", mw @ f.calc_center_median())]
    bmesh.ops.delete(bm, geom=dead, context="FACES")
    bm.to_mesh(o.data)
    bm.free()
    return len(dead)


def srgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


NECK0 = rest_bone(arm, "J_Bip_C_Neck") if arm else None
HEADC = (rest_bone(arm, "J_Bip_C_Head") + Vector((0, -0.01, 0.07))) if arm else None
if LIGHT:
    _az, _el = (math.radians(float(v)) for v in LIGHT.split(","))
    LDIR = Vector((math.sin(_az) * math.cos(_el), math.cos(_az) * math.cos(_el), math.sin(_el)))
else:
    LDIR = Euler((math.radians(55), math.radians(35), math.radians(140))).to_matrix() @ Vector((0, 0, 1))
_face = next((o for o in meshes if o.name == "Face"), None)
_iris = [_face.matrix_world @ p.center for p in _face.data.polygons
         if p.material_index < len(_face.material_slots) and "iris" in _face.material_slots[p.material_index].material.name.lower()] if _face else []
EYEZ = (sum(p.z for p in _iris) / len(_iris)) if _iris else None   # iris centre: the cut between cast and ball shading hides inside the eyes

if HAIR_FROM and arm:                                    # wear another model's hair: same head size, so only a shift
    before = set(scene.objects)
    g2 = os.path.join(tempfile.mkdtemp(), "hair.glb")
    shutil.copyfile(HAIR_FROM, g2)
    bpy.ops.import_scene.gltf(filepath=g2)
    new = [o for o in scene.objects if o not in before]
    darm = next(o for o in new if o.type == "ARMATURE")
    delta = rest_bone(arm, "J_Bip_C_Head") - rest_bone(darm, "J_Bip_C_Head")
    donor = [o for o in new if o.type == "MESH" and o.name.lower().startswith("hair")]
    for o in donor:
        mw = o.matrix_world.copy()
        for md in list(o.modifiers):
            o.modifiers.remove(md)
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(Matrix.Translation(delta) @ mw)
        o.vertex_groups.clear()
        vg = o.vertex_groups.new(name="J_Bip_C_Head")    # rides on the head bone
        vg.add(range(len(o.data.vertices)), 1.0, "REPLACE")
        o.parent = arm
        o.matrix_parent_inverse = arm.matrix_world.inverted()
        o.modifiers.new("Armature", "ARMATURE").object = arm
        o["donor"] = 1
    for o in new:
        if o not in donor:
            bpy.data.objects.remove(o, do_unlink=True)
    own = [o for o in meshes if o.name.lower().startswith("hair")]
    hd = rest_bone(arm, "J_Bip_C_Head")
    for o in own if HAIR_KEEP else []:                   # keep its sides and back, drop its bangs (the borrowed ones show)
        drop_faces(o, lambda n, c: (c.y > hd.y + 0.02 and abs(c.x - hd.x) < 0.085 and c.z > hd.z)
                   or (c.y > hd.y - 0.005 and abs(c.x - hd.x) < 0.11 and c.z < hd.z + 0.06))   # front side locks too: folded short they turn into spikes
    if not HAIR_KEEP:
        for o in own:
            bpy.data.objects.remove(o, do_unlink=True)
    meshes = [o for o in scene.objects if o.type == "MESH"]

if (DONOR_EXT != 1 or FLARE) and arm:                    # sides and back of the hair: longer, tips flicked outward
    hd = rest_bone(arm, "J_Bip_C_Head")
    z0 = hd.z + 0.05

    def shape(w):
        if w.z >= z0 or (w.y > hd.y + 0.045 and abs(w.x - hd.x) < 0.06):
            return w                                     # crown and front bangs stay as they are
        drop = z0 - w.z
        z = z0 - drop * DONOR_EXT
        r = Vector((w.x - hd.x, w.y - hd.y, 0))
        out = r.normalized() * FLARE * drop * DONOR_EXT if r.length > 1e-4 else Vector((0, 0, 0))
        return Vector((w.x + out.x, w.y + out.y, z))
    for o in meshes:
        if o.name.lower().startswith("hair") and (o.get("donor") or not HAIR_FROM):
            edit_world(o, shape)

if HAIR_EXT != 1 and NECK0:                              # longer hair: stretch the own hair below the neck
    cut = NECK0.z - 0.02
    for o in meshes:
        if o.name.lower().startswith("hair") and not o.get("donor"):
            edit_world(o, lambda w: Vector((w.x, w.y, cut - (cut - w.z) * HAIR_EXT)) if w.z < cut else w)

if HAIR_LEN and NECK0:                                   # shorter hair: fold everything under the cut up to it, tips stay tapered
    cut = NECK0.z - float(HAIR_LEN)
    for o in meshes:
        if o.name.lower().startswith("hair") and not o.get("donor"):
            edit_world(o, lambda w: Vector((w.x, w.y, cut - (cut - w.z) * 0.12)) if w.z < cut else w)

BANDS = {}                                               # material name part -> [(attribute, from, to, "#hex")]: painted bands
if STREAK and arm:                                       # a lighter lock through the bangs, slightly off centre
    hd = rest_bone(arm, "J_Bip_C_Head")
    for o in meshes:
        if not o.name.lower().startswith("hair"):
            continue
        mw = o.matrix_world
        at = o.data.attributes.new("streak", "FLOAT", "POINT")
        vals = []
        for v in o.data.vertices:
            w = mw @ v.co
            k = max(0.0, 1 - abs(w.x - (hd.x - 0.012)) / 0.018) if (w.y > hd.y + 0.02 and w.z > hd.z + 0.02) else 0.0
            vals.append(k)
        at.data.foreach_set("value", vals)
    BANDS["hair"] = [("streak", 0.3, 9, STREAK)]

if NO_AHOGE and arm:                                     # strands that rise above the crown
    scalp = [body_o for body_o in meshes if body_o.name == "Body"]
    hd = rest_bone(arm, "J_Bip_C_Head")
    tops = []
    for bo in scalp:
        names_ = [(sl.material.name.lower() if sl.material else "") for sl in bo.material_slots]
        tops += [(bo.matrix_world @ p.center).z for p in bo.data.polygons if "hairback" in names_[p.material_index]]
    if tops:
        crown = max(tops)
        for o in meshes:
            if o.name.lower().startswith("hair"):
                drop_faces(o, lambda n, c: c.z > crown + 0.03 and abs(c.x - hd.x) < 0.08)

if HAIR_TIE and arm:                                     # gather the hair end on the character's left (-X) and tie it
    own = [o for o in meshes if o.name.lower().startswith("hair") and not o.get("donor")]
    pts = [(o, v.index, o.matrix_world @ v.co) for o in own for v in o.data.vertices if (o.matrix_world @ v.co).x < -0.05]
    if pts:
        zmin = min(p[2].z for p in pts)
        tz = zmin + 0.16
        ring = [p[2] for p in pts if abs(p[2].z - tz) < 0.02]
        cx_ = sum(p.x for p in ring) / len(ring)
        cy_ = sum(p.y for p in ring) / len(ring)
        for o, i, w in pts:
            if w.z < tz + 0.12:
                k = 0.55 if w.z < tz else 0.55 * (1 - (w.z - tz) / 0.12)
                n = Vector((w.x + (cx_ - w.x) * k, w.y + (cy_ - w.y) * k, w.z))
                o.data.vertices[i].co = o.matrix_world.inverted() @ n
        rad = max(0.012, sum(math.hypot(p.x - cx_, p.y - cy_) for p in ring) / len(ring) * 0.5)
        bpy.ops.mesh.primitive_torus_add(major_radius=rad, minor_radius=0.007, major_segments=32, minor_segments=10, location=(cx_, cy_, tz))
        tie = bpy.context.active_object
        tie.name = "HairTie"
        tie.data.materials.append(bpy.data.materials.new("HairTieMat"))
        tie.data.materials[0].use_nodes = True
        tie.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*[(int(HAIR_TIE.lstrip("#")[j:j + 2], 16) / 255) ** 2.2 for j in (0, 2, 4)], 1)
        vg = tie.vertex_groups.new(name="J_Bip_C_Head")  # follows the head like the hair does
        vg.add(range(len(tie.data.vertices)), 1.0, "REPLACE")
        tie.modifiers.new("Armature", "ARMATURE").object = arm
        meshes.append(tie)

for o in meshes:
    if o.name.lower().startswith("icosphere"):
        o.hide_render = True
body = next((o for o in meshes if o.name == "Body"), None)
if HIDE:                                                 # on every mesh, borrowed hair included (horns, ears, ties)
    keys = [k.strip().lower() for k in HIDE.split(",") if k.strip()]
    for o in meshes:
        drop_faces(o, lambda n, c: any((n.endswith(k[:-1]) if k.endswith("$") else k in n) for k in keys))   # key$ = only names ending so (the own, not the borrowed .001)


def bare_skin(o, zlo, zhi, halfw=0.2, navel=None):
    """VRoid makes the skin under clothes transparent: paint that band of the torso back in with the arm's skin tone."""
    import numpy as np
    sk = next(i for i, sl in enumerate(o.material_slots) if sl.material and "body" in sl.material.name.lower())
    img = next(n.image for n in o.material_slots[sk].material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image)
    W, H = img.size
    px = np.empty(W * H * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(H, W, 4)
    uv = o.data.uv_layers.active.data
    mw = o.matrix_world
    band, arm_m = np.zeros((H, W), bool), np.zeros((H, W), bool)

    def fill(mask, poly):                                # rasterise a UV polygon (fan of triangles)
        for k in range(1, len(poly) - 1):
            (ax, ay), (bx, by), (cx, cy) = poly[0], poly[k], poly[k + 1]
            x0, x1 = int(max(min(ax, bx, cx), 0)), int(min(max(ax, bx, cx) + 1, W))
            y0, y1 = int(max(min(ay, by, cy), 0)), int(min(max(ay, by, cy) + 1, H))
            if x1 <= x0 or y1 <= y0:
                continue
            X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(d) < 1e-9:
                continue
            l1 = ((by - cy) * (X - cx) + (cx - bx) * (Y - cy)) / d
            l2 = ((cy - ay) * (X - cx) + (ax - cx) * (Y - cy)) / d
            mask[y0:y1, x0:x1] |= (l1 >= -0.02) & (l2 >= -0.02) & (1 - l1 - l2 >= -0.02)
    for p in o.data.polygons:
        if p.material_index != sk:
            continue
        c = mw @ p.center
        poly = [(uv[li].uv.x * W, uv[li].uv.y * H) for li in p.loop_indices]
        if zlo < c.z < zhi and abs(c.x) < halfw:
            fill(band, poly)
        elif 0.3 < abs(c.x) < 0.45 and c.z > 1.0:        # T-pose forearms: bare skin, the reference tone
            fill(arm_m, poly)
    tone = np.median(px[arm_m][:, :3], axis=0)
    grow = band.copy()                                   # a few px past the UV island edge: else a light seam line shows down the back
    for _ in range(3):
        g = grow.copy()
        g[1:] |= grow[:-1]
        g[:-1] |= grow[1:]
        g[:, 1:] |= grow[:, :-1]
        g[:, :-1] |= grow[:, 1:]
        grow = g
    band |= grow & (px[..., 3] < 0.5)
    yy = np.linspace(-1, 1, H)[:, None] * np.ones((1, W))
    px[band, :3] = tone * (1 - 0.04 * yy[band])[:, None]    # a hint of gradient, not flat paint
    px[band, 3] = 1.0                                    # VRoid cuts the skin out (alpha 0) under clothes
    if navel is not None:                                # small soft navel where the front of the belly is
        best = min((p for p in o.data.polygons if p.material_index == sk), key=lambda p: ((mw @ p.center) - navel).length)
        cu = sum((uv[li].uv for li in best.loop_indices), Vector((0, 0))) / len(best.loop_indices)
        r = max(max(abs(uv[li].uv.x - cu.x) for li in best.loop_indices) * W, 4) * 0.35
        Y, X = np.ogrid[:H, :W]
        e = ((X - cu.x * W) / r) ** 2 + ((Y - cu.y * H) / (r * 1.8)) ** 2
        px[..., :3] *= np.where(e < 1, 0.78 + 0.22 * e, 1.0)[..., None]
    img.pixels.foreach_set(px.ravel())


def uv_fill(mask, poly):
    """Rasterise one UV polygon (pixel coords) into a bool mask."""
    import numpy as np
    H, W = mask.shape
    for k in range(1, len(poly) - 1):
        (ax, ay), (bx, by), (cx, cy) = poly[0], poly[k], poly[k + 1]
        x0, x1 = int(max(min(ax, bx, cx), 0)), int(min(max(ax, bx, cx) + 1, W))
        y0, y1 = int(max(min(ay, by, cy), 0)), int(min(max(ay, by, cy) + 1, H))
        if x1 <= x0 or y1 <= y0:
            continue
        X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(d) < 1e-9:
            continue
        l1 = ((by - cy) * (X - cx) + (cx - bx) * (Y - cy)) / d
        l2 = ((cy - ay) * (X - cx) + (ax - cx) * (Y - cy)) / d
        mask[y0:y1, x0:x1] |= (l1 >= -0.02) & (l2 >= -0.02) & (1 - l1 - l2 >= -0.02)


def paint_legs(o, top, rgb, band_rgb=None):
    """Thigh-high stockings: repaint the body texture of both legs up to height top, a band at the top edge."""
    import numpy as np
    sk = next(i for i, sl in enumerate(o.material_slots) if sl.material and "body" in sl.material.name.lower())
    img = next(n.image for n in o.material_slots[sk].material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image)
    W, H = img.size
    px = np.empty(W * H * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(H, W, 4)
    uv = o.data.uv_layers.active.data
    mw = o.matrix_world
    leg, band = np.zeros((H, W), bool), np.zeros((H, W), bool)
    for p in o.data.polygons:
        if p.material_index != sk:
            continue
        c = mw @ p.center
        if c.z < top and abs(c.x) > 0.004:
            poly = [(uv[li].uv.x * W, uv[li].uv.y * H) for li in p.loop_indices]
            uv_fill(band if (band_rgb and c.z > top - 0.035) else leg, poly)
    yy = np.linspace(-1, 1, H)[:, None] * np.ones((1, W))
    px[leg, :3] = np.array(rgb, np.float32) * (1 - 0.03 * yy[leg])[:, None]
    px[leg, 3] = 1.0
    if band_rgb:
        px[band, :3] = np.array(band_rgb, np.float32)
        px[band, 3] = 1.0
    img.pixels.foreach_set(px.ravel())


def tuck_waist(o, top):
    """Pull the skirt's top edge in onto the skin, so its inside does not show over a bare midriff."""
    from mathutils.bvhtree import BVHTree
    mw = o.matrix_world
    names = [(s.material.name.lower() if s.material else "") for s in o.material_slots]
    skin_f = [p for p in o.data.polygons if "body" in names[p.material_index]]
    verts = [mw @ v.co for v in o.data.vertices]
    tree = BVHTree.FromPolygons(verts, [list(p.vertices) for p in skin_f])
    bot = {v for p in o.data.polygons if "bottoms" in names[p.material_index] for v in p.vertices}
    mi = mw.inverted()
    for i in bot:
        w = verts[i]
        k = (w.z - (top - 0.035)) / 0.035                # 0 at 3.5 cm under the top, 1 at the top
        if k <= 0:
            continue
        loc, nrm, _, _ = tree.find_nearest(w)
        if loc is None:
            continue
        goal = loc + nrm * 0.004
        o.data.vertices[i].co = mi @ w.lerp(goal, min(k, 1) * 0.9)


def paint_spot(o, mat_key, at, radius, rgb, strength, aspect=1.0):
    """Soft spot painted into the texture of o's mat_key faces, centred under world point at (radius in metres)."""
    import numpy as np
    idx = [i for i, sl in enumerate(o.material_slots) if sl.material and mat_key in sl.material.name.lower()]
    if not idx:
        return
    img = next(n.image for n in o.material_slots[idx[0]].material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image)
    W, H = img.size
    mw = o.matrix_world
    uv = o.data.uv_layers.active.data
    best = min((p for p in o.data.polygons if p.material_index in idx), key=lambda p: ((mw @ p.center) - at).length)
    lp = list(best.loop_indices)
    cu = sum((uv[li].uv for li in lp), Vector((0, 0))) / len(lp)
    ws = [mw @ o.data.vertices[o.data.loops[li].vertex_index].co for li in lp]
    ratio = sum((uv[lp[i]].uv - uv[lp[i - 1]].uv).length for i in range(len(lp))) / max(sum((ws[i] - ws[i - 1]).length for i in range(len(lp))), 1e-6)
    r = radius * ratio * W
    px = np.empty(W * H * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(H, W, 4)
    Y, X = np.ogrid[:H, :W]
    e = ((X - cu.x * W) / (r * aspect)) ** 2 + ((Y - cu.y * H) / r) ** 2
    a = (strength * np.clip(1 - e, 0, 1) ** 1.5)[..., None]
    px[..., :3] = px[..., :3] * (1 - a) + np.array(rgb, np.float32) * a
    img.pixels.foreach_set(px.ravel())


def srgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def skin_fill(o, test, rgb=None):
    """Paint body-texture faces where test(world centre) holds with the forearm's skin tone, or rgb (alpha 1)."""
    import numpy as np
    sk = next(i for i, sl in enumerate(o.material_slots) if sl.material and "body" in sl.material.name.lower())
    img = next(n.image for n in o.material_slots[sk].material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image)
    W, H = img.size
    px = np.empty(W * H * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(H, W, 4)
    uv = o.data.uv_layers.active.data
    mw = o.matrix_world
    m, ref = np.zeros((H, W), bool), np.zeros((H, W), bool)
    for p in o.data.polygons:
        if p.material_index != sk:
            continue
        c = mw @ p.center
        poly = [(uv[li].uv.x * W, uv[li].uv.y * H) for li in p.loop_indices]
        if test(c):
            uv_fill(m, poly)
        elif 0.38 < abs(c.x) < 0.5 and c.z > 1.0:
            uv_fill(ref, poly)
    tone = np.array(rgb, np.float32) if rgb is not None else np.median(px[ref & (px[..., 3] > 0.5)][:, :3], axis=0)
    px[m, :3] = tone
    px[m, 3] = 1.0
    img.pixels.foreach_set(px.ravel())


if body and SLEEVELESS and NECK0:                        # bare shoulders: the shirt's sleeves go, the arms underneath get skin
    drop_faces(body, lambda n, c: "tops" in n and abs(c.x) > 0.13 and c.z > NECK0.z - 0.2)
    skin_fill(body, lambda c: 0.1 < abs(c.x) < 0.36 and c.z > NECK0.z - 0.16)

if body and BARE and NECK0:                              # skin under a painted top's transparent parts
    bz_ = [(body.matrix_world @ p.center).z for p in body.data.polygons
           if p.material_index < len(body.material_slots) and "bottoms" in body.material_slots[p.material_index].material.name.lower()]
    top_ = max(bz_) if bz_ else NECK0.z - 0.35
    if "torso" in BARE:
        sk_ = [body.matrix_world @ v.co for v in body.data.vertices if abs((body.matrix_world @ v.co).z - (top_ + 0.035)) < 0.01 and abs(v.co.x) < 0.02]
        nav = Vector((0, max(p.y for p in sk_) - 0.004, top_ + 0.035)) if sk_ else None
        bare_skin(body, top_ - 0.05, NECK0.z - 0.02, navel=nav)
        tuck_waist(body, top_)
        if SAILOR or COLLAR_UNDER:                       # under the sailor collar on the shoulders: collar colour, not skin peeking out
            skin_fill(body, lambda c: abs(c.x) > 0.058 and NECK0.z - 0.06 < c.z < NECK0.z + 0.01 and abs(c.x) < 0.15,
                      srgb(COLLAR_UNDER or SAILOR))
            if SAILOR:                                   # the top's V neckline repeats on the back: the flap covers it there
                skin_fill(body, lambda c: c.y < NECK0.y - 0.01 and abs(c.x) < 0.13 and NECK0.z - 0.2 < c.z < NECK0.z - 0.01, srgb(SAILOR))
    if "arms" in BARE:
        skin_fill(body, lambda c: 0.1 < abs(c.x) < 0.36 and c.z > NECK0.z - 0.16)

if body and STOCKINGS:
    parts = STOCKINGS.split(":")
    paint_legs(body, float(parts[1]) if len(parts) > 1 else 0.62, srgb(parts[0]), srgb(parts[2]) if len(parts) > 2 else None)

if BLUSH and arm:                                        # soft pink on both cheeks, under the eyes
    face = next((o for o in meshes if o.name == "Face"), None)
    if face:
        mw = face.matrix_world
        iris = [mw @ p.center for p in face.data.polygons if p.material_index < len(face.material_slots) and "iris" in face.material_slots[p.material_index].material.name.lower()]
        if iris:
            ez = sum(p.z for p in iris) / len(iris)
            for sgn in (-1, 1):
                side = [p for p in iris if p.x * sgn > 0]
                ex = sum(p.x for p in side) / max(1, len(side))
                cz = ez - 0.03
                pts = [mw @ v.co for v in face.data.vertices if abs((mw @ v.co).z - cz) < 0.008 and abs((mw @ v.co).x - ex) < 0.008]
                if pts:
                    front = max(pts, key=lambda p: p.y)
                    h = BLUSH.lstrip("#")
                    paint_spot(face, "face_00_skin", front, 0.014, [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], 0.3, aspect=1.6)

if body and CROP and NECK0:
    hem = NECK0.z - float(CROP)
    bz = [(body.matrix_world @ p.center).z for p in body.data.polygons
          if p.material_index < len(body.material_slots) and "bottoms" in body.material_slots[p.material_index].material.name.lower()]
    drop_faces(body, lambda n, c: "tops" in n and c.z < hem and abs(c.x) < 0.2)
    bm = bmesh.new()                                     # straighten the stair-stepped hem
    bm.from_mesh(body.data)
    names = [(sl.material.name.lower() if sl.material else "") for sl in body.material_slots]
    mw, mi = body.matrix_world, body.matrix_world.inverted()
    for e in bm.edges:
        tf = [f for f in e.link_faces if "tops" in names[f.material_index]]
        if len(tf) == 1 and len(e.link_faces) == 1:
            for v in e.verts:
                w = mw @ v.co
                if abs(w.x) < 0.2 and hem - 0.06 < w.z < hem + 0.05:
                    v.co = mi @ Vector((w.x, w.y, hem - 0.004))
    for v in bm.verts:                                   # a loose top: the hem stands off the body, less toward the chest
        w = mw @ v.co
        if abs(w.x) < 0.2 and hem - 0.01 < w.z < hem + 0.07 and any("tops" in names[f.material_index] for f in v.link_faces):
            r = Vector((w.x, w.y - 0.02, 0))
            if r.length > 1e-4:
                k = 1 - (w.z - hem) / 0.07
                v.co = mi @ (w + r.normalized() * 0.014 * max(0.0, min(k, 1)))
    bm.to_mesh(body.data)
    bm.free()
    top = max(bz) if bz else hem - 0.15
    skin = [body.matrix_world @ v.co for v in body.data.vertices if abs((body.matrix_world @ v.co).z - (top + 0.035)) < 0.01 and abs(v.co.x) < 0.02]
    navel = Vector((0, max(p.y for p in skin) - 0.004, top + 0.035)) if skin else None
    bare_skin(body, top - 0.05, hem + 0.025, navel=navel)
    tuck_waist(body, top)
if body and LOOSE and NECK0:                             # a loose blouse: the top stands off the body, puffed sleeves
    names_ = [(sl.material.name.lower() if sl.material else "") for sl in body.material_slots]
    tv = {v for p in body.data.polygons if "tops" in names_[p.material_index] for v in p.vertices}
    mw_, mi_ = body.matrix_world, body.matrix_world.inverted()
    groups_ = {}                                         # split seam vertices (sleeve/torso) move as one, else the seam opens
    for i in tv:
        w = mw_ @ body.data.vertices[i].co
        groups_.setdefault((round(w.x, 4), round(w.y, 4), round(w.z, 4)), []).append(i)
    for key_, ids in groups_.items():
        w = Vector(key_)
        if w.z > NECK0.z - 0.04:
            continue                                     # the neckline stays put
        n = sum(((mw_.to_3x3() @ body.data.vertices[i].normal) for i in ids), Vector()).normalized()
        k = LOOSE * (1.8 if abs(w.x) > 0.17 else 1.0)
        for i in ids:
            v = body.data.vertices[i]
            v.co = mi_ @ ((mw_ @ v.co) + n * k)

if body and SAILOR and NECK0:                            # the shirt's own collar would poke out of the sailor collar
    drop_faces(body, lambda n, c: "tops" in n and math.hypot(c.x - NECK0.x, c.y - NECK0.y) < 0.088 and c.z > NECK0.z - 0.075)

def edge_distance(o, mat_key, attr, pick):
    """Store on o, per vertex, the distance to the nearest boundary edge of the mat_key faces that pick(world_co) keeps."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    names = [(s.material.name.lower() if s.material else "") for s in o.material_slots]
    own = lambda f: f.material_index < len(names) and mat_key in names[f.material_index]
    mw = o.matrix_world
    edge_pts = []
    for e in bm.edges:
        if sum(1 for f in e.link_faces if own(f)) == 1:
            a, b = (mw @ v.co for v in e.verts)
            if pick(a) and pick(b):
                for t in (0, 0.25, 0.5, 0.75, 1):
                    edge_pts.append(a.lerp(b, t))
    used = {v.index for f in bm.faces if own(f) for v in f.verts}
    bm.free()
    kd = kdtree.KDTree(max(len(edge_pts), 1))
    for i, p in enumerate(edge_pts):
        kd.insert(p, i)
    kd.balance()
    at = o.data.attributes.get(attr) or o.data.attributes.new(attr, "FLOAT", "POINT")
    vals = [kd.find(mw @ v.co)[2] if (edge_pts and v.index in used) else 9.0 for v in o.data.vertices]
    at.data.foreach_set("value", vals)
    return len(edge_pts)


if body and SKIRT_STRIPES:                               # two stripes along the skirt hem
    mw = body.matrix_world
    bidx = {i for i, sl in enumerate(body.material_slots) if sl.material and "bottoms" in sl.material.name.lower()}
    vids = sorted({v for p in body.data.polygons if p.material_index in bidx for v in p.vertices})
    W = {i: mw @ body.data.vertices[i].co for i in vids}
    cx = sum(w.x for w in W.values()) / len(W)
    cy = sum(w.y for w in W.values()) / len(W)
    ang = {i: int((math.atan2(w.y - cy, w.x - cx) + math.pi) / (2 * math.pi) * 90) % 90 for i, w in W.items()}
    low = {}
    for i, w in W.items():
        for k in (ang[i] - 1, ang[i], ang[i] + 1):
            low[k % 90] = min(low.get(k % 90, 9), w.z)
    at = body.data.attributes.new("hem_d", "FLOAT", "POINT")
    vals = [9.0] * len(body.data.vertices)
    for i, w in W.items():
        vals[i] = w.z - low[ang[i]]
    at.data.foreach_set("value", vals)
    Ls = max(W[i].z for i in W) - min(W[i].z for i in W)   # two thin stripes close to the hem, sailor-skirt style
    BANDS["bottoms"] = [("hem_d", 0.055 * Ls, 0.085 * Ls, SKIRT_STRIPES), ("hem_d", 0.125 * Ls, 0.155 * Ls, SKIRT_STRIPES)]
if body and CUFFS:                                       # cuff band at the sleeve ends (T-pose: sleeves run along x)
    edge_distance(body, "tops", "cuff_d", lambda w: abs(w.x) > 0.22)   # only the sleeve ends, not seams at the shoulder
    BANDS["tops"] = [("cuff_d", -1, 0.032, CUFFS), ("cuff_d", 0.008, 0.0115, "#ffffff"), ("cuff_d", 0.016, 0.0195, "#ffffff")]


# ---------- toon materials from the model's own textures ----------
def braid_strands(nt, colour):
    """Per lobe: fine strand lines along its length, and darker ends where it tucks under the next lobe."""
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "X"
    wv.inputs["Scale"].default_value = 3.2
    wv.inputs["Distortion"].default_value = 2.5
    wv.inputs["Detail"].default_value = 2
    nt.links.new(tc.outputs["Generated"], wv.inputs["Vector"])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    ab = nt.nodes.new("ShaderNodeMath")
    ab.operation = "PINGPONG"
    ab.inputs[1].default_value = 0.5
    nt.links.new(sep.outputs["Z"], ab.inputs[0])
    end = nt.nodes.new("ShaderNodeMapRange")              # 1 in the middle of the lobe, 0.72 at its ends
    nt.links.new(ab.outputs[0], end.inputs[0])
    end.inputs[1].default_value, end.inputs[2].default_value = 0.0, 0.5
    end.inputs[3].default_value, end.inputs[4].default_value = 0.72, 1.0
    st = nt.nodes.new("ShaderNodeMapRange")               # strands 0.86..1
    nt.links.new(wv.outputs["Fac"], st.inputs[0])
    st.inputs[3].default_value, st.inputs[4].default_value = 0.9, 1.0
    k = nt.nodes.new("ShaderNodeMath")
    k.operation = "MULTIPLY"
    nt.links.new(end.outputs[0], k.inputs[0])
    nt.links.new(st.outputs[0], k.inputs[1])
    cv = nt.nodes.new("ShaderNodeCombineColor")
    for i in range(3):
        nt.links.new(k.outputs[0], cv.inputs[i])
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    m.blend_type = "MULTIPLY"
    m.inputs[0].default_value = 1.0
    nt.links.new(colour, m.inputs[6])
    nt.links.new(cv.outputs[0], m.inputs[7])
    return m.outputs[2]


def toon_from(mat):
    nt = mat.node_tree
    if nt is None:
        return
    tex = next((n for n in nt.nodes if n.type == "TEX_IMAGE"), None)
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    base = tuple(bsdf.inputs["Base Color"].default_value) if bsdf else (0.8, 0.8, 0.8, 1)
    img = None
    if bsdf and bsdf.inputs["Base Color"].is_linked:
        src = bsdf.inputs["Base Color"].links[0].from_node
        img = src.image if src.type == "TEX_IMAGE" else (tex.image if tex else None)
    elif tex:
        img = tex.image
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if img:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = img
        colour, alpha = t.outputs["Color"], t.outputs["Alpha"]
    else:
        rgb = nt.nodes.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = base
        colour, alpha = rgb.outputs[0], None
    name = mat.name.lower()
    hue = HAIR_HUE if "hair" in name else EYE_HUE if ("iris" in name or "eye" in name and "white" not in name) else 0
    if HAIR_COLOR and "hair" in name:
        h = HAIR_COLOR.lstrip("#")
        tint = nt.nodes.new("ShaderNodeMix")
        tint.data_type = "RGBA"
        tint.blend_type = "MULTIPLY"
        tint.inputs[0].default_value = 1.0
        tint.inputs[7].default_value = (*[(int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)], 1)
        nt.links.new(colour, tint.inputs[6])
        colour = tint.outputs[2]
    if LASH and ("eyelash" in name or "eyeline" in name):
        lt = nt.nodes.new("ShaderNodeMix")
        lt.data_type = "RGBA"
        lt.blend_type = "MULTIPLY"
        lt.inputs[0].default_value = 1.0
        lt.inputs[7].default_value = (*hexrgb(LASH), 1)
        nt.links.new(colour, lt.inputs[6])
        colour = lt.outputs[2]
    if EYE_COLOR and ":" in EYE_COLOR and "iris" in name:   # anime iris: dark top, mid, light bottom, from the iris's own greys
        spec, _, midpos = EYE_COLOR.partition("@")       # "dark:mid:light@0.3": the mid stop earlier makes a lighter iris
        stops = spec.split(":")
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(colour, bw.inputs[0])
        rp = nt.nodes.new("ShaderNodeValToRGB")
        rp.color_ramp.elements[0].color = (*hexrgb(stops[0]), 1)
        rp.color_ramp.elements[1].color = (*hexrgb(stops[-1]), 1)
        rp.color_ramp.elements[1].position = 0.92
        if len(stops) > 2:
            mid = rp.color_ramp.elements.new(0.5)
            mid.color = (*hexrgb(stops[1]), 1)
        src = bw.outputs[0]
        if midpos:                                       # the iris greys sit low (and linear): back to display values, then stretch 0..2*midpos
            gm = nt.nodes.new("ShaderNodeMath")
            gm.operation = "POWER"
            gm.inputs[1].default_value = 1 / 2.2
            nt.links.new(src, gm.inputs[0])
            src = gm.outputs[0]
            st = nt.nodes.new("ShaderNodeMapRange")
            st.inputs[2].default_value = float(midpos) * 2
            nt.links.new(src, st.inputs[0])
            src = st.outputs[0]
        nt.links.new(src, rp.inputs[0])
        colour = rp.outputs[0]
        hue = 0
    elif EYE_COLOR and "iris" in name:
        h = EYE_COLOR.lstrip("#")
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(colour, bw.inputs[0])
        lift = nt.nodes.new("ShaderNodeMapRange")          # grey 0..1 -> 0.4..1: the colour reads light and clear, pupil and rim stay darker
        lift.inputs[3].default_value = 0.4
        lift.inputs[4].default_value = 1.0
        nt.links.new(bw.outputs[0], lift.inputs[0])
        tint = nt.nodes.new("ShaderNodeMix")
        tint.data_type = "RGBA"
        tint.blend_type = "MULTIPLY"
        tint.inputs[0].default_value = 1.0
        tint.inputs[7].default_value = (*[(int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)], 1)
        nt.links.new(lift.outputs[0], tint.inputs[6])
        colour = tint.outputs[2]
        hue = 0
    for key, bands in BANDS.items():                     # stripes and cuffs, from a per-vertex edge distance
        if key not in name:
            continue
        for attr, a, b, hx in bands:
            at = nt.nodes.new("ShaderNodeAttribute")
            at.attribute_name = attr
            gt = nt.nodes.new("ShaderNodeMath")
            gt.operation = "GREATER_THAN"
            gt.inputs[1].default_value = a
            lt = nt.nodes.new("ShaderNodeMath")
            lt.operation = "LESS_THAN"
            lt.inputs[1].default_value = b
            both = nt.nodes.new("ShaderNodeMath")
            both.operation = "MULTIPLY"
            nt.links.new(at.outputs["Fac"], gt.inputs[0])
            nt.links.new(at.outputs["Fac"], lt.inputs[0])
            nt.links.new(gt.outputs[0], both.inputs[0])
            nt.links.new(lt.outputs[0], both.inputs[1])
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            nt.links.new(both.outputs[0], mx.inputs[0])
            nt.links.new(colour, mx.inputs[6])
            mx.inputs[7].default_value = (*hexrgb(hx), 1)
            colour = mx.outputs[2]
    if hue:
        hs = nt.nodes.new("ShaderNodeHueSaturation")
        hs.inputs["Hue"].default_value = (0.5 + hue) % 1.0
        nt.links.new(colour, hs.inputs["Color"])
        colour = hs.outputs["Color"]
    if name.startswith("braid") or "plait" in name:                       # strands along each lobe, darker where it tucks into the next
        colour = braid_strands(nt, colour)
    skin = any(k in name for k in ("skin", "body", "face"))
    hairy = "hair" in name or name.startswith("braid")
    tint = (0.95, 0.78, 0.78) if skin else (0.86, 0.72, 0.82) if hairy else (0.86, 0.79, 0.9)
    deep = (0.86, 0.62, 0.66) if skin else (0.72, 0.56, 0.72) if hairy else (0.7, 0.63, 0.82)
    for key_, hx_ in SHADE.items():
        if key_ in name and QL >= 2:
            tint = tuple(srgb(hx_))
            deep = tuple(c * c for c in tint)
            break
    if QL < 2:
        tint = (0.86, 0.76, 0.84)                        # the original two-tone look
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    sphere_n = face_geo = None
    if QL >= 2 and HEADC is not None and "face" in name and "skin" in name:
        geo = nt.nodes.new("ShaderNodeNewGeometry")      # anime faces: shade as a smooth ball, cast shadows still fall on it
        sub = nt.nodes.new("ShaderNodeVectorMath")
        sub.operation = "SUBTRACT"
        sub.inputs[1].default_value = HEADC
        nt.links.new(geo.outputs["Position"], sub.inputs[0])
        nrm = nt.nodes.new("ShaderNodeVectorMath")
        nrm.operation = "NORMALIZE"
        nt.links.new(sub.outputs[0], nrm.inputs[0])
        vm = nt.nodes.new("ShaderNodeMix")
        vm.data_type = "VECTOR"
        vm.inputs[0].default_value = 0.85
        nt.links.new(geo.outputs["Normal"], vm.inputs[4])
        nt.links.new(nrm.outputs[0], vm.inputs[5])
        n2 = nt.nodes.new("ShaderNodeVectorMath")
        n2.operation = "NORMALIZE"
        nt.links.new(vm.outputs[1], n2.inputs[0])
        nt.links.new(n2.outputs[0], diff.inputs["Normal"])
        sphere_n, face_geo = n2.outputs[0], geo
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    nt.links.new(diff.outputs[0], s2r.inputs[0])

    def step(at, soft=0.0):
        r = nt.nodes.new("ShaderNodeValToRGB")
        r.color_ramp.elements[0].color = (0, 0, 0, 1)
        if soft and QL >= 3:                              # painted look: a short soft blend instead of a hard cel edge
            r.color_ramp.interpolation = "EASE"
            r.color_ramp.elements[0].position = max(at - soft, 0.0)
            r.color_ramp.elements[1].position = at + soft
        else:
            r.color_ramp.interpolation = "CONSTANT"
            r.color_ramp.elements[1].position = at
        nt.links.new(s2r.outputs[0], r.inputs[0])
        return r.outputs[0]

    def mul(c, rgb):
        m = nt.nodes.new("ShaderNodeMix")
        m.data_type = "RGBA"
        m.blend_type = "MULTIPLY"
        m.inputs[0].default_value = 1.0
        m.inputs[7].default_value = (*rgb, 1)
        nt.links.new(c, m.inputs[6])
        return m.outputs[2]

    def pick(fac, a, b):
        m = nt.nodes.new("ShaderNodeMix")
        m.data_type = "RGBA"
        nt.links.new(fac, m.inputs[0])
        nt.links.new(a, m.inputs[6])
        nt.links.new(b, m.inputs[7])
        return m.outputs[2]

    face = "face" in name and "skin" in name
    bodyskin = skin and not face                         # arms and legs: a wide soft blend, a hard edge zig-zags over low-poly knees
    lit = step(0.32 if QL < 2 else 0.2 if face else 0.38 if bodyskin else 0.42, 0.22 if bodyskin else 0.12 if skin else 0.09)   # high/max: sun only, so 0 = cast shadow; faces shade only at the far edge
    if sphere_n is not None and EYEZ is not None:         # below the eyes: smooth ball shading only (no stray strand shadows on cheeks)
        dot = nt.nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        dot.inputs[1].default_value = LDIR
        nt.links.new(sphere_n, dot.inputs[0])
        sl = nt.nodes.new("ShaderNodeMath")
        sl.operation = "GREATER_THAN"
        sl.inputs[1].default_value = -0.45                # anime faces stay lit; only the far edge turns
        nt.links.new(dot.outputs["Value"], sl.inputs[0])
        sz = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(face_geo.outputs["Position"], sz.inputs[0])
        up = nt.nodes.new("ShaderNodeMath")
        up.operation = "GREATER_THAN"
        up.inputs[1].default_value = EYEZ - 0.004
        nt.links.new(sz.outputs["Z"], up.inputs[0])
        sel = nt.nodes.new("ShaderNodeMix")
        sel.data_type = "FLOAT"
        nt.links.new(up.outputs[0], sel.inputs[0])
        nt.links.new(sl.outputs[0], sel.inputs[2])
        lit_bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(lit, lit_bw.inputs[0])
        nt.links.new(lit_bw.outputs[0], sel.inputs[3])
        lit = sel.outputs[0]
    out_c = pick(lit, mul(colour, tint), colour)
    if QL >= 2:                                          # third tone: deep shadow in creases and under hair / chin
        out_c = pick(lit, pick(step(0.04, 0.03), mul(colour, deep), mul(colour, tint)), colour)
        lw = nt.nodes.new("ShaderNodeLayerWeight")       # thin rim of light on the lit side of the silhouette
        lw.inputs[0].default_value = 0.35
        rim = nt.nodes.new("ShaderNodeMath")
        rim.operation = "GREATER_THAN"
        rim.inputs[1].default_value = 0.82
        nt.links.new(lw.outputs["Facing"], rim.inputs[0])
        rl = nt.nodes.new("ShaderNodeMath")
        rl.operation = "MULTIPLY"
        nt.links.new(rim.outputs[0], rl.inputs[0])
        nt.links.new(lit, rl.inputs[1])
        rs = nt.nodes.new("ShaderNodeMath")
        rs.operation = "MULTIPLY"
        rs.inputs[1].default_value = 0.22
        nt.links.new(rl.outputs[0], rs.inputs[0])
        sc = nt.nodes.new("ShaderNodeMix")
        sc.data_type = "RGBA"
        sc.blend_type = "SCREEN"
        nt.links.new(rs.outputs[0], sc.inputs[0])
        nt.links.new(out_c, sc.inputs[6])
        sc.inputs[7].default_value = (1, 0.97, 0.98, 1)
        out_c = sc.outputs[2]
    if QL >= 3 and ("hair" in name or name.startswith("braid")) and HEADC is not None:
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")  # inner layers and roots darker: hair reads as layers, not a shell
        ao.inputs["Distance"].default_value = 0.04
        nt.links.new(colour, ao.inputs["Color"])
        dep = nt.nodes.new("ShaderNodeMapRange")
        nt.links.new(ao.outputs["AO"], dep.inputs[0])
        dep.inputs[3].default_value, dep.inputs[4].default_value = 0.7, 1.0
        geo2 = nt.nodes.new("ShaderNodeNewGeometry")     # lighter toward the crown
        sz2 = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geo2.outputs["Position"], sz2.inputs[0])
        cr = nt.nodes.new("ShaderNodeMapRange")
        nt.links.new(sz2.outputs["Z"], cr.inputs[0])
        cr.inputs[1].default_value, cr.inputs[2].default_value = HEADC.z - 0.25, HEADC.z + 0.08
        cr.inputs[3].default_value, cr.inputs[4].default_value = 0.9, 1.08
        k2 = nt.nodes.new("ShaderNodeMath")
        k2.operation = "MULTIPLY"
        nt.links.new(dep.outputs[0], k2.inputs[0])
        nt.links.new(cr.outputs[0], k2.inputs[1])
        cc = nt.nodes.new("ShaderNodeCombineColor")
        for i in range(3):
            nt.links.new(k2.outputs[0], cc.inputs[i])
        dm = nt.nodes.new("ShaderNodeMix")
        dm.data_type = "RGBA"
        dm.blend_type = "MULTIPLY"
        dm.inputs[0].default_value = 1.0
        nt.links.new(out_c, dm.inputs[6])
        nt.links.new(cc.outputs[0], dm.inputs[7])
        out_c = dm.outputs[2]
    sheen = [k.strip().lower() for k in SHEEN.split(",") if k.strip()]
    if QL >= 3 and (any(k in name for k in sheen) or name.startswith("bow")):   # satin: a soft-edged bright streak where light glances
        gl3 = nt.nodes.new("ShaderNodeBsdfGlossy")
        gl3.inputs["Roughness"].default_value = 0.45
        g3 = nt.nodes.new("ShaderNodeShaderToRGB")
        nt.links.new(gl3.outputs[0], g3.inputs[0])
        r3 = nt.nodes.new("ShaderNodeValToRGB")
        r3.color_ramp.elements[0].position = 0.35
        r3.color_ramp.elements[0].color = (0, 0, 0, 1)
        r3.color_ramp.elements[1].position = 0.6
        v3 = 0.16 if name.startswith("bow") else 0.38    # black satin: only a faint grey streak
        r3.color_ramp.elements[1].color = (v3, v3, v3, 1)
        nt.links.new(g3.outputs[0], r3.inputs[0])
        s3 = nt.nodes.new("ShaderNodeMix")
        s3.data_type = "RGBA"
        s3.blend_type = "SCREEN"
        nt.links.new(r3.outputs[0], s3.inputs[0])
        nt.links.new(out_c, s3.inputs[6])
        s3.inputs[7].default_value = (0.75, 0.74, 0.8, 1) if name.startswith("bow") else (1, 0.88, 0.9, 1)
        out_c = s3.outputs[2]
    if QL >= 3 and "bottoms" in name and PLEAT_C is not None:   # pleats: the faces that turn sideways sit in shade, as drawn
        g4 = nt.nodes.new("ShaderNodeNewGeometry")
        sub4 = nt.nodes.new("ShaderNodeVectorMath")
        sub4.operation = "SUBTRACT"
        nt.links.new(g4.outputs["Position"], sub4.inputs[0])
        sub4.inputs[1].default_value = PLEAT_C
        flat4 = nt.nodes.new("ShaderNodeVectorMath")
        flat4.operation = "MULTIPLY"
        nt.links.new(sub4.outputs[0], flat4.inputs[0])
        flat4.inputs[1].default_value = (1, 1, 0)
        nrm4 = nt.nodes.new("ShaderNodeVectorMath")
        nrm4.operation = "NORMALIZE"
        nt.links.new(flat4.outputs[0], nrm4.inputs[0])
        dot4 = nt.nodes.new("ShaderNodeVectorMath")
        dot4.operation = "DOT_PRODUCT"
        nt.links.new(nrm4.outputs[0], dot4.inputs[0])
        nt.links.new(g4.outputs["Normal"], dot4.inputs[1])
        ab4 = nt.nodes.new("ShaderNodeMath")
        ab4.operation = "ABSOLUTE"
        nt.links.new(dot4.outputs["Value"], ab4.inputs[0])
        mr4 = nt.nodes.new("ShaderNodeMapRange")
        nt.links.new(ab4.outputs[0], mr4.inputs[0])
        mr4.inputs[1].default_value, mr4.inputs[2].default_value = 0.62, 0.9
        mr4.inputs[3].default_value, mr4.inputs[4].default_value = 1.0, 0.0
        mx4 = nt.nodes.new("ShaderNodeMix")
        mx4.data_type = "RGBA"
        nt.links.new(mr4.outputs[0], mx4.inputs[0])
        nt.links.new(out_c, mx4.inputs[6])
        nt.links.new(mul(colour, tint), mx4.inputs[7])
        out_c = mx4.outputs[2]
    if QL >= 3 and "hair" in name and "plait" not in name:   # anime hair shine (plaits: strand lines instead, no plastic gloss) (not on the braid lobes: they read as beads): a hard-edged glossy band
        gl = nt.nodes.new("ShaderNodeBsdfGlossy")
        gl.inputs["Roughness"].default_value = 0.32
        g2 = nt.nodes.new("ShaderNodeShaderToRGB")
        nt.links.new(gl.outputs[0], g2.inputs[0])
        gs = nt.nodes.new("ShaderNodeValToRGB")
        gs.color_ramp.interpolation = "CONSTANT"
        gs.color_ramp.elements[0].color = (0, 0, 0, 1)
        gs.color_ramp.elements[1].position = 0.55
        gs.color_ramp.elements[1].color = (0.42, 0.42, 0.42, 1)
        nt.links.new(g2.outputs[0], gs.inputs[0])
        sh = nt.nodes.new("ShaderNodeMix")
        sh.data_type = "RGBA"
        sh.blend_type = "SCREEN"
        nt.links.new(gs.outputs[0], sh.inputs[0])
        nt.links.new(out_c, sh.inputs[6])
        sh.inputs[7].default_value = (1, 0.96, 0.97, 1)
        out_c = sh.outputs[2]
    if QL >= 2 and ("tops" in name or "bottoms" in name):   # inside of the cloth: its own print in shade, never lit like the outside
        bf = nt.nodes.new("ShaderNodeNewGeometry")
        mxb = nt.nodes.new("ShaderNodeMix")
        mxb.data_type = "RGBA"
        nt.links.new(bf.outputs["Backfacing"], mxb.inputs[0])
        nt.links.new(out_c, mxb.inputs[6])
        nt.links.new(mul(colour, tint), mxb.inputs[7])
        out_c = mxb.outputs[2]
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(out_c, em.inputs[0])
    if alpha is not None:
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        ms = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(alpha, ms.inputs[0])
        nt.links.new(tr.outputs[0], ms.inputs[1])
        nt.links.new(em.outputs[0], ms.inputs[2])
        nt.links.new(ms.outputs[0], out.inputs[0])
        try:
            mat.surface_render_method = "DITHERED"
        except Exception:
            pass
    else:
        nt.links.new(em.outputs[0], out.inputs[0])


def hexrgb(h):
    h = h.lstrip("#")
    return [(int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)]


def remap(key, colour, floor, keep_white=False):
    """Repaint every texture of materials named like key: new = colour * (floor + (1-floor) * brightness)."""
    import numpy as np
    target = np.array([int(colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)   # image pixels are sRGB, not linear
    done = set()
    for o in meshes:
        for sl in o.material_slots:
            m = sl.material
            if not m or key.lower() not in m.name.lower() or not m.node_tree:
                continue
            for n in m.node_tree.nodes:
                if n.type != "TEX_IMAGE" or not n.image or n.image.name in done:
                    continue
                img = n.image
                px = np.empty(len(img.pixels), np.float32)
                img.pixels.foreach_get(px)
                px = px.reshape(-1, 4)
                lum = px[:, :3] @ np.array([0.3, 0.59, 0.11], np.float32)
                white = (px[:, :3].max(1) - px[:, :3].min(1) < 0.1) if keep_white else np.zeros(len(px), bool)   # greys and whites (stripes, shirt folds) stay
                solid = px[:, 3] > 0.5
                top = np.percentile(lum[solid], 97) if solid.any() else 1.0
                k = np.clip(lum / max(top, 1e-4), 0, 1)
                new = target * (floor + (1 - floor) * k)[:, None]
                px[:, :3] = np.where(white[:, None], px[:, :3], new)
                img.pixels.foreach_set(px.ravel())
                done.add(img.name)


def fit_shino_shirt(x, y, cx, cy):
    """Sendagaya Shino's shirt UVs (1024 px, y down) -> VRoid Studio's shirt template that painted shirt textures use.
    Measured from both layouts: torso halves keep their order (front centre, back halves at the sides) but scale
    differently; sleeves are turned 90 degrees (Shino: length across, template: length down)."""
    if cy > 370:                                         # torso: shoulders y 400 -> 280, under-bust y 690 -> 500
        if 304 <= x <= 719:
            nx = 512 + (x - 512) * (280 / 415)
        elif x < 304:
            nx = 370 - (304 - x) * (105 / 215)
        else:
            nx = 652 + (x - 719) * (108 / 214)
        return nx, 280 + (y - 400) * 0.759
    if cx > 690:                                         # character's left sleeve -> template's right sleeve
        return 760 + (y - 10) / 355 * 264, 75 + (x - 697) / 172 * 157   # cap top y 75 .. cuff y 232
    if cx < 330:                                         # character's right sleeve -> template's left sleeve
        return (y - 10) / 355 * 264, 75 + (327 - x) / 172 * 157
    return 1000, 1000                                    # the shirt's own collar band and placket: onto empty texture, so they are dropped


FITS = {"shino": fit_shino_shirt}
for item in filter(None, UV_FIT.split(",")):
    key, name = item.split(":")
    fn = FITS[name.strip()]
    for o in meshes:
        idx = {i for i, sl in enumerate(o.material_slots) if sl.material and key.strip().lower() in sl.material.name.lower()}
        if not idx or not o.data.uv_layers:
            continue
        uvd = o.data.uv_layers.active.data
        for p in o.data.polygons:
            if p.material_index not in idx:
                continue
            cx = sum(uvd[l].uv.x for l in p.loop_indices) / p.loop_total * 1024
            cy = (1 - sum(uvd[l].uv.y for l in p.loop_indices) / p.loop_total) * 1024
            for l in p.loop_indices:
                nx, ny = fn(uvd[l].uv.x * 1024, (1 - uvd[l].uv.y) * 1024, cx, cy)
                uvd[l].uv = (nx / 1024, 1 - ny / 1024)

for item in filter(None, TEXTURE.split(",")):          # painted VRoid garment textures replace the model's own
    key, path = item.split("=", 1)
    img = bpy.data.images.load(path.strip())
    img.colorspace_settings.name = "sRGB"
    import numpy as np
    W_, H_ = img.size
    px_ = np.empty(W_ * H_ * 4, np.float32)
    img.pixels.foreach_get(px_)
    px_ = px_.reshape(H_, W_, 4)
    kl = key.strip().lower()
    if kl in ERASE_WHITE.lower():                        # white stripes -> the cloth colour beside them
        lum_ = px_[..., :3].mean(-1)
        sat_ = px_[..., :3].max(-1) - px_[..., :3].min(-1)
        solid_ = px_[..., 3] > 0.5
        white_ = solid_ & (sat_ < 0.15) & (lum_ > 0.6)
        cloth_ = solid_ & ~white_
        if cloth_.any() and white_.any():
            out_ = px_[..., :3].copy()
            fill_ = white_.copy()
            for _ in range(int(W_ * 40 / 1024)):         # grow the cloth colour inward from both sides of each stripe
                if not fill_.any():
                    break
                acc = np.zeros_like(out_)
                cnt = np.zeros(fill_.shape, np.float32)
                ok = ~fill_ & solid_
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    sh_ok = np.roll(ok, (dy, dx), (0, 1))
                    acc += np.where(sh_ok[..., None], np.roll(out_, (dy, dx), (0, 1)), 0)
                    cnt += sh_ok
                take = fill_ & (cnt > 0)
                out_[take] = acc[take] / cnt[take][:, None]
                fill_ &= ~take
            px_[..., :3] = out_
    if RESTRIPE and kl == RESTRIPE.split(":")[0].strip().lower():   # thin stripes, close together, near the collar's outer edge
        sw, sg, so = [max(1, int(round(float(v) * W_ / 1024))) for v in RESTRIPE.split(":")[1:4]]
        rgb_ = px_[..., :3]
        op_ = px_[..., 3] > 0.5
        mn_ = rgb_.min(-1)
        st_ = rgb_.max(-1) - mn_
        light = op_ & (st_ < 0.12) & (mn_ > 0.84)
        red = op_ & ~light
        kk_ = max(3, int(7 * W_ / 1024))
        Hh, Ww = red.shape
        y0 = np.clip(np.arange(Hh) - kk_, 0, Hh); y1 = np.clip(np.arange(Hh) + kk_ + 1, 0, Hh)
        x0 = np.clip(np.arange(Ww) - kk_, 0, Ww); x1 = np.clip(np.arange(Ww) + kk_ + 1, 0, Ww)

        def boxsum(m):
            ii = np.pad(m.astype(np.float32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
            return ii[y1][:, x1] - ii[y0][:, x1] - ii[y1][:, x0] + ii[y0][:, x0]
        frac = boxsum(red) / np.maximum(boxsum(op_), 1)     # share of collar colour among the cloth nearby (cut-outs do not count)
        skip = np.zeros_like(red)
        for bx in filter(None, RESTRIPE_SKIP.split(";")):
            a0, b0, a1, b1 = [float(v) for v in bx.split()]
            skip[int(H_ * (1 - b1 / 1024)):int(H_ * (1 - b0 / 1024)), int(W_ * a0 / 1024):int(W_ * a1 / 1024)] = True
        old_st = light & (frac >= 0.5) & ~skip           # the painted stripes: light lines with collar colour on both sides
        for _ in range(2):                               # and their soft edges
            old_st |= (np.roll(old_st, 1, 0) | np.roll(old_st, -1, 0) | np.roll(old_st, 1, 1) | np.roll(old_st, -1, 1)) & red & (mn_ > 0.55) & ~skip
        stripe_c = np.median(rgb_[old_st], axis=0) if old_st.any() else np.array([0.97, 0.95, 0.96], np.float32)
        out_ = rgb_.copy()
        todo = old_st.copy()
        for _ in range(int(16 * W_ / 1024)):              # paint them out with the collar colour beside them
            if not todo.any():
                break
            acc = np.zeros_like(out_); cnt = np.zeros(todo.shape, np.float32)
            okm = red & ~todo & ~old_st
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                o2 = np.roll(okm, (dy, dx), (0, 1))
                acc += np.where(o2[..., None], np.roll(out_, (dy, dx), (0, 1)), 0); cnt += o2
            take = todo & (cnt > 0)
            out_[take] = acc[take] / cnt[take][:, None]
            red |= take
            todo &= ~take
        shirt = light & (frac < 0.5)
        reach_ = red & ~skip
        dist = np.where(shirt, 0.0, 1e4).astype(np.float32)   # chamfer distance (near Euclidean): smooth stripe edges, no stair steps
        lim = so + 2 * sw + sg + 3
        for _ in range(int(lim * 1.5) + 2):
            d0 = dist
            for dy, dx, w8 in ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)):
                dist = np.minimum(dist, np.where(reach_, np.roll(d0, (dy, dx), (0, 1)) + w8, 1e4))
            dist = np.where(shirt, 0.0, dist)
        cov = np.zeros(red.shape, np.float32)
        for a_, b_ in ((so, so + sw), (so + sw + sg, so + 2 * sw + sg)):
            cov = np.maximum(cov, np.clip(np.minimum(dist - a_, b_ - dist) + 0.5, 0, 1))
        cov *= reach_
        out_ = out_ * (1 - cov[..., None]) + stripe_c * cov[..., None]
        px_[..., :3] = out_
    if UV_FIT and kl in UV_FIT.lower():  # template cut-outs (armholes) that land on the other mesh: close them
        for r in range(int(H_ * (1 - 470 / 1024)), int(H_ * (1 - 285 / 1024))):   # armhole rows only: below the crop hem
            solid = np.where(px_[r, :, 3] > 0.5)[0]                                 # the gap round a hanging tie must stay open
            if len(solid) < 2:
                continue
            gaps = np.where(np.diff(solid) > 1)[0]
            for g in gaps:
                a0, a1 = solid[g], solid[g + 1]
                mid = (a0 + a1) / 2 / W_
                if a1 - a0 < W_ * 0.2 and abs(mid - 0.5) > 0.06:   # not the neck opening in the middle
                    l_, r_ = px_[r, max(a0 - 4, 0)], px_[r, min(a1 + 4, W_ - 1)]   # a few px inside: past the ink outline
                    px_[r, a0 + 1:a1] = l_ if l_[:3].sum() > r_[:3].sum() else r_
        for r in range(int(H_ * (1 - 600 / 1024)), int(H_ * (1 - 280 / 1024))):   # torso rows down to the hem: grow past the left/right ends
            solid = np.where(px_[r, :, 3] > 0.5)[0]                                 # (the centre-back seam samples there)
            if len(solid) < 2 or (solid.min() > W_ * 0.4 and solid.max() < W_ * 0.6):  # below the hem only the tie is solid: leave it
                continue
            pad = int(W_ * 24 / 1024)
            a0, a1 = solid.min(), solid.max()
            ins = int(W_ * 6 / 1024)                     # well inside: past the ink outline, and the stripes are at their true height there
            px_[r, max(a0 - pad, 0):a0 + ins] = px_[r, min(a0 + ins, W_ - 1)]
            px_[r, a1 - ins + 1:min(a1 + 1 + pad, W_)] = px_[r, max(a1 - ins, 0)]
        band = px_[int(H_ * (1 - 330 / 1024)):int(H_ * (1 - 282 / 1024)), int(W_ * 300 / 1024):int(W_ * 720 / 1024)]
        bo = band[band[..., 3] > 0.5][:, :3]             # shoulder tops above the template's neckline: collar colour (the collar runs over them)
        bo = bo[(bo.max(1) - bo.min(1)) > 0.15]
        if len(bo):
            qb = np.round(bo * 16).astype(np.int32)
            kb = qb[:, 0] * 289 + qb[:, 1] * 17 + qb[:, 2]
            ub, cb = np.unique(kb, return_counts=True)
            collar_c = bo[kb == ub[np.argmax(cb)]].mean(0)
            ya, yb = int(H_ * (1 - 282 / 1024)), int(H_ * (1 - 235 / 1024))
            for xa, xb in ((290, 455), (570, 735)):
                blk = px_[ya:yb, int(W_ * xa / 1024):int(W_ * xb / 1024)]
                holes = blk[..., 3] < 0.5
                blk[holes, :3] = collar_c
                blk[holes, 3] = 1.0
        r0_, r1_ = int(H_ * (1 - 280 / 1024)), H_          # sleeve rows (template top): grow the cloth past its edges, else the armpit seam shows a hole
        sub = px_[r0_:r1_]
        opq = px_[px_[..., 3] > 0.5][:, :3]              # the cloth's main colour (most common): seams that map past the print get plain cloth
        qq = np.round(opq * 16).astype(np.int32)
        kk = qq[:, 0] * 289 + qq[:, 1] * 17 + qq[:, 2]
        uk, uc = np.unique(kk, return_counts=True)
        main_c = opq[kk == uk[np.argmax(uc)]].mean(0)
        side_cols = np.zeros(sub.shape[:2], bool)
        side_cols[:, :int(W_ * 290 / 1024)] = True
        side_cols[:, int(W_ * 735 / 1024):] = True
        for _ in range(int(W_ * 24 / 1024)):
            op = sub[..., 3] > 0.5
            acc = np.zeros(sub.shape[:2] + (3,), np.float32)
            cnt = np.zeros(sub.shape[:2], np.float32)
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                o2 = np.roll(op, (dy, dx), (0, 1))
                acc += np.where(o2[..., None], np.roll(sub[..., :3], (dy, dx), (0, 1)), 0)
                cnt += o2
            grow = ~op & (cnt > 0) & side_cols              # sleeve islands only: above the torso's neckline stays open
            if not grow.any():
                break
            sub[grow, :3] = main_c
            sub[grow, 3] = 1.0
        px_[r0_:r1_] = sub
    img.pixels.foreach_set(px_.ravel())
    for o in meshes:                                      # faces that would be fully transparent: gone, so no ghost outlines
        idx = {i for i, sl in enumerate(o.material_slots) if sl.material and key.strip().lower() in sl.material.name.lower()}
        if not idx or not o.data.uv_layers:
            continue
        uvd = o.data.uv_layers.active.data

        def alpha(u, v):
            return px_[min(int(v * H_), H_ - 1) % H_, min(int(u * W_), W_ - 1) % W_, 3]
        dead = set()
        for p in o.data.polygons:
            if p.material_index in idx:
                pts = [(uvd[l].uv.x, uvd[l].uv.y) for l in p.loop_indices]
                cu, cv = sum(a for a, _ in pts) / len(pts), sum(b for _, b in pts) / len(pts)
                samp = [(cu, cv)] + pts + [((a + cu) / 2, (b + cv) / 2) for a, b in pts]   # centre, corners, halfway in
                if sum(alpha(a, b) >= 0.5 for a, b in samp) <= len(samp) * 0.2:
                    dead.add(p.index)                    # (almost) all cut out: gone, else its silhouette draws a stray ink line
        if dead:
            bm_ = bmesh.new()
            bm_.from_mesh(o.data)
            bm_.faces.ensure_lookup_table()
            bmesh.ops.delete(bm_, geom=[bm_.faces[i] for i in dead], context="FACES")
            bm_.to_mesh(o.data)
            bm_.free()
    for o in meshes:
        for sl in o.material_slots:
            m = sl.material
            if m and key.strip().lower() in m.name.lower() and m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type == "TEX_IMAGE":
                        n.image = img

def region_remap(key, box, colour, floor, keep_white):
    import numpy as np
    target = np.array(srgb(colour), np.float32)
    x0, y0, x1, y1 = box
    for o in meshes:
        for sl in o.material_slots:
            m = sl.material
            if not m or key.lower() not in m.name.lower() or not m.node_tree:
                continue
            for n in m.node_tree.nodes:
                if n.type != "TEX_IMAGE" or not n.image:
                    continue
                img = n.image
                W, H = img.size
                px = np.empty(W * H * 4, np.float32)
                img.pixels.foreach_get(px)
                px = px.reshape(H, W, 4)
                ys, ye = int(H - y1 / 1024 * H), int(H - y0 / 1024 * H)   # box given top-down, pixels bottom-up
                xs, xe = int(x0 / 1024 * W), int(x1 / 1024 * W)
                blk = px[ys:ye, xs:xe]
                lum = blk[..., :3] @ np.array([0.3, 0.59, 0.11], np.float32)
                sat = blk[..., :3].max(-1) - blk[..., :3].min(-1)
                hit = (blk[..., 3] > 0.5) & (sat > 0.1 if keep_white else True)
                top = np.percentile(lum[hit], 97) if hit.any() else 1.0
                k = np.clip(lum / max(top, 1e-4), 0, 1)
                new = target * (floor + (1 - floor) * k)[..., None]
                blk[..., :3] = np.where(hit[..., None], new, blk[..., :3])
                px[ys:ye, xs:xe] = blk
                img.pixels.foreach_set(px.ravel())
                return


for item in filter(None, REMAP.split(",")):
    if "@" in item.split("=")[0]:
        key_box, rest = item.split("=")
        key, box = key_box.split("@")
        colour, _, fl = rest.partition(":")
        fl = fl or "0.6"
        region_remap(key.strip(), [float(v) for v in box.split(" ")], colour.strip(), float(fl.rstrip("!")), fl.endswith("!"))
        continue
    key, rest = item.split("=")
    colour, _, fl = rest.partition(":")
    fl = fl or "0.4"
    remap(key.strip(), colour.strip(), float(fl.rstrip("!")), fl.endswith("!"))   # "...:0.5!" keeps whites

PLEAT_C = None
if body:                                                 # skirt axis, for pleat shading
    bi_ = {i for i, sl in enumerate(body.material_slots) if sl.material and "bottoms" in sl.material.name.lower()}
    sk_ = [body.matrix_world @ body.data.vertices[v].co for p in body.data.polygons if p.material_index in bi_ for v in p.vertices]
    if sk_:
        PLEAT_C = Vector((sum(q.x for q in sk_) / len(sk_), sum(q.y for q in sk_) / len(sk_), 0))
for m in {s.material for o in meshes for s in o.material_slots if s.material}:
    toon_from(m)


# ---------- pose: arms down from the T-pose ----------
def bone(*names):
    if not arm:
        return None
    for n in names:
        b = arm.pose.bones.get(n)
        if b:
            return b
    return None


def turn(pb, deg_x=0, deg_y=0, deg_z=0):
    if pb is None:
        return
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = Euler((math.radians(deg_x), math.radians(deg_y), math.radians(deg_z)), "XYZ")


def world(bone_name, end="head"):
    b = arm.pose.bones.get(bone_name) if arm else None
    return (arm.matrix_world @ (b.head if end == "head" else b.tail)) if b else None


def aim(pb, child_head_name, goal):
    """Rotate pb about its head so the joint below it points at goal (world space; armature at identity)."""
    bpy.context.view_layer.update()
    head = arm.matrix_world @ pb.head
    cur = arm.matrix_world @ arm.pose.bones[child_head_name].head
    R = (cur - head).rotation_difference(goal - head).to_matrix().to_4x4()
    pb.matrix = Matrix.Translation(pb.head) @ R @ Matrix.Translation(-pb.head) @ pb.matrix


def fist(side):
    """Centre of the hole a curled hand makes, and its axis (index knuckle -> little knuckle)."""
    bpy.context.view_layer.update()
    pts = []
    for f in ("Index", "Middle", "Ring", "Little"):
        for k in (1, 2, 3):
            pb = arm.pose.bones.get(f"J_Bip_{side}_{f}{k}")
            if pb:
                pts.append(arm.matrix_world @ pb.head)
                if k == 3:
                    pts.append(arm.matrix_world @ pb.tail)
    th = arm.pose.bones.get(f"J_Bip_{side}_Thumb3")
    if th:
        pts.append(arm.matrix_world @ th.head)
    c = sum(pts, Vector()) / len(pts)
    ax = (arm.matrix_world @ arm.pose.bones[f"J_Bip_{side}_Index1"].head) - (arm.matrix_world @ arm.pose.bones[f"J_Bip_{side}_Little1"].head)
    return c, ax.normalized()


def reach(side, target, bend, curl=1.0):
    """Two-bone IK by hand: wrist at target, elbow bent toward the bend direction, fingers curled by curl."""
    up, lo, hd = (bone(f"J_Bip_{side}_{n}") for n in ("UpperArm", "LowerArm", "Hand"))
    rest = lambda pb: arm.matrix_world @ pb.bone.head_local
    l1, l2 = (rest(lo) - rest(up)).length, (rest(hd) - rest(lo)).length
    bpy.context.view_layer.update()
    S = arm.matrix_world @ up.head
    d = min(max((target - S).length, 1e-3), (l1 + l2) * 0.999)
    u = (target - S).normalized()
    a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(l1 * l1 - a * a, 0))
    p = bend - u * bend.dot(u)
    p = p.normalized() if p.length > 1e-4 else Vector((0, 0, -1))
    elbow = S + u * a + p * h
    aim(up, f"J_Bip_{side}_LowerArm", elbow)
    aim(lo, f"J_Bip_{side}_Hand", S + u * d)
    sgn = -1 if side == "L" else 1
    for f in ("Thumb", "Index", "Middle", "Ring", "Little"):
        for k in (1, 2, 3):
            if f == "Thumb":
                turn(bone(f"J_Bip_{side}_{f}{k}"), deg_y=-25 * sgn * curl)
            else:
                turn(bone(f"J_Bip_{side}_{f}{k}"), deg_z=-60 * sgn * curl * (0.8 if k == 1 else 1.0))
    bpy.context.view_layer.update()


def torso_rigid(o, key="tops"):
    """The shirt's body panel rides on the chest: its upper-arm weights tore the side open when an arm was raised.
    Sleeves (out past the shoulder joint) and the shoulder top keep their arm weights; the move fades in between."""
    if not (o and arm):
        return
    names = [(s.material.name.lower() if s.material else "") for s in o.material_slots]
    idx = {v for p in o.data.polygons if key in names[p.material_index] for v in p.vertices}
    chest_name = "J_Bip_C_UpperChest" if arm.data.bones.get("J_Bip_C_UpperChest") else "J_Bip_C_Chest"
    cg = o.vertex_groups.get(chest_name) or o.vertex_groups.new(name=chest_name)
    ua = {o.vertex_groups[n].index: n for n in ("J_Bip_L_UpperArm", "J_Bip_R_UpperArm") if o.vertex_groups.get(n)}
    if not ua:
        return
    joint = {s: rest_bone(arm, f"J_Bip_{s}_UpperArm") for s in ("L", "R")}
    mw = o.matrix_world
    for i in idx:
        v = o.data.vertices[i]
        w = mw @ v.co
        j = joint["L" if w.x * joint["L"].x > 0 else "R"]
        fx = min(max((abs(j.x) + 0.04 - abs(w.x)) / 0.03, 0.0), 1.0)    # 1 on the torso, 0 out on the sleeve
        fz = min(max((j.z - 0.02 - w.z) / 0.05, 0.0), 1.0)              # 1 below the armpit, 0 at the shoulder top
        f = fx * fz
        if f <= 0:
            continue
        moved = 0.0
        for ge in v.groups:
            if ge.group in ua and ge.weight > 0:
                d = ge.weight * f
                ge.weight -= d
                moved += d
        if moved:
            cur = next((ge.weight for ge in v.groups if ge.group == cg.index), 0.0)
            cg.add([i], cur + moved, "REPLACE")


if arm and POSE == "braid":
    torso_rigid(body)
    if body:                                             # the shoulder's skin sinks a little under the sleeve: no poke-through on the raised arm
        names_ = [(s.material.name.lower() if s.material else "") for s in body.material_slots]
        skin_v, cloth_v = set(), set()
        for p in body.data.polygons:
            (skin_v if "body" in names_[p.material_index] else cloth_v).update(p.vertices)
        jz = rest_bone(arm, "J_Bip_L_UpperArm").z
        mw_, mi_ = body.matrix_world, body.matrix_world.inverted()
        for i in skin_v - cloth_v:
            v = body.data.vertices[i]
            w = mw_ @ v.co
            if 0.09 < abs(w.x) < 0.18 and w.z > jz - 0.08:
                n = (mw_.to_3x3() @ v.normal).normalized()
                v.co = mi_ @ (w - n * 0.007)

if arm and POSE not in ("t", "tpose"):
    for side, sgn in (("L", -1), ("R", 1)):
        turn(bone(f"J_Bip_{side}_UpperArm"), deg_z=-68 * sgn)
        turn(bone(f"J_Bip_{side}_LowerArm"), deg_y=-12 * sgn, deg_z=-10 * sgn)
        turn(bone(f"J_Bip_{side}_Hand"), deg_z=-8 * sgn)
        for f in ("Index", "Middle", "Ring", "Little"):
            for k in (1, 2, 3):
                turn(bone(f"J_Bip_{side}_{f}{k}"), deg_z=-14 * sgn * (0.7 if k == 1 else 1.0))
    if POSE == "reach":                                  # character's right arm out to the side, palm down (a pet can sit on it)
        bpy.context.view_layer.update()
        so_ = rest_bone(arm, "J_Bip_R_UpperArm")
        reach("R", so_ + Vector((0.4, 0.12, -0.14)), Vector((0, -0.3, -1)), 0.15)
        turn(bone("J_Bip_C_Head"), deg_x=3, deg_y=4, deg_z=6)
    if POSE == "hip":
        turn(bone("J_Bip_R_UpperArm"), deg_z=55, deg_y=-30)
        turn(bone("J_Bip_R_LowerArm"), deg_y=-95)
    turn(bone("J_Bip_C_Head"), deg_x=4, deg_z=-4)
    turn(bone("J_Bip_C_Spine"), deg_z=2)
    if POSE == "braid":                                  # one hand holds the braid up by the shoulder, the other lifts the skirt hem
        hold = "L" if (BRAID or "L").upper() == "L" else "R"
        other = "R" if hold == "L" else "L"
        hs, os_ = (-1 if hold == "L" else 1), (-1 if other == "L" else 1)
        sh, so = rest_bone(arm, f"J_Bip_{hold}_UpperArm"), rest_bone(arm, f"J_Bip_{other}_UpperArm")
        turn(bone("J_Bip_C_Head"), deg_x=HEAD_TURN[0], deg_y=hs * HEAD_TURN[1], deg_z=hs * HEAD_TURN[2])
        turn(bone("J_Bip_C_Spine"), deg_z=-hs * 3)
        bpy.context.view_layer.update()
        reach(hold, sh + Vector((hs * HOLD_AT[0], HOLD_AT[1], HOLD_AT[2])), Vector((hs * 0.6, 0.1, -1)), 1.15)
        reach(other, so + Vector((os_ * LIFT_AT[0], LIFT_AT[1], LIFT_AT[2])), Vector((os_ * 0.6, -0.5, -0.6)), 1.05)
        if body:                                         # the free hand grips the hem in its fist and lifts it
            pinch = fist(other)[0]
            mw, mi = body.matrix_world, body.matrix_world.inverted()
            bidx = {i for i, sl in enumerate(body.material_slots) if sl.material and "bottoms" in sl.material.name.lower()}
            bv = {v for p in body.data.polygons if p.material_index in bidx for v in p.vertices}
            zs = [(mw @ body.data.vertices[i].co).z for i in bv]
            lo_z, hi_z = min(zs), max(zs)
            W = {i: mw @ body.data.vertices[i].co for i in bv}
            pa = math.atan2(pinch.y, pinch.x)

            def adist(w):
                d = math.atan2(w.y, w.x) - pa
                return abs((d + math.pi) % (2 * math.pi) - math.pi)
            ci = min((i for i, w in W.items() if w.z < lo_z + 0.03), key=lambda i: adist(W[i]))   # the hem point under the hand
            K = {}
            for i, w in W.items():
                near = max(0.0, 1 - adist(w) / 1.0)          # a wedge of the skirt round the hand, widest at the hem
                low = max(0.0, (hi_z - w.z) / (hi_z - lo_z))
                K[i] = (near ** 1.4) * (low ** 1.3)
            pull = pinch - W[ci]
            for it in range(5):                          # skirt bones bend the pull: measure the posed corner, correct, repeat
                for i, k in K.items():
                    if k > 0:
                        body.data.vertices[i].co += mi.to_3x3() @ (pull * k)
                body.data.update()
                bpy.context.view_layer.update()
                ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
                me_ = ev.to_mesh()
                posed = ev.matrix_world @ me_.vertices[ci].co
                ev.to_mesh_clear()
                pull = pinch - posed
                if pull.length < 0.004:
                    break
    bpy.context.view_layer.update()


def hair_over_clothes(gap=0.006):
    """Hair tips that end inside the collar or shirt: moved out onto the cloth (posed space, written back to rest)."""
    if not (arm and body):
        return
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    bev = body.evaluated_get(dg)
    bm_ = bev.to_mesh()
    names_ = [(sl.material.name.lower() if sl.material else "") for sl in body.material_slots]
    vw = [bev.matrix_world @ v.co for v in bm_.vertices]
    polys = [tuple(p.vertices) for p in bm_.polygons if p.material_index < len(names_) and "tops" in names_[p.material_index]]
    bev.to_mesh_clear()
    if not polys:
        return
    tree = BVHTree.FromPolygons(vw, polys)              # the cloth only: a tip between skin and shirt must count as inside
    nk = world("J_Bip_C_Neck")
    pb = arm.pose.bones["J_Bip_C_Head"]
    M = (arm.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted()).to_3x3().inverted()
    for o in [o for o in meshes if o.name.lower().startswith("hair")]:
        oev = o.evaluated_get(dg)
        me_ = oev.to_mesh()
        if len(me_.vertices) != len(o.data.vertices):
            oev.to_mesh_clear()
            continue
        mw = oev.matrix_world
        oi = o.matrix_world.inverted().to_3x3()
        moved = 0
        for v, vr in zip(me_.vertices, o.data.vertices):
            w = mw @ v.co
            if w.z > nk.z + 0.04:
                continue
            hit = tree.find_nearest(w, 0.05)
            if hit[0] is None:
                continue
            p_, n_ = hit[0], hit[1].normalized()
            sd = (w - p_).dot(n_)
            if sd < gap:
                vr.co += oi @ (M @ (n_ * (gap - sd)))
                moved += 1
        oev.to_mesh_clear()
        o.data.update()
    bpy.context.view_layer.update()


if arm and body:
    hair_over_clothes()
    hair_over_clothes()


# ---------- accessories ----------
def solid_mat(name, colour):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*hexrgb(colour), 1)
    toon_from(m)
    return m


def ball(name, loc, size, rot, mat, segs=24):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=segs // 2, radius=1, location=loc)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    o.rotation_euler = rot
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def blob(name, mat, M, shape=None, segs=28):
    """A sphere reshaped by shape(co) in its own unit space, then placed by matrix M."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=segs // 2, radius=1)
    o = bpy.context.active_object
    o.name = name
    if shape:
        for v in o.data.vertices:
            v.co = shape(v.co)
    o.data.transform(M)
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def surface(origin, toward, objs=None):
    """First hit from origin toward a point, on the posed meshes (objs: only these)."""
    dg = bpy.context.evaluated_depsgraph_get()
    d = (toward - origin).normalized()
    o = origin
    for _ in range(8):
        hit, loc, nrm, _, ob, _ = scene.ray_cast(dg, o, d)
        if not hit:
            return None, None
        if objs is None or ob.name in objs:
            return loc, nrm
        o = loc + d * 1e-4
    return None, None


FWD = Vector((0, 1, 0))                                  # the model faces +Y
hp = world("J_Bip_C_Head")
neck = world("J_Bip_C_Neck")
chest = world("J_Bip_C_UpperChest") or world("J_Bip_C_Chest")
hair_hex = HAIR_COLOR or "#ffb0d6"
hair_objs = {o.name for o in scene.objects if o.type == "MESH" and o.name.lower().startswith("hair")}


def frame(at, facing, roll=0.0):
    """Matrix at a point: y = facing, z = up as far as it can, rolled about y."""
    y = facing.normalized()
    x = Vector((0, 0, 1)).cross(y)
    x = x.normalized() if x.length > 1e-4 else Vector((1, 0, 0))
    z = y.cross(x)
    R = Matrix((x, y, z)).transposed().to_4x4()
    return Matrix.Translation(at) @ R @ Matrix.Rotation(math.radians(roll), 4, "Y")


def ribbon(name, rows, mat, thick=0.0012):
    """Open cloth strip from rows of points (each row: the columns across the ribbon)."""
    bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in row] for row in rows]
    for r in range(len(vs) - 1):
        for j in range(len(vs[r]) - 1):
            bm.faces.new((vs[r][j], vs[r][j + 1], vs[r + 1][j + 1], vs[r + 1][j])).smooth = True
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    so = o.modifiers.new("Thick", "SOLIDIFY")
    so.thickness = thick
    so.offset = 0
    return o


def bow(name, at, size, roll, mat, facing=FWD):
    """Ribbon bow from real folded ribbon: two flattened loops widening from the knot, a crease down each,
    a wrapped knot and two tails with V-cut ends."""
    F = frame(at, facing, roll)
    for sgn in (-1, 1):
        rows = []
        n = 30
        for i in range(n + 1):
            th = 0.12 + (2 * math.pi - 0.24) * i / n     # out along the front layer, round the tip, back along the back layer
            u = (1 - math.cos(th)) / 2                   # 0 at the knot, 1 at the tip
            c = Vector((sgn * size * 1.9 * u, size * 0.26 * math.sin(th), size * 0.28 * u))
            hw = size * (0.16 + 0.66 * u ** 0.75)            # tall outer end, like the reference's loops
            fold = -size * 0.09 * u * (1 if math.sin(th) > 0 else -1)   # a crease down the middle of each layer
            rows.append([F @ (c + Vector((0, fold * (1 - abs(t)), hw * t))) for t in (-1, -0.5, 0, 0.5, 1)])
        ribbon(f"{name}Loop{sgn}", rows, mat)
        rows = []
        for i in range(11):                              # tail: hangs down and out, V-cut at the end
            t = i / 10
            c = Vector((sgn * size * (0.12 + 0.42 * t), size * 0.14, -size * (0.15 + 1.25 * t)))
            hw = size * 0.2
            row = [c + Vector((hw * q * math.cos(0.3), 0, hw * q * math.sin(0.3) * sgn)) for q in (-1, 0, 1)]
            if i == 10:
                row[1] = row[1] + Vector((0, 0, size * 0.22))
            rows.append([F @ p for p in row])
        ribbon(f"{name}Tail{sgn}", rows, mat)
    blob(f"{name}Knot", mat, F @ Matrix.Translation((0, size * 0.1, 0)) @ Matrix.Diagonal((size * 0.26, size * 0.2, size * 0.34, 1)))


def braid_plait(prefix, pts, r0, mat, taper=0.35, pinch=None):
    """A real three-strand plait along a path: three hair tubes, each weaving side to side (sin) and front to back
    (sin of twice the angle), 120 degrees apart, crossing over one another every ~1.4 widths, thinning toward the end."""
    dense = []
    for i in range(len(pts) - 1):
        for k in range(8):
            dense.append(pts[i].lerp(pts[i + 1], k / 8))
    dense.append(pts[-1])
    L = [0.0]
    for i in range(1, len(dense)):
        L.append(L[-1] + (dense[i] - dense[i - 1]).length)
    Lt = L[-1] or 1.0
    period = r0 * 4.4
    dg_ = bpy.context.evaluated_depsgraph_get
    for k in range(3):
        cu = bpy.data.curves.new(f"{prefix}Strand{k}", "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth = r0 * 0.6
        cu.bevel_resolution = 4
        cu.use_fill_caps = True
        sp = cu.splines.new("POLY")
        sp.points.add(len(dense) - 1)
        for i, p in enumerate(dense):
            d = (dense[min(i + 1, len(dense) - 1)] - dense[max(i - 1, 0)]).normalized()
            side = d.cross(FWD)
            side = side.normalized() if side.length > 1e-4 else Vector((1, 0, 0))
            depth = side.cross(d).normalized()
            t = L[i] / Lt
            sq = min(1.0, 0.6 + 1.6 * t)                 # thinner where it leaves the hair
            if pinch:                                    # squeezed thin where a fist holds it
                sq = 1 - (1 - pinch[1]) * max(0.0, 1 - (p - pinch[0]).length / pinch[2]) ** 1.5
            r = r0 * (1 - taper * t) * sq
            ph = 2 * math.pi * L[i] / period + 2 * math.pi * k / 3
            q = p + side * (0.8 * r * math.sin(ph)) + depth * (0.45 * r * math.sin(2 * ph))
            sp.points[i].co = (q.x, q.y, q.z, 1)
            sp.points[i].radius = max(0.15, 1 - taper * t) * sq * (0.85 + 0.15 * abs(math.cos(ph)))
        ob = bpy.data.objects.new(f"{prefix}Strand{k}", cu)
        scene.collection.objects.link(ob)
        bpy.context.view_layer.update()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg_()))
        mo = bpy.data.objects.new(f"{prefix}Strand{k}Mesh", me)
        scene.collection.objects.link(mo)
        bpy.data.objects.remove(ob, do_unlink=True)
        me.materials.clear()
        me.materials.append(mat)
        for poly in me.polygons:
            poly.use_smooth = True


def braid_lobes(prefix, pts, r0, mat, taper=0.35):
    """Kept for callers: a real plait now (the old crossing-lobe beads read as a string of sausages)."""
    braid_plait(prefix, pts, r0, mat, taper)
    return
    n = len(pts)
    for i, p in enumerate(pts[:-1]):
        d = (pts[i + 1] - p).normalized()
        side_v = d.cross(FWD).normalized() if abs(d.dot(FWD)) < 0.95 else Vector((1, 0, 0))
        r = r0 * (1 - taper * i / n)
        alt = 1 if i % 2 else -1
        q = d.to_track_quat("Z", "Y").to_euler()
        lobe = ball(f"{prefix}{i}", p + side_v * alt * r * 0.5, (r * 0.95, r * 0.75, r * 1.45), q, mat)
        lobe.rotation_euler.rotate_axis("Y", math.radians(alt * 36))


BRAID_END = None
if hp and BRAID:
    sgn = 1 if BRAID.upper() == "R" else -1             # facing the camera, the character's left is -X (the viewer's right)
    hm = solid_mat("HairPlait", arg("--braid-color", hair_hex))   # "hair" in the name: hair shading and shine
    start = hp + Vector((sgn * 0.07, -0.03, -0.01))
    pinch_ = None
    if POSE == "braid":                                  # through the holding fist, then hanging from it
        side = "L" if sgn < 0 else "R"
        grip, ax = fist(side)
        if (grip - ax * 0.05 - neck).length > (grip + ax * 0.05 - neck).length:
            ax = -ax                                     # enter the fist from the neck side
        ent, ext = grip - ax * 0.05, grip + ax * 0.05
        if BRAID_ROOT == "back":                         # grows out of the hair behind the ear (root hidden inside the head), straight to the fist
            ctrl = [hp + Vector((sgn * 0.04, -0.02, 0.01)), hp + Vector((sgn * 0.075, -0.025, -0.06)),
                    Vector((neck.x + sgn * 0.09, neck.y - 0.03, ent.z - 0.01)), ent, grip, ext]
        else:
            ctrl = [start, start.lerp(ent, 0.5) + Vector((sgn * 0.03, 0.02, -0.05)), ent, grip, ext]
        low = Vector((ext.x + sgn * 0.03, ext.y + 0.01, hp.z - float(arg("--braid-drop", "0.62"))))   # how far below the head the held braid ends
        ctrl += [ext + ax * 0.04 + Vector((0, 0, -0.05)), ext.lerp(low, 0.5) + Vector((sgn * 0.02, 0.015, 0)), low]
        pinch_ = (grip, 0.3, 0.05)
        legs = None
    else:
        c_ = chest or hp                                 # out of the hair behind the ear, over the shoulder, down the front
        ctrl = [hp + Vector((sgn * 0.04, -0.02, 0.01)), hp + Vector((sgn * 0.075, -0.025, -0.06)),
                (neck or hp) + Vector((sgn * 0.085, 0.01, -0.07)), c_ + Vector((sgn * 0.11, 0.085, -0.02)),
                c_ + Vector((sgn * 0.12, 0.105, -0.2)), c_ + Vector((sgn * 0.125, 0.11, -0.42))]
        legs = None
        pinch_ = None
    pts = []
    if legs is None:                                     # Catmull-Rom through the control points, ~1 cm steps
        P = [ctrl[0]] + ctrl + [ctrl[-1]]
        for j in range(1, len(P) - 2):
            p0, p1, p2, p3 = P[j - 1], P[j], P[j + 1], P[j + 2]
            n = max(2, int((p2 - p1).length / 0.01))
            for i in range(n):
                t = i / n
                pts.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
        pts.append(ctrl[-1])
    else:
        for a, c, b, n in legs:                          # quadratic pieces
            for i in range(n):
                t = i / n
                pts.append((1 - t) ** 2 * a + 2 * (1 - t) * t * c + t * t * b)
        pts.append(legs[-1][2])
    braid_plait("Braid", pts, 0.03, hm, taper=0.4, pinch=pinch_)
    tip = pts[-1]
    for k in range(13):                                  # loose tail below the tie: many short strands side by side, a slight fan
        a = (k - 6) * 0.045
        ln = 0.04 + 0.012 * math.cos(k * 1.7)            # half-length of each strand (the ellipsoid's radius)
        ball(f"BraidTuft{k}", tip + Vector(((k - 6) * 0.0028 + math.sin(a) * ln, 0.004 * math.cos(k * 2.3), -ln - 0.004)), (0.0075, 0.0065, ln), (0, a, 0), hm)
    BRAID_END = tip

if hp and SIDE_BRAID and neck:
    sgn = 1 if SIDE_BRAID.upper() == "R" else -1
    sm_ = solid_mat("HairPlaitSide", arg("--braid-color", hair_hex))
    a_, c_, b_ = hp + Vector((sgn * 0.072, 0.0, 0.0)), hp + Vector((sgn * 0.085, 0.035, -0.09)), neck + Vector((sgn * 0.07, 0.07, -0.1))
    pts = [(1 - t) ** 2 * a_ + 2 * (1 - t) * t * c_ + t * t * b_ for t in (i / 14 for i in range(15))]
    braid_lobes("SideBraid", pts, 0.014, sm_, taper=0.3)
    for k in range(4):
        ball(f"SideTuft{k}", b_ + Vector(((k - 1.5) * 0.004, 0, -0.025)), (0.005, 0.004, 0.026), (0, (k - 1.5) * 0.2, 0), sm_)

if hp and BOWS:
    bm = solid_mat("Bow", BOW_COLOR)
    if "head" in BOWS:                                   # sit on the hair surface, upper sides of the head
        for sgn in (-1, 1):
            out = (Vector((0.62, 0.42, 0.8)) if sgn > 0 else Vector((-0.92, -0.3, 0.55))).normalized()   # one up front, one on the far side further back
            centre = hp + Vector((0, 0, 0.09))
            at, nrm = surface(centre + out * 0.5, centre, hair_objs)
            if at is None:
                at, nrm = hp + Vector((sgn * 0.1, 0.03, 0.15)), out
            bow(f"HeadBow{sgn}", at + nrm * 0.01, 0.027 if sgn > 0 else 0.024, -sgn * 22, bm, facing=(nrm * 0.6 + FWD) if sgn > 0 else (nrm + FWD * 0.3))
    if "braid" in BOWS and BRAID_END is not None:
        bow("BraidBow", BRAID_END + Vector((0, 0.024, 0.004)), 0.034, 8, bm)


if hp and CROWN:                                         # crown braid: ear to ear over the top, on the hair surface
    cm_ = solid_mat("BraidCrown", CROWN)
    c0 = hp + Vector((0, -0.005, 0.085))
    pts = []
    for k in range(29):
        a = math.radians(-82 + 164 * k / 28)
        d = Vector((math.sin(a), 0.2, math.cos(a))).normalized()
        at, nrm = surface(c0 + d * 0.5, c0, hair_objs)
        if at is not None:
            pts.append(at + nrm * 0.011)
    if len(pts) > 4:
        braid_lobes("Crown", pts, 0.017, cm_, taper=0.0)

if hp and FLOWER:                                        # flower on the character's left (viewer's right) side of the head
    pc, cc = (FLOWER.split(":") + ["#b89be6"])[:2]
    pm, cm2 = solid_mat("FlowerPetal", pc), solid_mat("FlowerCentre", cc)
    centre = hp + Vector((0, 0, 0.08))
    d = Vector((-0.85, 0.35, 0.5)).normalized()
    at, nrm = surface(centre + d * 0.5, centre, hair_objs)
    if at is not None:
        F = frame(at + nrm * 0.012, nrm * 0.5 + FWD)
        for i in range(6):
            th = math.radians(i * 60 + 15)
            blob(f"Petal{i}", pm, F @ Matrix.Rotation(th, 4, "Y") @ Matrix.Translation((0, 0.002, 0.017)) @ Matrix.Diagonal((0.011, 0.004, 0.019, 1)))
        blob("FlowerCentre", cm2, F @ Matrix.Translation((0, 0.006, 0)) @ Matrix.Diagonal((0.007, 0.005, 0.007, 1)))

if neck and GEM:                                         # gem at the collar, with a gold setting
    vz = neck.z - 0.045
    at, nrm = surface(Vector((neck.x, 1.0, vz)), Vector((neck.x, -1.0, vz)), {"Body"})
    if at is not None:
        blob("GemSetting", solid_mat("GemGold", "#d9b45a"), frame(at + nrm * 0.004, nrm) @ Matrix.Diagonal((0.012, 0.004, 0.014, 1)))
        blob("Gem", solid_mat("Gem", GEM), frame(at + nrm * 0.008, nrm) @ Matrix.Diagonal((0.008, 0.005, 0.01, 1)), segs=8)

if chest and BUTTONS:                                    # double row of buttons down the bodice
    bmat = solid_mat("Button", BUTTONS)
    top_z = chest.z - 0.06
    for row in range(4):
        for sgn in (-1, 1):
            z = top_z - row * 0.038
            at, nrm = surface(Vector((sgn * 0.03, 1.0, z)), Vector((sgn * 0.03, -1.0, z)), {"Body"})
            if at is not None:
                blob(f"Button{row}{sgn}", bmat, frame(at + nrm * 0.004, nrm) @ Matrix.Diagonal((0.0075, 0.004, 0.0075, 1)), segs=16)

if arm and WIDE:                                         # long flared detached sleeves hanging past the hands
    parts = WIDE.split(":")
    outer, lining, trim = parts + ["#ffffff", "#5a3d8c", "#d9b45a"][len(parts):]
    import numpy as np
    TW, TH = 2048, 1024                                  # u round the sleeve (front at 0.25), v = t down the sleeve
    U, T = np.meshgrid((np.arange(TW) + 0.5) / TW, (np.arange(TH) + 0.5) / TH)
    fa = np.abs(((U - 0.25) + 0.5) % 1.0 - 0.5) * 2 * np.pi
    v, uu = (T - 0.72) / 0.23, fa / 0.62
    wing = (v < 0.5) & (uu > 0.16 + v * 0.5) & (uu < 1.0 - v * 1.5) & (v > -0.02)
    feathers = wing & (np.sin(uu * 40) > -0.6 + v)          # notches along the wing: feathers
    body_ = (uu < 0.13) & (v > 0.05) & (v < 0.8)
    head_ = ((uu / 0.1) ** 2 + ((v + 0.01) / 0.06) ** 2) < 1
    tail = (v > 0.6) & (v < 0.95) & (uu < 0.1 + (v - 0.6) * 0.9) & (np.sin(uu * 55) > -0.3)
    emb = feathers | body_ | head_ | tail
    img_px = np.empty((TH, TW, 4), np.float32)
    img_px[...] = (*srgb(outer), 1)
    img_px[T > 0.66] = (*srgb(lining), 1)
    for a_, b_ in ((0.655, 0.672), (0.976, 1.01)):
        img_px[(T > a_) & (T < b_)] = (*srgb(trim), 1)
    img_px[emb] = (*srgb(trim), 1)
    simg = bpy.data.images.new("WideSleevePaint", TW, TH, alpha=False)
    simg.pixels.foreach_set(img_px.ravel())
    simg.pack()
    mo = bpy.data.materials.new("WideSleeve")
    mo.use_nodes = True
    tn = mo.node_tree.nodes.new("ShaderNodeTexImage")
    tn.image = simg
    mo.node_tree.links.new(tn.outputs["Color"], mo.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    toon_from(mo)
    ml = solid_mat("WideLining", lining)
    for side in ("L", "R"):
        up, el, wr = world(f"J_Bip_{side}_UpperArm"), world(f"J_Bip_{side}_LowerArm"), world(f"J_Bip_{side}_Hand")
        sgn = -1 if side == "L" else 1
        start = up.lerp(el, 0.45)
        axis = (wr - el).normalized()
        mid = wr + axis * 0.04
        level = abs(axis.z) < 0.6                        # arm held out: the sleeve drapes down from the forearm
        end = (wr - axis * 0.06 + Vector((0, 0.03, -0.4))) if level else (wr + axis * 0.1 + Vector((sgn * 0.04, 0.02, -0.34)))
        bm = bmesh.new()
        tl, el_, uvs = [], [], []
        rings, seg = 48, 64
        ring_v = []
        for i in range(rings + 1):
            t = i / rings
            c = (1 - t) ** 2 * start + 2 * (1 - t) * t * mid + t * t * end
            tan = (2 * (1 - t) * (mid - start) + 2 * t * (end - mid)).normalized()
            x = tan.cross(FWD)
            x = x.normalized() if x.length > 1e-4 else Vector((1, 0, 0))
            y = x.cross(tan).normalized()                # points forward, toward the camera
            r = 0.05 + 0.15 * t ** 1.4
            ring = []
            for j in range(seg):
                a = 2 * math.pi * j / seg
                ring.append(bm.verts.new(c + (x * math.cos(a) * 0.85 + y * math.sin(a)) * r))
                fa = abs(((a - math.pi / 2) + math.pi) % (2 * math.pi) - math.pi)   # 0 = front
                tl.append(t)
            ring_v.append(ring)
        for i in range(rings):
            for j in range(seg):
                a, b = ring_v[i][j], ring_v[i][(j + 1) % seg]
                c2, d2 = ring_v[i + 1][(j + 1) % seg], ring_v[i + 1][j]
                fc = bm.faces.new((a, d2, c2, b))            # wound so normals face out: the solidify copy goes inside
                fc.smooth = True
                j1 = j + 1                                   # the seam column wraps to u = 1
                uvs.append(((j / seg, i / rings), (j / seg, (i + 1) / rings), (j1 / seg, (i + 1) / rings), (j1 / seg, i / rings)))
        uvl = bm.loops.layers.uv.new("UVMap")
        for fc, quad in zip(bm.faces, uvs):
            for lp, (uu_, vv_) in zip(fc.loops, quad):
                lp[uvl].uv = (uu_, vv_)
        me = bpy.data.meshes.new(f"WideSleeve{side}")
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(f"WideSleeve{side}", me)
        scene.collection.objects.link(o)
        me.materials.append(mo)
        me.materials.append(ml)
        so = o.modifiers.new("Thick", "SOLIDIFY")
        so.thickness = 0.005
        so.offset = -1
        so.material_offset = 1                           # the inside shows the lining colour
        so.material_offset_rim = 1


def strip(name, rows, mat, closed=True, thick=0.002):
    """A cloth strip from rows of points (each row one ring or line), smooth shaded, slightly thick."""
    bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in row] for row in rows]
    n = len(vs[0])
    for r in range(len(vs) - 1):
        for j in range(n if closed else n - 1):
            k = (j + 1) % n
            bm.faces.new((vs[r][j], vs[r][k], vs[r + 1][k], vs[r + 1][j])).smooth = True
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    so = o.modifiers.new("Thick", "SOLIDIFY")
    so.thickness = thick
    so.offset = 0
    return o


if body and FRILLS:                                      # layered ruffles under the skirt hem
    up_c, lo_c = (FRILLS.split(":") + ["#c9b8ec"])[:2]
    mw = body.matrix_world
    bidx = {i for i, sl in enumerate(body.material_slots) if sl.material and "bottoms" in sl.material.name.lower()}
    W_ = [mw @ body.data.vertices[v].co for p in body.data.polygons if p.material_index in bidx for v in p.vertices]
    z0 = min(w.z for w in W_)
    W_ = [w for w in W_ if w.z < z0 + 0.06]               # the hem zone only
    cx_, cy_ = sum(w.x for w in W_) / len(W_), sum(w.y for w in W_) / len(W_)
    NB = 96
    low = {}
    for w in W_:
        b = int((math.atan2(w.y - cy_, w.x - cx_) + math.pi) / (2 * math.pi) * NB) % NB
        if b not in low or w.z < low[b].z:
            low[b] = w
    hem = []
    for b in range(NB):                                  # empty bucket: nearest filled one
        k = 0
        while (b + k) % NB not in low and (b - k) % NB not in low:
            k += 1
        hem.append(low.get((b + k) % NB) or low.get((b - k) % NB))
    for layer, (col, drop, out, waves) in enumerate(((lo_c, 0.06, 0.035, 26), (up_c, 0.04, 0.03, 22))):
        mat = solid_mat(f"Frill{layer}", col)
        rows = []
        for r, t in enumerate((0.0, 0.5, 1.0)):
            row = []
            for b in range(NB * 2):
                a = 2 * math.pi * b / (NB * 2)
                p = hem[(b // 2) % NB]
                d = Vector((math.cos(a - math.pi), math.sin(a - math.pi), 0))   # bucket angle runs from -pi
                rad = math.hypot(p.x - cx_, p.y - cy_)
                wave = 0.012 * math.sin(a * waves) * t
                row.append(Vector((cx_, cy_, 0)) + d * (rad - 0.004 + (out + wave) * t ** 1.3 - 0.002 * layer) + Vector((0, 0, p.z + 0.012 - drop * t)))
            rows.append(row)
        strip(f"Frill{layer}", rows, mat)

if arm and WIDE:                                         # a ruffle round the top of each wide sleeve
    rm = solid_mat("SleeveRuffle", WIDE.split(":")[0])
    for side in ("L", "R"):
        up, el = world(f"J_Bip_{side}_UpperArm"), world(f"J_Bip_{side}_LowerArm")
        c = up.lerp(el, 0.45)
        tan = (el - up).normalized()
        x = tan.cross(FWD)
        x = x.normalized() if x.length > 1e-4 else Vector((1, 0, 0))
        y = x.cross(tan).normalized()
        rows = []
        for t in (0.0, 0.5, 1.0):
            row = []
            for j in range(64):
                a = 2 * math.pi * j / 64
                rr = 0.05 + (0.028 + 0.008 * math.sin(a * 11)) * t
                row.append(c + (x * math.cos(a) * 0.85 + y * math.sin(a)) * rr - tan * (0.03 * t - 0.006))
            rows.append(row)
        strip(f"SleeveRuffle{side}", rows, rm)

if arm and PET:                                          # a small cat sitting on the right hand
    hand = (world("J_Bip_R_Hand") + world("J_Bip_R_Middle1")) / 2 + Vector((0, 0, 0.022))
    fm, dk, pk = solid_mat("PetFur", PET), solid_mat("PetEye", "#1c1a22"), solid_mat("PetPink", "#f2a7b8")
    F = frame(hand, FWD)
    blob("PetBody", fm, F @ Matrix.Translation((0, 0, 0.028)) @ Matrix.Diagonal((0.024, 0.02, 0.03, 1)))
    blob("PetHead", fm, F @ Matrix.Translation((0, 0.006, 0.072)) @ Matrix.Diagonal((0.027, 0.023, 0.024, 1)))
    for sgn in (-1, 1):
        bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.011, radius2=0.001, depth=0.022)
        ear = bpy.context.active_object
        ear.name = f"PetEar{sgn}"
        ear.data.transform(F @ Matrix.Translation((sgn * 0.014, 0.004, 0.094)) @ Matrix.Rotation(math.radians(-sgn * 18), 4, "Y"))
        ear.data.materials.append(fm)
        blob(f"PetEye{sgn}", dk, F @ Matrix.Translation((sgn * 0.009, 0.027, 0.075)) @ Matrix.Diagonal((0.0042, 0.002, 0.0055, 1)), segs=12)
        blob(f"PetPaw{sgn}", fm, F @ Matrix.Translation((sgn * 0.01, 0.016, 0.004)) @ Matrix.Diagonal((0.007, 0.009, 0.006, 1)), segs=12)
    blob("PetNose", pk, F @ Matrix.Translation((0, 0.029, 0.067)) @ Matrix.Diagonal((0.003, 0.002, 0.0022, 1)), segs=10)
    for k in range(7):                                   # tail curling up beside the body
        a = k / 6
        blob(f"PetTail{k}", fm, F @ Matrix.Translation((0.022 + 0.012 * math.sin(a * 2.4), -0.014, 0.008 + 0.05 * a)) @ Matrix.Diagonal((0.0065, 0.0065, 0.0075, 1)), segs=12)


def edge_distance_all(o, attr, pick):
    mw = o.matrix_world
    bm = bmesh.new()
    bm.from_mesh(o.data)
    pts = []
    for e in bm.edges:
        if e.is_boundary:
            a, b = (mw @ v.co for v in e.verts)
            if pick(a) and pick(b):
                pts += [a.lerp(b, t) for t in (0, 0.25, 0.5, 0.75, 1)]
    bm.free()
    kd = kdtree.KDTree(max(len(pts), 1))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    at = o.data.attributes.new(attr, "FLOAT", "POINT")
    at.data.foreach_set("value", [kd.find(mw @ v.co)[2] if pts else 9.0 for v in o.data.vertices])


def shell(name, keep, colour, lift=0.006, thick=0.004, bands=None, attr=None, outer=None, rigid="J_Bip_C_UpperChest", skin=None):
    """A layer cut from the top's own surface (so it fits the posed body): a sailor collar, a scarf front."""
    o = body.copy()
    o.data = body.data.copy()
    o.name = name
    scene.collection.objects.link(o)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    names = [(s.material.name.lower() if s.material else "") for s in o.material_slots]
    mw = o.matrix_world
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if "tops" not in names[f.material_index]
                               and not (skin and "skin" in names[f.material_index] and skin(mw @ f.calc_center_median()))], context="FACES")
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0005)   # UV seams (the back centre line) would get stripes
    if skin:                                             # the skin patch lies under the top: lift it to the top's surface, or the step shades as creases
        back_v = skin
        sv = {v for f in bm.faces if "skin" in names[f.material_index] for v in f.verts}
        tv = {v for f in bm.faces if "tops" in names[f.material_index] for v in f.verts}
        for v in sv - tv:
            v.co += v.normal * (LOOSE + 0.007)
        near = [v for v in bm.verts if v in sv or any(skin(mw @ v.co + Vector(d)) for d in ((0.02, 0, 0), (-0.02, 0, 0), (0, 0, 0.02), (0, 0, -0.02)))]
        bmesh.ops.remove_doubles(bm, verts=near, dist=0.006)
        tb = [v for v in bm.verts if v.is_boundary and v in tv]            # weld the patch's open edge onto the top's V edge: no seam, no ink line
        kd = mathutils.kdtree.KDTree(len(tb))
        for i, v in enumerate(tb):
            kd.insert(v.co, i)
        kd.balance()
        tmap = {}
        for v in bm.verts:
            if v.is_valid and v.is_boundary and v not in tv and v in sv:
                co, i, d = kd.find(v.co)
                if co is not None and d < 0.03:
                    tmap[v] = tb[i]
        bmesh.ops.weld_verts(bm, targetmap=tmap)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=2, use_grid_fill=True)
    mw = o.matrix_world
    vals = {v: keep(mw @ v.co) for v in bm.verts}         # keep() is a signed margin: > 0 inside, 0 on the edge
    made = set()
    for e in list(bm.edges):                             # split every edge where the margin changes sign, exactly at 0
        v0, v1 = e.verts
        f0, f1 = vals[v0], vals[v1]
        if (f0 > 0) != (f1 > 0) and abs(f0 - f1) > 1e-12:
            _, nv = bmesh.utils.edge_split(e, v0, f0 / (f0 - f1))
            vals[nv] = 0.0
            made.add(nv)
    for fc in list(bm.faces):                            # and join the two new points across each crossed face
        cut = [v for v in fc.verts if v in made]
        if len(cut) == 2 and not any(cut[1] in (e.other_vert(cut[0]),) for e in cut[0].link_edges):
            try:
                bmesh.utils.face_split(fc, cut[0], cut[1])
            except ValueError:
                pass
    bmesh.ops.delete(bm, geom=[fc for fc in bm.faces if sum(vals[v] for v in fc.verts) / len(fc.verts) <= 0], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    for f in bm.faces:
        f.material_index = 0
        f.smooth = True
    bm.to_mesh(o.data)
    bm.free()
    if skin:                                             # no ink inside the welded patch
        fm = o.data.attributes.new("freestyle_face", "BOOLEAN", "FACE")
        fm.data.foreach_set("value", [bool(skin(mw @ p.center, 0.01)) for p in o.data.polygons])
    o.data.materials.clear()
    if attr:
        BANDS[name.lower()] = bands
        edge_distance_all(o, attr, outer)
    o.data.materials.append(solid_mat(name, colour))
    if rigid and arm:                                    # ride on the chest only: the arm and shoulder weights crumpled it when an arm was raised
        o.vertex_groups.clear()
        vg = o.vertex_groups.new(name=rigid)
        vg.add(range(len(o.data.vertices)), 1.0, "REPLACE")
    d = o.modifiers.new("Lift", "DISPLACE")
    d.mid_level = 0
    d.strength = lift
    s = o.modifiers.new("Thick", "SOLIDIFY")
    s.thickness = thick
    s.offset = 1
    return o


if body and SAILOR and NECK0:                            # sailor collar: square flap at the back, over the shoulders, V in front
    N = NECK0
    VD = float(arg("--v-depth", "0.14"))                                           # depth of the V below the neck
    BACK = float(arg("--collar-back", "0.205"))                                     # how far the square back flap reaches below the neck

    def vhalf(dz):
        return 0.064 * max(0.0, 1 + dz / VD)

    def collar(c):                                       # signed margin (metres): > 0 inside the collar
        dz, ax, front = c.z - N.z, abs(c.x - N.x), c.y > N.y + 0.01
        outer = min(vhalf(dz) + 0.085 + 0.11 * max(0.0, (dz + 0.11) / 0.11) ** 2, 0.158)   # one smooth outer edge, V to shoulder
        neck_ = max(math.hypot(c.x - N.x, c.y - N.y) - (0.062 if front else 0.05), -0.03 - dz)                 # clear of the shirt's own neck band
        if front:
            m = min(ax - vhalf(dz), outer - ax, dz + VD)
        else:                                            # square back flap, and the same smooth edge over the shoulder
            m = max(min(dz + BACK, 0.115 - ax), min(dz + 0.11, outer - ax))   # narrow enough to stay on the back, not round the sides under the arms
        return min(m, neck_, dz + 0.22)

    def back_v(c, pad=0.0):                              # the top's V neckline also opens the back: the flap takes the skin there
        return c.y < N.y - 0.01 and abs(c.x - N.x) < 0.12 + pad and N.z - 0.14 - pad < c.z < N.z - 0.01

    def inner(c):                                        # the neckline and the V edges get no stripes
        dz, ax, front = c.z - N.z, abs(c.x - N.x), c.y > N.y + 0.01
        return (front and ax < vhalf(dz) + 0.008) or (math.hypot(c.x - N.x, c.y - N.y) < (0.075 if front else 0.1) and dz > (-0.045 if front else -0.09))

    shell("SailorCollar", collar, SAILOR, lift=0.01, bands=[("collar_d", 0.008, 0.0135, "#ffffff"), ("collar_d", 0.019, 0.0245, "#ffffff")],
          attr="collar_d", outer=lambda w: not inner(w) and (collar(w) < 0.006 or w.z < N.z - 0.17), skin=back_v)   # stripes only along the real edge and the hem
    if SCARF:
        def bib(c):
            dz, ax = c.z - N.z, abs(c.x - N.x)
            return min(c.y - (N.y + 0.01), dz + VD, -0.03 - dz, vhalf(dz) + 0.004 - ax)
        shell("ScarfFront", bib, SCARF, lift=0.003, thick=0.002)
        vz = world("J_Bip_C_Neck").z - VD - 0.015
        vtip, _ = surface(Vector((N.x, 1.0, vz)), Vector((N.x, -1.0, vz)), {"Body"})
        if vtip is not None:
            sm = solid_mat("Scarf", SCARF_KNOT or SCARF)
            sp = solid_mat("ScarfTail", SCARF)
            knot = vtip + Vector((0, 0.016, 0.012))
            blob("ScarfKnot", sm, frame(knot, FWD) @ Matrix.Diagonal((0.022, 0.015, 0.018, 1)))
            for sgn in (-1, 1):                              # the tied loops out to the sides, then the ends hanging down
                blob(f"ScarfLoop{sgn}", sm, frame(knot + Vector((sgn * 0.02, 0.0, 0.003)), FWD, sgn * 80) @ Matrix.Diagonal((0.009, 0.004, 0.016, 1)))
                blob(f"ScarfEnd{sgn}", sm, frame(knot + Vector((sgn * 0.019, 0.006, -0.042)), FWD, sgn * 30) @ Matrix.Diagonal((0.011, 0.003, 0.038, 1)),
                     shape=lambda c: Vector((c.x * (1.15 - 0.35 * c.z), c.y, c.z)))           # flat cloth ends that flare towards the hem
                blob(f"ScarfTail{sgn}", sp, frame(knot + Vector((sgn * 0.008, 0.001, -0.075)), FWD, sgn * 6) @ Matrix.Diagonal((0.013, 0.005, 0.07, 1)))
            for o_ in scene.objects:                         # the hanging ends must not drop a dark blot on the skirt
                if o_.name.startswith("Scarf"):
                    o_.visible_shadow = False

meshes = [o for o in scene.objects if o.type == "MESH"]

# ---------- frame, light, lines ----------
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
height = hi.z - lo.z
head_z = hi.z - height * 0.075
front_y = hi.y                                           # VRM 0.x characters face +Y once imported

sky = bpy.data.worlds.new("Sky")
scene.world = sky
sky.use_nodes = True
r, g, b = (int(BG[i:i + 2], 16) / 255 for i in (0, 2, 4))
sky.node_tree.nodes["Background"].inputs[0].default_value = (r ** 2.2, g ** 2.2, b ** 2.2, 1)
if QL >= 2:                                              # the backdrop must not light the model, or no shadow ever falls below the toon threshold
    wn = sky.node_tree
    lp = wn.nodes.new("ShaderNodeLightPath")
    dark = wn.nodes.new("ShaderNodeBackground")
    dark.inputs[0].default_value = (0, 0, 0, 1)
    ms = wn.nodes.new("ShaderNodeMixShader")
    wn.links.new(lp.outputs["Is Camera Ray"], ms.inputs[0])
    wn.links.new(dark.outputs[0], ms.inputs[1])
    wn.links.new(wn.nodes["Background"].outputs[0], ms.inputs[2])
    wn.links.new(ms.outputs[0], wn.nodes["World Output"].inputs[0])
sun = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN"))
scene.collection.objects.link(sun)
sun.data.energy = 4
sun.rotation_euler = (math.radians(55), math.radians(35), math.radians(140))
if LIGHT:                                                # key light from azimuth (0 = in front, + = viewer's left) and elevation, degrees
    az, el = (math.radians(float(v)) for v in LIGHT.split(','))
    to_light = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    sun.rotation_euler = (-to_light).to_track_quat('-Z', 'Y').to_euler()

scene.render.engine = "BLENDER_EEVEE"
scene.view_settings.view_transform = "Standard"
scene.eevee.taa_render_samples = (16, 32, 64, 128)[QL]
if QL >= 3:
    sun.data.angle = math.radians(1.0)                    # small soft edge; the toon ramp makes it crisp
    sun.data.shadow_maximum_resolution = 0.0002           # sub-mm shadow texels: bangs 1 cm off the forehead still shadow it
    sun.data.shadow_filter_radius = 0.5
    scene.eevee.shadow_pool_size = '1024'                 # 2048 ran the GPU out of memory with two renders at once
    scene.eevee.shadow_resolution_scale = 1.0
    for k, v in (("use_shadows", True), ("shadow_ray_count", 3), ("shadow_step_count", 12)):
        if hasattr(scene.eevee, k):
            setattr(scene.eevee, k, v)
scene.render.use_freestyle = True
scene.render.line_thickness_mode = "ABSOLUTE"
scene.render.line_thickness = 1.0 * RES / 1080
ls = scene.view_layers[0].freestyle_settings.linesets[0] if scene.view_layers[0].freestyle_settings.linesets else scene.view_layers[0].freestyle_settings.linesets.new("Lines")
ls.select_by_visibility = True
ls.select_silhouette = True
ls.select_border = False
ls.select_by_face_marks = True                          # no lines round eyes, brows, lashes, mouth: they are drawn already
ls.face_mark_negation = "EXCLUSIVE"
ls.face_mark_condition = "ONE"
for o in meshes:
    names = [(sl.material.name.lower() if sl.material else "") for sl in o.material_slots]
    skip = [any(k in n for k in ("eye", "brow", "lash", "mouth", "highlight", "iris")) for n in names]
    if not any(skip):
        continue
    attr = o.data.attributes.get("freestyle_face") or o.data.attributes.new("freestyle_face", "BOOLEAN", "FACE")
    attr.data.foreach_set("value", [skip[p.material_index] if p.material_index < len(skip) else False for p in o.data.polygons])
ls.select_crease = False
if ls.linestyle is None:
    ls.linestyle = bpy.data.linestyles.new("Ink")
ls.linestyle.color = (0.3, 0.1, 0.2)                    # dark plum, softer than black on light hair
ls.linestyle.use_length_min = True                     # drop stray dashes from inner layers (sleeve linings, cuffs)
ls.linestyle.length_min = 34 * RES / 1080
if QL >= 3:                                              # lines in each material's own dark colour, like painted line art
    import numpy as np
    for m in bpy.data.materials:
        col = None
        if m.node_tree:
            tex = next((n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
            if tex and tex.size[0]:
                px = np.empty(tex.size[0] * tex.size[1] * 4, np.float32)
                tex.pixels.foreach_get(px)
                px = px.reshape(-1, 4)[::97]
                px = px[px[:, 3] > 0.5]
                if len(px):
                    col = np.median(px[:, :3], axis=0)
            if col is None:
                rgb = next((n for n in m.node_tree.nodes if n.type == "RGB"), None)
                if rgb:
                    col = np.array(rgb.outputs[0].default_value[:3]) ** (1 / 2.2)
        if col is None:
            continue
        dark = np.clip(col * 0.42, 0, 1)
        dark = dark + (dark - dark.mean()) * 0.6           # a little more saturated than the cloth, like coloured line art
        m.line_color = (*np.clip(dark, 0, 1) ** 2.2, 1)
    cm = ls.linestyle.color_modifiers.new("Own colour", "MATERIAL")
    cm.material_attribute = "LINE"
    cm.blend = "MIX"
    cm.influence = 0.85
    scene.render.line_thickness = 0.8 * RES / 1080
if QL >= 3:                                              # ink-like lines: thicker across, thinner along the pen angle
    cal = ls.linestyle.thickness_modifiers.new("Pen", "CALLIGRAPHY")
    cal.orientation = math.radians(60)
    cal.thickness_min = 0.4
    cal.thickness_max = 1.0
    cal.blend = "MULTIPLY"


def camera(name, offset, target, lens):
    cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    scene.collection.objects.link(cam)
    cam.location = Vector(offset)
    cam.data.lens = lens
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    return cam


def render(cam, path, w, h):
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.filepath = path
    if os.path.exists(path):
        os.remove(path)
    bpy.ops.render.render(write_still=True)


cx = (lo.x + hi.x) / 2
hb = bone("J_Bip_C_Head")
if hb:                                                   # frame on the skeleton: bounds include stray helper geometry
    hp = arm.matrix_world @ hb.head
    cx = hp.x
    head_z = hp.z + 0.07
    feet = [arm.matrix_world @ b.tail for b in arm.pose.bones if "Foot" in b.name or "ToeBase" in b.name]
    ground = min((p.z for p in feet), default=lo.z) - 0.05
    height = head_z + 0.12 - ground
    lo = Vector((lo.x, lo.y, ground))
render(camera("Portrait", (cx + 0.05, front_y + 0.62 * height / 1.35, head_z - 0.04), (cx, front_y - 0.1, head_z - 0.09), 85), os.path.join(OUT, "portrait.png"), int(RES * 0.8), RES)
render(camera("ThreeQuarter", (cx + 0.75 * height, front_y + 1.45 * height, lo.z + height * 0.62), (cx, 0, lo.z + height * 0.55), 55), os.path.join(OUT, "three_quarter.png"), int(RES * 0.75), RES)
render(camera("Full", (cx + 0.25 * height, front_y + 1.6 * height, lo.z + height * 0.5), (cx, 0, lo.z + height * 0.48), 50), os.path.join(OUT, "full.png"), int(RES * 0.6), RES)
for img in bpy.data.images:                              # recoloured / repainted textures live only in memory: keep them in the file
    if img.is_dirty or (img.packed_file is None and img.source == "GENERATED"):
        try:
            img.pack()
        except RuntimeError:
            pass
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "model.blend"))
print("VROID_DONE", OUT, "height", round(height, 3), "bones", len(arm.pose.bones) if arm else 0)
