#!/usr/bin/env python3
"""Build a Windows 9x-drawable .ico from any picture of a game.

Windows 98's shell draws ONLY BMP icon images of 24 bits or fewer: an .ico of
PNG or 32-bit frames shows the generic MS-DOS icon on .243 (measured; see
icon_9x_problem in scripts/validate-staged-library.py). Most DOS games ship no
icon at all, so the art comes from the game's own screens - a DOSBox capture
(Ctrl+F5) of its title or logo - cropped and padded square here.

Frames written: 48x48, 32x32 and 16x16, each 8-bit (256-colour palette,
quantised from the source) with a 1-bit AND mask. Opaque: the source is a
screen grab, which has no transparency worth keeping.

    python3 scripts/dosgames/make_icon.py <picture> <out.ico> [--crop x0,y0,x1,y1]
"""
import argparse
import struct

from PIL import Image

SIZES = (48, 32, 16)


def square(img, crop=None):
    img = img.convert("RGB")
    if crop:
        img = img.crop(crop)
    side = max(img.size)
    sq = Image.new("RGB", (side, side))
    sq.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
    return sq


def bmp_frame(img, n):
    """One 8-bit icon image: BITMAPINFOHEADER (height doubled for the mask),
    a 256-entry BGRA palette, bottom-up XOR pixels, then the AND mask."""
    q = img.resize((n, n), Image.LANCZOS).quantize(colors=256, method=Image.MEDIANCUT)
    pal = (q.getpalette() or [])[:768]
    pal += [0] * (768 - len(pal))
    px = q.tobytes()
    hdr = struct.pack("<IiiHHIIiiII", 40, n, n * 2, 1, 8, 0, 0, 0, 0, 256, 0)
    palette = b"".join(bytes((pal[i + 2], pal[i + 1], pal[i], 0)) for i in range(0, 768, 3))
    xor = b"".join(px[r * n:(r + 1) * n] for r in range(n - 1, -1, -1))   # rows % 4 == 0 for 16/32/48
    mask_row = ((n + 31) // 32) * 4
    and_mask = b"\x00" * (mask_row * n)                                    # all opaque
    return hdr + palette + xor + and_mask


def build_ico(img):
    frames = [bmp_frame(img, n) for n in SIZES]
    out = struct.pack("<HHH", 0, 1, len(frames))
    off = 6 + 16 * len(frames)
    for n, f in zip(SIZES, frames):
        out += struct.pack("<BBBBHHII", n, n, 0, 0, 1, 8, len(f), off)
        off += len(f)
    return out + b"".join(frames)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("picture")
    ap.add_argument("out")
    ap.add_argument("--crop", help="x0,y0,x1,y1 of the picture to use")
    a = ap.parse_args()
    crop = tuple(int(v) for v in a.crop.split(",")) if a.crop else None
    data = build_ico(square(Image.open(a.picture), crop))
    with open(a.out, "wb") as fh:
        fh.write(data)
    print("%s: %d bytes, %s" % (a.out, len(data), "/".join("%dx%d" % (n, n) for n in SIZES)))


if __name__ == "__main__":
    main()
