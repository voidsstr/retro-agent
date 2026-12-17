"""XWD (X11 window dump, ZPixmap, 24/32 bpp TrueColor) -> PNG, for Xvfb captures."""
import struct, sys
from PIL import Image
def convert(src, dst):
    d = open(src, "rb").read()
    hdr = struct.unpack(">25I", d[:100])
    (header_size, version, fmt, depth, width, height, xoff, byte_order, unit, bit_order, pad,
     bpp, bpl, visual_class, red_mask, green_mask, blue_mask, bits_rgb, cmap_entries, ncolors,
     win_w, win_h, win_x, win_y, border) = hdr
    off = header_size + ncolors * 12
    px = d[off:off + bpl * height]
    if bpp == 32:
        mode = "BGRX" if byte_order == 0 else "XRGB"
        img = Image.frombuffer("RGB", (width, height), px, "raw", mode, bpl, 1)
    elif bpp == 24:
        img = Image.frombuffer("RGB", (width, height), px, "raw", "BGR" if byte_order == 0 else "RGB", bpl, 1)
    else:
        raise SystemExit(f"bpp {bpp} not handled")
    img.save(dst)
for a in sys.argv[1:]:
    convert(a, a.rsplit(".", 1)[0] + ".png")
    print("ok", a)
