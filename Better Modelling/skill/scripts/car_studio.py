"""Stand a downloaded car model (.glb) in the same outdoor scene as huracan.py and render it.

    blender -b --factory-startup -P car_studio.py -- MODEL.glb OUT_DIR [--length 4.52] [--paint #f2b700] [--paint-mat NAME]
            [--caliper #f2c200] [--rims black|keep] [--flip] [--samples 96] [--views photo,hero,side,rear,front,top] [--half]

Real assets beat generated ones: a hand-made model of the car is the way to an exact likeness. This script only
normalises it (length along +X with the nose forward, wheels on the ground, scaled to the real length), repaints the
body (the material named by --paint-mat, else the largest strongly coloured one) as clear-coated lacquer, optionally
the calipers and rims, and renders it under a photographed sky on asphalt. Keep the model's licence and credit line.
"""
import math
import os
import sys
from collections import Counter

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import look, photo, render, sky  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
src, OUT = argv[0], os.path.abspath(argv[1])
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
LENGTH = float(opt("--length", "4.52"))
PAINT = opt("--paint", "#f2b700")
PAINT_MAT = opt("--paint-mat", "")
CALIPER = opt("--caliper", "")
RIMS = opt("--rims", "keep")
RIM_MAT = opt("--rim-mat", "")          # the rims' own material (find it by what sits at the wheel centres)
FLIP = "--flip" in argv
EXPOSURE = float(opt("--exposure", "0.3"))
SKY = opt("--sky", "kloofendal_48d_partly_cloudy_puresky")
PLATE = opt("--plate", "")              # registration text: UK-style plates front (white) and rear (yellow), never left off
PLATE_Z = [float(v) for v in opt("--plate-z", "0.255,0.525").split(",")]   # plate centre heights front, rear
GLASS_MAT = opt("--glass-mat", "")      # make this material clear glass (the cabin shows through, as in a photo)
SPOKES = opt("--spokes", "")            # "twin": replace the rim spokes (faces of --rim-mat inside the wheels) with five thin twin spokes
GROUND = opt("--ground", "asphalt")     # asphalt | gravel
SCENE = opt("--scene", "")              # park: stone pillar, iron railing and hedge behind the car
SUN_AZ = float(opt("--sun", "150"))
SKY_STRENGTH = float(opt("--sky-strength", "1.0"))
SAMPLES = int(opt("--samples", "96"))
VIEWS = opt("--views", "photo,hero,side,rear,front,top").split(",")
HALF = "--half" in argv
os.makedirs(OUT, exist_ok=True)


def srgb(h):
    h = h.lstrip("#")
    return tuple((int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))


for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.import_scene.gltf(filepath=src)
bpy.context.view_layer.update()
meshes = [o for o in bpy.data.objects if o.type == "MESH"]

# one parent to move everything
root = bpy.data.objects.new("CarRoot", None)
bpy.context.scene.collection.objects.link(root)
for o in bpy.data.objects:
    if o is not root and o.parent is None:
        o.parent = root
bpy.context.view_layer.update()
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
ext = hi - lo
along_y = ext.y > ext.x
k = LENGTH / max(ext.x, ext.y)
turn = (math.pi / 2 if along_y else 0.0) * (-1 if not FLIP else 1) + (math.pi if (FLIP and not along_y) else 0.0)
centre = (lo + hi) / 2
root.matrix_world = Matrix.Rotation(turn, 4, "Z") @ Matrix.Scale(k, 4) @ Matrix.Translation(Vector((-centre.x, -centre.y, -lo.z)))
bpy.context.view_layer.update()

