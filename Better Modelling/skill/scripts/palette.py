"""Measure a reference image's colours per region, so recolours come from the picture, not from guesses.

    python palette.py REF.png "hair=60,0,300,230" "skirt=50,330,350,531" ...      (boxes: x0,y0,x1,y1 in pixels)
    python palette.py REF.png --grid                                            (no boxes: a 3x3 grid overview)

For each region it prints the light, mid and shadow tones (k-means on the region's pixels, background-white and
near-black ink dropped) as hex, darkest last, plus the share of each. Use mid for --remap / colours, light and
shadow to judge the shade tint (--hair-shade) and how strong the shading should be.
"""
import sys

import numpy as np
from PIL import Image


def tones(px, k=3, iters=12):
    px = px.reshape(-1, 3).astype(np.float32)
    lum = px @ np.array([0.3, 0.59, 0.11], np.float32)
    sat = px.max(1) - px.min(1)
    keep = ~((lum > 235) & (sat < 12)) & (lum > 35)          # no paper-white background, no black ink lines
    px = px[keep]
    if len(px) < k:
        return []
    px = px[np.random.default_rng(0).choice(len(px), min(len(px), 20000), replace=False)]
    order = np.argsort(px @ np.array([0.3, 0.59, 0.11], np.float32))
    c = px[order[np.linspace(0, len(px) - 1, k).astype(int)]]
    for _ in range(iters):
        d = ((px[:, None, :] - c[None]) ** 2).sum(-1)
        lab = d.argmin(1)
        c = np.array([px[lab == i].mean(0) if (lab == i).any() else c[i] for i in range(k)])
    share = np.bincount(lab, minlength=k) / len(lab)
    idx = np.argsort(-(c @ np.array([0.3, 0.59, 0.11])))
    return [("#%02x%02x%02x" % tuple(int(v) for v in c[i]), round(float(share[i]), 2)) for i in idx]


def main():
    img = np.array(Image.open(sys.argv[1]).convert("RGB"))
    H, W = img.shape[:2]
    boxes = []
    for a in sys.argv[2:]:
        if a == "--grid":
            for r in range(3):
                for q in range(3):
                    boxes.append((f"r{r}c{q}", (q * W // 3, r * H // 3, (q + 1) * W // 3, (r + 1) * H // 3)))
        elif "=" in a:
            name, b = a.split("=")
            boxes.append((name, tuple(int(v) for v in b.split(","))))
    if not boxes:
        boxes = [("all", (0, 0, W, H))]
    for name, (x0, y0, x1, y1) in boxes:
        t = tones(img[y0:y1, x0:x1])
        print(f"{name:10s} " + "  ".join(f"{h} ({s:.0%})" for h, s in t))


if __name__ == "__main__":
    main()
