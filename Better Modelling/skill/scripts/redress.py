"""Re-dress a clean, rigged character with new clothes cut FROM ITS OWN BODY SURFACE: never AI-drawn, so nothing comes
out torn, blotchy or cursed. Each garment = the body faces of a region, CUT along smooth lines (hem, neckline, sleeve
end: iso-lines of a field built from the skeleton, so the edges are straight and clean, never face zigzags), pushed out
along the normals (ease, puffs), given thickness, weighted to the same bones (it poses with the body), coloured flat.
Old clothes are hidden. Preset "astolfo_casual" (the only one so far) = the casual-outfit picture: blue off-shoulder
crop top with puff sleeves and elastic bands, white high-waist shorts with rolled cuffs and a button, black choker with
a gold heart, gold strappy wedge sandals, dark grey flap bag with a chain on the right hip, strap over the right shoulder.

    blender -b MODEL.blend -P redress.py -- OUT_DIR [--res 1400]

Writes OUT_DIR/redressed.blend, redressed.glb and renders (6 sides + close-ups).
Needs ValveBiped-like bones (UpperArm, Forearm, Hand, Finger, Thigh, Calf, Foot, Toe0, Pelvis, Neck1)
and a body mesh whose material name contains "body"; the model faces +Y, its right is +X.
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
out = os.path.abspath(argv[0])
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
RES = int(opt("--res", "1400"))
os.makedirs(out, exist_ok=True)
scene = bpy.context.scene

meshes = [o for o in scene.objects if o.type == "MESH"]
mat_of = lambda o: (o.data.materials[0].name.lower() if o.data.materials and o.data.materials[0] else "")
body = next(o for o in meshes if "body" in mat_of(o))
arm = body.parent if body.parent and body.parent.type == "ARMATURE" else next(o for o in scene.objects if o.type == "ARMATURE")
for o in meshes:                                            # old clothes off
    if any(k in mat_of(o) for k in ("shirt", "skirt", "socks")) or mat_of(o) == "mat":
        o.hide_render = o.hide_viewport = True
        o.hide_set(True)


def bone(part, side=""):
    for b in arm.data.bones:
        n = b.name
        if f"_{part}" in n and (not side or f"_{side}_" in n):
            return arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local, n
    raise KeyError(part + side)


shoulder = {s: bone("UpperArm", s)[0] for s in "LR"}
elbow = {s: bone("Forearm", s)[0] for s in "LR"}
LARM = (elbow["R"] - shoulder["R"]).length
heel = {s: bone("Foot", s)[0] for s in "LR"}
toe = {s: bone("Toe0", s)[0] for s in "LR"}

# ---- body surface with per-vertex skin facts
dg = bpy.context.evaluated_depsgraph_get()
ev = body.evaluated_get(dg)
bm = bmesh.new()
bm.from_mesh(ev.to_mesh())
bm.transform(body.matrix_world)
ev.to_mesh_clear()
bm.verts.ensure_lookup_table()
bm.faces.ensure_lookup_table()
bm.normal_update()
# downloaded bodies are often wound inside-out (renders fine two-sided): measure it once, every normal below uses SGN
SGN = 1.0 if sum(f.verts[0].co.dot(f.verts[i].co.cross(f.verts[i + 1].co)) for f in bm.faces
                 for i in range(1, len(f.verts) - 1)) > 0 else -1.0
gname = {g.index: g.name for g in body.vertex_groups}
GROUPS = {"aU": ("UpperArm",), "aL": ("Forearm", "Hand", "Finger"), "leg": ("Thigh", "Calf"), "foot": ("Foot", "Toe")}
attr = []
for v in body.data.vertices:
    tot = sum(g.weight for g in v.groups) or 1
    attr.append({k: sum(g.weight for g in v.groups if any(p in gname.get(g.group, "") for p in ps)) / tot
                 for k, ps in GROUPS.items()})
GROUND = min(v.co.z for v in bm.verts) - 0.004
out_bm = bm.copy()                                            # outward-facing copy: nearest-surface normals point out
if SGN < 0:
    bmesh.ops.reverse_faces(out_bm, faces=out_bm.faces[:])
out_bm.normal_update()
bvh_out = BVHTree.FromBMesh(out_bm)
LAY = ("rx", "ry", "rz", "nx", "ny", "nz", "sx", "sy", "sz") + tuple(GROUPS)


def arm_t(p):
    s = "R" if p.x > 0 else "L"
    a, b = shoulder[s], elbow[s]
    return (p - a).dot(b - a) / (b - a).length_squared


def region(pick):
    """Body faces passing pick(centre, max weights, face) -> a bmesh whose vertices carry their real position,
    normal and skin weights in float layers (the cutter moves .co around)."""
    nb = bmesh.new()
    L = {k: nb.verts.layers.float.new(k) for k in LAY}
    vmap = {}
    for f in bm.faces:
        amax = {k: max(attr[v.index][k] for v in f.verts) for k in GROUPS}
        if not pick(f.calc_center_median(), amax, f):
            continue
        vs = []
        for v in f.verts:
            if v.index not in vmap:
                nv = nb.verts.new(v.co)
                for k, x in zip(("rx", "ry", "rz", "nx", "ny", "nz"), (*v.co, *(v.normal * SGN))):
                    nv[L[k]] = x
                for k in GROUPS:
                    nv[L[k]] = attr[v.index][k]
                vmap[v.index] = nv
            vs.append(vmap[v.index])
        try:
            nb.faces.new(vs if SGN > 0 else vs[::-1])
        except ValueError:
            pass
    return nb, L


def real(v, L):
    return Vector((v[L["rx"]], v[L["ry"]], v[L["rz"]]))


def cut(nb, L, field, back="r"):
    """Keep field(p, a) >= 0. The field becomes the x coordinate and one plane cut at x=0 splits every edge where it
    changes sign; the layers (real position, normal, weights) are interpolated onto the new vertices. back="s" puts
    the vertices back on the smoothed shell (bands cut from a finished garment) instead of the skin."""
    for v in nb.verts:
        p = real(v, L)
        v.co = Vector((field(p, {k: v[L[k]] for k in GROUPS}), p.y, p.z))
    bmesh.ops.bisect_plane(nb, geom=nb.verts[:] + nb.edges[:] + nb.faces[:], dist=1e-9,
                           plane_co=(0, 0, 0), plane_no=(1, 0, 0), clear_inner=True)
    for v in nb.verts:
        v.co = Vector((v[L[back + "x"]], v[L[back + "y"]], v[L[back + "z"]]))


def drop_bits(nb, keep=0.04):
    """Remove islands smaller than keep x the biggest (cut leftovers = floaters)."""
    seen, isl = set(), []
    for f in nb.faces:
        if f in seen:
            continue
        st, part = [f], []
        seen.add(f)
        while st:
            g = st.pop()
            part.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h not in seen:
                        seen.add(h)
                        st.append(h)
        isl.append((sum(g.calc_area() for g in part), part))
    if not isl:
        return
    big = max(a for a, _ in isl)
    dead = [g for a, part in isl if a < big * keep for g in part]
    bmesh.ops.delete(nb, geom=dead, context="FACES")
    bmesh.ops.delete(nb, geom=[v for v in nb.verts if not v.link_faces], context="VERTS")


def material(name, colour, rough=0.6, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (*[c ** 2.2 for c in colour], 1)
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    return m


import numpy as np
TEX = np.linspace(0, 1, 512, endpoint=False)
TU, TV = np.meshgrid(TEX, TEX)                              # TU across (u), TV down the rows (v); all tile


def blur(a, r):
    for ax in (0, 1):
        a = sum(np.roll(a, k, axis=ax) for k in range(-r, r + 1)) / (2 * r + 1)
    return a


def noise(r, seed):
    g = blur(np.random.default_rng(seed).random((512, 512)), r)
    return (g - g.mean()) / (g.std() + 1e-9)


def srgb(c):
    return np.array(c, dtype=np.float32)


def tex_mat(name, rgb, rough=0.6, metal=0.0):
    """numpy picture (512x512x3, sRGB 0..1) -> packed image -> material (glTF keeps it)."""
    px = np.ones((512, 512, 4), np.float32)
    px[..., :3] = np.clip(rgb, 0, 1)
    img = bpy.data.images.new(name + "_tex", 512, 512, alpha=False)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = os.path.join(out, name + "_tex.png")
    img.file_format = "PNG"
    img.save()
    img.pack()
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = img
    nt.links.new(t.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    return m


def crinkle(base, ink, n=12, seed=1):
    """the picture's crinkled cotton: fine vertical wavy ribs with ink lines in their valleys"""
    ph = 2 * np.pi * (n * TU) + 1.1 * np.sin(2 * np.pi * (3 * TV + 2 * TU)) + 0.5 * np.sin(2 * np.pi * (7 * TV))
    val = 0.5 + 0.5 * np.sin(ph)
    lines = np.clip((val - 0.86) / 0.14, 0, 1) ** 1.5
    rgb = srgb(base)[None, None] * (0.9 + 0.13 * val[..., None] + 0.015 * noise(2, seed)[..., None])
    return rgb * (1 - 0.6 * lines[..., None]) + srgb(ink)[None, None] * 0.6 * lines[..., None]


