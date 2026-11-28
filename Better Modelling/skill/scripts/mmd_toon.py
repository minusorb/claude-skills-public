"""Turn an mmd_tools-imported model into the flat anime look of a drawing: every material becomes cel shading (its own
texture times a two-step light ramp, as emission so nothing goes grey), black ink lines come from an inverted hull,
and the camera is orthographic in front. Then renders 5 views.

    blender -b MODEL.blend -P mmd_toon.py -- OUT_DIR [--line 0.0022] [--shadow 0.72] [--res 1000] [--tint TEXNAME=r,g,b ...]
"""
import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:]
out = os.path.abspath(argv[0])
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
LINE, SHADOW, RES = float(opt('--line', '0.0022')), float(opt('--shadow', '0.72')), int(opt('--res', '1000'))
TINT = {}
for t_ in [a for i, a in enumerate(argv) if i and argv[i - 1] == '--tint']:   # --tint hair1.png=1,0.6,0.7
    k, v = t_.split('=')
    TINT[k] = tuple(float(x) for x in v.split(','))
os.makedirs(out, exist_ok=True)


def base_image(m):
    nodes = m.node_tree.nodes if m.use_nodes else []
    imgs = [n for n in nodes if n.type == 'TEX_IMAGE' and n.image]
    for n in imgs:                                           # mmd_tools names the colour texture "mmd_base_tex"
        if 'base' in n.name.lower():
            return n.image
    return imgs[0].image if imgs else None


def base_colour(m):
    try:
        return tuple(m.mmd_material.diffuse_color) + (1.0,)
    except Exception:
        return (0.8, 0.8, 0.8, 1.0)


def toon(m):
    img, col = base_image(m), base_colour(m)
    alpha = getattr(getattr(m, 'mmd_material', None), 'alpha', 1.0)
    nt = m.node_tree
    src = None
    for n in nt.nodes:                                       # keep mmd's own UV chain: some shells (首) read the
        if n.type == 'TEX_IMAGE' and n.image is img and n.inputs['Vector'].links:   # texture through a second UV
            src = n.inputs['Vector'].links[0].from_socket
            break
    keep, stack = set(), [src.node] if src else []
    while stack:
        n = stack.pop()
        if n.name not in keep:
            keep.add(n.name)
            stack += [l.from_node for i in n.inputs for l in i.links]
    for n in [n for n in nt.nodes if n.name not in keep]:
        nt.nodes.remove(n)
    o = nt.nodes.new('ShaderNodeOutputMaterial')
    diff = nt.nodes.new('ShaderNodeBsdfDiffuse')
    s2r = nt.nodes.new('ShaderNodeShaderToRGB')
    nt.links.new(diff.outputs[0], s2r.inputs[0])
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.0, (SHADOW, SHADOW * 0.9, SHADOW * 0.95, 1)
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.3, (1, 1, 1, 1)
    nt.links.new(s2r.outputs[0], ramp.inputs[0])
    mul = nt.nodes.new('ShaderNodeMix')
    mul.data_type, mul.blend_type = 'RGBA', 'MULTIPLY'
    mul.inputs['Factor'].default_value = 1.0
    nt.links.new(ramp.outputs[0], mul.inputs[7])
    em = nt.nodes.new('ShaderNodeEmission')
    nt.links.new(mul.outputs[2], em.inputs[0])
    mix = nt.nodes.new('ShaderNodeMixShader')
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], o.inputs[0])
    if img:
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = img
        if src:
            nt.links.new(src, t.inputs['Vector'])
        tint = nt.nodes.new('ShaderNodeMix')
        tint.data_type, tint.blend_type = 'RGBA', 'MULTIPLY'
        tint.inputs['Factor'].default_value = 0.0             # MMD diffuse colour is mostly white: the texture rules
        tint.inputs[7].default_value = col
        for k, v in TINT.items():
            if k.lower() in os.path.basename(img.filepath).lower():
                tint.inputs['Factor'].default_value, tint.inputs[7].default_value = 1.0, v + (1.0,)
        nt.links.new(t.outputs['Color'], tint.inputs[6])
        nt.links.new(tint.outputs[2], mul.inputs[6])
        a = nt.nodes.new('ShaderNodeMath')
        a.operation = 'MULTIPLY'
        a.inputs[1].default_value = alpha
        nt.links.new(t.outputs['Alpha'], a.inputs[0])
        nt.links.new(a.outputs[0], mix.inputs[0])
    else:
        mul.inputs[6].default_value = col
        mix.inputs[0].default_value = alpha
    if hasattr(m, 'surface_render_method'):              # dithered turned the stacked face layers black
        see_through = alpha < 1 or (img is not None and img.alpha_mode != 'NONE')
        m.surface_render_method = 'BLENDED' if see_through else 'DITHERED'
    m.use_backface_culling = False


ink = bpy.data.materials.new('Ink')
ink.use_nodes = True
ink.node_tree.nodes.clear()
io = ink.node_tree.nodes.new('ShaderNodeOutputMaterial')
ie = ink.node_tree.nodes.new('ShaderNodeEmission')
ie.inputs[0].default_value = (0.09, 0.03, 0.05, 1)             # dark plum, like the drawing's lines
ink.node_tree.links.new(ie.outputs[0], io.inputs[0])
ink.use_backface_culling = True

done = set()
for ob in bpy.data.objects:
    if ob.type != 'MESH' or ob.hide_render:
        continue
    for slot in ob.material_slots:
        if slot.material and slot.material.name not in done and slot.material is not ink:
            toon(slot.material)
            done.add(slot.material.name)
    ob.data.materials.append(ink)
    sol = ob.modifiers.new('InkLine', 'SOLIDIFY')
    sol.thickness, sol.offset, sol.use_flip_normals, sol.use_rim = LINE, 1.0, True, False
    sol.material_offset = len(ob.data.materials) - 1
print('TOON_MATERIALS', len(done))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, 'toon.blend'))

sc = bpy.context.scene
sc.render.engine = 'BLENDER_EEVEE'
sc.view_settings.view_transform = 'Standard'
sc.render.film_transparent = True
sc.render.image_settings.color_mode = 'RGBA'
w = bpy.data.worlds.new('W')
sc.world = w
w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (0.86, 0.86, 0.88, 1)
for r_, e in (((40, 0, 25), 3.0),):
    l = bpy.data.objects.new('Key', bpy.data.lights.new('Key', 'SUN'))
    l.data.energy, l.data.use_shadow = e, False
    l.rotation_euler = [math.radians(v) for v in r_]
    sc.collection.objects.link(l)
cam = bpy.data.objects.new('C', bpy.data.cameras.new('C'))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.type = 'ORTHO'
for nm, az, cz, s in (('front', 0, 0.834, 1.8), ('threequarter', 40, 0.834, 1.8), ('side', 90, 0.834, 1.8),
                      ('back', 180, 0.834, 1.8), ('face', 0, 1.43, 0.42)):
    sc.render.resolution_x = sc.render.resolution_y = RES
    cam.data.ortho_scale = s
    a = math.radians(az)
    t = Vector((0, 0, cz))
    cam.location = t + Vector((math.sin(a), -math.cos(a), 0.05)).normalized() * 30
    cam.rotation_euler = (t - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(out, f'toon_{nm}.png')
    bpy.ops.render.render(write_still=True)
print('TOON_DONE', out)
