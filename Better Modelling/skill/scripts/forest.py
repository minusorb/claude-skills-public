"""An original wild forest: rolling ground, a lake, tall conifers, broadleaf trees, ferns, rocks, mist.

    blender -b -P forest.py -- --detail quick|standard|ultra --seed 4 --out out

Foliage is made of small cards with drawn needle and leaf textures, which is what gives real
silhouettes. Trees are instanced, the undergrowth is one merged mesh near the cameras.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from kit import Scene, daylight, export, look, mood, render  # noqa: E402


def parse():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument('--detail', default='standard', choices=['quick', 'standard', 'ultra'])
    p.add_argument('--seed', type=int, default=4)
    p.add_argument('--out', default='out')
    p.add_argument('--time', default='day', choices=['day', 'golden', 'dawn', 'overcast', 'dusk'])
    p.add_argument('--season', default='summer', choices=['summer', 'autumn'])
    p.add_argument('--mix', default='mixed', choices=['conifer', 'mixed', 'broadleaf'])
    p.add_argument('--mist', type=float, default=1.0, help='0 clear air, 1 normal, 3 thick fog')
    p.add_argument('--samples', type=int, default=0, help='render samples; 0 picks by detail')
    p.add_argument('--only', default='', help='comma-separated pictures to render: lake,woods,above')
    p.add_argument('--no-export', action='store_true')
    return p.parse_args(argv)


# ---------- drawn textures (RGBA, row 0 at the bottom) ----------
def strokes(size, seg, colour, width=1, back=(0.1, 0.2, 0.08), steps=16):
    """Rasterise line segments. seg: n x 4 array of x0, y0, x1, y1 in 0..1. colour: n x 3."""
    img = np.zeros((size, size, 4), np.float32)
    img[..., :3] = back
    for t in np.linspace(0, 1, steps):
        x = ((seg[:, 0] + (seg[:, 2] - seg[:, 0]) * t) * (size - 1)).astype(int)
        y = ((seg[:, 1] + (seg[:, 3] - seg[:, 1]) * t) * (size - 1)).astype(int)
        for dx in range(width):
            for dy in range(width):
                xx, yy = np.clip(x + dx, 0, size - 1), np.clip(y + dy, 0, size - 1)
                img[yy, xx, :3] = colour
                img[yy, xx, 3] = 1
    return img


def spray_texture(rng, size=512, tone=(0.06, 0.19, 0.075)):
    """A conifer bough seen from above: a stem along +x, side twigs that shorten toward the tip,
    and fine needles with air between them, so the edge is ragged and light comes through."""
    twigs = [(0.02, 0.5, 0.98, 0.5)]
    for s in np.linspace(0.06, 0.94, 22):
        for side in (-1, 1):
            ang = side * rng.uniform(0.62, 1.0)
            length = math.sin(min(1.0, s * 1.6) * 1.57) * (1 - s) ** 0.8 * 0.5 + 0.03
            twigs.append((s, 0.5, s + math.cos(ang) * length, 0.5 + math.sin(ang) * length))
    seg, col = [], []
    for x0, y0, x1, y1 in twigs:
        base, reach = math.atan2(y1 - y0, x1 - x0), math.hypot(x1 - x0, y1 - y0)
        for t in np.linspace(0, 1, max(6, int(reach * 150))):
            px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            for side in (-1, 1):
                ang = base + side * rng.uniform(0.75, 1.25)
                length = rng.uniform(0.022, 0.04)
                seg.append((px, py, px + math.cos(ang) * length, py + math.sin(ang) * length))
                g = rng.uniform(0.5, 1.45)
                col.append((tone[0] * g, tone[1] * g, tone[2] * g))
    img = strokes(size, np.array(seg, np.float32), np.array(col, np.float32), 2, tone)
    wood = strokes(size, np.array(twigs, np.float32), np.tile(np.array((0.17, 0.11, 0.07), np.float32), (len(twigs), 1)), 2, tone, steps=420)
    img[wood[..., 3] > 0] = wood[wood[..., 3] > 0]
    return img


def clump_texture(rng, size=256, leaves=430, tone=(0.13, 0.3, 0.07)):
    """A handful of broad leaves."""
    img = np.zeros((size, size, 4), np.float32)
    img[..., :3] = tone
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    for _ in range(leaves):
        r, a = rng.uniform(0, 0.43) ** 0.6 * 0.46, rng.uniform(0, 6.283)
        cx, cy = (0.5 + math.cos(a) * r) * size, (0.5 + math.sin(a) * r) * size
        la, lb, rot = rng.uniform(0.028, 0.046) * size, rng.uniform(0.014, 0.024) * size, rng.uniform(0, 3.1416)
        x0, x1, y0, y1 = int(max(0, cx - la)), int(min(size, cx + la + 1)), int(max(0, cy - la)), int(min(size, cy + la + 1))
        dx, dy = xx[y0:y1, x0:x1] - cx, yy[y0:y1, x0:x1] - cy
        u, v = dx * math.cos(rot) + dy * math.sin(rot), -dx * math.sin(rot) + dy * math.cos(rot)
        inside = (u / la) ** 2 + (v / lb) ** 2 < 1
        g = rng.uniform(0.6, 1.35)
        shade = np.where(np.abs(v) < 0.8, 1.25, 1.0)[..., None]                    # a pale midrib
        patch = img[y0:y1, x0:x1]
        patch[inside, :3] = (np.array(tone) * g * shade)[inside]
        patch[inside, 3] = 1
    return img


def fern_texture(rng, height=512, width=256, pairs=36):
    """One fern frond growing up the image: a midrib and pairs of pointed leaflets that sweep
    forward, long in the middle of the frond and short at both ends, each cut out separately."""
    v, u = np.mgrid[0:height, 0:width].astype(np.float32)
    v, u = v / (height - 1), u / (width - 1) * 2 - 1
    reach = np.sin(np.clip(v * 1.04, 0, 1) * np.pi) ** 0.55 * (1 - 0.3 * v) * 0.96           # how far the leaflets reach at this height
    along = v * pairs - np.abs(u) * 2.6                                                    # leaflets lean toward the tip
    index, phase = np.floor(along), along - np.floor(along)
    out = np.clip(np.abs(u) / np.maximum(reach, 1e-4), 0, 1)                               # 0 at the midrib, 1 at the leaflet's point
    leaflet = (phase < 0.66 * (1 - out ** 1.4)) & (np.abs(u) < reach) & (v > 0.05)
    rib = (np.abs(u) < 0.022) & (v < 0.98)
    tone = 0.75 + 0.5 * np.modf(np.sin(index * 12.9898 + np.sign(u) * 4.1) * 43758.5453)[0] ** 2
    shade = (1.05 - 0.45 * out) * tone * (0.8 + 0.4 * (1 - phase))
    img = np.zeros((height, width, 4), np.float32)
    img[..., 0] = (0.07 + 0.1 * v) * shade
    img[..., 1] = (0.24 + 0.08 * v) * shade
    img[..., 2] = 0.06 * shade
    img[rib, :3] = (0.2, 0.27, 0.09)
    img[..., 3] = (leaflet | rib).astype(np.float32)
    img[img[..., 3] == 0, :3] = (0.08, 0.24, 0.06)
    return img


def grass_texture(rng, size=256, blades=64, dry=0.12):
    """A tuft seen from the side: blades of different heights that curve over and thin to a point,
    dark at the root and pale at the tip, a few of them dead."""
    img = np.zeros((size, size, 4), np.float32)
    img[..., :3] = (0.14, 0.27, 0.07)
    for _ in range(blades):
        x0, tall = rng.uniform(0.1, 0.9), rng.uniform(0.35, 0.94)
        lean, bend = rng.uniform(-0.1, 0.1), rng.uniform(-0.22, 0.22)
        tint = rng.uniform(0.75, 1.3)
        dead = rng.random() < dry
        for t in np.linspace(0, 1, 150):
            x = (x0 + lean * t + bend * t * t) * size
            y = tall * t * size
            w = 2.6 * (1 - t) ** 0.7 + 0.5
            x0i, x1i = int(max(0, x - w)), int(min(size, x + w + 1))
            yi = int(min(size - 1, y))
            if dead:
                colour = (0.42 * tint, 0.34 * tint, 0.16 * tint)
            else:
                colour = ((0.06 + 0.2 * t) * tint, (0.17 + 0.25 * t) * tint, (0.04 + 0.07 * t) * tint)
            img[yi:yi + 2, x0i:x1i, :3] = colour
            img[yi:yi + 2, x0i:x1i, 3] = 1
    return img


# ---------- materials ----------
def nodes_of(name):
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
    return mat, nt.nodes, nt.links, bsdf, out


def image_of(name, rgba, data=False):
    h, w = rgba.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(rgba, np.float32).ravel())
    if data:
        img.colorspace_settings.name = 'Non-Color'
    img.pack()
    return img


def card_material(name, rgba, translucency=0.42):
    """Leaves on a card: the texture's alpha cuts the shape, and light shines through from behind."""
    mat, nodes, links, bsdf, out = nodes_of(name)
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = image_of(name, rgba)
    links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.55
    through = nodes.new('ShaderNodeBsdfTranslucent')
    links.new(tex.outputs['Color'], through.inputs['Color'])
    lit = nodes.new('ShaderNodeMixShader')
    lit.inputs[0].default_value = translucency
    links.new(bsdf.outputs[0], lit.inputs[1])
    links.new(through.outputs[0], lit.inputs[2])
    clear = nodes.new('ShaderNodeBsdfTransparent')
    cut = nodes.new('ShaderNodeMixShader')
    links.new(tex.outputs['Alpha'], cut.inputs[0])
    links.new(clear.outputs[0], cut.inputs[1])
    links.new(lit.outputs[0], cut.inputs[2])
    links.new(cut.outputs[0], out.inputs['Surface'])
    for key, value in (('surface_render_method', 'DITHERED'), ('blend_method', 'HASHED'), ('use_backface_culling', False)):
        try:
            setattr(mat, key, value)
        except Exception:
            pass
    return mat


