"""Exact Roblox rigs in Blender: R6, R6_Woman, R15, R15_Woman, from the engine's own data (assets/roblox/rigs.json, read
from Studio with Players:CreateHumanoidModelFromDescription) and Roblox's own body meshes (assets/roblox/meshes/*.mesh,
mesh format v2 parsed here). Never hand-made proportions. Classic dummy look: grey limbs and head, dark grey torso,
classic Head shape (R6 and R15 alike) with the smile face.

    blender -b --factory-startup -P roblox_rigs.py -- OUT_DIR [--rigs R6,R6_Woman,R15,R15_Woman] [--res 900]

Each rig: one object per body part (named like Roblox), an armature with Roblox's joint names at the exact joint pivots,
every part weighted 100% to its bone. 1 Blender unit = 1 stud. Roblox (+Y up, -Z front) -> Blender (-x, z, y): Z up,
the rig faces -Y. Writes <rig>.blend and <rig>.fbx per rig and front/side/back/three-quarter renders + sheet.png.
In Studio itself use assets/roblox/make_rigs.luau (the engine builds them; nothing to import).
"""
import math
import os
import struct
import sys

import bpy
import bmesh
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
out = os.path.abspath(argv[0])
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
WANT = opt("--rigs", "R6,R6_Woman,R15,R15_Woman").split(",")
RES = int(opt("--res", "900"))
A = os.path.expanduser("~/.claude/bettermodel/assets/roblox")
import json
DATA = json.load(open(os.path.join(A, "rigs.json")))
GREY = (163 / 255, 162 / 255, 165 / 255)
DARK = (105 / 255, 102 / 255, 106 / 255)
os.makedirs(out, exist_ok=True)


def conv(v):                                              # Roblox -> Blender
    return Vector((-v[0], v[2], v[1]))


def read_mesh(mid):
    d = open(os.path.join(A, "meshes", f"{mid}.mesh"), "rb").read()
    nl = d.index(b"\n")
    ver = d[:nl].decode()
    if not ver.startswith("version 2"):
        raise RuntimeError(f"mesh {mid}: {ver} not handled")
    hs, vs, fs = struct.unpack("<HBB", d[nl + 1:nl + 5])
    nv, nf = struct.unpack("<II", d[nl + 5:nl + 13])
    o = nl + 1 + hs
    verts = [struct.unpack("<3f", d[o + i * vs:o + i * vs + 12]) for i in range(nv)]
    o += nv * vs
    faces = [struct.unpack("<3I", d[o + i * fs:o + i * fs + 12]) for i in range(nf)]
    return verts, faces


def srgb_to_lin(c):
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


MATS = {}


def mat(name, col):
    if name not in MATS:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*srgb_to_lin(col), 1)
        b.inputs["Roughness"].default_value = 0.55
        MATS[name] = m
    return MATS[name]


FACE_MAT = None