def elastic(base, ink, n=40, rows=(0.12, 0.88)):
    """gathered elastic: dense vertical pleats, a stitched row near each edge"""
    val = 0.5 + 0.5 * np.sin(2 * np.pi * n * TU + 0.6 * np.sin(2 * np.pi * 4 * TV))
    rgb = srgb(base)[None, None] * (0.86 + 0.18 * val[..., None])
    for r in rows:
        dash = ((np.sin(2 * np.pi * 64 * TU) > -0.2) & (np.abs(TV - r) < 0.03))[..., None]
        rgb = np.where(dash, srgb(ink)[None, None], rgb)
    return rgb


def denim(base, stitch, rows=(), seed=3):
    """pale denim: twill diagonals, slub noise, stitched rows (fractions of v) for hems and waistbands"""
    tw = np.sin(2 * np.pi * (64 * TU + 64 * TV))
    rgb = srgb(base)[None, None] * (1 + 0.02 * tw[..., None] + 0.008 * noise(1, seed)[..., None]
                                    + 0.012 * noise(6, seed + 1)[..., None])
    for r in rows:
        dash = ((np.sin(2 * np.pi * 48 * TU) > -0.1) & (np.abs(TV - r) < 0.035))[..., None]
        rgb = np.where(dash, srgb(stitch)[None, None], rgb)
    return rgb


def leather(base, seed=5):
    g = 0.018 * noise(1, seed) + 0.025 * noise(4, seed + 1)
    return srgb(base)[None, None] * (1 + g[..., None])


def cork(base, seed=7):
    sp = (np.random.default_rng(seed).random((512, 512)) > 0.985).astype(np.float32)
    sp = np.clip(blur(sp, 1) * 3, 0, 1)
    return srgb(base)[None, None] * (1 + 0.06 * noise(2, seed)[..., None] - 0.35 * sp[..., None])


def brushed(base, seed=9):
    return srgb(base)[None, None] * (1 + 0.05 * np.sin(2 * np.pi * 96 * TV)[..., None] + 0.03 * noise(1, seed)[..., None])


def box_uv(o, scale):
    """cube projection: fine for textures with no direction (leather, cork, metal)"""
    b = bmesh.new()
    b.from_mesh(o.data)
    uvl = b.loops.layers.uv.verify()
    for f in b.faces:
        ax = max(range(3), key=lambda i: abs(f.normal[i]))
        for l in f.loops:
            a, c = [l.vert.co[i] for i in range(3) if i != ax]
            l[uvl].uv = (a * scale, c * scale)
    b.to_mesh(o.data)
    b.free()


def skin_to_body(o):
    dt = o.modifiers.new("Weights", "DATA_TRANSFER")
    dt.object = body
    dt.use_vert_data = True
    dt.data_types_verts = {"VGROUP_WEIGHTS"}
    dt.vert_mapping = "POLYINTERP_NEAREST"
    dt.layers_vgroup_select_src = "ALL"
    dt.layers_vgroup_select_dst = "NAME"
    bpy.context.view_layer.objects.active = o
    hidden = [m for m in body.modifiers if m.type == "MASK" and m.show_viewport]
    for m in hidden:                                          # weights come from the WHOLE skin: with the covered
        m.show_viewport = False                               # part masked, cloth took its weights from the knee
    bpy.ops.object.datalayout_transfer(modifier=dt.name)
    bpy.ops.object.modifier_apply(modifier=dt.name)
    for m in hidden:
        m.show_viewport = True
    o.parent = arm
    am = o.modifiers.new("Armature", "ARMATURE")
    am.object = arm
    bpy.ops.object.modifier_move_to_index(modifier=am.name, index=0)


def relax(nb, min_ease, rounds=24, flat=None):
    """Cloth does not follow every bump of the skin (nipples, crotch, low-poly facets): Taubin-smooth the shell (no
    shrinking; edges only along the edge, so hems stay clean lines), flatten where flat(p) > 0 (bust, crotch: plain
    Laplacian there, cloth bridges the hollows), and push anything closer than min_ease back out of the VISIBLE skin
    (the skin under the clothes is hidden, so its bumps must not tent the cloth)."""
    def push():
        for v in nb.verts:
            hit = bvh_vis.find_nearest(v.co, 0.012)
            if hit[0] is not None and (v.co - hit[0]).dot(hit[1]) < min_ease:
                v.co = hit[0] + hit[1] * min_ease

    def step(lam, w=None):
        new = {}
        for v in nb.verts:
            if v.is_boundary:
                nbrs = [e.other_vert(v) for e in v.link_edges if e.is_boundary]
            else:
                nbrs = [e.other_vert(v) for e in v.link_edges]
            k = lam if w is None else lam * (0 if v.is_boundary else w[v])
            if nbrs and k:
                new[v] = v.co + (sum((u.co for u in nbrs), Vector()) / len(nbrs) - v.co) * k
        for v, c in new.items():
            v.co = c

    if flat:
        w = {v: flat(v.co) for v in nb.verts}
        for _ in range(40):
            step(0.5, w)
    for r in range(rounds):
        step(0.5)
        step(-0.53)
        push()
    push()


def make(name, nb, thick, colour, rough=0.6, metal=0.0, mat=None):
    me = bpy.data.meshes.new(name)
    nb.to_mesh(me)
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    for p in me.polygons:
        p.use_smooth = True
    sol = o.modifiers.new("Thick", "SOLIDIFY")
    sol.thickness, sol.offset, sol.use_rim, sol.use_even_offset = thick, 1.0, True, True
    me.materials.append(mat or material(name, colour, rough, metal))
    skin_to_body(o)
    return o


def garment(name, pick, fields, ease, thick, colour, rough=0.6, metal=0.0, smooth=0, flat=None):
    """-> (object, its finished shell as a bmesh, for bands cut from it)"""
    nb, L = region(pick)
    for fl in fields:
        cut(nb, L, fl)
    drop_bits(nb)
    if not nb.faces:
        raise RuntimeError(f"{name}: nothing left after the cuts")
    for v in nb.verts:
        p, n = real(v, L), Vector((v[L["nx"]], v[L["ny"]], v[L["nz"]])).normalized()
        v.co = p + n * ease(p, {k: v[L[k]] for k in GROUPS})
    if smooth:
        relax(nb, smooth, flat=flat)
    for v in nb.verts:
        v[L["sx"]], v[L["sy"]], v[L["sz"]] = v.co
    return make(name, nb, thick, colour, rough, metal), nb


def band(parent, name, fields, extra, thick, colour, rough=0.6):
    """A band (elastic, hem, cuff, waistband) cut from a finished garment's own shell and laid just outside it, so it
    can never sink into the garment or float off it."""
    nb = parent.copy()
    L = {k: nb.verts.layers.float[k] for k in LAY}
    for fl in fields:
        cut(nb, L, fl, back="s")
    drop_bits(nb, 0.02)
    nb.normal_update()
    for v in nb.verts:
        v.co += v.normal * extra
    return make(name, nb, thick, colour, rough)


