"""Render the model's parts from RefCam as flat colours (one colour per part, arms/legs/neck/torso split by bones)."""
import bpy, sys
out = sys.argv[sys.argv.index("--") + 1]
sc = bpy.context.scene
C = {"hair": (1, .5, 1), "braid": (.8, .2, .8), "bow": (0, 0, 0), "eye": (0, 0, 1), "face": (1, .75, .55), "neck": (.9, .6, .4),
     "armR": (1, .35, 0), "armL": (0, .7, .35), "torso": (.8, .65, .45), "legs": (.6, .4, .25), "shirt": (.9, .9, .9), "skirt": (.85, 0, 0), "other": (0, 1, 0)}
def mat(name, rgb=None, attr=None, alpha_img=None):
    m = bpy.data.materials.new("P_" + name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission"); o = nt.nodes.new("ShaderNodeOutputMaterial")
    if attr:
        a = nt.nodes.new("ShaderNodeAttribute"); a.attribute_name = attr; nt.links.new(a.outputs["Color"], e.inputs[0])
    elif rgb is not None:
        e.inputs[0].default_value = (*rgb, 1)
    if rgb is None and attr is None:
        t = nt.nodes.new("ShaderNodeBsdfTransparent"); nt.links.new(t.outputs[0], o.inputs[0]); return m
    nt.links.new(e.outputs[0], o.inputs[0]); return m
hidden = mat("hidden")
def bone_part(gname):
    g = gname
    if g.startswith("J_Bip_L_") and any(k in g for k in ("Arm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little", "Shoulder")): return "armR"
    if g.startswith("J_Bip_R_") and any(k in g for k in ("Arm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little", "Shoulder")): return "armL"
    if any(k in g for k in ("Leg", "Foot", "Toe")): return "legs"
    if any(k in g for k in ("Neck", "Head", "UpperChest", "Chest")): return "neck"
    return "torso"
for o in sc.objects:
    if o.type != "MESH" or o.hide_render: continue
    n_o = o.name.lower()
    for s in o.material_slots:
        if not s.material: continue
        n = s.material.name.lower()
        if any(h in n for h in ("eyeline", "eyelash", "brow", "highlight", "eyeextra")): s.material = hidden; continue
        if "_eye" in n: s.material = mat("eye", C["eye"]); continue
        if o.name == "Face": s.material = mat("face", C["face"]); continue
        if "plait" in n: s.material = mat("braid", C["braid"]); continue
        if "bow" in n: s.material = mat("bow", C["bow"]); continue
        if "hair" in n: s.material = mat("hair", C["hair"]); continue
        if "tops" in n: s.material = mat("shirt", C["shirt"]); continue
        if "bottoms" in n: s.material = mat("skirt", C["skirt"]); continue
        if "skin" in n and o.name == "Body":
            me = o.data
            at = me.attributes.get("partcol") or me.attributes.new("partcol", "FLOAT_COLOR", "POINT")
            gn = {g.index: g.name for g in o.vertex_groups}
            for v in me.vertices:
                acc = {}
                for ge in v.groups:
                    g = gn.get(ge.group, "")
                    if g.startswith("J_Bip_"):
                        k = bone_part(g); acc[k] = acc.get(k, 0) + ge.weight
                at.data[v.index].color = (*C[max(acc, key=acc.get) if acc else "torso"], 1)
            s.material = mat("skinparts", attr="partcol"); continue
        s.material = mat("other", C["other"])
sc.render.use_freestyle = False
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.render.film_transparent = True
sc.render.filter_size = 0.01
sc.camera = bpy.data.objects["RefCam"]
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
print("PARTS_DONE")