def noise_material(name, dark, light, scale, stretch=(1, 1, 1), rough=0.9, bump=0.5, moss=None):
    """Bark and rock: two colours mixed by noise, with relief. moss = a colour that grows on upward faces."""
    mat, nodes, links, bsdf, out = nodes_of(name)
    coord = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = stretch
    links.new(coord.outputs['Object'], mapping.inputs['Vector'])
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = scale
    noise.inputs['Detail'].default_value = 8.0
    links.new(mapping.outputs['Vector'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.3, 0.72
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (*dark, 1), (*light, 1)
    links.new(noise.outputs[0], ramp.inputs[0])
    colour = ramp.outputs[0]
    if moss:
        geo = nodes.new('ShaderNodeNewGeometry')
        split = nodes.new('ShaderNodeSeparateXYZ')
        links.new(geo.outputs['Normal'], split.inputs[0])
        up = nodes.new('ShaderNodeValToRGB')
        up.color_ramp.elements[0].position, up.color_ramp.elements[1].position = 0.45, 0.8
        links.new(split.outputs['Z'], up.inputs[0])
        blend = nodes.new('ShaderNodeMixRGB')
        links.new(up.outputs[0], blend.inputs[0])
        links.new(colour, blend.inputs[1])
        blend.inputs[2].default_value = (*moss, 1)
        colour = blend.outputs[0]
    links.new(colour, bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = rough
    relief = nodes.new('ShaderNodeBump')
    relief.inputs['Strength'].default_value = bump
    links.new(noise.outputs[0], relief.inputs['Height'])
    links.new(relief.outputs[0], bsdf.inputs['Normal'])
    return mat


def bark_material(name, dark, light, scale=10.0, moss=(0.07, 0.14, 0.045)):
    """Bark as it is built: plates split by dark cracks, streaked along the trunk, mossy near the ground."""
    mat, nodes, links, bsdf, out = nodes_of(name)
    coord = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1, 1, 0.14)
    links.new(coord.outputs['Object'], mapping.inputs['Vector'])
    plates = nodes.new('ShaderNodeTexVoronoi')
    try:
        plates.feature = 'DISTANCE_TO_EDGE'
    except Exception:
        pass
    plates.inputs['Scale'].default_value = scale
    links.new(mapping.outputs['Vector'], plates.inputs['Vector'])
    grain = nodes.new('ShaderNodeTexNoise')
    grain.inputs['Scale'].default_value = scale * 1.8
    grain.inputs['Detail'].default_value = 9.0
    links.new(mapping.outputs['Vector'], grain.inputs['Vector'])
    crack = nodes.new('ShaderNodeValToRGB')
    crack.color_ramp.elements[0].position, crack.color_ramp.elements[1].position = 0.0, 0.14
    crack.color_ramp.elements[0].color, crack.color_ramp.elements[1].color = (0.12, 0.12, 0.12, 1), (1, 1, 1, 1)
    links.new(plates.outputs['Distance'], crack.inputs[0])
    tone = nodes.new('ShaderNodeValToRGB')
    tone.color_ramp.elements[0].position, tone.color_ramp.elements[1].position = 0.3, 0.72
    tone.color_ramp.elements[0].color, tone.color_ramp.elements[1].color = (*dark, 1), (*light, 1)
    links.new(grain.outputs[0], tone.inputs[0])
    wood = nodes.new('ShaderNodeMixRGB')
    wood.blend_type = 'MULTIPLY'
    wood.inputs[0].default_value = 1.0
    links.new(tone.outputs[0], wood.inputs[1])
    links.new(crack.outputs[0], wood.inputs[2])
    split = nodes.new('ShaderNodeSeparateXYZ')
    links.new(coord.outputs['Object'], split.inputs[0])
    low = nodes.new('ShaderNodeValToRGB')                                # 1 at the roots, gone by about 2.5 m up
    low.color_ramp.elements[0].position, low.color_ramp.elements[1].position = 0.05, 2.6 / 4.0
    low.color_ramp.elements[0].color, low.color_ramp.elements[1].color = (1, 1, 1, 1), (0, 0, 0, 1)
    quarter = nodes.new('ShaderNodeMath')
    quarter.operation = 'MULTIPLY'
    quarter.inputs[1].default_value = 0.25
    links.new(split.outputs['Z'], quarter.inputs[0])
    links.new(quarter.outputs[0], low.inputs[0])
    patch = nodes.new('ShaderNodeMath')
    patch.operation = 'MULTIPLY'
    links.new(low.outputs[0], patch.inputs[0])
    links.new(grain.outputs[0], patch.inputs[1])
    green = nodes.new('ShaderNodeMixRGB')
    links.new(patch.outputs[0], green.inputs[0])
    links.new(wood.outputs[0], green.inputs[1])
    green.inputs[2].default_value = (*moss, 1)
    links.new(green.outputs[0], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.92
    relief = nodes.new('ShaderNodeBump')
    relief.inputs['Strength'].default_value = 1.0
    if 'Distance' in relief.inputs:
        relief.inputs['Distance'].default_value = 0.12
    links.new(crack.outputs[0], relief.inputs['Height'])
    links.new(relief.outputs[0], bsdf.inputs['Normal'])
    return mat


# ---------- mesh building ----------
class Builder:
    def __init__(self):
        self.v, self.f, self.uv, self.m = [], [], [], []

    def quad(self, pts, mat=0, uv=((0, 0), (1, 0), (1, 1), (0, 1))):
        i = len(self.v)
        self.v.extend(pts)
        self.f.append((i, i + 1, i + 2, i + 3))
        self.uv.extend(uv)
        self.m.append(mat)

    def tube(self, path, radii, sides=8, mat=0):
        """A trunk or limb through `path`, with shared corners so it shades round."""
        start = len(self.v)
        for k, (p, r) in enumerate(zip(path, radii)):
            a, b = np.array(path[max(k - 1, 0)], float), np.array(path[min(k + 1, len(path) - 1)], float)
            axis = b - a
            axis /= np.linalg.norm(axis) + 1e-9
            side = np.cross(axis, (0.0, 0.0, 1.0) if abs(axis[2]) < 0.9 else (1.0, 0.0, 0.0))
            side /= np.linalg.norm(side) + 1e-9
            other = np.cross(axis, side)
            for j in range(sides):
                ang = 2 * math.pi * j / sides
                self.v.append(tuple(np.array(p) + r * (math.cos(ang) * side + math.sin(ang) * other)))
        for k in range(len(path) - 1):
            for j in range(sides):
                a, b = start + k * sides + j, start + k * sides + (j + 1) % sides
                self.f.append((a, b, b + sides, a + sides))
                self.uv.extend(((j / sides * 2, k * 0.7), ((j + 1) / sides * 2, k * 0.7), ((j + 1) / sides * 2, k * 0.7 + 0.7), (j / sides * 2, k * 0.7 + 0.7)))
                self.m.append(mat)

    def trunk(self, top, base_r, rng, sides=14, lobes=5, lean=(0.0, 0.0), mat=0, taper=0.8):
        """A standing trunk: roots flare out in lobes and dip into the soil, the section is never a
        true circle, and it narrows to the tip."""
        start = len(self.v)
        low = [z for z in (0.0, 0.2, 0.5, 0.95, 1.6, 2.6) if z < top * 0.45]
        heights = low + [float(z) for z in np.linspace(max(low[-1] + 0.3, top * 0.45) if low else 0.0, top, max(3, int(top / 3.2)))]
        phase = rng.uniform(0, 6.283)
        wobble = [rng.uniform(0.9, 1.1) for _ in range(sides)]
        for z in heights:
            t = z / top
            r = base_r * (1 - t) ** taper + 0.03
            flare = max(0.0, 1 - z / (0.9 + base_r * 2.5)) ** 2
            cx, cy = lean[0] * t * t * top, lean[1] * t * t * top
            for j in range(sides):
                ang = 2 * math.pi * j / sides
                rr = r * wobble[j] * (1 + flare * (0.5 + 0.75 * max(0.0, math.cos(lobes * ang + phase))))
                self.v.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr, z - 0.3 * flare))
        for k in range(len(heights) - 1):
            v0, v1 = heights[k] / 1.5, heights[k + 1] / 1.5
            for j in range(sides):
                a, b = start + k * sides + j, start + k * sides + (j + 1) % sides
                self.f.append((a, b, b + sides, a + sides))
                self.uv.extend(((j / sides * 2, v0), ((j + 1) / sides * 2, v0), ((j + 1) / sides * 2, v1), (j / sides * 2, v1)))
                self.m.append(mat)

    def card(self, centre, size, rng, mat=0):
        """A square card facing a random way."""
        n = np.array((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 0.7)))
        n /= np.linalg.norm(n) + 1e-9
        u = np.cross(n, (0.0, 0.0, 1.0) if abs(n[2]) < 0.9 else (1.0, 0.0, 0.0))
        u /= np.linalg.norm(u) + 1e-9
        v = np.cross(n, u)
        c, h = np.array(centre), size / 2
        self.quad([tuple(c - u * h - v * h), tuple(c + u * h - v * h), tuple(c + u * h + v * h), tuple(c - u * h + v * h)], mat)

    def object(self, name, materials, link=False):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.v, [], self.f)
        layer = mesh.uv_layers.new(name='UVMap')
        flat = np.asarray(self.uv, np.float32).ravel()
        try:
            layer.data.foreach_set('uv', flat)
        except Exception:
            layer.uv.foreach_set('vector', flat)
        for mat in materials:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set('material_index', self.m)
        mesh.polygons.foreach_set('use_smooth', [True] * len(self.f))
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        if link:
            bpy.context.scene.collection.objects.link(obj)
        return obj


