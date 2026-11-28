"""Original anime-style girl, built by rules (no hand placement), toon shaded with ink outlines (Eevee).

    blender -b --factory-startup -P anime.py -- --out DIR [--hair pink|black|blonde|blue|silver] [--eyes blue|green|red|amber|violet]
                                                 [--outfit sailor|hoodie] [--seed N] [--res 1080]

Writes DIR/anime_front.png (3/4 portrait), DIR/anime_full.png (full body) and DIR/anime.blend.
Body: metaballs (smooth joins), head: a sphere shaped to an anime chin, eyes: layered discs (white, iris
gradient, pupil, two highlights, lash line), hair: tapered curve strands (bangs, sides, back volume, ahoge),
outfit: sailor uniform or hoodie, pleated skirt. Shading: diffuse -> Shader to RGB -> constant ramp (2 tones +
rim), outlines by inverted hull.
"""
import math
import os
import random
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default

OUT = arg("--out", os.path.join(os.getcwd(), "anime"))
HAIR = arg("--hair", "pink")
EYES = arg("--eyes", "violet")
OUTFIT = arg("--outfit", "sailor")
SEED = int(arg("--seed", "3"))
RES = int(arg("--res", "1080"))
rng = random.Random(SEED)
os.makedirs(OUT, exist_ok=True)

HAIR_COL = {"pink": ((1.0, 0.55, 0.72), (0.62, 0.22, 0.42)), "black": ((0.12, 0.12, 0.18), (0.03, 0.03, 0.06)),
            "blonde": ((1.0, 0.86, 0.48), (0.78, 0.52, 0.22)), "blue": ((0.45, 0.65, 1.0), (0.16, 0.25, 0.6)),
            "silver": ((0.88, 0.9, 0.98), (0.5, 0.52, 0.66))}[HAIR]
EYE_COL = {"blue": ((0.35, 0.65, 1.0), (0.05, 0.15, 0.5)), "green": ((0.45, 0.9, 0.55), (0.05, 0.35, 0.15)),
           "red": ((1.0, 0.35, 0.35), (0.45, 0.02, 0.05)), "amber": ((1.0, 0.75, 0.25), (0.55, 0.25, 0.02)),
           "violet": ((0.75, 0.5, 1.0), (0.25, 0.08, 0.55))}[EYES]
SKIN = ((1.0, 0.86, 0.78), (0.93, 0.62, 0.55))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


# ---------------- materials ----------------
def toon(name, lit, shade, rim=None, emit=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if emit:
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*lit, 1)
        nt.links.new(e.outputs[0], out.inputs[0])
        return m
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*shade, 1)
    ramp.color_ramp.elements[1].position = 0.5
    ramp.color_ramp.elements[1].color = (*lit, 1)
    if rim:
        el = ramp.color_ramp.elements.new(0.9)
        el.color = (*rim, 1)
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(diff.outputs[0], s2r.inputs[0])
    nt.links.new(s2r.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], em.inputs[0])
    nt.links.new(em.outputs[0], out.inputs[0])
    return m


def ink():
    m = bpy.data.materials.new("Ink")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = (0.08, 0.04, 0.07, 1)
    nt.links.new(e.outputs[0], out.inputs[0])
    m.use_backface_culling = True
    return m


