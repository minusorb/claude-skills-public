"""Warp a segmented reference painting onto a render's part map, one part at a time, edges snapped to edges.

    python warp2.py REF.png REF_LABELS.png SEEDS.json PARTS.png LANDMARKS.json OUT_DIR

REF_LABELS.png: label index per pixel in the order of SEEDS.json's keys (seg.py). PARTS.png: the model's parts from
RefCam (idpass2.py colours). LANDMARKS.json "pairs": [[ref_x, ref_y, render_x, render_y], ...] for the coarse map.
Each part gets its own thin-plate map: the coarse landmarks inside it plus its outline matched to the painted
part's outline, so a part's colours land on that part only; gaps are filled from the same part (push-pull).
"""
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

ref_p, lab_p, seeds_p, parts_p, lm_p, out = sys.argv[1:7]
os.makedirs(out, exist_ok=True)
names = list(json.load(open(seeds_p)))
L = json.load(open(lm_p))
ref = np.array(Image.open(ref_p).convert("RGB"))
rlab = np.array(Image.open(lab_p))
parts = np.array(Image.open(parts_p).convert("RGBA"))
H, W = parts.shape[:2]
RH, RW = ref.shape[:2]
C = {"hair": (1, .5, 1), "braid": (.8, .2, .8), "bow": (0, 0, 0), "eye": (0, 0, 1), "face": (1, .75, .55), "neck": (.9, .6, .4),
     "armR": (1, .35, 0), "armL": (0, .7, .35), "torso": (.8, .65, .45), "legs": (.6, .4, .25), "shirt": (.9, .9, .9), "skirt": (.85, 0, 0), "other": (0, 1, 0)}
enc = lambda c: np.where(c > 0.0031308, 1.055 * np.power(np.maximum(c, 1e-9), 1 / 2.4) - 0.055, 12.92 * c) * 255
pn = list(C)
pc = np.array([enc(np.array(C[k], float)) for k in pn])
d = ((parts[..., :3, None].astype(float) - pc.T[None, None]) ** 2).sum(2)
pidx = d.argmin(-1)
pidx[parts[..., 3] < 128] = -1
GROUPS = {"face": ["face", "eye"], "hair": ["hair"], "braid": ["braid"], "body": ["neck", "torso"], "armR": ["armR"], "armL": ["armL"],
          "legs": ["legs"], "shirt": ["shirt"], "skirt": ["skirt"], "bow": ["bow"]}

pairs = np.array(L["pairs"], float)
corners = [(x, y) for x in (0, W / 2, W - 1) for y in (0, H / 2, H - 1)]
cp = np.array([[x * RW / W, y * RH / H, x, y] for x, y in corners])
G = RBFInterpolator(np.r_[pairs, cp][:, 2:], np.r_[pairs, cp][:, :2], kernel="thin_plate_spline", smoothing=float(L.get("smoothing", 1.0)))


def dense(f, step=6):
    gy, gx = np.mgrid[0:H + step:step, 0:W + step:step]
    s = f(np.c_[gx.ravel(), gy.ravel()]).reshape(gy.shape + (2,)).astype(np.float32)
    big = cv2.resize(s, (gx.shape[1] * step, gy.shape[0] * step), interpolation=cv2.INTER_LINEAR)
    return big[:H, :W, 0].copy(), big[:H, :W, 1].copy()


gmx, gmy = dense(G)
RENDER = L.get("render")                    # the model's own render from RefCam: optical flow pulls painted edges onto its edges
if RENDER:
    rimg = np.array(Image.open(RENDER).convert("RGBA"))
    refa = np.array(Image.open(ref_p).convert("RGBA"))
    def prep(a):
        g = cv2.cvtColor(a[..., :3], cv2.COLOR_RGB2GRAY)
        g = np.where(a[..., 3] > 128, g, 255).astype(np.uint8)
        return cv2.GaussianBlur(cv2.createCLAHE(3.0, (16, 16)).apply(g), (0, 0), 2)
    gy_, gx_ = np.mgrid[0:H, 0:W].astype(np.float32)
    if L.get("flow") == "raft":
        import torch
        from torchvision.models.optical_flow import raft_large, Raft_Large_Weights
        def white(a):
            a = a.astype(np.float32); al = a[..., 3:] / 255
            return a[..., :3] * al + 255 * (1 - al)
        wimg = cv2.remap(refa, gmx, gmy, cv2.INTER_LINEAR, borderValue=(255, 255, 255, 0))
        if refa[..., 3].min() == 255 and os.path.exists(L.get("ref_cut", "")):
            wimg = cv2.remap(np.array(Image.open(L["ref_cut"]).convert("RGBA")), gmx, gmy, cv2.INTER_LINEAR, borderValue=(255, 255, 255, 0))
        h8, w8 = int(H * 0.5) // 8 * 8, int(W * 0.5) // 8 * 8
        tt = lambda a: torch.from_numpy(cv2.resize(white(a), (w8, h8))).permute(2, 0, 1)[None] / 127.5 - 1
        net = raft_large(weights=Raft_Large_Weights.DEFAULT).eval()
        with torch.no_grad():
            fl = net(tt(rimg), tt(wimg), num_flow_updates=20)[-1][0].permute(1, 2, 0).numpy()
        fl = cv2.resize(fl, (W, H)) * np.array([W / w8, H / h8], np.float32)
        fl = cv2.GaussianBlur(fl, (0, 0), float(L.get("flow_blur", 5)))
        gmx, gmy = cv2.remap(gmx, gx_ + fl[..., 0], gy_ + fl[..., 1], cv2.INTER_LINEAR), cv2.remap(gmy, gx_ + fl[..., 0], gy_ + fl[..., 1], cv2.INTER_LINEAR)
    for it in range(int(L.get("flow_iters", 2)) if L.get("flow") != "raft" else 0):
        wimg = cv2.remap(refa, gmx, gmy, cv2.INTER_LINEAR, borderValue=(255, 255, 255, 0))
        dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_ULTRAFAST)
        dis.setPatchSize(24 if it == 0 else 12); dis.setPatchStride(6 if it == 0 else 4); dis.setFinestScale(1)
        dis.setVariationalRefinementAlpha(40); dis.setVariationalRefinementIterations(10)
        fl = cv2.GaussianBlur(dis.calc(prep(rimg), prep(wimg), None), (0, 0), float(L.get("flow_blur", 10)))
        gmx, gmy = cv2.remap(gmx, gx_ + fl[..., 0], gy_ + fl[..., 1], cv2.INTER_LINEAR), cv2.remap(gmy, gx_ + fl[..., 0], gy_ + fl[..., 1], cv2.INTER_LINEAR)


