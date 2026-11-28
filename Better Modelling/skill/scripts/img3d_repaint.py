"""Repaint a clean 3D character (a VRoid scene exported by vroid_export_npz.py) in the style of a reference picture:
Hunyuan3D-Paint draws front, sides and back on THIS geometry, then the views are baked into the model's own textures
(objects with unique UVs, at full texture resolution) and into vertex colours (hair cards, braid, bows).

    ~/.claude/bettermodel/img3d/.venv/Scripts/python.exe img3d_repaint.py mesh.npz REF_RGBA.png OUT_DIR
        [--uv "Body_00_SKIN,Tops_01,Bottoms_01,Shoes_01"] [--seed 1] [--steps 30] [--views 4]

Writes OUT_DIR/views/*, OUT_DIR/tex_<material index>.png, OUT_DIR/vcol.npy and OUT_DIR/repaint.json for img3d_apply.py.
Clean geometry (real hair strands, a proper face and hands) is why this beats image-to-3D shapes.
"""
import json
import math
import os
import struct
import sys

HERE = os.path.expanduser("~/.claude/bettermodel/img3d/Hunyuan3D-2")
sys.path.insert(0, HERE)

import cv2
import numpy as np
import torch
from PIL import Image

argv = sys.argv[1:]
npz_path, ref_path, out = argv[0], argv[1], argv[2]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
dev = torch.device("cuda")
VIEWS = os.path.join(out, "views")
os.makedirs(VIEWS, exist_ok=True)
NV = int(opt("--views", "4"))
ELEVS, AZIMS, WEIGHTS = [0, 0, 0, 0, 90, -90][:NV], [0, 90, 180, 270, 0, 180][:NV], [1, 0.1, 0.5, 0.1, 0.05, 0.05][:NV]
SIZE = 512
SEED = int(opt("--seed", "1"))

d = np.load(npz_path)
V0, F = d["V"].astype(np.float64), d["F"].astype(np.int64)
UVc, TM = d["UV"], d["tri_mat"]
mat_names, mat_size, mat_obj, obj_names = [str(x) for x in d["mat_names"]], d["mat_size"], d["mat_obj"], [str(x) for x in d["obj_names"]]


def to_frame(v):
    v = v.copy()
    v[:, [0, 1]] = -v[:, [0, 1]]
    v[:, [1, 2]] = v[:, [2, 1]]
    return v


Vf = to_frame(V0)
centre = (Vf.max(0) + Vf.min(0)) / 2
scale = np.linalg.norm(Vf - centre, axis=1).max() * 2.0
SF = 1.15
Vh = (Vf - centre) * (SF / scale)


def vertex_normals(v, f):
    fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-12
    vn = np.zeros_like(v)
    for k in range(3):
        np.add.at(vn, f[:, k], fn)
    return vn / (np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12)


Nh = vertex_normals(Vh, F)                                 # as the model saw them in training (the frame change mirrors)
Nout = -Nh if (Nh * (Vh - Vh.mean(0))).sum(1).mean() < 0 else Nh   # outward, for baking


def mv_matrix(elev, azim, dist=1.45):
    elev, azim = -elev, azim + 90
    e, a = math.radians(elev), math.radians(azim)
    cam = np.array([dist * math.cos(e) * math.cos(a), dist * math.cos(e) * math.sin(a), dist * math.sin(e)])
    look = -cam / np.linalg.norm(cam)
    right = np.cross(look, np.array([0, 0, 1.0]))
    right /= np.linalg.norm(right)
    up = np.cross(right, look)
    up /= np.linalg.norm(up)
    c2w = np.concatenate([np.stack([right, up, -look], -1), cam[:, None]], -1)
    w2c = np.eye(4)
    w2c[:3, :3] = c2w[:3, :3].T
    w2c[:3, 3:] = -c2w[:3, :3].T @ c2w[:3, 3:]
    return w2c


PROJ = np.eye(4)
PROJ[0, 0] = PROJ[1, 1] = 2 / 1.2
PROJ[2, 2] = -2 / 99.9
PROJ[2, 3] = -100.1 / 99.9


def project(v, elev, azim, res):
    vh = np.concatenate([v, np.ones((len(v), 1))], 1)
    clip = vh @ mv_matrix(elev, azim).T @ PROJ.T
    ndc = clip[:, :3] / clip[:, 3:4]
    return (ndc[:, 0] * 0.5 + 0.5) * (res - 1) + 0.5, (0.5 + 0.5 * ndc[:, 1]) * (res - 1) + 0.5, ndc[:, 2] * 0.49999 + 0.5