const = lambda e: (lambda p, a: e)
# ---- levels (metres, this model is ~1.27 tall; the picture's proportions mapped onto the body)
NECK_Z = bone("Neck1")[0].z
NECKLINE = float(opt("--neckline", "1.0"))
T0, T1 = 0.2, 0.52                                          # off-shoulder start / puff sleeve end along the upper arm
HEM_TOP = float(opt("--top-hem", "0.862"))
WAIST = float(opt("--waist", "0.828"))
SHORT_HEM = float(opt("--short-hem", "0.655"))


def neck_f(p, a):                                            # torso: a horizontal line; arm: a ring at T0
    return (1 - a["aU"]) * (NECKLINE - p.z) + a["aU"] * (arm_t(p) - T0) * LARM


def sleeve_f(p, a):
    return (1 - a["aU"]) * 1.0 + a["aU"] * (T1 - arm_t(p)) * LARM


def puff(p, a):
    u = min(max((arm_t(p) - T0) / (T1 - T0), 0), 1)
    return a["aU"] * 0.015 * math.sin(math.pi * u) ** 0.7


top_pick = lambda c, a, f: a["aL"] < 0.3 and a["leg"] < 0.3 and HEM_TOP - 0.03 < c.z < NECK_Z + 0.01
top_cuts = [lambda p, a: p.z - HEM_TOP, neck_f, sleeve_f]
sh_pick = lambda c, a, f: a["aL"] < 0.05 and a["aU"] < 0.05 and SHORT_HEM - 0.03 < c.z < WAIST + 0.03
sh_cuts = [lambda p, a: WAIST - p.z, lambda p, a: p.z - SHORT_HEM]
# hide the skin under the top and the shorts (no poke-through when it moves): a vertex goes when every face around it
# lies at least MARGIN inside a garment, so no hole can show at an edge
MARGIN = 0.01
cov_v = []
for v in bm.verts:
    a, p = attr[v.index], v.co
    in_top = a["aL"] < 0.3 and a["leg"] < 0.3 and min(f(p, a) for f in top_cuts) > MARGIN
    in_sh = a["aL"] < 0.05 and a["aU"] < 0.05 and min(f(p, a) for f in sh_cuts) > MARGIN
    cov_v.append(in_top or in_sh)
face_cov = {f.index: all(cov_v[v.index] for v in f.verts) for f in bm.faces}
hide = body.vertex_groups.new(name="CoveredByClothes")
hide.add([v.index for v in bm.verts if v.link_faces and all(face_cov[f.index] for f in v.link_faces)], 1.0, "REPLACE")
mk = body.modifiers.new("HideCovered", "MASK")
mk.vertex_group, mk.invert_vertex_group = hide.name, True

vis_bm = out_bm.copy()
bmesh.ops.delete(vis_bm, geom=[f for f in vis_bm.faces if face_cov[f.index]], context="FACES")
bvh_vis = BVHTree.FromBMesh(vis_bm)

# Clothes are LOFTED, not cut from the skin: game bodies carry nipples, underwear shapes, a crotch bulge and
# overlapping layers, and cloth cut from them came out torn at the edges, with briefs and spikes. Each level along an
# axis (height for the torso and hips, the bone for a sleeve or a leg) gets the body's cross-section (plane x mesh
# edges), its convex hull (cloth bridges hollows), optionally a circular median (drops narrow bumps), sampled at fixed
# angles; the rings are smoothed along the axis and joined. Bands are the same loft over a few millimetres, further out.
from mathutils.geometry import convex_hull_2d

out_bm.verts.ensure_lookup_table()
NA = 64


def frame(origin, axis):
    """world -> local matrix whose z runs along axis from origin"""
    z = axis.normalized()
    x = z.cross(Vector((0, 1, 0)) if abs(z.y) < 0.9 else Vector((1, 0, 0))).normalized()
    y = z.cross(x)
    R = Matrix((x, y, z))
    M = R.to_4x4() @ Matrix.Translation(-origin)
    return M


def edges_of(keepv, M):
    vs = {i for i, a in enumerate(attr) if keepv(a, out_bm.verts[i].co)}
    return [(M @ e.verts[0].co, M @ e.verts[1].co) for e in out_bm.edges
            if e.verts[0].index in vs and e.verts[1].index in vs]


def profile(E, z, keep=None, median=0, na=None):
    na = na or NA
    pts = []
    for a_, b_ in E:
        if (a_.z - z) * (b_.z - z) < 0:
            q = a_.lerp(b_, (z - a_.z) / (b_.z - a_.z))
            if keep is None or keep(q):
                pts.append(q.xy)
    hull = [pts[i] for i in convex_hull_2d(pts)]
    c = sum(hull, Vector((0, 0))) / len(hull)
    rs = []
    for k in range(na):
        th = 2 * math.pi * k / na
        d = Vector((math.cos(th), math.sin(th)))
        best = 0.0
        for i in range(len(hull)):
            p0, p1 = hull[i] - c, hull[(i + 1) % len(hull)] - c
            e = p1 - p0
            den = d.x * e.y - d.y * e.x
            if abs(den) < 1e-12:
                continue
            t = (p0.x * e.y - p0.y * e.x) / den
            u = (p0.x * d.y - p0.y * d.x) / den
            if t > 0 and -1e-6 <= u <= 1 + 1e-6:
                best = max(best, t)
        rs.append(best)
    if median:                                               # circular median: narrow bumps (a bulge) go
        rs = [sorted(rs[(k + j) % na] for j in range(-median, median + 1))[median] for k in range(na)]
    return c, rs


PROFILES = {}
LOFT_RINGS = {}


def loft(name, E, M, z0, z1, ease, thick, colour, keep=None, median=0, cap=False, step=0.005, key=None,
         na=None, wave=None, fixed=None, uv=(1.0, 10.0), mat=None, snap=None):
    """ease(z) -> metres out from the hull; wave(z, angle) -> folds on top; fixed = take the shape at that level for
    every ring (frills that leave the body); uv = (tiles around, tiles per metre along) for the texture."""
    na = na or NA
    n = max(3, int(round((z1 - z0) / step)) + 1)
    zs = [z0 + (z1 - z0) * i / (n - 1) for i in range(n)]
    if fixed is not None:
        prof = [profile(E, fixed, keep, median, na)] * n
    else:
        prof = [profile(E, z, keep, median, na) for z in zs]
        for _ in range(3):                                   # smooth along the axis: no lumps from the low-poly body
            prof = [((prof[max(i - 1, 0)][0] + prof[i][0] * 2 + prof[min(i + 1, n - 1)][0]) / 4,
                     [(prof[max(i - 1, 0)][1][k] + prof[i][1][k] * 2 + prof[min(i + 1, n - 1)][1][k]) / 4
                      for k in range(na)]) for i in range(n)]
    Mi = M.inverted()
    lb = bmesh.new()
    uvl = lb.loops.layers.uv.new()
    rings = []
    for z, (c, rs) in zip(zs, prof):
        e = ease(z)
        ring = []
        for k, r in enumerate(rs):
            th = 2 * math.pi * k / na
            rr = r + e + (wave(z, th) if wave else 0.0)
            ring.append(lb.verts.new(Mi @ Vector((c.x + rr * math.cos(th), c.y + rr * math.sin(th), z))))
        rings.append(ring)
    if snap:                                                 # top ring onto another loft's edge where they meet
        for v in rings[-1]:
            q = min(snap, key=lambda w: (w.xy - v.co.xy).length)
            if (q.xy - v.co.xy).length < 0.01:
                v.co = q.copy()
    LOFT_RINGS[name] = [[v.co.copy() for v in r] for r in rings]
    for i in range(n - 1):
        for k in range(na):
            f = lb.faces.new((rings[i][k], rings[i][(k + 1) % na], rings[i + 1][(k + 1) % na], rings[i + 1][k]))
            for l, (du, di) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
                l[uvl].uv = ((k + du) / na * uv[0], (zs[i + di] - z0) * uv[1])
    if cap:                                                  # its own vertices: the crotch cap rides the pelvis only
        lb.faces.new([lb.verts.new(v.co + Vector((0, 0, 0.0004))) for v in rings[0]][::-1])
    bmesh.ops.recalc_face_normals(lb, faces=lb.faces[:])
    o = make(name, lb, thick, colour, mat=mat)
    lb.free()
    if cap:
        nv = len(o.data.vertices)
        cap_ids = list(range(nv - na, nv))
        for g in o.vertex_groups:
            g.remove(cap_ids)
        pg = o.vertex_groups.get(bone("Pelvis")[2]) or o.vertex_groups.new(name=bone("Pelvis")[2])
        pg.add(cap_ids, 1.0, "REPLACE")
    return o

