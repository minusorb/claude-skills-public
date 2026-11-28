"""Import a character that only exists as Unity project files (a .prefab plus mesh .asset / .mat / texture files
with their .meta guids, e.g. a Sketchfab model re-hosted in someone's Unity repo) into Blender: skinned meshes in their
prefab pose, an armature from the prefab's bones, vertex groups, UVs and textured materials.

    blender -b --factory-startup -P unity_import.py -- FOLDER/Thing.prefab OUT.blend

Unity is left-handed, Y up; Blender gets (-x, -z, y): the character faces -Y.
"""
import math
import os
import re
import sys

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
prefab, out = os.path.abspath(argv[0]), os.path.abspath(argv[1])
root = os.path.dirname(prefab)

guid = {}
for dp, _, fs in os.walk(root):
    for f in fs:
        if f.endswith(".meta"):
            m = re.search(r"^guid: (\w+)", open(os.path.join(dp, f), encoding="utf8", errors="ignore").read(), re.M)
            if m:
                guid[m.group(1)] = os.path.join(dp, f[:-5])


def docs(path):
    t = open(path, encoding="utf8", errors="ignore").read()
    for m in re.finditer(r"--- !u!(\d+) &(-?\d+)[^\n]*\n(.*?)(?=\n--- !u!|\Z)", t, re.S):
        yield int(m.group(1)), m.group(2), m.group(3)


def vec(s, key, n=3):
    m = re.search(key + r": \{x: ([^,]+), y: ([^,]+), z: ([^,}]+)(?:, w: ([^}]+))?\}", s)
    return [float(v) for v in m.groups()[:n]]


ref = lambda s, key: re.search(key + r": \{fileID: (-?\d+)", s).group(1)
GO, TR, SMR, MF, MR = {}, {}, [], {}, {}
for tid, fid, body in docs(prefab):
    if tid == 1:
        GO[fid] = re.search(r"m_Name: (.*)", body).group(1).strip()
    elif tid == 4:
        TR[fid] = dict(go=ref(body, "m_GameObject"), father=ref(body, "m_Father"), r=vec(body, "m_LocalRotation", 4),
                       t=vec(body, "m_LocalPosition"), s=vec(body, "m_LocalScale"))
    elif tid == 137:
        SMR.append(dict(go=ref(body, "m_GameObject"), mesh=re.search(r"m_Mesh: \{fileID: -?\d+, guid: (\w+)", body).group(1),
                        bones=re.findall(r"- \{fileID: (-?\d+)\}", body.split("m_Bones:")[1].split("m_")[0]),
                        mats=re.findall(r"guid: (\w+), type: 2\}", body.split("m_Materials:")[1].split("m_StaticBatchInfo")[0])))
    elif tid == 33:
        MF[ref(body, "m_GameObject")] = re.search(r"m_Mesh: \{fileID: -?\d+, guid: (\w+)", body).group(1)
    elif tid == 23:
        MR[ref(body, "m_GameObject")] = re.findall(r"guid: (\w+), type: 2\}", body.split("m_Materials:")[1].split("m_StaticBatchInfo")[0])
tr_of_go = {v["go"]: k for k, v in TR.items()}
local = {k: Matrix.Translation(v["t"]) @ Quaternion((v["r"][3], v["r"][0], v["r"][1], v["r"][2])).to_matrix().to_4x4()
         @ Matrix.Diagonal((*v["s"], 1)) for k, v in TR.items()}
world = {}


def W(k):
    if k not in world:
        f = TR[k]["father"]
        world[k] = (W(f) if f in TR else Matrix()) @ local[k]
    return world[k]


