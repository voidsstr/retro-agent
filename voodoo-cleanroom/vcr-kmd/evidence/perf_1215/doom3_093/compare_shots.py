#!/usr/bin/env python3
"""Compare the matched-frame captures of doom3_093/shots (d3shots_093.py) pair by pair: identical
pixels, differing pixels, the largest channel difference and the PSNR, and an amplified difference
image (x8) per pair in shots/diff_<a>_vs_<b>_<n>.png. The same `wait` points give the same demo frames
on every run, so an exact change (compaction) must read IDENTICAL and a feature (bump mapping) shows
where it acts. The 0.1.92 captures (../doom3/shots, DOOM3_V5.exe) are compared too.

  python3 compare_shots.py
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent / "shots"
OLD = Path(__file__).resolve().parent.parent / "doom3" / "shots"


def load(p):
    return np.asarray(Image.open(p).convert("RGB"), dtype=np.int16)


def compare(a, b, tag):
    x, y = load(a), load(b)
    if x.shape != y.shape:
        return f"{tag}: sizes differ {x.shape} vs {y.shape}"
    d = np.abs(x - y)
    diff_px = int((d.max(axis=2) > 0).sum())
    mse = float((d.astype(np.float64) ** 2).mean())
    psnr = "inf" if mse == 0 else f"{10 * math.log10(255 ** 2 / mse):.1f} dB"
    Image.fromarray(np.clip(d * 8, 0, 255).astype(np.uint8)).save(HERE / f"diff_{tag}.png")
    return (f"{tag}: {'IDENTICAL' if diff_px == 0 else f'{diff_px} px differ'} "
            f"({100.0 * diff_px / (x.shape[0] * x.shape[1]):.2f} %), max {int(d.max())}, PSNR {psnr}")


def main():
    pairs = [("r5_bump", "r5_bump_nocompact"), ("r5_bump", "r5_skip")]
    for a, b in pairs:
        for n in range(3):
            pa, pb = HERE / f"{a}_640x480_{n}.png", HERE / f"{b}_640x480_{n}.png"
            if pa.exists() and pb.exists():
                print(compare(pa, pb, f"{a}_vs_{b}_{n}"))
    for n in range(3):
        pa, pb = HERE / f"r5_skip_640x480_{n}.png", OLD / f"doom3v5_640x480_shot0000{n + 1}.png"
        if pa.exists() and pb.exists():
            print(compare(pa, pb, f"r5_skip_vs_0192v5_{n}"))


if __name__ == "__main__":
    main()
