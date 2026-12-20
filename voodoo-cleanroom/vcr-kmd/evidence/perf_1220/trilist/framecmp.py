#!/usr/bin/env python3
"""Compare two trishot.py labels frame against frame, over the rows each label's own captures agree on.

trishot.py takes two fbshot --clut captures (fb1.png, fb2.png) of one frozen frame. A row that differs
between a label's own two captures is a flip race, not a rendering difference, so it is left out. Every
other row is compared between the two labels: the result is the number of pixels that differ there, the
number of rows compared, and the first few differing rows.

    framecmp.py <shots dir> <label A> <label B> [...more pairs as A B]
"""
import sys
from pathlib import Path
from PIL import Image, ImageChops


def stable_rows(d):
    a = Image.open(d / "fb1.png").convert("RGB")
    b = Image.open(d / "fb2.png").convert("RGB")
    if a.size != b.size:
        raise SystemExit(f"{d}: fb1 {a.size} and fb2 {b.size} differ in size")
    w, h = a.size
    diff = ImageChops.difference(a, b).convert("L")
    rows = set()
    for y in range(h):
        if diff.crop((0, y, w, y + 1)).getbbox() is None:
            rows.add(y)
    return a, rows


def compare(root, la, lb):
    ia, ra = stable_rows(root / la)
    ib, rb = stable_rows(root / lb)
    if ia.size != ib.size:
        return f"{la} vs {lb}: sizes differ {ia.size} {ib.size}"
    w, h = ia.size
    rows = sorted(ra & rb)
    pa, pb = ia.load(), ib.load()
    bad_px, bad_rows = 0, []
    for y in rows:
        n = sum(1 for x in range(w) if pa[x, y] != pb[x, y])
        if n:
            bad_px += n
            bad_rows.append(y)
    head = ", ".join(str(y) for y in bad_rows[:8])
    return (f"{la} vs {lb}: {bad_px} pixel(s) differ in {len(bad_rows)} of {len(rows)} rows compared "
            f"({w}x{h}; {h - len(ra)} and {h - len(rb)} rows left out as flip races)"
            + (f"; first rows {head}" if bad_rows else ""))


def main(argv):
    if len(argv) < 4 or len(argv) % 2:
        raise SystemExit(__doc__)
    root = Path(argv[1])
    for la, lb in zip(argv[2::2], argv[3::2]):
        print(compare(root, la, lb))


if __name__ == "__main__":
    main(sys.argv)