INK = ink()
M_SKIN = toon("Skin", SKIN[0], SKIN[1], rim=(1.0, 0.93, 0.88))
M_HAIR = toon("Hair", HAIR_COL[0], HAIR_COL[1], rim=tuple(min(1, c * 1.15 + 0.1) for c in HAIR_COL[0]))
M_WHITE = toon("EyeWhite", (1, 1, 1), (0.82, 0.84, 0.95), emit=False)
M_IRIS_TOP = toon("IrisDark", EYE_COL[1], EYE_COL[1], emit=True)
M_IRIS = toon("Iris", EYE_COL[0], EYE_COL[1], emit=True)
M_PUPIL = toon("Pupil", (0.05, 0.02, 0.08), (0.05, 0.02, 0.08), emit=True)
M_SHINE = toon("Shine", (1, 1, 1), (1, 1, 1), emit=True)
M_LINE = toon("Line", (0.12, 0.06, 0.1), (0.12, 0.06, 0.1), emit=True)
M_BLUSH = toon("Blush", (1.0, 0.6, 0.62), (1.0, 0.6, 0.62), emit=True)
M_MOUTH = toon("Mouth", (0.75, 0.3, 0.35), (0.75, 0.3, 0.35), emit=True)
if OUTFIT == "sailor":
    M_TOP = toon("Shirt", (0.97, 0.97, 1.0), (0.72, 0.74, 0.88), rim=(1, 1, 1))
    M_ACC = toon("Collar", (0.16, 0.22, 0.48), (0.07, 0.1, 0.27))
    M_SKIRT = toon("Skirt", (0.16, 0.22, 0.48), (0.07, 0.1, 0.27))
    M_TIE = toon("Ribbon", (0.9, 0.18, 0.25), (0.55, 0.06, 0.12))
else:
    M_TOP = toon("Hoodie", (0.95, 0.62, 0.78), (0.65, 0.36, 0.52))
    M_ACC = toon("Strings", (1, 1, 1), (0.8, 0.8, 0.9))
    M_SKIRT = toon("Skirt", (0.18, 0.18, 0.24), (0.07, 0.07, 0.1))
    M_TIE = M_ACC
M_SOCK = toon("Socks", (0.12, 0.12, 0.16), (0.04, 0.04, 0.06))
M_SHOE = toon("Shoes", (0.32, 0.18, 0.12), (0.14, 0.07, 0.05))


def outline(obj, width=0.012):
    """Inverted hull: a slightly bigger copy, normals flipped, ink colour, back faces culled -> outline."""
    obj.data.materials.append(INK)
    mod = obj.modifiers.new("Outline", "SOLIDIFY")
    mod.thickness = -width
    mod.use_flip_normals = True
    mod.material_offset = len(obj.data.materials) - 1
    mod.use_rim = False


def shade_smooth(obj):
    for p in getattr(obj.data, "polygons", []):
        p.use_smooth = True


def link(obj):
    bpy.context.collection.objects.link(obj)
    return obj


def to_mesh(obj, name):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    new = link(bpy.data.objects.new(name, me))
    bpy.data.objects.remove(obj)
    return new


