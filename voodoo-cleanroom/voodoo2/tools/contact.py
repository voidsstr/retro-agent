#!/usr/bin/env python3
"""contact.py - one contact sheet per v2run results folder, and the frames out.

    python3 contact.py <results/run> [...] [--keep DIR] [--frames 24]

v2run --vmshot writes a PNG of the 86Box display every half second or so; a
run is hundreds of them (89 MB for a morning's runs), too much for a public
repo. This writes <run>/contact.png - up to --frames frames picked evenly,
each labelled with its time - and moves the vm_*.png frames to
--keep/<run name>/ (default ~/.retro-fleet/voodoo2-vm-runs), so the repo
keeps the sheet and results.json and the host keeps every frame.
"""
import argparse
import os
import re
import shutil

from PIL import Image, ImageDraw

KEEP = os.path.expanduser('~/.retro-fleet/voodoo2-vm-runs')


def sheet(run, frames, cols=4, cell=(320, 213)):
    shots = sorted((float(m.group(1)), n) for n in os.listdir(run)
                   for m in [re.match(r'vm_(\d+(?:\.\d+)?)s\.png$', n)] if m)
    if not shots:
        return None, []
    pick = shots if len(shots) <= frames else [shots[round(i * (len(shots) - 1) / (frames - 1))]
                                                for i in range(frames)]
    rows = (len(pick) + cols - 1) // cols
    out = Image.new('RGB', (cols * cell[0], rows * (cell[1] + 14)), (16, 16, 16))
    d = ImageDraw.Draw(out)
    for i, (t, n) in enumerate(pick):
        im = Image.open(os.path.join(run, n)).convert('RGB')
        im.thumbnail(cell)
        x, y = (i % cols) * cell[0], (i // cols) * (cell[1] + 14)
        out.paste(im, (x, y + 14))
        d.text((x + 3, y + 1), f'{t:.1f} s', fill=(200, 255, 200))
    path = os.path.join(run, 'contact.png')
    # 256 colours: enough to see whether a frame rendered, a quarter the bytes
    out.quantize(256, dither=Image.Dither.NONE).save(path, optimize=True)
    return path, [n for _, n in shots]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='+')
    ap.add_argument('--keep', default=KEEP)
    ap.add_argument('--frames', type=int, default=24)
    a = ap.parse_args()
    for run in a.runs:
        run = run.rstrip('/')
        path, names = sheet(run, a.frames)
        if not path:
            print(f'{run}: no frames')
            continue
        dest = os.path.join(a.keep, os.path.basename(run))
        os.makedirs(dest, exist_ok=True)
        for n in names:
            src = os.path.join(run, n)
            shutil.copy2(src, os.path.join(dest, n))
            if os.path.getsize(os.path.join(dest, n)) == os.path.getsize(src):
                os.unlink(src)
        print(f'{run}: {path} ({os.path.getsize(path) // 1024} KB), {len(names)} frame(s) -> {dest}')


if __name__ == '__main__':
    main()