PROFILE = opt("--profile-out", "")
if PROFILE:                                             # exact profiles for huracan.py --profile (same format as img3d_car.py)
    import json
    import numpy as np
    dg = bpy.context.evaluated_depsgraph_get()          # rays, not vertices: big flat panels have no vertices in their middle
    scn = bpy.context.scene

    def down(x, y):
        r = scn.ray_cast(dg, Vector((x, y, 3.0)), Vector((0, 0, -1)))
        return r[1].z if r[0] else None

    def side(x, z):
        r = scn.ray_cast(dg, Vector((x, 3.0, z)), Vector((0, -1, 0)))
        return r[1].y if r[0] else None
    L2 = LENGTH / 2
    rows = []
    for xc in np.linspace(-L2 + 0.04, L2 - 0.04, 120):
        zt = down(xc, 0.0)
        if zt is None or zt < 0.3:
            continue
        ws_ = [(z, side(xc, z)) for z in np.linspace(0.18, min(zt, 0.86), 30)]
        ws_ = [(z, y) for z, y in ws_ if y is not None]
        if not ws_:
            continue
        zm, w = max(ws_, key=lambda t: t[1])
        zs = down(xc, 0.86 * w) or zt
        ws = side(xc, zs - 0.02) or 0.9 * w
        wr = side(xc, zt - 0.04) or 0.6
        rows.append(dict(x=float(xc), zt=float(zt), zb=0.12, w=float(w), zm=float(zm), zs=float(zs), ws=float(min(ws, w)), wr=float(min(wr, w))))
    json.dump(dict(length=LENGTH, rows=rows), open(PROFILE, "w"), indent=1)
    print("PROFILE_WRITTEN", PROFILE, len(rows))
    if "none" in VIEWS:
        sys.exit(0)

# repaint the body
area, coloured = Counter(), {}
for o in meshes:
    for p in o.data.polygons:
        if o.material_slots and o.material_slots[p.material_index].material:
            area[o.material_slots[p.material_index].material.name] += p.area
for m in bpy.data.materials:
    b = m.node_tree and next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if b and not b.inputs["Base Color"].is_linked:
        c = b.inputs["Base Color"].default_value
        coloured[m.name] = max(c[:3]) - min(c[:3])
target = PAINT_MAT or max((n for n in area if coloured.get(n, 0) > 0.4), key=lambda n: area[n], default=None)
print("paint material:", target)
for m in bpy.data.materials:
    if not m.node_tree:
        continue
    b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not b:
        continue
    name = m.name.lower()
    if m.name == target:
        b.inputs["Base Color"].default_value = (*srgb(PAINT), 1)
        b.inputs["Metallic"].default_value = 0.0
        b.inputs["Roughness"].default_value = 0.14
        b.inputs["Coat Weight"].default_value = float(opt("--coat", "0.25"))   # a full mirror coat washes a yellow out with sky
        b.inputs["Coat Roughness"].default_value = 0.03
        b.inputs["Specular IOR Level"].default_value = 0.25
        b.inputs["Roughness"].default_value = 0.22
    elif CALIPER and "caliper" in name and not b.inputs["Base Color"].is_linked:
        b.inputs["Base Color"].default_value = (*srgb(CALIPER), 1)
        b.inputs["Roughness"].default_value = 0.3
    elif RIMS == "black" and (m.name == RIM_MAT or (not RIM_MAT and ("rim" in name or "wheel" in name or "alloy" in name))):
        for l in list(b.inputs["Base Color"].links):
            m.node_tree.links.remove(l)
        b.inputs["Base Color"].default_value = (0.015, 0.015, 0.017, 1)
        b.inputs["Metallic"].default_value = 0.6
        b.inputs["Roughness"].default_value = 0.25

