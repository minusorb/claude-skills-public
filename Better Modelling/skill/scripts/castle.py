"""A moated medieval castle (square curtain wall, round corner towers, twin-towered gatehouse, wooden bridge over the
moat to an island) built from rules, with photographed CC0 surfaces on real UVs so the same model exports to a game.

    blender -b --factory-startup -P castle.py -- --out DIR [--quality low|max] [--seed 3] [--views hero,aerial,side]

--quality changes ONLY the textures (max: 2k colour + roughness + normal maps, render grime; low: 512 colour + normal),
never the geometry. Writes DIR/castle_<q>.blend, castle_<q>.glb (castle, ground, water, bridge; plants stay in the
renders) and renders. Walls are slabs over a path: openings (arrow slits, windows, crenels, the gate) are real holes
with reveals and a dark back, so they read as holes from any side.
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
from kit import ASSETS, look, model, place, render, sky  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
OUT = os.path.abspath(opt('--out', 'castle'))
Q = opt('--quality', 'max')
VIEWS = opt('--views', 'hero,aerial,side,gate').split(',')
rng = random.Random(int(opt('--seed', '3')))
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
CELL = 0.25
TEXRES = 2048 if Q == 'max' else 512


# ---------------------------------------------------------------- materials (images on UVs: they survive export)
def tex(set_name, file, data):
    path = os.path.join(ASSETS, 'textures', set_name, file)
    img = bpy.data.images.load(path, check_existing=True)
    if data:
        img.colorspace_settings.name = 'Non-Color'
    if max(img.size) > TEXRES:
        img.scale(TEXRES, TEXRES)
        os.makedirs(os.path.join(OUT, f'tex_{Q}'), exist_ok=True)
        img.filepath_raw = os.path.join(OUT, f'tex_{Q}', f'{set_name}_{file[:-4]}.png')
        img.file_format = 'PNG'
        img.save()
    return img


GRIME = []                                                  # (material, tint node): unhooked before export


def surface(name, set_name, tint=(1, 1, 1), rough=1.0, grime=False, normal=1.0, scale=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes['Principled BSDF']
    col = nt.nodes.new('ShaderNodeTexImage')
    col.image = tex(set_name, 'Diffuse.jpg', False)
    uvmap = None
    if scale != 1.0:                                         # exported as KHR_texture_transform
        uvn = nt.nodes.new('ShaderNodeUVMap')
        uvmap = nt.nodes.new('ShaderNodeMapping')
        uvmap.inputs['Scale'].default_value = (scale, scale, 1)
        nt.links.new(uvn.outputs['UV'], uvmap.inputs['Vector'])
        nt.links.new(uvmap.outputs[0], col.inputs['Vector'])
    tintn = nt.nodes.new('ShaderNodeMix')
    tintn.data_type, tintn.blend_type = 'RGBA', 'MULTIPLY'
    tintn.inputs['Factor'].default_value = 1.0
    tintn.inputs[7].default_value = (*tint, 1)
    nt.links.new(col.outputs['Color'], tintn.inputs[6])
    last = tintn.outputs[2]
    if grime:                                # algae at the waterline, rain streaks from the top
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        sep = nt.nodes.new('ShaderNodeSeparateXYZ')
        nt.links.new(geo.outputs['Position'], sep.inputs[0])
        low = nt.nodes.new('ShaderNodeMapRange')
        low.inputs['From Min'].default_value, low.inputs['From Max'].default_value = 2.4, -0.4
        nt.links.new(sep.outputs['Z'], low.inputs['Value'])
        noise = nt.nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 0.9
        nmap = nt.nodes.new('ShaderNodeMapping')
        nmap.inputs['Scale'].default_value = (1.0, 1.0, 0.08)  # stretched down the wall: streaks
        tc = nt.nodes.new('ShaderNodeTexCoord')
        nt.links.new(tc.outputs['Object'], nmap.inputs['Vector'])
        nt.links.new(nmap.outputs[0], noise.inputs['Vector'])
        streak = nt.nodes.new('ShaderNodeMapRange')
        streak.inputs['From Min'].default_value, streak.inputs['From Max'].default_value = 0.45, 0.72
        streak.inputs['To Max'].default_value = 0.6
        nt.links.new(noise.outputs['Fac'], streak.inputs['Value'])
        m1 = nt.nodes.new('ShaderNodeMix')
        m1.data_type, m1.blend_type = 'RGBA', 'MIX'
        m1.inputs[7].default_value = (0.09, 0.1, 0.06, 1)
        nt.links.new(low.outputs[0], m1.inputs['Factor'])
        nt.links.new(last, m1.inputs[6])
        m2 = nt.nodes.new('ShaderNodeMix')
        m2.data_type, m2.blend_type = 'RGBA', 'MULTIPLY'
        m2.inputs[7].default_value = (0.36, 0.35, 0.33, 1)
        nt.links.new(streak.outputs[0], m2.inputs['Factor'])
        nt.links.new(m1.outputs[2], m2.inputs[6])
        patch = nt.nodes.new('ShaderNodeTexNoise')            # big damp / lichen patches
        patch.inputs['Scale'].default_value = 0.12
        patch.inputs['Detail'].default_value = 6
        nt.links.new(tc.outputs['Object'], patch.inputs['Vector'])
        pr_ = nt.nodes.new('ShaderNodeMapRange')
        pr_.inputs['From Min'].default_value, pr_.inputs['From Max'].default_value = 0.45, 0.7
        pr_.inputs['To Max'].default_value = 0.9
        nt.links.new(patch.outputs['Fac'], pr_.inputs['Value'])
        m3 = nt.nodes.new('ShaderNodeMix')
        m3.data_type, m3.blend_type = 'RGBA', 'MULTIPLY'
        m3.inputs[7].default_value = (0.42, 0.44, 0.4, 1)
        nt.links.new(pr_.outputs[0], m3.inputs['Factor'])
        nt.links.new(m2.outputs[2], m3.inputs[6])
        last = m3.outputs[2]
    GRIME.append((m, tintn))
    nt.links.new(last, bs.inputs['Base Color'])
    if Q == 'max':
        r = nt.nodes.new('ShaderNodeTexImage')
        r.image = tex(set_name, 'Rough.jpg', True)
        if uvmap:
            nt.links.new(uvmap.outputs[0], r.inputs['Vector'])
        nt.links.new(r.outputs['Color'], bs.inputs['Roughness'])
    else:
        bs.inputs['Roughness'].default_value = 0.85 * rough
    n = nt.nodes.new('ShaderNodeTexImage')
    n.image = tex(set_name, 'nor_gl.jpg', True)
    if uvmap:
        nt.links.new(uvmap.outputs[0], n.inputs['Vector'])
    nm = nt.nodes.new('ShaderNodeNormalMap')
    nm.inputs['Strength'].default_value = normal
    nt.links.new(n.outputs['Color'], nm.inputs['Color'])
    nt.links.new(nm.outputs['Normal'], bs.inputs['Normal'])
    return m


def plain(name, rgb, rough=0.6, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes['Principled BSDF']
    bs.inputs['Base Color'].default_value = (*rgb, 1)
    bs.inputs['Roughness'].default_value = rough
    bs.inputs['Metallic'].default_value = metal
    return m


STONE = surface('Sandstone', 'sandstone_blocks_08', (0.74, 0.73, 0.69), grime=True)
STONE2 = surface('SandstoneTowers', 'sandstone_blocks_08', (0.7, 0.7, 0.67), grime=True)
VOID = plain('Shadow', (0.015, 0.014, 0.013), 0.9)
WOOD = surface('Planks', 'weathered_planks', (0.95, 0.88, 0.78))
GRASS = surface('Grass', 'aerial_grass_rock', (0.52, 0.74, 0.4), scale=1 / 7)
GRAVEL = surface('Gravel', 'sandy_gravel_02', (0.58, 0.7, 0.92), scale=1 / 2.2)
MUD = surface('Bank', 'brown_mud_leaves_01', (0.7, 0.7, 0.6), scale=1 / 3)
IRON = plain('Iron', (0.04, 0.04, 0.045), 0.5, 0.7)
WATER = plain('Water', (0.035, 0.04, 0.022), 0.12)
WATER.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value = 0.6
for m_ in (GRASS, GRAVEL, MUD):
    m_.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value = 0.15


class Mesh:
    """one object per material set; faces carry box/arc UVs in metres / tile"""
    def __init__(self, name, mats, tile=2.2):
        self.name, self.mats, self.tile = name, mats, tile
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new()

    def face(self, pts, uvs=None, mat=0):
        vs = [p if isinstance(p, bmesh.types.BMVert) else self.bm.verts.new(p) for p in pts]
        try:
            f = self.bm.faces.new(vs)
        except ValueError:
            return None
        f.material_index = mat
        if uvs is None:                                     # box projection from the face's own normal
            f.normal_update()
            ax = max(range(3), key=lambda i: abs(f.normal[i]))
            uvs = [tuple(v.co[i] for i in range(3) if i != ax) for v in vs]
        for l, t in zip(f.loops, uvs):
            l[self.uv].uv = (t[0] / self.tile, t[1] / self.tile)
        return f

    def box(self, x0, y0, z0, x1, y1, z1, mat=0):
        c = [Vector(v) for v in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                                 (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))]
        vs = [self.bm.verts.new(p) for p in c]
        for q in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            self.face([vs[i] for i in q], mat=mat)

    def finish(self, smooth=False):
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        o = bpy.data.objects.new(self.name, me)
        scene.collection.objects.link(o)
        for p in me.polygons:
            p.use_smooth = smooth
        return o


def resample(path, closed):
    """corners kept, every segment cut to CELL; returns points, arc positions and inward normals (mitred)"""
    pts, us = [], []
    segs = list(zip(path, path[1:] + ([path[0]] if closed else [])))
    u = 0.0
    for a, b in segs:
        a, b = Vector(a), Vector(b)
        n = max(1, round((b - a).length / CELL))
        for i in range(n):
            pts.append(a.lerp(b, i / n))
            us.append(u + (b - a).length * i / n)
        u += (b - a).length
    if not closed:
        pts.append(Vector(path[-1]))
        us.append(u)
    N = len(pts)
    nor = []
    for i in range(N):
        prv = pts[i - 1] if (closed or i > 0) else None
        nxt = pts[(i + 1) % N] if (closed or i < N - 1) else None
        ns = []
        for a, b in ((prv, pts[i]), (pts[i], nxt)):
            if a is not None and b is not None and (b - a).length > 1e-9:
                t = (b - a).normalized()
                ns.append(Vector((-t.y, t.x)))             # left of a CCW path = inward
        avg = sum(ns, Vector((0, 0))).normalized()
        cosh = max(0.4, min(abs(avg.dot(n)) for n in ns))
        nor.append(avg / cosh)
    return pts, us, nor, u


def slab(M, path, z0, z1, thick, hole=None, closed=True, inner_from=None, cap=True, arch=None, mat=0, depth=0.35):
    """A wall over a CCW 2D path (outer face), cells of CELL. hole(u, z) -> None | 'blind' | 'through' per cell.
    Inner face only above inner_from (towers are hollow below their roof). arch(u, z) -> (u, z) pulls hole edge
    vertices onto a curve (round arches instead of cell steps)."""
    pts, us, nor, L = resample(path, closed)
    nu = len(pts) if closed else len(pts) - 1
    nz = max(1, round((z1 - z0) / CELL))
    zs = [z0 + (z1 - z0) * j / nz for j in range(nz + 1)]
    jin = 0 if inner_from is None else max(0, min(nz, round((inner_from - z0) / CELL)))
    kind = {}
    for i in range(nu):
        for j in range(nz):
            uc = us[i] + CELL / 2
            k = hole(uc, (zs[j] + zs[j + 1]) / 2) if hole else None
            if k == 'through' and j < jin:
                k = 'blind'
            kind[i, j] = k
    VO, VI, VB = {}, {}, {}

    def at(i, j, d):
        i2 = i % len(pts) if closed else i
        p, n, u, z = pts[i2], nor[i2], us[i2] if i < len(pts) else L, zs[j]
        if arch:
            u2, z2 = arch(u, z)
            if (u2, z2) != (u, z) and any(kind.get((ii, jj)) for ii in (i - 1, i) for jj in (j - 1, j)):
                p = p + (pts[(i2 + 1) % len(pts)] - p).normalized() * (u2 - u) if closed or i2 < len(pts) - 1 else p
                z = z2
        q = p + n * d
        return Vector((q.x, q.y, z)), u

    def vert(store, i, j, d):
        key = (i % len(pts) if closed else i, j)
        if key not in store:
            co, u = at(i, j, d)
            store[key] = (M.bm.verts.new(co), u)
        return store[key]

    def uvp(v, u, z):
        return (u, z)

    for i in range(nu):
        for j in range(nz):
            k = kind[i, j]
            o = [vert(VO, i, j, 0), vert(VO, i + 1, j, 0), vert(VO, i + 1, j + 1, 0), vert(VO, i, j + 1, 0)]
            ouv = [(v[1], v[0].co.z) for v in o]
            if k is None:
                M.face([v[0] for v in o], ouv, mat)
                if j >= jin:
                    inn = [vert(VI, i, j, thick), vert(VI, i, j + 1, thick), vert(VI, i + 1, j + 1, thick), vert(VI, i + 1, j, thick)]
                    M.face([v[0] for v in inn], [(v[1], v[0].co.z) for v in inn], mat)
                continue
            d = thick if k == 'through' else depth
            store = VI if k == 'through' else VB
            edges = [((i, j), (i + 1, j), (i, j - 1)), ((i + 1, j), (i + 1, j + 1), (i + 1, j)),
                     ((i + 1, j + 1), (i, j + 1), (i, j + 1)), ((i, j + 1), (i, j), (i - 1, j))]
            for a, b, nb in edges:
                nbk = kind.get(((nb[0] % nu) if closed else nb[0], nb[1]), 'edge')
                if nb[1] < 0 or nb[1] >= nz or (not closed and (nb[0] < 0 or nb[0] >= nu)):
                    nbk = None
                if nbk == k:
                    continue
                if nbk == 'through' and k == 'blind':
                    continue
                va, vb = vert(VO, *a, 0), vert(VO, *b, 0)
                wa, wb = vert(store, *a, d), vert(store, *b, d)
                L_ = (va[0].co - vb[0].co).length
                M.face([va[0], vb[0], wb[0], wa[0]], [(0, 0), (L_, 0), (L_, d), (0, d)], mat)
            if k == 'blind':
                bk = [vert(VB, i, j, depth), vert(VB, i + 1, j, depth), vert(VB, i + 1, j + 1, depth), vert(VB, i, j + 1, depth)]
                M.face([v[0] for v in bk], [(0, 0), (1, 0), (1, 1), (0, 1)], 1)
    if cap and jin <= nz:                                   # wall top between the faces (merlon tops)
        for i in range(nu):
            if kind.get((i, nz - 1)) == 'through':
                continue
            a, b = vert(VO, i, nz, 0), vert(VO, i + 1, nz, 0)
            c, d_ = vert(VI, i + 1, nz, thick), vert(VI, i, nz, thick)
            M.face([a[0], b[0], c[0], d_[0]], None, mat)
    return pts, nor


def circle(cx, cy, r, n=None):
    n = n or max(24, round(2 * math.pi * r / CELL))
    return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def crenels(top, h=1.2, merlon=1.0, gap=0.75, phase=0.0):
    """through-holes along the top: gaps between merlons"""
    def f(u, z):
        return 'through' if z > top - h + 0.55 and ((u + phase) % (merlon + gap)) > merlon else None
    return f


def slits(rows, every, w=0.25, h=1.5, first=1.0):
    def f(u, z):
        for z0 in rows:
            if z0 <= z < z0 + h and ((u - first) % every) < w:
                return 'blind'
        return None
    return f


def windows(rows, every, w=0.75, h=1.25, first=2.0):
    def f(u, z):
        for z0 in rows:
            if z0 <= z < z0 + h and ((u - first) % every) < w:
                return 'blind'
        return None
    return f


def either(*fs):
    def f(u, z):
        for g in fs:
            k = g(u, z) if g else None
            if k:
                return k
        return None
    return f


def roof(M, path, z, inset, mat=0):
    pts, us, nor, L = resample(path, True)
    ring = [M.bm.verts.new((p.x + n.x * inset, p.y + n.y * inset, z)) for p, n in zip(pts, nor)]
    M.face(ring, None, mat)


# ---------------------------------------------------------------- the castle (front faces -Y, toward the camera)
W, D = 22.0, 20.0                                            # half sizes of the curtain square
BASE = -1.6                                                  # walls stand in the moat
WALL_H, PAR = 11.0, 1.3
castle = Mesh('Castle', [STONE, VOID])
big = Mesh('CastleTowers', [STONE2, VOID])

# curtain wall (CCW around the square) with first-floor windows, then its crenellated parapet
curtain = rect(-W, -D, W, D)
slab(castle, curtain, BASE, WALL_H, 2.0, either(windows([6.0], 9.0, first=6.5), slits([2.5], 4.5, first=3.0)),
     inner_from=BASE)
slab(castle, curtain, WALL_H, WALL_H + PAR, 0.6, crenels(WALL_H + PAR), inner_from=WALL_H)

# four round corner towers, a string course, crenels
for cx, cy in ((-W, -D), (W, -D), (W, D), (-W, D)):
    r, h = 4.6, 17.5
    ring = circle(cx, cy, r)
    face_out = math.atan2(cy, cx)

    def tower_holes(u, z, r=r, face_out=face_out):
        a = u / r
        da = (a - face_out + math.pi) % (2 * math.pi) - math.pi
        if abs(da) > 2.0:                                    # inner side faces the courtyard: plain
            return None
        if z > h - 0.65 and (u % 1.75) > 1.0:
            return 'through'
        for z0, step in ((3.0, 3.1), (7.5, 2.4), (12.0, 3.1)):
            if z0 <= z < z0 + 1.5 and (u % step) < 0.25:
                return 'blind'
        return None
    slab(big, ring, BASE, h + PAR, 0.7, tower_holes, inner_from=h)
    roof(big, ring, h, 0.7)
    slab(big, circle(cx, cy, r + 0.12, len(ring)), h - 1.35, h - 1.05, 0.12, cap=True, inner_from=h)   # string course

# side towers (east, west), postern tower (north)
for x0, y0, x1, y1, h in ((W - 0.5, -3.5, W + 3.0, 3.5, 15.5), (-W - 3.0, -3.5, -W + 0.5, 3.5, 15.5),
                          (-3.8, D - 0.5, 3.8, D + 3.4, 16.5)):
    path = rect(x0, y0, x1, y1)
    slab(castle, path, BASE, h + PAR, 0.65,
         either(crenels(h + PAR, merlon=1.0, gap=0.7), slits([3.0, 8.0], 2.6, first=1.2), windows([11.5], 3.2, first=1.5)),
         inner_from=h)
    roof(castle, path, h, 0.65)

# gatehouse: two square towers forward of the curtain, a gate block between with the arched passage and a tall
# blind arch, machicolations across the top, small corner turrets
GX = 2.2                                                     # half width of the gate block
for sx in (-1, 1):
    x0, x1 = (GX, GX + 5.8) if sx > 0 else (-GX - 5.8, -GX)
    path = rect(x0, -D - 4.2, x1, -D + 3.0)
    h = 17.0
    slab(big, path, BASE, h + PAR, 0.7,
         either(crenels(h + PAR, merlon=1.0, gap=0.7, phase=0.3), slits([2.6, 7.2, 11.8], 2.0, first=0.9),
                windows([15.2], 2.9, w=0.5, h=1.5, first=1.2)), inner_from=h)
    roof(big, path, h, 0.7)
    for tx in ((x0, x0 + 1.75) if sx < 0 else (x1 - 1.75, x1)),:
        tp = rect(tx[0], -D - 4.2, tx[1], -D - 2.45)
        slab(big, tp, h + PAR, h + PAR + 1.7, 0.35, crenels(h + PAR + 1.7, h=0.8, merlon=0.6, gap=0.5), inner_from=h + PAR)
        roof(big, tp, h + PAR + 0.6, 0.35)

ARCH_W, ARCH_SPRING, BLIND_W, BLIND_TOP = 3.0, 3.4, 4.0, 11.2
GATE_FRONT = -D - 2.6
gate_path = rect(-GX, GATE_FRONT, GX, -D + 3.0)


def gate_holes(u, z):
    x = u - GX                                               # u runs along the front face from x=-GX
    if z > 15.4 + PAR - 0.6 and (u % 1.6) > 0.95:
        return 'through'
    if abs(x) < ARCH_W / 2 and (z < ARCH_SPRING or (z - ARCH_SPRING) ** 2 + x ** 2 < (ARCH_W / 2) ** 2) and z < u + 100:
        return 'blind' if u < 2 * GX + 0.01 else None
    return None


def gate_arch(u, z):
    x = u - GX
    if z > ARCH_SPRING - 1e-6 and abs(x) <= ARCH_W / 2 + 0.3 and z < ARCH_SPRING + ARCH_W / 2 + 0.3:
        r = math.hypot(x, z - ARCH_SPRING)
        if r > 1e-6 and abs(r - ARCH_W / 2) < 0.3:
            k = (ARCH_W / 2) / r
            return GX + x * k, ARCH_SPRING + (z - ARCH_SPRING) * k
    return u, z


slab(castle, gate_path, BASE, 15.4 + PAR, 0.6, gate_holes, inner_from=15.4, arch=gate_arch, depth=5.4)
roof(castle, gate_path, 15.4, 0.6)
# tall blind arch above the gate: a recessed panel framed by an arch ring
recess = Mesh('GateRecess', [STONE, VOID])
for x0, x1 in ((-BLIND_W / 2 - 0.45, -BLIND_W / 2), (BLIND_W / 2, BLIND_W / 2 + 0.45)):
    recess.box(x0, GATE_FRONT - 0.35, 0.0, x1, GATE_FRONT, BLIND_TOP - 1.0)
for k in range(17):                                          # arch ring of voussoirs
    a0, a1 = math.pi * k / 17, math.pi * (k + 1) / 17
    ri, ro = BLIND_W / 2, BLIND_W / 2 + 0.45
    zc = BLIND_TOP - 1.0
    p = [(ri * math.cos(a0), zc + ri * math.sin(a0)), (ro * math.cos(a0), zc + ro * math.sin(a0)),
         (ro * math.cos(a1), zc + ro * math.sin(a1)), (ri * math.cos(a1), zc + ri * math.sin(a1))]
    f_ = [Vector((x, GATE_FRONT - 0.35, z)) for x, z in p]
    b_ = [Vector((x, GATE_FRONT, z)) for x, z in p]
    recess.face(f_[::-1])
    recess.face(b_)
    for i in range(4):
        recess.face([f_[i], f_[(i + 1) % 4], b_[(i + 1) % 4], b_[i]])
# machicolation: corbels and an overhanging parapet across the gate front
for i in range(7):
    x = -GX + 0.35 + i * (2 * GX - 0.7) / 6
    recess.box(x - 0.22, GATE_FRONT - 0.75, 15.2, x + 0.22, GATE_FRONT, 16.0)
recess.box(-GX, GATE_FRONT - 0.85, 14.4, GX, GATE_FRONT - 0.15, 15.0)
recess.finish()
# portcullis, half raised, and the door leaves inside the passage
port = Mesh('Portcullis', [IRON])
for i in range(9):
    x = -ARCH_W / 2 + 0.2 + i * (ARCH_W - 0.4) / 8
    port.box(x - 0.04, GATE_FRONT + 0.5, 1.6, x + 0.04, GATE_FRONT + 0.58, ARCH_SPRING + 1.4)
for z in (1.9, 2.7, 3.5, 4.3):
    port.box(-ARCH_W / 2 + 0.1, GATE_FRONT + 0.48, z, ARCH_W / 2 - 0.1, GATE_FRONT + 0.6, z + 0.08)
port.finish()
door = Mesh('Doors', [WOOD], tile=1.6)
door.box(-ARCH_W / 2, GATE_FRONT + 3.2, 0.0, ARCH_W / 2, GATE_FRONT + 3.35, ARCH_SPRING + 1.3)
door.finish()

# inner ranges: roofs peeking over the walls, and a courtyard floor
inner = Mesh('Inner', [STONE, VOID])
for x0, y0, x1, y1, h in ((-W + 2, D - 9, W - 2, D - 2, 9.0), (-W + 2, -D + 2, -W + 9, D - 2, 9.5),
                          (W - 9, -D + 2, W - 2, D - 2, 9.5)):
    p = rect(x0, y0, x1, y1)
    slab(inner, p, 0.3, h, 0.5, windows([4.0], 4.0, w=0.75, h=1.5, first=2.0))
    roof(inner, p, h, 0.0)
for cx, cy in ((-W + 4.2, -D + 4.0), (W - 4.2, -D + 4.0)):      # stair turrets rising over the curtain
    p = rect(cx - 1.4, cy - 1.4, cx + 1.4, cy + 1.4)
    slab(inner, p, 0.3, 14.6, 0.4, crenels(14.6, h=0.9, merlon=0.7, gap=0.55), inner_from=13.7)
    roof(inner, p, 13.7, 0.4)
court = Mesh('Courtyard', [GRASS], tile=6)
court.face([Vector((-W + 2, -D + 2, 0.3)), Vector((W - 2, -D + 2, 0.3)), Vector((W - 2, D - 2, 0.3)), Vector((-W + 2, D - 2, 0.3))])
court.finish()
for M_ in (castle, big, inner):
    M_.finish()

# ---------------------------------------------------------------- moat, banks, island, path
MX, MY = 50.0, 46.0                                            # moat edge (half sizes), rounded corners
WATER_Z = -0.45


def moat_d(x, y):
    """signed distance to the moat's edge, negative inside the water"""
    qx, qy = abs(x) - (MX - 10), abs(y) - (MY - 10)
    return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - 10


