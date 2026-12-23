"""hllights.py RESULTS_DIR > hl_b_only_lights.json

Where the candidate (B, f469ceea) departs from 3dfx's Glide in Half-Life where neither our
deployed build (A, 79b8644c) nor 3dfx's own other run does. RESULTS_DIR is
voodoo-cleanroom/voodoo2/results. Every frame read is committed:
- 3dfx 18:31  dither1222/measure/hl/batch_20261222-183127_d22hl/20261222-183127_Sa (the reference)
- B           dither1222/measure/hl/batch_20261222-183911_d22hl2/20261222-183911_Sc
- A           hl1222/batch_20261222-143354_h2/20261222-145408_Sc
- 3dfx 13:44  hl1222/batch_20261222-134449_s2vp/20261222-134449_Sa

A pixel counts when any channel differs from 3dfx 18:31 by more than 8 (of 255), as in
q1shots.py. Three outputs:
- tiles: over all 24 frames, B's pixels inside 16x16 tiles where A and 3dfx 13:44 have none
  ("B only"), and A's inside tiles where B and 3dfx 13:44 have none ("A only");
- parts: frames 419-421 split into the right edge (x 608-639), the second ceiling-light glow
  (x 368-399, y 80-111), the lit spot low in the frame (x 384-399, y 416-447) and the rest,
  each counted for B, A and 3dfx 13:44, with B's > 8 pixels split by the sign of their green
  difference (B_G_brighter / B_G_darker: green more than 8 above / below 3dfx 18:31);
- lights: per light and frame, B's > 8 pixels by sign per channel, its largest gap, the mean
  of B and of 3dfx 18:31 over those pixels, and the mean difference from 3dfx 18:31 over the
  whole box for B, A and 3dfx 13:44 (which way the box went, not just how many pixels); the
  359-361 light at x 384-399, y 128-143.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

SETS = {
    "3dfx1831": "dither1222/measure/hl/batch_20261222-183127_d22hl/20261222-183127_Sa",
    "B": "dither1222/measure/hl/batch_20261222-183911_d22hl2/20261222-183911_Sc",
    "A": "hl1222/batch_20261222-143354_h2/20261222-145408_Sc",
    "3dfx1344": "hl1222/batch_20261222-134449_s2vp/20261222-134449_Sa",
}
FRAMES = [119, 120, 121, 179, 180, 181, 359, 360, 361, 419, 420, 421, 539, 540, 541,
          599, 600, 601, 719, 720, 721, 899, 900, 901]
PARTS = [("right_edge", (608, 0, 640, 480)),
         ("ceiling_light", (368, 80, 400, 112)),
         ("lit_spot", (384, 416, 400, 448))]
LIGHTS = {419: ("ceiling_light", "lit_spot"), 420: ("ceiling_light", "lit_spot"),
          421: ("ceiling_light", "lit_spot"), 359: ("light_y128",), 360: ("light_y128",),
          361: ("light_y128",)}
BOXES = dict(PARTS, light_y128=(384, 128, 400, 144))
T = 16


def main(res):
    res = Path(res)

    def load(k, f):
        im = Image.open(res / SETS[k] / ("shot_%04d.png" % f)).convert("RGB")
        assert im.size == (640, 480), (k, f)
        return np.asarray(im, dtype=np.int16)

    out = {"metric": "any channel differs from 3dfx 18:31 by more than 8", "tiles": {},
           "parts": {}, "lights": {}}
    b_only = a_only = 0
    per_frame = {}
    for f in FRAMES:
        ref = load("3dfx1831", f)
        img = {k: load(k, f) for k in ("B", "A", "3dfx1344")}
        m = {k: (np.abs(v - ref) > 8).any(axis=2) for k, v in img.items()}
        t = {k: v.reshape(480 // T, T, 640 // T, T).sum(axis=(1, 3)) for k, v in m.items()}
        bo = int(t["B"][(t["A"] == 0) & (t["3dfx1344"] == 0)].sum())
        ao = int(t["A"][(t["B"] == 0) & (t["3dfx1344"] == 0)].sum())
        b_only += bo
        a_only += ao
        per_frame[f] = {"B_only": bo, "A_only": ao}
        if f in (419, 420, 421):
            used = np.zeros((480, 640), bool)
            parts = {}
            dg = (img["B"] - ref)[..., 1]

            def count(sel):
                c = {k: int((m[k] & sel).sum()) for k in m}
                c["B_G_brighter"] = int((dg[m["B"] & sel] > 8).sum())
                c["B_G_darker"] = int((dg[m["B"] & sel] < -8).sum())
                return c
            for name, (x0, y0, x1, y1) in PARTS:
                sel = np.zeros((480, 640), bool)
                sel[y0:y1, x0:x1] = True
                sel &= ~used
                used |= sel
                parts[name] = count(sel)
            parts["rest"] = count(~used)
            parts["frame"] = count(np.ones((480, 640), bool))
            out["parts"][str(f)] = parts
        for name in LIGHTS.get(f, ()):
            x0, y0, x1, y1 = BOXES[name]
            r = ref[y0:y1, x0:x1]
            d = img["B"][y0:y1, x0:x1] - r
            mb = (np.abs(d) > 8).any(axis=2)
            entry = {"B": int(mb.sum()),
                     "A": int(m["A"][y0:y1, x0:x1].sum()),
                     "3dfx1344": int(m["3dfx1344"][y0:y1, x0:x1].sum()),
                     "B_maxgap": int(np.abs(d).max()),
                     "B_darker_RGB": [int((d[..., c] < -8).sum()) for c in range(3)],
                     "B_brighter_RGB": [int((d[..., c] > 8).sum()) for c in range(3)]}
            entry["box_mean_diff_RGB"] = {
                k: [round(float((img[k][y0:y1, x0:x1] - r)[..., c].mean()), 2) for c in range(3)]
                for k in ("B", "A", "3dfx1344")}
            if mb.any():
                entry["B_mean_RGB"] = [round(float(img["B"][y0:y1, x0:x1][..., c][mb].mean()), 1)
                                       for c in range(3)]
                entry["3dfx1831_mean_RGB"] = [round(float(r[..., c][mb].mean()), 1) for c in range(3)]
            out["lights"].setdefault(name, {})[str(f)] = entry
    out["tiles"] = {"B_only": b_only, "A_only": a_only,
                    "per_frame": {str(k): v for k, v in per_frame.items()}}
    json.dump(out, sys.stdout, indent=1)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main(sys.argv[1])