def face_material():
    """The classic smile, drawn as geometry-free texture: a small image painted procedurally (no download)."""
    global FACE_MAT
    if FACE_MAT:
        return FACE_MAT
    import numpy as np
    S = 256
    img = np.ones((S, S, 4), np.float32)
    img[..., :3] = GREY                                  # image pixels are sRGB already: no conversion
    yy, xx = np.mgrid[0:S, 0:S] / S
    eye = ((xx - 0.38) ** 2 / 0.0012 + (yy - 0.62) ** 2 / 0.006 < 1) | ((xx - 0.62) ** 2 / 0.0012 + (yy - 0.62) ** 2 / 0.006 < 1)
    r = np.hypot(xx - 0.5, (yy - 0.47) * 1.15)
    smile = (np.abs(r - 0.2) < 0.016) & (yy < 0.42)
    img[eye | smile, :3] = 0.0
    im = bpy.data.images.new("face", S, S)
    im.pixels = img.ravel()
    im.filepath_raw = os.path.join(out, "face.png")      # on disk, so FBX/GLB carry it (a memory-only image came back pink)
    im.file_format = "PNG"
    im.save()
    im.filepath = im.filepath_raw
    m = bpy.data.materials.new("Face")
    m.use_nodes = True
    nt = m.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = im
    nt.links.new(tex.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    nt.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.55
    FACE_MAT = m
    return m


def classic_head(name, centre, coll):
    """Roblox's real classic head: content/avatar/heads/head.mesh from Studio's own files (copied to
    assets/roblox/meshes/classic_head.mesh, 1.2 studs each way as Studio shows it) with the real face
    (content/textures/face.png) projected onto the front as Studio projects the Front decal."""
    verts, faces = read_mesh("classic_head")
    V = [conv(v) for v in verts]
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in V], [], [tuple(f) for f in faces])
    me.validate()
    o = bpy.data.objects.new(name, me)
    o.location = centre
    coll.objects.link(o)
    m = bpy.data.materials.get("HeadFace")
    if m is None:                                         # grey + face in ONE image wired straight to Base Color:
        import numpy as np                                # FBX/GLB drop anything behind a Mix node (head came back white)
        src = bpy.data.images.load(os.path.join(A, "face.png"))
        fw, fh = src.size
        px = np.array(src.pixels[:], np.float32).reshape(fh, fw, 4)
        S = 256
        canvas = np.ones((S, S, 4), np.float32)
        canvas[..., :3] = GREY
        o0 = (S - fw) // 2
        al = px[..., 3:4]
        canvas[o0:o0 + fh, o0:o0 + fw, :3] = canvas[o0:o0 + fh, o0:o0 + fw, :3] * (1 - al) + px[..., :3] * al
        im = bpy.data.images.new("head_face", S, S)
        im.pixels = canvas.ravel()
        im.filepath_raw = os.path.join(out, "head_face.png")
        im.file_format = "PNG"
        im.save()
        im.filepath = im.filepath_raw
        m = bpy.data.materials.new("HeadFace")
        m.use_nodes = True
        nt = m.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        bsdf.inputs["Roughness"].default_value = 0.55
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = im
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        m["face_frac"] = fw / S
    me.materials.append(m)
    uvl = me.uv_layers.new(name="UV")
    W = 1.2
    for p in me.polygons:
        p.use_smooth = True
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if p.normal.y < -0.15:                         # front half: the decal, projected straight on
                k = m["face_frac"]
                uvl.data[li].uv = (0.5 - k * co.x / W, 0.5 + k * co.z / W)
            else:
                uvl.data[li].uv = (0.02, 0.02)            # a plain grey corner of the same image
    return o


def block(name, size, centre, colour, coll, bevel=0.04):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[2], v.co.z * size[1]))
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES")
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    o.location = centre
    coll.objects.link(o)
    me.materials.append(mat("Dark" if colour == DARK else "Grey", colour))
    return o


def mesh_part(name, mid, size, centre, colour, coll, fit=True):
    verts, faces = read_mesh(mid)
    V = [conv(v) for v in verts]
    lo = Vector([min(v[i] for v in V) for i in range(3)])
    hi = Vector([max(v[i] for v in V) for i in range(3)])
    c = (lo + hi) / 2
    ext = hi - lo
    tgt = Vector((size[0], size[2], size[1]))             # MeshPart: the mesh is stretched to the part's Size
    s = Vector([tgt[i] / ext[i] if fit and ext[i] > 1e-6 else 1 for i in range(3)])
    V = [Vector(((v - c)[i] * s[i] for i in range(3))) for v in V]
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in V], [], [tuple(f) for f in faces])   # (-x, z, y) is a rotation (det +1): winding kept
    me.validate()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = centre
    coll.objects.link(o)
    me.materials.append(mat("Dark" if colour == DARK else "Grey", colour))
    return o


ALIAS = {"R6": "R6_Block", "R15": "R15_Block"}


