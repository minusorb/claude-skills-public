"""Compare a render with its reference picture, everywhere, and say where they differ most.

    python refcheck.py REF.png RENDER.png OUT_DIR [--grid 8x5] [--top 12] [--ref-box x0,y0,x1,y1] [--render-box ...]
                       [--ref-mask cutout.png] [--render-mask view_mask.png]   (exact masks beat GrabCut: renders can make their own)

Works for any subject (a car, a character, a product, a room). It does not know what the parts are; it makes sure
nothing goes unlooked-at:
 1. cuts the subject out of both pictures (GrabCut inside its box; give --ref-box / --render-box when the subject
    does not fill the frame),
 2. aligns the render's subject onto the reference's (scale and position from the silhouettes, then an affine ECC
    refinement on the masks),
 3. scores the silhouette (IoU) and draws both outlines over the reference (overlay.png),
 4. cuts the aligned pair into a grid and scores every cell: colour (mean CIELAB difference), brightness and
    saturation, edge density (detail present or missing) and structure (correlation of the grey images),
 5. compares the global palettes (5 k-means colours each),
 6. writes tiles.png (the worst cells side by side, reference left, render right, labelled), cells/ (every cell pair),
    side.png (both aligned, full size) and report.md / report.json with every number, worst first.
The caller then looks at EVERY cell pair, writes what differs in each, fixes all of it, re-renders the same view and
runs this again until no cell stands out. Numbers say where to look; the eyes say what is wrong.
"""
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw

argv = sys.argv[1:]
ref_path, ren_path, out = argv[0], argv[1], argv[2]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
GX, GY = [int(v) for v in opt("--grid", "8x5").split("x")]
TOP = int(opt("--top", "12"))
os.makedirs(os.path.join(out, "cells"), exist_ok=True)


def load(p):
    return cv2.cvtColor(np.array(Image.open(p).convert("RGB")), cv2.COLOR_RGB2BGR)


def subject_mask(img, box=None):
    h, w = img.shape[:2]
    if box:
        x0, y0, x1, y1 = box
    else:
        x0, y0, x1, y1 = int(w * 0.02), int(h * 0.02), int(w * 0.98), int(h * 0.98)
    mask = np.zeros((h, w), np.uint8)
    bgd, fgd = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(img, mask, (x0, y0, x1 - x0, y1 - y0), bgd, fgd, 5, cv2.GC_INIT_WITH_RECT)
    m = np.where((mask == 1) | (mask == 3), 255, 0).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n > 1:
        m = np.where(lab == 1 + np.argmax(st[1:, 4]), 255, 0).astype(np.uint8)
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    full = np.zeros_like(m)
    cv2.drawContours(full, cnts, -1, 255, -1)
    return full


box = lambda s: tuple(int(v) for v in s.split(",")) if s else None


def given_mask(path, shape):
    """A cut-out (alpha) or grey mask file, scaled to the picture."""
    im = Image.open(path)
    a = np.array(im.getchannel("A")) if "A" in im.getbands() else np.array(im.convert("L"))
    a = cv2.resize(a, (shape[1], shape[0]), interpolation=cv2.INTER_NEAREST)
    return np.where(a > 127, 255, 0).astype(np.uint8)


ref, ren = load(ref_path), load(ren_path)
mr = given_mask(opt("--ref-mask", ""), ref.shape) if "--ref-mask" in argv else subject_mask(ref, box(opt("--ref-box", "")))
mn = given_mask(opt("--render-mask", ""), ren.shape) if "--render-mask" in argv else subject_mask(ren, box(opt("--render-box", "")))

# align: bounding boxes first, then ECC affine on the masks
def bbox(m):
    ys, xs = np.nonzero(m)
    return xs.min(), ys.min(), xs.max(), ys.max()