BLUE, BLUE_D, INK = (0.55, 0.73, 0.92), (0.47, 0.65, 0.88), (0.24, 0.38, 0.66)
M_TOP = tex_mat("TopCotton", crinkle(BLUE, INK), 0.75)
M_BAND = tex_mat("TopElastic", elastic(BLUE_D, INK), 0.75)
I4 = Matrix.Identity(4)
E_torso = edges_of(lambda a, co: a["aU"] < 0.35 and a["aL"] < 0.05 and a["leg"] < 0.5, I4)
gath = lambda z, a, b: max(math.exp(-(z - a) / 0.012), math.exp(-(b - z) / 0.012))     # 1 at the elastic edges
loft("Top", E_torso, I4, HEM_TOP, NECKLINE, lambda z: 0.0045, 0.0016, BLUE, median=3, na=192, step=0.004,
     wave=lambda z, th: (0.0006 + 0.0012 * gath(z, HEM_TOP, NECKLINE)) * math.sin(48 * th + 0.8 * math.sin(3 * th + z * 60)),
     uv=(8, 14), mat=M_TOP)
for nm, a_, b_ in (("TopNeckBand", NECKLINE - 0.012, NECKLINE + 0.0008), ("TopHemBand", HEM_TOP - 0.0006, HEM_TOP + 0.011)):
    loft(nm, E_torso, I4, a_, b_, lambda z: 0.0094, 0.0016, BLUE_D, median=3, na=192, step=0.003,
         wave=lambda z, th: 0.0005 * math.sin(64 * th), uv=(4, 1 / (b_ - a_)), mat=M_BAND)
loft("TopNeckFrill", E_torso, I4, NECKLINE + 0.0002, NECKLINE + 0.0072, lambda z: 0.0092 + (z - NECKLINE) * 0.5,
     0.0008, BLUE, median=3, na=192, step=0.0014, fixed=NECKLINE - 0.004,
     wave=lambda z, th: 0.0024 * min(1.0, (z - NECKLINE) / 0.007) * math.sin(40 * th), uv=(8, 14), mat=M_TOP)
for sd in "LR":
    Ma = frame(shoulder[sd], elbow[sd] - shoulder[sd])
    E_arm = edges_of(lambda a, co: a["aU"] + a["aL"] > 0.15 and (co.x > 0) == (sd == "R"), Ma)
    z0, z1 = T0 * LARM, T1 * LARM
    pf = lambda z: 0.015 * math.sin(math.pi * min(max((z - z0) / (z1 - z0), 0), 1)) ** 0.7
    loft(f"Sleeve_{sd}", E_arm, Ma, z0, z1, lambda z: 0.0045 + pf(z), 0.0016, BLUE, na=112, step=0.003,
         wave=lambda z, th: (0.0006 + 0.0012 * gath(z, z0, z1)) * math.sin(28 * th), uv=(4, 14), mat=M_TOP)
    loft(f"SleeveBandTop_{sd}", E_arm, Ma, z0 - 0.0006, z0 + 0.008, lambda z: 0.009 + pf(z), 0.0016, BLUE_D, na=112,
         step=0.003, wave=lambda z, th: 0.0005 * math.sin(36 * th), uv=(2, 1 / 0.0086), mat=M_BAND)
    loft(f"SleeveCuff_{sd}", E_arm, Ma, z1 - 0.008, z1 + 0.0006, lambda z: 0.009 + pf(z), 0.0016, BLUE_D, na=112,
         step=0.003, wave=lambda z, th: 0.0005 * math.sin(36 * th), uv=(2, 1 / 0.0086), mat=M_BAND)
    loft(f"SleeveFrill_{sd}", E_arm, Ma, z1 + 0.0002, z1 + 0.007, lambda z: 0.009 + (z - z1) * 0.5, 0.0008, BLUE,
         na=112, step=0.0014, fixed=z1 - 0.004, wave=lambda z, th: 0.002 * min(1.0, (z - z1) / 0.0068) * math.sin(26 * th),
         uv=(4, 14), mat=M_TOP)

WHITE, WHITE_D, STITCH = (0.89, 0.89, 0.92), (0.84, 0.84, 0.88), (0.66, 0.67, 0.74)
M_DEN = tex_mat("ShortsDenim", denim(WHITE, STITCH), 0.8)
M_DEN_CUFF = tex_mat("ShortsCuffDenim", denim(WHITE_D, STITCH, rows=(0.12, 0.88), seed=4), 0.8)
M_DEN_BAND = tex_mat("WaistbandDenim", denim(WHITE_D, STITCH, rows=(0.15, 0.85), seed=6), 0.8)
E_hip = edges_of(lambda a, co: a["aL"] < 0.05 and a["aU"] < 0.05, I4)
CROTCH = min(v.co.z for v in bm.verts if v.co.z > SHORT_HEM and abs(v.co.x) < 0.004 and attr[v.index]["leg"] < 0.5
             and attr[v.index]["aL"] < 0.05) + 0.004
shorts = loft("Shorts", E_hip, I4, CROTCH, WAIST,
              lambda z: 0.0046, 0.0018, WHITE, median=4, cap=True,
              uv=(4, 10), mat=M_DEN)
for sd in (1, -1):
    kp = (lambda q: q.x > 0) if sd > 0 else (lambda q: q.x < 0)
    lg = loft(f"ShortsLeg_{'R' if sd > 0 else 'L'}", E_hip, I4, SHORT_HEM, CROTCH, lambda z: 0.0044, 0.0018,
              WHITE, keep=kp, uv=(2, 10), mat=M_DEN, snap=LOFT_RINGS["Shorts"][0])
    cf = loft(f"ShortsCuff_{'R' if sd > 0 else 'L'}", E_hip, I4, SHORT_HEM - 0.001, SHORT_HEM + 0.021, lambda z: 0.008,
              0.0024, WHITE_D, keep=kp, step=0.0035, uv=(2, 1 / 0.022), mat=M_DEN_CUFF)
    for o_ in (lg, cf):                                      # a leg tube follows its own thigh (pelvis at the top
        th = bone("Thigh", "R" if sd > 0 else "L")[2]        # only), never the other leg: that tore it into a flap
        for g in list(o_.vertex_groups):
            o_.vertex_groups.remove(g)
        gt, gp = o_.vertex_groups.new(name=th), o_.vertex_groups.new(name=bone("Pelvis")[2])
        for v in o_.data.vertices:
            w = 0.5 + 0.5 * min(1.0, max(0.0, (CROTCH - v.co.z) / 0.03))
            gt.add([v.index], w, "REPLACE")
            gp.add([v.index], 1 - w, "REPLACE")
loft("Waistband", E_hip, I4, WAIST - 0.016, WAIST + 0.0005, lambda z: 0.0074, 0.0014, WHITE_D, median=4, step=0.004,
     uv=(4, 1 / 0.0165), mat=M_DEN_BAND)

SILVER = material("Silver", (0.85, 0.86, 0.9), 0.25, 1.0)
WHITE_S = material("ShortsSeam", (0.7, 0.71, 0.76), 0.6)
dg = bpy.context.evaluated_depsgraph_get()
sbm = bmesh.new()
for o in [o for o in scene.objects if o.name.startswith(("Shorts", "Waistband"))]:
    e = o.evaluated_get(dg)
    tmp = e.to_mesh()
    t2 = bmesh.new()
    t2.from_mesh(tmp)
    t2.transform(o.matrix_world)
    m2 = bpy.data.meshes.new("tmp")
    t2.to_mesh(m2)
    sbm.from_mesh(m2)
    t2.free()
    e.to_mesh_clear()
sbm.normal_update()
bvh_sh = BVHTree.FromBMesh(sbm)


def on_shorts(x, z, off):
    hit = bvh_sh.ray_cast(Vector((x, 1.0, z)), Vector((0, -1, 0)))
    return (hit[0] + hit[1] * off, hit[1]) if hit[0] is not None else (None, None)


