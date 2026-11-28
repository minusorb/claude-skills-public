"""Better Modelling kit (runs inside Blender: blender -b -P your_script.py -- args).

A scene is built as a handful of merged meshes, one per material, so a whole city costs a few
objects instead of a hundred thousand. Units are metres, Z is up, faces wind outward.
Materials are real texture sets made with numpy (colour, roughness, relief, light), so they
survive export to .glb and look right in any engine.

    sc = Scene(seed=7)
    sc.surface('road', 'asphalt')
    sc.facade('wall', (0.8, 0.78, 0.7), (0.2, 0.3, 0.4))
    sc.box('wall', 0, 0, 0, 12, 9, 20, top='road')
    sc.build()
    daylight(); look('hero', (40, -40, 30), (0, 0, 8)); render('out/hero.png')
"""
import math
import os
import random

import bmesh
import bpy
import numpy as np
from mathutils import Vector


class Scene:
    def __init__(self, seed=1):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.rng = random.Random(seed)
        self.np = np.random.default_rng(seed)
        self.buckets = {}      # material name -> [verts, faces, uvs]
        self.materials = {}

    # ---------- materials ----------
    def _material(self, name, rough, metal):
        mat = bpy.data.materials.new(name)
        try:
            mat.use_nodes = True
        except Exception:
            pass
        nodes = mat.node_tree.nodes
        bsdf = next((n for n in nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if bsdf is None:
            nodes.clear()
            bsdf = nodes.new('ShaderNodeBsdfPrincipled')
            out = nodes.new('ShaderNodeOutputMaterial')
            mat.node_tree.links.new(bsdf.outputs[0], out.inputs[0])
        bsdf.inputs['Roughness'].default_value = rough
        bsdf.inputs['Metallic'].default_value = metal
        self.materials[name] = mat
        return mat, bsdf

    @staticmethod
    def _emit(bsdf, colour, strength):
        for key in ('Emission Color', 'Emission'):
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = (*colour, 1)
                break
        if 'Emission Strength' in bsdf.inputs:
            bsdf.inputs['Emission Strength'].default_value = strength

    def flat(self, name, rgb, rough=0.75, metal=0.0, emit=None):
        """A plain coloured material. rgb is sRGB 0..1. emit = (r, g, b, strength)."""
        mat, bsdf = self._material(name, rough, metal)
        lin = [c ** 2.2 for c in rgb]
        bsdf.inputs['Base Color'].default_value = (*lin, 1)
        mat.diffuse_color = (*lin, 1)
        if emit:
            self._emit(bsdf, emit[:3], emit[3] if len(emit) > 3 else 1.0)
        return name

    def pbr(self, name, albedo, rough=0.7, height=None, emit=None, bump=1.0, metal=0.0, glow=1.2):
        """A texture set from arrays, row 0 at the bottom: albedo H x W x 3 (sRGB), rough H x W or a
        number, height H x W (becomes a normal map), emit H x W x 3 (where the surface gives light)."""
        mat, bsdf = self._material(name, rough if not isinstance(rough, np.ndarray) else 0.7, metal)
        nodes, links = mat.node_tree.nodes, mat.node_tree.links

        def image(array, tag, data):
            h, w = array.shape[:2]
            img = bpy.data.images.new(f'{name}_{tag}', w, h, alpha=True)
            rgba = np.ones((h, w, 4), np.float32)
            rgba[..., :3] = np.clip(array if array.ndim == 3 else array[..., None], 0, 1)
            img.pixels.foreach_set(rgba.ravel())
            if data:
                img.colorspace_settings.name = 'Non-Color'
            img.pack()
            node = nodes.new('ShaderNodeTexImage')
            node.image = img
            return node

        links.new(image(albedo, 'colour', False).outputs['Color'], bsdf.inputs['Base Color'])
        if isinstance(rough, np.ndarray):
            links.new(image(rough, 'rough', True).outputs['Color'], bsdf.inputs['Roughness'])
        if height is not None:
            gy, gx = np.gradient(height.astype(np.float32))
            normal = np.dstack((-gx * bump * 6, -gy * bump * 6, np.ones_like(gx)))
            normal /= np.linalg.norm(normal, axis=2, keepdims=True)
            bumpmap = nodes.new('ShaderNodeNormalMap')
            links.new(image(normal * 0.5 + 0.5, 'normal', True).outputs['Color'], bumpmap.inputs['Color'])
            links.new(bumpmap.outputs['Normal'], bsdf.inputs['Normal'])
        if emit is not None:
            key = 'Emission Color' if 'Emission Color' in bsdf.inputs else 'Emission'
            links.new(image(emit, 'light', False).outputs['Color'], bsdf.inputs[key])
            if 'Emission Strength' in bsdf.inputs:
                bsdf.inputs['Emission Strength'].default_value = glow
        return name

    def textured(self, name, pixels, rough=0.7, metal=0.0):
        return self.pbr(name, pixels, rough, metal=metal)

    def fbm(self, size=512, beta=2.2):
        """Tileable cloudy noise in 0..1. Low beta is fine grain, high beta is big soft blotches."""
        spectrum = np.fft.fft2(self.np.standard_normal((size, size)))
        fy, fx = np.fft.fftfreq(size)[:, None], np.fft.fftfreq(size)[None, :]
        k = np.sqrt(fx * fx + fy * fy)
        k[0, 0] = 1
        out = np.real(np.fft.ifft2(spectrum / k ** (beta / 2)))
        out -= out.min()
        return (out / out.max()).astype(np.float32)

    def surface(self, name, kind, tint=(1.0, 1.0, 1.0)):
        """A ready ground or roof material, drawn for a 4 m tile: asphalt, paving, concrete, grass,
        scrub, sand, water, gravel, tiles, planks, sheet."""
        n = 512
        fine, soft, grit = self.fbm(n, 1.1), self.fbm(n, 2.8), self.np.random((n, n)).astype(np.float32)
        yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
        rgb = lambda r, g, b, v: np.dstack((r * v, g * v, b * v)) * np.array(tint, np.float32)
        rough, height, bump = 0.85, fine, 1.0
        if kind == 'asphalt':
            value = 0.2 + 0.08 * soft + 0.05 * (grit - 0.5) + 0.03 * fine
            for _ in range(5):                                   # repair patches
                x, y = (int(v) for v in self.np.integers(0, n - 140, 2))
                w, h = int(self.np.integers(40, 140)), int(self.np.integers(30, 110))
                value[y:y + h, x:x + w] *= self.rng.uniform(0.78, 1.18)
            for _ in range(7):                                   # cracks
                x, y = self.np.integers(0, n, 2)
                for _ in range(260):
                    value[y % n, x % n] *= 0.55
                    x += int(self.np.integers(-1, 2))
                    y += int(self.np.integers(0, 2))
            albedo, height, rough = rgb(1.0, 1.0, 1.04, value), grit * 0.6 + fine * 0.4, 0.78 + 0.16 * fine
        elif kind in ('paving', 'concrete'):
            value = 0.56 + 0.12 * (soft - 0.5) + 0.04 * (grit - 0.5)
            height = 0.5 + 0.2 * fine
            if kind == 'paving':
                joint = ((xx % 256 < 3) | (yy % 256 < 3)).astype(np.float32)
                value, height = value * (1 - 0.4 * joint), height * (1 - joint)
            albedo, bump = rgb(1.0, 0.99, 0.95, value), 1.4
        elif kind in ('grass', 'scrub'):
            a, b = ((0.2, 0.37, 0.13), (0.34, 0.47, 0.17)) if kind == 'grass' else ((0.42, 0.42, 0.24), (0.6, 0.54, 0.33))
            mix = np.clip(0.5 + (soft - 0.5) * 0.55 + 0.3 * (fine - 0.5), 0, 1)[..., None]
            albedo = (np.array(a) * (1 - mix) + np.array(b) * mix) * (0.86 + 0.28 * grit[..., None]) * np.array(tint)
            rough, bump = 0.95, 1.6
        elif kind == 'sand':
            ripple = 0.5 + 0.5 * np.sin((yy + 40 * soft) * 0.25)
            albedo, height, rough = rgb(0.9, 0.81, 0.62, 0.9 + 0.12 * soft + 0.04 * grit), ripple * 0.5 + fine * 0.5, 0.95
        elif kind == 'water':
            waves = self.fbm(n, 1.9)
            albedo = np.dstack((0.02 + 0.03 * soft, 0.17 + 0.1 * soft, 0.27 + 0.12 * soft)) * np.array(tint)
            height, rough, bump = waves, 0.06, 2.6
        elif kind == 'gravel':
            albedo, height, rough = rgb(1.0, 1.0, 1.0, 0.24 + 0.1 * grit + 0.06 * soft), grit, 0.95
        elif kind == 'tiles':
            row = (yy % 32) / 32
            lip = (row < 0.12).astype(np.float32)
            curve = 0.5 + 0.5 * np.cos((xx % 24) / 24 * 2 * np.pi)
            albedo = rgb(0.66, 0.31, 0.2, (0.8 + 0.3 * soft) * (1 - 0.35 * lip) * (0.85 + 0.15 * curve))
            height, bump = curve * 0.6 + row * 0.4, 2.2
        elif kind == 'planks':
            gap = (yy % 64 < 3).astype(np.float32)
            grain = self.fbm(n, 2.0)[:, ::8].repeat(8, axis=1)
            albedo = rgb(0.5, 0.36, 0.23, (0.75 + 0.4 * grain) * (1 - 0.6 * gap))
            height, bump = (1 - gap) * (0.6 + 0.4 * grain), 1.8
        elif kind == 'sheet':
            rib = 0.5 + 0.5 * np.sin(xx / n * 2 * np.pi * 24)
            albedo, height, rough, bump = rgb(0.62, 0.66, 0.69, 0.82 + 0.14 * rib + 0.1 * (soft - 0.5)), rib, 0.5, 2.0
        else:
            raise ValueError(f'unknown surface: {kind}')
        return self.pbr(name, albedo, rough, height, bump=bump)

    def facade(self, name, wall, glass, bays=8, floors=8, px=64, win=(0.62, 0.56), lit=0.06, mullion=None,
               vary=0.2, blinds=0.14, brick=False, band=0.0):
        """A tiling wall of windows, `bays` x `floors` cells, every window a little different. It carries
        relief (recessed glass, sills, floor bands), glossy glass, matt wall and a few lit rooms.
        Map it with tile=(bays * bay_width, floors * floor_height) so one cell is one window."""
        H, W = floors * px, bays * px
        stain = self.fbm(max(H, W), 2.6)[:H, :W]
        colour = np.empty((H, W, 3), np.float32)
        colour[:] = wall
        colour *= (0.88 + 0.2 * stain)[..., None]
        colour += self.np.normal(0, 0.012, colour.shape)
        rough = np.full((H, W), 0.82, np.float32)
        height = np.full((H, W), 0.55, np.float32)
        light = np.zeros((H, W, 3), np.float32)
        if brick:
            yy, xx = np.mgrid[0:H, 0:W]
            mortar = ((yy % 8 == 0) | ((xx + (yy // 8 % 2) * 8) % 16 == 0))
            colour[mortar] = colour[mortar] * 0.6 + 0.3
            height[mortar] = 0.42
        ww, wh = int(px * win[0]), int(px * win[1])
        x0, y0 = (px - ww) // 2, int(px * 0.2)
        ramp = np.linspace(0.62, 1.25, wh, dtype=np.float32)[:, None, None]           # glass shows ground low, sky high
        for f in range(floors):
            top = (f + 1) * px
            if band:                                                                   # the slab edge between floors
                colour[top - int(px * band):top] *= 0.8
                height[top - int(px * band):top] = 0.75
            for b in range(bays):
                ys, xs = slice(f * px + y0, f * px + y0 + wh), slice(b * px + x0, b * px + x0 + ww)
                roll = self.rng.random()
                pane = np.array(glass, np.float32) * self.rng.uniform(1 - vary, 1 + vary * 0.75) * ramp
                colour[ys, xs] = pane
                rough[ys, xs] = self.rng.uniform(0.1, 0.34)
                height[ys, xs] = 0.2
                if roll < lit:                                                         # someone is in
                    warm = np.array((1.0, 0.86, 0.6), np.float32) * self.rng.uniform(0.6, 1.0)
                    light[ys, xs] = warm
                    colour[ys, xs] = warm * 0.8
                elif roll < lit + blinds:                                              # a drawn blind
                    drop = int(wh * self.rng.uniform(0.3, 1.0))
                    colour[f * px + y0 + wh - drop:f * px + y0 + wh, xs] = np.array(wall) * 0.5 + 0.42
                    rough[f * px + y0 + wh - drop:f * px + y0 + wh, xs] = 0.7
                frame = max(1, px // 32)
                height[f * px + y0 - frame * 2:f * px + y0, xs] = 0.8                  # sill
                colour[f * px + y0 - frame * 2:f * px + y0, xs] *= 1.12
                if mullion is not None:
                    for cut in (b * px + x0 + ww // 2,):
                        colour[ys, cut - frame:cut + frame] = mullion
                        rough[ys, cut - frame:cut + frame] = 0.4
                        height[ys, cut - frame:cut + frame] = 0.6
                        light[ys, cut - frame:cut + frame] = 0
        return self.pbr(name, colour, rough, height, light, bump=1.6, glow=0.45)

    # ---------- geometry ----------
    def _bucket(self, mat):
        if mat not in self.buckets:
            self.buckets[mat] = [[], [], []]
        return self.buckets[mat]

    def face(self, mat, pts, uvs=None):
        """One polygon. pts are (x, y, z), counter-clockwise seen from outside."""
        v, f, uv = self._bucket(mat)
        i = len(v)
        v.extend(pts)
        f.append(tuple(range(i, i + len(pts))))
        if uvs:
            uv.extend(uvs)
            return
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = pts[0], pts[1], pts[2]            # project along the face's own axis
        nx = (by - ay) * (cz - az) - (bz - az) * (cy - ay)
        ny = (bz - az) * (cx - ax) - (bx - ax) * (cz - az)
        nz = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if abs(nz) >= abs(nx) and abs(nz) >= abs(ny):
            uv.extend((p[0] * 0.25, p[1] * 0.25) for p in pts)
        elif abs(nx) > abs(ny):
            uv.extend((p[1] * 0.25, p[2] * 0.25) for p in pts)
        else:
            uv.extend((p[0] * 0.25, p[2] * 0.25) for p in pts)

    def ground(self, mat, x0, y0, x1, y1, z=0.0, tile=4.0):
        self.face(mat, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)],
                  [(x0 / tile, y0 / tile), (x1 / tile, y0 / tile), (x1 / tile, y1 / tile), (x0 / tile, y1 / tile)])

    def prism(self, mat, poly, z0, z1, top=None, tile=(4.0, 4.0), cap=True):
        """Walls round a convex outline [(x, y), ...] given counter-clockwise, with a lid."""
        u = self.rng.random() * 8
        n = len(poly)
        for i in range(n):
            (ax, ay), (bx, by) = poly[i], poly[(i + 1) % n]
            w = math.hypot(bx - ax, by - ay)
            self.face(mat, [(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)],
                      [(u / tile[0], z0 / tile[1]), ((u + w) / tile[0], z0 / tile[1]),
                       ((u + w) / tile[0], z1 / tile[1]), (u / tile[0], z1 / tile[1])])
            u += w
        if cap:
            self.face(top or mat, [(x, y, z1) for x, y in poly])

    def outline(self, x, y, sx, sy, rot=0.0, shape='box', seg=14):
        """A footprint centred on (x, y): box, octa (cut corners) or round."""
        c, s = math.cos(rot), math.sin(rot)
        if shape == 'round':
            pts = [(math.cos(2 * math.pi * i / seg) * sx / 2, math.sin(2 * math.pi * i / seg) * sy / 2) for i in range(seg)]
        elif shape == 'octa':
            k = min(sx, sy) * 0.22
            hx, hy = sx / 2, sy / 2
            pts = [(-hx + k, -hy), (hx - k, -hy), (hx, -hy + k), (hx, hy - k), (hx - k, hy), (-hx + k, hy), (-hx, hy - k), (-hx, -hy + k)]
        else:
            pts = [(-sx / 2, -sy / 2), (sx / 2, -sy / 2), (sx / 2, sy / 2), (-sx / 2, sy / 2)]
        return [(x + dx * c - dy * s, y + dx * s + dy * c) for dx, dy in pts]

    def box(self, mat, x, y, z0, sx, sy, sz, rot=0.0, top=None, tile=(4.0, 4.0), cap=True, shape='box'):
        """A block centred on (x, y), standing on z0. `top` is the lid's material."""
        poly = self.outline(x, y, sx, sy, rot, shape)
        self.prism(mat, poly, z0, z0 + sz, top, tile, cap)
        return poly

    def cyl(self, mat, x, y, z0, r, h, seg=8, r_top=None, cap=True):
        """Cylinder, cone (r_top=0) or tapered post."""
        rt = r if r_top is None else r_top
        ring = [(math.cos(2 * math.pi * i / seg), math.sin(2 * math.pi * i / seg)) for i in range(seg)]
        for i in range(seg):
            (ax, ay), (bx, by) = ring[i], ring[(i + 1) % seg]
            if rt > 1e-6:
                self.face(mat, [(x + ax * r, y + ay * r, z0), (x + bx * r, y + by * r, z0),
                                (x + bx * rt, y + by * rt, z0 + h), (x + ax * rt, y + ay * rt, z0 + h)])
            else:
                self.face(mat, [(x + ax * r, y + ay * r, z0), (x + bx * r, y + by * r, z0), (x, y, z0 + h)])
        if cap and rt > 1e-6:
            self.face(mat, [(x + ax * rt, y + ay * rt, z0 + h) for ax, ay in ring])

    def blob(self, mat, x, y, z, r, rz=None, seg=7, rings=4, jitter=0.14):
        """A lumpy low-poly ball: tree crowns, bushes, rocks."""
        rz = rz or r
        rows = []
        for j in range(rings + 1):
            lat = -math.pi / 2 + math.pi * j / rings
            k = 1.0 if j in (0, rings) else 1 + self.rng.uniform(-jitter, jitter)
            rows.append([(x + math.cos(lat) * math.cos(2 * math.pi * (i + 0.5 * j) / seg) * r * k,
                          y + math.cos(lat) * math.sin(2 * math.pi * (i + 0.5 * j) / seg) * r * k,
                          z + math.sin(lat) * rz * k) for i in range(seg)])
        for j in range(rings):
            for i in range(seg):
                a, b = rows[j][i], rows[j][(i + 1) % seg]
                c, d = rows[j + 1][(i + 1) % seg], rows[j + 1][i]
                if j == 0:
                    self.face(mat, [a, c, d])
                elif j == rings - 1:
                    self.face(mat, [a, b, d])
                else:
                    self.face(mat, [a, b, c, d])

    def gable(self, wall, roof, x, y, z0, sx, sy, wall_h, roof_h, rot=0.0, tile=(4.0, 4.0), eave=0.5):
        """A house body with a pitched roof, ridge along its local X."""
        self.box(wall, x, y, z0, sx, sy, wall_h, rot, tile=tile, cap=False)
        c, s = math.cos(rot), math.sin(rot)
        at = lambda dx, dy, dz: (x + dx * c - dy * s, y + dx * s + dy * c, z0 + dz)
        hx, hy, e = sx / 2, sy / 2, eave
        slope = math.hypot(hy + e, roof_h)
        uv = [(0, 0), ((sx + 2 * e) / 4, 0), ((sx + 2 * e) / 4, slope / 4), (0, slope / 4)]
        self.face(roof, [at(-hx - e, -hy - e, wall_h - 0.2), at(hx + e, -hy - e, wall_h - 0.2), at(hx + e, 0, wall_h + roof_h), at(-hx - e, 0, wall_h + roof_h)], uv)
        self.face(roof, [at(hx + e, hy + e, wall_h - 0.2), at(-hx - e, hy + e, wall_h - 0.2), at(-hx - e, 0, wall_h + roof_h), at(hx + e, 0, wall_h + roof_h)], uv)
        self.face(wall, [at(hx, -hy, wall_h), at(hx, hy, wall_h), at(hx, 0, wall_h + roof_h)])
        self.face(wall, [at(-hx, hy, wall_h), at(-hx, -hy, wall_h), at(-hx, 0, wall_h + roof_h)])

    def grid(self, mat, x0, y0, x1, y1, nx, ny, height, tile=8.0):
        """A terrain sheet: height(x, y) -> z."""
        xs, ys = np.linspace(x0, x1, nx + 1), np.linspace(y0, y1, ny + 1)
        z = [[height(x, y) for x in xs] for y in ys]
        for j in range(ny):
            for i in range(nx):
                self.face(mat, [(xs[i], ys[j], z[j][i]), (xs[i + 1], ys[j], z[j][i + 1]),
                                (xs[i + 1], ys[j + 1], z[j + 1][i + 1]), (xs[i], ys[j + 1], z[j + 1][i])],
                          [(xs[i] / tile, ys[j] / tile), (xs[i + 1] / tile, ys[j] / tile),
                           (xs[i + 1] / tile, ys[j + 1] / tile), (xs[i] / tile, ys[j + 1] / tile)])

    # ---------- finish ----------
    def build(self, smooth=()):
        """Turn every bucket into one mesh object. Materials named in `smooth` get rounded shading.
        Returns (objects, triangle count)."""
        tris = 0
        for name, (v, f, uv) in self.buckets.items():
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(v, [], f)
            layer = mesh.uv_layers.new(name='UVMap')
            flat = np.asarray(uv, np.float32).ravel()
            try:
                layer.data.foreach_set('uv', flat)
            except Exception:
                layer.uv.foreach_set('vector', flat)
            mesh.materials.append(self.materials[name])
            if name in smooth:                               # rounded things share their corners, then shade smooth
                bm = bmesh.new()
                bm.from_mesh(mesh)
                bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
                bm.to_mesh(mesh)
                bm.free()
                mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
            mesh.update()
            obj = bpy.data.objects.new(name, mesh)
            bpy.context.scene.collection.objects.link(obj)
            tris += sum(len(face) - 2 for face in f)
        return len(self.buckets), tris


# ---------- light, camera, output ----------
MOODS = {       # the same map under a different sky is a different picture: choose from what was asked
    'day': dict(elevation=46.0, azimuth=160.0, sun=6.0, sky=0.2, haze=0.0006, exposure=0.4),
    'golden': dict(elevation=11.0, azimuth=250.0, sun=5.0, sky=0.12, haze=0.0016, exposure=1.1),
    'dawn': dict(elevation=6.0, azimuth=78.0, sun=3.2, sky=0.1, haze=0.003, exposure=1.5),
    'overcast': dict(elevation=60.0, azimuth=180.0, sun=0.5, sky=0.5, haze=0.002, exposure=0.7, overcast=True),
    'dusk': dict(elevation=2.5, azimuth=285.0, sun=1.6, sky=0.06, haze=0.002, exposure=2.4),
}


def mood(name, **changes):
    """Settings for daylight() by name: day, golden, dawn, overcast, dusk."""
    settings = dict(MOODS[name])
    settings.update(changes)
    return settings


def daylight(elevation=30.0, azimuth=215.0, sun=3.2, sky=0.07, haze=0.00004, reach=6000.0, exposure=-0.2, overcast=False, reflections=True):
    """Sun, a physical sky, distance haze and reflections. elevation and azimuth in degrees
    (azimuth 180 = sun in the south); haze is fog density per metre, 0 for none."""
    scene = bpy.context.scene
    el, az = math.radians(elevation), math.radians(azimuth)
    toward = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    lamp = bpy.data.lights.new('Sun', 'SUN')
    lamp.energy = sun
    lamp.color = (1.0, 0.93 - 0.12 * max(0.0, 1 - elevation / 40), 0.84 - 0.25 * max(0.0, 1 - elevation / 40))
    lamp.angle = math.radians(2.0)
    obj = bpy.data.objects.new('Sun', lamp)
    scene.collection.objects.link(obj)
    obj.rotation_euler = toward.to_track_quat('Z', 'Y').to_euler()

    world = bpy.data.worlds.new('World')
    scene.world = world
    try:
        world.use_nodes = True
    except Exception:
        pass
    nodes, links = world.node_tree.nodes, world.node_tree.links
    background = next((n for n in nodes if n.type == 'BACKGROUND'), None)
    output = next((n for n in nodes if n.type == 'OUTPUT_WORLD'), None)
    if background:
        background.inputs[0].default_value = (0.5, 0.68, 0.95, 1)
        background.inputs[1].default_value = sky
        try:                                                # a real sky: blue overhead, pale at the horizon
            tex = nodes.new('ShaderNodeTexSky')
            for kind in ('MULTIPLE_SCATTERING', 'NISHITA', 'HOSEK_WILKIE'):
                try:
                    tex.sky_type = kind
                    break
                except Exception:
                    continue
            for key, value in (('sun_disc', False), ('sun_elevation', el), ('sun_rotation', az), ('sun_direction', toward)):
                try:
                    setattr(tex, key, value)
                except Exception:
                    pass
            links.new(tex.outputs[0], background.inputs[0])
        except Exception:
            pass
    if overcast and background:                             # a flat grey lid instead of a blue sky
        for link in list(links):
            if link.to_node == background:
                links.remove(link)
        background.inputs[0].default_value = (0.62, 0.65, 0.7, 1)
    if haze:
        try:                                                # air between the camera and the far end of the map:
            r, top = reach, 420.0                           # a box of thin fog (fog on the world itself would blot out the sun)
            mesh = bpy.data.meshes.new('Haze')
            mesh.from_pydata([(-r, -r, -60), (r, -r, -60), (r, r, -60), (-r, r, -60), (-r, -r, top), (r, -r, top), (r, r, top), (-r, r, top)], [],
                             [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
            air = bpy.data.materials.new('Haze')
            try:
                air.use_nodes = True
            except Exception:
                pass
            air_nodes = air.node_tree.nodes
            for node in list(air_nodes):
                if node.type == 'BSDF_PRINCIPLED':
                    air_nodes.remove(node)
            air_out = next((n for n in air_nodes if n.type == 'OUTPUT_MATERIAL'), None) or air_nodes.new('ShaderNodeOutputMaterial')
            fog = air_nodes.new('ShaderNodeVolumeScatter')
            fog.inputs['Density'].default_value = haze
            fog.inputs['Anisotropy'].default_value = 0.5
            fog.inputs['Color'].default_value = (0.82, 0.9, 1.0, 1)
            air.node_tree.links.new(fog.outputs[0], air_out.inputs['Volume'])
            mesh.materials.append(air)
            scene.collection.objects.link(bpy.data.objects.new('Haze', mesh))
        except Exception:
            pass
    for key, value in (('use_raytracing', reflections), ('ray_tracing_method', 'SCREEN'), ('use_fast_gi', True),
                       ('volumetric_start', 1.0), ('volumetric_end', reach), ('volumetric_tile_size', '8'),
                       ('volumetric_samples', 96), ('use_volumetric_shadows', False), ('shadow_ray_count', 2), ('shadow_step_count', 8)):
        try:
            setattr(scene.eevee, key, value)
        except Exception:
            pass
    for look_name in ('AgX - Punchy', 'Punchy', 'AgX - Medium High Contrast', 'Medium High Contrast'):
        try:
            scene.view_settings.look = look_name
            break
        except Exception:
            continue
    scene.view_settings.exposure = exposure


# ---------- real-world assets (downloaded once by scripts/assets.js) ----------
ASSETS = os.path.join(os.path.expanduser('~'), '.claude', 'bettermodel', 'assets')


def shrink(image, limit=1024):
    """Scale a picture down in memory. Downloads come at 2k to 4k; a prop or a figure seen from metres away needs 1k,
    and a street of them at full size does not fit in memory."""
    w, h = image.size
    if max(w, h) > limit:
        image.scale(max(1, w * limit // max(w, h)), max(1, h * limit // max(w, h)))
    return image


def peak_memory():
    """The most memory this Blender has held so far, in GB (Windows; None elsewhere)."""
    try:
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('faults', wintypes.DWORD), ('peak', ctypes.c_size_t), ('now', ctypes.c_size_t),
                        ('a', ctypes.c_size_t), ('b', ctypes.c_size_t), ('c', ctypes.c_size_t), ('d', ctypes.c_size_t), ('e', ctypes.c_size_t), ('f', ctypes.c_size_t)]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        handle = ctypes.windll.kernel32.GetCurrentProcess()
        ctypes.windll.kernel32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        ctypes.windll.kernel32.K32GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
        return round(counters.peak / 2 ** 30, 1)
    except Exception:
        return None


def have(kind, name):
    """True when this photographed texture, sky or scanned model is on disk."""
    return os.path.isdir(os.path.join(ASSETS, kind, name))


def _image(kind, name, file, data=False):
    folder = os.path.join(ASSETS, kind, name)
    match = [f for f in os.listdir(folder) if f.startswith(file)]
    if not match:
        return None
    image = bpy.data.images.load(os.path.join(folder, match[0]), check_existing=True)
    if data:
        image.colorspace_settings.name = 'Non-Color'
    return image


def photo(name, texture, size=2.0, tint=(1.0, 1.0, 1.0), rough=1.0, bump=1.0, dirt=0.0, vary=0.12, soot=(0.05, 0.045, 0.04), paint=True):
    """A surface from a photographed texture set. It is laid on from the object's own metres by box projection,
    so any shape takes it without UVs; `size` is how many metres one tile covers. tint is the colour the surface
    ends up: the photo keeps its unevenness and is repainted (paint=False multiplies instead, for a wash over the photo). vary breaks the repeat with slow changes in tone.
    dirt adds what makes a wall look used: grime in corners and under ledges, streaks running down, a darker foot."""
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    coord, where = nodes.new('ShaderNodeTexCoord'), nodes.new('ShaderNodeMapping')
    where.inputs['Scale'].default_value = (1.0 / size,) * 3
    links.new(coord.outputs['Object'], where.inputs['Vector'])

    def picture(file, data):
        image = _image('textures', texture, file, data)
        if image is None:
            return None
        node = nodes.new('ShaderNodeTexImage')
        node.image, node.projection, node.projection_blend = image, 'BOX', 0.25
        links.new(where.outputs[0], node.inputs['Vector'])
        return node

    def mix(kind, a, b, fac=1.0):
        node = nodes.new('ShaderNodeMixRGB')
        node.blend_type = kind
        for slot, value in ((0, fac), (1, a), (2, b)):
            if hasattr(value, 'links'):
                links.new(value, node.inputs[slot])
            elif isinstance(value, (int, float)):
                node.inputs[slot].default_value = value
            else:
                node.inputs[slot].default_value = (*value, 1)
        return node.outputs[0]

    def calc(op, a, b=0.0):
        node = nodes.new('ShaderNodeMath')
        node.operation, node.use_clamp = op, True
        for slot, value in ((0, a), (1, b)):
            if hasattr(value, 'links'):
                links.new(value, node.inputs[slot])
            else:
                node.inputs[slot].default_value = value
        return node.outputs[0]

    shot = picture('Diffuse', False)
    colour = shot.outputs['Color']
    if tuple(tint) != (1.0, 1.0, 1.0):
        if paint:                                           # divide the photo's own average colour out, then lay the new one on
            w, h = shot.image.size
            px = np.empty(w * h * 4, np.float32)
            shot.image.pixels.foreach_get(px)
            mean = px.reshape(-1, 4)[::89, :3].mean(axis=0)
            mean = np.where(mean > 0.04045, ((mean + 0.055) / 1.055) ** 2.4, mean / 12.92)
            tint = tuple(float(min(6.0, t / max(m, 0.02))) for t, m in zip(tint, mean))
        colour = mix('MULTIPLY', colour, tint)
    if vary:                                                # slow changes in tone, so the tile does not show
        slow = nodes.new('ShaderNodeTexNoise')
        slow.inputs['Scale'].default_value = 0.11
        slow.inputs['Detail'].default_value = 6.0
        links.new(coord.outputs['Object'], slow.inputs['Vector'])
        shade = nodes.new('ShaderNodeMapRange')
        for key, value in (('From Min', 0.3), ('From Max', 0.7), ('To Min', 1.0 - vary), ('To Max', 1.0 + vary * 0.5)):
            shade.inputs[key].default_value = value
        links.new(slow.outputs[0], shade.inputs[0])
        tone = nodes.new('ShaderNodeMixRGB')
        tone.blend_type = 'MULTIPLY'
        tone.inputs[0].default_value = 1.0
        links.new(colour, tone.inputs[1])
        links.new(shade.outputs[0], tone.inputs[2])
        colour = tone.outputs[0]
    if dirt:
        corner = nodes.new('ShaderNodeAmbientOcclusion')    # where two surfaces meet, dirt gathers
        corner.samples = 4
        corner.inputs['Distance'].default_value = 0.7
        split = nodes.new('ShaderNodeSeparateXYZ')
        links.new(coord.outputs['Object'], split.inputs[0])
        streak, streak_at = nodes.new('ShaderNodeTexNoise'), nodes.new('ShaderNodeMapping')
        streak_at.inputs['Scale'].default_value = (2.2, 2.2, 0.09)   # long in the vertical: rain marks
        streak.inputs['Scale'].default_value = 1.0
        streak.inputs['Detail'].default_value = 8.0
        links.new(coord.outputs['Object'], streak_at.inputs['Vector'])
        links.new(streak_at.outputs[0], streak.inputs['Vector'])
        runs = calc('MULTIPLY', calc('SUBTRACT', streak.outputs[0], 0.5), 2.4)
        foot = calc('SUBTRACT', 1.0, calc('MULTIPLY', split.outputs['Z'], 0.55))           # the first two metres above the ground
        hidden = calc('MULTIPLY', calc('SUBTRACT', 1.0, corner.outputs['AO']), 1.6)
        mask = calc('MULTIPLY', calc('ADD', calc('ADD', calc('MULTIPLY', runs, 0.45), calc('MULTIPLY', foot, 0.5)), hidden), dirt)
        colour = mix('MIX', colour, soot, mask)
    links.new(colour, bsdf.inputs['Base Color'])
    gloss = picture('Rough', True)
    if gloss:
        if rough != 1.0:
            links.new(calc('MULTIPLY', gloss.outputs['Color'], rough), bsdf.inputs['Roughness'])
        else:
            links.new(gloss.outputs['Color'], bsdf.inputs['Roughness'])
    height = picture('Displacement', True)
    if height and bump:
        relief = nodes.new('ShaderNodeBump')
        relief.inputs['Strength'].default_value = bump
        relief.inputs['Distance'].default_value = 0.02
        links.new(height.outputs['Color'], relief.inputs['Height'])
        links.new(relief.outputs[0], bsdf.inputs['Normal'])
    return mat


def sky(name, sun_azimuth=205.0, strength=1.0, exposure=0.0, haze=0.0, reach=5000.0):
    """Light the scene with a photographed sky panorama. It finds the sun in the picture and turns the panorama
    so the sun stands at sun_azimuth (degrees, 180 = south). Returns the sun's elevation in degrees."""
    scene = bpy.context.scene
    image = bpy.data.images.load(os.path.join(ASSETS, 'hdris', name, name + '.hdr'), check_existing=True)
    w, h = image.size
    pixels = np.empty(w * h * 4, np.float32)
    image.pixels.foreach_get(pixels)
    lum = pixels.reshape(h, w, 4)[::4, ::4, :3].sum(axis=2)
    row, col = np.unravel_index(int(lum.argmax()), lum.shape)
    u, v = (col + 0.5) / lum.shape[1], (row + 0.5) / lum.shape[0]
    elevation = (v - 0.5) * math.pi
    phi = (u - 0.5) * 2 * math.pi                           # Blender's panorama: u = atan2(y, -x) / 2pi + 0.5
    found = math.degrees(math.atan2(-math.cos(phi), math.sin(phi))) % 360      # the sun's azimuth as the file has it
    world = bpy.data.worlds.new('Sky')
    scene.world = world
    try:
        world.use_nodes = True
    except Exception:
        pass
    nodes, links = world.node_tree.nodes, world.node_tree.links
    back = next(n for n in nodes if n.type == 'BACKGROUND')
    coord, turn, env = nodes.new('ShaderNodeTexCoord'), nodes.new('ShaderNodeMapping'), nodes.new('ShaderNodeTexEnvironment')
    env.image = image
    turn.inputs['Rotation'].default_value = (0.0, 0.0, math.radians(sun_azimuth - found))
    links.new(coord.outputs['Generated'], turn.inputs['Vector'])
    links.new(turn.outputs[0], env.inputs['Vector'])
    links.new(env.outputs[0], back.inputs[0])
    back.inputs[1].default_value = strength
    if haze:
        r, top = reach, 420.0
        mesh = bpy.data.meshes.new('Haze')
        mesh.from_pydata([(-r, -r, -60), (r, -r, -60), (r, r, -60), (-r, r, -60), (-r, -r, top), (r, -r, top), (r, r, top), (-r, r, top)], [],
                         [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
        air = bpy.data.materials.new('Haze')
        try:
            air.use_nodes = True
        except Exception:
            pass
        for node in list(air.node_tree.nodes):
            if node.type == 'BSDF_PRINCIPLED':
                air.node_tree.nodes.remove(node)
        out = next(n for n in air.node_tree.nodes if n.type == 'OUTPUT_MATERIAL')
        fog = air.node_tree.nodes.new('ShaderNodeVolumeScatter')
        fog.inputs['Density'].default_value = haze
        fog.inputs['Anisotropy'].default_value = 0.5
        fog.inputs['Color'].default_value = (0.82, 0.9, 1.0, 1)
        air.node_tree.links.new(fog.outputs[0], out.inputs['Volume'])
        mesh.materials.append(air)
        scene.collection.objects.link(bpy.data.objects.new('Haze', mesh))
    scene.view_settings.exposure = exposure
    return math.degrees(elevation)


_models = {}


def model(name, pick=None, key=None):
    """A scanned model as a collection that is not in the scene: stand copies of it with place(). Loaded once.
    Many downloads hold several variants or loose pieces side by side: pick(object_name) chooses which to keep
    (give each choice its own key). The collection is centred on the footprint of what was picked, base at zero."""
    if name not in _models:
        before, pictures = set(bpy.data.objects), set(bpy.data.images)
        bpy.ops.import_scene.gltf(filepath=os.path.join(ASSETS, 'models', name, name + '.gltf'))
        for image in set(bpy.data.images) - pictures:
            shrink(image)
        _models[name] = [o for o in bpy.data.objects if o not in before]
        for obj in _models[name]:
            for owner in list(obj.users_collection):
                owner.objects.unlink(obj)
    slot = (name, key)
    if slot not in _models:
        group = bpy.data.collections.new(f'Model {name} {key or ""}'.strip())
        corners = []
        for obj in _models[name]:
            if pick is None or pick(obj.name) or obj.type != 'MESH' and not pick:
                group.objects.link(obj)
                if obj.type == 'MESH':
                    corners += [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        if corners:
            xs, ys, zs = [c.x for c in corners], [c.y for c in corners], [c.z for c in corners]
            group.instance_offset = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs))
        _models[slot] = group
    return _models[slot]


def _textured(name, file, cut=False):
    """A plain material carrying one picture; cut uses the picture's transparency (hair, lashes)."""
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Roughness'].default_value = 0.55
    if file and os.path.exists(file):
        tex = nodes.new('ShaderNodeTexImage')
        tex.image = shrink(bpy.data.images.load(file, check_existing=True))
        links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
        if cut:
            links.new(tex.outputs['Alpha'], bsdf.inputs['Alpha'])
            for key, value in (('blend_method', 'HASHED'), ('shadow_method', 'HASHED')):
                try:
                    setattr(mat, key, value)
                except Exception:
                    pass
    return mat


def _collada(file, folder):
    """Read the still geometry of a COLLADA file (Blender 5 no longer imports the format): positions, faces,
    texture coordinates and one picture per material. Skeletons are ignored, so a figure keeps the pose it was saved in."""
    import xml.etree.ElementTree as ET
    from mathutils import Matrix
    root = ET.parse(file).getroot()
    for el in root.iter():
        el.tag = el.tag.split('}')[-1]
    ref = lambda value: (value or '').lstrip('#')
    unit = root.find('asset/unit')
    metre = float(unit.get('meter', 1)) if unit is not None else 1.0
    y_up = (root.findtext('asset/up_axis') or 'Y_UP').strip() == 'Y_UP'
    images = {i.get('id'): os.path.basename((i.findtext('init_from') or '').replace('%20', ' ')) for i in root.iter('image')}
    pictures = {}
    for effect in root.iter('effect'):                      # effect -> the file its diffuse texture comes from
        params = {p.get('sid'): p for p in effect.iter('newparam')}
        tex = effect.find('.//diffuse/texture')
        name = tex.get('texture') if tex is not None else None
        for _ in range(3):                                  # sampler -> surface -> image
            if name in params:
                name = (params[name].findtext('.//source') or params[name].findtext('.//init_from') or '').strip()
        pictures[effect.get('id')] = images.get(name, '')
    of_material = {m.get('id'): pictures.get(ref(m.find('instance_effect').get('url')), '') for m in root.iter('material') if m.find('instance_effect') is not None}
    made = {}

    def material(mat_id):
        if mat_id not in made:
            picture = of_material.get(mat_id, '')
            made[mat_id] = _textured(mat_id or 'Plain', os.path.join(folder, picture) if picture else None,
                                     cut=any(word in picture.lower() for word in ('hair', 'eyebrow', 'eyelash', 'ponytail')))
        return made[mat_id]

    geometries = {g.get('id'): g for g in root.iter('geometry')}
    skins = {c.get('id'): c.find('skin') for c in root.iter('controller') if c.find('skin') is not None}
    out = []

    def build(geom, matrix, bound):
        mesh_el = geom.find('mesh')
        if mesh_el is None:
            return
        sources = {}
        for s in mesh_el.iter('source'):
            arr, acc = s.find('float_array'), s.find('.//accessor')
            if arr is not None and arr.text:
                sources[s.get('id')] = np.array(arr.text.split(), np.float32).reshape(-1, int(acc.get('stride', 3)) if acc is not None else 3)
        position_of = {v.get('id'): ref(v.find("input[@semantic='POSITION']").get('source')) for v in mesh_el.iter('vertices')}
        verts, faces, uvs, slots, mats = None, [], [], [], []
        for prim in list(mesh_el.iter('triangles')) + list(mesh_el.iter('polylist')) + list(mesh_el.iter('polygons')):
            inputs = {i.get('semantic'): (ref(i.get('source')), int(i.get('offset', 0))) for i in prim.findall('input') if i.get('set') in (None, '0')}
            step = max(off for _, off in inputs.values()) + 1
            pos_source = sources[position_of[inputs['VERTEX'][0]]]
            verts = pos_source[:, :3] if verts is None else verts
            uv_source = sources.get(inputs['TEXCOORD'][0]) if 'TEXCOORD' in inputs else None
            index = np.array(' '.join(p.text or '' for p in prim.findall('p')).split(), np.int64).reshape(-1, step)
            counts = [int(c) for c in prim.findtext('vcount').split()] if prim.find('vcount') is not None else [3] * (len(index) // 3)
            target = bound.get(prim.get('material'), prim.get('material'))
            if target not in mats:
                mats.append(target)
            at = 0
            for n in counts:
                corners = index[at:at + n]
                at += n
                if n < 3:
                    continue
                faces.append([int(c[inputs['VERTEX'][1]]) for c in corners])
                slots.append(mats.index(target))
                uvs.extend(uv_source[c[inputs['TEXCOORD'][1]], :2] if uv_source is not None else (0.0, 0.0) for c in corners)
        if verts is None or not faces:
            return
        mesh = bpy.data.meshes.new(geom.get('id') or 'Mesh')
        mesh.from_pydata([tuple(v) for v in verts], [], faces)
        layer = mesh.uv_layers.new(name='UVMap')
        for loop, uv in zip(layer.data, uvs):
            loop.uv = (float(uv[0]), float(uv[1]))
        for target in mats:
            mesh.materials.append(material(target))
        mesh.polygons.foreach_set('material_index', slots)
        mesh.polygons.foreach_set('use_smooth', [True] * len(faces))
        mesh.update()
        obj = bpy.data.objects.new(mesh.name, mesh)
        fix = Matrix.Rotation(math.pi / 2, 4, 'X') if y_up else Matrix.Identity(4)
        obj.matrix_world = Matrix.Scale(metre, 4) @ fix @ matrix
        out.append(obj)

    def visit(node, matrix):
        for t in node:
            if t.tag == 'matrix':
                matrix = matrix @ Matrix(np.array(t.text.split(), float).reshape(4, 4).tolist())
            elif t.tag == 'translate':
                matrix = matrix @ Matrix.Translation([float(v) for v in t.text.split()])
            elif t.tag == 'rotate':
                x, y, z, angle = [float(v) for v in t.text.split()]
                matrix = matrix @ Matrix.Rotation(math.radians(angle), 4, (x, y, z))
            elif t.tag == 'scale':
                x, y, z = [float(v) for v in t.text.split()]
                matrix = matrix @ Matrix.Diagonal((x, y, z, 1.0))
        for inst in node.findall('instance_geometry') + node.findall('instance_controller'):
            bound = {b.get('symbol'): ref(b.get('target')) for b in inst.iter('instance_material')}
            target, shape = ref(inst.get('url')), matrix
            if target in skins:
                bind = skins[target].findtext('bind_shape_matrix')
                if bind:
                    shape = matrix @ Matrix(np.array(bind.split(), float).reshape(4, 4).tolist())
                target = ref(skins[target].get('source'))
            if target in geometries:
                build(geometries[target], shape, bound)
        for child in node.findall('node'):
            visit(child, matrix)

    for scene in root.iter('visual_scene'):
        for node in scene.findall('node'):
            visit(node, Matrix.Identity(4))
    return out


def fuel(name):
    """A car or a person from the Gazebo Fuel set (see scripts/assets.js) as a collection to instance, like model().
    Centred on its footprint with its lowest point at zero. Which way it faces differs per file: look before placing."""
    slot = ('fuel', name)
    if slot not in _models:
        folder = os.path.join(ASSETS, 'fuel', name)
        files = os.listdir(folder)
        obj_file = next((f for f in files if f.lower().endswith('.obj')), None)
        if obj_file:
            before = set(bpy.data.objects)
            bpy.ops.wm.obj_import(filepath=os.path.join(folder, obj_file), forward_axis='Y', up_axis='Z')
            objects = [o for o in bpy.data.objects if o not in before]
            pictures, current = {}, None                    # the .mtl points at folders that are not kept: read its pictures by file name
            mtl = next((f for f in files if f.lower().endswith('.mtl')), None)
            for line in io_open(os.path.join(folder, mtl)) if mtl else []:
                bits = line.split()
                if bits[:1] == ['newmtl']:
                    current = ' '.join(bits[1:])
                elif bits[:1] == ['map_Kd'] and current:
                    pictures[current] = os.path.basename(bits[-1].replace('\\', '/'))
            for obj in objects:
                for owner in list(obj.users_collection):
                    owner.objects.unlink(obj)
                for k, old in enumerate(obj.data.materials):
                    picture = pictures.get(old.name.split('.')[0]) if old else None
                    if picture:
                        file = os.path.join(folder, picture)
                        if not os.path.exists(file):            # variants of one car leave shared pictures (the wheels) in the first one's folder
                            root = os.path.dirname(folder)
                            file = next((os.path.join(root, d, picture) for d in os.listdir(root) if os.path.exists(os.path.join(root, d, picture))), file)
                        obj.data.materials[k] = _textured(f'{name} {old.name}', file)
        else:
            objects = _collada(os.path.join(folder, next(f for f in files if f.lower().endswith('.dae'))), folder)
        group = bpy.data.collections.new('Fuel ' + name)
        corners = []
        for obj in objects:
            group.objects.link(obj)
            if obj.type == 'MESH':
                corners += [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        xs, ys, zs = [c.x for c in corners], [c.y for c in corners], [c.z for c in corners]
        group.instance_offset = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs))
        group['size'] = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
        _models[slot] = group
    return _models[slot]


def recolour(group, hue=0.5, value=1.0, only=None):
    """A copy of a model collection with its pictures shifted in hue (0.5 = as it is) or darkened, so one scanned car or
    person becomes several. only: words one of which must be in a picture's name for it to change (clothes, not skin)."""
    new = bpy.data.collections.new(group.name + ' recoloured')
    swapped = {}
    for obj in group.objects:
        copy = obj.copy()
        if obj.type == 'MESH':
            copy.data = obj.data.copy()
            for k, mat in enumerate(copy.data.materials):
                if mat is None:
                    continue
                if mat.name not in swapped:
                    tex = next((n for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image), None)
                    if tex is None or (only and not any(word in tex.image.name.lower() for word in only)):
                        swapped[mat.name] = mat
                    else:
                        fresh = mat.copy()
                        nodes, links = fresh.node_tree.nodes, fresh.node_tree.links
                        tex = next(n for n in nodes if n.type == 'TEX_IMAGE' and n.image)
                        bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
                        shift = nodes.new('ShaderNodeHueSaturation')
                        shift.inputs['Hue'].default_value, shift.inputs['Value'].default_value = hue, value
                        links.new(tex.outputs['Color'], shift.inputs['Color'])
                        links.new(shift.outputs[0], bsdf.inputs['Base Color'])
                        swapped[mat.name] = fresh
                copy.data.materials[k] = swapped[mat.name]
        new.objects.link(copy)
    new.instance_offset = group.instance_offset
    for key in group.keys():
        new[key] = group[key]
    return new


def io_open(file):
    with open(file, encoding='utf-8', errors='ignore') as handle:
        return handle.read().splitlines()


def place(group, at, turn=0.0, scale=1.0, name=None):
    """Stand one instance of a model() collection in the scene."""
    obj = bpy.data.objects.new(name or group.name, None)
    obj.instance_type, obj.instance_collection = 'COLLECTION', group
    obj.location, obj.rotation_euler, obj.scale = at, (0.0, 0.0, turn), (scale, scale, scale)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def parts(group):
    """The pieces of a modular kit by name, each with its size: [(object, (x, y, z)), ...]."""
    return [(o, tuple(round(v, 2) for v in o.dimensions)) for o in group.objects if o.type == 'MESH']


def look(name, at, target, lens=35.0, ortho=None, focus=None, fstop=2.8):
    """Place the active camera at `at`, looking at `target`. ortho = width in metres for a plan view.
    focus = distance in metres to keep sharp, for a shallow depth of field."""
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.clip_start, data.clip_end = 0.5, 30000
    if ortho:
        data.type = 'ORTHO'
        data.ortho_scale = ortho
    if focus:
        data.dof.use_dof = True
        data.dof.focus_distance = focus
        data.dof.aperture_fstop = fstop
    cam = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = at
    cam.rotation_euler = (Vector(target) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.scene.camera = cam
    return cam


def render(path, width=1600, height=900, samples=48, engine=None):
    """Render the active camera to a PNG. engine='CYCLES' is the photoreal one (slow, on the CPU);
    the default is EEVEE (seconds)."""
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = os.path.abspath(path)
    if os.path.exists(scene.render.filepath):               # a render that fails must not leave yesterday's picture to be mistaken for today's
        os.remove(scene.render.filepath)
    if engine == 'CYCLES':
        try:
            import addon_utils
            addon_utils.enable('cycles', default_set=False)
        except Exception:
            pass
        scene.render.engine = 'CYCLES'
        c = scene.cycles
        for key, value in (('samples', samples), ('use_adaptive_sampling', True), ('adaptive_threshold', 0.04), ('use_denoising', True),
                           ('denoiser', 'OPENIMAGEDENOISE'), ('max_bounces', 8), ('diffuse_bounces', 3), ('glossy_bounces', 3),
                           ('transmission_bounces', 6), ('transparent_max_bounces', 28), ('volume_bounces', 0),
                           ('caustics_reflective', False), ('caustics_refractive', False)):
            try:
                setattr(c, key, value)
            except Exception:
                pass
        bpy.ops.render.render(write_still=True)
        return 'CYCLES'
    last = None
    for name in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT', 'BLENDER_WORKBENCH'):
        try:
            scene.render.engine = name
            if name != 'BLENDER_WORKBENCH':
                scene.eevee.taa_render_samples = samples
            bpy.ops.render.render(write_still=True)
            return name
        except Exception as error:          # try the next engine
            last = error
    raise last


def export(path):
    """Save .glb (opens in Roblox, Unity, Godot, the web) or .blend / .fbx / .obj by extension."""
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    ext = os.path.splitext(path)[1].lower()
    if ext == '.blend':
        bpy.ops.wm.save_as_mainfile(filepath=path)
        return path
    haze = bpy.data.objects.get('Haze')                     # the fog box is for the pictures, not for the game
    if haze:
        bpy.data.objects.remove(haze)
    if ext == '.glb':
        bpy.ops.export_scene.gltf(filepath=path, export_format='GLB')
    elif ext == '.fbx':
        bpy.ops.export_scene.fbx(filepath=path)
    elif ext == '.obj':
        bpy.ops.wm.obj_export(filepath=path)
    return path
