"""Import an MMD model (.pmx) with mmd_tools, put it in a T-pose and render it from every side.

    blender -b --factory-startup -P mmd_tpose.py -- MODEL.pmx OUT_DIR [--res 1400] [--tpose 1]

Writes OUT_DIR/model.blend (pose applied as the new rest pose when --tpose 1), model.glb, and front/side/back/
three-quarter/portrait renders. MMD rigs stand in an A-pose; the arms (腕) are turned to horizontal, the forearms
and hands straightened, fingers left as modelled.
"""
import math
import os
import sys

import addon_utils
import bpy
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:]
src, out = os.path.abspath(argv[0]), os.path.abspath(argv[1])
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
RES = int(opt('--res', '1400'))
os.makedirs(out, exist_ok=True)
for mod in ('bl_ext.user_default.mmd_tools', 'mmd_tools'):
    try:
        addon_utils.enable(mod, default_set=True)
        break
    except Exception:
        pass
bpy.ops.wm.read_factory_settings(use_empty=True)
for mod in ('bl_ext.user_default.mmd_tools', 'mmd_tools'):
    try:
        addon_utils.enable(mod, default_set=True)
        break
    except Exception:
        pass
bpy.ops.mmd_tools.import_model(filepath=src, scale=0.08, types={'MESH', 'ARMATURE', 'MORPHS'})
scene = bpy.context.scene
arm = next(o for o in scene.objects if o.type == 'ARMATURE')
meshes = [o for o in scene.objects if o.type == 'MESH']


def pb(*names):
    """by the Japanese MMD name (mmd_tools renames bones to 腕.L etc.)"""
    for n in names:
        for b in arm.pose.bones:
            if b.name == n or (getattr(b, 'mmd_bone', None) and b.mmd_bone.name_j == n):
                return b
    return None


def aim(bone, direction):
    """turn a pose bone (in pose space) so its head->tail points along direction"""
    if bone is None:
        return
    bpy.context.view_layer.update()
    m = arm.matrix_world @ bone.matrix
    head, tail = m.translation, (arm.matrix_world @ bone.matrix @ Vector((0, bone.length, 0, 1))).to_3d()
    cur = (tail - head).normalized()
    q = cur.rotation_difference(direction.normalized())
    new = Matrix.Translation(head) @ q.to_matrix().to_4x4() @ Matrix.Translation(-head) @ m
    bone.matrix = arm.matrix_world.inverted() @ new
    bpy.context.view_layer.update()


if opt('--tpose', '1') == '1':
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    for side, sx in (('左', 1), ('右', -1)):                      # MMD: 左 = the model's left = +X in Blender
        for chain in (('腕', f'{side}腕'), ('ひじ', f'{side}ひじ'), ('手首', f'{side}手首')):
            b = pb(chain[1], f'{chain[1]}捩', chain[1].replace(side, side))
            aim(b, Vector((sx, 0, 0)))
    bpy.ops.object.mode_set(mode='OBJECT')

# bounds of everything that renders
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)])
hi = Vector([max(p[i] for p in pts) for i in range(3)])
ctr, size = (lo + hi) / 2, hi - lo
print('BOUNDS', tuple(round(v, 3) for v in lo), tuple(round(v, 3) for v in hi))

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, 'model.blend'))
try:
    bpy.ops.export_scene.gltf(filepath=os.path.join(out, 'model.glb'), export_apply=False)
except Exception as ex:
    print('GLB_FAIL', ex)

scene.render.engine = 'BLENDER_EEVEE'
scene.view_settings.view_transform = 'Standard'
w = bpy.data.worlds.new('W')
scene.world = w
w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (0.21, 0.22, 0.24, 1)
w.node_tree.nodes['Background'].inputs[1].default_value = 1.3
for r_, e in (((50, 0, 30), 2.4), ((60, 0, 200), 1.0), ((-20, 0, 0), 0.4)):
    l = bpy.data.objects.new('L', bpy.data.lights.new('L', 'SUN'))
    l.data.energy, l.data.use_shadow = e, False
    l.rotation_euler = [math.radians(v) for v in r_]
    scene.collection.objects.link(l)
cam = bpy.data.objects.new('C', bpy.data.cameras.new('C'))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = 'ORTHO'
front = -1                                                  # MMD models face -Y after import
views = [('front', 0, ctr.z, max(size.x, size.z) * 1.08, 1.0), ('threequarter', 40, ctr.z, max(size.x, size.z) * 1.08, 1.0),
         ('side', 90, ctr.z, max(size.x, size.z) * 1.08, 1.0), ('back', 180, ctr.z, max(size.x, size.z) * 1.08, 1.0),
         ('portrait', 15, hi.z - size.z * 0.12, size.z * 0.3, 1.0)]
for nm, az, cz, scale, aspect in views:
    scene.render.resolution_x, scene.render.resolution_y = int(RES * aspect), RES
    cam.data.ortho_scale = scale
    a = math.radians(az)
    target = Vector((ctr.x, ctr.y, cz))
    cam.location = target + Vector((math.sin(a), front * math.cos(a), 0.05)).normalized() * 30
    cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = os.path.join(out, f'{nm}.png')
    bpy.ops.render.render(write_still=True)
print('MMD_DONE', out)
