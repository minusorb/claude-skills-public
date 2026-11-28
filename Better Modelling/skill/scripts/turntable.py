"""Review renders of a character .blend: 8 turntable frames plus head close-ups from 3 sides.

    blender -b model.blend -P turntable.py -- OUT_DIR [--res 1400] [--frames 8]

Writes turn_000.png ... (frame 0 in front) and head_front.png, head_left.png, head_right.png, head_back.png,
for the all-angles review the superpowers skill asks for.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
out = argv[0]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
RES, FRAMES = int(opt("--res", "1400")), int(opt("--frames", "8"))
os.makedirs(out, exist_ok=True)
scene = bpy.context.scene
bpy.context.view_layer.update()
meshes = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
arm = next((o for o in scene.objects if o.type == "ARMATURE"), None)
head = arm.matrix_world @ arm.pose.bones["J_Bip_C_Head"].head if arm else Vector(((lo.x + hi.x) / 2, 0, hi.z - 0.2))
ground = max(lo.z, 0.0)
height = head.z + 0.15 - ground
centre = Vector((head.x, (lo.y + hi.y) / 2, ground + height * 0.5))
cam = bpy.data.objects.new("ReviewCam", bpy.data.cameras.new("ReviewCam"))
scene.collection.objects.link(cam)
scene.camera = cam


def shot(path, target, a, dist, lens, w, h, up=0.06):
    cam.data.lens = lens
    cam.location = target + Vector((math.sin(a), math.cos(a), up)).normalized() * dist
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


for i in range(FRAMES):
    shot(os.path.join(out, f"turn_{i:03d}.png"), centre, 2 * math.pi * i / FRAMES, height * 2.25, 60, int(RES * 0.7), RES)
look = head + Vector((0, 0, 0.02))
for name, a in (("head_front", 0.0), ("head_left", 0.9), ("head_right", -0.9), ("head_back", math.pi)):
    shot(os.path.join(out, name + ".png"), look, a, 0.85, 85, RES, RES, 0.08)
print("TURNTABLE_DONE", out)
