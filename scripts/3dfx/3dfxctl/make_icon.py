#!/usr/bin/env python3
"""make_icon.py - draws the 3dfx Control Panel's icon: OUR OWN artwork.

User decision, 2027-01-02: the panel's desktop shortcut wears an original
icon, not 3dfx's logo (a trademark). Until then this script copied the logo
out of AmigaMerlin 3.1's "Driver Setup.exe"; that source file is gone from
the repository and nothing here reads anything but code.

The picture, drawn from primitives in the fleet's green-on-black look: a
graphics chip - a square package with pins on all four sides - whose die
carries a bright scan-line waveform, on a black tile with a green frame. No
wordmark, no lettering, no swirl.

32 and 48 px are drawn at 8x and reduced; 16 px is a hand-placed pixel grid
(ART16), because a reduced drawing is mush at that size, then written as BMP icon images a Windows 9x and an XP
shell both decode - never PNG-compressed entries, which nothing before Vista
reads, and never only 32-bit ones, which Win98 does not draw (the rules of
scripts/validate-staged-library.py icon_xp_problem / icon_9x_problem):

    16, 32, 48 px  x  8-bit (256-colour palette) and 24-bit,  each + AND mask

The corners outside the rounded tile are transparent through the AND mask.

    python3 make_icon.py            -> fxpanel.ico + 3dfxctl.ico + fxpanel_preview.png

fxpanel.ico is the file the agent copies beside the panel as
C:\\RETRO_AGENT\\fxpanel.ico and the desktop shortcut points at - a NEW name,
because XP caches icons by PATH and the old 3dfxlogo.ico path would keep
showing the old picture. 3dfxctl.ico (the same bytes) is the exe's own icon
resource (3dfxctl.rc); it reaches the exe at the panel's next build.
"""
import math
import struct
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
OUT_ICO = HERE / "fxpanel.ico"
OUT_RC_ICO = HERE / "3dfxctl.ico"
OUT_PREVIEW = HERE / "fxpanel_preview.png"
SIZES = (48, 32, 16)
DEPTHS = (8, 24)
SS = 8                                   # supersampling factor

BLACK = (0, 0, 0)
TILE = (4, 14, 6)                        # near-black tile
FRAME = (0, 150, 40)                     # tile frame
PCB = (0, 60, 18)                        # chip package
PIN = (0, 190, 55)
DIE = (0, 18, 6)
WAVE = (80, 255, 110)                    # the bright phosphor green

# 16 px is drawn by hand: reduced from the 8x drawing it is mush.
#   . transparent   F frame   t tile   P pin   B package   d die   W wave
ART16 = (
    ".FFFFFFFFFFFFFF.",
    "FttttttttttttttF",
    "FttttPtPPtPttttF",
    "FttttPtPPtPttttF",
    "FtttBBBBBBBBtttF",
    "FtPPBddddddBPPtF",
    "FtttBdWWdddBtttF",
    "FtPPBWddWddBPPtF",
    "FtPPBdddWdWBPPtF",
    "FtttBddddWdBtttF",
    "FtPPBddddddBPPtF",
    "FtttBBBBBBBBtttF",
    "FttttPtPPtPttttF",
    "FttttPtPPtPttttF",
    "FttttttttttttttF",
    ".FFFFFFFFFFFFFF.",
)
ART16_COLOURS = {"F": FRAME, "t": TILE, "P": PIN, "B": PCB, "d": DIE, "W": WAVE}


def draw16():
    img = Image.new("RGB", (16, 16), BLACK)
    mask = Image.new("L", (16, 16), 0)
    for y, row in enumerate(ART16):
        for x, ch in enumerate(row):
            if ch != ".":
                img.putpixel((x, y), ART16_COLOURS[ch])
                mask.putpixel((x, y), 255)
    return img, mask


def draw(n):
    """The icon at n x n as (RGB image, alpha mask 0/255)."""
    if n == 16:
        return draw16()
    s = n * SS
    img = Image.new("RGB", (s, s), BLACK)
    mask = Image.new("L", (s, s), 0)
    d = ImageDraw.Draw(img)
    m = ImageDraw.Draw(mask)
    u = s / 48.0                         # design units: a 48-unit grid
    small = n <= 16

    # the tile: rounded square with a green frame
    r = 7 * u
    m.rounded_rectangle((0, 0, s - 1, s - 1), radius=r, fill=255)
    frame_w = (3.0 if small else 2.0) * u
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=r, fill=FRAME)
    d.rounded_rectangle((frame_w, frame_w, s - 1 - frame_w, s - 1 - frame_w),
                        radius=max(1, r - frame_w), fill=TILE)

    # the chip package, centred
    c0, c1 = 13 * u, 35 * u
    if small:
        c0, c1 = 12 * u, 36 * u
    # pins: on each side, evenly spaced
    npins = 3 if small else 4
    pin_len = (5.0 if small else 4.5) * u
    pin_w = (4.0 if small else 2.6) * u
    span = c1 - c0
    for i in range(npins):
        t = c0 + span * (i + 0.5) / npins
        a, b = t - pin_w / 2, t + pin_w / 2
        d.rectangle((a, c0 - pin_len, b, c0), fill=PIN)          # top
        d.rectangle((a, c1, b, c1 + pin_len), fill=PIN)          # bottom
        d.rectangle((c0 - pin_len, a, c0, b), fill=PIN)          # left
        d.rectangle((c1, a, c1 + pin_len, b), fill=PIN)          # right
    d.rectangle((c0, c0, c1, c1), fill=PCB)
    inset = (2.5 if small else 2.5) * u
    d0, d1 = c0 + inset, c1 - inset
    d.rectangle((d0, d0, d1, d1), fill=DIE)
    if not small:                        # pin-1 dot on the package corner
        dot = 1.6 * u
        d.ellipse((c0 + 0.6 * u, c0 + 0.6 * u, c0 + 0.6 * u + dot, c0 + 0.6 * u + dot),
                  fill=PIN)

    # the waveform across the die: one and a half periods of a sine
    w = (3.2 if small else 2.2) * u
    amp = (d1 - d0) * (0.30 if small else 0.28)
    mid = (d0 + d1) / 2
    x0, x1 = d0 + w / 2, d1 - w / 2
    pts = []
    steps = 64
    for k in range(steps + 1):
        x = x0 + (x1 - x0) * k / steps
        y = mid - amp * math.sin(3 * math.pi * k / steps)
        pts.append((x, y))
    d.line(pts, fill=WAVE, width=max(1, int(round(w))), joint="curve")
    for (x, y) in (pts[0], pts[-1]):     # round the ends
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=WAVE)

    img = img.resize((n, n), Image.LANCZOS)
    mask = mask.resize((n, n), Image.LANCZOS).point(lambda v: 255 if v >= 128 else 0)
    # transparent pixels are black in the XOR image (the AND/XOR rule)
    img = Image.composite(img, Image.new("RGB", (n, n), BLACK), mask)
    return img, mask


