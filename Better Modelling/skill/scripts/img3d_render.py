"""Turntable renders of a vertex-coloured image-to-3D model (img3d_texture.py's painted.glb).

    blender -b --factory-startup -P img3d_render.py -- painted.glb OUT_DIR [--res 1200] [--shade 0.25] [--frames 8] [--bg 0.93]

The colours already hold painted light and shade, so they are shown mostly flat (emission), with a little real light
(--shade) so the form still reads when it turns. Writes turn_000.png ... and sheet.png-ready frames, plus model.blend.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
glb, out = argv[:2]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
RES, SHADE, FRAMES = int(opt("--res", "1200")), float(opt("--shade", "0.25")), int(opt("--frames", "8"))
BG = float(opt("--bg", "0.93"))
os.makedirs(out, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=glb)
obj = next(o for o in scene.objects if o.type == "MESH")
me = obj.data
attr = me.color_attributes[0].name if me.color_attributes else None
for p in me.polygons:
    p.use_smooth = True

mat = bpy.data.materials.new("Painted")
mat.use_nodes = True
nt = mat.node_tree
nt.nodes.clear()
ca = nt.nodes.new("ShaderNodeVertexColor")
ca.layer_name = attr or ""
em = nt.nodes.new("ShaderNodeEmission")
df = nt.nodes.new("ShaderNodeBsdfDiffuse")
mix = nt.nodes.new("ShaderNodeMixShader")
mix.inputs[0].default_value = SHADE
o = nt.nodes.new("ShaderNodeOutputMaterial")
gm = nt.nodes.new("ShaderNodeGamma")                     # colours were written as sRGB bytes; glTF reads them as linear
gm.inputs[1].default_value = 2.2
nt.links.new(ca.outputs["Color"], gm.inputs[0])
nt.links.new(gm.outputs[0], em.inputs["Color"])
nt.links.new(gm.outputs[0], df.inputs["Color"])
nt.links.new(em.outputs[0], mix.inputs[1])
nt.links.new(df.outputs[0], mix.inputs[2])
nt.links.new(mix.outputs[0], o.inputs[0])
if "--toon" in argv:                                     # cel look for img3d_toonify.py's flat palette colours
    d2 = nt.nodes.new("ShaderNodeBsdfDiffuse")
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].color = (0.62, 0.55, 0.6, 1)
    ramp.color_ramp.elements[1].position = 0.18
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    mul = nt.nodes.new("ShaderNodeMixRGB")
    mul.blend_type = "MULTIPLY"
    mul.inputs[0].default_value = 1
    em2 = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(d2.outputs[0], s2r.inputs[0])
    nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(gm.outputs[0], mul.inputs[1])
    nt.links.new(ramp.outputs["Color"], mul.inputs[2])
    nt.links.new(mul.outputs[0], em2.inputs["Color"])
    nt.links.new(em2.outputs[0], o.inputs[0])
    ol = bpy.data.materials.new("Outline")              # inverted-hull outline (Freestyle crashes on millions of vertices)
    ol.use_nodes = True
    ol.use_backface_culling = True
    ol.node_tree.nodes.clear()
    oe = ol.node_tree.nodes.new("ShaderNodeEmission")
    oe.inputs["Color"].default_value = (0.05, 0.012, 0.02, 1)
    oo = ol.node_tree.nodes.new("ShaderNodeOutputMaterial")
    ol.node_tree.links.new(oe.outputs[0], oo.inputs[0])
me.materials.clear()
if "--toon" in argv:
    me.materials.append(mat)
    me.materials.append(ol)
    sol = obj.modifiers.new("Outline", "SOLIDIFY")
    dims = obj.dimensions
    sol.thickness = -max(dims) * float(opt("--outline", "0.004"))
    sol.use_flip_normals = True
    sol.material_offset = 1
    mat.use_backface_culling = True
if "--toon" not in argv:
    me.materials.append(mat)

scene.render.engine = "BLENDER_EEVEE"
scene.view_settings.view_transform = "Standard"
scene.eevee.taa_render_samples = 64
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (BG, BG, BG * 1.02, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
scene.collection.objects.link(sun)
sun.data.energy = 3
sun.data.use_shadow = False                              # the painting already holds its shading; thin hair and cloth
                                                         # sheets cast jagged black shadows on each other otherwise
sun.rotation_euler = (math.radians(50), 0, math.radians(30))

bpy.context.view_layer.update()
pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
centre, size = (lo + hi) / 2, max(hi - lo)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.lens = 70
scene.render.resolution_x = int(RES * 0.8)
scene.render.resolution_y = RES
front = Vector((0, -1, 0))                               # the painted front faces Blender -Y
for i in range(FRAMES):
    a = 2 * math.pi * i / FRAMES
    d = Vector((front.x * math.cos(a) - front.y * math.sin(a), front.x * math.sin(a) + front.y * math.cos(a), 0.08))
    cam.location = centre + d.normalized() * size * 2.6
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(out, f"turn_{i:03d}.png")
    bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "model.blend"))
print("RENDER_DONE", out, attr)
