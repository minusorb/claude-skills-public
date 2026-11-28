"""Cel renders of an mmd_tpose.py model.blend: blender -b model.blend -P mmd_look.py -- OUT [RES]
env: CEL=1 (apply mmd_cel.py first), WCOL, WSTR, KEY, FILL, ONLY=turn_0,portrait,..."""
import bpy, sys, os, math
if os.environ.get("CEL", "1") == "1":
    exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__ if "__file__" in dir() else sys.argv[sys.argv.index("-P") + 1])), "mmd_cel.py"), encoding="utf-8").read())
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]; out = os.path.abspath(a[0]); os.makedirs(out, exist_ok=True)
RES = int(a[1]) if len(a) > 1 else 1600
sc = bpy.context.scene
for o in list(sc.objects):
    if o.type in ("LIGHT", "CAMERA"):
        bpy.data.objects.remove(o)
sc.render.engine = "BLENDER_EEVEE"; sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
bgn = w.node_tree.nodes["Background"]; bgn.inputs[0].default_value = tuple(float(v) for v in os.environ.get("WCOL", "0.42,0.43,0.46").split(",")) + (1,); bgn.inputs[1].default_value = float(os.environ.get("WSTR", "1.15"))
for r_, e in (((55, 0, -15), float(os.environ.get("KEY", "2.6"))), ((70, 0, 160), float(os.environ.get("FILL", "0.8")))):
    l = bpy.data.objects.new("L", bpy.data.lights.new("L", "SUN")); l.data.energy, l.data.use_shadow = e, False
    l.rotation_euler = [math.radians(v) for v in r_]; sc.collection.objects.link(l)
meshes = [o for o in sc.objects if o.type == "MESH" and not o.hide_render and o.visible_get()]
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
ctr, size = (lo + hi) / 2, hi - lo
cam = bpy.data.objects.new("C", bpy.data.cameras.new("C")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = "ORTHO"
views = [(f"turn_{i}", ang, ctr.z, max(size.x, size.z) * 1.06) for i, ang in enumerate(range(0, 360, 45))]
views += [("portrait", 0, hi.z - size.z * 0.13, size.z * 0.28), ("portrait_45", 45, hi.z - size.z * 0.13, size.z * 0.28),
          ("portrait_90", 90, hi.z - size.z * 0.13, size.z * 0.28), ("portrait_back", 180, hi.z - size.z * 0.13, size.z * 0.28),
          ("legs", 0, lo.z + size.z * 0.25, size.z * 0.5), ("hands", 0, ctr.z + size.z * 0.12, size.z * 0.3)]
ONLY = os.environ.get("ONLY")
for nm, az, cz, scale in views:
    if ONLY and nm not in ONLY.split(","):
        continue
    sc.render.resolution_x = sc.render.resolution_y = RES
    cam.data.ortho_scale = scale
    r = math.radians(az); tgt = Vector((ctr.x, ctr.y, cz))
    cam.location = tgt + Vector((math.sin(r), -math.cos(r), 0.03)).normalized() * 30
    cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(out, nm + ".png"); bpy.ops.render.render(write_still=True)
print("LOOK_DONE")
