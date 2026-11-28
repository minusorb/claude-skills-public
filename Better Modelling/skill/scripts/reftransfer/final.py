"""Wear baked reference textures: blend them over the toon shading where the reference saw the surface.

    blender -b model.blend -P final.py -- BAKE_DIR OUT_DIR [--cams Full,Portrait] [--res 2160] [--save yes]

BAKE_DIR holds baked.blend (meshes with RefUV + refvis) and bake_<object>.png. Works on the posed blend the bake came
from or on another build of the same model (the T-pose): UVs and refvis are copied by object name when the vertex
counts match. The lash, line and highlight cards are hidden where the reference's own eyes are painted on.
"""
import os
import sys

import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
bake, out = os.path.abspath(argv[0]), os.path.abspath(argv[1])
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
CAMS = opt("--cams", "Full").split(",")
RES = int(opt("--res", "2160"))
os.makedirs(out, exist_ok=True)
sc = bpy.context.scene
HIDDEN = ("eyeline", "eyelash", "brow", "highlight", "eyeextra")
import json
TINT = json.load(open(opt("--tint", ""))) if opt("--tint", "") else {}

names = [f[5:-4] for f in os.listdir(bake) if f.startswith("bake_") and f.endswith(".png")]
src_blend = os.path.join(bake, "baked.blend")
if os.path.normcase(bpy.data.filepath) != os.path.normcase(src_blend):
    want = [bpy.data.objects[n].data.name for n in names if n in bpy.data.objects]
    with bpy.data.libraries.load(src_blend, link=False) as (src, dst):
        objs = [n for n in src.objects if n in names]
        dst.objects = list(objs)
    for oname, so in zip(objs, dst.objects):
        o = bpy.data.objects[oname]
        tm, sm = o.data, so.data
        if (len(tm.vertices) != len(sm.vertices) or len(tm.loops) != len(sm.loops)) and o.name.startswith("BraidStrand"):
            R = 12                                       # curve tube: 12 vertices per ring, faces ring by ring
            rs, rt = len(sm.vertices) // R, len(tm.vertices) // R
            ring = lambda j: min(rs - 1, round(j * (rs - 1) / max(1, rt - 1)))
            sv = np.zeros(len(sm.vertices), np.float32); sm.attributes["refvis"].data.foreach_get("value", sv)
            tv = np.array([sv[ring(i // R) * R + i % R] for i in range(rt * R)] + [0.0] * (len(tm.vertices) - rt * R), np.float32)
            (tm.attributes.get("refvis") or tm.attributes.new("refvis", "FLOAT", "POINT")).data.foreach_set("value", tv)
            suv, tuv = sm.uv_layers["RefUV"].data, (tm.uv_layers.get("RefUV") or tm.uv_layers.new(name="RefUV")).data
            fs, ft = len(sm.polygons) // R, len(tm.polygons) // R
            for f in tm.polygons:
                if f.index >= ft * R:
                    continue
                g = sm.polygons[min(fs - 1, round((f.index // R) * (fs - 1) / max(1, ft - 1))) * R + f.index % R]
                for k in range(min(f.loop_total, g.loop_total)):
                    tuv[f.loop_start + k].uv = suv[g.loop_start + k].uv
            print("REMAPPED", o.name)
            continue
        if len(tm.vertices) != len(sm.vertices) or len(tm.loops) != len(sm.loops):
            print("SKIP topology", o.name)
            continue
        v = np.zeros(len(sm.vertices), np.float32)
        sm.attributes["refvis"].data.foreach_get("value", v)
        (tm.attributes.get("refvis") or tm.attributes.new("refvis", "FLOAT", "POINT")).data.foreach_set("value", v)
        u = np.zeros(len(sm.loops) * 2, np.float32)
        sm.uv_layers["RefUV"].data.foreach_get("uv", u)
        (tm.uv_layers.get("RefUV") or tm.uv_layers.new(name="RefUV")).data.foreach_set("uv", u)
        print("COPIED", o.name)

for name in names:
    o = bpy.data.objects.get(name)
    if not o or "RefUV" not in o.data.uv_layers:
        continue
    img = bpy.data.images.load(os.path.join(bake, f"bake_{name}.png"), check_existing=True)
    for s in o.material_slots:
        m = s.material
        if not m or not m.use_nodes:
            continue
        if m.users > 1:                                  # shared material: each object needs its own baked image
            m = m.copy()
            s.material = m
        nt = m.node_tree
        outn = next(x for x in nt.nodes if x.type == "OUTPUT_MATERIAL" and x.is_active_output)
        if any(h in m.name.lower() for h in HIDDEN):
            tr = nt.nodes.new("ShaderNodeBsdfTransparent")
            nt.links.new(tr.outputs[0], outn.inputs["Surface"])
            continue
        em = next((x for x in nt.nodes if x.type == "EMISSION"), None)
        if not em or not em.inputs["Color"].links:
            continue
        a = em.inputs["Color"].links[0].from_socket
        n_ = m.name.lower()
        key = "braid" if "plait" in n_ else "hair" if "hair" in n_ else "skirt" if "bottoms" in n_ else "shirt" if "tops" in n_ else None
        if key and key in TINT:                          # unseen sides: toon colour pulled to the painted colour
            r_ = [x ** (0.5 if key == "shirt" else 1.0) for x in TINT[key]]
            tm_ = nt.nodes.new("ShaderNodeMix"); tm_.data_type = "RGBA"; tm_.blend_type = "MULTIPLY"; tm_.inputs[0].default_value = 1.0
            nt.links.new(a, tm_.inputs[6]); tm_.inputs[7].default_value = (*r_, 1)
            a = tm_.outputs[2]
        at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "refvis"; at.attribute_type = "GEOMETRY"
        uvn = nt.nodes.new("ShaderNodeUVMap"); uvn.uv_map = "RefUV"
        tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; tex.interpolation = "Cubic"
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"
        nt.links.new(uvn.outputs[0], tex.inputs[0])
        nt.links.new(at.outputs["Fac"], mx.inputs[0])
        nt.links.new(a, mx.inputs[6])
        nt.links.new(tex.outputs[0], mx.inputs[7])
        nt.links.new(mx.outputs[2], em.inputs["Color"])
    print("WEARS", name)

for cname in CAMS:
    cam = bpy.data.objects.get(cname)
    if not cam:
        print("NO CAMERA", cname)
        continue
    sc.camera = cam
    if cname != "RefCam":
        sc.render.resolution_y = RES
        sc.render.resolution_x = int(RES * 0.6) if cname == "Full" else RES
    sc.render.filepath = os.path.join(out, f"{cname.lower()}.png")
    bpy.ops.render.render(write_still=True)
if opt("--save", "") == "yes":
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "model.blend"))
print("FINAL_DONE", out, "view", sc.view_settings.view_transform)
