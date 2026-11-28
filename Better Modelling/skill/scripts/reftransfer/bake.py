"""Bake a reference picture (already warped into RefCam's frame) onto a posed model's own surfaces.

    blender -b posed.blend -P bake.py -- TARGET.png OUT_DIR [--objects Face,Body,Hair001.001] [--size 4096]

For each object: a new UV map RefUV (smart project, no overlaps), a per-vertex float attribute refvis (seen from
RefCam: not hidden, facing it, inside the target's alpha) and an image OUT_DIR/bake_<object>.png holding the picture
where it was seen. Saves OUT_DIR/baked.blend (meshes carry RefUV + refvis).
"""
import os
import sys

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
target_p, out = os.path.abspath(argv[0]), os.path.abspath(argv[1])
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
NAMES = opt("--objects", "Face,Body,Hair001.001").split(",")
NAMES = [o.name for o in bpy.data.objects if o.type == "MESH" and any(o.name.startswith(n[:-1]) if n.endswith("*") else o.name == n for n in NAMES)]
SIZE = int(opt("--size", "4096"))
os.makedirs(out, exist_ok=True)
sc = bpy.context.scene
cam = bpy.data.objects["RefCam"]
sc.camera = cam
dg = bpy.context.evaluated_depsgraph_get()
HIDDEN = ("eyeline", "eyelash", "brow", "highlight", "eyeextra")

timg = bpy.data.images.load(target_p)
tw, th = timg.size
tpx = np.array(timg.pixels[:], np.float32).reshape(th, tw, 4)       # bottom row first

# occluders: everything rendered, minus the transparent lash/line cards
verts, polys = [], []
for o in sc.objects:
    if o.type != "MESH" or o.hide_render:
        continue
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    names = [(s.material.name.lower() if s.material else "") for s in o.material_slots]
    base = len(verts)
    verts += [ev.matrix_world @ v.co for v in me.vertices]
    for p in me.polygons:
        n = names[p.material_index] if p.material_index < len(names) else ""
        if not any(h in n for h in HIDDEN):
            polys.append([base + i for i in p.vertices])
    ev.to_mesh_clear()
tree = BVHTree.FromPolygons(verts, polys)
cpos = cam.matrix_world.translation

for name in NAMES:
    o = bpy.data.objects[name]
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    mw = ev.matrix_world
    nm = mw.to_3x3().inverted().transposed()
    n = len(me.vertices)
    uv = np.zeros((n, 2), np.float32)
    vis = np.zeros(n, np.float32)
    for i, v in enumerate(me.vertices):
        w = mw @ v.co
        c = world_to_camera_view(sc, cam, w)
        uv[i] = (c.x, c.y)
        d = w - cpos
        dist = d.length
        hit = tree.ray_cast(cpos, d.normalized(), dist + 1.0)
        seen = hit[0] is not None and hit[3] > dist - 0.004
        face = -(nm @ v.normal).normalized().dot(d.normalized())
        if not seen or not (0 <= c.x <= 1 and 0 <= c.y <= 1):
            continue
        a = tpx[min(th - 1, int(c.y * th)), min(tw - 1, int(c.x * tw)), 3]
        vis[i] = min(1.0, max(0.0, (face - 0.05) / 0.25)) * a
    ev.to_mesh_clear()
    mesh = o.data
    if len(mesh.vertices) < n and any(m.type == "SOLIDIFY" for m in o.modifiers):   # solidify puts the original vertices first
        uv, vis, n = uv[:len(mesh.vertices)], vis[:len(mesh.vertices)], len(mesh.vertices)
    if len(mesh.vertices) != n:
        print("SKIP topology", name)
        continue
    at = mesh.attributes.get("refvis") or mesh.attributes.new("refvis", "FLOAT", "POINT")
    at.data.foreach_set("value", vis)
    proj = mesh.uv_layers.get("proj") or mesh.uv_layers.new(name="proj")
    li = np.zeros(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", li)
    proj.data.foreach_set("uv", uv[li].ravel())
    render_uv = next((u for u in mesh.uv_layers if u.active_render), mesh.uv_layers[0])
    ref = mesh.uv_layers.get("RefUV") or mesh.uv_layers.new(name="RefUV")
    mesh.uv_layers.active = ref
    render_uv.active_render = True
    bpy.ops.object.select_all(action="DESELECT")
    o.hide_set(False)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.002, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    print("VIS", name, "seen", int((vis > 0.5).sum()), "of", n)

engine = sc.render.engine
sc.render.engine = "CYCLES"
sc.cycles.samples = 1
sc.cycles.device = "CPU"
sc.render.bake.margin = 16
sc.render.bake.use_selected_to_active = False
for name in NAMES:
    o = bpy.data.objects[name]
    if "RefUV" not in o.data.uv_layers:
        continue
    nv = len(o.data.vertices)
    size = SIZE if nv > 5000 else SIZE // 2 if nv > 1500 else SIZE // 8
    img = bpy.data.images.new("bake_" + name, size, size, alpha=True)
    img.generated_color = (0, 0, 0, 0)
    temp = []
    for s in o.material_slots:
        m = s.material
        if not m or not m.use_nodes:
            continue
        nt = m.node_tree
        outn = next(x for x in nt.nodes if x.type == "OUTPUT_MATERIAL" and x.is_active_output)
        old = outn.inputs["Surface"].links[0].from_socket if outn.inputs["Surface"].links else None
        uvn = nt.nodes.new("ShaderNodeUVMap"); uvn.uv_map = "proj"
        tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = timg; tex.extension = "EXTEND"
        em = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(uvn.outputs[0], tex.inputs[0]); nt.links.new(tex.outputs[0], em.inputs[0])
        nt.links.new(em.outputs[0], outn.inputs["Surface"])
        tgt = nt.nodes.new("ShaderNodeTexImage"); tgt.image = img
        nt.nodes.active = tgt
        temp.append((nt, outn, old, [uvn, tex, em, tgt]))
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.bake(type="EMIT", margin=16)
    img.filepath_raw = os.path.join(out, f"bake_{name}.png")
    img.file_format = "PNG"
    img.save()
    for nt, outn, old, nodes in temp:
        for x in nodes:
            nt.nodes.remove(x)
        if old:
            nt.links.new(old, outn.inputs["Surface"])
    print("BAKED", name, size)
sc.render.engine = engine
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "baked.blend"))
print("BAKE_DONE", out)
