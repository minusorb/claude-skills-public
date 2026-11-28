"""Paint ALL sides of an image-to-3D mesh the way Tripo does: a multiview model draws the back and sides, then the
views are baked onto the mesh. Hunyuan3D-Paint (multiview diffusion) without its compiled parts:

    ~/.claude/bettermodel/img3d/.venv/Scripts/python.exe img3d_texture.py OUT_DIR [--steps 30] [--subdiv 1]

OUT_DIR is an img3d_shape.py folder (shape.glb, cutout.png). Writes views/*.png (the drawn views and the normal and
position maps they were drawn from) and painted.glb (vertex colours, same frame as shape.glb).

Hunyuan's renderer and baker need CUDA extensions compiled with MSVC; here a small GPU rasterizer that follows the
same camera, projection, pixel and colour conventions (custom_rasterizer: row 0 is the bottom row, depth min wins)
makes the normal and position maps, and baking is per vertex (cos^4 weights, depth-tested). Only the paint UNet and
the VAE are loaded, straight to the GPU, because on Windows GPU memory counts against commit and commit memory is often short (small or no page file).
"""
import json
import math
import os
import struct
import sys

HERE = os.path.expanduser("~/.claude/bettermodel/img3d/Hunyuan3D-2")
sys.path.insert(0, HERE)

import numpy as np
import torch
import trimesh
from PIL import Image

argv = sys.argv[1:]
out = argv[0]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
dev = torch.device("cuda")
VIEWS = os.path.join(out, "views")
os.makedirs(VIEWS, exist_ok=True)

ELEVS = [0, 0, 0, 0, 90, -90]
AZIMS = [0, 90, 180, 270, 0, 180]
WEIGHTS = [1, 0.1, 0.5, 0.1, 0.05, 0.05]
NV = int(opt("--views", "4"))                             # 4: front, sides, back (top/bottom weigh almost nothing; fits in less memory)
ELEVS, AZIMS, WEIGHTS = ELEVS[:NV], AZIMS[:NV], WEIGHTS[:NV]
SIZE = 512


# ---------- mesh in Hunyuan's render frame ----------
mesh = trimesh.load(os.path.join(out, "shape.glb"), force="mesh")
V0 = np.asarray(mesh.vertices, np.float64)
SLIM = float(opt("--slim", "1"))                         # <1 thins the figure front-to-back (image-to-3D tends to make bodies too deep)
if SLIM != 1:
    c_ = (V0.max(0) + V0.min(0)) / 2
    V0[:, 2] = c_[2] + (V0[:, 2] - c_[2]) * SLIM          # glTF z = depth toward the viewer
F = np.asarray(mesh.faces, np.int64)


def to_frame(v):
    v = v.copy()
    v[:, [0, 1]] = -v[:, [0, 1]]
    v[:, [1, 2]] = v[:, [2, 1]]
    return v


Vf = to_frame(V0)
centre = (Vf.max(0) + Vf.min(0)) / 2
scale = np.linalg.norm(Vf - centre, axis=1).max() * 2.0
SCALE_FACTOR = 1.15
K = SCALE_FACTOR / scale


def frame_pos(v0):
    return (to_frame(v0) - centre) * K


def vertex_normals(v, f):
    fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-12
    return trimesh.geometry.mean_vertex_normals(len(v), f, fn)


def mv_matrix(elev, azim, dist=1.45):
    elev, azim = -elev, azim + 90
    e, a = math.radians(elev), math.radians(azim)
    cam = np.array([dist * math.cos(e) * math.cos(a), dist * math.cos(e) * math.sin(a), dist * math.sin(e)])
    look = -cam / np.linalg.norm(cam)
    up = np.array([0, 0, 1.0])
    right = np.cross(look, up)                           # straight up/down: tiny but defined, exactly as theirs
    right /= np.linalg.norm(right)
    up = np.cross(right, look)
    up /= np.linalg.norm(up)
    c2w = np.concatenate([np.stack([right, up, -look], -1), cam[:, None]], -1)
    w2c = np.zeros((4, 4))
    w2c[:3, :3] = c2w[:3, :3].T
    w2c[:3, 3:] = -c2w[:3, :3].T @ c2w[:3, 3:]
    w2c[3, 3] = 1
    return w2c


def ortho(s=1.2, near=0.1, far=100):
    m = np.eye(4)
    m[0, 0] = m[1, 1] = 2 / s
    m[2, 2] = -2 / (far - near)
    m[2, 3] = -(far + near) / (far - near)
    return m


PROJ = ortho()


