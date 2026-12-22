#!/usr/bin/env python3
"""q2diff.py - WHERE two arms' frames differ, drawn so a person can look (2026-12-22).

cmp_tl.py (perf_1220/trilist/gate) gives the verdict: does the switch move any pixel beyond the
runs' own spread. For the 094k gate a difference in Quake II is EXPECTED wherever H9 bit - a 32-bit
lightmap row of two texels whose second texel 094i never sent - so the question after a CHANGED
verdict is whether the changed pixels are that and nothing else: small, on lightmapped walls, few.
This draws them. Reads PNGs only; talks to nothing.

Per frame (a PNG with the same path under every run directory):
  unstable  pixels where two runs of ONE arm differ (any channel) - drift, not the switch
  changed   pixels where a run of one arm differs from a run of the other (any channel), counted
            only where every run of each arm agrees with its own arm (stable): the switch's pixels
  strong    the changed pixels whose largest channel moved more than --thresh levels
Writes <out>/<frame>_diff.png (the second arm's first run at 35 % brightness, changed pixels
magenta, unstable ones yellow) and <out>/<frame>_tiles.png (the 6 busiest 16x16 tiles, each a
32x32 neighbourhood at 4x: first arm | second arm | |difference| x 8). Exit 0 when every frame
was read (a difference is a finding, not an error); 2 when a frame is missing in a run.

  q2diff.py --arm i shots_q2_i1 shots_q2_i2 shots_q2_i3 --arm k shots_q2_k1 shots_q2_k2 shots_q2_k3 \\
            --out q2diff
"""
import argparse, itertools, sys
from pathlib import Path

import numpy as np
from PIL import Image

TILE = 16


def frames(run):
    p = Path(run)
    return {str(f.relative_to(p)): f for f in sorted(p.rglob("*.png"))} if p.is_dir() else {}


def load(f):
    return np.asarray(Image.open(f).convert("RGB"), dtype=np.int16)


def neq(a, b):
    return (a != b).any(axis=2)


def tiles_of(mask):
    h, w = mask.shape
    th, tw = (h + TILE - 1) // TILE, (w + TILE - 1) // TILE
    m = np.zeros((th * TILE, tw * TILE), bool)
    m[:h, :w] = mask
    counts = m.reshape(th, TILE, tw, TILE).sum(axis=(1, 3))
    order = np.argsort(counts, axis=None)[::-1]
    return [(int(i // tw), int(i % tw), int(counts.flat[i])) for i in order if counts.flat[i] > 0]


def crop(img, ty, tx, span=32):
    h, w = img.shape[:2]
    cy, cx = ty * TILE + TILE // 2, tx * TILE + TILE // 2
    y0, x0 = max(0, min(h - span, cy - span // 2)), max(0, min(w - span, cx - span // 2))
    return img[y0:y0 + span, x0:x0 + span]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arm", nargs="+", action="append", required=True, metavar=("NAME", "RUN"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--thresh", type=int, default=8)
    a = ap.parse_args(argv)
    if len(a.arm) != 2 or any(len(x) < 2 for x in a.arm):
        ap.error("two --arm, each a name and at least one run")
    (na, *ra), (nb, *rb) = a.arm
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fa, fb = [frames(r) for r in ra], [frames(r) for r in rb]
    keys = sorted(set().union(*(f.keys() for f in fa + fb)))
    if not keys:
        print("!!! no PNG in any run")
        return 2
    rc = 0
    print(f"arms: {na} x{len(ra)}, {nb} x{len(rb)}; strong = a channel moved more than {a.thresh} levels")
    for k in keys:
        if any(k not in f for f in fa + fb):
            print(f"{k}: !!! missing in {sum(k not in f for f in fa)} {na} run(s), "
                  f"{sum(k not in f for f in fb)} {nb} run(s)")
            rc = 2
            continue
        A, B = [load(f[k]) for f in fa], [load(f[k]) for f in fb]
        if len({x.shape for x in A + B}) != 1:
            print(f"{k}: !!! the runs are not one size: {sorted({x.shape for x in A + B})}")
            rc = 2
            continue
        unstable = np.zeros(A[0].shape[:2], bool)
        for arm in (A, B):
            for x, y in itertools.combinations(arm, 2):
                unstable |= neq(x, y)
        cross_any = np.zeros_like(unstable)
        strong = np.zeros_like(unstable)
        for x, y in itertools.product(A, B):
            d = np.abs(x - y).max(axis=2)
            cross_any |= d > 0
            strong |= d > a.thresh
        changed = cross_any & ~unstable
        n, ns, nu = int(changed.sum()), int((strong & ~unstable).sum()), int(unstable.sum())
        tl = tiles_of(changed)
        stem = Path(k).with_suffix("").as_posix().replace("/", "_")
        if n:
            ys, xs = np.nonzero(changed)
            box = f"x {xs.min()}..{xs.max()}, y {ys.min()}..{ys.max()}"
            verdict = (f"CHANGED: {n} px ({100.0 * n / changed.size:.4f} %), {ns} strong, in {len(tl)} "
                       f"{TILE}x{TILE} tile(s), box {box}")
        else:
            verdict = "no pixel differs across the arms where the runs agree"
        print(f"{k}: {verdict}; unstable (runs of one arm disagree) {nu} px")
        for ty, tx, c in tl[:12]:
            print(f"    tile x {tx * TILE}..{tx * TILE + TILE - 1}, y {ty * TILE}..{ty * TILE + TILE - 1}: {c} px")
        if len(tl) > 12:
            print(f"    ... {len(tl) - 12} more tile(s)")
        # pictures: always the overview; the tiles only when something changed
        base = (B[0].astype(np.float32) * 0.35).astype(np.uint8)
        base[unstable] = (255, 255, 0)
        base[changed] = (255, 0, 255)
        Image.fromarray(base).save(out / f"{stem}_diff.png")
        if tl:
            rows = []
            for ty, tx, _ in tl[:6]:
                ca, cb = crop(A[0], ty, tx), crop(B[0], ty, tx)
                cd = np.clip(np.abs(ca - cb) * 8, 0, 255)
                row = np.concatenate([ca, np.full((ca.shape[0], 2, 3), 255), cb,
                                      np.full((ca.shape[0], 2, 3), 255), cd], axis=1)
                rows.append(row)
                rows.append(np.full((2, row.shape[1], 3), 255))
            sheet = np.concatenate(rows, axis=0).astype(np.uint8)
            Image.fromarray(sheet).resize((sheet.shape[1] * 4, sheet.shape[0] * 4), Image.NEAREST) \
                .save(out / f"{stem}_tiles.png")
        print(f"    -> {out / (stem + '_diff.png')}" + (f", {out / (stem + '_tiles.png')}" if tl else ""))
    return rc


if __name__ == "__main__":
    sys.exit(main())
