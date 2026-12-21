#!/usr/bin/env python3
"""trpsnr.py - how close each 16-bit-texture frame is to the 32-bit-texture frame (texround gate, 2026-12-21).

trishot.py takes two `vcrctl fbshot --clut` captures (fb1.png, fb2.png) of one frozen Quake III frame per
label. A row that differs between a label's own two captures is a flip race, so only the rows that ALL the
labels being compared hold steady are used (as framecmp.py does). For each depth:

  ref = r_texturebits 32 (ARGB8888 textures: no 16-bit packing), on = r_texturebits 16 with RETROGL_TEXROUND
  on (the default), off = r_texturebits 16 with RETROGL_TEXROUND=0 (Mesa's truncating packers)

it prints PSNR(on, ref) and PSNR(off, ref) over those rows, the per-channel mean error against ref (the
truncation's dark bias shows as a negative mean), and how many pixels on and off differ (0 = the switch did
nothing: the textures never reached a 16-bit packer).

    trpsnr.py <shots dir> <depth> [<depth> ...]      labels t<depth>_ref, t<depth>_on, t<depth>_off
"""
import math
import sys
from pathlib import Path
from PIL import Image, ImageChops


def stable(d):
    a = Image.open(d / "fb1.png").convert("RGB")
    b = Image.open(d / "fb2.png").convert("RGB")
    if a.size != b.size:
        raise SystemExit(f"{d}: fb1 {a.size} and fb2 {b.size} differ in size")
    w, h = a.size
    diff = ImageChops.difference(a, b).convert("L")
    return a, {y for y in range(h) if diff.crop((0, y, w, y + 1)).getbbox() is None}


def stats(img, ref, rows):
    w = img.size[0]
    p, q = img.load(), ref.load()
    se, n, mean = 0, 0, [0, 0, 0]
    for y in rows:
        for x in range(w):
            a, b = p[x, y], q[x, y]
            for c in range(3):
                d = a[c] - b[c]
                se += d * d
                mean[c] += d
            n += 1
    mse = se / (3 * n) if n else float("nan")
    psnr = float("inf") if mse == 0 else 10 * math.log10(255 * 255 / mse)
    return psnr, [m / n for m in mean] if n else mean, n


def main(root, depths):
    rc = 0
    for dep in depths:
        labels = {k: root / f"t{dep}_{k}" for k in ("ref", "on", "off")}
        missing = [str(p) for p in labels.values() if not (p / "fb1.png").is_file()]
        if missing:
            print(f"depth {dep}: MISSING {missing}")
            rc = 1
            continue
        imgs, rows = {}, None
        for k, p in labels.items():
            imgs[k], r = stable(p)
            rows = r if rows is None else rows & r
        rows = sorted(rows)
        h = imgs["ref"].size[1]
        if len(rows) < h // 2:
            print(f"depth {dep}: only {len(rows)} of {h} rows steady in all three - NOT JUDGED")
            rc = 1
            continue
        pon, mon, n = stats(imgs["on"], imgs["ref"], rows)
        poff, moff, _ = stats(imgs["off"], imgs["ref"], rows)
        w = imgs["on"].size[0]
        po, pf = imgs["on"].load(), imgs["off"].load()
        differ = sum(1 for y in rows for x in range(w) if po[x, y] != pf[x, y])
        print(f"depth {dep}: {len(rows)}/{h} rows, {n} px compared")
        print(f"  on  vs ref: PSNR {pon:6.2f} dB, mean error R/G/B {mon[0]:+.3f} {mon[1]:+.3f} {mon[2]:+.3f}")
        print(f"  off vs ref: PSNR {poff:6.2f} dB, mean error R/G/B {moff[0]:+.3f} {moff[1]:+.3f} {moff[2]:+.3f}")
        print(f"  on and off differ in {differ} px ({100.0 * differ / max(n, 1):.2f} %)"
              + ("  - THE SWITCH CHANGED NOTHING" if differ == 0 else ""))
        verdict = "on is closer to the 8888 frame" if pon > poff else "on is NOT closer to the 8888 frame"
        print(f"  verdict: {verdict} ({pon - poff:+.2f} dB)")
        if differ == 0 or pon <= poff:
            rc = 1
    return rc


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    sys.exit(main(Path(sys.argv[1]), sys.argv[2:]))
