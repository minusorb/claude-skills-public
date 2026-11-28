"""An original sunlit city avenue: shop fronts, recessed windows, palms, cars, signals, hills beyond.

    blender -b -P street.py -- --seed 5 --time golden|day|dusk --out out

A city only looks real close up, where the eye can check it. So this builds one crossing with
real parts (every window is a recess with glass and a frame, every palm frond a cut-out card)
and lets plain blocks, hills and haze carry the distance. Rendered with Cycles.
"""
import argparse
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from forest import Builder, bark_material, broadleaf, card_material, clump_texture, fern_texture, nodes_of  # noqa: E402
from kit import Scene, daylight, export, fuel, have, look, model, mood, peak_memory, photo, recolour, render, sky  # noqa: E402

ROAD, WALK, CROSS = 11.0, 4.5, 6.0
EXTRA = {}                                   # scanned pieces the builders may use when the asset set is on disk
LEVELS = {  # the same street at four budgets: how far real buildings reach, what gets a second level of detail, how long it renders
    'low': dict(detail=0, near=60, blocks=(0, 0, 0), clutter=False, people=0, samples=40, size=(1280, 720), sky=False),
    'medium': dict(detail=1, near=120, blocks=(4, 3, 2), clutter=True, people=0, samples=96, size=(1600, 900), sky=True),
    'high': dict(detail=2, near=180, blocks=(6, 4, 3), clutter=True, people=40, samples=128, size=(1920, 1080), sky=True),
    'max': dict(detail=3, near=220, blocks=(8, 5, 3), clutter=True, people=90, samples=192, size=(1920, 1080), sky=True),
}          # half width of the avenue, pavement width, half width of the side street
LINE = ROAD + WALK                          # where the buildings start


def parse():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument('--seed', type=int, default=5)
    p.add_argument('--time', default='day', choices=['day', 'golden', 'dawn', 'overcast', 'dusk'])
    p.add_argument('--out', default='out')
    p.add_argument('--plain', action='store_true', help='generated surfaces only, even when the photographed assets are on disk')
    p.add_argument('--quality', default='medium', choices=list(LEVELS))
    p.add_argument('--samples', type=int, default=0, help='0 = what the quality level sets')
    p.add_argument('--only', default='', help='comma-separated pictures: street,corner,drone,above')
    p.add_argument('--half', action='store_true', help='render at half size, for a quick look')
    p.add_argument('--no-export', action='store_true')
    return p.parse_args(argv)


# ---------- materials ----------
def set_any(bsdf, names, value):
    for name in names:
        if name in bsdf.inputs:
            bsdf.inputs[name].default_value = value
            return


def paint(name, colour, rough=0.6, metal=0.0, coat=0.0, emit=0.0, bump=0.0, grain=40.0, vary=0.0, patch=None):
    """A plain surface: optional clear coat, glow, and noise for unevenness in colour and relief."""
    mat, nodes, links, bsdf, out = nodes_of(name)
    bsdf.inputs['Base Color'].default_value = (*colour, 1)
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    if coat:
        set_any(bsdf, ('Coat Weight', 'Clearcoat'), coat)
    if emit:
        set_any(bsdf, ('Emission Color', 'Emission'), (*colour, 1))
        set_any(bsdf, ('Emission Strength',), emit)
    if bump or vary:
        coord = nodes.new('ShaderNodeTexCoord')
        noise = nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = grain
        noise.inputs['Detail'].default_value = 8.0
        links.new(coord.outputs['Object'], noise.inputs['Vector'])
        if vary:
            ramp = nodes.new('ShaderNodeValToRGB')
            ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.3, 0.7
            ramp.color_ramp.elements[0].color = (*[c * (1 - vary) for c in colour], 1)
            ramp.color_ramp.elements[1].color = (*[min(1.0, c * (1 + vary)) for c in colour], 1)
            tone = noise
            if patch:                                                   # unevenness in colour at its own, larger scale
                tone = nodes.new('ShaderNodeTexNoise')
                tone.inputs['Scale'].default_value = patch
                tone.inputs['Detail'].default_value = 10.0
                links.new(coord.outputs['Object'], tone.inputs['Vector'])
            links.new(tone.outputs[0], ramp.inputs[0])
            links.new(ramp.outputs[0], bsdf.inputs['Base Color'])
        if bump:
            relief = nodes.new('ShaderNodeBump')
            relief.inputs['Strength'].default_value = bump
            links.new(noise.outputs[0], relief.inputs['Height'])
            links.new(relief.outputs[0], bsdf.inputs['Normal'])
    return mat


def window_glass(name):
    """Glass you can see through: mostly clear, a mirror at a glancing angle. No refraction, so the rooms behind stay cheap to light."""
    mat, nodes, links, bsdf, out = nodes_of(name)
    nodes.remove(bsdf)
    clear, shine, mix, fres, add = (nodes.new(kind) for kind in ('ShaderNodeBsdfTransparent', 'ShaderNodeBsdfGlossy', 'ShaderNodeMixShader', 'ShaderNodeFresnel', 'ShaderNodeMath'))
    clear.inputs['Color'].default_value = (0.72, 0.78, 0.76, 1)
    shine.inputs['Roughness'].default_value = 0.02
    fres.inputs['IOR'].default_value = 1.6
    add.operation, add.use_clamp = 'ADD', True
    add.inputs[1].default_value = 0.14
    links.new(fres.outputs[0], add.inputs[0])
    links.new(add.outputs[0], mix.inputs[0])
    links.new(clear.outputs[0], mix.inputs[1])
    links.new(shine.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs['Surface'])
    return mat


def cracked(mat, wet=False):
    """Fine cracks and an uneven sheen over a road surface that paint() made; wet leaves patches that mirror the sky."""
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    base = bsdf.inputs['Base Color'].links[0].from_socket
    coord, warp, bend, cells, edge, mix = (nodes.new(kind) for kind in ('ShaderNodeTexCoord', 'ShaderNodeTexNoise', 'ShaderNodeMixRGB', 'ShaderNodeTexVoronoi', 'ShaderNodeMath', 'ShaderNodeMixRGB'))
    warp.inputs['Scale'].default_value = 0.9
    bend.blend_type = 'ADD'
    bend.inputs[0].default_value = 0.9
    cells.feature = 'DISTANCE_TO_EDGE'
    cells.inputs['Scale'].default_value = 0.3
    links.new(coord.outputs['Object'], warp.inputs['Vector'])
    links.new(coord.outputs['Object'], bend.inputs[1])
    links.new(warp.outputs['Color'], bend.inputs[2])
    links.new(bend.outputs[0], cells.inputs['Vector'])
    edge.operation = 'LESS_THAN'
    edge.inputs[1].default_value = 0.0045
    links.new(cells.outputs['Distance'], edge.inputs[0])
    mix.inputs[2].default_value = (0.035, 0.035, 0.04, 1)
    faint = nodes.new('ShaderNodeMath')
    faint.operation = 'MULTIPLY'
    faint.inputs[1].default_value = 0.75
    links.new(edge.outputs[0], faint.inputs[0])
    links.new(faint.outputs[0], mix.inputs[0])
    links.new(base, mix.inputs[1])
    links.new(mix.outputs[0], bsdf.inputs['Base Color'])
    sheen, ramp = nodes.new('ShaderNodeTexNoise'), nodes.new('ShaderNodeMapRange')
    sheen.inputs['Scale'].default_value = 0.12
    links.new(coord.outputs['Object'], sheen.inputs['Vector'])
    for key, value in (('From Min', 0.35), ('From Max', 0.65), ('To Min', 0.34 if wet else 0.55), ('To Max', 0.9)):
        ramp.inputs[key].default_value = value
    links.new(sheen.outputs[0], ramp.inputs[0])
    links.new(ramp.outputs[0], bsdf.inputs['Roughness'])