def and_mask(mask, n):
    stride = ((n + 31) // 32) * 4
    px = mask.load()
    out = bytearray()
    for y in range(n - 1, -1, -1):       # bottom-up
        row = bytearray(stride)
        for x in range(n):
            if px[x, y] == 0:            # 1 = transparent
                row[x // 8] |= 0x80 >> (x % 8)
        out += row
    return bytes(out)


def dib(img, mask, n, bpp):
    """One icon image: BITMAPINFOHEADER (height doubled for the mask), palette
    for 8-bit, bottom-up XOR rows padded to 4 bytes, then the AND mask."""
    if bpp == 8:
        q = img.quantize(colors=256, method=Image.MEDIANCUT, dither=Image.NONE)
        pal = (q.getpalette() or [])[:768]
        pal += [0] * (768 - len(pal))
        palette = b"".join(bytes((pal[i + 2], pal[i + 1], pal[i], 0))
                           for i in range(0, 768, 3))
        raw = q.tobytes()
        stride = (n + 3) & ~3
        xor = b"".join(raw[r * n:(r + 1) * n] + b"\0" * (stride - n)
                       for r in range(n - 1, -1, -1))
        hdr = struct.pack("<IiiHHIIiiII", 40, n, n * 2, 1, 8, 0, 0, 0, 0, 256, 0)
        return hdr + palette + xor + and_mask(mask, n)
    px = img.load()
    stride = (n * 3 + 3) & ~3
    xor = bytearray()
    for y in range(n - 1, -1, -1):
        row = bytearray()
        for x in range(n):
            r, g, b = px[x, y]
            row += bytes((b, g, r))
        row += b"\0" * (stride - len(row))
        xor += row
    hdr = struct.pack("<IiiHHIIiiII", 40, n, n * 2, 1, 24, 0, 0, 0, 0, 0, 0)
    return hdr + bytes(xor) + and_mask(mask, n)


def build():
    """(ico bytes, {n: (img, mask)})"""
    drawn = {n: draw(n) for n in SIZES}
    entries = []
    for bpp in DEPTHS:
        for n in SIZES:
            img, mask = drawn[n]
            entries.append((n, bpp, dib(img, mask, n, bpp)))
    out = bytearray(struct.pack("<HHH", 0, 1, len(entries)))
    off = 6 + 16 * len(entries)
    for n, bpp, blob in entries:
        colours = 0                      # 0 = 256 or more (the 8-bit entry too)
        out += struct.pack("<BBBBHHII", n % 256, n % 256, colours, 0, 1, bpp, len(blob), off)
        off += len(blob)
    for _, _, blob in entries:
        out += blob
    return bytes(out), drawn


def preview(drawn):
    """Each size at 1:1 and enlarged 8x (nearest), on black and on grey."""
    big = 48 * 8
    pad = 16
    w = pad + sum(n + pad for n in SIZES) + (big + pad) * 2
    h = big + 2 * pad
    sheet = Image.new("RGB", (w, h), (0, 0, 0))
    x = pad
    for n in SIZES:
        img, mask = drawn[n]
        sheet.paste(img, (x, pad), mask)
        x += n + pad
    for bg, n in (((0, 0, 0), 48), ((96, 96, 96), 16)):
        img, mask = drawn[n]
        tile = Image.new("RGB", (big, big), bg)
        scale = big // n
        tile.paste(img.resize((n * scale, n * scale), Image.NEAREST), (0, 0),
                   mask.resize((n * scale, n * scale), Image.NEAREST))
        sheet.paste(tile, (x, pad))
        x += big + pad
    return sheet


def main():
    ico, drawn = build()
    OUT_ICO.write_bytes(ico)
    OUT_RC_ICO.write_bytes(ico)
    preview(drawn).save(OUT_PREVIEW, optimize=True)
    print(f"wrote {OUT_ICO.name} + {OUT_RC_ICO.name} ({len(ico)} bytes: "
          f"{len(SIZES)} sizes x {len(DEPTHS)} depths) and {OUT_PREVIEW.name}")


if __name__ == "__main__":
    main()