ISL = Vector((0, -32.0))


def height(x, y):
    d = moat_d(x, y)
    h = 0.35 + 0.25 * math.sin(x * 0.05) * math.cos(y * 0.04) + (0.02 * max(0, d - 15)) ** 1.3
    if d < 1.2:                                              # the bank meets the water at the moat's edge
        t = max(0.0, min(1.0, (1.2 - d) / 4.5))
        h = h * (1 - t) + (-2.2) * t
    di = (Vector((x, y)) - ISL).length                        # the island in front of the gate
    if di < 7.6:
        t = max(0.0, min(1.0, (7.6 - di) / 0.8))
        h = h * (1 - t) + 0.3 * t
    return h


GR = Mesh('Ground', [GRASS, GRAVEL, MUD], tile=1.0)
X0, X1, Y0, Y1, S = -170, 170, -150, 170, 1.5


def in_path(x, y):
    if -46 > y > -58 + 2.5 * math.sin(x * 0.11) and abs(x) < 15 + 2 * math.sin(y * 0.3):
        return True                                          # the gravel forecourt, edges wavy
    if y <= -55 and abs(x) < 4.2 + 0.8 * math.sin(y * 0.2) + max(0, -62 - y) * 0.15:
        return True                                          # the path back toward the visitor
    return abs(x) < 2.2 and -50 < y < -45
