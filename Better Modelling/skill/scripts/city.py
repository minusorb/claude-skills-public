"""An original coastal city: beach and pier, port, downtown towers, mid-rise streets, houses, hills.

    blender -b -P city.py -- --detail quick|standard|ultra --seed 7 --out out

Everything is placed by rule from the seed, so a new seed is a new city and the same seed is the same city.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import Scene, daylight, export, look, mood, render  # noqa: E402

BAY, FLOOR = 3.0, 3.4
TILE = {}


def parse():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument('--detail', default='standard', choices=['quick', 'standard', 'ultra'])
    p.add_argument('--seed', type=int, default=7)
    p.add_argument('--out', default='out')
    p.add_argument('--size', type=float, default=0.0, help='side of the city in metres; 0 picks one for the detail level')
    p.add_argument('--time', default='day', choices=['day', 'golden', 'dawn', 'overcast', 'dusk'])
    p.add_argument('--engine', default='eevee', choices=['eevee', 'cycles'], help='cycles is photoreal and takes minutes')
    p.add_argument('--only', default='', help='comma-separated pictures: hero,top,downtown,street')
    p.add_argument('--no-export', action='store_true')
    return p.parse_args(argv)


def materials(sc):
    flat, surf = sc.flat, sc.surface
    surf('asphalt', 'asphalt')
    flat('paint', (0.88, 0.88, 0.84), 0.55)
    flat('paint_y', (0.9, 0.72, 0.2), 0.55)
    surf('sidewalk', 'paving')
    surf('concrete', 'concrete')
    surf('grass', 'grass')
    surf('scrub', 'scrub')
    surf('field', 'grass', (1.15, 1.1, 0.9))
    surf('field2', 'scrub', (1.1, 1.0, 0.85))
    surf('sand', 'sand')
    surf('sea', 'water')
    flat('pool', (0.15, 0.6, 0.8), 0.05)
    surf('wood', 'planks')
    flat('metal', (0.42, 0.44, 0.46), 0.35, 0.8)
    flat('dark', (0.05, 0.06, 0.07), 0.2)
    surf('roof_grey', 'gravel')
    surf('roof_tile', 'tiles')
    surf('roof_white', 'concrete', (1.45, 1.45, 1.45))
    flat('trunk', (0.3, 0.22, 0.16), 0.9)
    flat('leaf', (0.15, 0.33, 0.13), 0.85)
    flat('leaf2', (0.25, 0.41, 0.14), 0.85)
    flat('leaf3', (0.1, 0.26, 0.16), 0.85)
    flat('palm', (0.2, 0.4, 0.17), 0.8)
    flat('lamp', (1.0, 0.95, 0.8), 0.4, emit=(1.0, 0.9, 0.7, 3.0))
    flat('red', (0.8, 0.08, 0.06), 0.4, emit=(1.0, 0.1, 0.05, 2.0))
    flat('hull', (0.1, 0.16, 0.3), 0.5)
    flat('crane', (0.85, 0.42, 0.1), 0.5)
    for i, c in enumerate([(0.72, 0.08, 0.08), (0.9, 0.9, 0.9), (0.06, 0.06, 0.08), (0.12, 0.26, 0.56), (0.55, 0.56, 0.58), (0.85, 0.68, 0.12), (0.08, 0.36, 0.28), (0.45, 0.12, 0.36)]):
        flat(f'car{i}', c, 0.22, 0.55)
    for i, c in enumerate([(0.7, 0.2, 0.15), (0.15, 0.35, 0.6), (0.2, 0.5, 0.3), (0.85, 0.6, 0.15), (0.6, 0.6, 0.6), (0.4, 0.2, 0.5)]):
        flat(f'box{i}', c, 0.6, 0.3)
    surf('f_metal', 'sheet')
    TILE['f_metal'] = (4.0, 4.0)

    def facade(name, wall, glass, bays=8, floors=8, bay=BAY, floor=FLOOR, **kw):
        sc.facade(name, wall, glass, bays, floors, **kw)
        TILE[name] = (bays * bay, floors * floor)

    curtain = dict(win=(0.86, 0.72), vary=0.34, blinds=0.05, lit=0.02, band=0.24)
    facade('f_glass', (0.6, 0.63, 0.66), (0.1, 0.2, 0.31), mullion=(0.55, 0.58, 0.6), **curtain)
    facade('f_glass2', (0.2, 0.24, 0.24), (0.07, 0.19, 0.18), mullion=(0.3, 0.34, 0.34), **curtain)
    facade('f_glass3', (0.42, 0.36, 0.28), (0.2, 0.14, 0.08), mullion=(0.5, 0.42, 0.3), **curtain)
    facade('f_office', (0.74, 0.72, 0.68), (0.2, 0.3, 0.4), win=(0.62, 0.5), band=0.08)
    facade('f_brick', (0.56, 0.3, 0.23), (0.17, 0.22, 0.28), win=(0.44, 0.55), brick=True)
    facade('f_pink', (0.9, 0.72, 0.66), (0.2, 0.3, 0.38), win=(0.5, 0.5), band=0.06)
    facade('f_teal', (0.6, 0.8, 0.78), (0.2, 0.3, 0.38), win=(0.5, 0.5), band=0.06)
    facade('f_cream', (0.92, 0.86, 0.7), (0.2, 0.28, 0.36), win=(0.5, 0.5), band=0.06)
    facade('f_shop', (0.18, 0.18, 0.2), (0.3, 0.42, 0.5), bays=8, floors=1, floor=4.2, win=(0.84, 0.66), lit=0.12, blinds=0.0)
    for name, wall in (('f_house_a', (0.93, 0.91, 0.86)), ('f_house_b', (0.85, 0.78, 0.64)), ('f_house_c', (0.7, 0.8, 0.86))):
        facade(name, wall, (0.18, 0.24, 0.3), bays=4, floors=2, floor=3.0, win=(0.4, 0.44))


def main():
    a = parse()
    D = {'quick': 0, 'standard': 1, 'ultra': 2}[a.detail]
    S = a.size or (560.0, 1050.0, 1650.0)[D]
    sc = Scene(a.seed)
    R = sc.rng
    materials(sc)
    half, coast = S / 2, -S / 2 + 20                      # coast: the y where land meets the sand
    cbd = (R.uniform(-0.1, 0.12) * S, R.uniform(0.0, 0.1) * S)
    port_x = -0.2 * S                                     # everything west of this on the shore is the port

    # ---------- small things ----------
    def car(x, y, rot, z=0.0):
        colour = f'car{R.randrange(8)}'
        sc.box(colour, x, y, z + 0.3, 4.3, 1.8, 0.7, rot)
        c, s = math.cos(rot), math.sin(rot)
        sc.box('dark', x - 0.25 * c, y - 0.25 * s, z + 1.0, 2.3, 1.6, 0.55, rot, top=colour)
        for k in (-1.35, 1.35):
            sc.box('dark', x + k * c, y + k * s, z, 0.7, 1.9, 0.62, rot)

    def lamp(x, y, dx, dy):
        sc.cyl('metal', x, y, 0.15, 0.12, 8.0, 5, r_top=0.08)
        sc.box('metal', x + dx * 1.1, y + dy * 1.1, 8.1, 2.2 if dx else 0.14, 2.2 if dy else 0.14, 0.14)
        sc.box('lamp', x + dx * 2.0, y + dy * 2.0, 7.95, 0.7 if dx else 0.32, 0.7 if dy else 0.32, 0.14)

    def tree(x, y, z=0.15, s=1.0):
        s *= R.uniform(0.8, 1.25)
        leaf = R.choice(['leaf', 'leaf', 'leaf2', 'leaf3'])
        sc.cyl('trunk', x, y, z, 0.2 * s, 3.0 * s, 5, r_top=0.14 * s)
        sc.blob(leaf, x, y, z + 4.4 * s, 2.3 * s, 2.0 * s, 6, 3)
        sc.blob(leaf, x + R.uniform(-1, 1) * s, y + R.uniform(-1, 1) * s, z + 5.6 * s, 1.5 * s, 1.3 * s, 5, 3)

    def palm(x, y, z=0.15):
        h = R.uniform(7.0, 11.0)
        lx, ly = R.uniform(-0.6, 0.6), R.uniform(-0.6, 0.6)
        sc.cyl('trunk', x, y, z, 0.26, h * 0.5, 5, r_top=0.21)
        sc.cyl('trunk', x + lx * 0.4, y + ly * 0.4, z + h * 0.5, 0.21, h * 0.5, 5, r_top=0.15)
        tx, ty, tz = x + lx, y + ly, z + h
        start = R.random() * 6.28
        for k in range(7):
            ang = start + k * 0.9
            dx, dy = math.cos(ang), math.sin(ang)
            sc.face('palm', [(tx, ty, tz), (tx + dx * 1.9 - dy * 0.55, ty + dy * 1.9 + dx * 0.55, tz + 0.5),
                             (tx + dx * 3.8, ty + dy * 3.8, tz - 1.3), (tx + dx * 1.9 + dy * 0.55, ty + dy * 1.9 - dx * 0.55, tz + 0.5)])

    def roof_units(x, y, z, w, l):
        for _ in range(R.randint(1, 3 + D)):
            sc.box('metal', x + R.uniform(-0.32, 0.32) * w, y + R.uniform(-0.32, 0.32) * l, z, R.uniform(1.6, 3.2), R.uniform(1.4, 2.6), R.uniform(1.0, 1.8))
        if R.random() < 0.2:
            tx, ty = x + R.uniform(-0.3, 0.3) * w, y + R.uniform(-0.3, 0.3) * l
            sc.cyl('metal', tx, ty, z, 0.15, 1.6, 4)
            sc.cyl('wood', tx, ty, z + 1.6, 1.5, 2.4, 8)
            sc.cyl('roof_grey', tx, ty, z + 4.0, 1.7, 0.9, 8, r_top=0.0)

    def billboard(x, y, z, rot):
        c, s = math.cos(rot), math.sin(rot)
        for k in (-3.5, 3.5):
            sc.cyl('metal', x + k * c, y + k * s, z, 0.2, 7.0, 4)
        sc.box(f'car{R.randrange(8)}', x, y, z + 7.0, 10.0, 0.4, 4.2, rot, top='metal')

    # ---------- buildings ----------
    def tower(x0, y0, x1, y1, d):
        w, l, x, y = x1 - x0 - 4, y1 - y0 - 4, (x0 + x1) / 2, (y0 + y1) / 2
        height = max(34.0, (275 - 1150 * d) * R.uniform(0.45, 1.2))
        mat = R.choice(['f_glass', 'f_glass', 'f_glass2', 'f_glass3', 'f_office'])
        shape = R.choice(['box', 'box', 'octa', 'round']) if min(w, l) > 16 else 'box'
        z = 0.15
        if R.random() < 0.6:
            sc.box('f_shop', x, y, z, w, l, 4.2, top='roof_grey', tile=TILE['f_shop'])
            sc.box(mat, x, y, z + 4.2, w, l, 4.2, top='roof_grey', tile=TILE[mat])
            z += 8.4
            w, l = w * 0.84, l * 0.84
        tiers, left = R.choice([1, 2, 2, 3]), height
        for t in range(tiers):
            th = left * R.uniform(0.5, 0.72) if t < tiers - 1 else left
            sc.box(mat, x, y, z, w, l, th, top='roof_grey', tile=TILE[mat], shape=shape)
            sc.box('concrete', x, y, z + th, w + 0.5, l + 0.5, 0.6, top='roof_grey', shape=shape)
            z, left = z + th + 0.6, left - th
            if t < tiers - 1:
                w, l = w * R.uniform(0.72, 0.88), l * R.uniform(0.72, 0.88)
        sc.box('concrete', x, y, z, w * 0.5, l * 0.5, 4.5, top='roof_grey')
        roof_units(x, y, z, w, l)
        if height > 130:
            sc.cyl('metal', x, y, z + 4.5, 0.5, R.uniform(18, 42), 5, r_top=0.06)

    def midrise(x0, y0, x1, y1):
        w, l, x, y = x1 - x0 - 3, y1 - y0 - 3, (x0 + x1) / 2, (y0 + y1) / 2
        floors = R.randint(3, 10)
        mat = R.choice(['f_brick', 'f_brick', 'f_office', 'f_pink', 'f_cream'])
        sc.box('f_shop', x, y, 0.15, w, l, 4.2, top='roof_grey', tile=TILE['f_shop'])
        top = 4.35 + floors * FLOOR
        sc.box(mat, x, y, 4.35, w, l, floors * FLOOR, top='roof_grey', tile=TILE[mat])
        sc.box('concrete', x, y, top, w + 0.6, l + 0.6, 0.5, top='roof_grey')
        if D:
            sc.box(f'car{R.randrange(8)}', x, y0 + 1.0, 3.3, w * 0.8, 1.6, 0.25)      # an awning over the shop
            roof_units(x, y, top + 0.5, w, l)
            if D > 1 and R.random() < 0.08:
                billboard(x, y, top + 0.5, R.choice([0.0, 1.57]))

    def house(x0, y0, x1, y1, z=0.17, yard=True):
        w, l, x, y = x1 - x0, y1 - y0, (x0 + x1) / 2, (y0 + y1) / 2
        if yard:
            sc.ground('grass', x0 + 0.4, y0 + 0.4, x1 - 0.4, y1 - 0.4, z - 0.01)
        bw, bl = min(R.uniform(9, 13), w - 5), min(R.uniform(7.5, 10), l - 6)
        if bw < 5 or bl < 5:
            return tree(x, y) if D else None
        wall = R.choice(['f_house_a', 'f_house_b', 'f_house_c'])
        roof = R.choice(['roof_tile', 'roof_tile', 'roof_grey'])
        hx, hy = x - (w - bw) / 2 + 2.2, y + R.uniform(-1.0, 1.0)
        sc.gable(wall, roof, hx, hy, z, bw, bl, R.choice([3.0, 3.0, 6.0]), R.uniform(1.6, 2.6), tile=TILE[wall])
        if D and w - bw > 7:
            gx = x1 - 3.2
            sc.box(wall, gx, hy, z, 4.6, 6.0, 2.8, top='roof_grey', tile=TILE[wall])        # garage
            sc.ground('concrete', gx - 1.8, y0 + 0.4, gx + 1.8, hy - 3.0, z + 0.01)
            if R.random() < 0.5:
                car(gx, (y0 + hy - 3.0) / 2, 1.5708, z)
        if D and R.random() < 0.7:
            tree(R.uniform(x0 + 2, x1 - 2), R.choice([y0 + 2.2, y1 - 2.2]), z, 0.8)
        if D > 1 and R.random() < 0.12 and l - bl > 9:
            sc.ground('sidewalk', hx - 4, y1 - 6.5, hx + 4, y1 - 1.5, z + 0.01)
            sc.ground('pool', hx - 3.2, y1 - 5.8, hx + 3.2, y1 - 2.2, z + 0.03)

    def hotel(x0, y0, x1, y1):
        w, l, x, y = x1 - x0 - 5, y1 - y0 - 14, (x0 + x1) / 2, (y0 + y1) / 2 + 4
        floors = R.randint(6, 17)
        mat = R.choice(['f_pink', 'f_teal', 'f_cream'])
        sc.box('f_shop', x, y, 0.15, w, l, 4.2, top='roof_white', tile=TILE['f_shop'])
        sc.box(mat, x, y, 4.35, w * 0.9, l * 0.85, floors * FLOOR, top='roof_white', tile=TILE[mat])
        if D:
            for f in range(1, floors + 1):                                               # balconies face the sea
                sc.box('roof_white', x, y - l * 0.425 - 0.7, 4.35 + f * FLOOR - 0.2, w * 0.9, 1.4, 0.18)
            sc.ground('pool', x - w * 0.3, y0 + 2.5, x + w * 0.3, y0 + 8.5, 0.19)
            for k in range(3):
                palm(x0 + 3 + k * (x1 - x0 - 6) / 2, y0 + 1.4)
            roof_units(x, y, 4.35 + floors * FLOOR, w * 0.9, l * 0.85)

    def containers(x0, y0, x1, y1):
        y = y0 + 2
        while y + 2.6 < y1:
            x = x0 + 7
            while x + 6.5 < x1:
                if R.random() < 0.8:
                    for level in range(R.randint(1, 4)):
                        sc.box(f'box{R.randrange(6)}', x, y, 0.16 + level * 2.6, 12.2, 2.44, 2.59)
                x += 12.8
            y += 2.9 if R.random() < 0.7 else 9.0

    def warehouse(x0, y0, x1, y1):
        w, l, x, y = x1 - x0, y1 - y0, (x0 + x1) / 2, (y0 + y1) / 2
        sc.ground('asphalt', x0, y0, x1, y1, 0.16)
        if R.random() < 0.45 and D:
            return containers(x0 + 2, y0 + 2, x1 - 2, y1 - 2)
        bw, bl, h = w * R.uniform(0.6, 0.85), l * R.uniform(0.55, 0.8), R.uniform(8, 13)
        sc.box('f_metal', x, y, 0.16, bw, bl, h, top='roof_white', tile=TILE['f_metal'])
        if D:
            for k in range(int(bw // 9)):
                sc.box('roof_white', x - bw / 2 + 4.5 + k * 9, y, 0.16 + h, 1.2, bl * 0.9, 0.9, top='roof_grey')
            if D > 1 and R.random() < 0.4:
                for k in range(R.randint(1, 3)):
                    sx = x - bw / 2 - 4.0
                    sc.cyl('roof_white', sx, y0 + 6 + k * 7.5, 0.16, 3.0, R.uniform(12, 18), 10)

    def park(x0, y0, x1, y1):
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        sc.ground('grass', x0, y0, x1, y1, 0.16)
        sc.ground('sand', x0, y - 1.5, x1, y + 1.5, 0.17)
        sc.ground('sand', x - 1.5, y0, x + 1.5, y1, 0.17)
        rx, ry = (x1 - x0) * 0.16, (y1 - y0) * 0.12
        px, py = x + (x1 - x0) * 0.24, y + (y1 - y0) * 0.22
        sc.face('pool', [(px + math.cos(k * 0.3927) * rx, py + math.sin(k * 0.3927) * ry, 0.18) for k in range(16)])
        sc.cyl('sidewalk', x, y, 0.16, 7.0, 0.3, 12)
        sc.cyl('concrete', x, y, 0.46, 2.4, 0.7, 10)
        sc.cyl('pool', x, y, 1.16, 2.1, 0.05, 10)
        for _ in range(int((x1 - x0) * (y1 - y0) / (260 - 70 * D))):
            tx, ty = R.uniform(x0 + 3, x1 - 3), R.uniform(y0 + 3, y1 - 3)
            if abs(tx - x) > 3 and abs(ty - y) > 3 and math.hypot((tx - px) / (rx + 2), (ty - py) / (ry + 2)) > 1:
                tree(tx, ty, 0.16)

    def parking(x0, y0, x1, y1):
        sc.ground('asphalt', x0, y0, x1, y1, 0.16)
        y = y0 + 3
        while y + 5.5 < y1:
            x = x0 + 2
            while x + 2.6 < x1:
                sc.ground('paint', x - 0.06, y, x + 0.06, y + 5.0, 0.17)
                if D and R.random() < 0.55:
                    car(x + 1.3, y + 2.5, 1.5708, 0.16)
                x += 2.6
            y += 11.5

    def split(rect, target, out):
        x0, y0, x1, y1 = rect
        w, h = x1 - x0, y1 - y0
        if w <= target * 1.5 and h <= target * 1.5:
            return out.append(rect)
        if w >= h:
            m = x0 + w * R.uniform(0.42, 0.58)
            split((x0, y0, m, y1), target, out), split((m, y0, x1, y1), target, out)
        else:
            m = y0 + h * R.uniform(0.42, 0.58)
            split((x0, y0, x1, m), target, out), split((x0, m, x1, y1), target, out)

    # ---------- streets ----------
    def lines(lo, hi, centre):
        out, p, i = [], lo, 0
        while p <= hi + 1:
            out.append([p, 24.0 if i % 4 == 0 else 12.0])
            p += R.uniform(64, 92) if abs(p - centre) < 0.2 * S else R.uniform(88, 128)
            i += 1
        return out

    xs, ys = lines(-half, half, cbd[0]), lines(coast + 34, half, cbd[1])
    west, east, south, north = xs[0][0] - xs[0][1] / 2, xs[-1][0] + xs[-1][1] / 2, ys[0][0] - ys[0][1] / 2, ys[-1][0] + ys[-1][1] / 2

    def street(vertical, pos, width, a0, a1):
        """Markings, lights, trees and cars for one stretch of road between two crossings."""
        at = (lambda along, across: (pos + across, along)) if vertical else (lambda along, across: (along, pos + across))
        rot = 1.5708 if vertical else 0.0

        def strip(mat, s0, s1, c0, c1, z=0.012):
            (xa, ya), (xb, yb) = at(s0, c0), at(s1, c1)
            sc.ground(mat, min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb), z)

        for end, sign in ((a0, 1), (a1, -1)):                                             # zebra crossings
            k = -width / 2 + 1.0
            while k < width / 2 - 1.0:
                strip('paint', end + sign * 1.0, end + sign * 4.0, k, k + 0.55)
                k += 1.15
        avenue = width > 20
        if avenue:
            strip('sidewalk', a0 + 9, a1 - 9, -0.9, 0.9, 0.2)
            offsets = (-6.0, 6.0)
        else:
            offsets = (0.0,)
        s = a0 + 7
        while s + 3 < a1 - 7:                                                             # lane dashes
            for o in offsets:
                strip('paint' if avenue else 'paint_y', s, s + 3, o - 0.08, o + 0.08)
            s += 9
        if avenue and D:
            s = a0 + 14
            while s < a1 - 12:
                palm(*at(s, 0.0), 0.2)
                s += 17
        edge = width / 2
        s, flip = a0 + 12, 1
        while s < a1 - 8:                                                                 # street lights, alternating sides
            x, y = at(s, flip * (edge + 0.9))
            lamp(x, y, -flip if vertical else 0, 0 if vertical else -flip)
            s += 36 if D else 70
            flip = -flip
        if D:
            chance = 0.2 + 0.16 * D
            for side in (-1, 1):
                s = a0 + 10
                while s < a1 - 10:
                    if R.random() < chance:
                        car(*at(s, side * (edge - 1.25)), rot)
                    s += 6.2
            for _ in range(R.randint(0, D + (2 if avenue else 0))):                        # traffic
                lane = R.choice([-1, 1]) * (3.0 if not avenue else R.choice([3.4, 8.0]))
                car(*at(R.uniform(a0 + 8, a1 - 8), lane), rot)

    sc.ground('scrub', -half - 12000, coast + 22, half + 12000, north + 14000, -0.06, tile=170)
    for p, w in xs:
        ext = 320 if w > 20 else 0
        sc.ground('asphalt', p - w / 2, south, p + w / 2, north + ext, 0.0)
        for j in range(len(ys) - 1):
            street(True, p, w, ys[j][0] + ys[j][1] / 2, ys[j + 1][0] - ys[j + 1][1] / 2)
    for p, w in ys:
        ext = 320 if w > 20 else 0
        sc.ground('asphalt', west - ext, p - w / 2, east + ext, p + w / 2, 0.0)
        for i in range(len(xs) - 1):
            street(False, p, w, xs[i][0] + xs[i][1] / 2, xs[i + 1][0] - xs[i + 1][1] / 2)

    if D:                                                                                 # fields and copses beyond the last street
        for _ in range(26 * D):
            fx = R.choice([R.uniform(west - 700, west - 60), R.uniform(east + 60, east + 700)])
            fy = R.uniform(coast + 60, north)
            fw, fl = R.uniform(40, 140), R.uniform(40, 140)
            sc.ground(R.choice(['field', 'field2', 'grass']), fx - fw / 2, fy - fl / 2, fx + fw / 2, fy + fl / 2, -0.04)
            for _ in range(R.randint(0, 5)):
                tree(fx + R.uniform(-fw, fw) * 0.6, fy + R.uniform(-fl, fl) * 0.6, -0.05, R.uniform(0.9, 1.5))

    # ---------- blocks ----------
    counts = {}
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            x0, x1 = xs[i][0] + xs[i][1] / 2, xs[i + 1][0] - xs[i + 1][1] / 2
            y0, y1 = ys[j][0] + ys[j][1] / 2, ys[j + 1][0] - ys[j + 1][1] / 2
            if x1 - x0 < 24 or y1 - y0 < 24:
                continue
            x, y = (x0 + x1) / 2, (y0 + y1) / 2
            d = math.hypot(x - cbd[0], y - cbd[1]) / S
            if j == 0:
                kind = 'port' if x < port_x else 'beach'
            elif j == 1 and x < port_x:
                kind = 'port'
            elif d < 0.17:
                kind = 'downtown'
            elif d < 0.35:
                kind = 'mid'
            else:
                kind = 'res'
            roll = R.random()
            if kind in ('downtown', 'mid') and roll < 0.05:
                kind = 'parking'
            elif kind in ('downtown', 'mid', 'res') and roll < 0.12:
                kind = 'park'
            counts[kind] = counts.get(kind, 0) + 1
            sc.box('sidewalk', x, y, 0.0, x1 - x0, y1 - y0, 0.15)
            lot = (x0 + 3.2, y0 + 3.2, x1 - 3.2, y1 - 3.2)
            if D and kind in ('mid', 'res', 'downtown', 'park'):                            # trees along the kerb
                step = 15 if D > 1 else 26
                for k in range(int((x1 - x0 - 8) // step)):
                    tree(x0 + 5 + k * step, y0 + 1.3, 0.15, 0.75)
                    tree(x0 + 5 + k * step, y1 - 1.3, 0.15, 0.75)
                for k in range(int((y1 - y0 - 8) // step)):
                    tree(x0 + 1.3, y0 + 5 + k * step, 0.15, 0.75)
                    tree(x1 - 1.3, y0 + 5 + k * step, 0.15, 0.75)
            if kind == 'park':
                park(*lot)
                continue
            if kind == 'parking':
                parking(*lot)
                continue
            parcels = []
            split(lot, {'downtown': 34, 'mid': 22, 'res': 15, 'beach': 34, 'port': 52}[kind], parcels)
            for rect in parcels:
                if kind == 'downtown':
                    tower(*rect, d)
                elif kind == 'mid':
                    midrise(*rect)
                elif kind == 'res':
                    house(*rect)
                elif kind == 'beach':
                    hotel(*rect)
                else:
                    warehouse(*rect)

    # ---------- shore ----------
    sc.ground('sea', -half - 12000, coast - 14000, half + 12000, coast - 58, -0.3, tile=26)
    sc.ground('roof_white', -half - 12000, coast - 62, half + 12000, coast - 57, -0.28)
    sc.face('sand', [(-half - 12000, coast - 75, -0.6), (half + 12000, coast - 75, -0.6), (half + 12000, coast + 22, 0.05), (-half - 12000, coast + 22, 0.05)])
    sc.ground('sidewalk', port_x, coast, east + 30, coast + 22, 0.12)
    sc.ground('concrete', west - 260, coast - 75, port_x, coast + 22, 0.35)                # the quay
    x = port_x + 6
    while x < east + 24:
        palm(x, coast + 3.0, 0.12)
        if D:
            lamp(x + 7, coast + 19.5, 0, -1)
        x += 14 if D else 30
    pier_x = R.uniform(0.05, 0.3) * S
    sc.box('wood', pier_x, coast - 85, 3.0, 11.0, 190.0, 0.5)
    for k in range(16):
        for side in (-4.6, 4.6):
            sc.cyl('trunk', pier_x + side, coast - 176 + k * 12, -3.0, 0.35, 6.0, 5)
    sc.cyl('roof_white', pier_x, coast - 170, 3.5, 9.0, 4.5, 10)
    sc.cyl('roof_tile', pier_x, coast - 170, 8.0, 10.8, 4.0, 10, r_top=0.0)
    if D:
        for _ in range(40 * D):                                                           # umbrellas on the sand
            ux, uy = R.uniform(port_x + 20, east), R.uniform(coast - 48, coast - 8)
            sc.cyl('metal', ux, uy, -0.2, 0.05, 2.3, 4)
            sc.cyl(f'car{R.randrange(8)}', ux, uy, 1.9, 1.5, 0.5, 8, r_top=0.0)
        for k in range(3 + D):
            lx = port_x + 60 + k * (east - port_x - 80) / (3 + D)
            for dx in (-1, 1):
                for dy in (-1, 1):
                    sc.cyl('wood', lx + dx, coast - 30 + dy, -0.2, 0.1, 2.6, 4)
            sc.box('roof_white', lx, coast - 30, 2.4, 3.0, 3.0, 2.0, top='roof_tile')
        for k in range(2 + D):                                                            # gantry cranes on the quay
            cx = west - 180 + k * (port_x - west + 120) / (2 + D)
            for dx in (-7, 7):
                for dy in (-52, -40):
                    sc.box('crane', cx + dx, coast + dy, 0.35, 1.2, 1.2, 30.0)
            sc.box('crane', cx, coast - 46, 30.0, 16.0, 14.0, 2.5)
            sc.box('crane', cx, coast - 78, 31.0, 2.4, 62.0, 2.0)
            sc.box('roof_white', cx, coast - 62, 27.6, 3.0, 4.0, 2.4)
        hx = west - 60                                                                    # a moored container ship
        hull = [(hx - 85, coast - 110), (hx + 70, coast - 110), (hx + 96, coast - 97), (hx + 70, coast - 84), (hx - 85, coast - 84)]
        sc.prism('hull', hull, -0.3, 6.5, top='roof_grey')
        sc.box('roof_white', hx - 70, coast - 97, 6.5, 14.0, 20.0, 14.0, top='roof_grey')
        sc.cyl('crane', hx - 72, coast - 97, 20.5, 1.8, 5.0, 8)
        for k in range(10):
            for row in range(7):
                for level in range(R.randint(1, 4)):
                    sc.box(f'box{R.randrange(6)}', hx - 52 + k * 12.6, coast - 106.5 + row * 3.1, 6.5 + level * 2.6, 12.2, 2.44, 2.59)
        for _ in range(4 * D):                                                            # small boats
            bx, by = R.uniform(port_x, east), R.uniform(coast - 330, coast - 130)
            br = R.random() * 6.28
            sc.box('roof_white', bx, by, -0.3, 7.5, 2.4, 1.1, br)
            sc.box('dark', bx - math.cos(br), by - math.sin(br), 0.8, 2.6, 1.8, 1.1, br, top='roof_white')

    # ---------- elevated road ----------
    if D and len(ys) > 5:
        fy = ys[4][0]
        sc.box('concrete', (west + east) / 2, fy, 8.0, east - west + 300, 17.0, 1.2, top='asphalt')
        for side in (-8.3, 8.3):
            sc.box('concrete', (west + east) / 2, fy + side, 9.2, east - west + 300, 0.4, 1.0)
        x = west - 140
        while x < east + 150:
            sc.box('concrete', x, fy, 0.2, 1.8, 1.8, 7.8)
            sc.ground('paint', x - 1.5, fy - 0.08, x + 1.5, fy + 0.08, 9.22)
            x += 28
        for sign in (-1, 1):
            xe = (west + east) / 2 + sign * (east - west + 300) / 2
            pts = [(xe, fy - 8.5, 9.2), (xe + sign * 110, fy - 8.5, 0.0), (xe + sign * 110, fy + 8.5, 0.0), (xe, fy + 8.5, 9.2)]
            sc.face('asphalt', pts if sign > 0 else pts[::-1])
        for _ in range(14 * D):
            car(R.uniform(west - 120, east + 120), fy + R.choice([-5.5, -2.0, 2.0, 5.5]), 0.0, 9.2)

    # ---------- hills ----------
    base = north + 40
    span = max(S * 0.6, 420.0)

    def height(px, py):
        t = min(1.0, max(0.0, (py - base) / span))
        t = t * t * (3 - 2 * t)
        return S * 0.14 * t * (0.62 + 0.38 * math.sin(px * 0.0052 + 1.3) * math.cos(py * 0.004 + 0.4)) + 13 * t * math.sin(px * 0.017) * math.sin(py * 0.013)

    sc.grid('scrub', west - 500, base, east + 500, base + span * 1.6, 46 if D else 22, 22 if D else 10, height, tile=170)
    if D:
        for _ in range(170 * D):
            tx, ty = R.uniform(west - 400, east + 400), R.uniform(base + 10, base + span * 1.5)
            tree(tx, ty, height(tx, ty) - 0.3, R.uniform(0.9, 1.6))
        for _ in range(9 * D):                                                            # villas on the slopes
            vx, vy = R.uniform(west, east), R.uniform(base + 30, base + span * 0.75)
            vz = height(vx, vy)
            sc.box('concrete', vx, vy, vz - 6.0, 22.0, 18.0, 6.0)
            house(vx - 10, vy - 8, vx + 10, vy + 8, vz + 0.02, yard=False)
        mx, my = (west + east) / 2 + R.uniform(-200, 200), base + span * 1.05
        sc.cyl('metal', mx, my, height(mx, my) - 1, 1.1, 64.0, 5, r_top=0.12)
        sc.cyl('lamp', mx, my, height(mx, my) + 63, 0.5, 0.8, 5)

    # ---------- output ----------
    objects, tris = sc.build(smooth=('leaf', 'leaf2', 'leaf3', 'scrub'))
    light = mood(a.time)
    if a.time == 'day':
        light.update(elevation=38.0, azimuth=205.0)
    if a.engine == 'cycles':
        light.update(haze=0.0, sky=light['sky'] * 2.4, exposure=light['exposure'] + 0.9)        # a city needs open shade, not fog
    else:
        light.update(sun=light['sun'] * 0.68, sky=light['sky'] * 0.8, haze=0.00004, exposure=light['exposure'] - 0.4, reflections=False)
    daylight(**light)
    os.makedirs(a.out, exist_ok=True)
    avenue = min((p for p, w in xs if w > 20), key=lambda p: abs(p - cbd[0]))
    shots = {
        'hero': ((0.6 * S, coast - 0.5 * S, 0.34 * S), (cbd[0] * 0.5, cbd[1] * 0.4 - 0.06 * S, 25.0), 32, None),
        'top': ((0.0, 0.08 * S, 4000.0), (0.0, 0.08 * S, 0.0), 35, S * 2.25),
        'downtown': ((cbd[0] + 0.2 * S, cbd[1] - 0.3 * S, 0.12 * S), (cbd[0], cbd[1], 50.0), 35, None),
        'street': ((avenue + 3.4, cbd[1] - 0.17 * S, 1.75), (avenue + 3.4, cbd[1] + 0.2 * S, 24.0), 24, None),
    }
    engine = ''
    for name, (at, target, lens, ortho) in shots.items():
        if a.only and name not in a.only.split(','):
            continue
        look(name, at, target, lens, ortho)
        engine = render(os.path.join(a.out, f'{name}.png'), samples=72 if a.engine == 'cycles' else 48, engine='CYCLES' if a.engine == 'cycles' else None)
    if not a.no_export:
        export(os.path.join(a.out, 'city.blend'))
        export(os.path.join(a.out, 'city.glb'))
    print(f'CITY detail={a.detail} seed={a.seed} time={a.time} size={S:.0f}m objects={objects} triangles={tris} engine={engine} blocks={counts} out={os.path.abspath(a.out)}')


main()