def courses(name, a, b, mortar, scale, width=0.5, row=0.25, gap=0.02, offset=0.5, rough=0.85, bump=0.6):
    """Brick, paving slabs or a grid of windows: the brick pattern over the face's own metre coordinates."""
    mat, nodes, links, bsdf, out = nodes_of(name)
    coord = nodes.new('ShaderNodeTexCoord')
    brick = nodes.new('ShaderNodeTexBrick')
    brick.offset = offset
    for key, value in (('Color1', (*a, 1)), ('Color2', (*b, 1)), ('Mortar', (*mortar, 1)), ('Scale', scale), ('Mortar Size', gap), ('Brick Width', width), ('Row Height', row)):
        brick.inputs[key].default_value = value
    links.new(coord.outputs['UV'], brick.inputs['Vector'])
    links.new(brick.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = rough
    if bump:
        relief = nodes.new('ShaderNodeBump')
        relief.inputs['Strength'].default_value = bump
        relief.invert = True                                            # the mortar is the low part
        links.new(brick.outputs['Fac'], relief.inputs['Height'])
        links.new(relief.outputs[0], bsdf.inputs['Normal'])
    return mat


# ---------- walls ----------
class Wall:
    """One face of a building, drawn in its own coordinates: a along the wall, h up, d into it."""

    def __init__(self, b, p, u):
        self.b, self.p, self.u, self.n = b, p, u, (u[1], -u[0])

    def pt(self, a, h, d=0.0):
        return (self.p[0] + self.u[0] * a - self.n[0] * d, self.p[1] + self.u[1] * a - self.n[1] * d, h)

    def q(self, a0, a1, h0, h1, mat=0, d=0.0):
        if a1 - a0 < 1e-4 or h1 - h0 < 1e-4:
            return
        self.b.quad([self.pt(a0, h0, d), self.pt(a1, h0, d), self.pt(a1, h1, d), self.pt(a0, h1, d)], mat, ((a0, h0), (a1, h0), (a1, h1), (a0, h1)))

    def slab(self, a0, a1, h0, h1, d0, d1, mat, back=False):
        """A block standing out of (d0 < 0) or set into the wall."""
        self.q(a0, a1, h0, h1, mat, d0)
        if back:
            self.q(a0, a1, h0, h1, mat, d1)
        for a in (a0, a1):
            self.b.quad([self.pt(a, h0, d0), self.pt(a, h0, d1), self.pt(a, h1, d1), self.pt(a, h1, d0)], mat)
        for h in (h0, h1):
            self.b.quad([self.pt(a0, h, d0), self.pt(a1, h, d0), self.pt(a1, h, d1), self.pt(a0, h, d1)], mat)

    def window(self, a0, h0, w, h, sill, head, side, depth=0.2, bars=(1, 1), wall=0, glass=2):
        """A cell of wall with a real opening: reveals, a sill, glass set back, and a frame."""
        x0, x1, z0, z1 = a0 + side, a0 + w - side, h0 + sill, h0 + head
        self.q(a0, x0, h0, h0 + h, wall)
        self.q(x1, a0 + w, h0, h0 + h, wall)
        self.q(x0, x1, h0, z0, wall)
        self.q(x0, x1, z1, h0 + h, wall)
        for a in (x0, x1):
            self.b.quad([self.pt(a, z0), self.pt(a, z0, depth), self.pt(a, z1, depth), self.pt(a, z1)], 1)
        for z in (z0, z1):
            self.b.quad([self.pt(x0, z), self.pt(x1, z), self.pt(x1, z, depth), self.pt(x0, z, depth)], 1)
        self.q(x0, x1, z0, z1, glass, depth)
        t = 0.035
        for k in range(1, bars[0] + 1):
            m = x0 + (x1 - x0) * k / (bars[0] + 1)
            self.slab(m - t, m + t, z0, z1, depth - 0.04, depth, 3)
        for k in range(1, bars[1] + 1):
            m = z0 + (z1 - z0) * k / (bars[1] + 1)
            self.slab(x0, x1, m - t, m + t, depth - 0.04, depth, 3)
        for a in (x0, x1 - 2 * t):
            self.slab(a, a + 2 * t, z0, z1, depth - 0.05, depth, 3)
        self.slab(x0, x1, z1 - 2 * t, z1, depth - 0.05, depth, 3)
        self.slab(x0 - 0.08, x1 + 0.08, z0 - 0.09, z0, -0.07, depth, 1)


def building(rng, name, x0, y0, x1, y1, floors, mats, fronts, shop=True, balconies=False, labels=None, ink=0, escape=False, detail=1):
    """A block with shops below, rows of recessed windows above, a cornice, and plant on the roof.
    mats: wall, trim, glass, frame, awning, sign, roof, metal, lit glass, clear glass, shelves, curtain, shop light, room, lit room.
    detail 0 leaves out pipes and clutter; 2 and up put rooms, curtains and a facade style behind and around the windows."""
    rng = random.Random(rng.random())                                  # its own dice: the street layout stays the same at every level
    style = rng.choice(['plain', 'pilaster', 'surround', 'base']) if detail >= 2 else 'plain'
    b = Builder()
    ground, storey, bay = 4.3, 3.3, 3.5
    top = 0.15 + ground + floors * storey
    sides = {'S': ((x0, y0), (1, 0), x1 - x0), 'E': ((x1, y0), (0, 1), y1 - y0), 'N': ((x1, y1), (-1, 0), x1 - x0), 'W': ((x0, y1), (0, -1), y1 - y0)}
    for key, (p, u, length) in sides.items():
        w = Wall(b, p, u)
        if key not in fronts:
            w.q(0, length, 0.0, top + 1.0)
            continue
        count = max(1, int(length // bay))
        edge = (length - count * bay) / 2
        w.q(0, edge, 0.0, top)
        w.q(length - edge, length, 0.0, top)
        w.q(edge, length - edge, 0.0, 0.15, 1)
        door = rng.randrange(count)
        for k in range(count):
            a = edge + k * bay
            if shop:                                                   # a shop front: tall glass, a sign band, sometimes an awning
                pane = 9 if detail >= 2 else (8 if rng.random() < 0.2 else 2)
                w.window(a, 0.15, bay, ground, 0.45 if k != door else 0.02, 3.1, 0.22, 0.14, (2 if k != door else 1, 0), wall=1 if style == 'base' else 0, glass=pane)
                if detail >= 2:                                        # a room behind the glass: shelves, a lit ceiling, a floor, a counter
                    deep = 3.4
                    b.quad([w.pt(a, 0.15, deep), w.pt(a + bay, 0.15, deep), w.pt(a + bay, 3.3, deep), w.pt(a, 3.3, deep)], 10, ((a, 0), (a + bay, 0), (a + bay, 3.15), (a, 3.15)))
                    b.quad([w.pt(a, 0.17, 0.15), w.pt(a + bay, 0.17, 0.15), w.pt(a + bay, 0.17, deep), w.pt(a, 0.17, deep)], 13)
                    b.quad([w.pt(a, 3.3, 0.15), w.pt(a + bay, 3.3, 0.15), w.pt(a + bay, 3.3, deep), w.pt(a, 3.3, deep)], 13)
                    b.quad([w.pt(a + 0.5, 3.28, 0.9), w.pt(a + bay - 0.5, 3.28, 0.9), w.pt(a + bay - 0.5, 3.28, 1.5), w.pt(a + 0.5, 3.28, 1.5)], 12)
                    b.quad([w.pt(a, 0.15, 0.15), w.pt(a, 0.15, deep), w.pt(a, 3.3, deep), w.pt(a, 3.3, 0.15)], 13)
                    if k != door and rng.random() < 0.7:
                        w.slab(a + 0.5, a + bay - 0.5, 0.17, rng.uniform(0.8, 1.2), 0.7, 1.4, 10, back=True)
                if EXTRA.get('shutter') and k != door and rng.random() < 0.14:      # shut for the day
                    blind = EXTRA['shutter_tagged' if rng.random() < 0.5 else 'shutter'].copy()
                    blind.location, blind.rotation_euler, blind.scale = w.pt(a + bay / 2, 0.6, 0.02), (0, 0, math.atan2(u[1], u[0])), (1.45, 1.0, 1.36)
                    bpy.context.scene.collection.objects.link(blind)
                if rng.random() < 0.75:
                    w.slab(a + 0.25, a + bay - 0.25, 3.3, 3.95, -0.12, 0.0, 5)
                    if labels is not None and detail >= 1:
                        labels.append((w.pt(a + bay / 2, 3.625, 0.135 * -1), math.atan2(u[1], u[0]), ink))
                if rng.random() < 0.55:
                    out = rng.uniform(1.1, 1.6)
                    b.quad([w.pt(a + 0.15, 3.15), w.pt(a + bay - 0.15, 3.15), w.pt(a + bay - 0.15, 2.62, -out), w.pt(a + 0.15, 2.62, -out)], 4)
                    b.quad([w.pt(a + 0.15, 2.62, -out), w.pt(a + bay - 0.15, 2.62, -out), w.pt(a + bay - 0.15, 2.4, -out), w.pt(a + 0.15, 2.4, -out)], 4)
            else:
                w.window(a, 0.15, bay, ground, 1.0, 3.0, 0.8, 0.2)
            for f in range(floors):
                h0 = 0.15 + ground + f * storey
                side = rng.choice([0.65, 0.75, 0.9]) if k % 2 else 0.75
                w.window(a, h0, bay, storey, 0.95, 2.6, side, 0.2, glass=9 if detail >= 2 else (8 if rng.random() < 0.1 else 2))
                xl, xr, zl, zh = a + side, a + bay - side, h0 + 0.95, h0 + 2.6
                if detail >= 2:                                        # behind the glass: a dim room, now and then lit, and curtains
                    b.quad([w.pt(xl - 0.3, zl - 0.2, 1.3), w.pt(xr + 0.3, zl - 0.2, 1.3), w.pt(xr + 0.3, zh + 0.2, 1.3), w.pt(xl - 0.3, zh + 0.2, 1.3)], 14 if rng.random() < 0.08 else 13)
                    drawn, cw = rng.random(), (xr - xl) * rng.uniform(0.2, 0.42)
                    if drawn < 0.6:
                        w.q(xl, xl + cw, zl, zh, 11, 0.3)
                    if 0.25 < drawn < 0.75:
                        w.q(xr - cw, xr, zl, zh, 11, 0.3)
                if style == 'surround':                                # a lintel and jambs standing out around the opening
                    w.slab(xl - 0.14, xr + 0.14, zh, zh + 0.2, -0.07, 0.0, 1)
                    for e in (xl - 0.14, xr):
                        w.slab(e, e + 0.14, zl, zh, -0.05, 0.0, 1)
                if rng.random() < 0.3 and detail >= 1:                 # a blind half drawn
                    w.q(a + 0.8, a + bay - 0.8, h0 + 2.6 - rng.uniform(0.4, 1.2), h0 + 2.56, 1, 0.17)
                if balconies and k % 2 == 0:
                    w.slab(a + 0.3, a + bay - 0.3, h0 - 0.12, h0 + 0.02, -1.0, 0.0, 1)
                    w.slab(a + 0.3, a + bay - 0.3, h0 + 0.02, h0 + 0.95, -1.0, -0.94, 7)
                elif rng.random() < 0.12 and detail >= 1:              # an air-conditioner under the window
                    w.slab(a + bay / 2 - 0.4, a + bay / 2 + 0.4, h0 + 0.3, h0 + 0.8, -0.35, 0.0, 7)
            w.slab(a - 0.02, a + bay + 0.02, 0.15 + ground - 0.18, 0.15 + ground + 0.06, -0.1, 0.0, 1)
            if style == 'pilaster':
                w.slab(a - 0.16, a + 0.16, 0.15 + ground, top - 0.05, -0.09, 0.0, 1)
        if style == 'pilaster':
            w.slab(length - edge - 0.16, length - edge + 0.16, 0.15 + ground, top - 0.05, -0.09, 0.0, 1)
        if detail >= 3:                                                 # a row of small blocks under the cornice
            i = 0.2
            while i < length - 0.3:
                w.slab(i, i + 0.22, top - 0.28, top - 0.05, -0.2, 0.0, 1)
                i += 0.6
        if edge > 0.25 and detail >= 1:                                 # a drainpipe down each end
            for a in (edge * 0.5, length - edge * 0.5):
                b.tube([w.pt(a, 0.15, -0.07), w.pt(a, top, -0.07)], [0.05, 0.05], 6, 7)
        if escape and count >= 2 and floors >= 2 and detail >= 1:                      # a fire escape: landings, rails, stairs zigzagging down
            a = edge + (count // 2) * bay
            for f in range(floors):
                h = 0.15 + ground + f * storey + 0.8
                w.slab(a - 0.3, a + bay + 0.3, h, h + 0.06, -1.05, 0.0, 7)
                for hr in (h + 0.55, h + 1.05):
                    b.tube([w.pt(a - 0.3, hr, -1.05), w.pt(a + bay + 0.3, hr, -1.05)], [0.02, 0.02], 4, 7)
                    for end in (a - 0.3, a + bay + 0.3):
                        b.tube([w.pt(end, hr, -1.05), w.pt(end, hr, 0.0)], [0.02, 0.02], 4, 7)
                i = a - 0.3
                while i <= a + bay + 0.31:
                    b.tube([w.pt(i, h, -1.05), w.pt(i, h + 1.05, -1.05)], [0.012, 0.012], 4, 7)
                    i += 0.3
                lo, hi = (a + 0.2, a + bay - 0.2) if f % 2 else (a + bay - 0.2, a + 0.2)
                below = h - storey + 0.06 if f else 2.9                 # the lowest flight stops above head height
                for dd in (-0.45, -0.95):
                    b.tube([w.pt(lo, below, dd), w.pt(hi, h, dd)], [0.025, 0.025], 4, 7)
                for s in range(1, 10):
                    aa, hh = lo + (hi - lo) * s / 10, below + (h - below) * s / 10
                    b.quad([w.pt(aa - 0.1, hh, -0.45), w.pt(aa + 0.1, hh, -0.45), w.pt(aa + 0.1, hh, -0.95), w.pt(aa - 0.1, hh, -0.95)], 7)
        w.slab(0, length, top - 0.05, top + 0.38, -0.32, 0.0, 1)        # cornice
        w.slab(0, length, top + 0.38, top + 1.0, -0.06, 0.25, 0)        # parapet
    b.quad([(x0, y0, top + 0.5), (x1, y0, top + 0.5), (x1, y1, top + 0.5), (x0, y1, top + 0.5)], 6)
    for _ in range(rng.randint(2, 5)):                                 # plant on the roof
        cx, cy, s, h = rng.uniform(x0 + 2, x1 - 2), rng.uniform(y0 + 2, y1 - 2), rng.uniform(1.0, 2.4), rng.uniform(0.9, 1.8)
        w = Wall(b, (cx - s / 2, cy - s / 2), (1, 0))
        w.slab(0, s, top + 0.5, top + 0.5 + h, 0.0, -s, 7, back=True)
    if rng.random() < 0.45 and detail >= 1:                            # a water tank on legs, and a mast
        cx, cy, z = rng.uniform(x0 + 3, x1 - 3), rng.uniform(y0 + 3, y1 - 3), top + 0.5
        for dx, dy in ((-0.7, -0.7), (0.7, -0.7), (0.7, 0.7), (-0.7, 0.7)):
            b.tube([(cx + dx, cy + dy, z), (cx + dx, cy + dy, z + 1.6)], [0.06, 0.06], 4, 7)
        b.tube([(cx, cy, z + 1.6), (cx, cy, z + 1.62), (cx, cy, z + 3.8), (cx, cy, z + 4.5), (cx, cy, z + 4.51)], [0.0, 1.15, 1.15, 0.1, 0.0], 14, 1)
        b.tube([(cx + 2, cy, z), (cx + 2, cy, z + rng.uniform(3, 6))], [0.04, 0.02], 4, 7)
    return b.object(name, mats, link=True)


def plain_block(b, x0, y0, x1, y1, height, mat):
    """A distant building: a plain ground floor, whole rows of windows as a pattern, then a solid band and a
    parapet standing above the roof. The pattern is fitted to the wall, so no window is cut by an edge."""
    cell = 1.0 / 0.31                                                   # one window of the pattern, in metres
    mat = 3 if mat == 2 else mat                                        # 2 is the roof surface, never a wall
    solid = 5 + (mat if mat < 2 else mat - 1)                           # the same wall colour without windows
    foot = min(4.2, height * 0.3)
    rows = max(1, int((height - foot - 1.0) / cell))
    top = foot + rows * cell
    for (px, py), (ux, uy), length in (((x0, y0), (1, 0), x1 - x0), ((x1, y0), (0, 1), y1 - y0), ((x1, y1), (-1, 0), x1 - x0), ((x0, y1), (0, -1), y1 - y0)):
        w = Wall(b, (px, py), (ux, uy))
        cols = max(1, round(length / cell))
        w.q(0, length, 0.0, foot, solid)
        b.quad([w.pt(0, foot), w.pt(length, foot), w.pt(length, top), w.pt(0, top)], mat, ((0, 0), (cols * cell, 0), (cols * cell, rows * cell), (0, rows * cell)))
        w.q(0, length, top, height + 1.1, solid)
        w.q(0, length, height, height + 1.1, solid, 0.3)                # the parapet's inner face
        b.quad([w.pt(0, height + 1.1), w.pt(length, height + 1.1), w.pt(length, height + 1.1, 0.3), w.pt(0, height + 1.1, 0.3)], solid)
    b.quad([(x0, y0, height), (x1, y0, height), (x1, y1, height), (x0, y1, height)], 2)


# ---------- things in the street ----------
def box(b, x0, x1, y0, y1, z0, z1, mat):
    c = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        b.quad([c[i] for i in f], mat)


def rounded(obj, levels=2, sharp=()):
    """Weld a cage's corners and round it off by subdivision; returns the finished mesh.
    sharp: (set of corner points, crease) pairs for the edges that should stay crisp."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if sharp:
        layer = bm.edges.layers.float.get('crease_edge') or bm.edges.layers.float.new('crease_edge')
        for points, value in sharp:
            for edge in bm.edges:
                if all(tuple(round(c, 3) for c in v.co) in points for v in edge.verts):
                    edge[layer] = value
    bm.to_mesh(obj.data)
    bm.free()
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new('Round', 'SUBSURF')
    mod.levels = mod.render_levels = levels
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.context.scene.collection.objects.unlink(obj)
    return mesh


BODIES = {  # x, shoulder height, roof height, half width: from the tail to the nose
    'hatch': [(-1.95, 0.85, 0.88, 0.66), (-1.87, 1.0, 1.25, 0.86), (-1.55, 1.02, 1.5, 0.92), (-0.4, 1.02, 1.52, 0.93), (0.5, 1.02, 1.5, 0.93),
              (1.1, 1.0, 1.05, 0.93), (1.65, 0.93, 0.96, 0.9), (2.0, 0.84, 0.86, 0.84), (2.1, 0.7, 0.72, 0.64)],
    'van': [(-2.45, 0.9, 0.95, 0.72), (-2.38, 1.1, 1.85, 0.9), (-2.2, 1.12, 1.95, 0.98), (0.6, 1.12, 1.97, 0.98), (1.35, 1.1, 1.15, 0.98),
            (1.95, 1.02, 1.05, 0.95), (2.38, 0.9, 0.92, 0.88), (2.48, 0.75, 0.77, 0.68)],
    'saloon': [(-2.32, 0.8, 0.83, 0.66), (-2.24, 0.93, 0.96, 0.86), (-1.7, 0.99, 1.02, 0.92), (-1.25, 1.0, 1.04, 0.93), (-0.75, 1.0, 1.41, 0.93),
               (0.6, 1.0, 1.43, 0.93), (1.2, 0.98, 1.02, 0.93), (1.8, 0.93, 0.96, 0.9), (2.24, 0.84, 0.86, 0.84), (2.34, 0.7, 0.72, 0.64)],
    'estate': [(-2.34, 0.85, 0.88, 0.68), (-2.26, 1.02, 1.3, 0.88), (-1.9, 1.06, 1.62, 0.95), (-0.6, 1.08, 1.7, 0.96), (0.45, 1.08, 1.7, 0.96),
               (1.15, 1.05, 1.1, 0.96), (1.8, 1.0, 1.03, 0.93), (2.26, 0.9, 0.92, 0.86), (2.36, 0.74, 0.76, 0.66)],
    'coupe': [(-2.2, 0.78, 0.8, 0.66), (-2.12, 0.9, 0.93, 0.88), (-1.5, 0.94, 0.98, 0.94), (-0.7, 0.95, 1.27, 0.95), (0.35, 0.95, 1.29, 0.95),
              (1.0, 0.92, 0.96, 0.95), (1.7, 0.86, 0.88, 0.92), (2.2, 0.76, 0.78, 0.84), (2.3, 0.62, 0.64, 0.64)],
}


def cabin_of(kind):
    """Where the rear screen starts, where the cabin starts and ends, and where the windscreen meets the bonnet."""
    st = BODIES[kind]
    inside = [zr - zs > 0.2 for _, zs, zr, _ in st]
    first, last = inside.index(True), len(inside) - 1 - inside[::-1].index(True)
    return st[max(first - 1, 0)][0], st[first][0], st[last][0], st[min(last + 1, len(st) - 1)][0]


def seams_of(kind):
    """Door edges along the car: front of the front door, between the doors, back of the rear door."""
    rear, c0, c1, front = cabin_of(kind)
    st = BODIES[kind]                                                   # both outer seams clear the wheel arches
    return [min(front - 0.05, st[-1][0] - 1.52), (c0 + c1) / 2 + 0.1, max(c0 - 0.2, st[0][0] + 1.48)]


def car_paint(name, colour, seams):
    """Lacquer with the door seams and the dark lower cladding drawn in from the car's own coordinates."""
    mat, nodes, links, bsdf, out = nodes_of(name)
    set_any(bsdf, ('Coat Weight', 'Clearcoat'), 1.0)
    coord, split = nodes.new('ShaderNodeTexCoord'), nodes.new('ShaderNodeSeparateXYZ')
    links.new(coord.outputs['Object'], split.inputs[0])

    def calc(op, a, b=0.0):
        node = nodes.new('ShaderNodeMath')
        node.operation = op
        for slot, value in ((0, a), (1, b)):
            if isinstance(value, (int, float)):
                node.inputs[slot].default_value = value
            else:
                links.new(value, node.inputs[slot])
        return node.outputs[0]

    line = None
    for x0 in seams:
        hit = calc('LESS_THAN', calc('ABSOLUTE', calc('SUBTRACT', split.outputs['X'], x0)), 0.007)
        line = hit if line is None else calc('MAXIMUM', line, hit)
    line = calc('MULTIPLY', line, calc('LESS_THAN', split.outputs['Z'], 0.96))
    dark = calc('MAXIMUM', line, calc('LESS_THAN', split.outputs['Z'], 0.36))
    mix = nodes.new('ShaderNodeMixRGB')
    mix.inputs[1].default_value = (*colour, 1)
    mix.inputs[2].default_value = (0.02, 0.02, 0.022, 1)
    links.new(dark, mix.inputs[0])
    links.new(mix.outputs[0], bsdf.inputs['Base Color'])
    links.new(calc('ADD', calc('MULTIPLY', dark, 0.45), 0.2), bsdf.inputs['Roughness'])
    links.new(calc('SUBTRACT', 0.6, calc('MULTIPLY', dark, 0.6)), bsdf.inputs['Metallic'])
    return mat


def car(rng, name, kind, mats, detail=True):
    """A car: a cage lofted through cross-sections and rounded off, then wheels, arches and lamps.
    Nose toward +x. mats: paint, glass, tyre, chrome, head lamp, tail lamp, dark, plate."""
    b = Builder()
    stations = BODIES[kind]
    rings, cabin = [], []
    for x, zs, zr, w in stations:
        inside = zr - zs > 0.2
        cabin.append(inside)
        t = w * (0.72 if inside else 0.84)
        zb = 0.2 if abs(x) < 2.1 else 0.34
        left = [(x, -w * 0.88, zb), (x, -w, 0.52), (x, -w * 0.97, zs), (x, -t, zr)]
        rings.append(left + [(p[0], -p[1], p[2]) for p in reversed(left)])
    for k in range(len(rings) - 1):
        ra, rb, ca, cb = rings[k], rings[k + 1], cabin[k], cabin[k + 1]
        for j in range(8):
            j2 = (j + 1) % 8
            mat = 6 if j == 7 else 1 if (j in (2, 4) and ca and cb) or (j == 3 and ca != cb) else 0      # the sloping ends stay body colour: pillars
            b.quad([ra[j], rb[j], rb[j2], ra[j2]], mat)
    for ring, inside in ((rings[0], cabin[0]), (rings[-1], cabin[-1])):
        b.quad([ring[0], ring[1], ring[6], ring[7]], 0)
        b.quad([ring[1], ring[2], ring[5], ring[6]], 0)
        b.quad([ring[2], ring[3], ring[4], ring[5]], 1 if inside else 0)
    corner = lambda picks: {tuple(round(c, 3) for c in ring[k]) for ring in rings for k in picks}
    body = rounded(b.object(name + 'Cage', mats), 2, ((corner((2, 5)), 0.55), (corner((0, 7)), 0.8), (corner((3, 4)), 0.35)))

    d = Builder()
    nose, tail = stations[-1][0], stations[0][0]
    rear, c0, c1, front = cabin_of(kind)
    first = cabin.index(True)
    zs, zr, w = stations[first][1], stations[first][2], stations[first][3]
    seams, o = seams_of(kind), w - 0.93                                                                               # wider bodies carry their wheels further out
    for x in (tail + 1.0, nose - 1.04):                                                                                # axles well inside the overhangs
        for s in (-1, 1):
            at = lambda v: (x, s * (v + o), 0.33)
            d.tube([at(0.84), at(0.905), at(0.906)], [0.42, 0.42, 0.0], 20, 6)                                         # the arch
            d.tube([at(0.7), at(0.72), at(0.915), at(0.932), at(0.934)], [0.29, 0.335, 0.335, 0.3, 0.215], 20, 2)
            if not detail:
                d.tube([at(0.925), at(0.94), at(0.942)], [0.215, 0.19, 0.0], 12, 3)                                    # a plain bright disc
                continue
            d.tube([at(0.899), at(0.9), at(0.925)], [0.0, 0.15, 0.175], 12, 6)                                         # the dish behind the spokes
            d.tube([at(0.925), at(0.938), at(0.94)], [0.175, 0.2, 0.215], 20, 3)                                       # the rim's lip
            d.tube([at(0.93), at(0.948), at(0.949)], [0.05, 0.04, 0.0], 8, 3)                                          # hub
            for k in range(5):                                                                                         # spokes
                ang = k * 1.2566 + x
                ca, sa = math.cos(ang), math.sin(ang)
                px, pz, y = -sa * 0.032, ca * 0.032, s * (0.936 + o)
                d.quad([(x + px, y, 0.33 + pz), (x - px, y, 0.33 - pz), (x + ca * 0.19 - px * 0.7, y, 0.33 + sa * 0.19 - pz * 0.7), (x + ca * 0.19 + px * 0.7, y, 0.33 + sa * 0.19 + pz * 0.7)], 3)
    for s in (-1, 1):
        y0, y1 = sorted((s * 0.3, s * 0.66))
        box(d, nose - 0.22, nose - 0.05, y0, y1, 0.62, 0.72, 4)
        box(d, tail + 0.03, tail + 0.17, y0, y1, 0.74, 0.86, 5)
        if not detail:
            continue
        ya, yb = sorted((s * w * 0.94, s * (w * 0.94 + 0.13)))                                                          # mirror
        box(d, front - 0.24, front - 0.14, ya, yb, zs + 0.0, zs + 0.085, 6)
        ya, yb = sorted((s * w * 0.9, s * w * 0.965))                                                                   # door handles
        for x0 in seams[1:]:
            box(d, x0 + 0.1, x0 + 0.28, ya, yb, 0.86, 0.89, 3)
        xm = seams[1]                                                                                                  # the pillar between the doors
        d.quad([(xm - 0.05, s * (w * 0.97 + 0.004), zs + 0.02), (xm + 0.05, s * (w * 0.97 + 0.004), zs + 0.02),
                (xm + 0.05, s * (w * 0.72 + 0.012), zr - 0.04), (xm - 0.05, s * (w * 0.72 + 0.012), zr - 0.04)], 6)
    if detail:
        box(d, tail + 0.02, tail + 0.1, -0.5, 0.5, 0.8, 0.84, 5)                                                      # light bar
        box(d, nose - 0.12, nose - 0.02, -0.4, 0.4, 0.4, 0.55, 6)                                                      # grille
        box(d, tail - 0.005, tail + 0.08, -0.26, 0.26, 0.5, 0.62, 7)                                                   # plates
        box(d, nose - 0.06, nose + 0.012, -0.26, 0.26, 0.6, 0.71, 7)
    details = d.object(name + 'Parts', mats)
    bm = bmesh.new()
    bm.from_mesh(body)
    bm.from_mesh(details.data)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if not mesh.materials:
        for mat in mats:
            mesh.materials.append(mat)
    mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    return bpy.data.objects.new(name, mesh)


def palm(rng, name, bark, frond, dead):
    b = Builder()
    height = rng.uniform(11, 17)
    lean = rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05)
    path, radii = [], []
    for k in range(13):
        t = k / 12
        path.append((lean[0] * height * t * t, lean[1] * height * t * t, height * t))
        radii.append((0.26 - 0.1 * t) * (1.07 if k % 2 else 0.97) + (0.12 if k == 0 else 0))
    b.tube(path, radii, 10, 0)
    cx, cy, cz = path[-1]
    for k in range(rng.randint(15, 19)):                                # fronds: arching strips, sides hanging below the rib
        az, rise = k * 2.4 + rng.uniform(-0.2, 0.2), rng.uniform(-0.5, 1.0)
        length, w = rng.uniform(3.0, 4.2), 0.55
        dx, dy = math.cos(az), math.sin(az)
        mat = 2 if rise < -0.3 else 1
        ribs = []
        for i in range(6):
            t = i / 5
            ribs.append((cx + dx * length * t, cy + dy * length * t, cz + 0.2 + rise * length * 0.4 * t - 1.5 * length * 0.4 * t * t, t))
        for (ax, ay, az_, ta), (bx, by, bz, tb) in zip(ribs, ribs[1:]):
            for side, (u0, u1) in ((1, (0.5, 0.0)), (-1, (0.5, 1.0))):
                ex, ey = -dy * w * side, dx * w * side
                b.quad([(ax, ay, az_), (bx, by, bz), (bx + ex, by + ey, bz - 0.22), (ax + ex, ay + ey, az_ - 0.22)], mat, ((u0, ta), (u0, tb), (u1, tb), (u1, ta)))
    return b.object(name, [bark, frond, dead])


def street_light(b, x, y, toward, metal, lamp):
    b.tube([(x, y, 0.15), (x, y, 8.6), (x + toward * 0.5, y, 9.2), (x + toward * 2.4, y, 9.3)], [0.11, 0.08, 0.07, 0.06], 8, metal)
    Wall(b, (x + toward * 2.0 - 0.35, y - 0.16), (1, 0)).slab(0, 0.8, 9.14, 9.26, 0.0, -0.32, lamp, back=True)


def person(rng, name, mats):
    """A walker for the middle distance: limbs in mid-stride, no face. Facing +x. mats: skin, top, trousers, shoes, hair."""
    b = Builder()
    stride = rng.uniform(0.14, 0.3)
    for s, ph in ((-1, 1), (1, -1)):
        y = s * 0.09
        ankle = (ph * stride, y, 0.1)
        b.tube([(0.0, y, 0.93), (ph * stride * 0.55, y, 0.52), ankle], [0.085, 0.06, 0.045], 8, 2)
        box(b, ankle[0] - 0.07, ankle[0] + 0.18, y - 0.05, y + 0.05, 0.0, 0.1, 3)
        elbow = (-ph * stride * 0.4, s * 0.235, 1.15)
        b.tube([(0.0, s * 0.2, 1.43), elbow], [0.052, 0.042], 8, 1)
        b.tube([elbow, (-ph * stride * 0.7 + 0.04, s * 0.22, 0.9), (-ph * stride * 0.7 + 0.05, s * 0.22, 0.82)], [0.04, 0.032, 0.03], 8, 0)
    b.tube([(0, 0, 0.86), (0, 0, 1.0), (0, 0, 1.2), (0, 0, 1.4), (0, 0, 1.47), (0, 0, 1.54)], [0.15, 0.155, 0.14, 0.17, 0.09, 0.05], 10, 1)
    b.tube([(0.01, 0, 1.52), (0.01, 0, 1.57), (0.015, 0, 1.64), (0.01, 0, 1.71), (0.0, 0, 1.755), (0.0, 0, 1.76)], [0.05, 0.085, 0.1, 0.09, 0.05, 0.0], 10, 0)
    b.tube([(-0.012, 0, 1.655), (-0.012, 0, 1.72), (-0.005, 0, 1.768), (0.0, 0, 1.775)], [0.104, 0.098, 0.055, 0.0], 10, 4)
    return b.object(name, mats)


def signal(b, x, y, toward_x, face, state, metal, dark, lights):
    """A traffic signal on a mast arm reaching over the road; face -1 shows its lamps to the south."""
    b.tube([(x, y, 0.15), (x, y, 6.4)], [0.13, 0.1], 8, metal)
    b.tube([(x, y, 6.1), (x + toward_x * 7.5, y, 6.4)], [0.08, 0.06], 8, metal)
    for ax in (3.4, 7.0):
        hx = x + toward_x * ax
        Wall(b, (hx - 0.18, y - 0.18), (1, 0)).slab(0, 0.36, 5.1, 6.2, 0.0, -0.36, dark, back=True)
        for i in range(3):
            z = 5.95 - i * 0.34
            b.tube([(hx, y + face * 0.185, z), (hx, y + face * 0.22, z), (hx, y + face * 0.221, z)], [0.11, 0.11, 0.0], 12, lights[i] if i == state else dark)


def pole_line(b, xs, y, wood, dark):
    """Timber poles with a crossarm, and wires sagging from one to the next."""
    for k, x in enumerate(xs):
        b.tube([(x, y, 0.15), (x, y, 10.6)], [0.16, 0.11], 8, wood)
        box(b, x - 0.06, x + 0.06, y - 1.1, y + 1.1, 9.6, 9.74, wood)
        if k:
            x0 = xs[k - 1]
            for off in (-0.95, -0.32, 0.32, 0.95):
                path = [(x0 + (x - x0) * i / 10, y + off, 9.8 - 0.8 * 4 * (i / 10) * (1 - i / 10)) for i in range(11)]
                b.tube(path, [0.016] * 11, 4, dark)


def label(text, at, turn, size, mat, font=None):
    curve = bpy.data.curves.new('Label', 'FONT')
    curve.body, curve.size, curve.align_x, curve.align_y, curve.extrude = text, size, 'CENTER', 'CENTER', 0.012
    if font:
        curve.font = font
    curve.materials.append(mat)
    obj = bpy.data.objects.new('Label', curve)
    obj.location, obj.rotation_euler = at, (math.pi / 2, 0, turn)
    bpy.context.scene.collection.objects.link(obj)


def clouds(rng, cover=0.5):
    """Thin streaks of cloud over the physical sky, so it is not one flat tone."""
    tree = bpy.context.scene.world.node_tree
    nodes, links = tree.nodes, tree.links
    sky = next((n for n in nodes if n.type == 'TEX_SKY'), None)
    back = next((n for n in nodes if n.type == 'BACKGROUND'), None)
    if not sky or not back or not back.inputs[0].is_linked:
        return
    coord, mapping, noise, ramp = (nodes.new(kind) for kind in ('ShaderNodeTexCoord', 'ShaderNodeMapping', 'ShaderNodeTexNoise', 'ShaderNodeValToRGB'))
    mapping.inputs['Scale'].default_value = (1.0, 2.2, 7.0)             # stretched flat, and along one direction
    mapping.inputs['Location'].default_value = (rng.uniform(0, 50), rng.uniform(0, 50), 0.0)
    mapping.inputs['Rotation'].default_value = (0.0, 0.0, rng.uniform(0, 3.14))
    for key, value in (('Scale', 2.2), ('Detail', 9.0), ('Roughness', 0.62), ('Distortion', 0.7)):
        if key in noise.inputs:
            noise.inputs[key].default_value = value
    ramp.color_ramp.elements[0].position = 0.62 - cover * 0.2
    ramp.color_ramp.elements[1].position = 0.82 - cover * 0.2
    pale = nodes.new('ShaderNodeHueSaturation')
    pale.inputs['Saturation'].default_value = 0.2
    pale.inputs['Value'].default_value = 3.0
    mix = nodes.new('ShaderNodeMixRGB')
    links.new(coord.outputs['Generated'], mapping.inputs['Vector'])
    links.new(mapping.outputs[0], noise.inputs['Vector'])
    links.new(noise.outputs[0], ramp.inputs[0])
    links.new(sky.outputs[0], pale.inputs['Color'])
    links.new(ramp.outputs[0], mix.inputs[0])
    links.new(sky.outputs[0], mix.inputs[1])
    links.new(pale.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], back.inputs[0])


NAMES = ['LUCKY DONUTS', 'PALM LAUNDRY', 'MERCADO SOL', 'OCEAN PAWN', 'TACOS EL REY', 'VISTA LIQUOR', 'SUNRISE NAILS', 'ZERO RECORDS', 'CAFE ALBA',
         'DELTA SMOKE', 'ROYAL BARBER', '24HR MARKET', 'GOLD & LOAN', 'NOODLE BAR', 'LA PERLA BAKERY', 'PHARMACY', 'BOOKS', 'HOTEL MIRA', 'AUTO PARTS',
         'PIZZA NOVA', 'FLORES', 'TATTOO', 'VIDEO PALACE', 'DISCOUNT MART', 'COIN WASH', 'THRIFT', 'SURF & SKATE', 'BURGERS']


def main():
    a = parse()
    Q = LEVELS[a.quality]
    real = Q['detail'] >= 1 and not a.plain and have('textures', 'plastered_wall') and have('hdris', 'kloppenheim_06_puresky')

    def proto(name, pick=None, key=None, base=1.0, spin=0.0):
        """One stand-in for a scanned model; place() copies it. base scales it, spin turns it to face +x."""
        obj = bpy.data.objects.new(name, None)
        obj.instance_type, obj.instance_collection = 'COLLECTION', model(name, pick, key)
        obj['base'], obj['spin'] = base, spin
        return obj

    sc = Scene(a.seed)
    R = sc.rng
    scene = bpy.context.scene
    link = scene.collection.objects.link

    # ---------- materials ----------
    glass = paint('Glass', (0.012, 0.018, 0.024), 0.03, coat=1.0)
    frame = paint('Frame', (0.07, 0.07, 0.075), 0.4, 0.8)
    trim = paint('Trim', (0.72, 0.7, 0.64), 0.8, bump=0.25, grain=90, vary=0.08)
    roof = paint('Roof', (0.2, 0.2, 0.2), 0.95, bump=0.5, grain=120, vary=0.2)
    metal = paint('Metal', (0.45, 0.46, 0.47), 0.4, 0.9)
    dark = paint('Dark', (0.02, 0.02, 0.022), 0.5)
    tyre = paint('Tyre', (0.015, 0.015, 0.015), 0.9, bump=0.3, grain=300)
    chrome = paint('Chrome', (0.8, 0.8, 0.82), 0.12, 1.0)
    night = a.time == 'dusk'
    lamp = paint('Lamp', (1.0, 0.92, 0.75), 0.3, emit=12.0 if night else 0.6)
    head = paint('Head', (0.9, 0.9, 0.86), 0.08, 0.7, coat=1.0, emit=3.0 if night else 0.0)
    tail = paint('Tail', (0.55, 0.015, 0.015), 0.15, coat=1.0, emit=2.0 if night else 0.25)
    plate = paint('Plate', (0.85, 0.85, 0.8), 0.5)
    tar = paint('Tar', (0.045, 0.045, 0.05), 0.55, bump=0.3, grain=90)
    wood = paint('Wood', (0.16, 0.11, 0.07), 0.9, bump=0.6, grain=30, vary=0.25)
    ink = [paint('InkDark', (0.03, 0.03, 0.035), 0.5), paint('InkLight', (0.92, 0.9, 0.84), 0.5, emit=1.5 if night else 0.0)]
    lit = paint('GlassLit', (0.012, 0.018, 0.024), 0.03, coat=1.0)
    lit_bsdf = next(n for n in lit.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    set_any(lit_bsdf, ('Emission Color', 'Emission'), (1.0, 0.72, 0.42, 1))
    set_any(lit_bsdf, ('Emission Strength',), 3.0 if night else 0.12)
    clear = window_glass('GlassClear')
    shelves = [courses(f'Shelf{k}', c1, c2, (0.16, 0.13, 0.1), 1.0, 0.25, 0.4, 0.035, 0.5, 0.6, 0.0)
               for k, (c1, c2) in enumerate([((0.7, 0.18, 0.12), (0.85, 0.7, 0.2)), ((0.15, 0.4, 0.6), (0.8, 0.8, 0.75)), ((0.3, 0.55, 0.25), (0.75, 0.4, 0.15))])]
    curtains = [paint(f'Curtain{k}', c, 0.9) for k, c in enumerate([(0.8, 0.78, 0.7), (0.55, 0.2, 0.18), (0.25, 0.35, 0.45), (0.7, 0.6, 0.4)])]
    shop_light = paint('ShopLight', (1.0, 0.9, 0.75), 0.5, emit=14.0 if night else 9.0)
    room = paint('Room', (0.12, 0.1, 0.085), 0.9)
    room_lit = paint('RoomLit', (1.0, 0.7, 0.4), 0.9, emit=2.5 if night else 0.8)
    inner = lambda dice: [clear, dice.choice(shelves), dice.choice(curtains), shop_light, room, room_lit]
    fonts = []
    for file in ('impact.ttf', 'arialbd.ttf', 'georgiab.ttf', 'bahnschrift.ttf', 'timesbd.ttf'):
        try:
            fonts.append(bpy.data.fonts.load(os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts', file)))
        except Exception:
            pass
    lights = [paint('Red', (1.0, 0.05, 0.03), 0.3, emit=9.0), paint('Amber', (1.0, 0.55, 0.05), 0.3, emit=9.0), paint('Green', (0.05, 1.0, 0.35), 0.3, emit=9.0)]
    walls = [
        paint('Stucco0', (0.86, 0.8, 0.68), 0.9, bump=0.35, grain=70, vary=0.13, patch=0.7),
        paint('Stucco1', (0.78, 0.5, 0.4), 0.9, bump=0.35, grain=70, vary=0.13, patch=0.7),
        paint('Stucco2', (0.55, 0.68, 0.7), 0.9, bump=0.35, grain=70, vary=0.13, patch=0.7),
        paint('Stucco3', (0.9, 0.88, 0.84), 0.9, bump=0.35, grain=70, vary=0.1, patch=0.7),
        courses('Brick0', (0.42, 0.17, 0.11), (0.5, 0.24, 0.16), (0.6, 0.57, 0.52), 4.2),
        courses('Brick1', (0.55, 0.42, 0.3), (0.62, 0.5, 0.38), (0.66, 0.63, 0.58), 4.2),
    ]
    first_brick = 4
    if real:                                                            # photographs of plaster, brick and concrete, tinted and dirtied
        tints = [(0.8, 0.7, 0.55), (0.78, 0.5, 0.42), (0.5, 0.63, 0.66), (0.82, 0.8, 0.74), (0.76, 0.66, 0.4), (0.6, 0.68, 0.56)]
        bases = ['plastered_wall', 'beige_wall_001', 'plastered_wall', 'beige_wall_001', 'plastered_wall', 'beige_wall_001']
        walls = [photo(f'Wall{k}', bases[k], 2.4, tint=t, dirt=0.55) for k, t in enumerate(tints)]
        walls += [photo('WallGrey', 'grey_plaster', 2.4, tint=(0.62, 0.62, 0.6), dirt=0.5), photo('WallWeathered', 'red_plaster_weathered', 2.4, dirt=0.35)]
        first_brick = len(walls)
        walls += [photo('BrickA', 'red_brick_03', 1.6, dirt=0.5), photo('BrickB', 'brick_wall_001', 1.6, dirt=0.5), photo('BrickC', 'brick_4', 1.6, dirt=0.5)]
        trim = photo('Trim', 'concrete_wall_008', 2.0, tint=(0.8, 0.78, 0.72), dirt=0.6)
        roof = photo('Roof', 'gravel_concrete_03', 3.0, tint=(0.7, 0.7, 0.7), paint=False)
    awnings = [paint(f'Awning{k}', c, 0.85) for k, c in enumerate([(0.55, 0.08, 0.07), (0.08, 0.25, 0.2), (0.1, 0.16, 0.38), (0.8, 0.62, 0.2), (0.75, 0.74, 0.7)])]
    signs = [paint(f'Sign{k}', c, 0.5, emit=0.5 if night else 0.0) for k, c in enumerate([(0.9, 0.85, 0.7), (0.1, 0.35, 0.55), (0.75, 0.2, 0.15), (0.15, 0.15, 0.16), (0.2, 0.5, 0.35)])]
    asphalt = paint('Asphalt', (0.1, 0.1, 0.105), 0.8, bump=0.5, grain=70, vary=0.4, patch=0.5)
    if real:
        asphalt = photo('Asphalt', 'asphalt_02', 5.0, vary=0.22)
    elif Q['detail'] >= 2:
        cracked(asphalt, wet=Q['detail'] >= 3)
    line_white, line_yellow = paint('LineWhite', (0.8, 0.8, 0.76), 0.6, bump=0.3, grain=200, vary=0.12), paint('LineYellow', (0.8, 0.6, 0.1), 0.6, bump=0.3, grain=200, vary=0.12)
    paving = courses('Paving', (0.5, 0.49, 0.46), (0.56, 0.55, 0.52), (0.3, 0.3, 0.29), 0.5, 0.5, 0.5, 0.012, 0.0, 0.85, 0.5)
    kerb = paint('Kerb', (0.55, 0.54, 0.51), 0.85, bump=0.3, grain=80, vary=0.1)
    far_walls = [courses(f'Far{k}', g, [c * 0.8 for c in g], w, 0.31, 1.0, 1.0, 0.22, 0.0, 0.25, 0.0)
                 for k, (w, g) in enumerate([((0.66, 0.6, 0.5), (0.05, 0.07, 0.09)), ((0.5, 0.36, 0.3), (0.04, 0.06, 0.08)), ((0.42, 0.41, 0.4), (0.03, 0.045, 0.06)), ((0.2, 0.23, 0.27), (0.05, 0.09, 0.12))])]
    if real:
        paving = photo('Paving', 'concrete_tiles_02', 2.0, dirt=0.3)
        kerb = photo('Kerb', 'concrete_floor_worn_001', 1.5, dirt=0.4)
    hill = paint('Hill', (0.2, 0.19, 0.11), 0.95, vary=0.4, grain=0.012)
    soil = paint('Planting', (0.1, 0.19, 0.05), 0.9, bump=0.8, grain=45, vary=0.45, patch=3.0)
    if real:                                                            # a paved median: painted grass reads as a carpet next to photographed surfaces
        soil = photo('Median', 'concrete_floor_worn_001', 1.5, tint=(0.5, 0.48, 0.44), dirt=0.3)

    # ---------- ground ----------
    g = Builder()
    flat = lambda x0, y0, x1, y1, z, mat: g.quad([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], mat, ((x0, y0), (x1, y0), (x1, y1), (x0, y1)))
    flat(-ROAD, -160, ROAD, 620, 0.0, 0)
    flat(-260, -CROSS, 260, CROSS, 0.001, 0)
    for sx in (-1, 1):
        for sy in (-1, 1):                                              # pavements and their kerbs, cut at the crossing
            x0, x1 = sorted((sx * ROAD, sx * LINE))
            y0, y1 = sorted((sy * CROSS, sy * (620 if sy > 0 else 160)))
            flat(x0, y0, x1, y1, 0.15, 3)
            xa, xb = sorted((sx * LINE, sx * 260))
            ya, yb = sorted((sy * CROSS, sy * (CROSS + WALK)))
            flat(xa, ya, xb, yb, 0.15, 3)
            ex = sx * ROAD
            g.quad([(ex, y0, 0.0), (ex, y1, 0.0), (ex, y1, 0.15), (ex, y0, 0.15)], 4)
            ey = sy * CROSS
            g.quad([(sx * ROAD, ey, 0.0), (sx * 260, ey, 0.0), (sx * 260, ey, 0.15), (sx * ROAD, ey, 0.15)], 4)
    for sy in (-1, 1):                                                  # the median, with soil for its palms
        y0, y1 = sorted((sy * (CROSS + 9), sy * (600 if sy > 0 else 150)))
        w = Wall(g, (-1.0, y0), (0, 1))
        w.slab(0, y1 - y0, 0.0, 0.18, 0.0, -2.0, 4, back=True)
        flat(-0.75, y0 + 0.25, 0.75, y1 - 0.25, 0.185, 5)
        for x in (-4.9, 4.9):                                           # lane lines, broken
            y = y0
            while y < y1 - 3:
                flat(x - 0.07, y, x + 0.07, y + 3.0, 0.004, 1)
                y += 9.0
        for x in (-8.55, 8.55):                                         # the parking lane, solid
            flat(x - 0.05, y0, x + 0.05, y1, 0.004, 1)
        for x in (-1.25, 1.25):
            flat(x - 0.07, y0, x + 0.07, y1, 0.004, 2)
        ya, yb = sorted((sy * (CROSS + 0.5), sy * (CROSS + 3.3)))        # zebra
        x = -ROAD + 0.6
        while x < ROAD - 0.6:
            flat(x, ya, x + 0.55, yb, 0.004, 1)
            x += 1.15
        stop = sy * (CROSS + 4.6)                                       # stop line for the lanes that arrive here
        xa, xb = (-ROAD, -1.3) if sy > 0 else (1.3, ROAD)
        flat(xa, stop - 0.2, xb, stop + 0.2, 0.004, 1)
    for sx in (-1, 1):
        y = -CROSS + 0.5
        while y < CROSS - 0.5:
            xa, xb = sorted((sx * (ROAD + 0.5), sx * (ROAD + 3.3)))
            flat(xa, y, xb, y + 0.55, 0.005, 1)
            y += 1.15
    link(g.object('Ground', [asphalt, line_white, line_yellow, paving, kerb, soil]))

    # ---------- buildings along the avenue ----------
    def row(sx, y, end, step_dir):
        k = 0
        while (y < end) if step_dir > 0 else (y > end):
            width = R.uniform(15, 27)
            y0, y1 = sorted((y, y + step_dir * width))
            x0, x1 = sorted((sx * LINE, sx * (LINE + R.uniform(16, 22))))
            near = abs((y0 + y1) / 2) < Q['near']
            L = random.Random(R.random())
            if near:
                floors = L.choice([1, 2, 2, 3, 3, 4, 5, 7])
                sign = L.randrange(len(signs))
                wall = L.randrange(len(walls))
                bal = floors >= 4 and L.random() < 0.5
                mats = [walls[wall], trim, glass, frame, L.choice(awnings), signs[sign], roof, metal, lit] + inner(L)
                fronts = {'E' if sx < 0 else 'W'} | ({'S'} if abs(y0 - CROSS - WALK) < 0.1 or y0 < -100 else set()) | ({'N'} if abs(y1 + CROSS + WALK) < 0.1 else set())
                building(L, f'Building{sx}{k}{int(y)}', x0, y0, x1, y1, floors, mats, fronts | {'S', 'N'} if floors > 3 else fronts, True, bal, labels, 0 if sign == 0 else 1, escape=wall >= first_brick and floors >= 2 and not bal, detail=Q['detail'])
                if floors <= 2 and L.random() < 0.6:
                    top, cy, bx = 0.65 + 4.3 + floors * 3.3, (y0 + y1) / 2, (x0 + x1) / 2 - 4
                    board = Wall(boards, (bx, cy), (1, 0))
                    board.slab(0, 8, top + 2.4, top + 6.0, 0.0, 0.25, sign + 1, back=True)
                    for pa in (1.5, 6.5):
                        boards.tube([(bx + pa, cy + 0.3, top), (bx + pa, cy + 0.3, top + 5.0)], [0.14, 0.14], 8, 0)
                    if Q['detail']:
                        labels.append((board.pt(4, top + 4.2, -0.03), 0.0, 0 if sign == 0 else 1, 7.0, 1.5))
            else:
                plain_block(far, x0, y0, x1, y1, L.uniform(8, 30), L.randrange(4))
            y += step_dir * (width + (0.0 if R.random() < 0.8 else R.uniform(3, 7)))
            k += 1

    far = Builder()
    boards = Builder()
    labels = []
    far_mats = far_walls[:2] + [roof] + far_walls[2:]
    far_mats += [paint(f'FarSolid{k}', c, 0.8, bump=0.3, grain=30, vary=0.1, patch=0.2) for k, c in enumerate([(0.66, 0.6, 0.5), (0.5, 0.36, 0.3), (0.42, 0.41, 0.4), (0.2, 0.23, 0.27)])]
    for sx in (-1, 1):
        row(sx, CROSS + WALK, 420, 1)
        row(sx, -CROSS - WALK, -150, -1)
    def block(x0, y0, x1, y1, height, mat, near, shop):
        """Close enough to be looked at: a real building. Further off: a plain block with a window pattern."""
        L = random.Random(R.random())
        if not near:
            plain_block(far, x0, y0, x1, y1, height, mat)
            return
        sign, wall = L.randrange(len(signs)), L.randrange(len(walls))
        floors = max(1, min(9, round((height - 4.5) / 3.3)))
        mats = [walls[wall], trim, glass, frame, L.choice(awnings), signs[sign], roof, metal, lit] + inner(L)
        building(L, f'Block{len(bpy.data.objects)}', x0, y0, x1, y1, floors, mats, {'S', 'E', 'N', 'W'}, shop, floors >= 4 and L.random() < 0.4,
                 labels if shop else None, 0 if sign == 0 else 1, escape=wall >= first_brick and floors >= 2, detail=Q['detail'])

    for sx in (-1, 1):                                                  # the cross street and the blocks behind
        for k in range(26):
            x = sx * (LINE + 26 + k * 24 + R.uniform(0, 6))
            for sy in (-1, 1):
                d = R.uniform(14, 22)
                ya, yb = sorted((sy * (CROSS + WALK), sy * (CROSS + WALK + d)))
                xa, xb = sorted((x, x + sx * R.uniform(14, 21)))
                block(xa, ya, xb, yb, R.uniform(7, 24), R.choice([0, 1, 3, 4]), k < Q['blocks'][0], True)
            for depth in range(1, 9):
                yb0 = CROSS + WALK + 30 + depth * 46 + R.uniform(-6, 6)
                xa, xb = sorted((x, x + sx * R.uniform(14, 22)))
                block(xa, yb0, xb, yb0 + R.uniform(16, 30), R.uniform(7, 28) + (R.uniform(20, 90) if R.random() < 0.08 else 0), R.choice([0, 1, 3, 4]), k < Q['blocks'][1] and depth <= Q['blocks'][2], False)
    for _ in range(26):                                                 # a cluster of towers far up the avenue
        cx, cy = R.uniform(-260, -40), R.uniform(520, 760)
        s = R.uniform(22, 40)
        th, tm = R.uniform(70, 230), R.choice([3, 4])
        plain_block(far, cx, cy, cx + s, cy + s, th, tm)
        if Q['detail'] >= 2:                                            # setbacks and a mast, so the skyline is not a row of boxes
            plain_block(far, cx + s * 0.18, cy + s * 0.18, cx + s * 0.82, cy + s * 0.82, th + s * 0.9, tm)
            plain_block(far, cx + s * 0.38, cy + s * 0.38, cx + s * 0.62, cy + s * 0.62, th + s * 1.5, tm)
            far.tube([(cx + s / 2, cy + s / 2, th + s * 1.5), (cx + s / 2, cy + s / 2, th + s * 1.5 + 30)], [0.5, 0.15], 6, 2)
    link(far.object('Far', far_mats))
    link(boards.object('Boards', [metal] + signs))
    T = random.Random(a.seed * 7 + 1)
    for item in labels:
        at, turn, which = item[:3]
        width, cap = item[3:] if len(item) > 3 else (2.7, 0.42)
        text = T.choice(NAMES)
        label(text, at, turn, min(cap, width / (0.62 * len(text))), ink[which], T.choice(fonts) if fonts else None)

    # ---------- hills at the end of the view ----------
    ridge = sc.fbm(128, 3.0)
    h = Builder()
    n, x0, x1, y0, y1 = 127, -3200, 3200, 1500, 5200
    grid = [[(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * j / n, (0.2 + ridge[j, i]) * 620 * min(1.0, j / 22) ** 1.4) for i in range(n + 1)] for j in range(n + 1)]
    for j in range(n):
        for i in range(n):
            h.quad([grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]], 0)
    link(bpy.data.objects.new('Hills', rounded(h.object('HillsCage', [hill]), 2)))
    base = Builder()
    base.quad([(-5000, -600, -0.02), (5000, -600, -0.02), (5000, 5400, -0.02), (-5000, 5400, -0.02)], 0)
    link(base.object('Land', [paint('Land', (0.2, 0.19, 0.16), 0.95, vary=0.2, grain=0.05)]))

    # ---------- palms, trees, cars, lights ----------
    bark = bark_material('PalmBark', (0.24, 0.19, 0.14), (0.56, 0.49, 0.4), 26.0, moss=(0.3, 0.25, 0.18))
    frond = card_material('Frond', fern_texture(R, pairs=46), 0.4)
    dead = card_material('FrondDead', fern_texture(R, pairs=46) * np.array((2.6, 0.9, 0.9, 1.0), np.float32), 0.2)
    palms = [palm(R, f'Palm{k}', bark, frond, dead) for k in range(4)]
    leaves = card_material('StreetLeaves', clump_texture(R, tone=(0.12, 0.27, 0.07)), 0.4)
    tree_bark = bark_material('TreeBark', (0.09, 0.075, 0.06), (0.3, 0.26, 0.21), 14.0)
    trees = [broadleaf(R, R.uniform(7, 10), f'StreetTree{k}', tree_bark, leaves, 22) for k in range(2)]
    if real:
        make = proto                                                    # place() names its argument proto, so keep the maker under another name
        trees = [make('island_tree_02', base=2.3), make('island_tree_02', base=1.8)]
        hydrant = make('fire_hydrant', lambda n: not n.endswith('_aged'), 'clean')
        can = make('metal_trash_can', lambda n: n in ('metal_trash_can', 'metal_trash_can_handle_left', 'metal_trash_can_handle_right'), 'clean')
        bag, bench, chalk, cart = make('trashbag'), make('painted_wooden_bench', base=1.45), make('standing_chalkboard_01', base=0.8), make('CoffeeCart_01')
        lamp_post, manhole = make('street_lamp_01', base=1.15), make('water_manhole_cover', base=1.15)
        boxes = [make('utility_box_01'), make('utility_box_02')]
        covered = make('covered_car', spin=-1.5708)
        EXTRA['shutter'] = make('rollershutter_window_01', lambda n: n == 'rollershutter_window_01', 'clean')
        EXTRA['shutter_tagged'] = make('rollershutter_window_01', lambda n: n.endswith('graffiti'), 'tagged')

    cams = [(4.9, -47.0), (-12.6, -31.0), (-4.0, -88.0)]

    def place(proto, x, y, z=0.15, turn=None, scale=1.0, clear=0.0):                 # noqa: F811 (the argument is one stand-in)
        if any((x - cx) ** 2 + (y - cy) ** 2 < clear * clear for cx, cy in cams):
            return
        obj = proto.copy()
        obj.location = (x, y, z)
        obj.rotation_euler = (0, 0, (R.uniform(0, 6.283) if turn is None else turn) + proto.get('spin', 0.0))
        size = scale * proto.get('base', 1.0)
        obj.scale = (size, size, size)
        link(obj)

    y = -140.0
    while y < 600:
        if abs(y) > CROSS + 6:
            place(R.choice(palms), R.uniform(-0.2, 0.2), y, 0.18, scale=R.uniform(0.85, 1.1), clear=12)
            for sx in (-1, 1):
                if R.random() < 0.7:
                    place(R.choice(palms) if R.random() < 0.6 else R.choice(trees), sx * (ROAD + 1.1), y + R.uniform(3, 9), 0.15, scale=R.uniform(0.75, 1.0), clear=20)
        y += R.uniform(13, 18)

    colours = [(0.5, 0.03, 0.03), (0.75, 0.76, 0.78), (0.02, 0.02, 0.025), (0.05, 0.12, 0.32), (0.8, 0.78, 0.7), (0.3, 0.32, 0.34), (0.72, 0.5, 0.08), (0.1, 0.25, 0.2), (0.9, 0.9, 0.9)]
    kinds = ['saloon', 'estate', 'coupe'] + (['hatch', 'van'] if Q['detail'] >= 2 else [])
    if Q['detail'] >= 2:
        colours += [(0.45, 0.47, 0.5), (0.12, 0.3, 0.45), (0.55, 0.1, 0.25), (0.92, 0.75, 0.1), (0.85, 0.85, 0.83), (0.06, 0.07, 0.09)]
    cars = [car(R, f'Car{k}', kinds[k % len(kinds)],
                [car_paint(f'CarPaint{k}', c, seams_of(kinds[k % len(kinds)])) if Q['detail'] else paint(f'CarPaint{k}', c, 0.2, 0.6, coat=1.0), glass, tyre, chrome, head, tail, dark, plate],
                Q['detail'] >= 1) for k, c in enumerate(colours)]
    bus = None
    if real and have('fuel', 'Prius_Hybrid'):                           # real car models instead of the generated ones

        def ride(name, length, hue=0.5, value=1.0):
            group = fuel(name)
            for obj in group.objects:                                   # lacquer, not chalk
                for mat in obj.data.materials:
                    lacquer = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if mat else None
                    if lacquer:
                        lacquer.inputs['Roughness'].default_value = 0.24
                        set_any(lacquer, ('Coat Weight', 'Clearcoat'), 0.5)
            if hue != 0.5 or value != 1.0:
                group = recolour(group, hue, value)
            obj = bpy.data.objects.new(name, None)
            obj.instance_type, obj.instance_collection = 'COLLECTION', group
            obj['base'], obj['spin'] = length / max(group['size'][0], group['size'][1]), 1.5708      # the files face -y; the street wants +x
            return obj

        cars = [ride('Hatchback', 4.0), ride('Hatchback_blue', 4.0), ride('Hatchback_red', 4.0), ride('Hatchback_red', 4.0, 0.62), ride('Hatchback_red', 4.0, 0.8),
                ride('Hatchback', 4.0, value=0.3), ride('Prius_Hybrid', 4.55), ride('Prius_Hybrid', 4.55, value=0.22), ride('Prius_Hybrid', 4.55, value=0.55),
                ride('SUV', 4.9), ride('SUV', 4.9, value=0.4), ride('Pickup', 5.4)]
        bus = ride('Bus', 12.0)
    pick = lambda: cars[int(R.random() * len(cars))]
    f = Builder()
    y = -130.0
    while y < 380:                                                      # parked along both kerbs, a meter beside each bay
        if abs(y) > CROSS + 12:
            for sx in (-1, 1):
                if R.random() < 0.6:
                    hidden = R.random() < 0.08
                    place(covered if hidden and real else pick(), sx * (ROAD - 1.2), y + R.uniform(-0.3, 0.3), 0.0, 1.5708 * sx + R.uniform(-0.03, 0.03), clear=14 if bus else 17)
                mx = sx * (ROAD + 0.45)
                if Q['clutter'] and all((mx - cx) ** 2 + (y + 3.1 - cy) ** 2 > 49 for cx, cy in cams):
                    f.tube([(mx, y + 3.1, 0.15), (mx, y + 3.1, 1.15)], [0.03, 0.03], 6, 0)
                    box(f, mx - 0.07, mx + 0.07, y + 3.04, y + 3.16, 1.15, 1.4, 1)
        y += 6.3
    for lane, heading in ((3.1, 1.5708), (6.7, 1.5708), (-3.1, -1.5708), (-6.7, -1.5708)):
        y = -120.0 + R.uniform(0, 30)
        while y < 420:
            if abs(y) > CROSS + 22 and not (-58 < y < -38 and lane > 0):
                long = R.random() < 0.1
                place(bus if long and bus else pick(), lane, y, 0.0, heading, clear=12 if bus else 24)
            y += R.uniform(20, 55)
        side = 1 if lane > 0 else -1                                    # waiting at the red light
        for k in range(R.randint(1, 2)):
            place(pick(), lane, -side * (CROSS + 7.4 + k * 6.0), 0.0, heading)

    real_people = real and have('fuel', 'Walking_person')
    if Q['people'] or real_people:                                      # walkers on both pavements and on the crossings
        D = random.Random(a.seed + 77)
        skins = [paint(f'Skin{k}', c, 0.6) for k, c in enumerate([(0.75, 0.55, 0.42), (0.5, 0.33, 0.22), (0.3, 0.19, 0.13), (0.85, 0.66, 0.55)])]
        hairs = [paint(f'Hair{k}', c, 0.7) for k, c in enumerate([(0.03, 0.025, 0.02), (0.2, 0.12, 0.06), (0.5, 0.4, 0.25)])]
        shoe = paint('Shoe', (0.03, 0.03, 0.03), 0.6)
        tops = [(0.8, 0.8, 0.78), (0.1, 0.12, 0.2), (0.6, 0.12, 0.1), (0.15, 0.35, 0.3), (0.85, 0.7, 0.2), (0.3, 0.3, 0.32), (0.2, 0.3, 0.55), (0.75, 0.4, 0.5)]
        legs = [(0.08, 0.1, 0.18), (0.05, 0.05, 0.06), (0.4, 0.35, 0.28), (0.25, 0.27, 0.3)]
        walkers = [person(D, f'Person{k}', [D.choice(skins), paint(f'Top{k}', D.choice(tops), 0.85), paint(f'Legs{k}', D.choice(legs), 0.85), shoe, D.choice(hairs)]) for k in range(12)]
        if real_people:                                                 # clothed figures; their clothes recoloured so the crowd is not clones

            def walker(name, height, hue=0.5, value=1.0):
                group = fuel(name)
                if hue != 0.5 or value != 1.0:
                    group = recolour(group, hue, value, only=('tshirt', 'jeans', 'suit', 'shoes'))
                obj = bpy.data.objects.new(name, None)
                obj.instance_type, obj.instance_collection = 'COLLECTION', group
                obj['base'], obj['spin'] = height / group['size'][2], 1.5708
                return obj

            walkers = [walker(name, height, hue, value) for name, height in (('Walking_person', 1.78), ('Standing_person', 1.8), ('Casual_female', 1.66))
                       for hue, value in ((0.5, 1.0), (0.1, 0.8), (0.35, 0.6), (0.7, 1.0), (0.9, 0.45))]
        for _ in range(Q['people'] or 16):
            sx = D.choice((-1, 1))
            x, y = sx * D.uniform(ROAD + 1.4, LINE - 1.0), D.uniform(-115, 150)
            place(D.choice(walkers), x, y, 0.0 if abs(y) < CROSS else 0.15, D.choice((1.5708, -1.5708)) + D.uniform(-0.2, 0.2), D.uniform(0.94, 1.05), clear=6 if real_people else 10)

    y = -130.0
    side = 1
    while y < 420:
        if abs(y) > CROSS + 8:
            street_light(f, side * (ROAD + 0.7), y, -side, 0, 2)
        y += 26
        side = -side
    signal(f, ROAD + 0.8, CROSS + 0.9, -1, -1, 0, 0, 1, [3, 4, 5])
    signal(f, -ROAD - 0.8, -CROSS - 0.9, 1, 1, 0, 0, 1, [3, 4, 5])
    if Q['clutter']:
        pole_line(f, [x for x in range(-246, 250, 38)], CROSS + 0.8, 6, 1)
    for sx, sy in ((1, 1), (-1, -1), (1, -1), (-1, 1)):                  # a hydrant and a bin at each corner
        cx, cy = sx * (ROAD + 1.0), sy * (CROSS + 1.4 + (2.0 if sx * sy > 0 else 0))
        if real:
            place(hydrant, cx, cy, 0.15, None)
        else:
            f.tube([(cx, cy, 0.15), (cx, cy, 0.7), (cx, cy, 0.86)], [0.13, 0.12, 0.05], 8, 7)
        bx, by = sx * (ROAD + 2.6), sy * (CROSS + 3.4)
        if real:
            place(can, bx, by, 0.15, None)
            place(boxes[(sx + sy) // 2 % 2], sx * (LINE - 0.4), sy * (CROSS + 1.2), 0.15, -1.5708 * sx)
        else:
            f.tube([(bx, by, 0.15), (bx, by, 1.05)], [0.3, 0.33], 10, 1)
    if real:
        place(cart, ROAD + 2.6, CROSS + 2.4, 0.15, 0.4)
    for sx in (-1, 1):                                                  # benches, signs and bus shelters along the kerb
        y = -110.0
        while y < 110:
            x = sx * (ROAD + 1.6)
            if Q['clutter'] and abs(y) > CROSS + WALK + 4 and all((x - cx) ** 2 + (y - cy) ** 2 > 196 for cx, cy in cams):
                kind = R.choice(['bench', 'bench', 'sign', 'sign', 'shelter'] + (['news', 'board', 'news'] if Q['detail'] >= 3 else []) + (['lamp', 'lamp', 'box', 'chalk', 'bags'] if real else []))
                font = R.choice(fonts) if fonts else None
                if kind == 'lamp':                                      # scanned pieces: a lamp, a cabinet, a chalkboard, a bin with bags
                    place(lamp_post, sx * (LINE - 0.9), y, 0.15, 1.5708 * sx)
                elif kind == 'box':
                    place(R.choice(boxes), sx * (LINE - 0.4), y, 0.15, -1.5708 * sx)
                elif kind == 'chalk':
                    place(chalk, sx * (LINE - 1.3), y, 0.15, 1.5708 * sx + R.uniform(-0.4, 0.4))
                elif kind == 'bags':
                    place(can, x, y, 0.15, None)
                    for i in range(R.randint(1, 3)):
                        place(bag, x + R.uniform(-0.4, 0.4), y + 0.55 + i * 0.42, 0.15, None, R.uniform(0.9, 1.25))
                elif kind == 'bench' and real:
                    place(bench, x, y, 0.15, 1.5708 * sx)
                elif kind == 'bench':
                    box(f, x - 0.22, x + 0.22, y - 0.85, y + 0.85, 0.55, 0.61, 6)
                    xa, xb = sorted((x - sx * 0.22, x - sx * 0.28))
                    box(f, xa, xb, y - 0.85, y + 0.85, 0.7, 1.05, 6)
                    for yy in (y - 0.7, y + 0.7):
                        box(f, x - 0.2, x + 0.2, yy - 0.03, yy + 0.03, 0.15, 0.55, 0)
                elif kind == 'news':                                    # a row of newspaper boxes
                    for i in range(R.randint(2, 4)):
                        box(f, x - 0.2, x + 0.2, y + i * 0.5 - 0.2, y + i * 0.5 + 0.2, 0.15, 1.1, R.choice([9, 7, 10, 6]))
                elif kind == 'board':                                   # a folding board outside a shop
                    xb = sx * (LINE - 1.2)
                    for lean in (-1, 1):
                        f.quad([(xb + lean * 0.22, y - 0.3, 0.15), (xb + lean * 0.22, y + 0.3, 0.15), (xb, y + 0.3, 1.05), (xb, y - 0.3, 1.05)], 10)
                elif kind == 'sign':
                    xs = sx * (ROAD + 0.5)
                    text, mat, which = R.choice([('35', 10, 0), ('P', 9, 1), ('BUS', 9, 1), ('2HR', 10, 0)])
                    f.tube([(xs, y, 0.15), (xs, y, 3.0)], [0.03, 0.03], 6, 0)
                    box(f, xs - 0.3, xs + 0.3, y - 0.015, y + 0.015, 2.2, 3.0, mat)
                    label(text, (xs, y - sx * 0.03, 2.6), 0.0 if sx > 0 else math.pi, min(0.4, 0.5 / (0.62 * len(text))), ink[which], font)
                else:
                    xa, xb = sorted((sx * (ROAD + 0.9), sx * (ROAD + 2.3)))
                    for px in (xa, xb):
                        for py in (y - 1.8, y + 1.8):
                            f.tube([(px, py, 0.15), (px, py, 2.5)], [0.04, 0.04], 6, 0)
                    box(f, xa - 0.1, xb + 0.1, y - 2.0, y + 2.0, 2.5, 2.58, 1)
                    back = sx * (ROAD + 2.3)
                    box(f, back - 0.012, back + 0.012, y - 1.8, y + 1.8, 0.4, 2.3, 8)
                    xa2, xb2 = sorted((back - sx * 0.15, back - sx * 0.6))
                    box(f, xa2, xb2, y - 1.2, y + 1.2, 0.5, 0.56, 6)
                    end = y + sx * 1.8                                  # the advert faces the traffic on its side
                    box(f, xa + 0.1, xb - 0.1, end - 0.02, end + 0.02, 0.5, 2.3, 9)
                    text = R.choice(NAMES)
                    label(text, ((xa + xb) / 2, end - sx * 0.035, 1.5), 0.0 if sx > 0 else math.pi, min(0.26, 1.05 / (0.62 * len(text))), ink[1], font)
            y += R.uniform(9, 16) * (0.6 if Q['detail'] >= 3 else 1.0)
    for _ in range(46 if Q['clutter'] else 0):                                                 # manhole covers and darker repairs in the road
        x, y = R.uniform(-ROAD + 1.5, ROAD - 1.5), R.uniform(-130, 300)
        if abs(x) < 2.8 or abs(y) < CROSS + 4:
            continue
        if R.random() < 0.4 and real:
            place(manhole, x, y, -0.03, None)
        elif R.random() < 0.4:
            f.tube([(x, y, 0.004), (x, y, 0.008), (x, y, 0.009)], [0.4, 0.38, 0.0], 14, 1)
        else:
            lx, ly = R.uniform(0.8, 2.2), R.uniform(2, 9)
            f.quad([(x - lx / 2, y, 0.003), (x + lx / 2, y, 0.003), (x + lx / 2, y + ly, 0.003), (x - lx / 2, y + ly, 0.003)], 11)
    link(f.object('Furniture', [metal, dark, lamp] + lights + [wood, paint('Hydrant', (0.62, 0.5, 0.05), 0.5), glass, signs[1], plate, tar]))
    p = Builder()
    for sx in (-1, 1):
        y = -118.0
        while y < 118:
            if Q['clutter'] and abs(y) > CROSS + WALK + 3 and R.random() < 0.6:
                x = sx * (LINE - 0.45)
                box(p, x - 0.3, x + 0.3, y - 0.9, y + 0.9, 0.15, 0.6, 0)
                for _ in range(36):
                    p.card((x + R.uniform(-0.25, 0.25), y + R.uniform(-0.8, 0.8), R.uniform(0.65, 1.1)), R.uniform(0.28, 0.42), R, 1)
            y += R.uniform(8, 14)
    y = -140.0
    while y < 300:                                                      # low planting down the median
        if Q['clutter'] and not real and abs(y) > CROSS + 10 and R.random() < 0.7:                    # clipped hedge in runs; loose leaf cards read as litter here
            run = R.uniform(2.0, 6.0)
            box(p, -0.38, 0.38, y, y + run, 0.18, R.uniform(0.5, 0.7), 2)
            y += run
        y += R.uniform(1.6, 3.2)
    link(p.object('Planters', [kerb, leaves, paint('Hedge', (0.06, 0.14, 0.04), 0.9, bump=1.0, grain=60, vary=0.5, patch=6.0)]))

    # ---------- light and pictures ----------
    if real:
        pano = {'day': 'kloofendal_48d_partly_cloudy_puresky', 'dusk': 'belfast_sunset_puresky'}.get(a.time, 'kloppenheim_06_puresky')
        sun_up = sky(pano, sun_azimuth=203.0, strength=1.0, exposure=0.0, haze=0.0003, reach=5200.0)
        print(f'SKY panorama={pano} sun_elevation={sun_up:.1f}')
    else:
        light = mood(a.time, reach=5200.0)
        if a.time == 'golden':
            light.update(elevation=25.0, azimuth=203.0, sun=22.0, sky=0.05, haze=0.0004, exposure=0.2)
        elif a.time == 'day':
            light.update(elevation=50.0, azimuth=200.0, sun=24.0, sky=0.05, haze=0.0003, exposure=0.0)
        else:
            light.update(haze=min(light['haze'], 0.0007))
        daylight(**light)
        if Q['sky']:
            clouds(random.Random(a.seed), 0.3 + (a.seed * 37 % 40) / 100)
    os.makedirs(a.out, exist_ok=True)
    width, height = (Q['size'][0] // 2, Q['size'][1] // 2) if a.half else Q['size']
    samples = a.samples or Q['samples']
    shots = {
        'street': ((4.9, -47.0, 1.65), (-1.0, 60.0, 7.0), 30),
        'corner': ((-12.6, -31.0, 1.75), (15.0, 14.0, 6.5), 28),
        'drone': ((-4.0, -88.0, 15.0), (3.0, 40.0, 2.0), 26),
        'above': ((70.0, -95.0, 62.0), (-10.0, 60.0, 4.0), 34),
    }
    for name, (at, target, lens) in shots.items():
        if (a.only and name not in a.only.split(',')) or (name == 'above' and not a.only):   # from high up the plain blocks behind show
            continue
        look(name, at, target, lens)
        render(os.path.join(a.out, f'{name}.png'), width, height, samples, engine='CYCLES')
    if not a.no_export:
        export(os.path.join(a.out, 'street.blend'))
    print(f'STREET quality={a.quality} seed={a.seed} time={a.time} objects={len(bpy.data.objects)} samples={samples} memory_gb={peak_memory()} out={os.path.abspath(a.out)}')


if __name__ == '__main__':
    main()
