#!/usr/bin/env python3
"""tl_sheet.py - look at a frame cmp_tl.py calls "beyond spread" (2026-12-20).

Prints the share of pixels changed by more than 8 levels for every pair of the six runs
(off1-3, on1-3), and writes a contact sheet: the off runs, the on runs, then the changed
pixels (magenta) of the worst cross-arm pair and of the worst same-arm pair.

  tl_sheet.py shots_d3 4 look_d3_f4.png      # shots_d3/<run>_640x480_4.png
"""
import itertools
import sys

import numpy as np
from PIL import Image, ImageDraw

RUNS = ['off1', 'off2', 'off3', 'on1', 'on2', 'on3']
THRESH = 8


def arm(run):
    return run.rstrip('0123456789')


def main(shots, frame, out):
    ims = {r: np.asarray(Image.open('%s/%s_640x480_%s.png' % (shots, r, frame)).convert('RGB'),
                         dtype=np.int16) for r in RUNS}
    share = {}
    for a, b in itertools.combinations(RUNS, 2):
        share[(a, b)] = float((np.abs(ims[a] - ims[b]).max(axis=2) > THRESH).mean())
    for (a, b), v in sorted(share.items(), key=lambda kv: -kv[1]):
        print('%s-%s %.3f%%' % (a, b, 100 * v))
    cross = max((p for p in share if arm(p[0]) != arm(p[1])), key=share.get)
    same = max((p for p in share if arm(p[0]) == arm(p[1])), key=share.get)

    def changed(a, b):
        d = np.abs(ims[a] - ims[b]).max(axis=2) > THRESH
        img = (ims[a] // 3).astype(np.uint8)
        img[d] = [255, 0, 255]
        return Image.fromarray(img)

    w, h = 320, 240
    sheet = Image.new('RGB', (3 * w, 3 * h + 60), (0, 0, 0))
    dr = ImageDraw.Draw(sheet)
    for i, r in enumerate(RUNS):
        x, y = (i % 3) * w, (i // 3) * (h + 20)
        sheet.paste(Image.fromarray(ims[r].astype(np.uint8)).resize((w, h)), (x, y))
        dr.text((x + 4, y + 2), r, fill=(255, 255, 0))
    for col, (label, (a, b)) in enumerate((('cross', cross), ('same', same))):
        sheet.paste(changed(a, b).resize((w, h)), (col * w, 2 * h + 40))
        dr.text((col * w + 4, 2 * h + 42), '%s %s-%s %.1f%%' % (label, a, b, 100 * share[(a, b)]),
                fill=(255, 255, 0))
    sheet.save(out)
    print('worst cross', cross, 'worst same', same)


if __name__ == '__main__':
    main(*sys.argv[1:4])
