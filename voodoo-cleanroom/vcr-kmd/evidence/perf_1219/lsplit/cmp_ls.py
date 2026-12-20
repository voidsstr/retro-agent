"""DOOM 3 demo1 frames 300, 600 ... 2100 on .124 with RETROGL_LIGHTSPLIT=0 (0.1.99's vertex mode)
and =1 (the cut) against the llvmpipe reference (perf_1217/d3ref/ref: ref_640x480_<i> is frame
(i+1)*100, so shot k = frame 300(k+1) = ref 3k+2). Per frame:
  |ls0-ref|, |ls1-ref|  mean absolute difference over the whole frame (levels, RGB mean);
  lit 0, lit 1          sum(shot) / sum(reference) over the reference's lit pixels (luma >= 32):
                        how bright the lit areas come out, 1.0 = the reference;
  nearer 1 / nearer 0   share of pixels where one arm is nearer the reference by more than 8;
  changed               share of pixels the switch changed by more than 8;
  specks                pixels the switch changed by more than 48 whose eight neighbours it changed
                        by less than 8 - a lone pixel, the signature of a piece's coverage sliver.
Run-to-run drift between two runs of one build is not zero on this box (perf_1217/d3ref section 2),
so a few lone pixels are expected either way; read the frames as well as the numbers.
Usage: cmp_ls.py <shots dir> <reference dir> [<tag 0> <tag 1> [<sheet prefix> [<caption 0> <caption 1>]]]
  (tags default ls0 ls1 - revision 1's run; revision 2's are ls2_0 ls2_1, sheets cmp2_; the
  captions default to the switch's two values - give them when the two tags are not 0 and 1,
  e.g. revision 3 against revision 4, both with the switch on)"""
import sys
from pathlib import Path
from PIL import Image
import numpy as np

S, REF = Path(sys.argv[1]), Path(sys.argv[2])
T0, T1 = (sys.argv[3], sys.argv[4]) if len(sys.argv) > 4 else ("ls0", "ls1")
SP = sys.argv[5] if len(sys.argv) > 5 else "cmp_"
C0, C1 = ((sys.argv[6], sys.argv[7]) if len(sys.argv) > 7
          else ("RETROGL_LIGHTSPLIT=0 (0.1.99)", "RETROGL_LIGHTSPLIT=1"))
ld = lambda p: np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)
luma = lambda a: a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114
print(f"{'frame':>5s} {'|ls0-ref|':>9s} {'|ls1-ref|':>9s} {'lit 0':>6s} {'lit 1':>6s} "
      f"{'nearer 1':>8s} {'nearer 0':>8s} {'changed':>8s} {'specks':>6s}")
tot = np.zeros(6)
for k in range(7):
    p0, p1, pr = S / f"{T0}_640x480_{k}.png", S / f"{T1}_640x480_{k}.png", REF / f"ref_640x480_{3 * k + 2}.png"
    if not (p0.exists() and p1.exists() and pr.exists()):
        print(f"{300 * (k + 1):5d}  (missing: {[str(p.name) for p in (p0, p1, pr) if not p.exists()]})")
        continue
    a0, a1, r = ld(p0), ld(p1), ld(pr)
    e0, e1 = np.abs(a0 - r).mean(axis=2), np.abs(a1 - r).mean(axis=2)
    lit = luma(r) >= 32
    l0 = luma(a0)[lit].sum() / max(luma(r)[lit].sum(), 1)
    l1 = luma(a1)[lit].sum() / max(luma(r)[lit].sum(), 1)
    d = np.abs(a1 - a0).max(axis=2)
    big = d > 48
    pad = np.pad(d, 1, mode="edge")
    neigh = np.max([pad[1 + dy:1 + dy + d.shape[0], 1 + dx:1 + dx + d.shape[1]]
                    for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0)], axis=0)
    specks = int((big & (neigh < 8)).sum())
    row = (e0.mean(), e1.mean(), l0, l1, ((e0 - e1) > 8).mean() * 100, ((e1 - e0) > 8).mean() * 100,
           (d > 8).mean() * 100, specks)
    tot += np.array(row[:6])
    print(f"{300 * (k + 1):5d} {row[0]:9.2f} {row[1]:9.2f} {row[2]:6.3f} {row[3]:6.3f} "
          f"{row[4]:7.2f}% {row[5]:7.2f}% {row[6]:7.2f}% {row[7]:6d}")

# the picture: ls0 | ls1 | reference | |ls1 - ls0| x4, one sheet per frame, in sheets/
from PIL import ImageDraw
OUT = S.parent / "sheets"
OUT.mkdir(exist_ok=True)
for k in range(7):
    p0, p1, pr = S / f"{T0}_640x480_{k}.png", S / f"{T1}_640x480_{k}.png", REF / f"ref_640x480_{3 * k + 2}.png"
    if not (p0.exists() and p1.exists() and pr.exists()):
        continue
    a0, a1, r = ld(p0), ld(p1), ld(pr)
    d = np.clip(np.abs(a1 - a0) * 4, 0, 255)
    W, H = 640, 480
    sheet = Image.new("RGB", (2 * W + 10, 2 * H + 40), (255, 255, 255))
    dr = ImageDraw.Draw(sheet)
    for j, (n, im) in enumerate([(C0, a0), (C1, a1),
                                 ("llvmpipe reference", r), ("|1 - 0| x4", d)]):
        x, y = (j % 2) * (W + 10), (j // 2) * (H + 20)
        sheet.paste(Image.fromarray(im.astype(np.uint8)), (x, y + 18))
        dr.text((x + 4, y + 3), f"{n} - demo1 frame {300 * (k + 1)}", fill=(0, 0, 0))
    sheet.save(OUT / f"{SP}{300 * (k + 1)}.png", optimize=True)
print(f"sheets: {OUT}")