nx, ny = int((X1 - X0) / S), int((Y1 - Y0) / S)
grid = [[GR.bm.verts.new((X0 + i * S, Y0 + j * S, height(X0 + i * S, Y0 + j * S))) for i in range(nx + 1)] for j in range(ny + 1)]
for j in range(ny):
    for i in range(nx):
        x, y = X0 + (i + 0.5) * S, Y0 + (j + 0.5) * S
        hz = height(x, y)
        mat = 1 if in_path(x, y) else (2 if hz < 0.05 and moat_d(x, y) > -1 and (Vector((x, y)) - ISL).length > 6 else 0)
        f = GR.face([grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]],
                    [((X0 + i * S), (Y0 + j * S)), ((X0 + (i + 1) * S), (Y0 + j * S)),
                     ((X0 + (i + 1) * S), (Y0 + (j + 1) * S)), ((X0 + i * S), (Y0 + (j + 1) * S))], mat)
ground = GR.finish(smooth=True)
wm = Mesh('Water', [WATER], tile=8)
wm.face([Vector((-MX, -MY, WATER_Z)), Vector((MX, -MY, WATER_Z)), Vector((MX, MY, WATER_Z)), Vector((-MX, MY, WATER_Z))])
water = wm.finish()

# ---------------------------------------------------------------- the bridge: deck on posts, rails, gates, fences
B = Mesh('Bridge', [WOOD], tile=2.0)
BW = 1.35


