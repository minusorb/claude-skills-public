"""Image -> 3D shape with TripoSG (VAST / Tripo's own open model, MIT): sharper, cleaner shapes than Hunyuan3D-2.

    ~/.claude/bettermodel/img3d/.venv/Scripts/python.exe img3d_triposg.py CUTOUT_RGBA.png OUT_DIR [--seed 42] [--steps 50]
            [--cfg 7] [--faces 400000]

CUTOUT_RGBA.png: the character already cut out (alpha). Writes OUT_DIR/shape.glb, cutout.png and texture.png, the
folder img3d_texture.py paints. Weights in ~/.claude/bettermodel/img3d/weights/TripoSG (8 GB); diso (CUDA-only
marching cubes) is replaced by a scikit-image shim in img3d/shims.
"""
import os
import sys

ROOT = os.path.expanduser("~/.claude/bettermodel/img3d")
sys.path[:0] = [os.path.join(ROOT, "shims"), os.path.join(ROOT, "TripoSG"), os.path.join(ROOT, "TripoSG", "scripts")]

import numpy as np
import torch
import trimesh
from PIL import Image

from triposg.pipelines.pipeline_triposg import TripoSGPipeline
from image_process import prepare_image

argv = sys.argv[1:]
src, out = argv[0], argv[1]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
os.makedirs(out, exist_ok=True)
im = Image.open(src).convert("RGBA")
im.save(os.path.join(out, "cutout.png"))
import cv2
a = np.asarray(im).astype(np.float32)
inside = cv2.erode((a[..., 3] > 250).astype(np.uint8), np.ones((5, 5))).astype(np.float32)
lv = [(a[..., :3] * inside[..., None], inside)]           # push-pull: colours spread outward past the silhouette, so
while min(lv[-1][1].shape) > 4:                            # edge samples never pick up the backdrop or the outline
    c, w = lv[-1]
    lv.append((cv2.pyrDown(c), cv2.pyrDown(w)))
col = lv[-1][0] / np.maximum(lv[-1][1], 1e-6)[..., None]
for c, w in reversed(lv[:-1]):
    up = cv2.resize(col, (w.shape[1], w.shape[0]))
    k = np.clip(w * 4, 0, 1)[..., None]
    col = c / np.maximum(w, 1e-6)[..., None] * k + up * (1 - k)
Image.fromarray(np.clip(col, 0, 255).astype(np.uint8)).save(os.path.join(out, "texture.png"))

W = os.path.join(ROOT, "weights", "TripoSG")


def streamed(cls, sub, fname, from_cfg, dtype=torch.float16):
    """Build on the GPU uninitialised, then copy the weights in one tensor at a time: on Windows GPU memory counts
    against commit and commit memory is often short, so a CPU copy of the model on top runs out."""
    import json as _j, struct
    from accelerate import init_empty_weights
    with init_empty_weights(include_buffers=False):
        m = from_cfg(os.path.join(W, sub))
    bufs = {k: v.clone() for k, v in m.named_buffers() if v.device.type != "meta"}   # to_empty would wipe them
    m = m.to(dtype).to_empty(device="cuda")
    for k, v in bufs.items():
        mod, _, name = k.rpartition(".")
        smod = m.get_submodule(mod) if mod else m
        smod._buffers[name] = v.to("cuda", v.dtype if not v.is_floating_point() else smod._buffers[name].dtype)
    sd = m.state_dict()
    kinds = {"F16": torch.float16, "F32": torch.float32, "I64": torch.int64}
    seen = set()
    with open(os.path.join(W, sub, fname), "rb") as fh:
        n = struct.unpack("<Q", fh.read(8))[0]
        hdr = _j.loads(fh.read(n))
        for k, info in hdr.items():
            if k == "__metadata__" or k not in sd:
                continue
            a, b = info["data_offsets"]
            fh.seek(8 + n + a)
            t = torch.frombuffer(bytearray(fh.read(b - a)), dtype=kinds[info["dtype"]]).reshape(info["shape"])
            sd[k].copy_(t.to("cuda", sd[k].dtype))
            seen.add(k)
    missing = [k for k in sd if k not in seen]
    missing = [k for k in missing if k not in bufs]
    if missing:
        print("NOT IN FILE (kept as initialised):", missing[:8], len(missing))
    return m.eval()


