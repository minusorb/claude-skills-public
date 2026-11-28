"""A Huracan-style mid-engine supercar (LP610-4 proportions: 4.46 m long, 1.92 m wide, 1.165 m high, 2.62 m wheelbase).

    node run.js huracan.py -- --out DIR [--paint #f5c400] [--samples 64] [--views hero,side,rear,front,top] [--half]

The body is one lofted surface: at every station along the car a half cross-section runs through eight control points
(keel, sill, widest point, shoulder crease, glass line, roof edge, roof centre) as Catmull-Rom curves, the shoulder
kept as a crisp crease; every control value is a measured profile along the car, smoothed. Glass, trim and grilles
are faces of that surface picked by where they sit. Wheel arches are cut and snapped to circles; side intakes are
pressed in. Separate parts: louvred engine cover, head and tail lamps (drawn in their own UVs), grilles, mirrors,
quad exhausts, splitter, and wheels with twin-spoke rims, discs and calipers. No badges or names.
Writes hero.png, side.png, rear.png, front.png, top.png and huracan.blend / huracan.glb.
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

from kit import export, look, photo, render, sky

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
arg = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
OUT = os.path.abspath(arg("--out", "huracan_out"))
PAINT = arg("--paint", "#f2b700")
SAMPLES = int(arg("--samples", "64"))
VIEWS = arg("--views", "hero,side,rear,front,top").split(",")
HALFRES = "--half" in argv
PROFILE = arg("--profile", "")          # profiles measured on an image-to-3D mesh of the real car (img3d_car.py --profile-out)
os.makedirs(OUT, exist_ok=True)

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

LEN = 4.459
HX = LEN / 2
AXF, AXR = 1.17, -1.45                     # axles: 2.62 m apart, short rear overhang
RTF, RTR = 0.330, 0.346                    # tyre radii (245/30 R20 front, 305/30 R20 rear)


def srgb(h):
    h = h.lstrip("#")
    return tuple((int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))


# ---------------------------------------------------------------- profiles along the car (x: tail -2.23 .. nose +2.23)
NX = 330
XS = np.linspace(-HX, HX, NX)


def prof(table, smooth=4):
    tx, tv = zip(*table)
    v = np.interp(XS, tx, tv)
    if smooth:
        k = np.exp(-0.5 * (np.arange(-3 * smooth, 3 * smooth + 1) / smooth) ** 2)
        k /= k.sum()
        v = np.convolve(np.pad(v, 3 * smooth, mode="edge"), k, mode="valid")
    return v


ZT = prof([(-2.23, 0.86), (-2.20, 0.915), (-2.10, 0.945), (-1.95, 0.958), (-1.6, 0.985), (-1.2, 1.045), (-0.8, 1.105), (-0.45, 1.152),
           (-0.2, 1.165), (0.05, 1.15), (0.30, 1.075), (0.55, 0.965), (0.80, 0.85), (1.0, 0.80), (1.4, 0.72), (1.8, 0.635), (2.05, 0.565),
           (2.18, 0.485), (2.23, 0.445)], 3)                                    # roof / deck / bonnet centre line
ZB = prof([(-2.23, 0.33), (-2.12, 0.24), (-1.98, 0.135), (1.88, 0.12), (2.12, 0.13), (2.23, 0.165)], 3)     # underside
W = prof([(-2.23, 0.83), (-2.15, 0.915), (-1.95, 0.955), (-1.45, 0.962), (-1.0, 0.95), (-0.6, 0.928), (0.0, 0.908), (0.5, 0.915),
          (0.95, 0.938), (1.17, 0.946), (1.5, 0.938), (1.85, 0.90), (2.08, 0.84), (2.2, 0.77), (2.23, 0.72)])          # widest half width
ZM = prof([(-2.23, 0.62), (-1.45, 0.62), (-0.6, 0.53), (0.5, 0.51), (1.17, 0.55), (2.0, 0.45), (2.23, 0.40)])     # height of the widest line
ZS = prof([(-2.23, 0.845), (-2.1, 0.905), (-1.8, 0.94), (-1.45, 0.955), (-1.1, 0.94), (-0.7, 0.892), (-0.2, 0.852), (0.4, 0.822),
           (0.8, 0.79), (1.17, 0.758), (1.5, 0.712), (1.8, 0.618), (2.05, 0.545), (2.18, 0.475), (2.23, 0.432)], 3)      # shoulder crease
WS = prof([(-2.23, 0.74), (-2.1, 0.85), (-1.8, 0.895), (-1.45, 0.905), (-1.0, 0.86), (-0.6, 0.805), (0.0, 0.785), (0.5, 0.80),
           (0.9, 0.858), (1.17, 0.878), (1.6, 0.86), (1.95, 0.80), (2.15, 0.72), (2.23, 0.66)])                         # shoulder half width
CAB = prof([(-2.23, 0.0), (-1.30, 0.0), (-0.80, 1.0), (0.92, 1.0), (1.15, 0.0), (2.23, 0.0)], 3)                    # greenhouse share (cab-forward)
WR = prof([(-2.23, 0.6), (-1.5, 0.6), (-0.9, 0.585), (-0.3, 0.548), (0.1, 0.54), (0.5, 0.6), (0.85, 0.72), (2.23, 0.72)], 3)  # roof edge


if PROFILE:                             # replace the drawn profiles by measured ones between the ends
    import json
    pdata = json.load(open(PROFILE))
    rows = pdata["rows"]
    kx = LEN / pdata.get("length", LEN)
    for r in rows:
        r["x"] *= kx
    for key in ("zt", "zs", "w", "ws", "wr"):             # a mirror or a stray part hit by one ray: replaced by its neighbours' median
        vals = np.array([r[key] for r in rows])
        med = np.array([np.median(vals[max(0, i - 3):i + 4]) for i in range(len(vals))])
        for r, v, m_ in zip(rows, vals, med):
            if abs(v - m_) > 0.06:
                r[key] = float(m_)
    zmax = max(r["zt"] for r in rows)
    kz = 1.165 / zmax                    # the real roof height
    inner = [r for r in rows if abs(r["x"]) < 1.95]

    def merged(key, own, scale=1.0, smooth=14, front=1.95):
        tab = [(XS[0], own[0]), (-2.1, float(np.interp(-2.1, XS, own)))]
        tab += [(r["x"], r[key] * scale) for r in inner if r["x"] < front]
        tab += [(x_, float(np.interp(x_, XS, own))) for x_ in np.linspace(front + 0.1, 2.1, 6)] + [(XS[-1], own[-1])]
        return prof(tab, smooth)
    NOSE_T = prof([(-2.23, 0.86), (1.25, 0.88), (1.5, 0.79), (1.75, 0.70), (2.0, 0.585), (2.15, 0.51), (2.23, 0.445)], 4)   # bonnet: one long fall to a low, sharp nose
    NOSE_S = prof([(-2.23, 0.84), (1.25, 0.80), (1.5, 0.74), (1.75, 0.665), (2.0, 0.56), (2.15, 0.485), (2.23, 0.432)], 4)
    ZT = merged("zt", NOSE_T, kz, front=1.25)
    ZS = np.minimum(merged("zs", NOSE_S, kz, front=1.25), ZT - 0.012)
    W = merged("w", W)
    WS = np.minimum(merged("ws", WS), W - 0.01)
    WR = np.where(CAB > 0.05, merged("wr", WR, 1.0, 10), WR)


def catmull(points, counts):
    """Points along a Catmull-Rom chain; counts[i] samples on segment i (the end point is added once)."""
    P = [points[0] * 2 - points[1]] + list(points) + [points[-1] * 2 - points[-2]]
    out = []
    for i, n in enumerate(counts):
        p0, p1, p2, p3 = P[i], P[i + 1], P[i + 2], P[i + 3]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(points[-1])
    return out


SEG_A = [4, 6, 10, 14]          # keel -> sill -> rocker -> widest -> shoulder
SEG_B = [10, 14, 16]            # shoulder -> glass line -> roof edge -> centre
I_C = np.cumsum([0] + SEG_A + SEG_B)        # half-section index of each control point
NH = I_C[-1] + 1


def section(i):
    """Half cross-section (y >= 0) at station i: NH points (y, z) from the keel to the top centre."""
    x, zb, w, zm, zs, ws, zt, c, wr = XS[i], ZB[i], W[i], ZM[i], ZS[i], WS[i], ZT[i], CAB[i], WR[i]
    a = [np.array(p) for p in ((0.0, zb), (0.8 * w, zb), (0.975 * w, zb + 0.075), (w, zm), (ws, zs))]
    if x > 0:                                   # bonnet: fenders crest at the shoulder, a soft ridge down the middle
        o5, o6, o7 = (0.70 * ws, zs + 0.45 * (zt - zs) - 0.004), (0.30 * ws, zt - 0.007), (0.0, zt)
    else:                                       # rear deck: buttresses either side, the engine cover a little lower
        o5, o6, o7 = (0.78 * ws, zs + 0.72 * (zt - zs)), (0.6, zt), (0.0, zt - 0.022)
    g5, g6, g7 = (ws - 0.035, zs + 0.03), (wr, zt - 0.032), (0.0, zt)
    mix = lambda p, q: (p[0] * (1 - c) + q[0] * c, p[1] * (1 - c) + q[1] * c)
    b = [a[-1]] + [np.array(mix(p, q)) for p, q in ((o5, g5), (o6, g6), (o7, g7))]
    pa = catmull(a, SEG_A)
    pb = catmull(b, SEG_B)
    return np.array(pa[:-1] + pb)


SECT = np.array([section(i) for i in range(NX)])          # NX x NH x 2


def plan(x, y, z):
    """Seen from above the nose is an arrowhead and the tail corners are rounded: pull the corners back."""
    ay = min(abs(y) / 0.95, 1.0)
    if x > 1.5:
        t = (x - 1.5) / (HX - 1.5)
        t = t * t * (3 - 2 * t)
        x -= 0.32 * t * ay ** 1.8 * (1.0 - 0.3 * max(0.0, min((z - 0.3) / 0.3, 1.0)))
        if x > 1.95:                                         # chin: the face under the sharp leading edge leans back
            t2 = min((x - 1.95) / (HX - 1.95), 1.0)
            x -= max(0.0, 0.44 - z) * 0.32 * t2 * t2
    elif x < -1.85:
        t = (-1.85 - x) / (HX - 1.85)
        t = t * t * (3 - 2 * t)
        x += 0.10 * t * ay ** 3
    return x


def P(i, h):
    """Surface point at station i (fractional allowed), half index h (fractional allowed), left side."""
    i = min(max(i, 0.0), NX - 1.0)
    i0 = int(min(math.floor(i), NX - 2))
    u = i - i0
    h0 = int(min(max(math.floor(h), 0), NH - 2))
    t = h - h0
    a = SECT[i0, h0] * (1 - t) + SECT[i0, h0 + 1] * t
    b = SECT[i0 + 1, h0] * (1 - t) + SECT[i0 + 1, h0 + 1] * t
    y, z = a * (1 - u) + b * u
    x = XS[i0] * (1 - u) + XS[i0 + 1] * u
    return Vector((plan(x, y, z), y, z))


# ---------------------------------------------------------------- materials
def mat_principled(name, colour, rough=0.4, metal=0.0, coat=0.0, emit=None, estr=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.02
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = estr
    return m


def nodes_for(m):
    nt = m.node_tree
    return nt, nt.nodes, nt.links, nt.nodes["Principled BSDF"]


def math_node(nodes, links, op, a, b=0.0):
    n = nodes.new("ShaderNodeMath")
    n.operation = op
    for slot, v in ((0, a), (1, b)):
        if isinstance(v, (int, float)):
            n.inputs[slot].default_value = v
        else:
            links.new(v, n.inputs[slot])
    return n.outputs[0]


def paint_material():
    """Solid lacquer with a clear coat; panel gaps drawn from the body's own coordinates."""
    m = mat_principled("Paint", srgb(PAINT), 0.14, 0.0, 1.0)
    nt, nodes, links, b = nodes_for(m)
    tc, sp = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeSeparateXYZ")
    links.new(tc.outputs["Object"], sp.inputs[0])
    X, Y, Z = sp.outputs["X"], sp.outputs["Y"], sp.outputs["Z"]
    M = lambda op, a, bb=0.0: math_node(nodes, links, op, a, bb)
    side = M("GREATER_THAN", M("ABSOLUTE", Y), 0.66)
    gaps = None
    for x0, z0, z1, lean in ((0.78, 0.30, 0.76, -0.30), (-0.64, 0.30, 0.84, 0.10)):      # door front and rear edges
        xe = M("ADD", x0, M("MULTIPLY", M("SUBTRACT", Z, z0), lean))
        g = M("MULTIPLY", M("LESS_THAN", M("ABSOLUTE", M("SUBTRACT", X, xe)), 0.0035),
              M("MULTIPLY", M("GREATER_THAN", Z, z0), M("LESS_THAN", Z, z1)))
        gaps = g if gaps is None else M("MAXIMUM", gaps, g)
    door_low = M("MULTIPLY", M("LESS_THAN", M("ABSOLUTE", M("SUBTRACT", Z, 0.30)), 0.0035),
                 M("MULTIPLY", M("LESS_THAN", X, 0.78), M("GREATER_THAN", X, -0.55)))
    gaps = M("MULTIPLY", M("MAXIMUM", gaps, door_low), side)
    bonnet = M("MULTIPLY", M("LESS_THAN", M("ABSOLUTE", M("SUBTRACT", X, 2.0)), 0.003),
               M("MULTIPLY", M("LESS_THAN", M("ABSOLUTE", Y), 0.62), M("GREATER_THAN", Z, 0.5)))
    gaps = M("MAXIMUM", gaps, bonnet)
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    links.new(gaps, mix.inputs[0])
    mix.inputs[6].default_value = (*srgb(PAINT), 1)
    mix.inputs[7].default_value = (0.01, 0.01, 0.01, 1)
    links.new(mix.outputs[2], b.inputs["Base Color"])
    return m


