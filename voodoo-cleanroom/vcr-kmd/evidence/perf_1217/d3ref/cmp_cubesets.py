#!/usr/bin/env python3
"""The V5's cube-map lookup in RETROGL_CUBEMAP=face against full OpenGL's, from the four cube sets of
harness/mkcubesets.py rendered on both (the reference: cubesets/ref_<set>_640x480_<i>.png; the V5:
v5/cs95_<set>_640x480_<i>.png, d3shots_cubesets.py). Per frame and region it prints:
  noise   the V5's own run-to-run difference: its black and white runs, over the pixels where the
          reference shows no reflection at all (white - black under 2 levels everywhere)
  weight  white - black, the reflection's full strength (vertex colour x destination alpha):
          mean over the region on each, and the V5's as a share of the reference's
  face    the face each pixel samples, from (faceid - black) / (white - black) ~ the face's solid
          colour: the share of the region where both have a reflection and pick the same face
  st      (uvid - black) / (white - black) = (s, t) inside the face: mean |V5 - reference| where
          both pick the same face and neither is clipped
and writes out/cubesets_<frame>.png: per row, reference | V5 - the frame with faceid, the face map,
the (s, t) map (R = s, G = t), and the weight (x3).
Usage: [V5TAG=cs96] cmp_cubesets.py <frame index> <x0> <y0> <x1> <y1> [out dir]
(V5TAG picks the V5 run: cs95 = ICD 0.1.95, the default; cs96 = 0.1.96.)"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np
import os

HERE = Path(__file__).resolve().parent
i = int(sys.argv[1]); x0, y0, x1, y1 = (int(v) for v in sys.argv[2:6])
TAG = os.environ.get("V5TAG", "cs95")
OUT = Path(sys.argv[6]) if len(sys.argv) > 6 else HERE / "out"
MIN = 12.0      # white - black under this in any channel: too little reflection to divide
FACES = np.array([(1, 0, 0), (0, 1, 1), (0, 1, 0), (1, 0, 1), (0, 0, 1), (1, 1, 0)], np.float32)  # +X -X +Y -Y +Z -Z


def load(side):
    pat = {"ref": "cubesets/ref_{s}_640x480_{i}.png", "v5": "v5/" + TAG + "_{s}_640x480_{i}.png"}[side]
    return {s: np.asarray(Image.open(HERE / pat.format(s=s, i=i)).convert("RGB"), dtype=np.float32)
            for s in ("faceid", "uvid", "black", "white")}


def lookup(f):
    w = f["white"] - f["black"]
    ok = (w.min(axis=2) >= MIN) & (f["white"].max(axis=2) < 250)   # a reflection to divide, not clipped
    with np.errstate(divide="ignore", invalid="ignore"):
        col = np.where(ok[..., None], (f["faceid"] - f["black"]) / np.maximum(w, 1e-3), 0)
        st = np.where(ok[..., None], (f["uvid"] - f["black"]) / np.maximum(w, 1e-3), 0)
    face = np.argmin(((col[..., None, :] - FACES[None, None]) ** 2).sum(axis=3), axis=2)
    return w, ok, face, st


box = (slice(y0, y1), slice(x0, x1))
ref, v5 = load("ref"), load("v5")
dry = (ref["white"] - ref["black"]).max(axis=2) < 2          # no reflection anywhere in the reference
noise = np.abs(v5["black"] - v5["white"]).max(axis=2)[dry]
print(f"V5 run {TAG}: frame {(i + 1) * 100}, region x {x0}-{x1} y {y0}-{y1}")
print(f"  noise   V5 black vs white where nothing reflects ({dry.mean() * 100:.0f} % of the frame): "
      f"mean {noise.mean():.3f}, {(noise > 8).mean() * 100:.2f} % > 8 levels")
(wr, okr, fr, sr), (wv, okv, fv, sv) = lookup(ref), lookup(v5)
mr, mv = wr[box].mean(), wv[box].mean()
print(f"  weight  reference {mr:.1f}, V5 {mv:.1f} ({mv / mr * 100:.0f} % of the reference)")
both = (okr & okv)[box]
same = (fr == fv)[box] & both
print(f"  face    {both.mean() * 100:.1f} % of the region divisible on both; the same face in {same.sum() / max(both.sum(), 1) * 100:.1f} % of those")
names = ["+X", "-X", "+Y", "-Y", "+Z", "-Z"]
for k in range(6):
    nr, nv = ((fr == k) & okr)[box].sum(), ((fv == k) & okv)[box].sum()
    if nr or nv:
        print(f"          {names[k]}: reference {nr:6d} px, V5 {nv:6d} px")
if same.any():
    d = np.abs(sv - sr)[box][same]
    print(f"  st      where the face agrees: mean |s| {d[:, 0].mean():.3f}, |t| {d[:, 1].mean():.3f}; "
          f"{(d[:, :2].max(axis=1) > 0.1).mean() * 100:.1f} % off by more than 0.1")

def facemap(face, ok):
    a = (FACES[face] * 255).astype(np.uint8); a[~ok] = 0; return a
def stmap(st, ok):
    a = np.zeros(st.shape, np.uint8); a[..., 0] = np.clip(st[..., 0] * 255, 0, 255); a[..., 1] = np.clip(st[..., 1] * 255, 0, 255); a[~ok] = 0; return a
cols = [("with faceid", lambda f, w, ok, fa, st: f["faceid"].astype(np.uint8)),
        ("face", lambda f, w, ok, fa, st: facemap(fa, ok)),
        ("(s, t)", lambda f, w, ok, fa, st: stmap(st, ok)),
        ("weight x3", lambda f, w, ok, fa, st: np.clip(w * 3, 0, 255).astype(np.uint8))]
W, H = x1 - x0, y1 - y0; Z = 2
sheet = Image.new("RGB", (len(cols) * (Z * W + 8), 2 * (Z * H + 16)), (255, 255, 255)); dr = ImageDraw.Draw(sheet)
for r, (side, f, (w, ok, fa, st)) in enumerate((("reference", ref, (wr, okr, fr, sr)), ("V5", v5, (wv, okv, fv, sv)))):
    for c, (name, fn) in enumerate(cols):
        im = Image.fromarray(fn(f, w, ok, fa, st)[box]).resize((Z * W, Z * H), Image.NEAREST)
        sheet.paste(im, (c * (Z * W + 8), r * (Z * H + 16) + 14))
        dr.text((c * (Z * W + 8) + 2, r * (Z * H + 16)), f"{side}: {name}", fill=(0, 0, 0))
OUT.mkdir(exist_ok=True)
sheet.save(OUT / (f"cubesets_{(i + 1) * 100}.png" if TAG == "cs95" else f"cubesets_{TAG}_{(i + 1) * 100}.png"), optimize=True)