def deck(y0, y1, z0, z1):
    n = int(abs(y1 - y0) / 0.32)
    for k in range(n):                                       # planks across, small gaps
        ya, yb = y0 + (y1 - y0) * k / n, y0 + (y1 - y0) * (k + 0.9) / n
        za, zb = z0 + (z1 - z0) * k / n, z0 + (z1 - z0) * (k + 0.9) / n
        B.box(-BW, min(ya, yb), min(za, zb) - 0.06, BW, max(ya, yb), max(za, zb))
    for x in (-BW + 0.15, BW - 0.15):                         # stringers
        B.box(x - 0.08, min(y0, y1), min(z0, z1) - 0.35, x + 0.08, max(y0, y1), min(z0, z1) - 0.06)
    y = y0
    while (y1 - y) * (1 if y1 > y0 else -1) > 0:              # posts into the water
        for x in (-BW + 0.15, BW - 0.15):
            B.box(x - 0.11, y - 0.11, -2.0, x + 0.11, y + 0.11, z0 - 0.06)
        y += 3.0 * (1 if y1 > y0 else -1)


def rail(y0, y1, z0):
    for x in (-BW - 0.06, BW + 0.06):
        n = max(1, round(abs(y1 - y0) / 2.0))
        for k in range(n + 1):
            y = y0 + (y1 - y0) * k / n
            B.box(x - 0.06, y - 0.06, z0 - 0.1, x + 0.06, y + 0.06, z0 + 1.05)
        B.box(x - 0.05, min(y0, y1), z0 + 0.95, x + 0.05, max(y0, y1), z0 + 1.07)
        B.box(x - 0.035, min(y0, y1), z0 + 0.5, x + 0.035, max(y0, y1), z0 + 0.58)


