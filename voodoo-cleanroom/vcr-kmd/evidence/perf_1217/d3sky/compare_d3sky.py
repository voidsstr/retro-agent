#!/usr/bin/env python3
"""Compare the two d3sky capture runs spot by spot: shots/skip_<id>.png (RETROGL_CUBEMAP=skip, the
default, which drops cube-map draws) against shots/face_<id>.png (RETROGL_CUBEMAP=face), and both
against the PREDICTED classes of that viewpoint (masks/<id>_mask.png, ray-cast from the map data by
masks/mask.py at the capture's 1024x768, 90-degree 4:3 view, pitch 0):
  sky        (red)   the first surface hit is a sky material (a cube-mapped skybox stage);
  glass_sky  (green) the first hit is glass and a sky material is behind it;
  glass      (blue)  the first hit is glass and something else is behind it;
  rest               everything else, with the predicted classes grown by GROW px first, so a
                     1-px misalignment between the static ray cast and the engine's raster
                     does not count as a change outside them.
outdoor_glass1 (delta1) carries its own cube-map stage (env/gen2, texgen reflect, weighted by the
alpha its previous stage writes), so face mode can change every glass pixel, not only those with
sky behind them.

Per class: its share of the frame, the share of its pixels that changed by more than THRESH levels
in any channel, and the mean luminance in each arm. Overall: the share of the frame that changed,
and the share of the changed pixels that lie inside the (grown) predicted classes.

Writes compare.txt, and per spot sbs_<id>.png (skip | face, half size) and agree_<id>.png (white =
changed inside a predicted class, red = changed outside them, blue = predicted but unchanged, grey =
the face frame's luminance elsewhere).
  python3 compare_d3sky.py [shots dir] [skip tag] [face tag]   (tags default skip / face; the
  outputs carry the face tag: compare_<face tag>.txt, sbs_<face tag>_<id>.png, agree_<face tag>_<id>.png)
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
THRESH = 8
GROW = 2


def grow(m, n):
    out = m.copy()
    for _ in range(n):
        g = out.copy()
        g[1:, :] |= out[:-1, :]; g[:-1, :] |= out[1:, :]
        g[:, 1:] |= out[:, :-1]; g[:, :-1] |= out[:, 1:]
        out = g
    return out


def lum(a):
    return (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2])


def main():
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "shots"
    st = sys.argv[2] if len(sys.argv) > 2 else "skip"
    ft = sys.argv[3] if len(sys.argv) > 3 else "face"
    spots = json.loads((HERE / "spots.json").read_text())
    lines = [f"d3sky compare {st} vs {ft}: threshold {THRESH} levels (any channel); predicted classes grown {GROW} px for 'rest' "
             "and for 'inside'; luminance = 0.299R + 0.587G + 0.114B"]
    for s in spots:
        sid = s["id"]
        a, b, mp = shots / f"{st}_{sid}.png", shots / f"{ft}_{sid}.png", HERE / "masks" / f"{sid}_mask.png"
        if not (a.exists() and b.exists() and mp.exists()):
            lines.append(f"{sid}: missing {[p.name for p in (a, b, mp) if not p.exists()]}")
            continue
        A = np.asarray(Image.open(a).convert("RGB"), dtype=int)
        B = np.asarray(Image.open(b).convert("RGB"), dtype=int)
        M = np.asarray(Image.open(mp).convert("RGB"))
        if A.shape != B.shape or A.shape[:2] != M.shape[:2]:
            lines.append(f"{sid}: size mismatch skip {A.shape} face {B.shape} mask {M.shape}")
            continue
        R, G, Bm = M[..., 0] > 127, M[..., 1] > 127, M[..., 2] > 127
        pred = R | G | Bm
        predg = grow(pred, GROW)
        d = np.abs(A - B).max(axis=2)
        ch = d > THRESH
        la, lb = lum(A), lum(B)
        parts = []
        for name, cls in (("sky", R), ("glass_sky", G), ("glass", Bm), ("rest", ~predg)):
            n = int(cls.sum())
            if not n:
                continue
            parts.append(f"{name} {n / cls.size * 100:4.1f} % of frame: changed {ch[cls].mean() * 100:5.1f} %, "
                         f"luminance skip {la[cls].mean():5.1f} face {lb[cls].mean():5.1f}")
        prec = ch[predg].sum() / max(1, ch.sum())
        lines.append(f"{sid}: changed {ch.mean() * 100:5.1f} % of the frame, {prec * 100:5.1f} % of it inside "
                     f"the predicted classes")
        lines += ["    " + p for p in parts]
        sky, skyg = pred, predg
        h, w = ch.shape
        sbs = Image.new("RGB", (w, h // 2))
        sbs.paste(Image.fromarray(A.astype(np.uint8)).resize((w // 2, h // 2)), (0, 0))
        sbs.paste(Image.fromarray(B.astype(np.uint8)).resize((w // 2, h // 2)), (w // 2, 0))
        sbs.save(HERE / f"sbs_{ft}_{sid}.png", optimize=True)
        g = np.clip(lb * 0.5, 0, 255).astype(np.uint8)
        ag = np.stack([g, g, g], axis=2)
        ag[ch & skyg] = (255, 255, 255)
        ag[ch & ~skyg] = (255, 0, 0)
        ag[sky & ~ch] = (0, 80, 255)
        Image.fromarray(ag).save(HERE / f"agree_{ft}_{sid}.png", optimize=True)
    (HERE / f"compare_{ft}.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
