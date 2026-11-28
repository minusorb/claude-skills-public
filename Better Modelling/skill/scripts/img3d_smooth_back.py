"""Smooth the hidden side of an image-to-3D shape: the model never saw the back, so it invents lumps ("bubbles" on a
shirt back) that the painted views then draw as blobs. The front, which the picture shows, is left exactly as it is.

    ~/.claude/bettermodel/img3d/.venv/Scripts/python.exe img3d_smooth_back.py OUT_DIR [--iters 25] [--from 0.15]

Rewrites OUT_DIR/shape.glb (the original is kept as shape_raw.glb). glTF frame: the picture looks along -Z.
"""
import os
import shutil
import sys

import numpy as np
import trimesh

argv = sys.argv[1:]
out = argv[0]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
raw = os.path.join(out, "shape_raw.glb")
if not os.path.exists(raw):
    shutil.copy(os.path.join(out, "shape.glb"), raw)
m = trimesh.load(raw, force="mesh")
V = np.asarray(m.vertices, np.float64)
n = m.vertex_normals
front = np.array([0, 0, 1.0])
facing = n @ front
w = np.clip((float(opt("--from", "0.15")) - facing) / 0.35, 0, 1)        # 0 on the front, 1 on the back
adj = m.vertex_adjacency_graph
nbr = trimesh.graph.neighbors(m.edges_unique, len(V))
deg = np.array([len(x) for x in nbr])
flat = np.concatenate([np.asarray(x, np.int64) for x in nbr])
own = np.repeat(np.arange(len(V)), deg)
S = V.copy()
for it in range(int(opt("--iters", "25"))):
    for lam in (0.5, -0.53):                                               # Taubin: smooths without shrinking
        avg = np.zeros_like(S)
        np.add.at(avg, own, S[flat])
        avg /= np.maximum(deg, 1)[:, None]
        S = S + lam * w[:, None] * (avg - S)
m.vertices = S
m.export(os.path.join(out, "shape.glb"))
print("SMOOTH_BACK_DONE", int((w > 0).sum()), "of", len(V), "vertices moved")