bp_, bn_ = on_shorts(0.0, WAIST - 0.008, 0.0012)
if bp_ is not None:
    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.0042, depth=0.0018)
    btn = bpy.context.active_object
    btn.name = "ShortsButton"
    btn.matrix_world = Matrix.Translation(bp_) @ bn_.to_track_quat("Z", "Y").to_matrix().to_4x4()
    btn.data.materials.append(SILVER)
    btn.modifiers.new("Round", "BEVEL").width = 0.0006
fly_x = lambda d: 0.011 if d < 0.045 else max(0.0, 0.011 * (1 - ((d - 0.045) / 0.02) ** 2))   # a J: down, then in
fly = [q for q in (on_shorts(fly_x(i * 0.0025), WAIST - 0.018 - i * 0.0025, 0.0007)[0] for i in range(27))
       if q is not None]
tubes_sh = []
if len(fly) > 3:
    cu = bpy.data.curves.new("ShortsFly", "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", 0.0008, 2
    sp_ = cu.splines.new("POLY")
    sp_.points.add(len(fly) - 1)
    for pt, c in zip(sp_.points, fly):
        pt.co = (*c, 1)
    fo = bpy.data.objects.new("ShortsFly", cu)
    scene.collection.objects.link(fo)
    cu.materials.append(WHITE_S)
    tubes_sh.append(fo)

def on_rim(th_deg, z, off):
    c = profile(E_hip, min(max(z, CROTCH + 0.002), WAIST - 0.001), None, 4)[0]
    th = math.radians(th_deg)
    d = Vector((math.cos(th), math.sin(th), 0))
    o_ = Vector((c.x, c.y, z)) + d * 0.4
    hit = bvh_sh.ray_cast(o_, -d)
    return (hit[0] + hit[1] * off, hit[1]) if hit[0] is not None else (None, None)


def seam(name, pts, r=0.00075, mat=None):
    pts = [q for q in pts if q is not None]
    if len(pts) < 3:
        return
    for _ in range(3):
        pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1, len(pts) - 1)] + [pts[-1]]
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", r, 2
    sp_ = cu.splines.new("POLY")
    sp_.points.add(len(pts) - 1)
    for pt, c in zip(sp_.points, pts):
        pt.co = (*c, 1)
    so = bpy.data.objects.new(name, cu)
    scene.collection.objects.link(so)
    cu.materials.append(mat or WHITE_S)
    tubes_sh.append(so)


loops = []
for th_deg in (62, 118, 12, 168, 247, 293, 270):              # belt loops round the waistband
    q, nq = on_rim(th_deg, WAIST - 0.008, 0.0016)
    if q is None:
        continue
    bpy.ops.mesh.primitive_cube_add(size=2)
    lo_ = bpy.context.active_object
    lo_.name = "BeltLoop"
    lo_.matrix_world = (Matrix.Translation(q) @ nq.to_track_quat("Z", "Y").to_matrix().to_4x4()
                        @ Matrix.Diagonal((0.0026, 0.0105, 0.0011, 1)))
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    lo_.modifiers.new("Round", "BEVEL").width = 0.0006
    lo_.data.materials.append(M_DEN_BAND)
    box_uv(lo_, 30)
    loops.append(lo_)
for sg in (1, -1):                                            # front pocket mouths: a curve from the waistband to the side
    pts = []
    for i in range(24):
        t = i / 23
        th_deg = 62 - 37 * math.sin(t * math.pi / 2)
        z = WAIST - 0.017 - 0.045 * (1 - math.cos(t * math.pi / 2))
        pts.append(on_rim(th_deg if sg > 0 else 180 - th_deg, z, 0.0012)[0])
    seam("ShortsPocket", pts)
for cth in (247, 293):
    outline = [(-11, 0.026), (11, 0.026), (11, 0.062), (0, 0.072), (-11, 0.062), (-11, 0.026)]
    pts = []
    for (a0, z0_), (a1, z1_) in zip(outline, outline[1:]):
        for i in range(10):
            t = i / 10
            pts.append(on_rim(cth + a0 + (a1 - a0) * t, WAIST - (z0_ + (z1_ - z0_) * t), 0.0012)[0])
    pts.append(pts[0])
    seam("ShortsBackPocket", pts)
seam("ShortsYoke", [on_rim(200 + 140 * i / 30, WAIST - 0.02 - 0.012 * math.sin(math.pi * i / 30), 0.0012)[0]
                    for i in range(31)])

ch_pick = lambda c, a, f: a["aU"] < 0.1 and 1.045 < c.z < 1.11 and abs(c.x) < 0.07
CH_LO, CH_HI = NECK_Z - 0.016, NECK_Z - 0.003
choker, _ = garment("Choker", ch_pick, [lambda p, a: p.z - CH_LO, lambda p, a: CH_HI - p.z], const(0.0016), 0.0024,
                 (0.05, 0.05, 0.06), rough=0.35, smooth=0.0016)
M_LEATHER_K = tex_mat("BlackLeather", leather((0.07, 0.07, 0.08)), 0.38)
choker.data.materials[0] = M_LEATHER_K
box_uv(choker, 40)

def clean_skin(zlo, zhi, strength=0.85):
    img = None
    for m in body.data.materials:
        for nd in m.node_tree.nodes if m and m.use_nodes else []:
            if nd.type == "TEX_IMAGE" and nd.image:
                img, node = nd.image, nd
    if img is None:
        return
    import numpy as np
    W, H = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(H, W, 4)
    uv = body.data.uv_layers.active.data
    mask = np.zeros((H, W), bool)
    for poly in body.data.polygons:
        vs = poly.vertices
        a = [attr[i] for i in vs]
        zs = [bm.verts[i].co.z for i in vs]
        if not (min(zs) > zlo and max(zs) < zhi and all(x["aL"] < 0.05 and x["aU"] < 0.3 for x in a)):
            continue
        tri = [uv[li].uv for li in poly.loop_indices]
        for k in range(1, len(tri) - 1):
            A, B, C = (np.array([t.x * W, t.y * H]) for t in (tri[0], tri[k], tri[k + 1]))
            x0, y0 = np.floor(np.minimum(np.minimum(A, B), C)).astype(int) - 1
            x1, y1 = np.ceil(np.maximum(np.maximum(A, B), C)).astype(int) + 1
            x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W - 1), min(y1, H - 1)
            if x1 <= x0 or y1 <= y0:
                continue
            X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            d = (B[1] - C[1]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[1] - C[1])
            if abs(d) < 1e-9:
                continue
            l1 = ((B[1] - C[1]) * (X - C[0]) + (C[0] - B[0]) * (Y - C[1])) / d
            l2 = ((C[1] - A[1]) * (X - C[0]) + (A[0] - C[0]) * (Y - C[1])) / d
            inside = (l1 >= -0.02) & (l2 >= -0.02) & (1 - l1 - l2 >= -0.02)
            mask[y0:y1 + 1, x0:x1 + 1] |= inside
    if mask.sum() < 50:
        return
    rgb = px[..., :3]
    ref = np.median(rgb[mask], 0)
    lum = lambda c: c[..., 0] * 0.3 + c[..., 1] * 0.59 + c[..., 2] * 0.11
    rec = ref[None, :] * (lum(rgb[mask]) / max(lum(ref), 1e-6))[:, None]
    rgb[mask] = rgb[mask] * (1 - strength) + np.clip(rec, 0, 1) * strength
    px[..., :3] = rgb
    new = bpy.data.images.new(img.name + "_clean", W, H, alpha=True)
    new.pixels = px.ravel()
    new.filepath_raw = os.path.join(out, "body_clean.png")
    new.file_format = "PNG"
    new.save()
    node.image = new


clean_skin(WAIST - 0.03, HEM_TOP + 0.03)

# sandals: a wedge under each foot (the model's feet are posed for heels) + round straps laid on the foot
nb, L = region(lambda c, a, f: a["foot"] > 0.6 and SGN * f.normal.z < -0.35)
drop_bits(nb, 0.2)
for v in nb.verts:
    v.co = real(v, L) - Vector((0, 0, 0.0012))
res = bmesh.ops.extrude_face_region(nb, geom=nb.faces[:], use_keep_orig=True)
for v in [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]:
    v.co.z = GROUND