def grille_material(name, scale=55.0):
    """Black honeycomb-like mesh: a fine brick pattern of dark cells and darker webs."""
    m = mat_principled(name, (0.02, 0.02, 0.022), 0.45, 0.2)
    nt, nodes, links, b = nodes_for(m)
    tc, br = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeTexBrick")
    sp_, cb_ = nodes.new("ShaderNodeSeparateXYZ"), nodes.new("ShaderNodeCombineXYZ")
    links.new(tc.outputs["Object"], sp_.inputs[0])
    links.new(sp_.outputs["X"], cb_.inputs["X"])                # side intakes: along the car and up
    links.new(sp_.outputs["Z"], cb_.inputs["Y"])
    links.new(cb_.outputs[0], br.inputs["Vector"])
    br.inputs["Scale"].default_value = scale
    br.inputs["Mortar Size"].default_value = 0.012
    br.inputs["Color1"].default_value = (0.004, 0.004, 0.005, 1)
    br.inputs["Color2"].default_value = (0.006, 0.006, 0.007, 1)
    br.inputs["Mortar"].default_value = (0.05, 0.05, 0.055, 1)
    br.offset = 0.5
    links.new(br.outputs["Color"], b.inputs["Base Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    links.new(br.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def lamp_material(name, glass, light, strength, bars):
    """Smoked lamp glass with lit bars drawn in its UVs: bars = [(v_centre(u) as (a, b), half width, u0, u1)]."""
    m = mat_principled(name, glass, 0.05, 0.3, 1.0)
    nt, nodes, links, b = nodes_for(m)
    tc, sp = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeSeparateXYZ")
    links.new(tc.outputs["UV"], sp.inputs[0])
    U, V = sp.outputs["X"], sp.outputs["Y"]
    M = lambda op, a, bb=0.0: math_node(nodes, links, op, a, bb)
    lit = None
    for (a, k), hw, u0, u1 in bars:
        vc = M("ADD", a, M("MULTIPLY", U, k))
        g = M("MULTIPLY", M("LESS_THAN", M("ABSOLUTE", M("SUBTRACT", V, vc)), hw), M("MULTIPLY", M("GREATER_THAN", U, u0), M("LESS_THAN", U, u1)))
        lit = g if lit is None else M("MAXIMUM", lit, g)
    b.inputs["Emission Color"].default_value = (*light, 1)
    st = M("MULTIPLY", lit, strength)
    links.new(st, b.inputs["Emission Strength"])
    return m


PAINTM = paint_material()
GLASS = mat_principled("Glass", (0.006, 0.007, 0.009), 0.02, 0.0, 1.0)
GLOSSBLK = mat_principled("GlossBlack", (0.012, 0.012, 0.013), 0.18, 0.1, 0.8)
MATTE = mat_principled("MatteBlack", (0.018, 0.018, 0.02), 0.6)
GRILLE = grille_material("Grille")
TYRE = mat_principled("Tyre", (0.025, 0.025, 0.027), 0.82)
RIM = mat_principled("Rim", (0.02, 0.02, 0.022), 0.22, 0.7, 0.6)
DISC = mat_principled("Disc", (0.32, 0.32, 0.33), 0.38, 1.0)
CALIPER = mat_principled("Caliper", srgb("#f2c200"), 0.3, 0.0, 0.7)
CHROME = mat_principled("Chrome", (0.75, 0.75, 0.77), 0.08, 1.0)
HEAD = lamp_material("HeadLamp", (0.02, 0.022, 0.026), (1.0, 0.97, 0.92), 18.0,
                     [((0.62, -0.30), 0.045, 0.06, 0.96), ((0.25, 0.55), 0.04, 0.05, 0.5)])     # the Y: a long bar and a branch
TAIL = lamp_material("TailLamp", (0.10, 0.004, 0.006), (1.0, 0.03, 0.02), 14.0, [((0.5, 0.0), 0.16, 0.02, 0.98)])
MATS = [PAINTM, GLASS, GLOSSBLK, MATTE, GRILLE]
M_PAINT, M_GLASS, M_GLOSS, M_MATTE, M_GRILLE = range(5)


# ---------------------------------------------------------------- body surface
def ring_index(j):
    return j if j < NH else 2 * NH - 2 - j


LOOP = 2 * NH - 2


def build_body():
    verts, faces, fmat = [], [], []
    for i in range(NX):
        for j in range(LOOP):
            h = ring_index(j)
            y, z = SECT[i, h]
            verts.append((plan(XS[i], y, z), y if j < NH else -y, z))
    vid = lambda i, j: i * LOOP + (j % LOOP)
    for i in range(NX - 1):
        xc = (XS[i] + XS[i + 1]) / 2
        cab = (CAB[i] + CAB[i + 1]) / 2
        for j in range(LOOP):
            h = ring_index(j) if j < NH - 1 else ring_index(j + 1)
            hc = min(ring_index(j), ring_index(j + 1)) + 0.5
            zc = (SECT[i, int(hc)][1] + SECT[i + 1, int(hc)][1]) / 2
            m = M_PAINT
            if hc < I_C[1]:
                m = M_MATTE                                       # underside
            elif zc < 0.255 and -1.06 < xc < 0.82 and hc < I_C[3]:
                m = M_MATTE                                       # side skirt between the wheels
            elif I_C[5] <= hc < I_C[6] and cab > 0.5:
                v = (hc - I_C[5]) / (I_C[6] - I_C[5])
                if -0.86 + 0.40 * v < xc < 1.04 - 0.56 * v:
                    m = M_GLOSS                                   # under the side glass patch: black, no paint at its edges
            elif hc >= I_C[6] - 6 and 0.0 < xc < 1.10:
                m = M_GLOSS                                       # under the windscreen
            faces.append((vid(i, j), vid(i + 1, j), vid(i + 1, j + 1), vid(i, j + 1)))
            fmat.append(m)
    me = bpy.data.meshes.new("Body")
    me.from_pydata(verts, [], faces)
    for m in MATS:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", fmat)
    ob = bpy.data.objects.new("Body", me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


body = build_body()

bm = bmesh.new()
bm.from_mesh(body.data)
bm.verts.ensure_lookup_table()
bm.faces.ensure_lookup_table()

# side intakes behind the doors: pressed in, black inside
def intake_depth(x, z):
    if not (-1.06 < x < -0.62 and 0.34 < z < 0.80):
        return 0.0
    top = 0.74 - (-0.62 - x) * 0.55                          # top edge falls toward the rear
    if z > top:
        return 0.0
    edge = min(x + 1.06, -0.62 - x, z - 0.34, top - z)
    return min(edge / 0.05, 1.0) ** 0.7
# the diagonal side crease: below a line rising from the front arch toward the intake the side steps in a little
def crease(x, z):
    if not (-0.66 < x < 0.80):
        return 0.0
    zl = 0.40 + (0.80 - x) * 0.26
    if z > zl:
        return 0.0
    fade = min((x + 0.66) / 0.08, (0.80 - x) / 0.12, 1.0)
    return min((zl - z) / 0.012, 1.0) * fade



# wheel arches: cut, then the cut edge snapped onto a circle
ARCH = [(AXF, RTF + 0.028, RTF + 0.008), (AXR, RTR + 0.03, RTR + 0.008)]
dead = []
for f in bm.faces:
    c = f.calc_center_median()
    if abs(c.y) < 0.45:
        continue
    for ax, r, zc in ARCH:
        if (c.x - ax) ** 2 + (c.z - zc) ** 2 < r * r:
            dead.append(f)
            break
bmesh.ops.delete(bm, geom=dead, context="FACES")
for v in bm.verts:
    if not v.is_boundary or abs(v.co.y) < 0.45:
        continue
    for ax, r, zc in ARCH:
        d = Vector((v.co.x - ax, 0, v.co.z - zc))
        if d.length < r * 1.18:
            d.normalize()
            v.co.x, v.co.z = ax + d.x * r, zc + d.z * r
            break
bm.to_mesh(body.data)
bm.free()

# end caps: nose and tail faces
def front_dark(y, z):
    ay = abs(y)
    top = 0.405 - max(ay - 0.22, 0.0) * 0.12
    sides = (0.2 < z < top) and (ay - (0.405 - z) * 0.5 > 0.15) and ay < 0.70
    centre = z < 0.285 and ay < 0.30
    return sides or centre


def rear_dark(y, z):
    return (0.58 < z < 0.79 and abs(y) < 0.86) or z < 0.47


def cap(i, name, mat, front):
    """End face: concentric rings from the body's last section to a centre, each point bent to the plan shape;
    the dark openings are pressed in a few centimetres with soft edges."""
    ring = [SECT[i, ring_index(j)] * np.array([1 if j < NH else -1, 1]) for j in range(LOOP)]
    cy, cz = 0.0, float(np.mean([p[1] for p in ring]))
    K = 26
    verts, faces = [], []
    sgn = 1 if front else -1
    for k in range(K + 1):
        f = 1 - k / K
        for p in ring:
            y, z = cy + (p[0] - cy) * f, cz + (p[1] - cz) * f
            x = plan(XS[i], y, z)
            dark = 0.0
            for dy, dz in ((0, 0), (0.012, 0), (-0.012, 0), (0, 0.012), (0, -0.012)):
                dark += (front_dark if front else rear_dark)(y + dy, z + dz)
            x -= sgn * (0.0 if front else 0.045) * dark / 5 * min(k / 2.0, 1.0)   # the nose stays flush: its pressed-in walls streaked the mesh

            verts.append((x, y, z))
    for k in range(K):
        for j in range(LOOP):
            a, b = k * LOOP + j, k * LOOP + (j + 1) % LOOP
            q = (a, b, b + LOOP, a + LOOP)
            faces.append(q if front else q[::-1])
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    bm_ = bmesh.new()
    bm_.from_mesh(me)
    bmesh.ops.remove_doubles(bm_, verts=bm_.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm_, faces=bm_.faces)
    bm_.to_mesh(me)
    bm_.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def fascia_material(name, rear):
    """Nose or tail face: body colour, black grille band, lamps, diffuser — from its own y/z."""
    m = mat_principled(name, srgb(PAINT), 0.22, 0.0, 1.0)
    nt, nodes, links, b = nodes_for(m)
    tc, sp = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeSeparateXYZ")
    links.new(tc.outputs["Object"], sp.inputs[0])
    Y, Z = sp.outputs["Y"], sp.outputs["Z"]
    M = lambda op, a, bb=0.0: math_node(nodes, links, op, a, bb)
    ay = M("ABSOLUTE", Y)
    br = nodes.new("ShaderNodeTexBrick")
    cb_ = nodes.new("ShaderNodeCombineXYZ")                     # nose and tail faces: across and up
    links.new(Y, cb_.inputs["X"])
    links.new(Z, cb_.inputs["Y"])
    links.new(cb_.outputs[0], br.inputs["Vector"])
    br.inputs["Scale"].default_value = 36
    br.inputs["Mortar Size"].default_value = 0.035
    br.inputs["Color1"].default_value = (0.004, 0.004, 0.005, 1)
    br.inputs["Color2"].default_value = (0.006, 0.006, 0.007, 1)
    br.inputs["Mortar"].default_value = (0.05, 0.05, 0.055, 1)
    if rear:
        grille = M("MULTIPLY", M("MULTIPLY", M("GREATER_THAN", Z, 0.58), M("LESS_THAN", Z, 0.79)), M("LESS_THAN", ay, 0.86))
        band = M("MULTIPLY", M("MULTIPLY", M("GREATER_THAN", Z, 0.795), M("LESS_THAN", Z, 0.815)), M("LESS_THAN", ay, 0.84))
        ends = M("MULTIPLY", M("GREATER_THAN", ay, 0.62), M("LESS_THAN", ay, 0.84))
        yarm = M("LESS_THAN", M("ABSOLUTE", M("SUBTRACT", M("SUBTRACT", Z, 0.805), M("MULTIPLY", M("SUBTRACT", ay, 0.62), -0.55))), 0.014)
        yarm2 = M("LESS_THAN", M("ABSOLUTE", M("SUBTRACT", M("SUBTRACT", Z, 0.805), M("MULTIPLY", M("SUBTRACT", ay, 0.62), 0.25))), 0.012)
        lamp = M("MAXIMUM", band, M("MULTIPLY", ends, M("MAXIMUM", yarm, yarm2)))
        dark = M("MAXIMUM", M("LESS_THAN", Z, 0.47), grille)
    else:
        top = M("SUBTRACT", 0.405, M("MULTIPLY", M("MAXIMUM", M("SUBTRACT", ay, 0.22), 0.0), 0.12))     # intake tops fall toward the corners
        inner = M("GREATER_THAN", M("SUBTRACT", ay, M("MULTIPLY", M("SUBTRACT", 0.405, Z), 0.5)), 0.15)    # inner edge leans in at the bottom
        sides = M("MULTIPLY", M("MULTIPLY", M("LESS_THAN", Z, top), M("GREATER_THAN", Z, 0.2)), M("MULTIPLY", inner, M("LESS_THAN", ay, 0.70)))
        centre = M("MULTIPLY", M("LESS_THAN", Z, 0.285), M("LESS_THAN", ay, 0.30))
        blade = M("LESS_THAN", M("ABSOLUTE", M("SUBTRACT", M("SUBTRACT", ay, 0.47), M("MULTIPLY", M("SUBTRACT", Z, 0.30), 0.9))), 0.022)
        sides = M("MULTIPLY", sides, M("SUBTRACT", 1.0, M("MULTIPLY", blade, M("GREATER_THAN", ay, 0.3))))
        grille = M("MAXIMUM", sides, centre)
        lamp = M("MULTIPLY", Z, 0.0)
        dark = M("MAXIMUM", grille, M("LESS_THAN", Z, 0.19))
    c1 = nodes.new("ShaderNodeMix")
    c1.data_type = "RGBA"
    links.new(dark, c1.inputs[0])
    c1.inputs[6].default_value = (*srgb(PAINT), 1)
    links.new(br.outputs["Color"], c1.inputs[7])
    c2 = nodes.new("ShaderNodeMix")
    c2.data_type = "RGBA"
    links.new(lamp, c2.inputs[0])
    links.new(c1.outputs[2], c2.inputs[6])
    c2.inputs[7].default_value = (0.25, 0.005, 0.008, 1)
    links.new(c2.outputs[2], b.inputs["Base Color"])
    b.inputs["Emission Color"].default_value = (1.0, 0.03, 0.02, 1)
    bf = nodes.new("ShaderNodeNewGeometry")
    links.new(M("MULTIPLY", M("MULTIPLY", lamp, 12.0), M("SUBTRACT", 1.0, bf.outputs["Backfacing"])), b.inputs["Emission Strength"])
    links.new(M("ADD", 0.22, M("MULTIPLY", dark, 0.25)), b.inputs["Roughness"])
    return m


cap(NX - 1, "Nose", fascia_material("NoseFace", False), True)
cap(0, "Tail", fascia_material("TailFace", True), False)


def iat(x):
    return int(round((x + HX) / LEN * (NX - 1)))


# ---------------------------------------------------------------- parts on the surface
def patch(name, mat, x0, x1, hfun, nx=40, nh=12, lift=0.0015):
    """A patch lying on the body (both sides), params x in [x0, x1], h from hfun(x) -> (h0, h1); UV = (along, across)."""
    obs = []
    for s in (1, -1):
        verts, faces, uvs = [], [], []
        for a in range(nx + 1):
            x = x0 + (x1 - x0) * a / nx
            i = (x + HX) / LEN * (NX - 1)
            h0, h1 = hfun(x)
            for c in range(nh + 1):
                h = h0 + (h1 - h0) * c / nh
                p = P(i, h)
                q = P(i, min(h + 0.5, NH - 1.01))
                r = P(min(i + 0.5, NX - 1), h)
                n = (q - p).cross(r - p)
                n = n.normalized() if n.length > 1e-9 else Vector((0, 0, 1))
                if n.y < 0 and abs(p.y) > 0.3:
                    n = -n
                p = p + n * lift
                verts.append((p.x, p.y * s, p.z))
                uvs.append((a / nx, c / nh))
        for a in range(nx):
            for c in range(nh):
                k = a * (nh + 1) + c
                f = (k, k + nh + 1, k + nh + 2, k + 1)
                faces.append(f if s > 0 else f[::-1])
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        uvl = me.uv_layers.new()
        for poly in me.polygons:
            for li, vi in zip(poly.loop_indices, poly.vertices):
                uvl.data[li].uv = uvs[vi]
        me.materials.append(mat)
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        obs.append(ob)
    return obs


def h_at_z(x, z):
    """Half index on the side (sill .. shoulder) at height z."""
    i = iat(x)
    zs_ = SECT[i, I_C[2]:I_C[4] + 1, 1]
    return I_C[2] + float(np.interp(z, zs_, np.arange(len(zs_))))


def window_v(x):
    return min(0.97, (x + 0.88) / 0.40, (1.04 - x) / 0.56)


dv = I_C[6] - I_C[5]
patch("SideGlassFrame", GLOSSBLK, -0.86, 1.02, lambda x: (I_C[5] - 0.25 * dv, I_C[5] + max(0.06, window_v(x) + 0.05) * dv), 90, 16, 0.0015)
patch("SideGlass", GLASS, -0.84, 1.00, lambda x: (I_C[5] - 0.18 * dv, I_C[5] + max(0.1, window_v(x)) * dv), 90, 16, 0.003)
patch("ScreenFrame", GLOSSBLK, 0.0, 1.10, lambda x: (I_C[6] - 6.0, NH - 1.0), 70, 22, 0.0015)
patch("Windscreen", GLASS, 0.04, 1.06, lambda x: (I_C[6] - 3.0, NH - 1.0), 70, 22, 0.003)
patch("IntakeRim", GLOSSBLK, -1.06, -0.62, lambda x: (h_at_z(x, 0.34), h_at_z(x, 0.745 - (-0.62 - x) * 0.55)), 36, 16, 0.0015)
patch("Intake", GRILLE, -1.04, -0.64, lambda x: (h_at_z(x, 0.36), h_at_z(x, 0.72 - (-0.64 - x) * 0.55)), 36, 16, 0.003)

# head lamps: slim slanted lamps where the fender meets the bonnet, widening to the nose
patch("HeadLamp", HEAD, 1.58, 2.16, lambda x: (I_C[4] + 0.3, I_C[4] + 4.5 + (x - 1.58) / 0.58 * 10.0), 60, 18, 0.002)


def box(name, mat, centre, size, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=centre, rotation=rot)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    ob.data.materials.append(mat)
    return ob


# louvred engine cover: a black hexagon-shaped panel with transverse fins
cover_v, cover_f = [], []
pts = []
for x, hw in ((-0.86, 0.36), (-1.0, 0.43), (-1.72, 0.43), (-1.88, 0.30)):
    z = ZT[iat(x)] - 0.018 + 0.006
    pts.append((x, hw, z))
outline = [(x, y, z) for x, y, z in pts] + [(x, -y, z) for x, y, z in reversed(pts)]
me = bpy.data.meshes.new("EngineCover")
me.from_pydata(outline, [], [list(range(len(outline)))])
me.materials.append(GLOSSBLK)
bpy.context.scene.collection.objects.link(bpy.data.objects.new("EngineCover", me))
for k in range(7):
    x = -1.0 - k * 0.11
    hw = 0.40 - (0.12 if k == 6 else 0.0)
    z = ZT[iat(x)] - 0.01
    box(f"Fin{k}", GLOSSBLK, (x, 0, z + 0.002), (0.012, hw * 2, 0.016), (0, math.radians(-30), 0))

# exhausts: two pairs low in the diffuser
for y in (-0.42, -0.30, 0.30, 0.42):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.047, depth=0.12, location=(-HX - 0.01, y, 0.40), rotation=(0, math.radians(90), 0))
    ob = bpy.context.active_object
    ob.data.materials.append(CHROME)
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.039, depth=0.122, location=(-HX - 0.012, y, 0.40), rotation=(0, math.radians(90), 0))
    ob = bpy.context.active_object
    ob.data.materials.append(MATTE)

# tail lamps wrapping round the rear corners, front splitter, underbody
sp_out = []
for k in range(17):
    y = -0.80 + 1.60 * k / 16
    sp_out.append((plan(HX, y, 0.14) + 0.012, y))
sp_in = [(x - 0.30, y * 0.96) for x, y in sp_out]
spv = [(x, y, 0.125) for x, y in sp_out] + [(x, y, 0.125) for x, y in reversed(sp_in)]
spv += [(x, y, 0.145) for x, y, _ in spv]
n_ = len(spv) // 2
spf = [list(range(n_)), list(range(2 * n_ - 1, n_ - 1, -1))] + [(k, (k + 1) % n_, (k + 1) % n_ + n_, k + n_) for k in range(n_)]
me = bpy.data.meshes.new("Splitter")
me.from_pydata(spv, [], spf)
me.materials.append(MATTE)
bpy.context.scene.collection.objects.link(bpy.data.objects.new("Splitter", me))
box("Underbody", MATTE, (-0.1, 0, 0.13), (LEN - 0.75, 1.36, 0.02))

# mirrors on the doors
for s in (1, -1):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0.72, s * (WS[iat(0.72)] + 0.16), ZS[iat(0.72)] + 0.085))
    ob = bpy.context.active_object
    ob.name = f"Mirror{s}"
    ob.scale = (0.10, 0.20, 0.075)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for v in ob.data.vertices:                                # wedge: the front face leans back, the outer end tapers
        if v.co.x > 0:
            v.co.z *= 0.75
            v.co.x -= 0.02 if v.co.z > 0 else 0.0
        if v.co.y * s > 0:
            v.co.z *= 0.8
    ob.rotation_euler = (0, math.radians(-4), math.radians(-10 * s))
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    bev = ob.modifiers.new("Round", "BEVEL")
    bev.width, bev.segments = 0.022, 4
    sub = ob.modifiers.new("Smooth", "SUBSURF")
    sub.levels = sub.render_levels = 2
    bpy.ops.object.shade_smooth()
    ob.data.materials.append(PAINTM)
    box(f"MirrorArm{s}", PAINTM, (0.75, s * (WS[iat(0.72)] + 0.06), ZS[iat(0.72)] + 0.045), (0.05, 0.14, 0.022), (math.radians(20 * s), 0, 0))
    box(f"MirrorGlass{s}", GLOSSBLK, (0.673, s * (WS[iat(0.72)] + 0.17), ZS[iat(0.72)] + 0.083), (0.006, 0.15, 0.05))