def build(key):
    spec = DATA[ALIAS.get(key, key)]
    base = DATA[spec["base"]] if "base" in spec else spec
    coll = bpy.data.collections.new(key)
    bpy.context.scene.collection.children.link(coll)
    parts = base["parts"]
    cm = spec.get("characterMeshes", {})
    objs = {}
    r6 = "Torso" in parts
    hip = 0 if r6 else base["hipHeight"]
    root_y = 3.0 if r6 else hip + parts["HumanoidRootPart"]["size"][1] / 2   # HRP centre height with feet at 0
    for pname, p in parts.items():
        if pname == "HumanoidRootPart":
            continue
        centre = conv(p["pos"]) + Vector((0, 0, root_y))
        col = DARK if pname in ("Torso", "UpperTorso", "LowerTorso") else GREY
        if pname == "Head":
            if not r6:                                    # classic head on the R15 neck (as make_rigs.luau)
                neck = next(j for j in base["rig"] if j[0] == "Neck")
                ut = parts["UpperTorso"]
                centre = conv([ut["pos"][i] + neck[3][i] for i in range(3)]) + Vector((0, 0, root_y + 0.5))
            objs[pname] = classic_head(pname, centre, coll)
        elif pname in cm:
            objs[pname] = mesh_part(pname, cm[pname], p["size"], centre, col, coll, fit=False)
        elif "mesh" in p:
            objs[pname] = mesh_part(pname, p["mesh"], p["size"], centre, col, coll)
        else:
            objs[pname] = block(pname, p["size"], centre, col, coll)
    # armature: Roblox joint names at the exact pivots
    arm_d = bpy.data.armatures.new(key + "_Armature")
    arm = bpy.data.objects.new(key + "_Armature", arm_d)
    coll.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    hrp = conv(parts["HumanoidRootPart"]["pos"]) + Vector((0, 0, root_y))
    rb = arm_d.edit_bones.new("HumanoidRootPart")
    rb.head, rb.tail = hrp - Vector((0, 0, 0.3)), hrp + Vector((0, 0, 0.3))
    bones = {"HumanoidRootPart": rb}
    joints = base["joints"] if r6 else base["rig"]
    for name, p0, p1, c0, c1 in joints:
        piv = conv([parts[p0]["pos"][i] + c0[i] for i in range(3)]) + Vector((0, 0, root_y))
        if p1 == "Head" and not r6:
            piv = objs["Head"].location - Vector((0, 0, 0.5))
        tip = objs[p1].location if p1 in objs else piv + Vector((0, 0, 0.3))
        if (tip - piv).length < 0.05:
            tip = piv + Vector((0, 0, 0.3))
        b = arm_d.edit_bones.new(p1)
        b.head, b.tail = piv, tip
        bones[p1] = b
    for name, p0, p1, c0, c1 in joints:
        if p0 in bones and p1 in bones:
            bones[p1].parent = bones[p0]
    bpy.ops.object.mode_set(mode="OBJECT")
    for pname, o in objs.items():
        bone = pname if pname in bones else "HumanoidRootPart"
        vg = o.vertex_groups.new(name=bone)
        vg.add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
        o.parent = arm
        o.modifiers.new("Armature", "ARMATURE").object = arm
    return coll, arm, objs


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
x = 0
built = []
for key in WANT:
    coll, arm, objs = build(key)
    arm.location.x = x
    built.append((key, coll, arm, objs))
    x -= 4.5
for key, coll, arm, objs in built:                       # one file per rig: the others hidden from export
    bpy.ops.object.select_all(action="DESELECT")
    for o in coll.objects:
        o.select_set(True)
    bpy.ops.export_scene.fbx(filepath=os.path.join(out, f"{key}.fbx"), use_selection=True, add_leaf_bones=False,
                             bake_anim=False, axis_forward="-Z", axis_up="Y", path_mode="COPY", embed_textures=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "roblox_rigs.blend"))

# renders: grey studio, no harsh shadows
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = int(RES * 1.6), RES
scene.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("W")
scene.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.22, 0.24, 0.27, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 1.2
for rot, e in (((50, 0, -35), 3.0), ((60, 0, 140), 1.2)):
    l = bpy.data.objects.new("L", bpy.data.lights.new("L", "SUN"))
    l.data.energy, l.data.angle = e, math.radians(20)
    l.rotation_euler = [math.radians(v) for v in rot]
    scene.collection.objects.link(l)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = 4.5 * len(built) + 1
ctr = Vector((-(len(built) - 1) * 4.5 / 2, 0, 2.6))
cam.location = ctr + Vector((0, -30, 3.6))
cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
for name, az in (("front", 0), ("threequarter", -35), ("side", -90), ("back", 180)):
    for key, coll, arm, objs in built:                   # each rig turns in place: a row seen from the side overlaps
        arm.rotation_euler.z = math.radians(az)
    scene.render.filepath = os.path.join(out, f"{name}.png")
    bpy.ops.render.render(write_still=True)
for key, coll, arm, objs in built:
    arm.rotation_euler.z = 0
print("ROBLOX_RIGS_DONE", out, [b[0] for b in built])