C = Matrix(((-1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))       # Unity -> Blender, applied on the left only


def mesh_asset(path):
    t = open(path, encoding="utf8", errors="ignore").read()
    n = int(re.search(r"m_VertexCount: (\d+)", t).group(1))
    ch = re.findall(r"- stream: (\d+)\n\s+offset: (\d+)\n\s+format: (\d+)\n\s+dimension: (\d+)", t)
    data = bytes.fromhex(re.search(r"_typelessdata: ([0-9a-f]*)", t).group(1))
    fmt = {0: ("<f4", 4), 1: ("<f2", 2), 2: ("u1", 1), 6: ("u1", 1), 8: ("<u2", 2), 10: ("<u4", 4), 11: ("<i4", 4)}
    streams = {}
    for s, o, f, d in ch:
        s, o, f, d = int(s), int(o), int(f), int(d)
        if d:
            streams[s] = max(streams.get(s, 0), o + fmt[f][1] * d)
    base, pos = {}, 0
    for s in sorted(streams):
        base[s] = pos
        pos += streams[s] * n
        pos = (pos + 15) // 16 * 16
    def read(i):
        s, o, f, d = (int(v) for v in ch[i])
        if not d:
            return None
        dt, sz = fmt[f]
        a = np.frombuffer(data, np.uint8, streams[s] * n, base[s]).reshape(n, streams[s])[:, o:o + sz * d]
        return a.copy().view(dt).reshape(n, d).astype(np.float64 if f in (0, 1) else np.int64)
    idx16 = re.search(r"m_IndexFormat: (\d)", t).group(1) == "0"
    ib = np.frombuffer(bytes.fromhex(re.search(r"m_IndexBuffer: ([0-9a-f]*)", t).group(1)), "<u2" if idx16 else "<u4").astype(np.int64)
    subs = [(int(a) // (2 if idx16 else 4), int(b), int(c)) for a, b, c in
            re.findall(r"firstByte: (\d+)\n\s+indexCount: (\d+)\n\s+topology: \d+\n\s+baseVertex: (\d+)", t)]
    bp = []
    for b in t.split("m_BindPose:")[1].split("m_BoneNameHashes")[0].split("- e00:")[1:]:
        e = {(int(r), int(c)): float(v) for r, c, v in re.findall(r"e(\d)(\d): ([-\deE.]+)", "e00:" + b)}
        bp.append(Matrix([[e[(r, c)] for c in range(4)] for r in range(4)]))
    return dict(name=re.search(r"m_Name: (.*)", t).group(1).strip(), n=n, pos=read(0), nrm=read(1), uv=read(4), w=read(12), j=read(13), ib=ib, subs=subs, bind=bp)


TEX = [os.path.join(dp, f) for dp, _, fs in os.walk(root) for f in fs if f.lower().endswith((".png", ".jpg", ".tga"))]


def material(gid, mesh_name=""):
    p = guid.get(gid)
    img_p = None
    if p:
        t = open(p, encoding="utf8", errors="ignore").read()
        tg = re.findall(r"- _(?:MainTex|BaseMap|Texture2D|BaseColorMap):\n\s+m_Texture: \{fileID: \d+, guid: (\w+)", t)
        img_p = next((guid[g] for g in tg if g in guid), None)
        name = os.path.splitext(os.path.basename(p))[0]
    else:                                                # the prefab's materials were left out of the copy: the texture whose index the mesh name carries
        m_ = re.search(r"(?:^|_)(\d+)_(\d+)_\d+$", mesh_name)
        k = m_.group(2) if m_ else None
        img_p = next((x for x in TEX if k is not None and re.search(r"_%s\.\w+$" % k, x)), None)
        name = os.path.splitext(os.path.basename(img_p))[0] if img_p else "mat"
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    if img_p:
        nt = m.node_tree
        bs = nt.nodes["Principled BSDF"]
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(img_p)
        nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
        nt.links.new(tex.outputs["Alpha"], bs.inputs["Alpha"])
    return m


bpy.ops.wm.read_factory_settings(use_empty=True)
used = sorted({b for s in SMR for b in s["bones"] if b in TR}, key=lambda k: len(str(W(k))))
arm_d = bpy.data.armatures.new("Armature")
arm = bpy.data.objects.new("Armature", arm_d)
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
eb = {}
kids = {}
for k in TR:
    kids.setdefault(TR[k]["father"], []).append(k)
for k in used:
    b = arm_d.edit_bones.new(GO[TR[k]["go"]])
    h = (C @ W(k)).translation
    ch = [c for c in kids.get(k, []) if (C @ W(c)).translation != h]
    tail = (C @ W(ch[0])).translation if len(ch) == 1 else h + (C @ W(k)).to_3x3() @ Vector((0, 0.03, 0))
    b.head, b.tail = h, tail if (tail - h).length > 1e-4 else h + Vector((0, 0, 0.02))
    eb[k] = b
for k, b in eb.items():
    f = TR[k]["father"]
    while f in TR and f not in eb:
        f = TR[f]["father"]
    if f in eb:
        b.parent = eb[f]
bpy.ops.object.mode_set(mode="OBJECT")

items = [(s["go"], s["mesh"], s["mats"], s["bones"]) for s in SMR] + [(g, MF[g], MR.get(g, []), []) for g in MF]
for go, mg, mats, bones in items:
    if mg not in guid:
        print("MISSING mesh", GO.get(go))
        continue
    M = mesh_asset(guid[mg])
    v = M["pos"]
    if bones and M["w"] is not None:
        mats4 = [W(b) @ M["bind"][i] if b in TR else Matrix() for i, b in enumerate(bones)]
        P = np.zeros((M["n"], 3))
        for i in range(4):
            A = np.array([list(m) for m in mats4])[M["j"][:, i]]                  # n x 4 x 4
            P += M["w"][:, i:i + 1] * (np.einsum("nij,nj->ni", A[:, :3, :3], v) + A[:, :3, 3])
    else:
        Wm = np.array(W(tr_of_go[go]))
        P = v @ Wm[:3, :3].T + Wm[:3, 3]
    P = P @ np.array(C)[:3, :3].T
    me = bpy.data.meshes.new(GO.get(go, "mesh"))
    faces, mi = [], []
    for si, (fi, cnt, bv) in enumerate(M["subs"]):
        tri = M["ib"][fi:fi + cnt].reshape(-1, 3) + bv
        faces += [tuple(t) for t in tri]
        mi += [si] * len(tri)
    me.from_pydata(P.tolist(), [], faces)
    me.polygons.foreach_set("material_index", mi)
    if M["uv"] is not None:
        uvl = me.uv_layers.new(name="UVMap")
        li = np.zeros(len(me.loops), np.int64)
        me.loops.foreach_get("vertex_index", li)
        uvl.data.foreach_set("uv", M["uv"][li].ravel())
    for g in mats:
        me.materials.append(material(g, M["name"]))
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    o = bpy.data.objects.new(GO.get(go, "mesh"), me)
    bpy.context.scene.collection.objects.link(o)
    if bones and M["w"] is not None:
        for i, b in enumerate(bones):
            if b in TR:
                o.vertex_groups.new(name=GO[TR[b]["go"]])
        names = [GO[TR[b]["go"]] if b in TR else None for b in bones]
        for vi in range(M["n"]):
            for k in range(4):
                w = M["w"][vi, k]
                if w > 0 and names[M["j"][vi, k]]:
                    o.vertex_groups[names[M["j"][vi, k]]].add([vi], float(w), "ADD")
        o.parent = arm
        o.modifiers.new("Armature", "ARMATURE").object = arm
    print("MESH", o.name, M["name"], [m.name for m in me.materials])
bpy.ops.wm.save_as_mainfile(filepath=out)
print("UNITY_IMPORT_DONE", out)