def conifer(rng, height, name, bark, spray):
    """A fir: a straight tapering trunk and whorls of boughs that droop in two stages, each hung
    with smaller sprays, longest low down and short at the top."""
    b = Builder()
    spine = lambda t: (0.0, 0.0, t * height)
    b.trunk(height, height * 0.0165, rng, 14, rng.randint(4, 6))
    z = height * rng.uniform(0.2, 0.32)
    for _ in range(rng.randint(8, 15)):                                       # dead stubs where old boughs broke off
        sz, sa, sl = rng.uniform(2.2, z), rng.uniform(0, 6.283), rng.uniform(0.35, 1.7)
        b.tube([(math.cos(sa) * 0.12, math.sin(sa) * 0.12, sz), (math.cos(sa) * sl, math.sin(sa) * sl, sz + rng.uniform(-0.25, 0.25))], [0.055, 0.012], 5, 0)
    while z < height * 0.985:
        t = z / height
        reach = (1 - t) ** 0.8 * height * 0.19 + 0.4
        bx, by, _ = spine(t)
        for _ in range(rng.randint(6, 9)):
            if rng.random() < 0.08:
                continue                                                    # a missing bough: real crowns have gaps
            az, L = rng.uniform(0, 6.283), reach * rng.uniform(0.7, 1.12)
            dx, dy = math.cos(az), math.sin(az)
            d1, d2 = rng.uniform(0.0, 0.22) + 0.18 * (1 - t), rng.uniform(0.35, 0.7) + 0.25 * (1 - t)
            m = (bx + dx * L * 0.5 * math.cos(d1), by + dy * L * 0.5 * math.cos(d1), z - L * 0.5 * math.sin(d1))
            e = (m[0] + dx * L * 0.5 * math.cos(d2), m[1] + dy * L * 0.5 * math.cos(d2), m[2] - L * 0.5 * math.sin(d2))
            w, roll = L * 0.3, rng.uniform(-0.3, 0.3) * L * 0.3
            px, py = -dy * w, dx * w
            b.quad([(bx - px * 0.5, by - py * 0.5, z - roll * 0.5), (m[0] - px, m[1] - py, m[2] - roll), (m[0] + px, m[1] + py, m[2] + roll), (bx + px * 0.5, by + py * 0.5, z + roll * 0.5)], 1,
                   ((0, 0.25), (0.5, 0), (0.5, 1), (0, 0.75)))
            b.quad([(m[0] - px, m[1] - py, m[2] - roll), (e[0] - px * 0.7, e[1] - py * 0.7, e[2] - roll), (e[0] + px * 0.7, e[1] + py * 0.7, e[2] + roll), (m[0] + px, m[1] + py, m[2] + roll)], 1,
                   ((0.5, 0), (1, 0.15), (1, 0.85), (0.5, 1)))
            for _ in range(rng.randint(2, 3)):                              # sprays hanging under the bough
                k = rng.uniform(0.3, 1.0)
                hx = bx + (e[0] - bx) * k
                hy = by + (e[1] - by) * k
                hz = z + (e[2] - z) * k
                drop, half = L * rng.uniform(0.22, 0.4), L * rng.uniform(0.1, 0.17)
                turn = az + rng.uniform(-0.9, 0.9)
                sx, sy = math.cos(turn) * half, math.sin(turn) * half
                b.quad([(hx - sx, hy - sy, hz + 0.05), (hx - sx * 0.6, hy - sy * 0.6, hz - drop), (hx + sx * 0.6, hy + sy * 0.6, hz - drop), (hx + sx, hy + sy, hz + 0.05)], 1,
                       ((0.05, 0.1), (1, 0.3), (1, 0.7), (0.05, 0.9)))
        z += max(0.45, 1.05 * (1 - t * 0.62)) * rng.uniform(0.8, 1.2)
    tx, ty, tz = spine(1.0)
    for k in range(3):                                                      # the leader at the very top
        a = k * 1.047
        dx, dy = math.cos(a) * 0.5, math.sin(a) * 0.5
        b.quad([(tx - dx, ty - dy, tz - 1.8), (tx + dx, ty + dy, tz - 1.8), (tx + dx * 0.2, ty + dy * 0.2, tz + 0.6), (tx - dx * 0.2, ty - dy * 0.2, tz + 0.6)], 1,
               ((0.45, 0.1), (0.45, 0.9), (1, 0.6), (1, 0.4)))
    return b.object(name, [bark, spray])


