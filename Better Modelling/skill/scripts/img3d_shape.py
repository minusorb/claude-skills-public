"""Image -> 3D shape with Hunyuan3D-2 (Tencent, non-commercial licence; not for use in the EU, UK or South Korea).

    ~/.claude/bettermodel/img3d/.venv/Scripts/python.exe img3d_shape.py IN.png OUT_DIR [--erase x0,y0,x1,y1 ...] [--steps 50] [--octree 380]

Cuts the character out (rembg), erases boxes you name (speech bubbles, text), upscales small pictures, and writes
OUT_DIR/cutout.png (the exact picture the shape was made from: project THIS onto the mesh) and OUT_DIR/shape.glb.
"""
import os
import sys

HERE = os.path.expanduser("~/.claude/bettermodel/img3d/Hunyuan3D-2")
sys.path.insert(0, HERE)

import numpy as np
import torch
from PIL import Image

argv = sys.argv[1:]
src, out = argv[0], argv[1]
os.makedirs(out, exist_ok=True)


def opt(name, default):
    return argv[argv.index(name) + 1] if name in argv else default


erase = [tuple(int(v) for v in argv[i + 1].split(",")) for i, a in enumerate(argv) if a == "--erase"]
img = Image.open(src).convert("RGBA")
if max(img.size) < 1024:                                 # small pictures: upscale first, the shape model sees more
    k = 1024 / max(img.size)
    img = img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)
    erase = [tuple(round(v * k) for v in b) for b in erase]
from rembg import new_session, remove                    # small anime cut-out model; the 1 GB default ran out of RAM

if np.array(img)[:, :, 3].min() < 250:                  # already cut out (transparent background): keep its alpha
    cut = img
else:
    cut = remove(img.convert("RGB"), session=new_session(opt("--cutter", "isnet-anime")), bgcolor=[255, 255, 255, 0])
a = np.array(cut)
for x0, y0, x1, y1 in erase:
    a[y0:y1, x0:x1, 3] = 0