bmesh.ops.recalc_face_normals(nb, faces=nb.faces[:])
me = bpy.data.meshes.new("Soles")
nb.to_mesh(me)
nb.free()
soles = bpy.data.objects.new("Soles", me)
scene.collection.objects.link(soles)
bv = soles.modifiers.new("Round", "BEVEL")
bv.width, bv.segments, bv.limit_method = 0.0012, 2, "ANGLE"
me.materials.append(tex_mat("SoleCork", cork((0.78, 0.63, 0.43)), 0.85))
box_uv(soles, 25)
skin_to_body(soles)

GOLD = tex_mat("GoldStrap", brushed((0.93, 0.72, 0.36)), 0.32, 0.75)
tubes = list(tubes_sh)


def tube(name, pts, radius, mat, cyclic=False):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", radius, 3
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for pt, c in zip(sp.points, pts):
        pt.co = (*c, 1)
    sp.use_cyclic_u = cyclic
    o = bpy.data.objects.new(name, cu)
    scene.collection.objects.link(o)
    cu.materials.append(mat)
    tubes.append(o)
    return o


def ribbon(name, pts, width, thick, mat, cyclic=False, bvh=None):
    """A flat strap through pts, lying on the nearest surface (its normal decides which way is flat)."""
    bvh = bvh or bvh_out
    n = len(pts)
    Ns = []
    for p in pts:
        hit = bvh.find_nearest(p, 0.015)                     # on the body: its normal; in the air: away from the axis
        Ns.append(hit[1].copy() if hit[0] is not None else Vector((p.x, p.y, 0)).normalized())
    for _ in range(30):                                       # no sudden flips where the strap leaves the body
        Ns = [(Ns[(i - 1) % n] + Ns[i] * 2 + Ns[(i + 1) % n]).normalized() if (cyclic or 0 < i < n - 1) else Ns[i]
              for i in range(n)]
    rb = bmesh.new()
    rings = []
    for i, p in enumerate(pts):
        t = (pts[(i + 1) % n] if (cyclic or i < n - 1) else p) - (pts[(i - 1) % n] if (cyclic or i > 0) else p)
        t.normalize()
        B = t.cross(Ns[i]).normalized()
        N = B.cross(t).normalized()
        rings.append([rb.verts.new(p + B * sx_ * width / 2 + N * sy_ * thick / 2)
                      for sx_, sy_ in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
    for i in range(n if cyclic else n - 1):
        r0, r1 = rings[i], rings[(i + 1) % n]
        for k in range(4):
            rb.faces.new((r0[k], r0[(k + 1) % 4], r1[(k + 1) % 4], r1[k]))
    if not cyclic:
        rb.faces.new(rings[0][::-1])
        rb.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(rb, faces=rb.faces[:])
    me = bpy.data.meshes.new(name)
    rb.to_mesh(me)
    rb.free()
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    o.modifiers.new("Round", "BEVEL").width = min(width, thick) * 0.3
    straps.append(o)
    return o


straps = []


def lay(p, off):
    hit = bvh_out.find_nearest(p)
    return hit[0] + hit[1] * off if hit[0] is not None else p


def across(s, ua, ub, d, ln, side):
    """foot top from the outer sole edge at ua to the inner edge at ub (fractions heel->toe)"""
    pts = []
    for i in range(61):
        t = i / 60
        v = -0.05 + 0.1 * t
        q = heel[s] + d * ((ua + (ub - ua) * t) * ln) + side * v
        hit = bvh_out.ray_cast(Vector((q.x, q.y, heel[s].z + 0.034)), Vector((0, 0, -1)))   # from under the shin
        if hit[0] is not None:
            pts.append(hit[0] + hit[1] * 0.0014)
    if len(pts) < 5:
        print("STRAP_SKIPPED", s, ua, ub, len(pts))
        return None
    e0 = lay(pts[0] + (pts[0] - pts[1]).normalized() * 0.002 - Vector((0, 0, 0.008)), 0.0014)
    e1 = lay(pts[-1] + (pts[-1] - pts[-2]).normalized() * 0.002 - Vector((0, 0, 0.008)), 0.0014)
    return [e0] + pts + [e1]


def laid(a, b, n=40, off=0.0015, it=12):
    """a strap from a to b lying on the skin: straight line, pushed onto the surface, relaxed, again"""
    pts = [a.lerp(b, i / (n - 1)) for i in range(n)]
    for _ in range(it):
        pts = [lay(q, off) for q in pts]
        pts = [pts[0]] + [(pts[i - 1] + pts[i + 1]) * 0.25 + pts[i] * 0.5 for i in range(1, n - 1)] + [pts[-1]]
    return [lay(q, off) for q in pts]


for s in "LR":
    d = (toe[s] - heel[s]).copy()
    d.z = 0
    ln = d.length
    d.normalize()
    side = Vector((-d.y, d.x, 0)) * (1 if s == "L" else -1)
    for ua, ub in ((0.5, 0.72), (0.72, 0.5), (0.74, 0.92), (0.92, 0.74)):
        pts = across(s, ua, ub, d, ln, side)
        if pts:
            ribbon(f"Strap_{s}", pts, 0.0046, 0.0012, GOLD)
    za = heel[s].z + 0.03                                              # ankle strap: a ring round the leg
    ring = [v.co for v in out_bm.verts if abs(v.co.z - za) < 0.008 and (v.co.x > 0) == (s == "R")
            and attr[v.index]["leg"] + attr[v.index]["foot"] > 0.5]
    c = sum(ring, Vector()) / len(ring)
    pts = []
    for i in range(36):
        a_ = 2 * math.pi * i / 36
        o_ = Vector((c.x + 0.1 * math.cos(a_), c.y + 0.1 * math.sin(a_), za))
        hit = bvh_out.ray_cast(o_, (Vector((c.x, c.y, za)) - o_).normalized())
        if hit[0] is not None:
            pts.append(hit[0] + hit[1] * 0.0016)
    ribbon(f"AnkleStrap_{s}", pts, 0.0045, 0.0013, GOLD, cyclic=True)
    front = max(pts, key=lambda q: q.y)                                # X over the instep, sole sides -> ankle front
    for sg in (1, -1):
        low = heel[s] + d * (0.42 * ln) + side * (0.03 * sg)
        low = lay(Vector((low.x, low.y, GROUND + 0.012)), 0.0014)
        high = front + side * (-0.012 * sg)
        ribbon(f"InstepStrap_{s}", laid(low, high), 0.0042, 0.0012, GOLD)
    bpy.ops.mesh.primitive_cube_add(size=2)                            # buckle on the outer side of the ankle strap
    bk = bpy.context.active_object
    bk.name = "Buckle"
    outer = max(pts, key=lambda q: (q - c).dot(-side))
    nrm = (outer - Vector((c.x, c.y, outer.z))).normalized()
    bk.matrix_world = (Matrix.Translation(outer + nrm * 0.001) @ nrm.to_track_quat("Z", "Y").to_matrix().to_4x4()
                       @ Matrix.Diagonal((0.0032, 0.0034, 0.0008, 1)))
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bk.modifiers.new("Round", "BEVEL").width = 0.0005
    bk.data.materials.append(GOLD)
    box_uv(bk, 60)
    straps.append(bk)

# ---- props: heart charm, bag, strap
bvh_body = BVHTree.FromBMesh(bm)


def surface_front(x, z):
    hit = bvh_body.ray_cast(Vector((x, 1.0, z)), Vector((0, -1, 0)))
    return hit[0], hit[1] * SGN


def heart(name, centre, normal, size, mat):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "2D"
    cu.extrude, cu.bevel_depth, cu.bevel_resolution = size * 0.12, size * 0.06, 2
    sp = cu.splines.new("BEZIER")
    pts = [((0, -0.5), (0.25, -0.2), (-0.25, -0.2)), ((0.5, 0.25), (0.5, 0.5), (0.45, 0.0)),
           ((0, 0.25), (-0.1, 0.5), (0.1, 0.5)), ((-0.5, 0.25), (-0.45, 0.0), (-0.5, 0.5))]
    sp.bezier_points.add(len(pts) - 1)
    sp.use_cyclic_u = True
    for bp, (co, hr, hl) in zip(sp.bezier_points, pts):
        bp.handle_left_type = bp.handle_right_type = "FREE"
        bp.co = (co[0] * size, co[1] * size, 0)
        bp.handle_right = (hr[0] * size, hr[1] * size, 0)
        bp.handle_left = (hl[0] * size, hl[1] * size, 0)
    o = bpy.data.objects.new(name, cu)
    scene.collection.objects.link(o)
    o.matrix_world = Matrix.Translation(centre) @ normal.to_track_quat("Z", "Y").to_matrix().to_4x4()
    cu.materials.append(mat)
    return o


def torus(bmx, centre, T, A, R, r, nu=14, nv=6):
    """a ring in bmesh bmx: plane spanned by T and A"""
    B = T.cross(A).normalized()
    vs = [[bmx.verts.new(centre + (T * math.cos(2 * math.pi * i / nu) + A * math.sin(2 * math.pi * i / nu))
                         * (R + r * math.cos(2 * math.pi * j / nv)) + B * r * math.sin(2 * math.pi * j / nv))
           for j in range(nv)] for i in range(nu)]
    for i in range(nu):
        for j in range(nv):
            bmx.faces.new((vs[i][j], vs[(i + 1) % nu][j], vs[(i + 1) % nu][(j + 1) % nv], vs[i][(j + 1) % nv]))


def ring_obj(name, rings_, mat):
    rb_ = bmesh.new()
    for args in rings_:
        torus(rb_, *args)
    bmesh.ops.recalc_face_normals(rb_, faces=rb_.faces[:])
    me_ = bpy.data.meshes.new(name)
    rb_.to_mesh(me_)
    rb_.free()
    o_ = bpy.data.objects.new(name, me_)
    scene.collection.objects.link(o_)
    for p_ in me_.polygons:
        p_.use_smooth = True
    me_.materials.append(mat)
    box_uv(o_, 60)
    return o_


hp, hn = surface_front(0.0, CH_LO - 0.003)
ring_c = ring_obj("ChokerRing", [(hp + hn * 0.0036, Vector((1, 0, 0)), Vector((0, 0, 1)), 0.0022, 0.0006)], GOLD)
hp2, hn2 = surface_front(0.0, CH_LO - 0.0105)
CORAL = material("HeartCoral", (0.98, 0.56, 0.44), 0.3, 0.35)
charm = heart("HeartCharm", hp2 + hn2 * 0.0042, hn2, 0.0085, CORAL)

# bag: a rounded flap bag at the right (+X) hip, facing front-right
hip_x = max(v.co.x for v in bm.verts if 0.62 < v.co.z < 0.8 and attr[v.index]["aL"] < 0.05)
BAG_C = Vector((hip_x + 0.036, 0.03, 0.705))
rot = Matrix.Rotation(math.radians(38), 4, "Z")
GREY = tex_mat("BagLeather", leather((0.27, 0.27, 0.3), 11), 0.5)
GREY_D = tex_mat("BagFlapLeather", leather((0.19, 0.19, 0.22), 12), 0.45)


def block(name, centre, half, bevel, mat):
    bpy.ops.mesh.primitive_cube_add(size=2)
    o = bpy.context.active_object
    o.name = name
    o.matrix_world = Matrix.Translation(centre) @ rot @ Matrix.Diagonal((*half, 1))
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    b = o.modifiers.new("Round", "BEVEL")
    b.width, b.segments = bevel, 4
    o.data.materials.append(mat)
    return o


BW, BT, BH = 0.068, 0.019, 0.078                              # half width, half thickness, half height
loc = lambda x, y, z: BAG_C + rot.to_3x3() @ Vector((x, y, z))  # bag frame: x = thickness (out), y = width
bag = block("Bag", BAG_C, (BT, BW, BH), 0.012, GREY)
def flap_outline(inset=0.0, rad=0.024, n=8):
    w, top, bot = BW + 0.002 - inset, BH * 1.03 - inset, -BH * 0.36 + inset
    r = rad - inset
    pts = [(-w, top), (w, top)]
    pts += [(w - r + r * math.cos(-math.pi / 2 * i / n), bot + r + r * math.sin(-math.pi / 2 * i / n)) for i in range(n + 1)]
    pts += [(-w + r - r * math.sin(math.pi / 2 * i / n), bot + r - r * math.cos(math.pi / 2 * i / n)) for i in range(n + 1)]
    return pts


fb = bmesh.new()
face = fb.faces.new([fb.verts.new(loc(BT + 0.0008, y, z)) for y, z in flap_outline()][::-1])
ext = bmesh.ops.extrude_face_region(fb, geom=[face])
for v in [g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)]:
    v.co += rot.to_3x3() @ Vector((0.0042, 0, 0))
bmesh.ops.recalc_face_normals(fb, faces=fb.faces[:])
fme = bpy.data.meshes.new("BagFlap")
fb.to_mesh(fme)
fb.free()
flap = bpy.data.objects.new("BagFlap", fme)
scene.collection.objects.link(flap)
flap.modifiers.new("Round", "BEVEL").width = 0.0014
fme.materials.append(GREY_D)
box_uv(flap, 14)
box_uv(bag, 14)
cs = bpy.data.curves.new("BagStitch", "CURVE")                # stitched line just inside the flap's edge
cs.dimensions, cs.bevel_depth, cs.bevel_resolution = "3D", 0.0006, 2
sp = cs.splines.new("POLY")
st_pts = [loc(BT + 0.0052, y, z) for y, z in flap_outline(0.005, n=10)[1:]] + [loc(BT + 0.0052, *flap_outline(0.005)[0])]
sp.points.add(len(st_pts) - 1)
for pt, c in zip(sp.points, st_pts):
    pt.co = (*c, 1)
stitch_o = bpy.data.objects.new("BagStitch", cs)
scene.collection.objects.link(stitch_o)
cs.materials.append(material("BagThread", (0.55, 0.55, 0.6), 0.7))
clasp = block("BagClasp", loc(BT + 0.0065, 0, -BH * 0.2), (0.002, 0.009, 0.006), 0.0015, SILVER)
R3 = rot.to_3x3()
arc = [loc(BT + 0.003, -BW * 0.85, -BH * 0.8).lerp(loc(BT + 0.003, BW * 0.85, -BH * 0.8), i / 22)
       + Vector((0, 0, -0.014 * math.sin(math.pi * i / 22))) for i in range(23)]
links = []
for i in range(len(arc) - 1):                                 # a real chain: links turned 90 degrees one after another
    T = (arc[i + 1] - arc[i]).normalized()
    A = (R3 @ Vector((1, 0, 0))) if i % 2 == 0 else T.cross(R3 @ Vector((1, 0, 0)))
    A = (A - T * A.dot(T)).normalized()
    links.append(((arc[i] + arc[i + 1]) / 2, T, A, 0.0036, 0.00075))
links.append((loc(BT + 0.003, -BW * 0.85, -BH * 0.8), R3 @ Vector((0, 1, 0)), Vector((0, 0, 1)), 0.0028, 0.0008))
links.append((loc(BT + 0.003, BW * 0.85, -BH * 0.8), R3 @ Vector((0, 1, 0)), Vector((0, 0, 1)), 0.0028, 0.0008))
chain_o = ring_obj("BagChain", links, SILVER)
strap_rings = ring_obj("BagStrapRings", [(loc(0.0, sg * BW * 0.75, BH + 0.0035), R3 @ Vector((0, 1, 0)), Vector((0, 0, 1)),
                                          0.004, 0.0009) for sg in (1, -1)], SILVER)

# strap: bag top -> front of the right shoulder -> over it -> down the back -> bag top; rests on the body and top
dg = bpy.context.evaluated_depsgraph_get()
rest_bm = bmesh.new()
for o in [body] + [o for o in scene.objects if o.name.startswith(("Top", "Sleeve"))]:
    e = o.evaluated_get(dg)
    m_ = e.to_mesh()
    tmp = bmesh.new()
    tmp.from_mesh(m_)
    tmp.transform(o.matrix_world)
    if o == body and SGN < 0:
        bmesh.ops.reverse_faces(tmp, faces=tmp.faces[:])
    m2 = bpy.data.meshes.new("tmp")
    tmp.to_mesh(m2)
    rest_bm.from_mesh(m2)
    tmp.free()
    e.to_mesh_clear()
bvh_rest = BVHTree.FromBMesh(rest_bm)
sx = shoulder["R"].x
ctrl = [loc(0.0, BW * 0.75, BH + 0.007), Vector((sx + 0.075, 0.07, 0.9)), Vector((sx + 0.03, 0.06, 1.0)),
        Vector((sx + 0.005, 0.02, 1.075)), Vector((sx + 0.005, -0.03, 1.07)), Vector((sx + 0.03, -0.06, 0.99)),
        Vector((sx + 0.075, -0.06, 0.9)), loc(0.0, -BW * 0.75, BH + 0.007)]
path = []
for i in range(len(ctrl) - 1):                                 # Catmull-Rom through the control points
    p0, p1, p2, p3 = ctrl[max(i - 1, 0)], ctrl[i], ctrl[i + 1], ctrl[min(i + 2, len(ctrl) - 1)]
    for j in range(12):
        t = j / 12
        path.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                           + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
path.append(ctrl[-1])
for _ in range(90):                                            # push out of the body, then relax (a strap is taut)
    for i, p in enumerate(path):
        hit = bvh_rest.find_nearest(p)
        if hit[0] is not None and (p - hit[0]).dot(hit[1]) < 0.0055:
            path[i] = hit[0] + hit[1] * 0.0055
    path = [path[0]] + [(path[i - 1] + path[i + 1]) * 0.25 + path[i] * 0.5 for i in range(1, len(path) - 1)] + [path[-1]]
strap_o = ribbon("BagStrap", path, 0.013, 0.0026, GREY_D, bvh=bvh_rest)
box_uv(strap_o, 40)
straps.remove(strap_o)

# curves -> meshes, props follow the skeleton
for o in (charm, stitch_o, *tubes):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.convert(target="MESH")
for o in (bag, flap, clasp, chain_o, strap_rings, stitch_o) + ((btn,) if bp_ is not None else ()):
    mw = o.matrix_world.copy()
    o.parent, o.parent_type, o.parent_bone = arm, "BONE", bone("Pelvis")[2]
    bpy.context.view_layer.update()
    o.matrix_world = mw
def skin_torso(o, z_lo, z_hi):
    """A bag strap hangs from the shoulder: weight it to the trunk only (pelvis at the bag, spine and the right
    clavicle at the shoulder). Weights copied from the skin would tie it to the arm and tear it when the arm moves."""
    names = {k: bone(k, sd)[2] for k, sd in (("Pelvis", ""), ("Spine4", ""), ("Clavicle", "R"))}
    gs = {k: o.vertex_groups.new(name=n) for k, n in names.items()}
    for v in o.data.vertices:
        z = (o.matrix_world @ v.co).z
        t = min(1.0, max(0.0, (z - z_lo) / (z_hi - z_lo)))
        c = min(1.0, max(0.0, (z - (z_hi - 0.05)) / 0.05))
        for k, w in (("Pelvis", 1 - t), ("Spine4", t * (1 - c)), ("Clavicle", t * c)):
            if w > 0:
                gs[k].add([v.index], w, "REPLACE")
    o.parent = arm
    am = o.modifiers.new("Armature", "ARMATURE")
    am.object = arm


skin_torso(strap_o, BAG_C.z + BH, shoulder["R"].z + 0.03)
box_uv(charm, 80)
for o in (charm, ring_c, *tubes, *straps, *loops):
    for p in o.data.polygons:
        p.use_smooth = True
    skin_to_body(o)

def fix_winding(o):
    """Downloaded parts are often wound inside-out or mixed (they look fine two-sided, then vanish or go black in a
    game engine). Decide on a WELDED copy (game meshes are split at every UV seam, so by index each UV island looks
    like its own part): per connected part make the winding consistent, then outward (faces point away from the
    part's centre, only when that is clear; flat cards are left alone); copy each face's decision back."""
    b = bmesh.new()
    b.from_mesh(o.data)
    b.faces.ensure_lookup_table()
    w = b.copy()
    fid = w.faces.layers.int.new("fid")
    for f in w.faces:
        f[fid] = f.index
    bmesh.ops.remove_doubles(w, verts=w.verts, dist=1e-6)
    seen = set()
    for f in w.faces:
        if f in seen:
            continue
        st, part = [f], []
        seen.add(f)
        while st:
            g = st.pop()
            part.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h not in seen:
                        seen.add(h)
                        st.append(h)
        if any(not e.is_contiguous for g in part for e in g.edges if len(e.link_faces) == 2):
            bmesh.ops.recalc_face_normals(w, faces=part)
        w.normal_update()
        c = sum((g.calc_center_median() for g in part), Vector()) / len(part)
        out_ = sum((g.calc_center_median() - c).dot(g.normal) * g.calc_area() for g in part)
        tot = sum(abs((g.calc_center_median() - c).dot(g.normal)) * g.calc_area() for g in part)
        if tot > 0 and out_ < -0.3 * tot:
            bmesh.ops.reverse_faces(w, faces=part)
    w.normal_update()
    b.normal_update()
    flip = [b.faces[f[fid]] for f in w.faces if f.normal.dot(b.faces[f[fid]].normal) < 0]
    if flip:
        bmesh.ops.reverse_faces(b, faces=flip)
        b.to_mesh(o.data)
    b.free()
    w.free()
    return len(flip)


def opaque_if_solid(m):
    """A texture's alpha wired to Alpha makes the glTF 'BLEND': engines then sort faces wrong and the skin shows
    patches of the far side. Solid textures (alpha all 1) are made opaque."""
    import numpy as np
    if not (m and m.use_nodes):
        return
    for l in list(m.node_tree.links):
        if l.to_socket.name == "Alpha" and l.from_node.type == "TEX_IMAGE" and l.from_node.image:
            a = np.array(l.from_node.image.pixels[:], dtype=np.float32)[3::4]
            if a.size and a.min() > 0.99:
                m.node_tree.links.remove(l)
                if hasattr(m, "surface_render_method"):
                    m.surface_render_method = "DITHERED"
                if hasattr(m, "blend_method"):
                    m.blend_method = "OPAQUE"


for o in meshes:
    if not o.hide_render:
        for m in o.data.materials:
            opaque_if_solid(m)
        n = fix_winding(o)
        if n:
            print("WINDING_FIXED", o.name, n)

bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "redressed.blend"))
bpy.ops.object.select_all(action="DESELECT")
for o in scene.objects:
    if o.type in ("MESH", "ARMATURE") and not o.hide_render:
        o.hide_set(False)
        o.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(out, "redressed.glb"), use_selection=True, export_apply=True)

