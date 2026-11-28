"""Clean the drawn (side/back/top) colours of a painted image-to-3D model, after img3d_texture.py.
Hunyuan-Paint exaggerates two things on anime pictures: white highlight streaks spread over the crown and back of the
hair, and dark contour lines drawn along every silhouette (red "outlines" down the sides of the legs). Both are what the
user calls broken. The front (the picture itself, faces > --front-cos toward the camera) is never touched.

    ~/.claude/bettermodel/img3d/.venv/Scripts/python.exe img3d_cleanup.py OUT_DIR [--radius 40] [--line 14] [--front-cos 0.45]

1. Stray pale patches: a bright, colourless vertex whose wide neighbourhood is clearly coloured (pink hair, blue shirt)
   takes the neighbourhood's colour at its own lightness. Large pale areas (shorts, white shirts) keep their colour,
   because their own neighbourhood is pale too.
2. Drawn contour lines: a vertex much darker than its neighbourhood (--line, in Lab L) on a thin stroke takes the
   neighbourhood colour. Real dark areas (bags, bows, hair ties) are wide, so their neighbourhood is dark as well.
Rewrites OUT_DIR/painted.glb (the original is kept as painted_raw.glb).
"""
import os
import shutil
import sys

import cv2
import numpy as np
import scipy.sparse as sps
import trimesh

argv = sys.argv[1:]
out = argv[0]
opt = lambda n, d: argv[argv.index(n) + 1] if n in argv else d
raw = os.path.join(out, "painted_raw.glb")
if not os.path.exists(raw):
    shutil.copy(os.path.join(out, "painted.glb"), raw)
m = trimesh.load(raw, force="mesh", process=False)
V = np.asarray(m.vertices)
col = np.asarray(m.visual.vertex_colors)[:, :3].astype(np.uint8)
lab = cv2.cvtColor(col[None], cv2.COLOR_RGB2LAB)[0].astype(np.float32)
L, a, b = lab[:, 0] * 100 / 255, lab[:, 1] - 128, lab[:, 2] - 128
chroma = np.hypot(a, b)

