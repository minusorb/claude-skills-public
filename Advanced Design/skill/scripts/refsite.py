"""Compare a page with a reference image (a screenshot, a mock-up, a design) and say where they differ most.

    python refsite.py REF.png PAGE OUT_DIR [--width 1440] [--grid 6x10] [--full]

PAGE is an .html file or a URL. The page is opened in the installed Chrome at the reference's width (or --width,
the reference is then scaled to it), screenshotted at the reference's height (--full: the whole page, compared with
the reference's top part), and both are cut into a grid. Every cell gets a colour difference (CIELAB), an edge
difference (layout, text and detail present or missing) and a structure score; the whole gets one score (0-100).
Writes page.png, side.png (both side by side), diff.png (heat map), tiles.png (worst cells, reference left) and
report.md / report.json, worst first. Loop: fix every listed cell, run again, stop only when the score stops rising
above 90 and no cell stands out.
"""
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

argv = sys.argv[1:]
ref_p, page, out = argv[0], argv[1], argv[2]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
GX, GY = [int(v) for v in opt("--grid", "6x10").split("x")]
os.makedirs(out, exist_ok=True)
ref = Image.open(ref_p).convert("RGB")
W = int(opt("--width", str(ref.width)))
if W != ref.width:
    ref = ref.resize((W, round(ref.height * W / ref.width)), Image.LANCZOS)
H = ref.height
url = page if page.startswith("http") else Path(page).resolve().as_uri()

from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
    pg.goto(url, wait_until="networkidle")
    pg.wait_for_timeout(800)
    pg.screenshot(path=os.path.join(out, "page.png"), full_page="--full" in argv)
    b.close()
shot = Image.open(os.path.join(out, "page.png")).convert("RGB")
shot = shot.crop((0, 0, W, min(H, shot.height)))
if shot.height < H:
    pad = Image.new("RGB", (W, H), (255, 255, 255)); pad.paste(shot); shot = pad
A, B = np.array(ref), np.array(shot)
la, lb = cv2.cvtColor(A, cv2.COLOR_RGB2LAB).astype(np.float32), cv2.cvtColor(B, cv2.COLOR_RGB2LAB).astype(np.float32)
dE = np.sqrt(((la - lb) ** 2).sum(-1))
ea = cv2.Canny(cv2.cvtColor(A, cv2.COLOR_RGB2GRAY), 60, 160) > 0
eb = cv2.Canny(cv2.cvtColor(B, cv2.COLOR_RGB2GRAY), 60, 160) > 0
ga, gb = cv2.GaussianBlur(la[..., 0], (0, 0), 3), cv2.GaussianBlur(lb[..., 0], (0, 0), 3)
cells = []
for j in range(GY):
    for i in range(GX):
        x0, x1, y0, y1 = i * W // GX, (i + 1) * W // GX, j * H // GY, (j + 1) * H // GY
        c = dE[y0:y1, x0:x1].mean()
        e = abs(ea[y0:y1, x0:x1].mean() - eb[y0:y1, x0:x1].mean()) * 100
        a_, b_ = ga[y0:y1, x0:x1].ravel(), gb[y0:y1, x0:x1].ravel()
        st = float(np.corrcoef(a_, b_)[0, 1]) if a_.std() > 1 and b_.std() > 1 else (1.0 if abs(a_.mean() - b_.mean()) < 6 else 0.0)
        bad = c / 25 + e / 4 + (1 - st)
        cells.append({"cell": f"r{j}c{i}", "box": [x0, y0, x1, y1], "colour_dE": round(float(c), 1), "edges": round(float(e), 2),
                      "structure": round(st, 3), "badness": round(float(bad), 3)})
cells.sort(key=lambda d: -d["badness"])
score = max(0.0, 100 - 100 * float(np.mean([min(1.5, d["badness"]) for d in cells])) / 1.5)
heat = cv2.applyColorMap(np.clip(dE * 4, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO)[..., ::-1]
Image.fromarray(heat).save(os.path.join(out, "diff.png"))
side = Image.new("RGB", (W * 2 + 20, H), "white"); side.paste(ref, (0, 0)); side.paste(shot, (W + 20, 0)); side.save(os.path.join(out, "side.png"))
top = cells[:12]
tw = max(1, W // GX); th = max(1, H // GY)
tiles = Image.new("RGB", (tw * 2 + 10, (th + 22) * len(top)), "white")
d = ImageDraw.Draw(tiles)
for k, c in enumerate(top):
    x0, y0, x1, y1 = c["box"]
    y = k * (th + 22)
    tiles.paste(ref.crop((x0, y0, x1, y1)).resize((tw, th)), (0, y + 20))
    tiles.paste(shot.crop((x0, y0, x1, y1)).resize((tw, th)), (tw + 10, y + 20))
    d.text((2, y + 4), f'{c["cell"]}  dE {c["colour_dE"]}  edges {c["edges"]}  struct {c["structure"]}', fill=(0, 0, 0))
tiles.save(os.path.join(out, "tiles.png"))
json.dump({"score": round(score, 1), "cells": cells}, open(os.path.join(out, "report.json"), "w"), indent=1)
with open(os.path.join(out, "report.md"), "w", encoding="utf8") as f:
    f.write(f"# refsite\nscore {score:.1f} / 100 (reference {ref_p}, page {page}, {W}x{H})\n\nworst cells (rows top to bottom r0.., columns c0..):\n")
    for c in cells[:20]:
        f.write(f'- {c["cell"]} box {c["box"]}: colour dE {c["colour_dE"]}, edge gap {c["edges"]}, structure {c["structure"]}\n')
print(f"REFSITE score {score:.1f}", out)