deck(-46.5, -38.5, 0.42, 0.42)
rail(-46.5, -38.5, 0.42)
deck(-25.5, GATE_FRONT - 0.2, 0.42, 0.42)
rail(-25.5, GATE_FRONT - 0.6, 0.42)
for sx in (-1, 1):                                             # fences along the bank with a five-bar gate each side
    x0 = sx * (BW + 0.06)
    for k in range(5):
        x = x0 + sx * 1.9 * k
        B.box(x - 0.07, -46.5 - 0.07, 0.25, x + 0.07, -46.5 + 0.07, 1.5)
    xa, xb = sorted((x0, x0 + sx * 7.6))
    B.box(xa, -46.5 - 0.04, 1.32, xb, -46.5 + 0.04, 1.42)
    B.box(xa, -46.5 - 0.03, 0.85, xb, -46.5 + 0.03, 0.92)
    ga, gb = sorted((x0, x0 + sx * 1.9))
    for z in (0.5, 0.75, 1.0, 1.25):
        B.box(ga, -46.62, z, gb, -46.56, z + 0.07)
B.finish()
isl = Mesh('IslandEdge', [MUD], tile=3)                         # stone-faced island edge
slab(isl, circle(ISL.x, ISL.y, 6.6, 64), -1.6, 0.35, 0.3, None, cap=True)
isl.finish()