cut = Image.fromarray(a)
cut.save(os.path.join(out, "cutout.png"))
import cv2                                               # texture: the picture with its colours grown past the edges,
rgb = np.array(img.convert("RGB"))[:, :, ::-1].copy()    # so the mesh rim never picks up background
hole = (a[:, :, 3] < 128).astype(np.uint8) * 255
small = cv2.resize(rgb, None, fx=0.25, fy=0.25)
fill = cv2.inpaint(small, cv2.resize(hole, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_NEAREST), 6, cv2.INPAINT_TELEA)
fill = cv2.resize(fill, (rgb.shape[1], rgb.shape[0]))
tex = np.where(hole[:, :, None] > 0, fill, rgb)
cv2.imwrite(os.path.join(out, "texture.png"), tex)
k_ = max(31, (max(tex.shape[:2]) // 18) | 1)            # back and sides: the same colours, softly blurred, no features
cv2.imwrite(os.path.join(out, "texture_back.png"), cv2.GaussianBlur(tex, (k_, k_), 0))

from hy3dgen.shapegen import FloaterRemover, DegenerateFaceRemover, FaceReducer

def staged_generate(folder, image, steps, octree, seed, guidance=5.0):
    """Hunyuan3D-2 run one part at a time: image encoder, then the shape model, then the decoder, each loaded straight
    onto the GPU tensor by tensor and freed before the next. On Windows every GPU byte also counts against system
    commit, and with low commit memory (small or no page file) the whole 4.9 GB model plus working memory does not fit; one part at a time does."""
    import gc
    import json
    import struct
    import yaml
    from hy3dgen.shapegen.pipelines import instantiate_from_config, retrieve_timesteps
    from diffusers.utils.torch_utils import randn_tensor
    cfg = yaml.safe_load(open(os.path.join(folder, "config.yaml")))
    path = os.path.join(folder, "model.fp16.safetensors")
    kinds = {"F16": torch.float16, "F32": torch.float32, "BF16": torch.bfloat16, "I64": torch.int64, "I32": torch.int32}
    dev, dt = torch.device("cuda"), torch.float16

    def load(part, device="cuda"):
        sd = {}
        with open(path, "rb") as fh:
            n = struct.unpack("<Q", fh.read(8))[0]
            header = json.loads(fh.read(n))
            base = 8 + n
            for key, info in header.items():
                if key == "__metadata__" or not key.startswith(part + "."):
                    continue
                s0, s1 = info["data_offsets"]
                fh.seek(base + s0)
                buf = bytearray(fh.read(s1 - s0))           # kept alive until the tensor owns a copy (a freed buffer crashed the CPU path)
                t = torch.frombuffer(buf, dtype=kinds[info["dtype"]]).reshape(info["shape"])
                t2 = t.to(device, dt if t.is_floating_point() else t.dtype)
                if t2.data_ptr() == t.data_ptr():
                    t2 = t2.clone()
                sd[key[len(part) + 1:]] = t2
                del t, buf
        return sd

    def build(part):
        with torch.device("meta"):
            mod = instantiate_from_config(cfg[part])
        mod.load_state_dict(load(part), assign=True)
        left = [k for k, v in list(mod.named_parameters()) + list(mod.named_buffers()) if v.is_meta]
        if left:
            raise RuntimeError(f"{part}: not in the checkpoint: {left[:5]}")
        return mod.eval()

    def free(*mods):
        for m in mods:
            del m
        gc.collect()
        torch.cuda.empty_cache()

    class P:                                             # just enough of the pipeline for its helper methods
        pass
    from hy3dgen.shapegen.pipelines import Hunyuan3DDiTFlowMatchingPipeline as HP
    p = P()
    p.device, p.dtype = dev, dt
    p.image_processor = instantiate_from_config(cfg["image_processor"])
    p.scheduler = instantiate_from_config(cfg["scheduler"])
    with torch.inference_mode():
        cond_inputs = HP.prepare_image(p, image)
        img = cond_inputs.pop("image").to(dev, dt)
        cond_inputs = {k: (v.to(dev, dt) if isinstance(v, torch.Tensor) else v) for k, v in cond_inputs.items()}
        p.conditioner = build("conditioner")
        cond = HP.encode_cond(p, image=img, additional_cond_inputs=cond_inputs, do_classifier_free_guidance=True, dual_guidance=False)
        cond = {k: (v.detach().clone() if isinstance(v, torch.Tensor) else v) for k, v in cond.items()}
        del p.conditioner
        free()
        print("STAGE cond done", flush=True)

        model = build("model")
        sigmas = np.linspace(0, 1, steps)
        timesteps, _ = retrieve_timesteps(p.scheduler, steps, dev, sigmas=sigmas)
        vae_cfg = cfg["vae"]["params"]
        latents = randn_tensor((1, vae_cfg["num_latents"], vae_cfg["embed_dim"]), generator=torch.manual_seed(seed), device=dev, dtype=dt)
        for i, t in enumerate(timesteps):
            x = torch.cat([latents] * 2)
            ts = t.expand(x.shape[0]).to(dt) / p.scheduler.config.num_train_timesteps
            pred = model(x, ts, cond, guidance=None)
            pc, pu = pred.chunk(2)
            latents = p.scheduler.step(pu + guidance * (pc - pu), t, latents).prev_sample
        del model
        free()
        print("STAGE shape done", flush=True)

        vae = instantiate_from_config(cfg["vae"])        # small, and has computed buffers: build it normally
        vae.load_state_dict({k: v.float() for k, v in load("vae", "cpu").items()}, strict=False)
        vae = vae.to(dev, dt).eval()
        p.vae = vae
        HP.set_surface_extractor(p, None)
        out = HP._export(p, latents, "trimesh", 1.01, 0.0, 8000, octree, None, enable_pbar=False)
        return out[0]


mesh = staged_generate(os.path.expanduser(opt("--weights", "~/.cache/hy3dgen/tencent/Hunyuan3D-2/hunyuan3d-dit-v2-0")), cut,
                       int(opt("--steps", "50")), int(opt("--octree", "380")), int(opt("--seed", "2025")))
mesh = FloaterRemover()(mesh)
mesh = DegenerateFaceRemover()(mesh)
mesh = FaceReducer()(mesh, max_facenum=int(opt("--faces", "200000")))
mesh.export(os.path.join(out, "shape.glb"))
print("IMG3D_DONE", out, len(mesh.vertices), "verts")
