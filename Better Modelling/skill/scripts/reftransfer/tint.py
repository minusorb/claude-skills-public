"""Colour ratio per part: painted target vs the model's own render, so unseen (toon) sides match the painted front.
    python tint.py TARGET.png RENDER.png PARTS.png OUT.json"""
import json, sys, numpy as np, cv2
from PIL import Image
t = np.array(Image.open(sys.argv[1]).convert("RGBA")).astype(float); r = np.array(Image.open(sys.argv[2]).convert("RGBA")).astype(float)
p = np.array(Image.open(sys.argv[3]).convert("RGBA")).astype(float)
C = {"hair": (1, .5, 1), "braid": (.8, .2, .8), "face": (1, .75, .55), "neck": (.9, .6, .4), "armR": (1, .35, 0), "armL": (0, .7, .35),
     "torso": (.8, .65, .45), "legs": (.6, .4, .25), "shirt": (.9, .9, .9), "skirt": (.85, 0, 0)}
enc = lambda c: np.where(c > 0.0031308, 1.055 * np.power(np.maximum(c, 1e-9), 1 / 2.4) - 0.055, 12.92 * c) * 255
names = list(C); pc = np.array([enc(np.array(C[k])) for k in names])
idx = ((p[..., :3, None] - pc.T[None, None]) ** 2).sum(2).argmin(-1)
ok = (p[..., 3] > 128) & (t[..., 3] > 128) & (r[..., 3] > 128)
lin = lambda x: np.where(x / 255 > 0.04045, ((x / 255 + 0.055) / 1.055) ** 2.4, x / 255 / 12.92)
out = {}
for k, n in enumerate(names):
    m = ok & (idx == k)
    if m.sum() < 500: continue
    a, b = lin(np.median(t[m][:, :3], 0)), lin(np.median(r[m][:, :3], 0))
    out[n] = [round(float(x), 3) for x in np.clip(a / np.maximum(b, 1e-3), 0.5, 2.0)]
json.dump(out, open(sys.argv[4], "w"), indent=1); print("TINT", out)