# ---------------------------------------------------------------- planting (renders only)
trees = [model(n) for n in ('island_tree_01', 'island_tree_02', 'island_tree_03')]
shrubs = [model(n) for n in ('shrub_02', 'shrub_04')]
grass = model('grass_medium_01')
nettle = model('nettle_plant')
for x, y, s, t in ((-25, -47, 2.3, 1), (26, -47.5, 2.1, 2), (-27, -53, 2.6, 0), (-40, -40, 2.3, 1), (31, -44, 2.2, 2), (44, -30, 2.5, 0), (-58, -18, 2.6, 2),
                   (60, -2, 2.8, 1), (-62, 20, 2.7, 0), (58, 34, 2.6, 2), (-16, -64, 2.0, 1), (20, -66, 2.2, 0)):
    place(trees[t], (x, y, height(x, y) - 0.1), rng.uniform(0, 6.28), s)
for k in range(70):                                            # tree line behind and beside the moat
    a = rng.uniform(-0.15, math.pi + 0.15)
    rr = rng.uniform(70, 120)
    x, y = rr * math.cos(a), 10 + rr * math.sin(a) * 0.9
    place(trees[k % 3], (x, y, height(x, y) - 0.1), rng.uniform(0, 6.28), rng.uniform(2.2, 3.2))