def splat(cx, cy, cz, attrs, W, H, bg):
    """Rasterise triangles given per-corner pixel x, y, depth (M,3) and per-corner attributes (M,3,C)."""
    cx, cy, cz = (torch.tensor(a, device=dev, dtype=torch.float32) for a in (cx, cy, cz))
    at = torch.tensor(attrs, device=dev, dtype=torch.float32)
    area = 0.5 * torch.abs((cx[:, 1] - cx[:, 0]) * (cy[:, 2] - cy[:, 0]) - (cx[:, 2] - cx[:, 0]) * (cy[:, 1] - cy[:, 0]))
    k = torch.clamp(torch.ceil(torch.sqrt(area * 6.0)), 1, 48).long()
    depth = torch.full((W * H,), 9.0, device=dev)
    img = torch.tensor(bg, device=dev, dtype=torch.float32).repeat(W * H, 1)
    for kk in torch.unique(k).tolist():
        sel = torch.nonzero(k == kk).squeeze(1)
        g = [(i / kk, j / kk) for i in range(kk + 1) for j in range(kk + 1 - i)] if kk > 1 else [(1 / 3, 1 / 3)]
        b = torch.tensor(g, device=dev, dtype=torch.float32)
        w = torch.cat([b, 1 - b.sum(1, keepdim=True)], 1)
        for ch in torch.split(sel, max(1, 3_000_000 // len(w))):
            sx = (w[None] * cx[ch][:, None, :]).sum(-1)
            sy = (w[None] * cy[ch][:, None, :]).sum(-1)
            sz = (w[None] * cz[ch][:, None, :]).sum(-1)
            ix, iy = sx.long(), sy.long()
            ok = (ix >= 0) & (ix < W) & (iy >= 0) & (iy < H)
            pix = (iy * W + ix)[ok]
            zz = sz[ok]
            depth.scatter_reduce_(0, pix, zz, reduce="amin")
            win = zz <= depth[pix] + 1e-7
            val = (w[None, :, :, None] * at[ch][:, None, :, :]).sum(2)[ok][win]
            img[pix[win]] = val
    return img.reshape(H, W, -1).cpu().numpy(), depth.reshape(H, W).cpu().numpy()


def render_view(attr_v, e, a, bg):
    px, py, pz = project(Vh, e, a, SIZE)
    return splat(px[F], py[F], pz[F], attr_v[F], SIZE, SIZE, bg)


normal_maps, position_maps, zbufs = [], [], []
for e, a in zip(ELEVS, AZIMS):
    nimg, zb = render_view((Nh + 1) * 0.5, e, a, [1, 1, 1])
    pimg, _ = render_view(0.5 - Vh / SF, e, a, [1, 1, 1])
    normal_maps.append(Image.fromarray((np.clip(nimg, 0, 1) * 255).astype(np.uint8)))
    position_maps.append(Image.fromarray((np.clip(pimg, 0, 1) * 255).astype(np.uint8)))
    zbufs.append(zb)
    normal_maps[-1].save(os.path.join(VIEWS, f"normal_{e}_{a}.png"))
print("STAGE maps done", flush=True)


def recenter(img, border=0.2):
    al = np.array(img)[:, :, 3]
    nz = np.argwhere(al > 0)
    (r0, c0), (r1, c1) = nz.min(0), nz.max(0)
    crop = img.crop((c0, r0, c1 + 1, r1 + 1))
    w, h = crop.size
    bw, bh = int(w * border), int(h * border)
    side = max(w + 2 * bw, h + 2 * bh)
    canvas = Image.new("RGBA", (side, side), (255, 255, 255, 0))
    canvas.paste(crop, ((side - w - 2 * bw) // 2 + bw, (side - h - 2 * bh) // 2 + bh))
    return canvas


ref = recenter(Image.open(ref_path).convert("RGBA"))
white = Image.new("RGBA", ref.size, (255, 255, 255, 255))
white.alpha_composite(ref)
ref = white.convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
ref.save(os.path.join(VIEWS, "reference.png"))

if "--bake-only" in argv:
    views = [Image.open(os.path.join(VIEWS, f"view_{e}_{a}.png")) for e, a in zip(ELEVS, AZIMS)]
else:
    def stream(path):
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
                sd[key] = t.to(dev, torch.float16 if t.is_floating_point() else t.dtype)
                del t
        return sd

    PAINT = os.path.expanduser(opt("--paint", "~/.cache/hy3dgen/tencent/Hunyuan3D-2/hunyuan3d-paint-v2-0"))
    from diffusers import AutoencoderKL, DDIMScheduler, EulerAncestralDiscreteScheduler, UNet2DConditionModel
    from hy3dgen.texgen.hunyuanpaint.pipeline import HunyuanPaintPipeline
    from hy3dgen.texgen.hunyuanpaint.unet.modules import UNet2p5DConditionModel

    vae = AutoencoderKL.from_pretrained(os.path.join(PAINT, "vae"), torch_dtype=torch.float16).to(dev).eval()

    def to_tensor(imgs):
        return torch.stack([torch.from_numpy(np.asarray(i.convert("RGB"), np.float32) / 255).permute(2, 0, 1) for i in imgs])[None].half().to(dev)

    @torch.no_grad()
    def encode(images):
        lat = []
        for i in range(images.shape[1]):
            lat.append(vae.encode(((images[:, i] - 0.5) * 2.0).half()).latent_dist.sample() * vae.config.scaling_factor)
            torch.cuda.empty_cache()
        return torch.stack(lat, 1)

    torch.manual_seed(SEED)
    cached = [encode(to_tensor([ref])), encode(to_tensor(normal_maps)), encode(to_tensor(position_maps))]
    cfg = json.load(open(os.path.join(PAINT, "unet", "config.json")))
    with torch.device("meta"):
        unet = UNet2p5DConditionModel(UNet2DConditionModel(**cfg))
    unet.load_state_dict(stream(os.path.join(PAINT, "unet", "diffusion_pytorch_model.safetensors")), assign=True)
    unet = unet.eval()
    unet.config = unet.unet.config
    pipe = HunyuanPaintPipeline(vae=vae, text_encoder=None, tokenizer=None, unet=unet,
                                scheduler=DDIMScheduler.from_config(json.load(open(os.path.join(PAINT, "scheduler", "scheduler_config.json")))),
                                feature_extractor=None)
    pipe.scheduler = EulerAncestralDiscreteScheduler.from_config(pipe.scheduler.config, timestep_spacing="trailing")
    pipe.set_progress_bar_config(disable=True)
    order = iter(cached)
    pipe.encode_images = lambda images: next(order)
    cam = [(((a // 30) + 9) % 12) // {0: 1, -90: 3, 90: 3}[e] + {0: 12, -90: 36, 90: 40}[e] for a, e in zip(AZIMS, ELEVS)]
    dummy = Image.new("RGB", (SIZE, SIZE), (255, 255, 255))
    with torch.no_grad():
        lat = pipe([ref], num_inference_steps=int(opt("--steps", "30")), width=SIZE, height=SIZE,
                   guidance_scale=float(opt("--guidance", "2.0")), output_type="latent",
                   generator=torch.Generator(device=dev).manual_seed(SEED), num_in_batch=len(ELEVS),
                   camera_info_gen=[cam], camera_info_ref=[[0]], normal_imgs=[[dummy] * len(ELEVS)],
                   position_imgs=[position_maps]).images.detach().clone()
    del pipe.unet, unet
    pipe.unet = None
    torch.cuda.empty_cache()
    views = []
    with torch.no_grad():
        for i in range(lat.shape[0]):
            im = vae.decode(lat[i:i + 1] / vae.config.scaling_factor, return_dict=False)[0]
            im = (im / 2 + 0.5).clamp(0, 1)[0].permute(1, 2, 0).float().cpu().numpy()
            views.append(Image.fromarray((im * 255).astype(np.uint8)))
            torch.cuda.empty_cache()
    for i, (e, a) in enumerate(zip(ELEVS, AZIMS)):
        views[i].save(os.path.join(VIEWS, f"view_{e}_{a}.png"))
    del vae
    torch.cuda.empty_cache()
print("STAGE views done", flush=True)


def match_colours(view_rgb, ref_rgb):
    v8 = (np.clip(view_rgb, 0, 1) * 255).astype(np.uint8)
    lv = cv2.cvtColor(v8, cv2.COLOR_RGB2LAB).astype(np.float32)
    lr = cv2.cvtColor(ref_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    mv = np.abs(v8.astype(int) - v8[2, 2].astype(int)).sum(2) > 20
    mr = ref_rgb.astype(int).sum(2) < 740
    for c in range(3):
        a_, b_ = lv[..., c][mv], lr[..., c][mr]
        lv[..., c] = np.where(mv, (lv[..., c] - a_.mean()) / (a_.std() + 1e-5) * b_.std() + b_.mean(), lv[..., c])
    return cv2.cvtColor(np.clip(lv, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB).astype(np.float64) / 255


REF = np.asarray(ref)
VIEW_RGB = [match_colours(np.asarray(v.convert("RGB"), np.float64) / 255, REF) for v in views]


def sample(img, x, y):
    x0 = np.clip(np.floor(x).astype(int), 0, img.shape[1] - 2)
    y0 = np.clip(np.floor(y).astype(int), 0, img.shape[0] - 2)
    fx, fy = np.clip(x - x0, 0, 1)[:, None], np.clip(y - y0, 0, 1)[:, None]
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy) + img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)


def bake_points(P, N):
    """Colour for surface points P (frame) with outward normals N, from all views, depth-tested, cos^4, <75 degrees."""
    acc = np.zeros((len(P), 3))
    wsum = np.zeros(len(P))
    for i, (e, a, wv) in enumerate(zip(ELEVS, AZIMS, WEIGHTS)):
        px, py, pz = project(P, e, a, SIZE)
        ix, iy = np.clip(px.astype(int), 0, SIZE - 1), np.clip(py.astype(int), 0, SIZE - 1)
        vis = pz <= zbufs[i][iy, ix] + 0.003
        cos = np.clip(N @ mv_matrix(e, a)[2, :3], 0, 1)
        cos[cos < 0.26] = 0
        w = wv * cos ** 4 * vis
        acc += w[:, None] * sample(VIEW_RGB[i], px - 0.5, py - 0.5)
        wsum += w
    return acc, wsum


# vertex colours for everything (used by objects without their own unique texture)
acc, ws = bake_points(Vh, Nout)
vcol = np.where(ws[:, None] > 1e-6, acc / np.maximum(ws, 1e-6)[:, None], np.nan)
E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
for _ in range(80):
    miss = np.isnan(vcol[:, 0])
    if not miss.any():
        break
    s = np.zeros((len(vcol), 3))
    c = np.zeros(len(vcol))
    for u, v in ((0, 1), (1, 0)):
        ok = ~np.isnan(vcol[E[:, v], 0]) & miss[E[:, u]]
        np.add.at(s, E[ok, u], vcol[E[ok, v]])
        np.add.at(c, E[ok, u], 1)
    f_ = miss & (c > 0)
    vcol[f_] = s[f_] / c[f_][:, None]
vcol = np.nan_to_num(vcol, nan=0.8)
np.save(os.path.join(out, "vcol.npy"), vcol.astype(np.float32))
print("STAGE vertex colours done", flush=True)

# textures for materials with unique UVs, at their own resolution
keys = [k.strip().lower() for k in opt("--uv", "Body_00_SKIN,Tops_01,Bottoms_01,Shoes_01").split(",") if k.strip()]
done = {}
for mi, name in enumerate(mat_names):
    if not any(k in name.lower() for k in keys):
        continue
    tri = np.nonzero(TM == mi)[0]
    if not len(tri):
        continue
    W, H = (int(x) for x in mat_size[mi])
    if W == 0:
        W, H = 2048, 2048
    W, H = min(W, 2048), min(H, 2048)
    uv = UVc[tri]
    cx, cy = uv[..., 0] * W, (1 - uv[..., 1]) * H
    att = np.concatenate([Vh[F[tri]], Nout[F[tri]]], -1)
    img, depth = splat(cx, cy, np.zeros_like(cx), att, W, H, [0] * 6)
    mask = depth < 8
    P, N = img[..., :3][mask], img[..., 3:][mask]
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
    a_, w_ = bake_points(P, N)
    col = np.zeros((H, W, 3))
    have = np.zeros((H, W), bool)
    good = w_ > 1e-6
    tmp = np.zeros((len(P), 3))
    tmp[good] = a_[good] / w_[good][:, None]
    col[mask] = tmp
    have[mask] = good
    c8 = (np.clip(col, 0, 1) * 255).astype(np.uint8)
    hole = (~have).astype(np.uint8) * 255
    small = cv2.inpaint(cv2.resize(c8, (W // 4, H // 4)), cv2.resize(hole, (W // 4, H // 4), interpolation=cv2.INTER_NEAREST), 5, cv2.INPAINT_TELEA)
    fill = cv2.resize(small, (W, H), interpolation=cv2.INTER_LINEAR)
    c8 = np.where(have[..., None], c8, fill)
    path = os.path.join(out, f"tex_{mi}.png")
    Image.fromarray(c8).save(path)
    done[mi] = {"material": name, "object": obj_names[int(mat_obj[mi])], "png": path, "size": [W, H]}
    print("baked", name, W, H, f"{good.mean():.0%} seen", flush=True)
json.dump({"textures": done, "objects": obj_names, "vert_obj": d["vert_obj"].tolist()}, open(os.path.join(out, "repaint.json"), "w"))
print("REPAINT_DONE", out, flush=True)
