"""Turn an image-to-3D car (img3d_texture.py's painted.glb) into a clean studio car: real size, real materials.

    blender -b --factory-startup -P img3d_car.py -- painted.glb OUT_DIR [--length 4.459] [--width 1.924] [--paint #f2b700]
            [--samples 96] [--views hero,side,rear,front,top,photo] [--half]

The drawn colours are only used to tell the parts apart: each vertex is labelled paint, dark trim, glass (and the
dark wheel parts become tyre or rim by their distance from the wheel centre); labels are smoothed over the mesh so
specks go, and a few rules fix what the drawing gets wrong (a bonnet or roof is never black, glass only in the
cabin). Then it is scaled to the real length and width, stood on asphalt under a photographed sky, and rendered
with lacquer, glass, gloss trim and rubber. Writes hero.png ... and car.blend.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import look, photo, render, sky  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
src, OUT = argv[0], os.path.abspath(argv[1])
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
LENGTH, WIDTH = float(opt("--length", "4.459")), float(opt("--width", "1.924"))
PAINT = opt("--paint", "#f2b700")
SAMPLES = int(opt("--samples", "96"))
VIEWS = opt("--views", "hero,side,rear,front,top,photo").split(",")
HALFRES = "--half" in argv
os.makedirs(OUT, exist_ok=True)

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.import_scene.gltf(filepath=src)
car = next(o for o in bpy.data.objects if o.type == "MESH")
me = car.data
bpy.context.view_layer.update()

# ---------------------------------------------------------------- frame: length along +X (nose forward), on the ground
co = np.array([v.co[:] for v in me.vertices], np.float64)
ext = co.max(0) - co.min(0)
long_ax = 0 if ext[0] > ext[1] else 1
side_ax = 1 - long_ax
lo, hi = co.min(0), co.max(0)
u = (co[:, long_ax] - lo[long_ax]) / ext[long_ax]
tail_top = co[u < 0.12, 2].max()
nose_top = co[u > 0.88, 2].max()
sign = 1.0 if nose_top < tail_top else -1.0          # the nose is the low end
x = (co[:, long_ax] - (lo[long_ax] + hi[long_ax]) / 2) * sign
y = (co[:, side_ax] - (lo[side_ax] + hi[side_ax]) / 2) * sign
z = co[:, 2] - lo[2]
k = LENGTH / ext[long_ax]
kw = WIDTH / (ext[side_ax] * k)                       # image-to-3D gets the width wrong: set it from the real car
new = np.stack([x * k, y * k * kw, z * k], 1)
me.vertices.foreach_set("co", new.astype(np.float32).ravel())
me.update()
co = new
L2, W2, H = LENGTH / 2, WIDTH / 2, co[:, 2].max()
print("frame: nose", "+" if sign > 0 else "-", "width fix", round(kw, 3), "height", round(H, 3))

PROFILE = opt("--profile-out", "")
if PROFILE:                                           # measured profiles along the car, for a clean rebuild (huracan.py --profile)
    import json
    xs = np.linspace(-L2 + 0.03, L2 - 0.03, 120)
    rows = []
    for xc in xs:
        band = np.abs(co[:, 0] - xc) < 0.03
        if band.sum() < 30:
            continue
        b_ = co[band]
        ay_ = np.abs(b_[:, 1])
        centre = b_[ay_ < 0.12]
        zt = float(centre[:, 2].max()) if len(centre) else float(b_[:, 2].max())
        lowc = b_[(ay_ < 0.45)]
        zb = float(np.percentile(lowc[:, 2], 2)) if len(lowc) else 0.12
        body = b_[(b_[:, 2] > 0.18) & (b_[:, 2] < min(zt, 0.86))]
        w = float(np.percentile(np.abs(body[:, 1]), 99.5)) if len(body) else W2
        zm = float(body[np.argmax(np.abs(body[:, 1])), 2]) if len(body) else 0.5
        outer = b_[ay_ > 0.86 * w]
        zs = float(np.percentile(outer[:, 2], 99)) if len(outer) else zt
        upper = b_[b_[:, 2] > zs - 0.03]
        ws = float(np.percentile(np.abs(upper[:, 1]), 98)) if len(upper) else w * 0.9
        roof = b_[b_[:, 2] > zt - 0.045]
        wr = float(np.percentile(np.abs(roof[:, 1]), 98)) if len(roof) else 0.6
        rows.append(dict(x=float(xc), zt=zt, zb=zb, w=w, zm=zm, zs=zs, ws=ws, wr=wr))
    json.dump(dict(length=LENGTH, rows=rows), open(PROFILE, "w"), indent=1)
    print("PROFILE_WRITTEN", PROFILE, len(rows))
    if "none" in VIEWS:
        sys.exit(0)

# ---------------------------------------------------------------- labels from the drawn colours
nv = len(me.vertices)
col_attr = me.color_attributes[0]
loops_v = np.empty(len(me.loops), np.int64)
me.loops.foreach_get("vertex_index", loops_v)
lc = np.empty(len(me.loops) * 4, np.float32)
if col_attr.domain == "CORNER":                       # img3d bakes display (sRGB) values that Blender reads back as "color"
    col_attr.data.foreach_get("color", lc)
    lc = lc.reshape(-1, 4)[:, :3]
    vc = np.zeros((nv, 3))
    cnt = np.zeros(nv)
    np.add.at(vc, loops_v, lc)
    np.add.at(cnt, loops_v, 1)
    vc /= np.maximum(cnt, 1)[:, None]
else:
    pc = np.empty(nv * 4, np.float32)
    col_attr.data.foreach_get("color", pc)
    vc = pc.reshape(-1, 4)[:, :3]
mx, mn = vc.max(1), vc.min(1)
v_ = mx
s_ = (mx - mn) / np.maximum(mx, 1e-6)
r, g, b = vc[:, 0], vc[:, 1], vc[:, 2]
hue = np.zeros(nv)
d = np.maximum(mx - mn, 1e-6)
hue = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
PAINT_L, DARK_L, GLASS_L = 0, 1, 2
lab = np.full(nv, PAINT_L)
lab[v_ < 0.30] = DARK_L
lab[(s_ < 0.30) & (v_ >= 0.30) & (b >= r - 0.03)] = GLASS_L
lab[(hue > 30) & (hue < 80) & (s_ > 0.35) & (v_ > 0.35)] = PAINT_L

# vertex normals and adjacency
nrm = np.empty(nv * 3, np.float32)
me.vertices.foreach_get("normal", nrm)
nrm = nrm.reshape(-1, 3)
ev = np.empty(len(me.edges) * 2, np.int64)
me.edges.foreach_get("vertices", ev)
ev = ev.reshape(-1, 2)
ux = (co[:, 0] + L2) / LENGTH                          # 0 tail .. 1 nose
tz = co[:, 2] / H
ay = np.abs(co[:, 1]) / W2


def smooth(lab, n, classes=3):
    for _ in range(n):
        votes = np.zeros((nv, classes))
        votes[np.arange(nv), lab] += 1.5
        np.add.at(votes, (ev[:, 0], lab[ev[:, 1]]), 1)
        np.add.at(votes, (ev[:, 1], lab[ev[:, 0]]), 1)
        lab = votes.argmax(1)
    return lab


lab = smooth(lab, 6)
# rules: glass only in the cabin band; bonnet, roof and the upper sides are never black or glass
cabin = (tz > 0.55) & (ux > 0.28) & (ux < 0.72)
lab[(lab == GLASS_L) & ~cabin] = PAINT_L
top = nrm[:, 2] > 0.55
lab[top & (ux > 0.70) & (lab == DARK_L) & (tz > 0.45)] = PAINT_L       # bonnet: the drawing smeared shadows on it
lab[top & (ux < 0.30) & (ux > 0.08) & (lab == GLASS_L)] = PAINT_L
lab = smooth(lab, 4)

# wheels: dark parts low on the sides; tyre outside 0.78 of the radius, rim inside
WHEEL = 3
wheel_lab = lab.copy()
tyre_mask = np.zeros(nv, bool)
rim_mask = np.zeros(nv, bool)
for front in (True, False):
    for s in (1, -1):
        sel = (lab == DARK_L) & (tz < 0.62) & (co[:, 1] * s > 0.55 * W2) & ((ux > 0.5) if front else (ux < 0.5))
        if sel.sum() < 50:
            continue
        pts = co[sel]
        cx, cz = np.median(pts[:, 0]), (pts[:, 2].max() + 0.0) / 2
        R = pts[:, 2].max() / 2
        rr = np.hypot(co[:, 0] - cx, co[:, 2] - cz)
        near = (rr < R * 1.05) & (co[:, 1] * s > 0.45 * W2)
        tyre_mask |= near & (rr > R * 0.78) & (lab == DARK_L)
        rim_mask |= near & (rr <= R * 0.78) & (lab == DARK_L)
        print("wheel", "front" if front else "rear", s, "centre", round(cx, 2), round(cz, 2), "R", round(R, 3))

# ---------------------------------------------------------------- materials
def srgb(h):
    h = h.lstrip("#")
    return tuple((int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))


def mat(name, colour, rough, metal=0.0, coat=0.0, trans=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (*colour, 1)
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    if coat:
        bs.inputs["Coat Weight"].default_value = coat
        bs.inputs["Coat Roughness"].default_value = 0.02
    return m


mats = [mat("Paint", srgb(PAINT), 0.14, 0.0, 1.0), mat("Trim", (0.015, 0.015, 0.017), 0.3, 0.1, 0.5),
        mat("Glass", (0.008, 0.009, 0.012), 0.02, 0.0, 1.0), mat("Tyre", (0.03, 0.03, 0.032), 0.85),
        mat("Rim", (0.02, 0.02, 0.022), 0.22, 0.7, 0.6)]
me.materials.clear()
for m in mats:
    me.materials.append(m)
vlab = lab.copy()
vlab[tyre_mask] = 3
vlab[rim_mask] = 4
fl = np.empty(len(me.polygons), np.int64)
starts = np.empty(len(me.polygons), np.int64)
me.polygons.foreach_get("loop_start", starts)
tri = loops_v.reshape(-1, 3) if len(me.loops) == 3 * len(me.polygons) else None
if tri is not None:
    l3 = vlab[tri]
    fl = np.array([np.bincount(row, minlength=5).argmax() for row in l3])
else:
    for i, p in enumerate(me.polygons):
        fl[i] = np.bincount(vlab[list(p.vertices)], minlength=5).argmax()
me.polygons.foreach_set("material_index", fl)
me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
car.data.color_attributes.remove(col_attr)
print("labels", np.bincount(fl, minlength=5))

# ---------------------------------------------------------------- ground, sky, cameras
mesh = bpy.data.meshes.new("Ground")
mesh.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)])
ground = bpy.data.objects.new("Ground", mesh)
bpy.context.scene.collection.objects.link(ground)
try:
    mesh.materials.append(photo("Asphalt", "asphalt_02", size=3.0, tint=(0.16, 0.16, 0.17), rough=0.8, dirt=0.0))
except Exception as e:
    print("ground photo failed:", e)
    mesh.materials.append(mat("Asphalt", (0.05, 0.05, 0.055), 0.85))
sky("kloofendal_48d_partly_cloudy_puresky", sun_azimuth=150.0, strength=1.0, exposure=-0.7)
Wd, Hd = (800, 450) if HALFRES else (1600, 900)
cams = {
    "hero": ((5.3, 3.5, 1.05), (0.1, 0.0, 0.52), 45),
    "photo": ((4.6, 2.6, 1.55), (0.2, -0.1, 0.5), 40),      # about where the reference photo was taken
    "side": ((0.0, 7.6, 0.75), (0.0, 0.0, 0.55), 50),
    "rear": ((-5.2, 3.7, 1.25), (-0.2, 0.0, 0.55), 45),
    "front": ((7.2, 0.0, 0.85), (0.0, 0.0, 0.5), 50),
    "top": ((0.0, 0.01, 9.0), (0.0, 0.0, 0.0), 40),
}
for name in VIEWS:
    at, target, lens = cams[name]
    look(name, at, target, lens)
    render(os.path.join(OUT, name + ".png"), Wd, Hd, SAMPLES, "CYCLES")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "car.blend"))
print("IMG3D_CAR_DONE", OUT)
