"""Image -> 3D shape with Hunyuan3D-2.1 (Tencent; non-commercial licence, not in the EU, UK or South Korea), on a consumer GPU:
one model on the GPU at a time, weights memory-mapped from disk (no CPU copy: GPU memory counts against commit and
there is no page file).

    ~/.claude/bettermodel/img3d/.venv/Scripts/python.exe img3d_hy21.py CUTOUT_RGBA.png OUT_DIR [--seed 1234]
            [--steps 50] [--cfg 5.0] [--octree 384] [--int8]   (--int8: DiT linears in int8, for when commit is short)

Writes OUT_DIR/shape.glb (glTF frame like img3d_triposg.py), cutout.png and texture.png for img3d_texture.py.
"""
import gc
import os
import sys

ROOT = os.path.expanduser("~/.claude/bettermodel/img3d")
sys.path.insert(0, os.path.join(ROOT, "hy21", "hy3dshape"))

import cv2
import numpy as np
import torch
import trimesh
import yaml
from accelerate import init_empty_weights
from PIL import Image

from hy3dshape.utils import instantiate_from_config
from hy3dshape.pipelines import Hunyuan3DDiTFlowMatchingPipeline, retrieve_timesteps, export_to_trimesh

argv = sys.argv[1:]
src, out = argv[0], argv[1]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
os.makedirs(out, exist_ok=True)
im = Image.open(src).convert("RGBA")
im.save(os.path.join(out, "cutout.png"))
a = np.asarray(im).astype(np.float32)
inside = cv2.erode((a[..., 3] > 250).astype(np.uint8), np.ones((5, 5))).astype(np.float32)
lv = [(a[..., :3] * inside[..., None], inside)]
while min(lv[-1][1].shape) > 4:
    c, w = lv[-1]
    lv.append((cv2.pyrDown(c), cv2.pyrDown(w)))
col = lv[-1][0] / np.maximum(lv[-1][1], 1e-6)[..., None]
for c, w in reversed(lv[:-1]):
    up = cv2.resize(col, (w.shape[1], w.shape[0]))
    k = np.clip(w * 4, 0, 1)[..., None]
    col = c / np.maximum(w, 1e-6)[..., None] * k + up * (1 - k)
Image.fromarray(np.clip(col, 0, 255).astype(np.uint8)).save(os.path.join(out, "texture.png"))

D = os.path.join(ROOT, "weights", "hy21", "hunyuan3d-dit-v2-1")
cfg = yaml.safe_load(open(os.path.join(D, "config.yaml")))
# model.fp16.ckpt was split once into model/vae/conditioner.safetensors: torch.load(mmap=True) maps copy-on-write,
# which Windows charges to commit in full (7.3 GB) and the GPU copy then ran out.


class QLinear(torch.nn.Module):
    """int8 weights with one fp16 scale per output row: the 6.1 GB DiT fits in 3.1 GB (low commit memory (small or no page file))."""
    def __init__(self, lin):
        super().__init__()
        self.register_buffer("qw", torch.empty(lin.weight.shape, dtype=torch.int8, device="meta"))
        self.register_buffer("sc", torch.empty(lin.weight.shape[0], dtype=torch.float16, device="meta"))
        self.bias = lin.bias

    @property
    def weight(self):
        return self.qw.to(torch.float16) * self.sc[:, None]

    def forward(self, x):
        return torch.nn.functional.linear(x, self.weight.to(x.dtype), None if self.bias is None else self.bias.to(x.dtype))