for k in range(260):                                           # shrubs, nettles and long grass along the banks
    edge = rng.uniform(-1, 1)
    side = rng.choice((-1, 1))
    x, y = rng.uniform(-MX - 6, MX + 6), rng.uniform(-MY - 6, MY + 6)
    d = moat_d(x, y)
    if not (0.5 < d < 5) or in_path(x, y) or (abs(x) < 4 and y < -40):
        continue
    g = nettle if k % 2 else grass
    place(g, (x, y, height(x, y) - 0.05), rng.uniform(0, 6.28), rng.uniform(1.1, 1.9) * (1.2 if g is grass else 1.0))
for x, y, s in ((-8, -48.5, 1.6), (-12, -48, 1.9), (-17, -47.5, 1.5), (9, -48.6, 1.7), (13, -48, 2.0), (18, -47.2, 1.6),
                (-24, -46.5, 1.8), (24, -46.8, 1.7), (-5, -47.8, 1.2), (5.5, -47.9, 1.3)):
    place(nettle, (x, y, height(x, y) - 0.05), rng.uniform(0, 6.28), s * 1.6)              # leafy bushes along the bank
for k in range(220):                                           # long grass along the path and in the meadow
    x, y = rng.uniform(-60, 60), rng.uniform(-100, -46)
    if in_path(x, y) or moat_d(x, y) < 0.3:
        continue
    place(grass, (x, y, height(x, y) - 0.03), rng.uniform(0, 6.28), rng.uniform(1.0, 1.8))