def broadleaf(rng, height, name, bark, leaves, cards=12):
    """A broadleaf tree: a flared trunk, limbs that fork three times, and leaves gathered at the twig ends."""
    b = Builder()
    tips = []

    def limb(p, d, length, radius, depth):
        d = np.array(d, float)
        d /= np.linalg.norm(d) + 1e-9
        bend = np.array((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), 0.18))
        mid = np.array(p) + d * length * 0.5 + bend * length * 0.1
        nd = d + bend * 0.6
        nd /= np.linalg.norm(nd) + 1e-9
        end = mid + nd * length * 0.5
        b.tube([tuple(p), tuple(mid), tuple(end)], [radius, radius * 0.8, radius * 0.6], 8 if depth < 2 else 5, 0)
        if depth >= 3 or radius < 0.03:
            tips.append(end)
            return
        u = np.cross(nd, (0.0, 0.0, 1.0) if abs(nd[2]) < 0.9 else (1.0, 0.0, 0.0))
        u /= np.linalg.norm(u) + 1e-9
        v = np.cross(nd, u)
        turn = rng.uniform(0, 6.283)
        forks = rng.randint(2, 3)
        for k in range(forks):
            az, spread = turn + k * 6.283 / forks + rng.uniform(-0.4, 0.4), rng.uniform(0.4, 0.8)
            child = nd * math.cos(spread) + (u * math.cos(az) + v * math.sin(az)) * math.sin(spread)
            child[2] += 0.12
            limb(end, child, length * rng.uniform(0.6, 0.78), radius * 0.6, depth + 1)

    stem, base = height * rng.uniform(0.28, 0.4), height * 0.02 + 0.04
    lean = (rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03))
    b.trunk(stem, base, rng, 12, rng.randint(4, 6), lean, taper=0.35)
    top = (lean[0] * stem, lean[1] * stem, stem - 0.1)
    count = rng.randint(3, 4)
    for k in range(count):
        az = k * 6.283 / count + rng.uniform(-0.4, 0.4)
        limb(top, (math.cos(az) * 0.75, math.sin(az) * 0.75, 1.0), height * 0.3, base * 0.55, 1)
    for tip in tips:
        for _ in range(cards):
            off = np.array((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 0.8))) * height * 0.07
            b.card(tuple(tip + off), rng.uniform(height * 0.075, height * 0.12), rng, 1)
    return b.object(name, [bark, leaves])