# ---- renders: 6 sides + close-ups
scene.render.engine = "BLENDER_EEVEE"
scene.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("RW")
scene.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.2, 0.21, 0.23, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 1.4
for r_, e in (((50, 0, 150), 2.6), ((60, 0, -60), 1.0), ((-20, 0, 0), 0.5)):
    l = bpy.data.objects.new("RL", bpy.data.lights.new("RL", "SUN"))
    l.data.energy, l.data.use_shadow = e, False
    l.data.color = (1.0, 0.96, 0.93)
    l.rotation_euler = [math.radians(v) for v in r_]
    scene.collection.objects.link(l)
cam = bpy.data.objects.new("RC", bpy.data.cameras.new("RC"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
views = [(n, az, 0.66, 1.32, 0.7) for n, az in (("front", 0), ("threequarter", 35), ("side", 90), ("back", 180),
                                                 ("threequarter_back", 215), ("side_l", 270))]
views += [("c_chest", 0, 0.96, 0.42, 1.0), ("c_chest_r", 60, 0.93, 0.42, 1.0), ("c_chest_back", 160, 0.95, 0.42, 1.0),
          ("c_hips", 20, 0.72, 0.4, 1.0), ("c_feet", 25, 0.12, 0.3, 1.0), ("c_feet_side", 100, 0.12, 0.3, 1.0)]
for nm, az, cz, scale, aspect in views:
    scene.render.resolution_x, scene.render.resolution_y = int(RES * aspect), RES
    cam.data.ortho_scale = scale
    a = math.radians(az)
    ctr = Vector((0, 0, cz))
    cam.location = ctr + Vector((math.sin(a), math.cos(a), 0.08)).normalized() * 4    # the model faces +Y
    cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(out, f"{nm}.png")
    bpy.ops.render.render(write_still=True)
print("REDRESS_DONE", out)
