#!/usr/bin/env python3
"""Compare the two facesky capture runs frame by frame: shots/fs_def_640x480_<i>.png against
shots/fs_face_640x480_<i>.png (i = 0..20, demo1 frames 100, 200, ... 2100).

DOOM 3's demo drifts slightly between runs (the player's hand, particles), so a pixel
difference alone does not mean "face mode drew something". Two numbers are reported per
frame: the share of pixels that differ by more than THRESH levels in any channel, and the
bounding box of the largest connected group of them (8-connected, on a 4x4-downsampled
mask, so drift speckle does not merge into one region). A frame whose largest group is big
and where face is BRIGHTER on average inside it is the candidate for a cube-mapped surface
(sky or a reflection) - the reflection at frame 1500 of the icd094 captures read 33 levels
brighter over x 338-640, y 133-252.

Writes compare.txt and, for every candidate, a side-by-side crop (def | face, brightened
2x) to cand_<n>.png. Usage: python3 compare_facesky.py [shots-dir]
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
THRESH = 8
WAIT = 100


def groups(mask):
    """Connected 8-neighbour groups of a boolean mask: list of (size, y0, x0, y1, x1)."""
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    out = []
    for y in range(h):
        for x in range(w):
            if not mask[y, x] or seen[y, x]:
                continue
            stack = [(y, x)]
            seen[y, x] = True
            n, y0, x0, y1, x1 = 0, y, x, y, x
            while stack:
                cy, cx = stack.pop()
                n += 1
                y0, x0, y1, x1 = min(y0, cy), min(x0, cx), max(y1, cy), max(x1, cx)
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            stack.append((ny, nx))
            out.append((n, y0, x0, y1, x1))
    return sorted(out, reverse=True)


def main():
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "shots"
    lines = [f"facesky compare: threshold {THRESH} levels; frame = demo1 frame; "
             "share = pixels differing; group = largest connected region (full-res box); "
             "dmean = mean(face - def) inside the group, all channels"]
    for n in range(1, 22):
        a, b = shots / f"fs_def_640x480_{n - 1}.png", shots / f"fs_face_640x480_{n - 1}.png"
        if not (a.exists() and b.exists()):
            lines.append(f"frame {n * WAIT:5d}: missing {'def' if not a.exists() else 'face'}")
            continue
        A = np.asarray(Image.open(a).convert("RGB"), dtype=int)
        B = np.asarray(Image.open(b).convert("RGB"), dtype=int)
        d = np.abs(A - B).max(axis=2)
        m = d > THRESH
        share = m.mean() * 100
        h, w = m.shape
        small = m[: h // 4 * 4, : w // 4 * 4].reshape(h // 4, 4, w // 4, 4).any(axis=(1, 3))
        g = groups(small)
        if g:
            size, y0, x0, y1, x1 = g[0]
            box = (x0 * 4, y0 * 4, x1 * 4 + 4, y1 * 4 + 4)
            reg = (B - A)[box[1]:box[3], box[0]:box[2]]
            dmean = reg.mean()
            cand = size * 16 >= 2000 and dmean > 2
            lines.append(f"frame {n * WAIT:5d}: share {share:5.2f} %  group {size * 16:6d} px "
                         f"box {box}  dmean {dmean:+6.1f}{'  CANDIDATE' if cand else ''}")
            if cand:
                ca = Image.fromarray(np.clip(A[box[1]:box[3], box[0]:box[2]] * 2, 0, 255).astype(np.uint8))
                cb = Image.fromarray(np.clip(B[box[1]:box[3], box[0]:box[2]] * 2, 0, 255).astype(np.uint8))
                W = Image.new("RGB", (ca.width * 2 + 8, ca.height), (40, 40, 40))
                W.paste(ca, (0, 0))
                W.paste(cb, (ca.width + 8, 0))
                W.save(HERE / f"cand_{n * WAIT}.png")
        else:
            lines.append(f"frame {n * WAIT:5d}: share {share:5.2f} %  no differing region")
    (HERE / "compare.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