def plate(front, text):
    """A 520 x 111 mm UK plate: reflective face, black characters, blue band with UK on the left."""
    dg = bpy.context.evaluated_depsgraph_get()
    scn = bpy.context.scene
    sgn = 1 if front else -1
    z = PLATE_Z[0 if front else 1]
    hits = []
    for dz in (-0.05, -0.025, 0.0, 0.025, 0.05, 0.08, 0.1):
        r = scn.ray_cast(dg, Vector((sgn * 4.0, 0, z + dz)), Vector((-sgn, 0, 0)))
        if r[0]:
            hits.append(r[1].x)
    if not hits:
        return
    face_x = (max(hits) if front else min(hits)) + sgn * 0.012      # in front of whatever sticks out most around it
    back_x = scn.ray_cast(dg, Vector((sgn * 4.0, 0, z)), Vector((-sgn, 0, 0)))[1].x
    basis = Matrix(((0, 0, sgn), (sgn, 0, 0), (0, 1, 0))).transposed()   # columns: reading direction, up, outward normal
    basis = Matrix(((0, sgn, 0), (0, 0, 1), (sgn, 0, 0))).transposed()

    def place(ob, local):
        m = basis.to_4x4()
        m.translation = Vector((face_x, 0, z)) + basis @ Vector(local)
        ob.matrix_world = m

    def mat(name, rgb, rough, coat=0.0):
        m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*rgb, 1)
        b.inputs["Roughness"].default_value = rough
        b.inputs["Coat Weight"].default_value = coat
        return m

    def slab(name, size, local, m):
        me = bpy.data.meshes.new(name)
        x, y, t = size[0] / 2, size[1] / 2, size[2]
        me.from_pydata([(-x, -y, -t), (x, -y, -t), (x, y, -t), (-x, y, -t), (-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)], [],
                       [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
        me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        place(ob, local)
        return ob

    tag = "F" if front else "R"
    face = mat("PlateWhite" if front else "PlateYellow", srgb("#f4f4ef") if front else srgb("#f7cf12"), 0.3, 0.6)
    slab(f"Plate{tag}", (0.52, 0.111, 0.006), (0, 0, 0), face)
    slab(f"PlateBand{tag}", (0.05, 0.105, 0.001), (-0.232, 0, 0.0004), mat("PlateBlue", srgb("#123e9a"), 0.4))
    depth = abs(face_x - back_x)
    if depth > 0.02:                                        # a black holder back to the bumper, so it does not float
        slab(f"PlateHolder{tag}", (0.46, 0.08, depth), (0, 0, -0.006), mat("PlateHolder", (0.01, 0.01, 0.011), 0.5))
    ink = mat("PlateInk", (0.004, 0.004, 0.004), 0.45)
    font = None
    for fp in ("C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf"):
        if os.path.exists(fp):
            font = bpy.data.fonts.load(fp, check_existing=True)
            break
    for body, size, local, condense, m in ((text, 0.105, (0.022, 0, 0.0006), 0.82, ink), ("UK", 0.03, (-0.232, -0.03, 0.0012), 1.0, mat("PlateUK", (0.9, 0.9, 0.9), 0.4))):
        cu = bpy.data.curves.new(f"PlateText{tag}{body}", "FONT")
        cu.body = body
        if font:
            cu.font = font
        cu.size = size
        cu.align_x, cu.align_y = "CENTER", "CENTER"
        cu.extrude = 0.0004
        cu.space_word = 1.6
        ob = bpy.data.objects.new(f"PlateText{tag}{body}", cu)
        bpy.context.scene.collection.objects.link(ob)
        ob.data.materials.append(m)
        place(ob, local)
        ob.scale = (condense, 1, 1)


if GLASS_MAT and bpy.data.materials.get(GLASS_MAT):
    gm = bpy.data.materials[GLASS_MAT]
    b = next(n for n in gm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    for l in list(b.inputs["Base Color"].links):
        gm.node_tree.links.remove(l)
    b.inputs["Base Color"].default_value = (0.82, 0.86, 0.88, 1)
    b.inputs["Metallic"].default_value = 0.0
    b.inputs["Roughness"].default_value = 0.04
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["IOR"].default_value = 1.9                  # a windscreen in a photo mostly shows the bright sky it reflects
    b.inputs["Specular IOR Level"].default_value = 1.0
    b.inputs["Coat Weight"].default_value = 1.0
    b.inputs["Coat Roughness"].default_value = 0.03
    if "Alpha" in b.inputs:
        b.inputs["Alpha"].default_value = 1.0


def wheels_found():
    """Wheel centres and sizes from the tyre faces (the material with 'tyre' or 'tire' in its name)."""
    import numpy as np
    pts = []
    for o in meshes:
        mw = o.matrix_world
        for p in o.data.polygons:
            m = o.material_slots[p.material_index].material if o.material_slots else None
            if m and ("tyre" in m.name.lower() or "tire" in m.name.lower()):
                pts.append(mw @ p.center)
    if not pts:
        return []
    P = np.array([v[:] for v in pts])
    out = []
    for sx in (1, -1):
        for sy in (1, -1):
            q = P[(np.sign(P[:, 0]) == sx) & (np.sign(P[:, 1]) == sy)]
            if len(q) < 20:
                continue
            c = Vector(((q[:, 0].max() + q[:, 0].min()) / 2, np.median(q[:, 1]), (q[:, 2].max() + q[:, 2].min()) / 2))
            R = (q[:, 2].max() - q[:, 2].min()) / 2
            out.append((c, R, float(np.abs(q[:, 1]).max()) * sy))
    return out


if SPOKES == "twin" and RIM_MAT:
    import bmesh as _bm
    import math as _m
    wh = wheels_found()
    rimblack = bpy.data.materials.get(RIM_MAT)
    for o in meshes:                                     # take the old spokes away (only inside the wheels)
        idx = [i for i, sl in enumerate(o.material_slots) if sl.material and sl.material.name == RIM_MAT]
        if not idx:
            continue
        b2 = _bm.new()
        b2.from_mesh(o.data)
        mw = o.matrix_world
        dead = []
        for f in b2.faces:
            if f.material_index in idx:
                c = mw @ f.calc_center_median()
                if any(((c.x - w[0].x) ** 2 + (c.z - w[0].z) ** 2) ** 0.5 < w[1] * 0.80 and abs(c.y - w[0].y) < 0.25 for w in wh):
                    dead.append(f)
        _bm.ops.delete(b2, geom=dead, context="FACES")
        b2.to_mesh(o.data)
        b2.free()
    for c, R, yout in wh:
        side = 1 if yout > 0 else -1
        rin = R * 0.74                                   # inside the rim lip
        yface = yout - side * 0.035
        for k in range(10):                              # five pairs of thin spokes, each pair meeting at the hub
            a = 2 * _m.pi * (k // 2) / 5 + (0.16 if k % 2 else -0.16)
            verts = []
            for rr, half, dy in ((0.055, 0.030, -0.03), (rin, 0.016, 0.0)):
                aa_c = a * (0.35 if rr < 0.1 else 1.0) + (2 * _m.pi * (k // 2) / 5) * (0.65 if rr < 0.1 else 0.0)
                for e in (-1, 1):
                    ang = aa_c + e * half / max(rr, 0.05)
                    for d2 in (0.0, -0.025):
                        verts.append((c.x + rr * _m.cos(ang), yface + side * (dy + d2), c.z + rr * _m.sin(ang)))
            me = bpy.data.meshes.new(f"Spoke{k}")
            me.from_pydata(verts, [], [(0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3), (0, 2, 3, 1), (4, 5, 7, 6)])
            b3 = _bm.new()
            b3.from_mesh(me)
            _bm.ops.recalc_face_normals(b3, faces=b3.faces)
            b3.to_mesh(me)
            b3.free()
            me.materials.append(rimblack)
            bpy.context.scene.collection.objects.link(bpy.data.objects.new(f"Spoke{k}", me))
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.07, depth=0.04, location=(c.x, yface - side * 0.01, c.z), rotation=(_m.radians(90), 0, 0))
        bpy.context.active_object.data.materials.append(rimblack)

if PLATE:
    plate(True, PLATE)
    plate(False, PLATE)

# ground and sky (the same as huracan.py, so the two can be compared)
mesh = bpy.data.meshes.new("Ground")
mesh.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)])
ground = bpy.data.objects.new("Ground", mesh)
bpy.context.scene.collection.objects.link(ground)
if GROUND == "gravel":                                 # loose pebbles: Voronoi cells of ~1.5 cm, each its own stone colour, rounded by bump
    gm_ = bpy.data.materials.new("Gravel")
    gm_.use_nodes = True
    nt = gm_.node_tree
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Roughness"].default_value = 0.85
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 62.0
    vor.inputs["Randomness"].default_value = 0.9
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cols = ["#6b5a47", "#9c8a72", "#b9a68a", "#7d7266", "#c9b99c", "#5a4c3d", "#a39480"]
    els = ramp.color_ramp.elements
    els[0].color = (*srgb(cols[0]), 1)
    els[1].position = 1.0
    els[1].color = (*srgb(cols[-1]), 1)
    for k, c in enumerate(cols[1:-1], 1):
        e = els.new(k / (len(cols) - 1))
        e.color = (*srgb(c), 1)
    ramp.color_ramp.interpolation = "CONSTANT"
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(vor.outputs["Color"], sep.inputs[0])
    nt.links.new(sep.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bs.inputs["Base Color"])
    vor2 = nt.nodes.new("ShaderNodeTexVoronoi")
    vor2.feature = "DISTANCE_TO_EDGE"
    vor2.inputs["Scale"].default_value = 62.0
    vor2.inputs["Randomness"].default_value = 0.9
    nt.links.new(tc.outputs["Object"], vor2.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 1.0
    bump.inputs["Distance"].default_value = 0.01
    nt.links.new(vor2.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    mesh.materials.append(gm_)
else:
    mesh.materials.append(photo("Asphalt", "asphalt_02", size=3.0, tint=(0.16, 0.16, 0.17), rough=0.8, dirt=0.0))
sky(SKY, sun_azimuth=SUN_AZ, strength=SKY_STRENGTH, exposure=EXPOSURE)


def flat(name, rgb, rough=0.6, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


ENV = []


def boxm(name, m, c, size):
    bpy.ops.mesh.primitive_cube_add(size=1, location=c)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = size
    ob.data.materials.append(m)
    ENV.append(ob)
    return ob


if SCENE == "park":                                     # behind the car: a low stone kerb, an iron railing, a stone pillar, a hedge
    iron, stone, hedge = flat("Iron", (0.012, 0.012, 0.012), 0.45, 0.6), flat("Stone", srgb("#b7ae9c"), 0.85), None
    try:
        stone = photo("StonePhoto", "concrete_wall_008", size=1.0, tint=srgb("#bdb4a2"), rough=0.9, dirt=0.3)
    except Exception:
        pass
    yb = 3.2
    boxm("Kerb", stone, (0, yb, 0.22), (16, 0.35, 0.44))
    for k in range(-60, 61):
        x = k * 0.12
        boxm(f"Bar{k}", iron, (x, yb, 0.44 + 0.65), (0.018, 0.018, 1.3))
    for z in (0.52, 1.62, 1.72):
        boxm(f"Rail{z}", iron, (0, yb, z), (16, 0.03, 0.035))
    for k in range(-30, 31):                             # the scrolls along the top: small rings between the rails
        bpy.ops.mesh.primitive_torus_add(major_radius=0.07, minor_radius=0.008, location=(k * 0.24 + 0.06, yb, 1.5), rotation=(math.radians(90), 0, 0))
        bpy.context.active_object.data.materials.append(iron)
        ENV.append(bpy.context.active_object)
    boxm("Pillar", stone, (-3.4, yb, 1.0), (0.6, 0.6, 2.0))
    boxm("PillarCap", stone, (-3.4, yb, 2.05), (0.75, 0.75, 0.12))
    g = flat("Hedge", srgb("#1f3318"), 0.95)
    nt = g.node_tree
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 6.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*srgb("#1d2f17"), 1)
    ramp.color_ramp.elements[1].color = (*srgb("#3d5528"), 1)
    nt.links.new(noise.outputs["Fac"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], nt.nodes["Principled BSDF"].inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.8
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], nt.nodes["Principled BSDF"].inputs["Normal"])
    boxm("Hedge", g, (0, 9.0, 2.5), (40, 1.0, 5.0))
try:                                                    # AgX greys out a strong paint colour; a camera keeps it, so contrast high
    bpy.context.scene.view_settings.view_transform = opt("--view", "Standard")
    bpy.context.scene.view_settings.look = "None"
except Exception:
    pass
W, H = (800, 450) if HALF else (1600, 900)
cams = {
    "photo": ((4.4, -2.15, 1.3), (0.35, -0.05, 0.55), 36),     # the car's right side, nose to the right, like a usual front three-quarter photo
    "photo_l": ((4.4, 2.15, 1.3), (0.35, 0.05, 0.55), 36),
    "hero": ((5.3, 3.5, 1.05), (0.1, 0.0, 0.52), 45),
    "side": ((0.0, 7.6, 0.75), (0.0, 0.0, 0.55), 50),
    "rear": ((-5.2, 3.7, 1.25), (-0.2, 0.0, 0.55), 45),
    "front": ((7.2, 0.0, 0.85), (0.0, 0.0, 0.5), 50),
    "top": ((0.0, 0.01, 9.0), (0.0, 0.0, 0.0), 40),
}
for name in VIEWS:
    at, tgt, lens = cams[name]
    look(name, at, tgt, lens)
    for o in ENV:                                       # the backdrop belongs to the reference view only: elsewhere it stands in front
        o.hide_render = not name.startswith("photo")
    render(os.path.join(OUT, name + ".png"), W, H, SAMPLES, "CYCLES")
if "--mask" in argv:                                    # exact silhouettes for refcheck.py --render-mask
    sc_ = bpy.context.scene
    ground.hide_render = True
    for o in ENV:
        o.hide_render = True
    sc_.render.film_transparent = True
    sc_.render.image_settings.color_mode = "RGBA"
    for name in VIEWS:
        at, tgt, lens = cams[name]
        look(name + "_m", at, tgt, lens)
        render(os.path.join(OUT, name + "_mask.png"), W, H, 1, "CYCLES")
    ground.hide_render = False
    sc_.render.film_transparent = False
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "car.blend"))
print("CAR_STUDIO_DONE", OUT)