# ---------------- body (metaballs, metres; she is 1.55 m) ----------------
def metabody(name, parts, resolution=0.012, material=M_SKIN, ol=0.008):
    mb = bpy.data.metaballs.new(name)
    mb.resolution = resolution
    mb.render_resolution = resolution
    for kind, co, size, rot in parts:
        el = mb.elements.new()
        el.type = kind
        el.co = co
        el.radius = size[0]
        if kind in ("ELLIPSOID", "CAPSULE"):
            el.size_x, el.size_y, el.size_z = size[1:]
        el.rotation = rot
        el.stiffness = 2.2
    obj = link(bpy.data.objects.new(name, mb))
    obj = to_mesh(obj, name)
    obj.data.materials.append(material)
    shade_smooth(obj)
    sub = obj.modifiers.new("Smooth", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    outline(obj, ol)
    return obj


def quat(axis, deg):
    from mathutils import Quaternion
    return Quaternion(axis, math.radians(deg))


Q0 = quat((1, 0, 0), 0)
# legs (thigh -> shin, slight contrapposto), arms (one on the hip, one waving)
legs = []
for side, lean in ((-1, 2), (1, -4)):
    x = 0.075 * side
    legs += [("CAPSULE", (x, 0, 0.62), (0.07, 0.17, 0.01, 0.01), quat((0, 1, 0), 90 + lean)),
             ("CAPSULE", (x + 0.01 * side, 0, 0.27), (0.052, 0.17, 0.01, 0.01), quat((0, 1, 0), 90 + lean * 0.5)),
             ("ELLIPSOID", (x, 0, 0.78), (0.11, 1.0, 0.9, 1.0), Q0)]
body = metabody("Legs", legs, material=M_SKIN)
arms = []
for side in (-1, 1):
    sx = 0.19 * side
    arms += [("CAPSULE", (sx + 0.03 * side, 0.0, 1.11), (0.042, 0.11, 0.01, 0.01), quat((0, 1, 0), 90 - 18 * side)),
             ("CAPSULE", (sx + 0.075 * side, -0.02, 0.9), (0.036, 0.1, 0.01, 0.01), quat((0, 1, 0), 90 - 8 * side))]
arms_obj = metabody("Arms", arms, material=M_SKIN)
neck = metabody("Neck", [("CAPSULE", (0, 0.008, 1.235), (0.036, 0.035, 0.01, 0.01), quat((0, 1, 0), 90))], material=M_SKIN)
hand_parts = []                                       # palm, four fingers, thumb (palms face the legs)
for s in (-1, 1):
    hx = 0.29 * s
    hand_parts.append(("ELLIPSOID", (hx, -0.018, 0.8), (0.03, 0.55, 0.95, 1.05), Q0))
    for k in range(4):
        hand_parts.append(("CAPSULE", (hx - 0.002 * s, -0.036 + k * 0.0125, 0.762 + abs(k - 1.5) * 0.004), (0.0075, 0.016, 0.01, 0.01), quat((0, 1, 0), 90)))
    hand_parts.append(("CAPSULE", (hx - 0.012 * s, -0.045, 0.79), (0.008, 0.014, 0.01, 0.01), quat((1, 0, 0), 35) @ quat((0, 1, 0), 90)))
hands = metabody("Hands", hand_parts, resolution=0.005, material=M_SKIN, ol=0.004)

# torso as clothing: chest, waist, hips
torso = metabody("Torso", [
    ("ELLIPSOID", (0, 0, 1.12), (0.16, 1.0, 0.72, 0.9), Q0),
    ("ELLIPSOID", (0, -0.01, 1.04), (0.12, 0.95, 0.7, 1.0), Q0),     # chest
    ("ELLIPSOID", (0, 0, 0.93), (0.12, 0.92, 0.62, 1.0), Q0),        # waist
    ("ELLIPSOID", (0, 0, 0.84), (0.15, 1.0, 0.72, 0.8), Q0),         # hips
], material=M_TOP, ol=0.009)
sleeves = metabody("Sleeves", [("CAPSULE", (0.19 * s + 0.03 * s, 0.0, 1.11), (0.05, 0.1, 0.01, 0.01), quat((0, 1, 0), 90 - 18 * s)) for s in (-1, 1)],
                   material=M_TOP, ol=0.008)


# ---------------- skirt: pleated cone ----------------
def skirt():
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=0.235, radius2=0.15, depth=0.22, location=(0, 0, 0.76))
    s = bpy.context.active_object
    s.name = "Skirt"
    for v in s.data.vertices:                        # pleats: push every other column out at the hem
        ang = math.atan2(v.co.y, v.co.x)
        k = (0.12 - v.co.z) / 0.24                     # 0 at waist, 1 at hem
        r = 1 + 0.09 * (0.3 + k) * (1 if (round(ang / (2 * math.pi) * 48) % 2) else -0.25)
        v.co.x *= r
        v.co.y *= r
    s.data.materials.append(M_SKIRT)
    outline(s, 0.008)
    return s


skirt()

# socks and shoes
metabody("Socks", [("CAPSULE", (0.075 * s + 0.01 * s, 0, 0.2), (0.056, 0.12, 0.01, 0.01), quat((0, 1, 0), 90)) for s in (-1, 1)], material=M_SOCK)
metabody("Shoes", [("ELLIPSOID", (0.085 * s, -0.035, 0.04), (0.06, 0.85, 1.6, 0.6), Q0) for s in (-1, 1)], material=M_SHOE)