H = 720
rx0, ry0, rx1, ry1 = bbox(mr)
pad = int(0.04 * (ry1 - ry0))
rx0, ry0, rx1, ry1 = max(rx0 - pad, 0), max(ry0 - pad, 0), min(rx1 + pad, ref.shape[1]), min(ry1 + pad, ref.shape[0])
k = H / (ry1 - ry0)
Wd = int((rx1 - rx0) * k)
ref_c = cv2.resize(ref[ry0:ry1, rx0:rx1], (Wd, H), interpolation=cv2.INTER_AREA)
mr_c = cv2.resize(mr[ry0:ry1, rx0:rx1], (Wd, H), interpolation=cv2.INTER_NEAREST)
nx0, ny0, nx1, ny1 = bbox(mn)
src = np.float32([[nx0, ny0], [nx1, ny0], [nx0, ny1]])
bx0, by0, bx1, by1 = bbox(mr_c)
dst = np.float32([[bx0, by0], [bx1, by0], [bx0, by1]])
A = cv2.getAffineTransform(src, dst)
ren_c = cv2.warpAffine(ren, A, (Wd, H), flags=cv2.INTER_AREA, borderValue=(255, 255, 255))
mn_c = cv2.warpAffine(mn, A, (Wd, H), flags=cv2.INTER_NEAREST)
try:                                                     # refine on the silhouettes (small rotations, shear)
    warp = np.eye(2, 3, dtype=np.float32)
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-5)
    _, warp = cv2.findTransformECC(cv2.GaussianBlur(mr_c, (9, 9), 0).astype(np.float32), cv2.GaussianBlur(mn_c, (9, 9), 0).astype(np.float32),
                                   warp, cv2.MOTION_AFFINE, crit, None, 5)
    ren_c = cv2.warpAffine(ren_c, warp, (Wd, H), flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP, borderValue=(255, 255, 255))
    mn_c = cv2.warpAffine(mn_c, warp, (Wd, H), flags=cv2.INTER_NEAREST + cv2.WARP_INVERSE_MAP)
except cv2.error:
    pass

inter = np.logical_and(mr_c > 0, mn_c > 0).sum()
union = np.logical_or(mr_c > 0, mn_c > 0).sum()
iou = inter / max(union, 1)
ov = ref_c.copy()
for m, col in ((mr_c, (0, 0, 255)), (mn_c, (255, 255, 0))):
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(ov, cnts, -1, col, 2)
cv2.imwrite(os.path.join(out, "overlay.png"), ov)
cv2.imwrite(os.path.join(out, "side.png"), np.hstack([ref_c, ren_c]))

