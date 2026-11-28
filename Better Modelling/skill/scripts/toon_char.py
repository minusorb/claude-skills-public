"""Turn an imported (downloaded) anime character into the house look: T-pose, two-tone toon shading, plum line art,
and renders from every side.

    blender -b MODEL.blend -P toon_char.py -- OUT_DIR [--tpose yes] [--tint "body=#fddac8@face"] [--shade "#e8b4bc"]
        [--shade-mat "hair=#d89aa4,skirt=#b8828e"] [--hsv "pupils=-0.16:1.3:1.2"] [--res 1440] [--views 8] [--save yes]

--tpose: arms straight out along X (upper arm, forearm, hand found by name: UpperArm / Forearm / Hand).
--tint "MAT=#hex@REF": recolour material MAT's texture so its median matches #hex (or REF's median: skin that should
  match the face; every material whose name contains MAT). --hsv "MAT=hue:sat:value" shifts a texture's colour. --shade: shadow tint for every material (multiplied), --shade-mat per material (name contains key).
Writes OUT_DIR/full.png, portrait.png, sides.jpg (8 views), and toon.blend with --save yes.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
out = os.path.abspath(argv[0])
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
os.makedirs(out, exist_ok=True)
RES = int(opt("--res", "1440"))
sc = bpy.context.scene
arm = next((o for o in sc.objects if o.type == "ARMATURE"), None)
meshes = [o for o in sc.objects if o.type == "MESH"]
srgb = lambda h: tuple((int(h.lstrip("#")[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))

# ---------- T-pose ----------
if arm and opt("--tpose", "yes") == "yes":
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    pb = arm.pose.bones
    find = lambda side, key: next((b for b in pb if key in b.name and (f"_{side}_" in b.name or b.name.endswith(f".{side}")
                                                                      or f"{side}_" in b.name.split(".")[-1])), None)
    for side, sx in (("L", None), ("R", None)):
        chain = [find(side, k) for k in ("UpperArm", "Forearm", "Hand")]
        if None in chain[:2]:
            print("TPOSE no arm chain", side)
            continue
        for i, b in enumerate(chain[:2]):
            nxt = chain[i + 1] if i + 1 < len(chain) and chain[i + 1] else None
            bpy.context.view_layer.update()
            h = (arm.matrix_world @ b.matrix).translation
            t = (arm.matrix_world @ nxt.matrix).translation if nxt else h + (arm.matrix_world.to_3x3() @ b.matrix.to_3x3() @ Vector((0, b.length, 0)))
            d = (t - h).normalized()
            want = Vector((1 if h.x > 0 else -1, 0, 0))
            q = d.rotation_difference(want)
            R = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h)
            b.matrix = arm.matrix_world.inverted() @ R @ arm.matrix_world @ b.matrix
        bpy.context.view_layer.update()
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in meshes:                                     # bake the pose into the meshes, then make it the rest pose
        mod = next((m for m in o.modifiers if m.type == "ARMATURE"), None)
        if mod:
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.armature_apply()
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in meshes:
        if o.vertex_groups:
            o.modifiers.new("Armature", "ARMATURE").object = arm

# ---------- toon materials ----------
def tex_of(m):
    return next((n for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None) if m and m.use_nodes else None


def median(img):
    a = np.array(img.pixels[:], np.float32).reshape(-1, 4)
    a = a[(a[:, 3] > 0.5) & (a[:, :3].sum(1) > 0.3)]
    return np.median(a[:, :3], 0) if len(a) else np.ones(3)


mats = {m.name: m for o in meshes for m in o.data.materials if m}
gain = {}
for item in filter(None, opt("--tint", "").split(",")):
    key, val = item.split("=")
    hexv, _, refm = val.partition("@")
    for m in [mm for n, mm in mats.items() if key.lower() in n.lower()]:
        t = tex_of(m)
        if not t:
            continue
        want = median(tex_of(next(mm for n, mm in mats.items() if refm.lower() in n.lower())).image) if refm else             np.array([int(hexv.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)])
        gain[m.name] = tuple(np.clip((want / np.maximum(median(t.image), 1e-3)) ** 2.2, 0.2, 4.0))   # pixels are sRGB, the shader multiplies linear
HSV = {k.strip().lower(): [float(x) for x in v.split(":")] for k, v in (p.split("=") for p in opt("--hsv", "").split(",") if "=" in p)}
SH = srgb(opt("--shade", "#e8b9c2"))
SHM = {k.strip().lower(): srgb(v) for k, v in (p.split("=") for p in opt("--shade-mat", "").split(",") if "=" in p)}
for name, m in mats.items():
    nt = m.node_tree
    t = tex_of(m)
    for n in [n for n in nt.nodes if n not in (t,)]:
        nt.nodes.remove(n)
    outn = nt.nodes.new("ShaderNodeOutputMaterial")
    if t:
        col = t.outputs["Color"]
        alpha = t.outputs["Alpha"]
    else:
        rgb = nt.nodes.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = (0.04, 0.035, 0.035, 1) if "shoe" in name.lower() or name == "mat" else (0.8, 0.8, 0.8, 1)
        col, alpha = rgb.outputs[0], None
    hk = next((k for k in HSV if k in name.lower()), None)
    if hk:                                               # hue shift : saturation : value, e.g. mauve irises to violet
        hs = nt.nodes.new("ShaderNodeHueSaturation")
        h_, s_, v_ = (HSV[hk] + [1, 1])[:3]
        hs.inputs["Hue"].default_value = (0.5 + h_) % 1.0
        hs.inputs["Saturation"].default_value = s_
        hs.inputs["Value"].default_value = v_
        nt.links.new(col, hs.inputs["Color"])
        col = hs.outputs["Color"]
    if name in gain:
        mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"
        mul.inputs[0].default_value = 1.0
        nt.links.new(col, mul.inputs[6]); mul.inputs[7].default_value = (*gain[name], 1)
        col = mul.outputs[2]
    dif = nt.nodes.new("ShaderNodeBsdfDiffuse")
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    nt.links.new(dif.outputs[0], s2r.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    shade = next((v for k, v in SHM.items() if k in name.lower()), SH)
    ramp.color_ramp.elements[0].color = (*shade, 1)
    ramp.color_ramp.elements[1].position = 0.12
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(s2r.outputs[0], ramp.inputs[0])
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs[0].default_value = 1
    nt.links.new(col, mix.inputs[6]); nt.links.new(ramp.outputs[0], mix.inputs[7])
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(mix.outputs[2], em.inputs[0])
    sh = em.outputs[0]
    if alpha is not None and t.image.alpha_mode != "NONE" and t.image.depth in (32, 64, 128):
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        ms = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(alpha, ms.inputs[0]); nt.links.new(tr.outputs[0], ms.inputs[1]); nt.links.new(em.outputs[0], ms.inputs[2])
        sh = ms.outputs[0]
        m.surface_render_method = "DITHERED"
    nt.links.new(sh, outn.inputs[0])

# ---------- light, lines, cameras ----------
for o in [o for o in sc.objects if o.type in ("LIGHT", "CAMERA")]:
    bpy.data.objects.remove(o)
sun = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN"))
sc.collection.objects.link(sun)
sun.data.energy = 4
sun.data.angle = math.radians(2)
dg = bpy.context.evaluated_depsgraph_get()
pts = [o.evaluated_get(dg).matrix_world @ Vector(c) for o in meshes for c in o.evaluated_get(dg).bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)])
hi = Vector([max(p[i] for p in pts) for i in range(3)])
ctr, H = (lo + hi) / 2, hi.z - lo.z
front = -1 if opt("--front", "-y") == "-y" else 1                      # which way the face looks
sun.rotation_euler = (Vector((0.45, front * 0.9, 0.75)).normalized() * -1).to_track_quat("-Z", "Y").to_euler()
world = sc.world or bpy.data.worlds.new("World")
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (*srgb("#f4f2f6"), 1)
bg.inputs[1].default_value = 1.0
lp = world.node_tree.nodes.new("ShaderNodeLightPath")
dark = world.node_tree.nodes.new("ShaderNodeBackground"); dark.inputs[0].default_value = (0, 0, 0, 1)
msx = world.node_tree.nodes.new("ShaderNodeMixShader")
world.node_tree.links.new(lp.outputs["Is Camera Ray"], msx.inputs[0])
world.node_tree.links.new(dark.outputs[0], msx.inputs[1]); world.node_tree.links.new(bg.outputs[0], msx.inputs[2])
world.node_tree.links.new(msx.outputs[0], world.node_tree.nodes["World Output"].inputs[0])
sc.render.engine = "BLENDER_EEVEE"
sc.view_settings.view_transform = "Standard"
sc.render.film_transparent = False
sc.render.use_freestyle = True
sc.render.line_thickness_mode = "ABSOLUTE"
sc.render.line_thickness = 1.1 * RES / 1080
vl = sc.view_layers[0]
ls = vl.freestyle_settings.linesets[0] if vl.freestyle_settings.linesets else vl.freestyle_settings.linesets.new("Lines")
ls.select_by_visibility = True
ls.select_silhouette = True
ls.select_border = False                               # imported meshes are split at UV seams: borders would ink every seam
ls.select_crease = False
if ls.linestyle is None:
    ls.linestyle = bpy.data.linestyles.new("Ink")
ls.linestyle.color = (0.25, 0.09, 0.14)
ls.linestyle.use_length_min = True
ls.linestyle.length_min = 30 * RES / 1080


def cam(name, target, dist_h, aspect, ang):
    c = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    sc.collection.objects.link(c)
    c.data.type = "ORTHO"
    c.data.ortho_scale = dist_h
    r = math.radians(ang)
    c.location = target + Vector((math.sin(r) * 5, front * math.cos(r) * 5, 0))
    c.rotation_euler = (target - c.location).to_track_quat("-Z", "Y").to_euler()
    return c


def shot(c, w, h, path):
    sc.camera = c
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


width = hi.x - lo.x
fullc = cam("Full", ctr, max(H, width * 0.75) * 1.06, 0.75, 0)
shot(fullc, int(RES * 0.75), RES, os.path.join(out, "full.png"))
head = Vector((ctr.x, ctr.y, hi.z - H * 0.17))
pc = cam("Portrait", head, H * 0.36, 1, 0)
shot(pc, RES, RES, os.path.join(out, "portrait.png"))
nv = int(opt("--views", "8"))
paths = []
for i in range(nv):
    c = cam(f"V{i}", ctr, max(H, width * 1.33) * 1.04, 0.6, 360 / nv * i)
    p = os.path.join(out, f"v{i}.png")
    shot(c, int(RES * 0.6), RES, p)
    paths.append(p)
if opt("--save", "yes") == "yes":
    sc.camera = fullc
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "toon.blend"))
print("TOON_DONE", out)
