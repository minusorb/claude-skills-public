"""A pool break with real physics, rendered photoreal.

    blender -b -P pool.py -- --seed 3 --cloth blue --out out [--film]

The rack is hit by a cue ball at about 8 m/s; Blender's rigid-body solver (Bullet) carries the
balls, and Cycles renders three stills: the rack, the moment after the break with motion blur,
and the table once it has settled. --film also renders the whole break as frames.
"""
import argparse
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402

L, W, R = 2.54, 1.27, 0.028575            # a nine-foot table and a 57 mm ball
CUSHION, RAIL, LIP = 0.05, 0.13, 0.036
COLOURS = [(0.95, 0.92, 0.82), (0.95, 0.75, 0.08), (0.08, 0.2, 0.6), (0.78, 0.1, 0.07), (0.3, 0.12, 0.45),
           (0.93, 0.42, 0.05), (0.05, 0.38, 0.2), (0.42, 0.1, 0.09), (0.03, 0.03, 0.03)]
DIGITS = {'0': '111101101101111', '1': '010110010010111', '2': '111001111100111', '3': '111001111001111', '4': '101101111001001',
          '5': '111100111001111', '6': '111100111101111', '7': '111001001001001', '8': '111101111101111', '9': '111101111001111'}


def parse():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument('--seed', type=int, default=3)
    p.add_argument('--cloth', default='green', choices=['green', 'blue', 'red', 'grey'])
    p.add_argument('--out', default='out')
    p.add_argument('--samples', type=int, default=128)
    p.add_argument('--film', action='store_true', help='also render the break as numbered frames')
    p.add_argument('--dry', action='store_true', help='run the physics only, no pictures')
    return p.parse_args(argv)


def principled(name):
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    nt = mat.node_tree
    return mat, nt.nodes, nt.links, next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')


def set_input(bsdf, names, value):
    for name in names:
        if name in bsdf.inputs:
            bsdf.inputs[name].default_value = value
            return


def number_patch(text, size=96):
    """A white disc with the ball's number, drawn from a 3 x 5 dot font and smoothed."""
    grid = np.zeros((5, 4 * len(text) - 1), np.float32)
    for k, ch in enumerate(text):
        grid[:, 4 * k:4 * k + 3] = np.array(list(DIGITS[ch]), np.float32).reshape(5, 3)
    scale = int(size * 0.42 / 5)
    glyph = np.kron(grid, np.ones((scale, scale), np.float32))
    for _ in range(2):                                                # soften the corners
        glyph = (glyph + np.roll(glyph, 1, 0) + np.roll(glyph, -1, 0) + np.roll(glyph, 1, 1) + np.roll(glyph, -1, 1)) / 5
    glyph = (glyph > 0.45).astype(np.float32)
    patch = np.ones((size, size), np.float32)
    y0, x0 = (size - glyph.shape[0]) // 2, (size - glyph.shape[1]) // 2
    patch[y0:y0 + glyph.shape[0], x0:x0 + glyph.shape[1]] -= glyph
    yy, xx = np.mgrid[0:size, 0:size]
    disc = np.hypot(xx - size / 2, yy - size / 2) < size / 2 - 1
    return patch[::-1], disc