from triposg.models.transformers.triposg_transformer import TripoSGDiTModel
from triposg.models.autoencoders.autoencoder_kl_triposg import TripoSGVAEModel
from triposg.schedulers.scheduling_rectified_flow import RectifiedFlowScheduler
from transformers import Dinov2Model, Dinov2Config, BitImageProcessor
cfg = lambda cls: (lambda d: cls.from_config(cls.load_config(d)))
from triposg.inference_utils import flash_extract_geometry
from diffusers.pipelines.stable_diffusion_3.pipeline_stable_diffusion_3 import retrieve_timesteps
import gc


def free(*ms):
    for m in ms:
        del m
    gc.collect()
    torch.cuda.empty_cache()


img = prepare_image(os.path.join(out, "cutout.png"), bg_color=np.array([1.0, 1.0, 1.0]), rmbg_net=None)
img.save(os.path.join(out, "triposg_input.png"))
CFG = float(opt("--cfg", "7.0"))
with torch.no_grad():                                      # one model on the GPU at a time (commit: see streamed())
    enc = streamed(Dinov2Model, "image_encoder_dinov2", "model.safetensors", lambda d: Dinov2Model(Dinov2Config.from_pretrained(d)))
    px = BitImageProcessor.from_pretrained(os.path.join(W, "feature_extractor_dinov2"))(img, return_tensors="pt").pixel_values
    emb = enc(px.to("cuda", torch.float16)).last_hidden_state
    emb = torch.cat([torch.zeros_like(emb), emb])
    free(enc); enc = None; free()
    tr = streamed(TripoSGDiTModel, "transformer", "diffusion_pytorch_model.safetensors", cfg(TripoSGDiTModel))
    sch = RectifiedFlowScheduler.from_pretrained(os.path.join(W, "scheduler"))
    ts, _ = retrieve_timesteps(sch, int(opt("--steps", "50")), "cuda", None)
    g = torch.Generator(device="cuda").manual_seed(int(opt("--seed", "42")))
    lat = torch.randn((1, 2048, tr.config.in_channels), generator=g, device="cuda", dtype=torch.float16)
    for i, t in enumerate(ts):
        npred = tr(torch.cat([lat] * 2), t.expand(2), encoder_hidden_states=emb, return_dict=False)[0]
        u, c = npred.chunk(2)
        lat = sch.step(u + CFG * (c - u), t, lat, return_dict=False)[0]
        if i % 10 == 0:
            print("step", i, flush=True)
    tr = None; free()
    vae = streamed(TripoSGVAEModel, "vae", "diffusion_pytorch_model.safetensors", cfg(TripoSGVAEModel), torch.float32)
    lat = lat.float()                                      # fp16 occupancy logits come out terraced
    import triposg.inference_utils as iu
    from triposg.inference_utils import hierarchical_extract_geometry
    ISO = float(opt("--iso", "0"))
    _mc = iu.measure.marching_cubes

    class _M:                                              # the occupancy grid is kept and cut at --iso: thin cloth
        @staticmethod                                      # whose logits dip just under 0 comes out torn at 0
        def marching_cubes(g, level, method="lewiner"):
            if "--save-grid" in argv:
                np.save(os.path.join(out, "grid.npy"), g.astype(np.float16))
            return _mc(g, ISO, method=method)
    iu.measure = _M
    o = hierarchical_extract_geometry(lambda x: vae.decode(lat, sampled_points=x).sample, "cuda",   # dense + refined grid, plain marching cubes
                                      bounds=(-1.005, -1.005, -1.005, 1.005, 1.005, 1.005), dense_octree_depth=int(opt("--dense", "9")),
                                      hierarchical_octree_depth=int(opt("--octree", "9")))[0]
mesh = trimesh.Trimesh(o[0].astype(np.float32), np.ascontiguousarray(o[1]))
parts = mesh.split(only_watertight=False)
if len(parts) > 1:                                         # drop floating specks
    big = max(len(p.faces) for p in parts)
    mesh = trimesh.util.concatenate([p for p in parts if len(p.faces) > big * 0.01])
n = int(opt("--faces", "400000"))
if len(mesh.faces) > n:
    import pymeshlab
    ms = pymeshlab.MeshSet()
    ms.add_mesh(pymeshlab.Mesh(vertex_matrix=mesh.vertices, face_matrix=mesh.faces))
    ms.meshing_merge_close_vertices()
    ms.meshing_decimation_quadric_edge_collapse(targetfacenum=n, preservenormal=True)
    m = ms.current_mesh()
    mesh = trimesh.Trimesh(m.vertex_matrix(), m.face_matrix())
mesh.export(os.path.join(out, "shape.glb"))
print("TRIPOSG_DONE", out, len(mesh.vertices), "verts", len(mesh.faces), "faces")