# ---------------------------------------------------------------- wheels
def revolve(name, profile, segs, centre, side, mat):
    """Surface of revolution about the axle (y axis) through `profile` = [(radius, y offset outward)]."""
    verts, faces = [], []
    n = len(profile)
    for k in range(segs):
        a = 2 * math.pi * k / segs
        ca, sa = math.cos(a), math.sin(a)
        for r, dy in profile:
            verts.append((centre[0] + r * ca, centre[1] + side * dy, centre[2] + r * sa))
    for k in range(segs):
        k2 = (k + 1) % segs
        for p in range(n - 1):
            f = (k * n + p, k2 * n + p, k2 * n + p + 1, k * n + p + 1)
            faces.append(f if side > 0 else f[::-1])
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(mat)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def wheel(tag, x, y_out, R, tw, side):
    rim = 0.254
    c = (x, side * (y_out - tw / 2), R)
    hw = tw / 2
    tyre = [(rim - 0.005, -hw + 0.015), (rim + 0.01, -hw), (R - 0.03, -hw - 0.004), (R - 0.008, -hw + 0.012), (R, -hw + 0.04),
            (R, hw - 0.04), (R - 0.008, hw - 0.012), (R - 0.03, hw + 0.004), (rim + 0.01, hw), (rim - 0.005, hw - 0.015)]
    revolve(f"Tyre{tag}", tyre, 72, c, side, TYRE)
    revolve(f"RimLip{tag}", [(rim + 0.004, hw - 0.022), (rim - 0.008, hw - 0.006), (rim - 0.02, hw - 0.012), (rim - 0.022, hw - 0.05)], 72, c, side, RIM)
    revolve(f"RimBarrel{tag}", [(rim - 0.022, hw - 0.05), (rim - 0.024, -hw + 0.03)], 48, c, side, RIM)
    revolve(f"Disc{tag}", [(0.08, 0.0), (0.185, 0.0), (0.185, 0.03), (0.08, 0.03)], 48, (c[0], c[1] - side * 0.03, c[2]), side, DISC)
    revolve(f"Hub{tag}", [(0.0, hw - 0.04), (0.045, hw - 0.04), (0.05, hw - 0.055), (0.07, hw - 0.075)], 32, c, side, RIM)
    # caliper: a block hugging the disc at the rear top
    ang = math.radians(35 if x > 0 else 145)
    box(f"Caliper{tag}", CALIPER, (x + math.cos(ang) * 0.15, side * (y_out - tw / 2 + 0.005), R + math.sin(ang) * 0.15), (0.085, 0.05, 0.045), (0, -ang + math.pi / 2, 0))
    # twin spokes (five pairs), dished toward the hub
    for k in range(10):
        a = 2 * math.pi * (k // 2) / 5 + (0.15 if k % 2 else -0.15)
        verts, faces = [], []
        for t, rr, dy in ((0, 0.06, hw - 0.06), (1, rim - 0.022, hw - 0.022)):
            for e in (-1, 1):
                aa = a + e * (0.085 if t == 0 else 0.045)
                for d2 in (0.0, -0.022):
                    verts.append((x + rr * math.cos(aa), side * (y_out - tw / 2 + dy + d2), R + rr * math.sin(aa)))
        q = [(0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3), (0, 2, 3, 1), (4, 5, 7, 6)]
        me = bpy.data.meshes.new(f"Spoke{tag}{k}")
        me.from_pydata(verts, [], q)
        me.materials.append(RIM)
        ob = bpy.data.objects.new(f"Spoke{tag}{k}", me)
        bpy.context.scene.collection.objects.link(ob)
        bm2 = bmesh.new()
        bm2.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces)
        bm2.to_mesh(me)
        bm2.free()