# outfit details
if OUTFIT == "sailor":
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=0.165, radius2=0.055, depth=0.07, location=(0, 0.012, 1.175))
    col = bpy.context.active_object
    col.name = "Collar"
    col.scale = (1.0, 0.82, 1)
    for v in col.data.vertices:                         # V opening at the front, longer flap at the back
        a = math.atan2(v.co.x, -v.co.y)
        if abs(a) < 0.55 and v.co.z < 0:
            v.co.z += 0.05 * (1 - abs(a) / 0.55)
        if v.co.y > 0.05 and v.co.z < 0:
            v.co.z -= 0.03
    sol = col.modifiers.new("Thick", "SOLIDIFY")
    sol.thickness = 0.006
    col.data.materials.append(M_ACC)
    outline(col, 0.006)
    for s in (-1, 1):                                  # ribbon bow
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.045, location=(0.045 * s, -0.118, 1.105))
        b = bpy.context.active_object
        b.scale = (1.2, 0.35, 0.7)
        b.rotation_euler = (0, math.radians(20 * s), 0)
        b.data.materials.append(M_TIE)
        shade_smooth(b)
        outline(b, 0.005)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.022, location=(0, -0.127, 1.105))
    k = bpy.context.active_object
    k.data.materials.append(M_TIE)
    outline(k, 0.004)

# ---------------- head ----------------
HEAD_Z = 1.355
bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=0.115, location=(0, 0, HEAD_Z))
head = bpy.context.active_object
head.name = "Head"
for v in head.data.vertices:                         # anime chin: lower face narrows to a soft point, cheeks full
    z = v.co.z / 0.115
    if z < 0:
        t = -z
        v.co.x *= 1 - 0.38 * t ** 1.6
        v.co.y *= 1 - 0.18 * t ** 1.4
        v.co.z *= 1 + 0.18 * t
        if v.co.y < 0:
            v.co.y *= 1 + 0.06 * t
    v.co.y *= 0.95
shade_smooth(head)

# ---------------- face: painted, like an anime model's face texture, projected from the front ----------------
# Anime 3D faces (VRoid, game models) are a drawing on a head, not 3D eyeballs. The drawing is made here with
# distance fields in numpy: almond eyes with a thick winged upper lash, a tall iris that darkens to the top,
# pupil, two highlights, lid crease, small lower lash, thin brows, a small smile, hatched blush.
import numpy as np

FACE_R = 0.13                                        # the texture spans x and z in [-FACE_R, FACE_R] round the head centre
TEX = 1024
_S = TEX * 0.5 / FACE_R                              # pixels per metre
yy, xx = (a.astype(np.float32) + 0.5 for a in np.mgrid[0:TEX, 0:TEX])   # yy counts rows from the bottom, like Blender images
canvas = np.ones((TEX, TEX, 4), np.float32)
canvas[..., :3] = SKIN[0]


def P(x, z):
    return (x * _S + TEX * 0.5, z * _S + TEX * 0.5)


def paint(mask, color, alpha=1.0):
    a = np.clip(mask, 0, 1)[..., None] * alpha
    col = np.asarray(color, np.float32)
    col = col[..., :3] if col.ndim == 3 else col[:3]
    canvas[..., :3] = canvas[..., :3] * (1 - a) + col * a


def ellipse(cx, cz, rx, rz, rot=0.0):
    ox, oz = P(cx, cz)
    X, Z = xx - ox, yy - oz
    c, s_ = math.cos(rot), math.sin(rot)
    u = (X * c + Z * s_) / (rx * _S)
    w = (-X * s_ + Z * c) / (rz * _S)
    d = np.sqrt(u * u + w * w)
    return np.clip((1 - d) * min(rx, rz) * _S / 1.2, 0, 1)


