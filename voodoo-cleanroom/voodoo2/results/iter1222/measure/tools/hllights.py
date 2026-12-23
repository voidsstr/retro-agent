"""hllights.py RESULTS_DIR ref=DIR B=DIR A=DIR other=DIR [label=...] > out.json

iter1222 copy of dither1222/measure/tools/hllights.py with the four frame sets given on the
command line instead of fixed (each DIR relative to RESULTS_DIR, which is
voodoo-cleanroom/voodoo2/results). The computation is unchanged:

- ref    the 3dfx run every difference is taken against;
- B      the run under test (here the candidate glide2x 593e9493);
- A      the comparison build (here f469ceea, the deployed build, from the dither campaign);
- other  another 3dfx run (3dfx's own run-to-run floor).

A pixel counts when any channel differs from ref by more than 8 (of 255), as in q1shots.py.
Three outputs:
- tiles: over all 24 frames, B's pixels inside 16x16 tiles where A and other have none
  ("B only"), and A's inside tiles where B and other have none ("A only");
- parts: frames 419-421 split into the right edge (x 608-639), the second ceiling-light glow
  (x 368-399, y 80-111), the lit spot low in the frame (x 384-399, y 416-447) and the rest,
  each counted for B, A and other, with B's > 8 pixels split by the sign of their green
  difference (B_G_brighter / B_G_darker);
- lights: per light and frame, B's > 8 pixels by sign per channel, its largest gap, the mean
  of B and of ref over those pixels, and the mean difference from ref over the whole box for
  B, A and other; the 359-361 light at x 384-399, y 128-143.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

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


def main(res, sets, label):
    res = Path(res)

    def load(k, f):
        im = Image.open(res / sets[k] / ("shot_%04d.png" % f)).convert("RGB")
        assert im.size == (640, 480), (k, f)
        return np.asarray(im, dtype=np.int16)

    out = {"label": label, "sets": sets,
           "metric": "any channel differs from ref by more than 8", "tiles": {},
           "parts": {}, "lights": {}, "whole_frame_gt8": {}}
    b_only = a_only = 0
    per_frame = {}
    for f in FRAMES:
        ref = load("ref", f)
        img = {k: load(k, f) for k in ("B", "A", "other")}
        m = {k: (np.abs(v - ref) > 8).any(axis=2) for k, v in img.items()}
        out["whole_frame_gt8"][str(f)] = {k: int(v.sum()) for k, v in m.items()}
        t = {k: v.reshape(480 // T, T, 640 // T, T).sum(axis=(1, 3)) for k, v in m.items()}
        bo = int(t["B"][(t["A"] == 0) & (t["other"] == 0)].sum())
        ao = int(t["A"][(t["B"] == 0) & (t["other"] == 0)].sum())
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
                     "other": int(m["other"][y0:y1, x0:x1].sum()),
                     "B_maxgap": int(np.abs(d).max()),
                     "B_darker_RGB": [int((d[..., c] < -8).sum()) for c in range(3)],
                     "B_brighter_RGB": [int((d[..., c] > 8).sum()) for c in range(3)]}
            entry["box_mean_diff_RGB"] = {
                k: [round(float((img[k][y0:y1, x0:x1] - r)[..., c].mean()), 2) for c in range(3)]
                for k in ("B", "A", "other")}
            if mb.any():
                entry["B_mean_RGB"] = [round(float(img["B"][y0:y1, x0:x1][..., c][mb].mean()), 1)
                                       for c in range(3)]
                entry["ref_mean_RGB"] = [round(float(r[..., c][mb].mean()), 1) for c in range(3)]
            out["lights"].setdefault(name, {})[str(f)] = entry
    out["tiles"] = {"B_only": b_only, "A_only": a_only,
                    "per_frame": {str(k): v for k, v in per_frame.items()}}
    json.dump(out, sys.stdout, indent=1)
    sys.stdout.write("\n")


if __name__ == "__main__":
    kv = dict(a.split("=", 1) for a in sys.argv[2:])
    label = kv.pop("label", "")
    missing = {"ref", "B", "A", "other"} - set(kv)
    if missing:
        raise SystemExit("hllights.py RESULTS_DIR ref=DIR B=DIR A=DIR other=DIR - missing %s" % sorted(missing))
    main(sys.argv[1], kv, label)