def project(v, elev, azim, res):
    """Pixel x, pixel y (row 0 = bottom, as custom_rasterizer), depth (smaller = nearer)."""
    vh = np.concatenate([v, np.ones((len(v), 1))], 1)
    clip = vh @ mv_matrix(elev, azim).T @ PROJ.T
    ndc = clip[:, :3] / clip[:, 3:4]
    px = (ndc[:, 0] * 0.5 + 0.5) * (res - 1) + 0.5
    py = (0.5 + 0.5 * ndc[:, 1]) * (res - 1) + 0.5
    return px, py, ndc[:, 2] * 0.49999 + 0.5


def rasterize(v, f, attrs, elev, azim, res, bg):
    """Tiny GPU rasterizer: dense barycentric samples per face, nearest depth wins per pixel.
    attrs: (N, C) per-vertex values. Returns (res, res, C) image (row 0 = bottom) and the depth buffer."""
    px, py, pz = (torch.tensor(a, device=dev, dtype=torch.float32) for a in project(v, elev, azim, res))
    ft = torch.tensor(f, device=dev)
    at = torch.tensor(attrs, device=dev, dtype=torch.float32)
    p2 = torch.stack([px, py], 1)[ft]                      # F,3,2
    area = 0.5 * torch.abs((p2[:, 1, 0] - p2[:, 0, 0]) * (p2[:, 2, 1] - p2[:, 0, 1]) - (p2[:, 2, 0] - p2[:, 0, 0]) * (p2[:, 1, 1] - p2[:, 0, 1]))
    k = torch.clamp(torch.ceil(torch.sqrt(area * 6.0)), 1, 24).long()
    depth = torch.full((res * res,), 9.0, device=dev)
    img = torch.tensor(bg, device=dev, dtype=torch.float32).repeat(res * res, 1)
    for kk in torch.unique(k).tolist():
        sel = torch.nonzero(k == kk).squeeze(1)
        g = [(i / kk, j / kk) for i in range(kk + 1) for j in range(kk + 1 - i)] if kk > 1 else [(1 / 3, 1 / 3)]
        b = torch.tensor(g, device=dev, dtype=torch.float32)  # S,2
        w = torch.cat([b, 1 - b.sum(1, keepdim=True)], 1)  # S,3
        for chunk in torch.split(sel, max(1, 4_000_000 // len(w))):
            tri = ft[chunk]                                # c,3
            sx = (w[None] * px[tri][:, None, :]).sum(-1)   # c,S
            sy = (w[None] * py[tri][:, None, :]).sum(-1)
            sz = (w[None] * pz[tri][:, None, :]).sum(-1)
            ix, iy = sx.long(), sy.long()
            ok = (ix >= 0) & (ix < res) & (iy >= 0) & (iy < res)
            pix = (iy * res + ix)[ok]
            zz = sz[ok]
            depth.scatter_reduce_(0, pix, zz, reduce="amin")
            win = zz <= depth[pix] + 1e-7
            val = (w[None, :, :, None] * at[tri][:, None, :, :]).sum(2)[ok][win]
            img[pix[win]] = val
    return img.reshape(res, res, -1).cpu().numpy(), depth.reshape(res, res).cpu().numpy()


Vh = frame_pos(V0)
Nh = vertex_normals(Vh, F)
normal_maps, position_maps = [], []
for e, a in zip(ELEVS, AZIMS):
    nimg, _ = rasterize(Vh, F, (Nh + 1) * 0.5, e, a, SIZE, [1, 1, 1])
    pimg, _ = rasterize(Vh, F, 0.5 - Vh / SCALE_FACTOR, e, a, SIZE, [1, 1, 1])
    normal_maps.append(Image.fromarray((np.clip(nimg, 0, 1) * 255).astype(np.uint8)))
    position_maps.append(Image.fromarray((np.clip(pimg, 0, 1) * 255).astype(np.uint8)))
    normal_maps[-1].save(os.path.join(VIEWS, f"normal_{e}_{a}.png"))
    position_maps[-1].save(os.path.join(VIEWS, f"position_{e}_{a}.png"))
import psutil
torch.cuda.empty_cache()
print("STAGE maps done: private %.2f GB" % (psutil.Process().memory_info().private / 2**30), flush=True)


# ---------- the reference, as Hunyuan prepares it ----------
def recenter(img, border=0.2):
    a = np.array(img)[:, :, 3]
    nz = np.argwhere(a > 0)
    (r0, c0), (r1, c1) = nz.min(0), nz.max(0)
    crop = img.crop((c0, r0, c1 + 1, r1 + 1))
    w, h = crop.size
    bw, bh = int(w * border), int(h * border)
    side = max(w + 2 * bw, h + 2 * bh)
    canvas = Image.new("RGBA", (side, side), (255, 255, 255, 0))
    canvas.paste(crop, ((side - w - 2 * bw) // 2 + bw, (side - h - 2 * bh) // 2 + bh))
    return canvas


ref = recenter(Image.open(os.path.join(out, "cutout.png")).convert("RGBA"))
bgw = Image.new("RGBA", ref.size, (255, 255, 255, 255))
bgw.alpha_composite(ref)
ref = bgw.convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
ref.save(os.path.join(VIEWS, "reference.png"))


# ---------- multiview paint, loaded straight onto the GPU ----------
def stream_safetensors(path, dtype=torch.float16):
    kinds = {"F16": torch.float16, "F32": torch.float32, "BF16": torch.bfloat16, "I64": torch.int64}
    sd = {}
    with open(path, "rb") as fh:
        n = struct.unpack("<Q", fh.read(8))[0]
        header = json.loads(fh.read(n))
        base = 8 + n
        for key, info in header.items():
            if key == "__metadata__":
                continue
            s0, s1 = info["data_offsets"]
            fh.seek(base + s0)
            t = torch.frombuffer(bytearray(fh.read(s1 - s0)), dtype=kinds[info["dtype"]]).reshape(info["shape"])
            sd[key] = t.to(dev, dtype if t.is_floating_point() else t.dtype)
            del t
    return sd


if "--bake-only" in argv:                                 # reuse views drawn earlier
    views = [Image.open(os.path.join(VIEWS, f"view_{e}_{a}.png")) for e, a in zip(ELEVS, AZIMS)]
elif "--paint21" in argv:
    # Hunyuan3D-2.1 Paint (PBR): consistent, UNLIT (albedo) views; DINOv2-giant reads the picture, learned tokens replace
    # the text encoder. Same camera / map conventions as 2.0, so the rasterizer above feeds it unchanged.
    import gc
    from accelerate import init_empty_weights
    from transformers import AutoImageProcessor, AutoModel
    from diffusers import AutoencoderKL, UNet2DConditionModel, UniPCMultistepScheduler
    H21 = os.path.expanduser("~/.claude/bettermodel/img3d/hy21/hy3dpaint")
    sys.path.insert(0, H21)
    from hunyuanpaintpbr.pipeline import HunyuanPaintPipeline as P21
    from hunyuanpaintpbr.unet.modules import UNet2p5DConditionModel as U21
    W21 = os.path.expanduser("~/.claude/bettermodel/img3d/weights/paint21")
    DINO = os.path.expanduser("~/.claude/bettermodel/img3d/weights/dinov2-giant")
    with torch.no_grad():
        dproc = AutoImageProcessor.from_pretrained(DINO)
        from transformers import AutoConfig                # streamed tensor by tensor: from_pretrained of the 4.5 GB fp32 file
        with init_empty_weights(include_buffers=False):    # segfaulted when commit memory was short
            dmodel = AutoModel.from_config(AutoConfig.from_pretrained(DINO))
        dbufs = {k: v.clone() for k, v in dmodel.named_buffers() if v.device.type != "meta"}
        dmodel = dmodel.half().to_empty(device=dev)
        for k, v in dbufs.items():
            mod, _, nm = k.rpartition(".")
            sub = dmodel.get_submodule(mod) if mod else dmodel
            sub._buffers[nm] = v.to(dev, sub._buffers[nm].dtype if v.is_floating_point() else v.dtype)
        down = dmodel.state_dict()
        dkinds = {"F16": torch.float16, "F32": torch.float32, "BF16": torch.bfloat16, "I64": torch.int64}
        with open(os.path.join(DINO, "model.safetensors"), "rb") as fh:
            n_ = struct.unpack("<Q", fh.read(8))[0]
            hdr = json.loads(fh.read(n_))
            for k, info in hdr.items():
                kk = k if k in down else k.removeprefix("dinov2.")
                if kk not in down:
                    continue
                a_, b_ = info["data_offsets"]
                fh.seek(8 + n_ + a_)
                down[kk].copy_(torch.frombuffer(bytearray(fh.read(b_ - a_)), dtype=dkinds[info["dtype"]]).reshape(info["shape"]).to(dev, down[kk].dtype))
        dmodel = dmodel.eval()
        px = dproc(images=ref, return_tensors="pt").pixel_values.to(dev, torch.float16)
        dino_hidden = dmodel(px)[0].reshape(1, -1, dmodel.config.hidden_size)
    del dmodel, down, dbufs
    gc.collect(); torch.cuda.empty_cache()
    print("STAGE dino", tuple(dino_hidden.shape), "private %.2f GB" % (psutil.Process().memory_info().private / 2**30), flush=True)
    vae = AutoencoderKL.from_pretrained(os.path.join(W21, "vae"), torch_dtype=torch.float16).to(dev).eval()
    vae.enable_slicing()                                   # one view at a time: the batched encode hit "bad allocation"
    ucfg = json.load(open(os.path.join(W21, "unet", "config.json")))
    with init_empty_weights(include_buffers=False):
        base = UNet2DConditionModel(**{k: v for k, v in ucfg.items() if not k.startswith("_")})
        unet = U21(base)
        unet.unet.conv_in = torch.nn.Conv2d(12, base.conv_in.out_channels, kernel_size=base.conv_in.kernel_size,
                                            stride=base.conv_in.stride, padding=base.conv_in.padding)
    bufs = {k: v.clone() for k, v in unet.named_buffers() if v.device.type != "meta"}
    unet = unet.half()
    quant = {}
    if "--int8" in argv:                                   # big linears as int8 + per-row scale: fits when commit is short
        class QLinear(torch.nn.Module):
            def __init__(self, lin):
                super().__init__()
                self.register_buffer("qw", torch.empty(lin.weight.shape, dtype=torch.int8, device="meta"))
                self.register_buffer("sc", torch.empty(lin.weight.shape[0], dtype=torch.float16, device="meta"))
                self.bias = lin.bias
                self.in_features, self.out_features = lin.in_features, lin.out_features

            @property
            def weight(self):
                return self.qw.to(torch.float16) * self.sc[:, None]

            def forward(self, x):
                return torch.nn.functional.linear(x, self.weight.to(x.dtype), None if self.bias is None else self.bias.to(x.dtype))
        for mn, mod in list(unet.named_modules()):
            for cn, ch in list(mod.named_children()):
                if type(ch) is torch.nn.Linear and ch.weight.numel() >= 1 << 19:
                    setattr(mod, cn, QLinear(ch))
                    quant[(mn + "." if mn else "") + cn + ".weight"] = getattr(mod, cn)
    print("STAGE unet build: gpu %.2f GB in use, %d linears int8, %.2f GB params left fp16" % (torch.cuda.memory_allocated() / 2**30, len(quant),
          sum(p.numel() for p in unet.parameters()) * 2 / 2**30), flush=True)
    unet = unet.to_empty(device=dev)
    for k, v in bufs.items():
        mod, _, nm = k.rpartition(".")
        sub = unet.get_submodule(mod) if mod else unet
        sub._buffers[nm] = v.to(dev, sub._buffers[nm].dtype if v.is_floating_point() else v.dtype)
    own = unet.state_dict()
    seen = set()
    kinds = {"F16": torch.float16, "F32": torch.float32, "BF16": torch.bfloat16, "I64": torch.int64}
    with open(os.path.join(W21, "unet", "diffusion_pytorch_model.safetensors"), "rb") as fh:   # one tensor at a time
        n_ = struct.unpack("<Q", fh.read(8))[0]
        hdr = json.loads(fh.read(n_))
        for k, info in hdr.items():
            if k == "__metadata__" or (k not in own and k not in quant):
                continue
            a_, b_ = info["data_offsets"]
            fh.seek(8 + n_ + a_)
            if k in quant:
                w = torch.frombuffer(bytearray(fh.read(b_ - a_)), dtype=kinds[info["dtype"]]).reshape(info["shape"]).to(dev, torch.float32)
                sc = w.abs().amax(1).clamp_min(1e-8) / 127
                quant[k].qw.copy_((w / sc[:, None]).round().clamp(-127, 127).to(torch.int8)); quant[k].sc.copy_(sc.half())
                seen.add(k); del w
                continue
            own[k].copy_(torch.frombuffer(bytearray(fh.read(b_ - a_)), dtype=kinds[info["dtype"]]).reshape(info["shape"]).to(dev, own[k].dtype))
            seen.add(k)
    miss = [k for k in own if k not in seen and k not in bufs and not k.endswith((".qw", ".sc"))]
    if miss:
        raise RuntimeError(f"paint21 unet: not in the checkpoint: {miss[:5]} ({len(miss)})")
    unet = unet.eval()
    gc.collect(); torch.cuda.empty_cache()
    import psutil
    print("STAGE unet loaded: process private %.2f GB, gpu %.2f GB" % (psutil.Process().memory_info().private / 2**30, torch.cuda.memory_allocated() / 2**30), flush=True)
    sched = UniPCMultistepScheduler.from_config(json.load(open(os.path.join(W21, "scheduler", "scheduler_config.json"))), timestep_spacing="trailing")
    pipe = P21(vae=vae, text_encoder=None, tokenizer=None, unet=unet, scheduler=sched, feature_extractor=None)
    pipe.set_progress_bar_config(disable=True)
    torch.manual_seed(int(opt("--seed", "0")))
    with torch.no_grad():
        out_imgs = pipe([ref], prompt="high quality", num_inference_steps=int(opt("--steps", "15")), guidance_scale=float(opt("--guidance", "3.0")),
                        width=SIZE, height=SIZE, num_in_batch=len(ELEVS), images_normal=[normal_maps], images_position=[position_maps],
                        dino_hidden_states=dino_hidden, generator=torch.Generator(device=dev).manual_seed(int(opt("--seed", "0"))),
                        output_type="latent").images
        lat21 = out_imgs.detach().clone()
    pipe.unet = None
    del unet
    gc.collect(); torch.cuda.empty_cache()
    out_imgs = []
    with torch.no_grad():                                  # decode one view at a time (all 12 at once ran out)
        for i in range(lat21.shape[0]):
            img = vae.decode(lat21[i:i + 1] / vae.config.scaling_factor, return_dict=False)[0]
            img = (img / 2 + 0.5).clamp(0, 1)[0].permute(1, 2, 0).float().cpu().numpy()
            out_imgs.append(Image.fromarray((img * 255).round().astype(np.uint8)))
            torch.cuda.empty_cache()
    views = list(out_imgs[:len(ELEVS)])                    # albedo; out_imgs[len:] is metallic-roughness
    for i, (e, a) in enumerate(zip(ELEVS, AZIMS)):
        views[i].save(os.path.join(VIEWS, f"view_{e}_{a}.png"))
        out_imgs[len(ELEVS) + i].save(os.path.join(VIEWS, f"mr_{e}_{a}.png"))
    for u in [os.path.join(VIEWS, f"up_{e}_{a}.png") for e, a in zip(ELEVS, AZIMS)]:
        if os.path.exists(u):
            os.remove(u)                                   # stale x4 copies of older views
    del pipe, vae
    gc.collect(); torch.cuda.empty_cache()
    print("STAGE views done (paint 2.1)", flush=True)
else:
    PAINT = os.path.expanduser(opt("--paint", "~/.cache/hy3dgen/tencent/Hunyuan3D-2/hunyuan3d-paint-v2-0"))
    from diffusers import AutoencoderKL, EulerAncestralDiscreteScheduler, UNet2DConditionModel
    from hy3dgen.texgen.hunyuanpaint.unet.modules import UNet2p5DConditionModel
    from hy3dgen.texgen.hunyuanpaint.pipeline import HunyuanPaintPipeline

    vae = AutoencoderKL.from_pretrained(os.path.join(PAINT, "vae"), torch_dtype=torch.float16).to(dev).eval()
    vae.enable_slicing()


    def to_tensor(imgs):
        return torch.stack([torch.from_numpy(np.asarray(i.convert("RGB"), np.float32) / 255).permute(2, 0, 1) for i in imgs])[None].half().to(dev)


    @torch.no_grad()
    def encode_one_by_one(images):                           # same maths as the pipeline's encode_images, one image at a time
        B, N = images.shape[:2]
        lat = []
        for i in range(N):
            x = (images[:, i] - 0.5) * 2.0
            lat.append(vae.encode(x.half()).latent_dist.sample() * vae.config.scaling_factor)
            torch.cuda.empty_cache()
        return torch.stack(lat, 1)


    torch.manual_seed(0)
    cached = [encode_one_by_one(to_tensor([ref])), encode_one_by_one(to_tensor(normal_maps)), encode_one_by_one(to_tensor(position_maps))]
    vae_cpu_needed = True
    print("STAGE encoded", flush=True)

    cfg = json.load(open(os.path.join(PAINT, "unet", "config.json")))
    with torch.device("meta"):
        unet = UNet2p5DConditionModel(UNet2DConditionModel(**cfg))
    unet.load_state_dict(stream_safetensors(os.path.join(PAINT, "unet", "diffusion_pytorch_model.safetensors")), assign=True)
    left = [k for k, v in list(unet.named_parameters()) + list(unet.named_buffers()) if v.is_meta]
    if left:
        raise RuntimeError(f"paint unet: not in the checkpoint: {left[:5]}")
    unet = unet.eval()
    unet.config = unet.unet.config                           # the pipeline reads unet.config like a diffusers model
    sched_cfg = json.load(open(os.path.join(PAINT, "scheduler", "scheduler_config.json")))
    from diffusers import DDIMScheduler
    pipe = HunyuanPaintPipeline(vae=vae, text_encoder=None, tokenizer=None, unet=unet, scheduler=DDIMScheduler.from_config(sched_cfg), feature_extractor=None)
    pipe.scheduler = EulerAncestralDiscreteScheduler.from_config(pipe.scheduler.config, timestep_spacing="trailing")
    pipe.set_progress_bar_config(disable=True)
    order = iter(cached)
    pipe.encode_images = lambda images: next(order)         # the pipeline encodes ref, normals, positions in this order

    camera_info = [(((a // 30) + 9) % 12) // {-20: 1, 0: 1, 20: 1, -90: 3, 90: 3}[e] + {-20: 0, 0: 12, 20: 24, -90: 36, 90: 40}[e]
                   for a, e in zip(AZIMS, ELEVS)]
    dummy = Image.new("RGB", (SIZE, SIZE), (255, 255, 255))
    with torch.no_grad():
        lat = pipe([ref], num_inference_steps=int(opt("--steps", "30")), width=SIZE, height=SIZE,
                   guidance_scale=float(opt("--guidance", "2.0")), output_type="latent",
                   generator=torch.Generator(device=dev).manual_seed(int(opt("--seed", "0"))), num_in_batch=len(ELEVS),
                   camera_info_gen=[camera_info], camera_info_ref=[[0]],
                   normal_imgs=[[dummy] * len(ELEVS)], position_imgs=[position_maps]).images
        lat = lat.detach().clone()
    del pipe.unet, unet
    pipe.unet = None
    torch.cuda.empty_cache()
    views = []
    with torch.no_grad():
        for i in range(lat.shape[0]):
            img = vae.decode(lat[i:i + 1] / vae.config.scaling_factor, return_dict=False)[0]
            img = (img / 2 + 0.5).clamp(0, 1)[0].permute(1, 2, 0).float().cpu().numpy()
            views.append(Image.fromarray((img * 255).astype(np.uint8)))
            torch.cuda.empty_cache()
    for i, (e, a) in enumerate(zip(ELEVS, AZIMS)):
        views[i].save(os.path.join(VIEWS, f"view_{e}_{a}.png"))
    del pipe, vae
    torch.cuda.empty_cache()
    print("STAGE views done", flush=True)



# ---------- bake onto a denser mesh, per vertex ----------
Vs, Fs = V0.copy(), F.copy()
for _ in range(int(opt("--subdiv", "1"))):
    Vs, Fs = trimesh.remesh.subdivide(Vs, Fs)
Vsh = frame_pos(Vs)
Nsh = vertex_normals(Vsh, Fs)
if (Nsh * (Vsh - Vsh.mean(0))).sum(1).mean() < 0:     # the frame change mirrors the mesh, so these point inward: flip for baking
    Nsh = -Nsh
NSM = int(opt("--normal-smooth", "20"))
if NSM:                                                    # views are chosen by SMOOTHED normals: hair and cloth made of many
    import scipy.sparse as sps                             # small sheets otherwise pick a different view every few vertices
    E_ = trimesh.Trimesh(Vs, Fs, process=False).edges_unique   # and come out as a patchwork of mismatched drawings
    A_ = sps.coo_matrix((np.ones(len(E_) * 2), (np.r_[E_[:, 0], E_[:, 1]], np.r_[E_[:, 1], E_[:, 0]])), shape=(len(Vs),) * 2).tocsr()
    A_ = sps.diags(1 / np.maximum(np.asarray(A_.sum(1)).ravel(), 1)) @ A_
    Nsel = Nsh.copy()
    for _ in range(NSM):
        Nsel = 0.5 * Nsel + 0.5 * (A_ @ Nsel)
    Nsel /= np.linalg.norm(Nsel, axis=1, keepdims=True) + 1e-9
else:
    Nsel = Nsh
VPOW = float(opt("--view-power", "8"))                    # sharper than cos^4: one view wins instead of a mush of two
acc = np.zeros((len(Vs), 3))
wsum = np.zeros(len(Vs))
import cv2


def match_colours(view_rgb, ref_rgb):
    """Reinhard transfer in Lab: the drawn views keep their shapes but take the picture's colour spread
    (the model drifts toward red-orange on the back)."""
    v8 = (np.clip(view_rgb, 0, 1) * 255).astype(np.uint8)
    lab_v = cv2.cvtColor(v8, cv2.COLOR_RGB2LAB).astype(np.float32)
    lab_r = cv2.cvtColor(ref_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    mv = (np.abs(v8.astype(int) - v8[2, 2].astype(int)).sum(2) > 20)        # figure, not the grey backdrop
    mr = ref_rgb.astype(int).sum(2) < 740
    for c in range(3):
        a_, b_ = lab_v[..., c][mv], lab_r[..., c][mr]
        lab_v[..., c] = np.where(mv, (lab_v[..., c] - a_.mean()) / (a_.std() + 1e-5) * b_.std() + b_.mean(), lab_v[..., c])
    return cv2.cvtColor(np.clip(lab_v, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB).astype(np.float64) / 255


REF_RGB = np.asarray(Image.open(os.path.join(VIEWS, "reference.png")).convert("RGB"))
UPV = 1
if "--no-upscale" not in argv:                             # 512 px drawn views baked by nearest pixel gave stair-stepped,
    UPV = 4                                                # blurry backs: Real-ESRGAN anime x4 first, then bilinear sampling
    ups = [os.path.join(VIEWS, f"up_{e}_{a}.png") for e, a in zip(ELEVS, AZIMS)]
    if not all(os.path.exists(u) for u in ups):
        import spandrel
        net = spandrel.ModelLoader().load_from_file(os.path.expanduser("~/.claude/bettermodel/img3d/upscale/RealESRGAN_x4plus_anime_6B.pth")).model.to(dev).eval().half()
        for v_, u in zip(views, ups):
            x = torch.from_numpy(np.asarray(v_.convert("RGB"), np.float32) / 255).permute(2, 0, 1)[None].to(dev).half()
            with torch.no_grad():
                y = net(x)[0].float().clamp(0, 1).permute(1, 2, 0).cpu().numpy()
            Image.fromarray((y * 255).round().astype(np.uint8)).save(u)
        del net
        torch.cuda.empty_cache()
    views_hi = [Image.open(u) for u in ups]
    print("STAGE views upscaled", flush=True)


def bilinear(img, x, y):
    h_, w_ = img.shape[:2]
    x = np.clip(x, 0, w_ - 1.001)
    y = np.clip(y, 0, h_ - 1.001)
    x0, y0 = x.astype(int), y.astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy) + img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)
PAINT_FRONT = "--no-front-painting" not in argv          # the front: the full-resolution picture itself, not the 512 px redraw
for i, (e, a, wv) in enumerate(zip(ELEVS, AZIMS, WEIGHTS)):
    view = np.asarray(views[i].convert("RGB"), np.float64) / 255
    _, zbuf = rasterize(Vh, F, np.zeros((len(Vh), 1)), e, a, SIZE, [0])
    px, py, pz = project(Vsh, e, a, SIZE)
    ix, iy = np.clip(px.astype(int), 0, SIZE - 1), np.clip(py.astype(int), 0, SIZE - 1)
    vis = pz <= zbuf[iy, ix] + 0.002                      # the vertex is the nearest surface there
    vdir = mv_matrix(e, a)[2, :3]                          # camera's backward axis = toward the camera
    cos = np.clip(Nsh @ vdir, 0, 1)
    cos_sel = np.clip(Nsel @ vdir, 0, 1)
    cos[cos < 0.26] = 0                                    # past 75 degrees a view smears (Hunyuan drops these too); neighbours fill
    w = wv * cos_sel ** VPOW * (cos > 0.26) * vis
    if PAINT_FRONT and e == 0 and a == 0:
        FRONT_COS = float(opt("--front-cos", "0.5"))
        ramp = np.clip((np.minimum(cos, cos_sel) - FRONT_COS) / 0.2, 0, 1)   # the TRUE normal must face the picture too: else face sides get it stretched
        w_draw = wv * cos_sel ** VPOW * (cos > 0.26) * vis * (1 - ramp)              # between the painting and the side views: Hunyuan's own
        if w_draw.any():                                       # front drawing, not the painting stretched sideways
            vhi0 = np.asarray(views_hi[i].convert("RGB"), np.float64) / 255 if UPV > 1 else view
            acc += w_draw[:, None] * bilinear(match_colours(vhi0, REF_RGB), px * UPV - 0.5 * (UPV - 1), py * UPV - 0.5 * (UPV - 1))
            wsum += w_draw
        w = wv * ramp * vis * 4                                # the painting only where the surface really faces it
        tex = cv2.imread(os.path.join(out, "texture.png"))[:, :, ::-1].astype(np.float32) / 255
        cut_a = np.asarray(Image.open(os.path.join(out, "cutout.png")))[:, :, 3] > 128
        cy, cx = np.where(cut_a)
        sil = zbuf < 8                                     # the mesh's front silhouette in this view (row 0 = top of the figure here)
        vy, vx = np.where(sil)
        sx_ = (cx.max() - cx.min()) / max(vx.max() - vx.min(), 1)
        sy_ = (cy.max() - cy.min()) / max(vy.max() - vy.min(), 1)
        mx = (cx.min() + (px - vx.min()) * sx_).astype(np.float32)
        my = (cy.min() + (py - vy.min()) * sy_).astype(np.float32)
        if "--no-align" not in argv:
            # The bounding-box fit leaves the painting a few pixels off the shape (hair on cheeks, lines on the neck).
            # Hunyuan drew view_0_0 ON this geometry, so dense optical flow from that drawing to the painting
            # (seen through the box fit) moves every painted feature onto its own surface.
            UP = 2
            G = SIZE * UP
            gy_, gx_ = np.mgrid[0:G, 0:G].astype(np.float32) / UP
            M0x = (cx.min() + (gx_ - vx.min()) * sx_).astype(np.float32)
            M0y = (cy.min() + (gy_ - vy.min()) * sy_).astype(np.float32)
            tex8 = (tex * 255).astype(np.uint8)
            P0 = cv2.remap(tex8, M0x, M0y, cv2.INTER_AREA if sx_ > 2 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            drawn = cv2.resize((view * 255).astype(np.uint8), (G, G), interpolation=cv2.INTER_CUBIC)
            silG = cv2.resize(sil.astype(np.uint8), (G, G), interpolation=cv2.INTER_NEAREST) > 0
            prep = lambda im: cv2.GaussianBlur(cv2.createCLAHE(2.0, (8, 8)).apply(cv2.cvtColor(np.where(silG[..., None], im, 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)), (0, 0), 1.2)
            dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
            dis.setVariationalRefinementAlpha(30)
            dis.setVariationalRefinementIterations(15)
            fl = dis.calc(prep(drawn), prep(P0), None)
            fl[~silG] = 0
            fl = cv2.GaussianBlur(fl, (0, 0), float(opt("--flow-blur", "14")))   # only the broad shift: a sharp flow
                                                                              # bends every painted line into wiggles
            fl = np.clip(fl, -0.04 * G, 0.04 * G)             # a few percent at most: alignment, not re-drawing
            Mx = cv2.remap(M0x, gx_ * UP + fl[..., 0], gy_ * UP + fl[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            My = cv2.remap(M0y, gx_ * UP + fl[..., 0], gy_ * UP + fl[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            qx, qy = np.clip(px * UP, 0, G - 1.001), np.clip(py * UP, 0, G - 1.001)
            x0q, y0q = qx.astype(int), qy.astype(int)
            ax, ay = qx - x0q, qy - y0q
            samp = lambda M: (M[y0q, x0q] * (1 - ax) * (1 - ay) + M[y0q, x0q + 1] * ax * (1 - ay) + M[y0q + 1, x0q] * (1 - ax) * ay + M[y0q + 1, x0q + 1] * ax * ay)
            mx, my = samp(Mx).astype(np.float32), samp(My).astype(np.float32)
            Image.fromarray(np.concatenate([drawn, cv2.remap(tex8, Mx, My, cv2.INTER_LINEAR)], 1)).save(os.path.join(VIEWS, "align_check.png"))
            print("STAGE aligned, mean shift px", float(np.abs(fl[silG]).mean()), flush=True)
        x0_ = np.clip(np.floor(mx).astype(int), 0, tex.shape[1] - 2)   # bilinear by hand (remap caps at 32767 points)
        y0_ = np.clip(np.floor(my).astype(int), 0, tex.shape[0] - 2)
        fx, fy = np.clip(mx - x0_, 0, 1)[:, None], np.clip(my - y0_, 0, 1)[:, None]
        col_f = (tex[y0_, x0_] * (1 - fx) * (1 - fy) + tex[y0_, x0_ + 1] * fx * (1 - fy)
                 + tex[y0_ + 1, x0_] * (1 - fx) * fy + tex[y0_ + 1, x0_ + 1] * fx * fy)
        acc += w[:, None] * col_f                          # the painting wins wherever it faces the front
        wsum += w
        continue
    vhi = np.asarray(views_hi[i].convert("RGB"), np.float64) / 255 if UPV > 1 else view
    if "--no-colour-match" not in argv:
        vhi = match_colours(vhi, REF_RGB)
    acc += w[:, None] * bilinear(vhi, px * UPV - 0.5 * (UPV - 1), py * UPV - 0.5 * (UPV - 1))   # view pixels share the maps' row order
    wsum += w
col = np.where(wsum[:, None] > 1e-6, acc / np.maximum(wsum, 1e-6)[:, None], np.nan)
edges = trimesh.Trimesh(Vs, Fs, process=False).edges_unique
for _ in range(60):                                        # fill vertices no view saw from their neighbours
    miss = np.isnan(col[:, 0])
    if not miss.any():
        break
    s = np.zeros_like(acc)
    c = np.zeros(len(Vs))
    for u, v in ((0, 1), (1, 0)):
        a_, b_ = edges[:, u], edges[:, v]
        ok = ~np.isnan(col[b_, 0]) & miss[a_]
        np.add.at(s, a_[ok], col[b_[ok]])
        np.add.at(c, a_[ok], 1)
    fill = miss & (c > 0)
    col[fill] = s[fill] / c[fill][:, None]
col = np.nan_to_num(col, nan=0.8)
painted = trimesh.Trimesh(Vs, Fs, vertex_colors=np.concatenate([(col * 255).clip(0, 255), np.full((len(Vs), 1), 255)], 1).astype(np.uint8), process=False)
painted.export(os.path.join(out, "painted.glb"))
print("IMG3D_TEXTURE_DONE", out, len(Vs), "verts", flush=True)