for s in (1, -1):
    wheel(f"F{s}", AXF, W[iat(AXF)] - 0.012, RTF, 0.245, s)
    wheel(f"R{s}", AXR, W[iat(AXR)] - 0.012, RTR, 0.305, s)

# arch liners: dark bands inside the cut arches
for ax, r, zc in ARCH:
    for s in (1, -1):
        prof_ = [(r + 0.002, W[iat(ax)] - 0.32), (r + 0.002, W[iat(ax)] + 0.005)]
        ob = revolve(f"Liner{ax}{s}", prof_, 64, (ax, 0, zc), s, MATTE)
        bm2 = bmesh.new()                                 # only the upper part of the circle
        bm2.from_mesh(ob.data)
        bmesh.ops.delete(bm2, geom=[f for f in bm2.faces if f.calc_center_median().z < zc - 0.06], context="FACES")
        bm2.to_mesh(ob.data)
        bm2.free()
        yw = s * (W[iat(ax)] - 0.32)
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=r + 0.01, depth=0.01, location=(ax, yw, zc), rotation=(math.radians(90), 0, 0))
        bpy.context.active_object.data.materials.append(MATTE)

# body shading: smooth, with the shoulder crease and cut edges kept sharp
body.data.polygons.foreach_set("use_smooth", [True] * len(body.data.polygons))
try:
    body.data.set_sharp_from_angle(angle=math.radians(24))
