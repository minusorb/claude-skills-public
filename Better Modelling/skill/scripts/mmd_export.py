"""Game export of an mmd_tpose.py model.blend: blender -b model.blend -P mmd_export.py -- OUT_DIR (writes NAME.blend/.glb)"""
import bpy, bmesh, os, sys
out = os.path.abspath(sys.argv[sys.argv.index("--") + 1]); os.makedirs(out, exist_ok=True)
hidden = set()
for m in bpy.data.materials:
    if not m.node_tree: continue
    nt = m.node_tree; g = nt.nodes.get("mmd_shader"); tex = nt.nodes.get("mmd_base_tex")
    if not g: continue
    alpha = g.inputs["Alpha"].default_value if "Alpha" in g.inputs else 1.0
    if alpha < 0.01:
        hidden.add(m.name); continue
    for n in list(nt.nodes):
        if n.type != "TEX_IMAGE" or n != tex:
            if n.name != "mmd_base_tex": nt.nodes.remove(n)
    outn = nt.nodes.new("ShaderNodeOutputMaterial"); p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.8
    nt.links.new(p.outputs[0], outn.inputs[0])
    if tex and tex.image:
        nt.links.new(tex.outputs["Color"], p.inputs["Base Color"])
        im = tex.image
        has_a = False
        if im.alpha_mode != "NONE" and im.channels == 4:
            import numpy as np
            px = np.empty(im.size[0] * im.size[1] * 4, np.float32); im.pixels.foreach_get(px)
            has_a = (px[3::4] < 0.5).mean() > 0.002
        if has_a:
            gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.5
            nt.links.new(tex.outputs["Alpha"], gt.inputs[0]); nt.links.new(gt.outputs[0], p.inputs["Alpha"])
            print("MASK", m.name, im.name)
    else:
        p.inputs["Base Color"].default_value = g.inputs["Diffuse Color"].default_value if "Diffuse Color" in g.inputs else (1, 1, 1, 1)
print("HIDDEN", hidden)
for o in bpy.context.scene.objects:
    if o.type != "MESH": continue
    idx = [i for i, s in enumerate(o.material_slots) if s.material and s.material.name in hidden]
    if not idx: continue
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in idx], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(o.data); bm.free()
for im in bpy.data.images:
    if im.source == "FILE" and not im.packed_file:
        try: im.pack()
        except Exception as e: print("PACKFAIL", im.name, e)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "model.blend"), compress=True)
bpy.ops.export_scene.gltf(filepath=os.path.join(out, "model.glb"), export_yup=True, export_skins=True, export_morph=True, export_animations=False, export_rest_position_armature=False)
tris = sum(len(p.vertices) - 2 for o in bpy.context.scene.objects if o.type == "MESH" for p in o.data.polygons)
print("EXPORT_DONE", tris)
