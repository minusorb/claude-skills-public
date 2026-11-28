"""Put img3d_repaint.py's painting back on the VRoid scene and render it.

    blender -b model.blend -P img3d_apply.py -- REPAINT_DIR mesh.npz OUT_DIR [--res 1600] [--frames 8] [--keep Face]

Objects named in --keep stay as they were (the VRoid face: its eyes are cleaner than any repaint). Materials with a
baked texture show the painted texture (alpha from the original, so cut-outs and hair tips stay). Every other object
shows its baked vertex colours. The painting already holds light and shade, so materials are flat; the scene's
Freestyle line art stays. Writes turn_000.png ..., portrait.png and repainted.blend.
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
rdir, npz_path, out = argv[:3]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
RES, FRAMES = int(opt("--res", "1600")), int(opt("--frames", "8"))
KEEP = [k for k in opt("--keep", "Face").split(",") if k]
os.makedirs(out, exist_ok=True)
scene = bpy.context.scene
meta = json.load(open(os.path.join(rdir, "repaint.json")))
vcol = np.load(os.path.join(rdir, "vcol.npy"))
d = np.load(npz_path)
vert_obj = d["vert_obj"]
obj_names = [str(x) for x in d["obj_names"]]
tex_by_mat = {v["material"]: v for v in meta["textures"].values()}


def _tex(nt, img):
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = img
    t.interpolation = "Cubic"
    return t.outputs["Color"]


def _attr(nt):
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = "Paint"
    return a.outputs["Color"]


def flat_material(name, colour_fn, alpha_img=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(colour_fn(nt), em.inputs["Color"])
    if alpha_img is not None:
        ta = nt.nodes.new("ShaderNodeTexImage")
        ta.image = alpha_img
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        ms = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(ta.outputs["Alpha"], ms.inputs[0])
        nt.links.new(tr.outputs[0], ms.inputs[1])
        nt.links.new(em.outputs[0], ms.inputs[2])
        nt.links.new(ms.outputs[0], o.inputs[0])
        try:
            m.surface_render_method = "DITHERED"
        except Exception:
            pass
    else:
        nt.links.new(em.outputs[0], o.inputs[0])
    return m


def first_image(m):
    if m and m.node_tree:
        return next((n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
    return None


made = {}
for oi, name in enumerate(obj_names):
    o = bpy.data.objects.get(name)
    if o is None or any(name.startswith(k) for k in KEEP):
        continue
    idx = np.nonzero(vert_obj == oi)[0]
    me = o.data
    n = len(me.vertices)
    if len(idx) >= n:
        cols = vcol[idx[:n]]
    else:
        cols = np.vstack([vcol[idx], np.repeat(vcol[idx[-1:]], n - len(idx), 0)])
    lin = np.clip(cols, 0, 1) ** 2.2
    at = me.color_attributes.get("Paint") or me.color_attributes.new("Paint", "FLOAT_COLOR", "POINT")
    at.data.foreach_set("color", np.concatenate([lin, np.ones((n, 1))], 1).astype(np.float32).ravel())
    for sl in o.material_slots:
        m = sl.material
        if m is None:
            continue
        key = (m.name, m.name in tex_by_mat)
        if key not in made:
            orig = first_image(m)
            if m.name in tex_by_mat:                         # a baked texture: painted RGB, original alpha
                painted = bpy.data.images.load(os.path.join(rdir, os.path.basename(tex_by_mat[m.name]["png"])))
                made[key] = flat_material(m.name + "_painted", lambda nt, img=painted: _tex(nt, img), orig)
            else:                                            # vertex colours; hair keeps its texture alpha (tips)
                made[key] = flat_material(m.name + "_vc", _attr, orig if (orig and "hair" in m.name.lower()) else None)
        sl.material = made[key]

for o in scene.objects:                                  # the old key light would only tint emission-free kept parts
    if o.type == "LIGHT":
        pass
bpy.context.view_layer.update()
meshes = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
arm = next((o for o in scene.objects if o.type == "ARMATURE"), None)
head = arm.matrix_world @ arm.pose.bones["J_Bip_C_Head"].head if arm and "J_Bip_C_Head" in arm.pose.bones else Vector(((lo.x + hi.x) / 2, 0, hi.z - 0.2))
ground = max(lo.z, 0.0)
height = head.z + 0.15 - ground
centre = Vector((head.x, (lo.y + hi.y) / 2, ground + height * 0.5))

cam = bpy.data.objects.new("TurnCam", bpy.data.cameras.new("TurnCam"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.lens = 60
scene.render.resolution_x, scene.render.resolution_y = int(RES * 0.7), RES
for i in range(FRAMES):
    a = 2 * math.pi * i / FRAMES
    dvec = Vector((math.sin(a), math.cos(a), 0.06)).normalized()   # frame 0: in front (the model faces +Y)
    cam.location = centre + dvec * height * 2.25
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(out, f"turn_{i:03d}.png")
    bpy.ops.render.render(write_still=True)
cam.data.lens = 85
for name, a in (("portrait", 0.0), ("portrait_l", 0.6), ("portrait_r", -0.6)):
    look = head + Vector((0, 0, -0.05))
    cam.location = look + Vector((math.sin(a), math.cos(a), 0.05)).normalized() * 0.9
    cam.rotation_euler = (look - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.resolution_x, scene.render.resolution_y = int(RES * 0.8), RES
    scene.render.filepath = os.path.join(out, name + ".png")
    bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "repainted.blend"))
print("APPLY_DONE", out)
