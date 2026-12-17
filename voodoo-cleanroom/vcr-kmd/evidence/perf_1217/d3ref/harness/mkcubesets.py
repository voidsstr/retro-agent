#!/usr/bin/env python3
"""The cube sets d3ref renders DOOM 3 with: every face of env/gen1, env/gen2 (64x64) and env/bland
(256x256) - the cube maps of demo1's glass - replaced, so a frame shows which face and which texel a
reflection samples. Each set is written twice: as loose files <out>/<set>/env/*.tga for the
reference harness (run_ref.sh ENVSET=<set>; there the save path is its own folder, searched first)
and as <out>/zz<set>.pk4 for the box (d3shots_cubesets.py --pk4; there base and save path are the
same folder, and only a pk4 that sorts after pak000 is searched before it).
  faceid  one solid colour per face: +X red, -X cyan, +Y green, -Y magenta, +Z blue, -Z yellow
  uvid    R = s (0..255 left to right), G = t (0..255 top to bottom), B = 51 x the face index
          (+X 0, -X 1, +Y 2, -Y 3, +Z 4, -Z 5)
  uvidsw  uvid with R and G swapped (R = t, G = s): whether an offset follows the colour channel
          (texture storage) or the axis (coordinates)
  black   every face black: DOOM 3's glass adds src x dst_alpha, so <set> - black is the
          reflection alone
  white   every face white: (uvid - black) / (white - black) = (s, t, face / 5) wherever the
          frame is not clipped at 255
Usage: mkcubesets.py <out dir>"""
import io, sys, zipfile
from pathlib import Path
import numpy as np
from PIL import Image

FACES = ["px", "nx", "py", "ny", "pz", "nz"]
SIZES = {"gen1": 64, "gen2": 64, "bland": 256}
SOLID = {"px": (255, 0, 0), "nx": (0, 255, 255), "py": (0, 255, 0),
         "ny": (255, 0, 255), "pz": (0, 0, 255), "nz": (255, 255, 0)}


def uvid(size, k):
    s = np.linspace(0, 255, size)
    a = np.zeros((size, size, 3), np.uint8)
    a[..., 0] = s[None, :]
    a[..., 1] = s[:, None]
    a[..., 2] = 51 * k
    return Image.fromarray(a)


def uvidsw(size, k):
    a = np.asarray(uvid(size, k)).copy()
    a[..., [0, 1]] = a[..., [1, 0]]
    return Image.fromarray(a)


SETS = {
    "faceid": lambda n, f, k: Image.new("RGB", (n, n), SOLID[f]),
    "uvid": lambda n, f, k: uvid(n, k),
    "uvidsw": lambda n, f, k: uvidsw(n, k),
    "black": lambda n, f, k: Image.new("RGB", (n, n), (0, 0, 0)),
    "white": lambda n, f, k: Image.new("RGB", (n, n), (255, 255, 255)),
}


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    for name, make in SETS.items():
        env = out / name / "env"
        env.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out / f"zz{name}.pk4", "w", zipfile.ZIP_DEFLATED) as z:
            for cube, n in SIZES.items():
                for k, f in enumerate(FACES):
                    b = io.BytesIO()
                    make(n, f, k).save(b, format="TGA")
                    (env / f"{cube}_{f}.tga").write_bytes(b.getvalue())
                    # a fixed entry date, so the pk4 is the same bytes every time (its md5 is pinned)
                    zi = zipfile.ZipInfo(f"env/{cube}_{f}.tga", date_time=(2004, 8, 3, 0, 0, 0))
                    zi.compress_type = zipfile.ZIP_DEFLATED
                    z.writestr(zi, b.getvalue())
        print(name, "->", env, "and", out / f"zz{name}.pk4")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