def snag(rng, height, name, bark):
    b = Builder()
    b.trunk(height, height * 0.024 + 0.06, rng, 12, rng.randint(4, 6), (0.02, 0.01), taper=0.6)
    for _ in range(5):
        z, a, L = rng.uniform(0.35, 0.9) * height, rng.uniform(0, 6.283), rng.uniform(1.0, 2.6)
        b.tube([(0.15, 0.05, z), (math.cos(a) * L, math.sin(a) * L, z + rng.uniform(-0.3, 0.8))], [0.07, 0.015], 5, 0)
    return b.object(name, [bark])


def log(rng, name, bark):
    """A fallen trunk lying on the ground."""
    b = Builder()
    L, r = rng.uniform(6, 11), rng.uniform(0.22, 0.4)
    b.tube([(-L / 2, 0, r * 0.7), (0, rng.uniform(-0.3, 0.3), r * 0.75), (L / 2, 0, r * 0.6)], [r, r * 0.9, r * 0.7], 9, 0)
    return b.object(name, [bark])


def rock(rng, name, material):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    p = [rng.uniform(0, 6.283) for _ in range(4)]
    for v in bm.verts:
        n = v.co.normalized()
        d = 1 + 0.24 * math.sin(3.1 * n.x + p[0]) * math.cos(2.6 * n.y + p[1]) + 0.13 * math.sin(6.5 * n.z + p[2]) * math.sin(5.2 * n.x + p[3]) + rng.uniform(-0.035, 0.035)
        v.co = n * d
        v.co.z *= 0.6
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(material)
    mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    return bpy.data.objects.new(name, mesh)