E = m.edges_unique
A = sps.coo_matrix((np.ones(len(E) * 2), (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(len(V),) * 2).tocsr()
A = sps.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A


def smooth(x, n):
    for _ in range(n):
        x = 0.5 * x + 0.5 * (A @ x)
    return x


n = m.vertex_normals
front = n[:, 2] > float(opt("--front-cos", "0.45"))                    # glTF: the picture looks along -Z, front = +Z
R = int(opt("--radius", "40"))
# neighbourhood colour that ignores the pale and the dark: weight each vertex by its chroma and mid lightness
w = (chroma / 40).clip(0, 1) * ((L > 25) & (L < 92))
lab_w = smooth(lab * w[:, None], R)
wsum = smooth(w, R)
nb = lab_w / np.maximum(wsum, 1e-6)[:, None]
nb_chroma = np.hypot(nb[:, 1] - 128, nb[:, 2] - 128)
nb_cover = smooth(w.astype(np.float64), R)                                  # how much of the area around is coloured

pale = (L > 72) & (chroma < 12) & (nb_chroma > 14) & (nb_cover > 0.45) & ~front
# the head: Hunyuan-Paint spreads a picture's small white hair streak over the whole crown and back of the head, so
# there the pale area is huge and its own neighbourhood is pale too. Above the chin, off the front, pale = hair.
H = V[:, 1].max() - V[:, 1].min()
head = V[:, 1] > V[:, 1].max() - float(opt("--head-top", "0.2")) * H
# Anime hair is one colour: measure it once (median of the clearly coloured, mid-light head vertices) and paint the
# pale head patches with it, keeping a quarter of their light/dark variation. A neighbourhood average inside a big
# white patch stays nearly white (tried: the crown came out (230,216,217)).
hair_src = head & ~front & (chroma > 15) & (L > 35) & (L < 85)
pale_head = head & ~front & (L > 65) & (chroma < 14)
fix = lab.copy()
fix[pale, 1:] = nb[pale, 1:]
fix[pale, 0] = nb[pale, 0] + 0.3 * (lab[pale, 0] - nb[pale, 0])
if hair_src.sum() > 200 and pale_head.any():
    hair = np.median(lab[hair_src], 0)
    fix[pale_head, 1:] = hair[1:]
    fix[pale_head, 0] = hair[0] + 0.25 * (lab[pale_head, 0] - lab[pale_head, 0].mean())
    print("hair colour (Lab)", hair.round(1).tolist())
pale |= pale_head

L_nb = smooth(L, 14)
a_nb = smooth(a, 14)
line = ((L_nb - L > float(opt("--line", "9"))) | ((a - a_nb > 7) & (L_nb - L > 4))) & ~front   # dark or red strokes
thin = smooth(line.astype(np.float64), 10) < 0.45                           # strokes, not dark areas (bags, bows)
line &= thin
fix[line] = smooth(lab * (~line)[:, None], 8)[line] / np.maximum(smooth((~line).astype(np.float64), 8)[line], 1e-6)[:, None]

# Skin is one colour too: the drawn side views put red contour/shadow strokes down legs and arms that are redder,
# not darker, so the line rule misses them. Measure the skin colour (light, warm, low-chroma peach) and pull the red
# outliers inside skin areas back to it, keeping some of their shading.
fa, fb, fL = fix[:, 1] - 128, fix[:, 2] - 128, fix[:, 0] * 100 / 255
skin = (fL > 78) & (fa > -5) & (fa < 10) & (fb > 4) & (fb < 26)              # measured: drawn skin is pale cream, a~0
if skin.sum() > 500:
    skin_lab = np.median(fix[skin], 0)
    near_skin = smooth(skin.astype(np.float64), 12) > 0.45
    red = near_skin & ~front & ((fa - (skin_lab[1] - 128) > 6) | (fL < skin_lab[0] * 100 / 255 - 12)) & ~skin
    from scipy.sparse.csgraph import connected_components                  # strokes, not a red garment: a stroke is
    Ar = (A > 0).tocsr()[red][:, red]                                       # a small connected patch; a skirt is big
    ncomp, lab_c = connected_components(Ar, directed=False)
    sizes = np.bincount(lab_c)
    keep = np.zeros(len(V), bool)
    keep[np.where(red)[0]] = sizes[lab_c] < float(opt("--stroke-max", "0.004")) * len(V)
    red = keep
    fix[red, 1:] = skin_lab[1:]
    fix[red, 0] = skin_lab[0] + 0.35 * (fix[red, 0] - skin_lab[0])
    print("skin colour (Lab)", skin_lab.round(1).tolist(), "red strokes fixed", int(red.sum()))
# Flat regions (default on): an anime character is a few flat colours with soft shading. The drawn side/back views
# are brush strokes (dark streaks in the hair, blue specks from the shirt, patchy pinks), so off the front every
# vertex is snapped to a colour REGION learned from the clean front: k-means on the front's colours (hue/chroma
# weighted over lightness), labels smoothed by neighbour voting (specks and streaks lose the vote), then painted with
# the region's colour plus only the low-frequency light/dark of the drawing. The front keeps the picture; a band
# between blends the two.
if "--no-flat" not in argv:
    K = int(opt("--regions", "9"))
    lab_f = fix.copy()
    feat = np.c_[lab_f[:, 0] * 0.35, lab_f[:, 1], lab_f[:, 2]].astype(np.float32)
    src_idx = np.where(front)[0]
    if len(src_idx) > 5000:
        rng = np.random.default_rng(0)
        pick = rng.choice(src_idx, min(len(src_idx), 120000), replace=False)
        crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 80, 0.2)
        _, lbl_src, cent = cv2.kmeans(feat[pick], K, None, crit, 5, cv2.KMEANS_PP_CENTERS)
        reg_col = np.array([np.median(lab_f[pick][lbl_src.ravel() == k], 0) for k in range(K)])
        d = ((feat[:, None, :] - cent[None]) ** 2).sum(-1)
        lbl = d.argmin(1)
        P = np.zeros((len(V), K), np.float32)
        P[np.arange(len(V)), lbl] = 1
        for _ in range(int(opt("--vote", "14"))):
            P = 0.5 * P + 0.5 * (A @ P)
        lbl = P.argmax(1)
        flat = reg_col[lbl].copy()
        Lsm = smooth(lab_f[:, 0], 10)                                     # soft light/dark only, no strokes
        Lreg = np.array([np.median(Lsm[lbl == k]) if (lbl == k).any() else reg_col[k, 0] for k in range(K)])
        flat[:, 0] = reg_col[lbl, 0] + 0.45 * (Lsm - Lreg[lbl])
        band = np.clip((n[:, 2] - (float(opt("--front-cos", "0.45")) - 0.25)) / 0.25, 0, 1)   # 1 on the front
        band = smooth(band, 4)
        fix = fix * band[:, None] + flat * (1 - band[:, None])
        print("flat regions", K, "colours (Lab)", reg_col.round(0).astype(int).tolist())
new = cv2.cvtColor(np.clip(fix, 0, 255).astype(np.uint8)[None], cv2.COLOR_LAB2RGB)[0]
mm = trimesh.Trimesh(V, m.faces, vertex_colors=np.c_[new, np.full(len(V), 255)].astype(np.uint8), process=False)
mm.export(os.path.join(out, "painted.glb"))
print("CLEANUP_DONE", "pale fixed", int(pale.sum()), "line fixed", int(line.sum()), "of", len(V))
