"""Turntable of any textured GLB (TRELLIS.2 / Hunyuan3D-2.1 / Tripo output) with its own materials, like Tripo's viewer.

    blender -b --factory-startup -P glb_turn.py -- model.glb OUT_DIR [--res 1200] [--frames 8] [--look lit|flat] [--bg 0.18]
            [--front -y|+y|-x|+x]

lit: the model's PBR materials under a soft key, fill and rim (Tripo-like). flat: base colour as emission plus a little
diffuse (painted texture already holds its shading). Writes turn_000.png ..., sheet.jpg and model.blend.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
glb, out = os.path.abspath(argv[0]), os.path.abspath(argv[1])
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
RES, FRAMES, LOOK, BG = int(opt("--res", "1200")), int(opt("--frames", "8")), opt("--look", "lit"), float(opt("--bg", "0.18"))
FRONT = {"-y": (0, -1), "+y": (0, 1), "-x": (-1, 0), "+x": (1, 0)}[opt("--front", "-y")]
os.makedirs(out, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=glb)
meshes = [o for o in scene.objects if o.type == "MESH"]
for o in meshes:
    for p in o.data.polygons:
        p.use_smooth = True
    for m in o.data.materials:
        if not m or not m.use_nodes:
            continue
        nt = m.node_tree
        bs = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not bs:
            continue
        m.surface_render_method = "DITHERED"
        if LOOK == "flat":
            src = bs.inputs["Base Color"].links[0].from_socket if bs.inputs["Base Color"].links else None
            em = nt.nodes.new("ShaderNodeEmission")
            df = nt.nodes.new("ShaderNodeBsdfDiffuse")
            mix = nt.nodes.new("ShaderNodeMixShader")
            mix.inputs[0].default_value = 0.3
            if src:
                nt.links.new(src, em.inputs["Color"])
                nt.links.new(src, df.inputs["Color"])
            outn = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
            nt.links.new(em.outputs[0], mix.inputs[1])
            nt.links.new(df.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], outn.inputs[0])

scene.render.engine = "BLENDER_EEVEE"
scene.view_settings.view_transform = "Standard" if LOOK == "flat" else "AgX"
scene.eevee.taa_render_samples = 64
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (BG, BG, BG * 1.03, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0 if LOOK == "flat" else 0.6
if LOOK == "lit":
    for name, e, rot in (("Key", 3.2, (50, 0, -35)), ("Fill", 1.2, (60, 0, 60)), ("Rim", 2.5, (120, 0, 180))):
        l = bpy.data.objects.new(name, bpy.data.lights.new(name, "SUN"))
        scene.collection.objects.link(l)
        l.data.energy = e
        l.data.angle = math.radians(25)
        l.rotation_euler = [math.radians(v) for v in rot]
        l.rotation_euler.z += math.atan2(FRONT[0], -FRONT[1])

bpy.context.view_layer.update()
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)])
hi = Vector([max(p[i] for p in pts) for i in range(3)])
centre, size = (lo + hi) / 2, max(hi - lo)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.lens = 85
scene.render.resolution_x = int(RES * 0.8)
scene.render.resolution_y = RES
scene.render.film_transparent = False
for i in range(FRAMES):
    a = 2 * math.pi * i / FRAMES
    fx, fy = FRONT
    d = Vector((fx * math.cos(a) - fy * math.sin(a), fx * math.sin(a) + fy * math.cos(a), 0.05))
    cam.location = centre + d.normalized() * size * 3.1
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(out, f"turn_{i:03d}.png")
    bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "model.blend"))
print("GLB_TURN_DONE", out)
