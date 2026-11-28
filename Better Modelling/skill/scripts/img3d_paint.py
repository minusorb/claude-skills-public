"""Paint the source picture onto an image-to-3D mesh by projecting it from the front, then render turnarounds.

    blender -b --factory-startup -P img3d_paint.py -- shape.glb texture.png cutout.png OUT_DIR [--res 1400] [--front auto|y|-y|x|-x]

The mesh was made from cutout.png, so seen from the front its silhouette lines up with the picture's alpha:
the front direction and left/right are found by matching silhouettes (IoU), the picture's bounding box is fitted to
the mesh's, and every vertex gets the UV of the pixel in front of it. The picture already holds its painted shading
and line art, so it is shown as emission (no extra light): from the front the render is the painting itself, and
turning it shows the 3D form. Writes front.png, left30.png, right30.png, side.png, back.png and painted.blend.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
glb, tex_path, cut_path, out = argv[:4]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
RES = int(opt("--res", "1400"))
FRONT = opt("--front", "auto")
os.makedirs(out, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=glb)
obj = next(o for o in scene.objects if o.type == "MESH")
bpy.context.view_layer.update()
V = np.array([obj.matrix_world @ v.co for v in obj.data.vertices])

cut = bpy.data.images.load(cut_path)
W, H = cut.size
A = np.empty(W * H * 4, np.float32)
cut.pixels.foreach_get(A)
A = A.reshape(H, W, 4)[::-1, :, 3] > 0.5                 # alpha mask, row 0 = top
ys, xs = np.where(A)
bx0, bx1, by0, by1 = xs.min(), xs.max(), ys.min(), ys.max()

# candidate views: (depth axis, sign of the camera side, horizontal axis, horizontal sign)
CANDS = {"y": (1, -1, 0, 1), "-y": (1, 1, 0, -1), "x": (0, 1, 1, 1), "-x": (0, -1, 1, -1)}


def project(c):
    d, s, h, hs = c
    hcoord = V[:, h] * hs
    u = (hcoord - hcoord.min()) / max(np.ptp(hcoord), 1e-9)
    v = (V[:, 2].max() - V[:, 2]) / max(np.ptp(V[:, 2]), 1e-9)
    px = bx0 + u * (bx1 - bx0)
    py = by0 + v * (by1 - by0)
    return px, py


def iou(c):
    px, py = project(c)
    m = np.zeros((H // 4 + 1, W // 4 + 1), bool)
    m[(py / 4).astype(int), (px / 4).astype(int)] = True
    from_a = A[::4, ::4][:m.shape[0], :m.shape[1]]
    m = m[:from_a.shape[0], :from_a.shape[1]]
    for _ in range(2):                                   # close the gaps between splatted vertices
        m = m | np.roll(m, 1, 0) | np.roll(m, -1, 0) | np.roll(m, 1, 1) | np.roll(m, -1, 1)
    return (m & from_a).sum() / max((m | from_a).sum(), 1)


if FRONT == "auto":
    scores = {k: iou(c) for k, c in CANDS.items()}
    FRONT = max(scores, key=scores.get)
    print("silhouette match", {k: round(v, 3) for k, v in scores.items()}, "->", FRONT)
d, s, h, hs = CANDS[FRONT]
px, py = project(CANDS[FRONT])

me = obj.data
uvl = me.uv_layers.new(name="Front")
me.uv_layers.active = uvl
for loop in me.loops:
    i = loop.vertex_index
    uvl.data[loop.index].uv = (px[i] / W, 1 - py[i] / H)

mat = bpy.data.materials.new("Painting")
mat.use_nodes = True
nt = mat.node_tree
nt.nodes.clear()
t = nt.nodes.new("ShaderNodeTexImage")
t.image = bpy.data.images.load(tex_path)
t.interpolation = "Cubic"
em = nt.nodes.new("ShaderNodeEmission")
o = nt.nodes.new("ShaderNodeOutputMaterial")
back_path = tex_path.replace("texture.png", "texture_back.png")
colour = t.outputs["Color"]
if os.path.exists(back_path):                            # surfaces turned away from the picture: blurred colours, so no face on the back
    tb = nt.nodes.new("ShaderNodeTexImage")
    tb.image = bpy.data.images.load(back_path)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    dp = nt.nodes.new("ShaderNodeVectorMath")
    dp.operation = "DOT_PRODUCT"
    fv = [0.0, 0.0, 0.0]
    fv[d] = float(s)
    dp.inputs[1].default_value = fv
    nt.links.new(geo.outputs["Normal"], dp.inputs[0])
    sm = nt.nodes.new("ShaderNodeMapRange")
    sm.interpolation_type = "SMOOTHSTEP"
    sm.inputs[1].default_value, sm.inputs[2].default_value = -0.05, 0.3
    nt.links.new(dp.outputs["Value"], sm.inputs[0])
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    nt.links.new(sm.outputs[0], mx.inputs[0])
    nt.links.new(tb.outputs["Color"], mx.inputs[6])
    nt.links.new(t.outputs["Color"], mx.inputs[7])
    colour = mx.outputs[2]
nt.links.new(colour, em.inputs["Color"])
nt.links.new(em.outputs[0], o.inputs[0])
me.materials.clear()
me.materials.append(mat)
for p in me.polygons:
    p.use_smooth = True

scene.render.engine = "BLENDER_EEVEE"
scene.view_settings.view_transform = "Standard"
scene.eevee.taa_render_samples = 64
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.93, 0.93, 0.95, 1)

lo, hi = V.min(0), V.max(0)
centre = Vector(((lo + hi) / 2).tolist())
size = float(np.max(hi - lo))
front_dir = Vector((0, 0, 0))
front_dir[d] = s                                         # from the object toward the camera


def shot(name, yaw_deg, ortho):
    cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    scene.collection.objects.link(cam)
    dv = front_dir.copy()
    dv.rotate(__import__("mathutils").Matrix.Rotation(math.radians(yaw_deg), 3, "Z"))
    cam.location = centre + dv * size * 3
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
    if ortho:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = float(max(np.ptp(V[:, h]) * W / max(bx1 - bx0, 1), np.ptp(V[:, 2]) * H / max(by1 - by0, 1)))
    else:
        cam.data.lens = 85
    scene.camera = cam
    scene.render.resolution_x = int(RES * W / H) if ortho else RES
    scene.render.resolution_y = RES
    scene.render.filepath = os.path.join(out, name + ".png")
    bpy.ops.render.render(write_still=True)


shot("front", 0, True)
for name, yaw in (("left30", 30), ("right30", -30), ("side", 90), ("back", 180)):
    shot(name, yaw, False)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "painted.blend"))
print("PAINT_DONE", out, FRONT)