except Exception:
    pass

# ---------------------------------------------------------------- ground, light, cameras
mesh = bpy.data.meshes.new("Ground")
mesh.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)])
ground = bpy.data.objects.new("Ground", mesh)
bpy.context.scene.collection.objects.link(ground)
try:
    mesh.materials.append(photo("Asphalt", "asphalt_02", size=3.0, tint=(0.16, 0.16, 0.17), rough=0.8, dirt=0.0))
except Exception as e:
    print("ground photo failed:", e)
    mesh.materials.append(mat_principled("Asphalt", (0.05, 0.05, 0.055), 0.85))

elev = sky("kloofendal_48d_partly_cloudy_puresky", sun_azimuth=150.0, strength=1.0, exposure=-0.7)
print("sun elevation", round(elev, 1))

W_, H_ = (800, 450) if HALFRES else (1600, 900)
cams = {
    "hero": ((5.3, 3.5, 1.05), (0.1, 0.0, 0.52), 45),
    "photo": ((4.6, 2.6, 1.55), (0.2, -0.1, 0.5), 40),     # about where a typical front three-quarter photo is taken
    "side": ((0.0, 7.6, 0.75), (0.0, 0.0, 0.55), 50),
    "rear": ((-5.2, 3.7, 1.25), (-0.2, 0.0, 0.55), 45),
    "front": ((7.2, 0.0, 0.85), (0.0, 0.0, 0.5), 50),
    "top": ((0.0, 0.01, 9.0), (0.0, 0.0, 0.0), 40),
}
for name in VIEWS:
    at, target, lens = cams[name]
    look(name, at, target, lens)
    render(os.path.join(OUT, name + ".png"), W_, H_, SAMPLES, "CYCLES")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "huracan.blend"))
ground.hide_render = True
try:
    bpy.data.objects.remove(ground, do_unlink=True)
    export(os.path.join(OUT, "huracan.glb"))
except Exception as e:
    print("export failed:", e)
print("HURACAN_DONE", OUT, sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"), "faces")