def pushpull(img, valid):
    w = valid.astype(np.float32)
    levels = [(img * w[..., None], w)]
    while min(levels[-1][1].shape) > 4:
        c, ww = levels[-1]
        levels.append((cv2.pyrDown(c), cv2.pyrDown(ww)))
    c, ww = levels[-1]
    col = c / np.maximum(ww, 1e-6)[..., None]
    for c, ww in reversed(levels[:-1]):
        up = cv2.resize(col, (ww.shape[1], ww.shape[0]), interpolation=cv2.INTER_LINEAR)
        a = np.clip(ww * 4, 0, 1)[..., None]
        col = c / np.maximum(ww, 1e-6)[..., None] * a + up * (1 - a)
    return np.clip(col, 0, 255).astype(np.uint8)


def outline(mask, step):
    cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    pts = [c[::step, 0] for c in cs if len(c) > 3 * step]
    return np.concatenate(pts).astype(float) if pts else np.zeros((0, 2))


target = np.zeros((H, W, 3), np.uint8)
alpha = np.zeros((H, W), np.uint8)
report = {}
for part, members in GROUPS.items():
    if part in L.get("skip", []):                  # left to the model's own (clean) texture
        continue
    M = np.isin(pidx, [pn.index(m) for m in members])
    if M.sum() < 50:
        continue
    R = np.isin(rlab, [names.index(m) for m in members if m in names])
    Rw = cv2.remap(R.astype(np.uint8), gmx, gmy, cv2.INTER_NEAREST, borderValue=0) > 0     # painted part, in the render frame
    pp = [p for p in pairs if 0 <= int(p[3]) < H and 0 <= int(p[2]) < W and cv2.dilate(M.astype(np.uint8), np.ones((25, 25)))[int(p[3]), int(p[2])]]
    src, dst = [list(p[2:]) for p in pp], [list(p[:2]) for p in pp]
    mo, ro = outline(M, 10), outline(Rw, 3)
    if len(mo) and len(ro) and float(L.get("snap", 160)) > 0:
        dist, j = cKDTree(ro).query(mo)
        keep = dist < float(L.get("snap", 160))
        for m, r in zip(mo[keep], ro[j[keep]]):
            src.append(list(m))
            dst.append([gmx[int(r[1]), int(r[0])], gmy[int(r[1]), int(r[0])]])
    if len(src) >= int(L.get("min_pairs", 6)):
        f = RBFInterpolator(np.array(src), np.array(dst), kernel="thin_plate_spline", smoothing=float(L.get("part_smoothing", 30)))
        mx, my = dense(f)
    else:
        mx, my = gmx, gmy
    col = cv2.remap(ref, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    lab = cv2.remap(rlab, mx, my, cv2.INTER_NEAREST, borderValue=0)
    ok = M & np.isin(lab, [names.index(m) for m in members if m in names])
    ok = ok & (cv2.erode(np.isin(lab, [names.index(m) for m in members if m in names]).astype(np.uint8), np.ones((5, 5))) > 0)
    clean = L.get("clean", {}).get(part)          # drop painted lines and fold shadows that land in the wrong place
    if clean is not None and ok.any():
        lum = cv2.cvtColor(col, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32)
        med = np.median(lum[ok])
        dark = lum < med - float(clean)
        if part in L.get("clean_grey", []):             # only grey fold shadows: the red collar and stripes stay
            labc = cv2.cvtColor(col, cv2.COLOR_RGB2LAB).astype(np.float32)
            dark &= np.hypot(labc[..., 1] - 128, labc[..., 2] - 128) < 14
        for x, y, r in L.get("keep_dark", []):
            yy, xx = np.ogrid[:H, :W]
            dark &= (xx - x) ** 2 + (yy - y) ** 2 > r * r
        ok = ok & ~cv2.dilate(dark.astype(np.uint8), np.ones((5, 5))).astype(bool)
    fill = pushpull(col.astype(np.float32), ok) if ok.any() else np.full_like(col, 200)
    out_ = np.where(ok[..., None], col, fill)
    target[M] = out_[M]
    alpha[M] = 255
    report[part] = {"pixels": int(M.sum()), "from_painting": round(float(ok.sum() / M.sum()), 3), "pairs": len(src)}
target = np.where(alpha[..., None] > 0, target, pushpull(target.astype(np.float32), alpha > 0))   # no black fringe when baking
Image.fromarray(np.dstack([target, alpha])).save(os.path.join(out, "target.png"))
show = np.where(alpha[..., None] > 0, target, 255).astype(np.uint8)
side = np.concatenate([cv2.resize(ref, (W, H)), show], 1)
Image.fromarray(side).resize((W, H // 2)).save(os.path.join(out, "check.png"))
json.dump(report, open(os.path.join(out, "report.json"), "w"), indent=1)
print("WARP2_DONE", json.dumps(report))
