"""The gate every model passes before it is shown: counts the defects a person sees at once, renders the bare shape from
8 sides (grey, NO shadows: thin sheets' shadows hide or fake defects) plus the coloured model, and fails loudly.

    blender -b --factory-startup -P meshcheck.py -- MODEL(.glb|.gltf|.fbx|.obj|.blend) OUT_DIR [--res 700] [--ground 0]
            [--strict]

Writes OUT_DIR/report.md, grey_sheet.png, color_sheet.png and crops of the worst spots. Exit code 1 on FAIL.
FAIL: floating fragments (islands < 0.5% of the biggest part, the "broken bits" look), faces with inconsistent winding
(black patches), inside-out parts, zero-area faces > 0.5%, the model below the ground.
WARN: open boundaries (holes; fine on purpose-made planes, cloth or cards), non-manifold edges, loose vertices.
Look at both sheets after a PASS anyway: the numbers do not see a wrong shape, only a broken one.
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
src, out = os.path.abspath(argv[0]), os.path.abspath(argv[1])
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
RES = int(opt("--res", "700"))
GROUND = opt("--ground", None)
STRICT = "--strict" in argv
os.makedirs(out, exist_ok=True)

if src.lower().endswith(".blend"):
    bpy.ops.wm.open_mainfile(filepath=src)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ext = os.path.splitext(src)[1].lower()
    {".glb": lambda: bpy.ops.import_scene.gltf(filepath=src), ".gltf": lambda: bpy.ops.import_scene.gltf(filepath=src),
     ".fbx": lambda: bpy.ops.import_scene.fbx(filepath=src), ".obj": lambda: bpy.ops.wm.obj_import(filepath=src)}[ext]()
scene = bpy.context.scene
dg = bpy.context.evaluated_depsgraph_get()
# bone display shapes (the glTF importer adds an Icosphere for them) are not part of the model
shapes = {pb.custom_shape for a in scene.objects if a.type == "ARMATURE" for pb in a.pose.bones if pb.custom_shape}
meshes = [o for o in scene.objects if o.type == "MESH" and not o.hide_render and o not in shapes]
from mathutils.bvhtree import BVHTree
per_obj = {}                                                 # object -> its own defect counts, for the report

T = dict(faces=0, verts=0, boundary=0, nonmanifold=0, loose_v=0, zero=0, flipped=0, islands=0, floaters=0, inside_out=0)
spots = []                                                  # world positions of the worst defects, for crops
islands_all = []
obj_bm = {}
for o in meshes:
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(o.matrix_world)
    # weld coincident vertices first: game meshes (Roblox, glTF) split vertices at every UV/normal seam, so by index
    # every triangle looks like its own island with open edges; only welded geometry shows the real breaks
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=max(max(o.dimensions), 1e-6) * 1e-5)
    bm.verts.ensure_lookup_table()
    T["faces"] += len(bm.faces)
    T["verts"] += len(bm.verts)
    for e in bm.edges:
        if e.is_boundary:
            T["boundary"] += 1
        elif not e.is_manifold:
            T["nonmanifold"] += 1
        if len(e.link_faces) == 2 and not e.is_contiguous and len(spots) < 400:
            T["flipped"] += 1                               # neighbours disagree on winding: a black patch in render
            per_obj.setdefault(o.name, {}).setdefault("flipped", 0)
            per_obj[o.name]["flipped"] += 1
            spots.append((e.verts[0].co + e.verts[1].co) / 2)
    T["loose_v"] += sum(1 for v in bm.verts if not v.link_edges)
    T["zero"] += sum(1 for f in bm.faces if f.calc_area() < 1e-10)
    # islands (connected face sets)
    seen = set()
    for f in bm.faces:
        if f.index in seen:
            continue
        stack, isl = [f], []
        seen.add(f.index)
        while stack:
            g = stack.pop()
            isl.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        stack.append(h)
        area = sum(g.calc_area() for g in isl)
        c = sum((g.calc_center_median() for g in isl), Vector()) / len(isl)
        closed = all(e.is_manifold for g in isl for e in g.edges)
        vol = 0.0
        if closed:                                          # signed volume: negative = inside-out
            for g in isl:
                if len(g.verts) >= 3:
                    a = g.verts[0].co
                    for i in range(1, len(g.verts) - 1):
                        vol += a.dot(g.verts[i].co.cross(g.verts[i + 1].co)) / 6
        islands_all.append((area, c, o.name, closed, vol, [v.co.copy() for g in isl[:60] for v in g.verts][:120],
                            {g.index for g in isl}))
    obj_bm[o.name] = bm
    ev.to_mesh_clear()
T["islands"] = len(islands_all)
# a small island is a FLOATER only when it does not touch anything: hair cards, buttons, straps and bows are their own
# islands but sit on the head / cloth (gap under 2% of the model's size)
pts_ = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
TOUCH = max(max(p[i] for p in pts_) - min(p[i] for p in pts_) for i in range(3)) * 0.02
trees = {n: BVHTree.FromBMesh(b) for n, b in obj_bm.items()}


def touches(name, samples, faces):
    for n, t in trees.items():
        for q in samples[::3]:
            if n != name:
                if t.find_nearest(q, TOUCH)[0] is not None:
                    return True
            elif any(h[2] not in faces for h in t.find_nearest_range(q, TOUCH)):
                return True
    return False

big = max((i[0] for i in islands_all), default=0)
for area, c, name, closed, vol, samples, faces in islands_all:
    if area < big * 0.005 and not touches(name, samples, faces):
        T["floaters"] += 1
        per_obj.setdefault(name, {}).setdefault("floaters", 0)
        per_obj[name]["floaters"] += 1
        spots.append(c)
    if closed and vol < -1e-9:
        T["inside_out"] += 1
        per_obj.setdefault(name, {}).setdefault("inside_out", 0)
        per_obj[name]["inside_out"] += 1
        spots.append(c)
for b in obj_bm.values():
    b.free()

pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)])
hi = Vector([max(p[i] for p in pts) for i in range(3)])
fails, warns = [], []
if T["floaters"]:
    fails.append(f"{T['floaters']} floating fragments (islands under 0.5% of the main part)")
if T["flipped"]:
    fails.append(f"{T['flipped']} edges between faces with opposite winding (dark patches)")
if T["inside_out"]:
    fails.append(f"{T['inside_out']} closed parts are inside-out")
if T["faces"] and T["zero"] / T["faces"] > 0.005:
    fails.append(f"{T['zero']} zero-area faces")
if GROUND is not None and lo.z < float(GROUND) - 1e-3:
    fails.append(f"model goes {float(GROUND) - lo.z:.3f} below the ground")
missing = sorted({n.image.name for m in bpy.data.materials if m.use_nodes for n in m.node_tree.nodes
                   if n.type == "TEX_IMAGE" and n.image and not n.image.has_data and not (n.image.size[0] and n.image.size[1])})
nodata = sorted({m.name for o in meshes for s_ in o.material_slots if (m := s_.material) and m.use_nodes
                 for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image is None})
if missing or nodata:                                       # renders pink in every engine
    fails.append(f"missing textures: {', '.join(missing + nodata)[:200]}")
if T["boundary"]:
    (fails if STRICT else warns).append(f"{T['boundary']} open boundary edges (holes)")
if T["nonmanifold"]:
    (fails if STRICT else warns).append(f"{T['nonmanifold']} non-manifold edges")
if T["loose_v"]:
    warns.append(f"{T['loose_v']} loose vertices")

# ---- renders: grey shape (no shadows) and the model's own colours, 8 sides each
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = scene.render.resolution_y = RES
scene.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("MC")
scene.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.2, 0.21, 0.23, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
lights = []
for rot, e in (((55, 0, -40), 2.6), ((65, 0, 140), 1.0), ((-30, 0, 0), 0.6)):
    l = bpy.data.objects.new("MCL", bpy.data.lights.new("MCL", "SUN"))
    l.data.energy, l.data.use_shadow = e, False
    l.rotation_euler = [math.radians(v) for v in rot]
    scene.collection.objects.link(l)
cam = bpy.data.objects.new("MCC", bpy.data.cameras.new("MCC"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
ctr, size = (lo + hi) / 2, max(hi - lo)
cam.data.ortho_scale = size * 1.15
grey = bpy.data.materials.new("MC_grey")
grey.use_nodes = True
grey.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.55, 0.55, 0.56, 1)
grey.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
grey.use_backface_culling = False
saved = {o.name: [s.material for s in o.material_slots] for o in meshes}


def shoot(tag):
    files = []
    for i in range(8):
        a = 2 * math.pi * i / 8
        d = Vector((math.sin(a), -math.cos(a), 0.18)).normalized()
        cam.location = ctr + d * size * 3
        cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
        f = os.path.join(out, f"{tag}_{i}.png")
        scene.render.filepath = f
        bpy.ops.render.render(write_still=True)
        files.append(f)
    return files


color_files = shoot("color")
for o in meshes:
    if not o.material_slots:
        o.data.materials.append(grey)
    for s in o.material_slots:
        s.material = grey
grey_files = shoot("grey")
for o in meshes:
    for s, m in zip(o.material_slots, saved[o.name]):
        s.material = m

try:
    import numpy as np
    def sheet(files, name):
        ims = [np.array(bpy.data.images.load(f).pixels[:]).reshape(RES, RES, 4)[::-1] for f in files]
        rows = [np.concatenate(ims[r * 4:(r + 1) * 4], 1) for r in range(2)]
        img = np.concatenate(rows, 0)
        im = bpy.data.images.new(name, img.shape[1], img.shape[0], alpha=True)
        im.pixels = img[::-1].ravel()
        im.filepath_raw = os.path.join(out, name + ".png")
        im.file_format = "PNG"
        im.save()
    sheet(grey_files, "grey_sheet")
    sheet(color_files, "color_sheet")
except Exception as ex:
    warns.append(f"sheet not written: {ex}")

status = "FAIL" if fails else "PASS"
with open(os.path.join(out, "report.md"), "w", encoding="utf8") as fh:
    fh.write(f"# meshcheck {status}: {os.path.basename(src)}\n\n")
    fh.write(f"size {tuple(round(v, 3) for v in (hi - lo))}, lowest z {lo.z:.3f}, objects {len(meshes)}, faces {T['faces']}, "
             f"islands {T['islands']}\n\n")
    for f in fails:
        fh.write(f"- FAIL: {f}\n")
    for f in warns:
        fh.write(f"- warn: {f}\n")
    for n, d in sorted(per_obj.items()):
        fh.write(f"- where: {n}: {d}\n")
    fh.write("\nSheets: grey_sheet.png (bare shape, 8 sides, no shadows), color_sheet.png. Look at every tile.\n")
print("MESHCHECK", status, "|", "; ".join(fails) or "no fails", "|", "; ".join(warns) or "no warnings")
sys.exit(1 if fails else 0)
