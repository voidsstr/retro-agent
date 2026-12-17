"""d3sky's five viewpoints: the V5 shots (ICD 0.1.95, skip and face) against the llvmpipe reference.
The reference is the X display (the game windowed, r_frontBuffer 0 - see README), cropped to the
1024x768 client area; for each viewpoint the capture nearest the face shot is the reference.
Prints, per viewpoint: the mean |V5 - reference| over the frame, and over the 'sky' - the pixels
where face and skip differ by more than 8 levels (what face mode adds); writes ref_<spot>.png and
cmp_<spot>.png (skip | face | reference, half size).
Usage: cmp_spots.py <d3sky shots dir> <captures dir> <out dir>"""
import sys, glob
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np
D, CAP, OUT = (Path(a) for a in sys.argv[1:4])
box = (7, 45, 1031, 813)
caps = sorted(glob.glob(str(CAP / "x_*.png")))
frames = [Image.open(p).convert("RGB").crop(box) for p in caps]
arr = [np.asarray(f, dtype=np.float32) for f in frames]
ld = lambda p: np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)
print(f"{'viewpoint':17s} capture  {'|skip-ref|':>10s} {'|face-ref|':>10s}   sky px  {'sky |skip-ref|':>14s} {'sky |face-ref|':>14s}")
for spot in ("hell1_a", "hell1_b", "commoutside_a", "mc_underground_a", "delta1_a"):
    # skip95 never reached delta1 (the arm ended after mc_underground); its retest skip95d1 did
    sp = D / f"skip95_{spot}.png"
    if not sp.exists(): sp = D / f"skip95d1_{spot}.png"
    s, f = ld(sp), ld(D / f"face95_{spot}.png")
    d = [np.abs(x - f).mean() for x in arr]; k = int(np.argmin(d)); r = arr[k]
    frames[k].save(OUT / f"ref_{spot}.png", optimize=True)
    sky = np.abs(f - s).max(axis=2) > 8
    es, ef = np.abs(s - r).mean(axis=2), np.abs(f - r).mean(axis=2)
    print(f"{spot:17s} x_{k:03d}   {es.mean():10.2f} {ef.mean():10.2f}  {sky.mean()*100:6.1f} %  {es[sky].mean():14.2f} {ef[sky].mean():14.2f}")
    W, H = 512, 384
    sheet = Image.new("RGB", (3 * W + 20, H + 18), (255, 255, 255)); dr = ImageDraw.Draw(sheet)
    for j, (n, im) in enumerate([("V5 ICD 0.1.95 skip", s), ("V5 ICD 0.1.95 face", f), ("llvmpipe reference", r)]):
        sheet.paste(Image.fromarray(im.astype(np.uint8)).resize((W, H)), (j * (W + 10), 18))
        dr.text((j * (W + 10) + 4, 3), f"{n} - {spot}", fill=(0, 0, 0))
    sheet.save(OUT / f"cmp_{spot}.png", optimize=True)