for x, y, s, t in ((-55, -12, 2.8, 0), (57, -8, 2.9, 2), (-48, -60, 2.4, 1), (50, -64, 2.2, 0), (-70, -40, 2.6, 2), (72, -36, 2.7, 1)):
    place(trees[t], (x, y, height(x, y) - 0.1), rng.uniform(0, 6.28), s)                    # trees framing the view
for k in range(18):                                            # grass on the island
    a, rr = rng.uniform(0, 6.28), rng.uniform(1.5, 5.8)
    x, y = ISL.x + rr * math.cos(a), ISL.y + rr * math.sin(a)
    if abs(x) > 1.8:
        place(grass, (x, y, 0.32), rng.uniform(0, 6.28), rng.uniform(1.0, 1.6))

# ---------------------------------------------------------------- light, save, export, renders
el = sky('kloofendal_48d_partly_cloudy_puresky', sun_azimuth=150, strength=1.0)
sun = bpy.data.objects.new('Sun', bpy.data.lights.new('Sun', 'SUN'))
sun.data.energy, sun.data.angle = 3.2, math.radians(1.5)
az, e_ = math.radians(150), math.radians(max(el, 25))
sun.rotation_euler = Vector((math.sin(az) * math.cos(e_), math.cos(az) * math.cos(e_), math.sin(e_))).to_track_quat('Z', 'Y').to_euler()
scene.collection.objects.link(sun)
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'

blend = os.path.join(OUT, f'castle_{Q}.blend')
for img in bpy.data.images:
    if img.source == 'FILE' and img.filepath and not img.packed_file:
        try:
            img.pack()
        except RuntimeError:
            pass
bpy.ops.wm.save_as_mainfile(filepath=blend)

# export: the castle, ground, water and bridge; grime nodes unhooked so the glb carries the plain photo maps
for m, tintn in GRIME:
    bs = m.node_tree.nodes['Principled BSDF']
    m.node_tree.links.new(tintn.inputs[6].links[0].from_socket, bs.inputs['Base Color'])
bpy.ops.object.select_all(action='DESELECT')
keep = [o for o in scene.objects if o.type == 'MESH']
for o in keep:
    o.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, f'castle_{Q}.glb'), use_selection=True, export_apply=True)
bpy.ops.wm.open_mainfile(filepath=blend)
scene = bpy.context.scene

try:
    pr = bpy.context.preferences.addons['cycles'].preferences
    pr.compute_device_type = 'OPTIX'
    pr.get_devices()
    for d_ in pr.devices:
        d_.use = d_.type != 'CPU'
    scene.cycles.device = 'GPU'
except Exception as ex:
    print('GPU not set', ex)
CAMS = {'hero': ((0, -80, 1.7), (0, 0, 8.5), 21), 'aerial': ((70, -95, 48), (0, 0, 4), 30),
        'side': ((-88, -30, 6), (0, 0, 7), 35), 'gate': ((0, -40.5, 1.7), (0, -21, 7.0), 24),
        'back': ((40, 90, 12), (0, 0, 6), 30)}
for v in VIEWS:
    at, tg, lens = CAMS[v]
    look(v, at, tg, lens)
    eng = 'CYCLES' if (Q == 'max' and v == 'hero') else None
    render(os.path.join(OUT, f'{v}_{Q}.png'), 1600, 1000, samples=96 if eng else 64, engine=eng)
print('CASTLE_DONE', OUT, Q)