# per-cell scores
lab_r, lab_n = cv2.cvtColor(ref_c, cv2.COLOR_BGR2LAB).astype(np.float32), cv2.cvtColor(ren_c, cv2.COLOR_BGR2LAB).astype(np.float32)
hsv_r, hsv_n = cv2.cvtColor(ref_c, cv2.COLOR_BGR2HSV).astype(np.float32), cv2.cvtColor(ren_c, cv2.COLOR_BGR2HSV).astype(np.float32)
gr_r, gr_n = cv2.cvtColor(ref_c, cv2.COLOR_BGR2GRAY), cv2.cvtColor(ren_c, cv2.COLOR_BGR2GRAY)
ed_r, ed_n = cv2.Canny(gr_r, 60, 160), cv2.Canny(gr_n, 60, 160)
cells = []
cw, ch = Wd / GX, H / GY
for j in range(GY):
    for i in range(GX):
        x0, y0, x1, y1 = int(i * cw), int(j * ch), int((i + 1) * cw), int((j + 1) * ch)
        sub = (mr_c[y0:y1, x0:x1] > 0) | (mn_c[y0:y1, x0:x1] > 0)
        if sub.mean() < 0.15:
            continue                                     # background cell
        both = (mr_c[y0:y1, x0:x1] > 0) & (mn_c[y0:y1, x0:x1] > 0)
        sel = both if both.sum() > 50 else sub
        lr, ln = lab_r[y0:y1, x0:x1][sel].mean(0), lab_n[y0:y1, x0:x1][sel].mean(0)
        dE = float(np.linalg.norm((lr - ln) * np.array([100 / 255, 1, 1])))
        dV = float(hsv_n[y0:y1, x0:x1][sel][:, 2].mean() - hsv_r[y0:y1, x0:x1][sel][:, 2].mean()) / 2.55
        dS = float(hsv_n[y0:y1, x0:x1][sel][:, 1].mean() - hsv_r[y0:y1, x0:x1][sel][:, 1].mean()) / 2.55
        er, en = ed_r[y0:y1, x0:x1].mean() / 2.55, ed_n[y0:y1, x0:x1].mean() / 2.55
        a, b = gr_r[y0:y1, x0:x1].astype(np.float32), gr_n[y0:y1, x0:x1].astype(np.float32)
        a, b = a - a.mean(), b - b.mean()
        corr = float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-6))
        sil = float(1 - (both.sum() / max(sub.sum(), 1)))
        score = dE / 12 + abs(er - en) / 6 + (1 - corr) * 1.5 + sil * 3
        name = f"r{j + 1}c{i + 1}"
        cells.append(dict(cell=name, box=[x0, y0, x1, y1], score=round(score, 3), colour_dE=round(dE, 1), brightness=round(dV, 1),
                          saturation=round(dS, 1), detail_ref=round(er, 1), detail_render=round(en, 1), structure=round(corr, 2),
                          silhouette_miss=round(sil, 2)))
        pair = np.hstack([ref_c[y0:y1, x0:x1], np.full((y1 - y0, 4, 3), 255, np.uint8), ren_c[y0:y1, x0:x1]])
        cv2.imwrite(os.path.join(out, "cells", f"{name}.png"), cv2.resize(pair, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
cells.sort(key=lambda c: -c["score"])

# worst cells sheet
tiles = []
for c in cells[:TOP]:
    x0, y0, x1, y1 = c["box"]
    pair = np.hstack([ref_c[y0:y1, x0:x1], np.full((y1 - y0, 4, 3), 255, np.uint8), ren_c[y0:y1, x0:x1]])
    pair = cv2.resize(pair, (520, int(520 * pair.shape[0] / pair.shape[1])))
    im = Image.fromarray(cv2.cvtColor(pair, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 520, 16), fill=(0, 0, 0))
    d.text((4, 2), f"{c['cell']} score {c['score']}  dE {c['colour_dE']}  V {c['brightness']:+}  S {c['saturation']:+}  detail {c['detail_ref']}/{c['detail_render']}", fill=(255, 255, 0))
    tiles.append(im)
if tiles:
    cols = 2
    rows = (len(tiles) + cols - 1) // cols
    th = max(t.height for t in tiles)
    sheet = Image.new("RGB", (520 * cols + 8, (th + 6) * rows), "white")
    for n, t in enumerate(tiles):
        sheet.paste(t, ((n % cols) * 528, (n // cols) * (th + 6)))
    sheet.save(os.path.join(out, "tiles.png"))
# grid map: the aligned reference with the cell names, so every cell can be found
grid = Image.fromarray(cv2.cvtColor(np.hstack([ref_c, ren_c]), cv2.COLOR_BGR2RGB))
d = ImageDraw.Draw(grid)
for c in cells:
    x0, y0, x1, y1 = c["box"]
    for off in (0, Wd):
        d.rectangle((x0 + off, y0, x1 + off, y1), outline=(255, 0, 0) if c in cells[:TOP] else (0, 160, 255))
        d.text((x0 + off + 3, y0 + 2), c["cell"], fill=(255, 0, 0))
grid.save(os.path.join(out, "grid.png"))


def palette(img, m):
    px = img[m > 0].reshape(-1, 3).astype(np.float32)
    if len(px) > 20000:
        px = px[np.random.default_rng(0).choice(len(px), 20000, replace=False)]
    _, lab, cen = cv2.kmeans(px, 5, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5), 3, cv2.KMEANS_PP_CENTERS)
    share = np.bincount(lab.ravel(), minlength=5) / len(lab)
    order = np.argsort(-share)
    return [dict(rgb=[int(v) for v in cen[k][::-1]], share=round(float(share[k]), 3)) for k in order]


rep = dict(silhouette_iou=round(float(iou), 3), grid=f"{GX}x{GY}", cells=cells,
           palette_ref=palette(ref_c, mr_c), palette_render=palette(ren_c, mn_c),
           brightness=round(float(hsv_n[mn_c > 0][:, 2].mean() - hsv_r[mr_c > 0][:, 2].mean()) / 2.55, 1),
           saturation=round(float(hsv_n[mn_c > 0][:, 1].mean() - hsv_r[mr_c > 0][:, 1].mean()) / 2.55, 1))
json.dump(rep, open(os.path.join(out, "report.json"), "w"), indent=1)
with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as f:
    f.write(f"# refcheck\n\nsilhouette IoU {rep['silhouette_iou']} (1 = same outline)  |  render brightness {rep['brightness']:+} / saturation {rep['saturation']:+} (percent points)\n\n")
    f.write("palette ref:    " + "  ".join(f"{p['rgb']}x{p['share']}" for p in rep["palette_ref"]) + "\n\n")
    f.write("palette render: " + "  ".join(f"{p['rgb']}x{p['share']}" for p in rep["palette_render"]) + "\n\n")
    f.write("| cell | score | colour dE | bright | sat | detail ref/render | structure | silhouette miss |\n|---|---|---|---|---|---|---|---|\n")
    for c in cells:
        f.write(f"| {c['cell']} | {c['score']} | {c['colour_dE']} | {c['brightness']:+} | {c['saturation']:+} | {c['detail_ref']}/{c['detail_render']} | {c['structure']} | {c['silhouette_miss']} |\n")
print("REFCHECK", out, "IoU", rep["silhouette_iou"], "cells", len(cells), "worst", [c["cell"] for c in cells[:6]])
