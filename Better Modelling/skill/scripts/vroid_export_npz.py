"""Export a posed VRoid scene (vroid.py's model.blend) as one triangle soup for AI repainting.

    blender -b model.blend -P vroid_export_npz.py -- OUT.npz

Writes world-space vertices in the glTF frame Hunyuan uses (front toward +Z), triangles, per-corner UVs and, per
triangle, which object and material it came from, so img3d_repaint.py can paint textures and vertex colours and
img3d_apply.py can put them back on the same objects.
"""
import sys

import bpy
import numpy as np

out = sys.argv[sys.argv.index("--") + 1]
scene = bpy.context.scene
dg = bpy.context.evaluated_depsgraph_get()
V, F, UV, TM, VO = [], [], [], [], []
obj_names, mat_names, mat_obj, mat_img, mat_size = [], [], [], [], []
off = 0
for o in scene.objects:
    if o.type != "MESH" or o.hide_render or o.hide_get():
        continue
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    if not len(me.loop_triangles):
        ev.to_mesh_clear()
        continue
    oi = len(obj_names)
    obj_names.append(o.name)
    mw = np.array(o.matrix_world)
    co = np.array([v.co[:] for v in me.vertices], np.float64)
    co = co @ mw[:3, :3].T + mw[:3, 3]
    g = np.stack([-co[:, 0], co[:, 2], co[:, 1]], 1)     # Blender -> glTF frame, turned so the face looks toward +Z
    tris = np.array([t.vertices[:] for t in me.loop_triangles], np.int64)
    loops = np.array([t.loops[:] for t in me.loop_triangles], np.int64)
    tmat = np.array([t.material_index for t in me.loop_triangles], np.int64)
    uvl = me.uv_layers.active
    if uvl:
        uv_all = np.array([d.uv[:] for d in uvl.data], np.float64)
        uv = uv_all[loops]
    else:
        uv = np.zeros((len(tris), 3, 2))
    base = len(mat_names)
    for si, sl in enumerate(o.material_slots or [None]):
        m = sl.material if sl else None
        img = None
        if m and m.node_tree:
            img = next((n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
        mat_names.append(m.name if m else "")
        mat_obj.append(oi)
        mat_img.append(img.name if img else "")
        size = tuple(img.size) if img else (0, 0)
        if img and size[0] == 0 and img.filepath:
            img.reload()
            size = tuple(img.size)
        mat_size.append(size)
    V.append(g)
    F.append(tris + off)
    UV.append(uv)
    TM.append(np.clip(tmat, 0, max(len(o.material_slots) - 1, 0)) + base)
    VO.append(np.full(len(g), oi))
    off += len(g)
    ev.to_mesh_clear()
np.savez_compressed(out, V=np.concatenate(V), F=np.concatenate(F), UV=np.concatenate(UV), tri_mat=np.concatenate(TM),
                    vert_obj=np.concatenate(VO), obj_names=np.array(obj_names), mat_names=np.array(mat_names),
                    mat_obj=np.array(mat_obj), mat_img=np.array(mat_img), mat_size=np.array(mat_size))
print("EXPORT_DONE", out, off, "verts", sum(len(f) for f in F), "tris", len(obj_names), "objects")
