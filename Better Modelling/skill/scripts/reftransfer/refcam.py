import bpy, sys, math
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
out, lo_z, hi_z, W, H = argv[0], float(argv[1]), float(argv[2]), int(argv[3]), int(argv[4])
sc = bpy.context.scene
full = bpy.data.objects["Full"]
arm = bpy.data.objects["Armature"]
head = arm.matrix_world @ arm.pose.bones["J_Bip_C_Head"].head
print("HEAD", tuple(round(v, 3) for v in head))
cam = bpy.data.objects.get("RefCam") or bpy.data.objects.new("RefCam", bpy.data.cameras.new("RefCam"))
if cam.name not in sc.collection.objects: sc.collection.objects.link(cam)
target = Vector((head.x, head.y, (lo_z + hi_z) / 2))
d = (full.location - Vector((full.location.x * 0, 0, 0)))
dirv = (full.location - target); dirv.z = 0; dirv.normalize()
dist = 4.0
cam.location = target + dirv * dist
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.sensor_fit = "VERTICAL"
cam.data.sensor_height = 24
cam.data.lens = 24 * dist / (hi_z - lo_z)
sc.camera = cam
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.film_transparent = True
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
print("CAM", tuple(cam.location), cam.data.lens)
