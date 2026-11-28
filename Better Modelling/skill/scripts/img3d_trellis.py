"""Image -> 3D shape with TRELLIS (Microsoft, MIT), run locally with no compiled extensions: sparse attention through
PyTorch SDPA (patched into img3d/TRELLIS), sparse conv through the spconv-cu120 wheel. Thin cloth (a lifted skirt,
hems) stays whole where TripoSG and Hunyuan3D-2 tear it.

    ~/.claude/bettermodel/img3d/.venv-trellis/Scripts/python.exe img3d_trellis.py CUTOUT_RGBA.png OUT_DIR [--seed 1]
            [--steps 25] [--cfg 7.5]

Writes OUT_DIR/shape.glb (glTF frame, the picture looks along -Z like img3d_triposg.py), cutout.png and texture.png,
so img3d_texture.py paints it the same way. Weights: img3d/weights/TRELLIS-image-large (meshes only, 2.8 GB).
"""
import os
import sys

os.environ.setdefault("ATTN_BACKEND", "sdpa")
os.environ.setdefault("SPARSE_ATTN_BACKEND", "sdpa")
os.environ.setdefault("SPCONV_ALGO", "native")
ROOT = os.path.expanduser("~/.claude/bettermodel/img3d")
sys.path.insert(0, os.path.join(ROOT, "TRELLIS"))

import cv2
import numpy as np
import torch
import trimesh
from PIL import Image
from trellis.pipelines import TrellisImageTo3DPipeline

argv = sys.argv[1:]
src, out = argv[0], argv[1]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
os.makedirs(out, exist_ok=True)
im = Image.open(src).convert("RGBA")
im.save(os.path.join(out, "cutout.png"))
a = np.asarray(im).astype(np.float32)
inside = cv2.erode((a[..., 3] > 250).astype(np.uint8), np.ones((5, 5))).astype(np.float32)
lv = [(a[..., :3] * inside[..., None], inside)]           # colours bled past the silhouette (see img3d_triposg.py)
while min(lv[-1][1].shape) > 4:
    c, w = lv[-1]
    lv.append((cv2.pyrDown(c), cv2.pyrDown(w)))
col = lv[-1][0] / np.maximum(lv[-1][1], 1e-6)[..., None]
for c, w in reversed(lv[:-1]):
    up = cv2.resize(col, (w.shape[1], w.shape[0]))
    k = np.clip(w * 4, 0, 1)[..., None]
    col = c / np.maximum(w, 1e-6)[..., None] * k + up * (1 - k)
Image.fromarray(np.clip(col, 0, 255).astype(np.uint8)).save(os.path.join(out, "texture.png"))

import gc
import json
from torchvision import transforms
from trellis import models as tmodels
from trellis.pipelines import samplers

W = os.path.join(ROOT, "weights", "TRELLIS-image-large")
ARGS = json.load(open(os.path.join(W, "pipeline.json")))["args"]


class OneAtATime(dict):
    """Each model is loaded onto the GPU when the pipeline asks for it and the previous one is dropped: on Windows
    GPU memory counts against commit (short with a small or no page file), and all of TRELLIS at once ran out."""
    def __getitem__(self, k):
        if not dict.__contains__(self, k):
            for o in list(dict.keys(self)):
                dict.__delitem__(self, o)
            gc.collect()
            torch.cuda.empty_cache()
            if k == "image_cond_model":
                m = torch.hub.load("facebookresearch/dinov2", ARGS["image_cond_model"], pretrained=True).eval().cuda()
            else:
                m = tmodels.from_pretrained(os.path.join(W, ARGS["models"][k])).eval()
            dict.__setitem__(self, k, m)
        return dict.__getitem__(self, k)


pipe = TrellisImageTo3DPipeline.__new__(TrellisImageTo3DPipeline)
pipe.models = OneAtATime()
pipe.sparse_structure_sampler = getattr(samplers, ARGS["sparse_structure_sampler"]["name"])(**ARGS["sparse_structure_sampler"]["args"])
pipe.sparse_structure_sampler_params = ARGS["sparse_structure_sampler"]["params"]
pipe.slat_sampler = getattr(samplers, ARGS["slat_sampler"]["name"])(**ARGS["slat_sampler"]["args"])
pipe.slat_sampler_params = ARGS["slat_sampler"]["params"]
pipe.slat_normalization = ARGS["slat_normalization"]
pipe.rembg_session = None
pipe.image_cond_model_transform = transforms.Compose([transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])])
type(pipe).device = property(lambda self: torch.device("cuda"))
steps, cfg = int(opt("--steps", "25")), float(opt("--cfg", "7.5"))
res = pipe.run(im, seed=int(opt("--seed", "1")), formats=["mesh"],
               sparse_structure_sampler_params={"steps": steps, "cfg_strength": cfg},
               slat_sampler_params={"steps": steps, "cfg_strength": 3.0})
m = res["mesh"][0]
V = m.vertices.detach().float().cpu().numpy()
F = m.faces.detach().cpu().numpy().astype(np.int64)
V = V @ np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], np.float64)   # TRELLIS z-up -> glTF y-up (as its own to_glb)
kw = {}
if getattr(m, "vertex_attrs", None) is not None:
    vc = m.vertex_attrs[:, :3].detach().float().clamp(0, 1).cpu().numpy()
    kw["vertex_colors"] = np.concatenate([vc * 255, np.full((len(vc), 1), 255)], 1).astype(np.uint8)
mesh = trimesh.Trimesh(V, F, process=False, **kw)
parts = mesh.split(only_watertight=False)
if len(parts) > 1:
    big = max(len(p.faces) for p in parts)
    mesh = trimesh.util.concatenate([p for p in parts if len(p.faces) > big * 0.01])
mesh.export(os.path.join(out, "shape.glb"))
print("TRELLIS_DONE", out, len(mesh.vertices), "verts", len(mesh.faces), "faces")