def load(name, dtype=torch.float16):
    import json, struct
    with init_empty_weights(include_buffers=False):
        m = instantiate_from_config(cfg[name])
    bufs = {k: v.clone() for k, v in m.named_buffers() if v.device.type != "meta"}
    m = m.to(dtype)
    quant = {}
    if name == "model" and "--int8" in argv:
        for mn, mod in list(m.named_modules()):
            for cn, ch in list(mod.named_children()):
                if isinstance(ch, torch.nn.Linear) and ch.weight.numel() >= 1 << 20:
                    setattr(mod, cn, QLinear(ch))
                    quant[(mn + "." if mn else "") + cn + ".weight"] = getattr(mod, cn)
    m = m.to_empty(device="cuda")
    for k, v in bufs.items():
        mod, _, nm = k.rpartition(".")
        sub = m.get_submodule(mod) if mod else m
        sub._buffers[nm] = v.to("cuda", sub._buffers[nm].dtype if v.is_floating_point() else v.dtype)
    own = m.state_dict()
    kinds = {"F16": torch.float16, "F32": torch.float32, "BF16": torch.bfloat16, "I64": torch.int64}
    seen = set()
    with open(os.path.join(D, name + ".safetensors"), "rb") as fh:       # one tensor at a time, straight to the GPU
        n = struct.unpack("<Q", fh.read(8))[0]
        hdr = json.loads(fh.read(n))
        for k, info in hdr.items():
            if k not in own and k not in quant:
                continue
            a_, b_ = info["data_offsets"]
            fh.seek(8 + n + a_)
            t = torch.frombuffer(bytearray(fh.read(b_ - a_)), dtype=kinds[info["dtype"]]).reshape(info["shape"])
            if k in quant:
                w = t.to("cuda", torch.float32)
                sc = w.abs().amax(1).clamp_min(1e-8) / 127
                quant[k].qw.copy_((w / sc[:, None]).round().clamp(-127, 127).to(torch.int8))
                quant[k].sc.copy_(sc.half())
                del w
            else:
                own[k].copy_(t.to("cuda", own[k].dtype))
            seen.add(k)
    left = [k for k in own if k not in seen and k not in bufs and not k.endswith((".qw", ".sc"))]
    if left:
        print("NOT IN FILE", name, left[:5], len(left))
    return m.eval()


def free():
    gc.collect()
    torch.cuda.empty_cache()


pipe = Hunyuan3DDiTFlowMatchingPipeline.__new__(Hunyuan3DDiTFlowMatchingPipeline)
pipe.image_processor = instantiate_from_config(cfg["image_processor"])
pipe.scheduler = instantiate_from_config(cfg["scheduler"])
pipe.kwargs = {}
type(pipe).device = property(lambda s: torch.device("cuda"))
type(pipe).dtype = property(lambda s: torch.float16)
CFG = float(opt("--cfg", "5.0"))
with torch.inference_mode():
    pipe.conditioner = load("conditioner")
    ci = pipe.prepare_image(im, None)
    image = ci.pop("image")
    cond = pipe.encode_cond(image=image, additional_cond_inputs=ci, do_classifier_free_guidance=True, dual_guidance=False)
    pipe.conditioner = None
    free()
    pipe.model = load("model")
    pipe.vae = type("V", (), {"latent_shape": (cfg["vae"]["params"]["num_latents"], cfg["vae"]["params"]["embed_dim"])})()
    steps = int(opt("--steps", "50"))
    ts, steps = retrieve_timesteps(pipe.scheduler, steps, "cuda", sigmas=np.linspace(0, 1, steps))
    g = torch.Generator(device="cuda").manual_seed(int(opt("--seed", "1234")))
    lat = pipe.prepare_latents(1, torch.float16, torch.device("cuda"), g)
    for i, t in enumerate(ts):
        x = torch.cat([lat] * 2)
        tt = t.expand(2).to(lat.dtype) / pipe.scheduler.config.num_train_timesteps
        npred = pipe.model(x, tt, cond, guidance=None)
        c_, u_ = npred.chunk(2)
        lat = pipe.scheduler.step(u_ + CFG * (c_ - u_), t, lat).prev_sample
        if i % 10 == 0:
            print("step", i, flush=True)
    pipe.model = None
    free()
    pipe.vae = load("vae")
    pipe.set_surface_extractor(None)
    meshes = pipe._export(lat, "trimesh", 1.01, 0.0, 8000, int(opt("--octree", "384")), None, enable_pbar=False)
m = meshes[0] if isinstance(meshes, list) else meshes
mesh = trimesh.Trimesh(m.vertices, m.faces)
parts = mesh.split(only_watertight=False)
if len(parts) > 1:
    big = max(len(p.faces) for p in parts)
    mesh = trimesh.util.concatenate([p for p in parts if len(p.faces) > big * 0.01])
mesh.export(os.path.join(out, "shape.glb"))
print("HY21_DONE", out, len(mesh.vertices), "verts", len(mesh.faces), "faces")
