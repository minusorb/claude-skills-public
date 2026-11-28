"""Turn an image-to-3D shape so the picture's view is exactly its front. TRELLIS (and other canonical-pose models)
return the object in their own pose, not the picture's camera: a figure seen slightly from the side and from above
comes out rotated, and projecting the painting from straight ahead then smears it over the wrong surfaces.

    python img3d_align.py OUT_DIR            (OUT_DIR holds shape.glb and cutout.png; shape.glb is rewritten,
                                              the original kept as shape_canonical.glb)

Searches yaw, pitch and roll (orthographic, bounding boxes matched) for the best silhouette overlap (IoU) with the
cut-out's alpha, coarse then fine. glTF frame: the picture looks along -Z, image x = +X, image down = -Y.
"""
import os
import shutil
import sys

import cv2
import numpy as np
import trimesh
from PIL import Image

out = sys.argv[1]
raw = os.path.join(out, "shape_canonical.glb")
if not os.path.exists(raw):
    shutil.copy(os.path.join(out, "shape.glb"), raw)
mesh = trimesh.load(raw, force="mesh")
V = np.asarray(mesh.vertices, np.float64)
F = np.asarray(mesh.faces)
c0 = (V.max(0) + V.min(0)) / 2
rng = np.random.default_rng(0)
tri = F[rng.choice(len(F), min(len(F), 60000), replace=False)]
S = 192

alpha = np.asarray(Image.open(os.path.join(out, "cutout.png")))[:, :, 3] > 128
ys, xs = np.where(alpha)
crop = alpha[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
h, w = crop.shape
k = (S - 8) / max(h, w)
ref = np.zeros((S, S), np.uint8)
rh, rw = max(1, round(h * k)), max(1, round(w * k))
ref[(S - rh) // 2:(S - rh) // 2 + rh, (S - rw) // 2:(S - rw) // 2 + rw] = cv2.resize(crop.astype(np.uint8), (rw, rh), interpolation=cv2.INTER_NEAREST)
ref = ref > 0
aspect_ref = h / w


def rot(yaw, pitch, roll):
    y, p, r = np.radians([yaw, pitch, roll])
    Ry = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
    Rx = np.array([[1, 0, 0], [0, np.cos(p), -np.sin(p)], [0, np.sin(p), np.cos(p)]])
    Rz = np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])
    return Rz @ Rx @ Ry


def sil(R):
    P = (V - c0) @ R.T
    x, y = P[:, 0], -P[:, 1]
    bw, bh = x.max() - x.min(), y.max() - y.min()
    kk = (S - 8) / max(bw, bh)
    px = (x - (x.max() + x.min()) / 2) * kk + S / 2
    py = (y - (y.max() + y.min()) / 2) * kk + S / 2
    img = np.zeros((S, S), np.uint8)
    pts = np.stack([px, py], 1)[tri].astype(np.int32)
    cv2.fillPoly(img, list(pts), 1)
    return img > 0


def iou(R):
    m = sil(R)
    return (m & ref).sum() / max((m | ref).sum(), 1)


best = (-1, 0, 0, 0)
for yaw in range(-60, 61, 10):
    for pitch in range(-30, 31, 10):
        for roll in range(-20, 21, 10):
            s = iou(rot(yaw, pitch, roll))
            if s > best[0]:
                best = (s, yaw, pitch, roll)
for step in (5, 2, 1):
    improved = True
    while improved:
        improved = False
        _, a, b, c = best
        for da in (-step, 0, step):
            for db in (-step, 0, step):
                for dc in (-step, 0, step):
                    s = iou(rot(a + da, b + db, c + dc))
                    if s > best[0] + 1e-4:
                        best, improved = (s, a + da, b + db, c + dc), True
s0 = iou(np.eye(3))
R = rot(*best[1:])
mesh.vertices = (V - c0) @ R.T + c0
mesh.export(os.path.join(out, "shape.glb"))
cv2.imwrite(os.path.join(out, "align_sil.png"), np.concatenate([ref, sil(R), sil(np.eye(3))], 1).astype(np.uint8) * 255)
print("ALIGN_DONE iou %.3f (was %.3f) yaw %d pitch %d roll %d" % (best[0], s0, *best[1:]))