def ball_material(n):
    h, w = 256, 512
    img = np.empty((h, w, 3), np.float32)
    ivory, colour = np.array(COLOURS[0]), np.array(COLOURS[n if n <= 8 else n - 8])
    img[:] = ivory if (n == 0 or n > 8) else colour
    if n > 8:
        img[int(h * 0.27):int(h * 0.73)] = colour
    if n:
        patch, disc = number_patch(str(n))
        size = patch.shape[0]
        for cx in (w // 4, 3 * w // 4):
            y0, x0 = h // 2 - size // 2, cx - size // 2
            block = img[y0:y0 + size, x0:x0 + size]
            block[disc] = (ivory[None, :] * patch[..., None] + (1 - patch[..., None]) * 0.03)[disc]
    mat, nodes, links, bsdf = principled(f'Ball{n}')
    image = bpy.data.images.new(f'Ball{n}', w, h, alpha=True)
    rgba = np.ones((h, w, 4), np.float32)
    rgba[..., :3] = img
    image.pixels.foreach_set(rgba.ravel())
    image.pack()
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = image
    links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.06                     # phenolic resin, polished
    set_input(bsdf, ('Coat Weight', 'Clearcoat'), 1.0)
    set_input(bsdf, ('Coat Roughness', 'Clearcoat Roughness'), 0.02)
    return mat


def cloth_material(colour):
    mat, nodes, links, bsdf = principled('Cloth')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 900.0
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (*[c * 0.82 for c in colour], 1)
    ramp.color_ramp.elements[1].color = (*[min(1.0, c * 1.12) for c in colour], 1)
    links.new(noise.outputs[0], ramp.inputs[0])
    links.new(ramp.outputs[0], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.95
    set_input(bsdf, ('Sheen Weight', 'Sheen'), 0.12)
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.08
    links.new(noise.outputs[0], bump.inputs['Height'])
    links.new(bump.outputs[0], bsdf.inputs['Normal'])
    return mat


def wood_material():
    mat, nodes, links, bsdf = principled('Wood')
    coord = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1.2, 14.0, 14.0)
    links.new(coord.outputs['Object'], mapping.inputs['Vector'])
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 3.0
    noise.inputs['Detail'].default_value = 10.0
    links.new(mapping.outputs['Vector'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.35, 0.7
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (0.05, 0.02, 0.01, 1), (0.24, 0.1, 0.045, 1)
    links.new(noise.outputs[0], ramp.inputs[0])
    links.new(ramp.outputs[0], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.5
    set_input(bsdf, ('Coat Weight', 'Clearcoat'), 0.2)
    return mat


def plain(name, colour, rough=0.5, metal=0.0, emit=0.0):
    mat, nodes, links, bsdf = principled(name)
    bsdf.inputs['Base Color'].default_value = (*colour, 1)
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    if emit:
        set_input(bsdf, ('Emission Color', 'Emission'), (*colour, 1))
        set_input(bsdf, ('Emission Strength',), emit)
    return mat


def box(name, centre, size, material, body=None, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=centre)
    obj = bpy.context.object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)   # keep the origin at the centre: the physics shape sits on it
    if bevel:
        mod = obj.modifiers.new('Bevel', 'BEVEL')
        mod.width, mod.segments = bevel, 3
    obj.data.materials.append(material)
    if body:
        passive(obj, **body)
    return obj


def passive(obj, friction=0.2, bounce=0.6, shape='BOX'):
    bpy.context.view_layer.objects.active = obj
    bpy.ops.rigidbody.object_add(type='PASSIVE')
    obj.rigid_body.collision_shape = shape
    obj.rigid_body.friction, obj.rigid_body.restitution = friction, bounce
    obj.rigid_body.collision_margin = 0.0005


def main():
    a = parse()
    rng = random.Random(a.seed)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 120                                            # fine steps: the break is over in a blink
    scene.frame_start, scene.frame_end = 1, 420
    bpy.ops.rigidbody.world_add()
    world = scene.rigidbody_world
    for key, value in (('substeps_per_frame', 10), ('solver_iterations', 40), ('use_split_impulse', True)):   # split impulse: resting contacts must not add speed
        try:
            setattr(world, key, value)
        except Exception:
            pass
    world.point_cache.frame_start, world.point_cache.frame_end = 1, 420

    cloth_colour = {'green': (0.012, 0.13, 0.055), 'blue': (0.008, 0.06, 0.2), 'red': (0.2, 0.01, 0.018), 'grey': (0.07, 0.075, 0.08)}[a.cloth]
    cloth, wood = cloth_material(cloth_colour), wood_material()
    brass, dark = plain('Brass', (0.75, 0.55, 0.2), 0.25, 1.0), plain('Pocket', (0.005, 0.005, 0.005), 0.9)

    box('Bed', (0, 0, -0.02), (L + 2 * CUSHION, W + 2 * CUSHION, 0.04), cloth, dict(friction=0.25, bounce=0.45))
    mc, ms = 0.085, 0.07                                              # the gaps the pockets leave in the cushions
    for sign in (-1, 1):
        for x0, x1 in ((ms, L / 2 - mc), (-(L / 2 - mc), -ms)):
            box('Cushion', ((x0 + x1) / 2, sign * (W / 2 + CUSHION / 2), LIP / 2), (x1 - x0, CUSHION, LIP), cloth, dict(friction=0.2, bounce=0.72), 0.006)
        box('Cushion', (sign * (L / 2 + CUSHION / 2), 0, LIP / 2), (CUSHION, W - 2 * mc, LIP), cloth, dict(friction=0.2, bounce=0.72), 0.006)
        box('Rail', (0, sign * (W / 2 + CUSHION + RAIL / 2), 0.0), (L + 2 * CUSHION + 2 * RAIL, RAIL, 0.085), wood, None, 0.012)
        box('Rail', (sign * (L / 2 + CUSHION + RAIL / 2), 0, 0.0), (RAIL, W + 2 * CUSHION, 0.085), wood, None, 0.012)
    for sign in (-1, 1):                                              # unseen walls above the cushions: a hard break must not throw balls off the table
        box('Guard', (0, sign * (W / 2 + CUSHION / 2 + 0.004), 0.16), (L + 0.4, CUSHION, 0.24), dark, dict(friction=0.2, bounce=0.6)).hide_render = True
        box('Guard', (sign * (L / 2 + CUSHION / 2 + 0.004), 0, 0.16), (CUSHION, W + 0.4, 0.24), dark, dict(friction=0.2, bounce=0.6)).hide_render = True
    for sx in (-1, 0, 1):                                             # pockets: a dark well with a brass rim, and a stop behind it
        for sz in (-1, 1):
            x, y = sx * (L / 2 + 0.012), sz * (W / 2 + (0.012 if sx else 0.04))
            bpy.ops.mesh.primitive_cylinder_add(radius=0.06, depth=0.09, location=(x, y, 0.0), vertices=40)
            bpy.context.object.data.materials.append(dark)
            bpy.ops.mesh.primitive_torus_add(major_radius=0.062, minor_radius=0.006, location=(x, y, 0.045))
            bpy.context.object.data.materials.append(brass)
            box('Stop', (sx * (L / 2 + CUSHION + 0.03) if sx else 0.0, sz * (W / 2 + CUSHION + 0.03), 0.02), (0.16, 0.16, 0.08), dark, dict(bounce=0.2))
            bpy.context.object.hide_render = True
    for k in (-3, -2, -1, 1, 2, 3):                                   # the sights along the rails
        for sz in (-1, 1):
            bpy.ops.mesh.primitive_cylinder_add(radius=0.006, depth=0.002, location=(k * L / 8, sz * (W / 2 + CUSHION + RAIL / 2), 0.0435), vertices=20)
            bpy.context.object.data.materials.append(plain('Sight', (0.9, 0.87, 0.78), 0.3) if k == -3 and sz == -1 else bpy.data.materials['Sight'])
    box('Body', (0, 0, -0.2), (L + 2 * CUSHION + 2 * RAIL - 0.04, W + 2 * CUSHION + 2 * RAIL - 0.04, 0.3), plain('Apron', (0.03, 0.015, 0.01), 0.5))
    floor = box('Floor', (0, 0, -0.86), (14, 14, 0.02), plain('Floor', (0.06, 0.045, 0.04), 0.35))
    box('Wall', (0, 5.5, 1.2), (14, 0.05, 5), plain('Wall', (0.09, 0.05, 0.045), 0.9))
    box('Wall2', (-5.5, 0, 1.2), (0.05, 14, 5), bpy.data.materials['Wall'])

    # the balls: a tight rack with the tiny gaps a real rack has, so every break is different
    order = [1, 10, 2, 3, 8, 11, 12, 4, 13, 5, 6, 14, 7, 15, 9]
    spots, i = {}, 0
    for row in range(5):
        for k in range(row + 1):
            spots[order[i]] = (L / 4 + row * math.sqrt(3) * R * 1.012 + rng.uniform(-1, 1) * 0.00008, (k - row / 2) * 2 * R * 1.012 + rng.uniform(-1, 1) * 0.00008)
            i += 1
    spots[0] = (-L / 4 - 0.25, rng.uniform(-0.02, 0.02))
    balls = {}
    for n, (x, y) in spots.items():
        bpy.ops.mesh.primitive_uv_sphere_add(radius=R, segments=64, ring_count=32, location=(x, y, R + 0.0003))
        ball = bpy.context.object
        ball.name = f'Ball{n}'
        bpy.ops.object.shade_smooth()
        ball.rotation_euler = (rng.uniform(0, 6.28), rng.uniform(0, 6.28), rng.uniform(0, 6.28))
        ball.data.materials.append(ball_material(n))
        bpy.ops.rigidbody.object_add(type='ACTIVE')
        body = ball.rigid_body
        body.collision_shape, body.mass = 'SPHERE', 0.17
        body.friction, body.restitution = 0.22, 0.93
        body.linear_damping, body.angular_damping = 0.22, 0.35         # stands in for rolling resistance on cloth
        body.collision_margin = 0.0
        balls[n] = ball
    cue = balls[0]                                                    # the cue ball is carried for a few frames, then let go at speed
    speed, start = 7.5, cue.location.copy()
    aim = Vector((1.0, rng.uniform(-0.012, 0.012), 0.0)).normalized()
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'   # a steady push, so the ball leaves at full speed
    except Exception:
        pass
    cue.rigid_body.kinematic = True
    cue.keyframe_insert('rigid_body.kinematic', frame=1)
    release = 6
    for frame in range(1, release + 1):                               # a key on every frame: the same step each time, so it leaves at full speed
        cue.location = start + aim * speed * (frame - 1) / scene.render.fps
        cue.keyframe_insert('location', frame=frame)
    cue.keyframe_insert('rigid_body.kinematic', frame=release)
    cue.rigid_body.kinematic = False
    cue.keyframe_insert('rigid_body.kinematic', frame=release + 1)
    for curve in cue.animation_data.action.fcurves if hasattr(cue.animation_data.action, 'fcurves') else []:
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'

    # light: one long lamp over the table, the room left dark, as in a hall
    lamp = bpy.data.lights.new('Lamp', 'AREA')
    lamp.shape, lamp.size, lamp.size_y, lamp.energy = 'RECTANGLE', 1.9, 0.55, 75
    lamp.color = (1.0, 0.93, 0.82)
    lamp_obj = bpy.data.objects.new('Lamp', lamp)
    scene.collection.objects.link(lamp_obj)
    lamp_obj.location = (0, 0, 1.15)
    fill = bpy.data.lights.new('Fill', 'AREA')
    fill.size, fill.energy, fill.color = 4.0, 14, (0.6, 0.7, 1.0)
    fill_obj = bpy.data.objects.new('Fill', fill)
    scene.collection.objects.link(fill_obj)
    fill_obj.location = (3.5, -3.5, 2.6)
    fill_obj.rotation_euler = (Vector((0, 0, 0)) - Vector(fill_obj.location)).to_track_quat('-Z', 'Y').to_euler()
    scene.world = bpy.data.worlds.new('World')
    try:
        scene.world.use_nodes = True
        next(n for n in scene.world.node_tree.nodes if n.type == 'BACKGROUND').inputs[0].default_value = (0.012, 0.012, 0.016, 1)
    except Exception:
        pass

    try:
        import addon_utils
        addon_utils.enable('cycles', default_set=False)
    except Exception:
        pass
    scene.render.engine = 'CYCLES'
    for key, value in (('samples', a.samples), ('use_adaptive_sampling', True), ('adaptive_threshold', 0.02), ('use_denoising', True), ('denoiser', 'OPENIMAGEDENOISE'), ('max_bounces', 8)):
        try:
            setattr(scene.cycles, key, value)
        except Exception:
            pass
    scene.render.resolution_x, scene.render.resolution_y = 1600, 900
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.exposure = 0.0

    def camera(name, at, target, lens, focus_on=None, fstop=2.2):
        data = bpy.data.cameras.new(name)
        data.lens = lens
        if focus_on is not None:
            data.dof.use_dof = True
            data.dof.focus_distance = (Vector(focus_on) - Vector(at)).length
            data.dof.aperture_fstop = fstop
        cam = bpy.data.objects.new(name, data)
        scene.collection.objects.link(cam)
        cam.location = at
        cam.rotation_euler = (Vector(target) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
        return cam

    os.makedirs(a.out, exist_ok=True)

    def shoot(name, frame, cam, blur=False):
        if a.dry:
            return
        scene.camera = cam
        scene.render.use_motion_blur = blur
        scene.render.motion_blur_shutter = 0.9
        scene.render.filepath = os.path.abspath(os.path.join(a.out, f'{name}.png'))
        bpy.ops.render.render(write_still=True)

    rack_cam = camera('rack', (-L / 2 - 0.42, -0.2, 0.27), (L / 4, 0.0, 0.03), 60, (L / 4, 0, R))
    break_cam = camera('break', (L / 2 + 0.55, -W / 2 - 0.55, 0.52), (L / 4 - 0.1, 0.0, 0.0), 50, (L / 4, 0, R), 4.0)
    table_cam = camera('table', (0.0, -1.9, 1.7), (0.0, -0.02, 0.0), 35)
    moments = {1: [('rack', rack_cam, False)]}
    hit = None
    track = []                                                        # where every ball is, every second frame, in millimetres
    for frame in range(1, scene.frame_end + 1):                      # the solver has to be walked through every frame
        scene.frame_set(frame)
        if hit is None and (balls[1].matrix_world.translation - Vector((spots[1][0], spots[1][1], R))).length > 0.004:
            hit = frame
            moments[frame + 16] = [('break', break_cam, True)]
        if frame % 2 == 1:
            track.append([[round(balls[n].matrix_world.translation.x * 1000), round(balls[n].matrix_world.translation.y * 1000)] for n in range(16)])
        for name, cam, blur in moments.get(frame, []):
            shoot(name, frame, cam, blur)
        if a.film and frame % 2 == 0 and frame <= 300:
            scene.render.resolution_percentage = 60
            scene.cycles.samples = max(24, a.samples // 4)
            shoot(f'film_{frame // 2:04d}', frame, table_cam if frame > (hit or 0) + 60 else break_cam, True)
            scene.render.resolution_percentage = 100
            scene.cycles.samples = a.samples
    shoot('table', scene.frame_end, table_cam)
    on_table = sum(1 for b in balls.values() if abs(b.matrix_world.translation.x) < L / 2 + 0.02 and abs(b.matrix_world.translation.y) < W / 2 + 0.02 and b.matrix_world.translation.z > 0)
    farthest = max((b.matrix_world.translation - Vector((L / 4, 0, R))).length for n, b in balls.items() if n)
    import json
    with open(os.path.join(a.out, 'break.json'), 'w') as handle:
        json.dump({'fps': scene.render.fps / 2, 'hit': (hit or 0) // 2, 'table': [round(L * 1000), round(W * 1000)], 'ball': round(R * 1000, 2), 'frames': track}, handle, separators=(',', ':'))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.path.join(a.out, 'pool.blend')))
    print(f'POOL seed={a.seed} cloth={a.cloth} hit_frame={hit} balls_on_table={on_table} spread={farthest:.2f}m samples={a.samples} out={os.path.abspath(a.out)}')


main()
