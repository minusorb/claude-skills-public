"""Segment a painting into parts from a few scribbles (random walker: snaps to the painted outlines).
    python seg.py REF.png SEEDS.json OUT.png [--scale 0.5]
SEEDS.json: {"label": [[[x,y],[x,y],...], ...]} polylines in REF pixels. Writes OUT.png (label index per pixel,
order of the json keys) and OUT_view.png.
"""
import json, sys
import cv2
import numpy as np
from PIL import Image
from skimage.segmentation import random_walker
ref_p, seeds_p, out = sys.argv[1:4]
scale = float(sys.argv[sys.argv.index("--scale") + 1]) if "--scale" in sys.argv else 0.5
S = json.load(open(seeds_p))
im = np.array(Image.open(ref_p).convert("RGB"))
H, W = im.shape[:2]
sm = cv2.resize(im, (int(W * scale), int(H * scale)), interpolation=cv2.INTER_AREA)
lab = cv2.cvtColor(sm, cv2.COLOR_RGB2LAB).astype(np.float32) / 255.0
markers = np.zeros(sm.shape[:2], np.int32)
for k, (name, lines) in enumerate(S.items()):
    for line in lines:
        pts = (np.array(line, float) * scale).astype(np.int32)
        cv2.polylines(markers, [pts], False, k + 1, thickness=max(2, int(6 * scale)))
lbl = random_walker(lab, markers, beta=1500, mode="bf", channel_axis=-1) - 1
full = cv2.resize(lbl.astype(np.uint8), (W, H), interpolation=cv2.INTER_NEAREST)
Image.fromarray(full).save(out)
pal = np.array([[255,255,255],[255,128,255],[200,60,200],[20,20,20],[0,0,255],[255,190,140],[230,150,100],[255,90,0],[0,180,90],[210,170,120],[150,100,60],[230,230,230],[220,0,0]], np.uint8)
view = (0.45 * im + 0.55 * pal[full % len(pal)]).astype(np.uint8)
Image.fromarray(view).resize((W // 2, H // 2)).save(out.replace(".png", "_view.png"))
print("SEG_DONE", list(S))