def curve(p0, p1, p2, w0, w1=None, n=18):
    """Quadratic bezier stroke, width tapering w0 -> w1 (metres)."""
    w1 = w0 if w1 is None else w1
    pts = [P((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / n for i in range(n + 1))]
    m = np.zeros((TEX, TEX), np.float32)
    for i in range(n):
        (ax, az), (bx, bz) = pts[i], pts[i + 1]
        wa, wb = (w0 + (w1 - w0) * i / n) * _S, (w0 + (w1 - w0) * (i + 1) / n) * _S
        dx, dz = bx - ax, bz - az
        L2 = dx * dx + dz * dz or 1.0
        t = np.clip(((xx - ax) * dx + (yy - az) * dz) / L2, 0, 1)
        dist = np.sqrt((xx - ax - t * dx) ** 2 + (yy - az - t * dz) ** 2)
        m = np.maximum(m, np.clip((wa + (wb - wa) * t) * 0.5 - dist + 0.6, 0, 1))
    return m


LINE = (0.16, 0.08, 0.12)
BROW = tuple(c * 0.55 for c in HAIR_COL[1])
for s in (-1, 1):
    cx, cz = 0.044 * s, -0.012
    white = ellipse(cx, cz - 0.001, 0.027, 0.02, rot=0.1 * s)
    paint(white, (1.0, 1.0, 1.0))
    paint(ellipse(cx, cz + 0.012, 0.027, 0.008) * white, (0.82, 0.84, 0.95))       # lid shadow on the white
    iris = ellipse(cx - 0.0015 * s, cz - 0.002, 0.0165, 0.0215) * np.clip(white * 1.6, 0, 1)
    ox, oz = P(cx, cz - 0.002)
    t = np.clip((yy - (oz - 0.0215 * _S)) / (0.043 * _S), 0, 1)[..., None]          # 0 at the bottom of the iris, 1 at the top
    light, dark = np.array(EYE_COL[0], np.float32), np.array(EYE_COL[1], np.float32)
    lighter = np.minimum(1.0, light * 1.25 + 0.15)
    grad = np.where(t < 0.35, lighter + (light - lighter) * (t / 0.35), light + (dark - light) * ((t - 0.35) / 0.65) ** 0.9)
    paint(iris, grad)
    ring = np.clip(ellipse(cx - 0.0015 * s, cz - 0.002, 0.0175, 0.0225) - ellipse(cx - 0.0015 * s, cz - 0.002, 0.0158, 0.0207), 0, 1)
    paint(ring * np.clip(white * 1.6, 0, 1), dark * 0.7)
    paint(ellipse(cx - 0.0015 * s, cz - 0.001, 0.0058, 0.0105), (0.07, 0.03, 0.1))      # pupil
    paint(ellipse(cx - 0.007 * s, cz + 0.007, 0.0055, 0.0068, rot=0.3), (1, 1, 1))     # big highlight
    paint(ellipse(cx + 0.006 * s, cz - 0.012, 0.0024, 0.0024), (1, 1, 1), 0.9)         # small highlight
    # upper lash: thick arc from the inner corner, peak above the iris, winged flick at the outer end
    paint(curve((cx - 0.027 * s, cz + 0.002), (cx - 0.004 * s, cz + 0.029), (cx + 0.029 * s, cz + 0.011), 0.0034, 0.0062), LINE)
    paint(curve((cx + 0.027 * s, cz + 0.012), (cx + 0.034 * s, cz + 0.011), (cx + 0.037 * s, cz + 0.004), 0.0042, 0.0008), LINE)
    paint(curve((cx - 0.016 * s, cz + 0.027), (cx + 0.001 * s, cz + 0.038), (cx + 0.022 * s, cz + 0.029), 0.0012, 0.0007), LINE, 0.7)   # lid crease
    paint(curve((cx + 0.006 * s, cz - 0.021), (cx + 0.019 * s, cz - 0.023), (cx + 0.026 * s, cz - 0.012), 0.0016, 0.0005), LINE, 0.8)   # lower lash
    paint(curve((cx - 0.02 * s, cz + 0.05), (cx + 0.004 * s, cz + 0.06), (cx + 0.03 * s, cz + 0.049), 0.0028, 0.0009), BROW)
    paint(ellipse(0.062 * s, -0.047, 0.017, 0.008), (1.0, 0.62, 0.64), 0.45)              # blush
    for k in range(3):
        bx = 0.054 * s + 0.007 * k * s
        paint(curve((bx, -0.043), (bx + 0.0015 * s, -0.047), (bx + 0.003 * s, -0.051), 0.0011, 0.0006), (0.95, 0.45, 0.5), 0.6)
paint(curve((0.0025, -0.037), (0.001, -0.041), (0.0, -0.043), 0.0012, 0.0006), (0.85, 0.6, 0.55), 0.7)    # nose hint
paint(ellipse(0.0, -0.0695, 0.0042, 0.0028), (0.85, 0.38, 0.42))                                          # open mouth
paint(curve((-0.011, -0.065), (0.0, -0.0725), (0.011, -0.065), 0.0017, 0.0017), (0.45, 0.16, 0.2))         # smile line

img = bpy.data.images.new("FaceTex", TEX, TEX)
img.pixels.foreach_set(canvas.ravel())
img.filepath_raw = os.path.join(OUT, "face_texture.png")
img.file_format = "PNG"
img.save()
img.pack()

uv = head.data.uv_layers.new(name="Face")
for loop in head.data.loops:                         # front projection: x, z straight onto the drawing
    co = head.data.vertices[loop.vertex_index].co
    uv.data[loop.index].uv = (co.x / FACE_R * 0.5 + 0.5, co.z / FACE_R * 0.5 + 0.5)
uv.active = uv.active_render = True                  # the sphere comes with its own lat-long map; use this one

M_FACE = bpy.data.materials.new("Face")
M_FACE.use_nodes = True
nt = M_FACE.node_tree
nt.nodes.clear()
out = nt.nodes.new("ShaderNodeOutputMaterial")
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = img
tex.interpolation = "Cubic"
diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
s2r = nt.nodes.new("ShaderNodeShaderToRGB")
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.interpolation = "CONSTANT"
ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
ramp.color_ramp.elements[1].position = 0.38
ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
shade = nt.nodes.new("ShaderNodeMix")
shade.data_type = "RGBA"
shade.blend_type = "MULTIPLY"
shade.inputs[0].default_value = 1.0
shade.inputs[7].default_value = (0.97, 0.8, 0.8, 1)
mix = nt.nodes.new("ShaderNodeMix")
mix.data_type = "RGBA"
em = nt.nodes.new("ShaderNodeEmission")
nt.links.new(tex.outputs[0], shade.inputs[6])
nt.links.new(diff.outputs[0], s2r.inputs[0])
nt.links.new(s2r.outputs[0], ramp.inputs[0])
nt.links.new(ramp.outputs[0], mix.inputs[0])
nt.links.new(shade.outputs[2], mix.inputs[6])
nt.links.new(tex.outputs[0], mix.inputs[7])
nt.links.new(mix.outputs[2], em.inputs[0])
nt.links.new(em.outputs[0], out.inputs[0])
head.data.materials.append(M_FACE)
outline(head, 0.006)


def stroke(name, pts, width, mat, taper=True):
    """A tapered stroke along points (bezier curve with a round bevel, radius shrinking to a point)."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = width
    cu.bevel_resolution = 4
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    if taper:
        for i, bp in enumerate(sp.bezier_points):
            bp.radius = max(0.04, 1 - i / (len(pts) - 1)) ** 0.7
    o = link(bpy.data.objects.new(name, cu))
    o.data.materials.append(mat)
    return o


# ---------------- hair: thick tapered locks that overlap into one mass ----------------
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=0.13, location=(0, 0.012, HEAD_Z + 0.014))
cap = bpy.context.active_object
cap.name = "HairCap"
for v in cap.data.vertices:                           # cover the skull, open the face
    if v.co.y < -0.02 and v.co.z < 0.07:
        v.co.y += 0.032
    if v.co.z < -0.05:
        v.co.z = -0.05 + (v.co.z + 0.05) * 0.4
shade_smooth(cap)
cap.data.materials.append(M_HAIR)
outline(cap, 0.006)


def strand(name, root, direction, length, width, curl=0.0, sway=0.0, droop=0.35):
    pts = []
    p = Vector(root)
    d = Vector(direction).normalized()
    for i in range(6):
        pts.append(tuple(p))
        p = p + d * (length / 5)
        d = (d + Vector((sway, curl * 0.5, -droop))).normalized()
    return stroke(name, pts, width, M_HAIR)


n = 0
for i in range(7):                                    # bangs: fewer, thicker, pointed, parted so the eyes show
    x = -0.078 + i * 0.026 + rng.uniform(-0.003, 0.003)
    part = 0.6 if abs(x) < 0.02 else 1.0               # shorter at the centre, longer over the temples
    strand(f"Bang{n}", (x * 0.6, -0.06, HEAD_Z + 0.128), (x * 1.4, -0.85, -0.5), (0.105 + abs(x) * 0.5) * part + rng.uniform(0, 0.012), 0.022,
           curl=-0.25, sway=x * 1.8)
    n += 1
for s in (-1, 1):                                    # side locks framing the face, down past the chin
    for k in range(3):
        strand(f"Side{n}", (0.095 * s, -0.05 + k * 0.028, HEAD_Z + 0.055), (0.18 * s, -0.12, -1), 0.24 + k * 0.05, 0.024, curl=0.08, sway=0.03 * s)
        n += 1
for k in range(18):                                   # back hair to the waist
    a = math.pi * (0.1 + 0.8 * k / 17)
    root = (0.112 * math.cos(a), 0.05 + 0.07 * math.sin(a), HEAD_Z + 0.05)
    strand(f"Back{n}", root, (0.1 * math.cos(a), 0.45, -1), 0.5 + rng.uniform(-0.04, 0.06), 0.034, curl=0.22, sway=0.06 * math.cos(a))
    n += 1
strand("Ahoge", (0.0, -0.02, HEAD_Z + 0.135), (0.3, -0.2, 1), 0.09, 0.009, curl=-0.6, sway=0.9, droop=0.55)   # the cowlick
for o in list(bpy.data.objects):
    if o.type == "CURVE" and o.data.materials and o.data.materials[0] is M_HAIR:
        o.data.use_fill_caps = True
        hair_mesh = to_mesh(o, o.name)
        shade_smooth(hair_mesh)
        outline(hair_mesh, 0.0035)

# ---------------- light, world, cameras ----------------
world = bpy.data.worlds.new("Sky")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.86, 0.9, 1.0, 1)
bg.inputs[1].default_value = 0.8
sun = link(bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN")))
sun.data.energy = 4.0
sun.rotation_euler = (math.radians(55), math.radians(-38), math.radians(-60))

# soft gradient backdrop
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 1.2, 1.0), rotation=(math.radians(90), 0, 0))
back = bpy.context.active_object
bm = bpy.data.materials.new("Backdrop")
bm.use_nodes = True
nt = bm.node_tree
nt.nodes.clear()
o = nt.nodes.new("ShaderNodeOutputMaterial")
e = nt.nodes.new("ShaderNodeEmission")
tc = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (*[min(1, c * 0.55 + 0.45) for c in HAIR_COL[0]], 1)
ramp.color_ramp.elements[1].color = (0.98, 0.97, 1.0, 1)
nt.links.new(tc.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs["Y"], ramp.inputs[0])
nt.links.new(ramp.outputs[0], e.inputs[0])
nt.links.new(e.outputs[0], o.inputs[0])
back.data.materials.append(bm)

scene.render.engine = "BLENDER_EEVEE"
scene.view_settings.view_transform = "Standard"
scene.render.film_transparent = False
scene.eevee.taa_render_samples = 64


def camera(name, loc, target, lens):
    cam = link(bpy.data.objects.new(name, bpy.data.cameras.new(name)))
    cam.location = loc
    cam.data.lens = lens
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return cam


def render(cam, path, w, h):
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.filepath = path
    if os.path.exists(path):
        os.remove(path)
    bpy.ops.render.render(write_still=True)


front = camera("Portrait", (-0.36, -1.0, 1.34), (0, 0, 1.27), 70)
full = camera("Full", (-0.9, -3.2, 1.05), (0, 0, 0.78), 50)
render(front, os.path.join(OUT, "anime_front.png"), int(RES * 0.8), RES)
if "--debug" in argv:
    render(camera("Face", (0, -0.9, HEAD_Z), (0, 0, HEAD_Z), 85), os.path.join(OUT, "anime_face.png"), RES, RES)
render(full, os.path.join(OUT, "anime_full.png"), int(RES * 0.6), RES)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "anime.blend"))
print("ANIME_DONE", OUT)