def main():
    a = parse()
    D = {'quick': 0, 'standard': 1, 'ultra': 2}[a.detail]
    A = (150.0, 260.0, 400.0)[D]                                         # side of the map in metres
    sc = Scene(a.seed)
    R = sc.rng
    scene = bpy.context.scene
    collection = scene.collection

    # ---------- ground ----------
    step = 1.6
    n = int(A / step) + 1
    xs = np.linspace(-A / 2, A / 2, n)
    X, Y = np.meshgrid(xs, xs)
    big, mid, rough = sc.fbm(n, 3.4), sc.fbm(n, 2.4), sc.fbm(n, 1.5)
    lake = (0.16 * A * math.cos(1.0), 0.16 * A * math.sin(1.0))
    lake_r = A * 0.17
    bowl = np.clip(1 - np.hypot(X - lake[0], Y - lake[1]) / (lake_r * 1.45), 0, 1)
    bowl = bowl * bowl * (3 - 2 * bowl)
    H = 13.0 * (big - 0.42) + 1.1 * (mid - 0.5) + 0.3 * (rough - 0.5) + 2.2 - 9.5 * bowl
    gy, gx = np.gradient(H, step)
    slope = np.hypot(gx, gy)
    cover = sc.fbm(n, 2.6)                                               # where the trees stand thick

    def sample(grid, x, y):
        i = min(max((x + A / 2) / step, 0), n - 1.001)
        j = min(max((y + A / 2) / step, 0), n - 1.001)
        i0, j0 = int(i), int(j)
        fx, fy = i - i0, j - j0
        return (grid[j0, i0] * (1 - fx) * (1 - fy) + grid[j0, i0 + 1] * fx * (1 - fy) + grid[j0 + 1, i0] * (1 - fx) * fy + grid[j0 + 1, i0 + 1] * fx * fy)

    verts = np.dstack((X, Y, H)).reshape(-1, 3)
    idx = np.arange(n * n).reshape(n, n)
    faces = np.dstack((idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1])).reshape(-1, 4)
    mesh = bpy.data.meshes.new('Ground')
    mesh.from_pydata(verts.tolist(), [], faces.tolist())
    soil, mossy = np.array((0.085, 0.06, 0.038)), np.array((0.08, 0.14, 0.04))
    grass, stone, mud = np.array((0.12, 0.2, 0.055)), np.array((0.26, 0.25, 0.23)), np.array((0.16, 0.13, 0.09))
    mix = lambda p, q, t: p * (1 - t[..., None]) + q * t[..., None]
    tint = mix(np.broadcast_to(soil, (n, n, 3)), mossy, np.clip(mid * 1.6 - 0.3, 0, 1))
    tint = mix(tint, grass, np.clip((0.5 - cover) * 5, 0, 1))
    tint = mix(tint, stone, np.clip((slope - 0.55) * 3.5, 0, 1))
    tint = mix(tint, mud, np.clip(1 - H / 0.9, 0, 1))
    tint = mix(tint, mud * 0.45, np.clip(-H / 1.2, 0, 1))
    rgba = np.concatenate((tint, np.ones((n, n, 1))), axis=2).reshape(-1, 4).astype(np.float32)
    attr = mesh.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
    attr.data.foreach_set('color', rgba.ravel())
    layer = mesh.uv_layers.new(name='UVMap')
    loop_uv = (verts[faces.ravel(), :2] / 3.0).astype(np.float32)
    try:
        layer.data.foreach_set('uv', loop_uv.ravel())
    except Exception:
        layer.uv.foreach_set('vector', loop_uv.ravel())
    mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))

    fine, soft, grit = sc.fbm(512, 1.2), sc.fbm(512, 2.6), sc.np.random((512, 512)).astype(np.float32)
    value = 0.5 + 0.7 * (fine - 0.5) + 0.3 * (grit - 0.5)                  # soil, then what has fallen on it
    litter = np.dstack((0.15 * value, 0.105 * value, 0.065 * value, np.ones((512, 512), np.float32))).astype(np.float32)
    moss_mask = np.clip((soft - 0.52) * 5, 0, 1)[..., None]
    litter[..., :3] = litter[..., :3] * (1 - moss_mask) + np.array((0.07, 0.13, 0.035), np.float32) * (0.7 + 0.6 * grit[..., None]) * moss_mask
    count = 2600
    needle = np.empty((count, 4), np.float32)
    needle[:, 0], needle[:, 1] = sc.np.random(count), sc.np.random(count)
    needle[:, 2] = needle[:, 0] + sc.np.uniform(-0.028, 0.028, count)
    needle[:, 3] = needle[:, 1] + sc.np.uniform(-0.028, 0.028, count)
    shade = sc.np.uniform(0.6, 1.3, (count, 1)).astype(np.float32)
    marks = strokes(512, needle, np.array((0.34, 0.24, 0.13), np.float32) * shade, 1)
    litter[marks[..., 3] > 0, :3] = marks[marks[..., 3] > 0, :3]
    for _ in range(170):                                                 # fallen leaves and small stones
        lx, ly, lr = int(R.random() * 500), int(R.random() * 500), R.randint(2, 5)
        tone = R.choice([(0.3, 0.19, 0.07), (0.24, 0.12, 0.05), (0.17, 0.165, 0.15), (0.36, 0.28, 0.1)])
        litter[ly:ly + lr, lx:lx + lr + 2, :3] = np.array(tone, np.float32) * R.uniform(0.7, 1.2)
    mat, nodes, links, bsdf, out = nodes_of('Ground')
    colour = nodes.new('ShaderNodeVertexColor')
    colour.layer_name = 'Col'
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = image_of('Litter', litter)
    blend = nodes.new('ShaderNodeMixRGB')
    blend.blend_type = 'MIX'
    blend.inputs[0].default_value = 0.8
    links.new(colour.outputs['Color'], blend.inputs[1])
    links.new(tex.outputs['Color'], blend.inputs[2])
    links.new(blend.outputs[0], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.95
    relief = nodes.new('ShaderNodeBump')
    relief.inputs['Strength'].default_value = 1.0
    links.new(tex.outputs['Color'], relief.inputs['Height'])
    links.new(relief.outputs[0], bsdf.inputs['Normal'])
    mesh.materials.append(mat)
    mesh.update()
    collection.objects.link(bpy.data.objects.new('Ground', mesh))

    # water: everything below zero is lake or pond
    water, nodes, links, bsdf, out = nodes_of('Water')
    bsdf.inputs['Base Color'].default_value = (0.55, 0.7, 0.6, 1)
    bsdf.inputs['Roughness'].default_value = 0.03
    for key in ('Transmission Weight', 'Transmission'):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = 0.9
            break
    bsdf.inputs['IOR'].default_value = 1.33
    ripple = nodes.new('ShaderNodeTexNoise')
    ripple.inputs['Scale'].default_value = 0.9
    relief = nodes.new('ShaderNodeBump')
    relief.inputs['Strength'].default_value = 0.035
    links.new(ripple.outputs[0], relief.inputs['Height'])
    links.new(relief.outputs[0], bsdf.inputs['Normal'])
    wm = bpy.data.meshes.new('Water')
    r = A / 2
    wm.from_pydata([(-r, -r, 0), (r, -r, 0), (r, r, 0), (-r, r, 0)], [], [(0, 1, 2, 3)])
    wm.materials.append(water)
    collection.objects.link(bpy.data.objects.new('Water', wm))

    # ---------- the kinds of tree, built once each ----------
    bark = bark_material('Bark', (0.06, 0.042, 0.03), (0.3, 0.2, 0.14), 9.0)
    pale = bark_material('BarkPale', (0.1, 0.09, 0.075), (0.36, 0.33, 0.28), 14.0)
    stone_mat = noise_material('Rock', (0.13, 0.13, 0.13), (0.42, 0.41, 0.39), 2.4, bump=1.0, moss=(0.09, 0.17, 0.05))
    sprays = [card_material(f'Needles{k}', spray_texture(R, tone=tone)) for k, tone in enumerate(((0.05, 0.17, 0.07), (0.07, 0.2, 0.06), (0.045, 0.15, 0.085)))]
    tones = ((0.13, 0.3, 0.07), (0.32, 0.4, 0.08)) if a.season == 'summer' else ((0.5, 0.22, 0.04), (0.55, 0.42, 0.06))
    leaves_a = card_material('Leaves', clump_texture(R, tone=tones[0]))
    leaves_b = card_material('LeavesYellow', clump_texture(R, tone=tones[1]))
    fern_mat = card_material('Fern', fern_texture(R), 0.45)
    litter_mat = card_material('LeafLitter', clump_texture(R, leaves=150, tone=(0.14, 0.1, 0.055)), 0.0)
    grass_mat = card_material('Grass', grass_texture(R), 0.5)
    dry_mat = card_material('GrassDry', grass_texture(R, dry=0.55), 0.5)
    kinds = {
        'tall': [conifer(R, R.uniform(26, 36), f'ConiferTall{k}', bark, sprays[k % 3]) for k in range(4)],
        'young': [conifer(R, R.uniform(8, 15), f'ConiferYoung{k}', bark, sprays[(k + 1) % 3]) for k in range(3)],
        'broad': [broadleaf(R, R.uniform(11, 17), 'BroadleafA', pale, leaves_a), broadleaf(R, R.uniform(9, 14), 'BroadleafB', pale, leaves_b)],
        'bush': [broadleaf(R, R.uniform(2.2, 3.4), 'Bush', pale, leaves_a, 5)],
        'snag': [snag(R, R.uniform(9, 16), 'Snag', bark)],
        'log': [log(R, f'Log{k}', bark) for k in range(2)],
        'rock': [rock(R, f'Rock{k}', stone_mat) for k in range(3)],
    }
    counts = {}

    def plant(kind, x, y, scale=1.0, sink=0.25, tilt=0.0):
        proto = R.choice(kinds[kind])
        obj = proto.copy()                                               # shares the mesh: thousands cost almost nothing
        obj.location = (x, y, sample(H, x, y) - sink)
        obj.rotation_euler = (R.uniform(-tilt, tilt), R.uniform(-tilt, tilt), R.uniform(0, 6.283))
        s = scale * R.uniform(0.82, 1.2)
        obj.scale = (s, s, s * R.uniform(0.92, 1.1))
        collection.objects.link(obj)
        counts[kind] = counts.get(kind, 0) + 1

    # ---------- where the cameras will stand ----------
    shore = None
    for ang in np.linspace(0.2, 1.3, 24):                                # the north-east shore, looking south-west over the water
        for dist in np.arange(lake_r * 0.5, lake_r * 1.7, 1.0):
            x, y = lake[0] + math.cos(ang) * dist, lake[1] + math.sin(ang) * dist
            if abs(x) < A / 2 - 8 and abs(y) < A / 2 - 8 and 0.7 < sample(H, x, y) < 1.6:
                shore = (x, y)
                break
        if shore:
            break
    shore = shore or (lake[0] + lake_r, lake[1] + lake_r)
    deep = max(((R.uniform(-A * 0.4, A * 0.4), R.uniform(-A * 0.4, A * 0.4)) for _ in range(300)),
               key=lambda p: -abs(sample(cover, *p) - 0.46) - 0.02 * abs(sample(H, *p) - 5) - (5 if sample(H, *p) < 1.5 else 0))
    aim = (-0.55, 0.835)                                                 # the woods camera looks this way; keep a glade open along it

    def in_view(x, y):
        if math.hypot(x - shore[0], y - shore[1]) < 7.0:
            return True
        dx, dy = x - deep[0], y - deep[1]
        along, across = dx * aim[0] + dy * aim[1], abs(dx * aim[1] - dy * aim[0])
        return -6.0 < along < 26.0 and across < 4.5 + along * 0.06

    cell = 3.3
    for gx_ in np.arange(-A / 2 + 2, A / 2 - 2, cell):
        for gy_ in np.arange(-A / 2 + 2, A / 2 - 2, cell):
            x, y = gx_ + R.uniform(0, cell), gy_ + R.uniform(0, cell)
            h, s, c = sample(H, x, y), sample(slope, x, y), sample(cover, x, y)
            if h < 0.5 or s > 0.75 or in_view(x, y):
                continue
            wet = h < 2.2
            if R.random() < min(0.62, max(0.0, (c - 0.36) * 3.4)):
                roll = R.random()
                share = {'conifer': 0.05, 'mixed': 0.28, 'broadleaf': 0.8}[a.mix] + (0.3 if wet else 0.0)
                if R.random() < share:
                    plant('broad', x, y)
                elif roll < 0.68:
                    plant('tall', x, y)
                elif roll < 0.94:
                    plant('young', x, y)
                else:
                    plant('snag', x, y)
            elif R.random() < 0.05:
                plant('bush', x, y, sink=0.1)
            if R.random() < 0.012 and c > 0.4:
                plant('log', x, y, sink=0.05, tilt=0.06)
            if R.random() < (0.012 + 0.05 * max(0.0, s - 0.35)):
                plant('rock', x, y, R.uniform(0.5, 2.6), sink=0.35, tilt=0.5)

    # ---------- the undergrowth around the cameras ----------
    floor = Builder()

    def tuft(x, y, size, mat):
        """Four fans of grass round one root; each stands on the ground under its own feet and curls over at the top."""
        turn = R.uniform(0, 3.1416)
        for k in range(4):
            az = turn + k * 0.785 + R.uniform(-0.25, 0.25)
            dx, dy = math.cos(az) * size * 0.6, math.sin(az) * size * 0.6
            ox, oy = -math.sin(az) * size * R.uniform(0.05, 0.3), math.cos(az) * size * R.uniform(0.05, 0.3)   # which way the top falls
            a0, b0 = sample(H, x - dx, y - dy) - 0.04, sample(H, x + dx, y + dy) - 0.04
            mid, top = size * 0.55, size * R.uniform(0.9, 1.15)
            floor.quad([(x - dx, y - dy, a0), (x + dx, y + dy, b0), (x + dx + ox * 0.3, y + dy + oy * 0.3, b0 + mid), (x - dx + ox * 0.3, y - dy + oy * 0.3, a0 + mid)],
                       mat, ((0, 0), (1, 0), (1, 0.55), (0, 0.55)))
            floor.quad([(x - dx + ox * 0.3, y - dy + oy * 0.3, a0 + mid), (x + dx + ox * 0.3, y + dy + oy * 0.3, b0 + mid), (x + dx + ox, y + dy + oy, b0 + top), (x - dx + ox, y - dy + oy, a0 + top)],
                       mat, ((0, 0.55), (1, 0.55), (1, 1), (0, 1)))

    def fern(x, y, size):
        """Fronds that rise from one crown and arch over in a smooth curve, their sides hanging lower than the rib."""
        segments = 5
        for k in range(R.randint(7, 10)):
            az = k * 0.82 + R.uniform(-0.25, 0.25)
            dx, dy = math.cos(az), math.sin(az)
            length, lift, w = size * R.uniform(0.8, 1.15), size * R.uniform(0.55, 0.85), size * 0.2
            ribs = []
            for i in range(segments + 1):
                t = i / segments
                px, py = x + dx * length * t, y + dy * length * t
                pz = sample(H, px, py) + 0.03 + lift * (4 * t * (1 - t)) ** 0.75 * (1 - 0.25 * t)
                ribs.append((px, py, pz, t))
            for (ax, ay, az_, ta), (bx, by, bz_, tb) in zip(ribs, ribs[1:]):
                for side, (u0, u1) in ((1, (0.5, 0.0)), (-1, (0.5, 1.0))):
                    ex, ey, sag = -dy * w * side, dx * w * side, w * 0.3
                    quad = [(ax, ay, az_), (bx, by, bz_), (bx + ex, by + ey, bz_ - sag), (ax + ex, ay + ey, az_ - sag)]
                    floor.quad(quad if side > 0 else quad[::-1], 0, ((u0, ta), (u0, tb), (u1, tb), (u1, ta)) if side > 0 else ((u1, ta), (u1, tb), (u0, tb), (u0, ta)))

    def litter(x, y, size):
        """Fallen leaves lying on the soil, so the ground between the plants is never bare."""
        az = R.uniform(0, 6.283)
        dx, dy = math.cos(az) * size, math.sin(az) * size
        corners = [(x - dx + dy, y - dy - dx), (x + dx + dy, y + dy - dx), (x + dx - dy, y + dy + dx), (x - dx - dy, y - dy + dx)]
        floor.quad([(cx_, cy_, sample(H, cx_, cy_) + 0.02) for cx_, cy_ in corners], 4)

    def seedling(x, y, size):
        h = sample(H, x, y) - 0.03
        for k in range(2):
            az = k * 1.57 + R.uniform(0, 1)
            dx, dy = math.cos(az) * size * 0.5, math.sin(az) * size * 0.5
            floor.quad([(x - dx, y - dy, h), (x + dx, y + dy, h), (x + dx, y + dy, h + size), (x - dx, y - dy, h + size)], 3)

    for cx, cy in (shore, deep):                                         # an even spread: thick close by, thinner far off
        for r0, r1, gap in ((0.0, 19.0, 0.4), (19.0, 46.0, 0.9)):
            steps = int(2 * r1 / gap)
            for i in range(steps):
                for j in range(steps):
                    x, y = cx - r1 + (i + R.random()) * gap, cy - r1 + (j + R.random()) * gap
                    if not r0 <= math.hypot(x - cx, y - cy) < r1 or abs(x) > A / 2 - 1.5 or abs(y) > A / 2 - 1.5:
                        continue
                    h = sample(H, x, y)
                    if h < 0.1 or sample(slope, x, y) > 0.9:
                        continue
                    roll = R.random()
                    if sample(cover, x, y) < 0.5:                        # open ground: grass almost everywhere
                        if roll < 0.92:
                            tuft(x, y, R.uniform(0.16, 0.42) * (1.2 if h > 1.0 else 0.75), 1 if R.random() < 0.75 else 2)
                        elif roll < 0.95:
                            fern(x, y, R.uniform(0.4, 0.7))
                    else:                                                # under the trees: thinner grass, ferns, seedlings
                        if roll < 0.42:
                            tuft(x, y, R.uniform(0.15, 0.34), 1)
                        elif roll < 0.42 + 0.1 * gap / 0.4:
                            fern(x, y, R.uniform(0.5, 0.95))
                        elif roll < 0.62:
                            seedling(x, y, R.uniform(0.25, 0.5))
                        if R.random() < 0.3:
                            litter(x, y, R.uniform(0.35, 0.7))
    if floor.f:
        floor.object('Undergrowth', [fern_mat, grass_mat, dry_mat, leaves_a, litter_mat], link=True)

    # ---------- light and pictures ----------
    light = mood(a.time, reach=A * 0.75)
    if a.time == 'day':
        light.update(elevation=31.0, azimuth=152.0)
    light['haze'] = (light['haze'] + 0.0005) * a.mist
    light['exposure'] += 0.5
    daylight(**light)
    os.makedirs(a.out, exist_ok=True)
    samples = a.samples or (32, 56, 96)[D]
    width, height = ((1280, 720), (1280, 720), (1600, 900))[D]
    only = [name for name in a.only.split(',') if name]
    eye = lambda p, up=1.7: (p[0], p[1], sample(H, *p) + up)
    shots = {
        'lake': (eye(shore), (lake[0] - 0.5 * lake_r, lake[1] - 0.6 * lake_r, 4.0), 24),
        'woods': (eye(deep), (deep[0] + aim[0] * 40, deep[1] + aim[1] * 40, sample(H, *deep) + 4.0), 24),
        'above': ((A * 0.62, -A * 0.5, A * 0.34), (lake[0] * 0.5, lake[1] * 0.5, 2.0), 30),
    }
    for name, (at, target, lens) in shots.items():
        if only and name not in only:
            continue
        look(name, at, target, lens)
        scene.view_settings.exposure = light['exposure'] + (2.5 if name == 'woods' else 0.0)                 # under the canopy the eye opens up
        render(os.path.join(a.out, f'{name}.png'), width, height, samples, engine='CYCLES')
    if not a.no_export:
        export(os.path.join(a.out, 'forest.blend'))
    total = sum(counts.values())
    print(f'FOREST detail={a.detail} seed={a.seed} time={a.time} season={a.season} mix={a.mix} size={A:.0f}m trees_and_rocks={total} kinds={counts} undergrowth_cards={len(floor.f)} samples={samples} out={os.path.abspath(a.out)}')


if __name__ == '__main__':
    main()
