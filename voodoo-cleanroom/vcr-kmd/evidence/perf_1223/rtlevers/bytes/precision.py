#!/usr/bin/env python3
"""Depth resolution of the Z-buffer we use today against the W-buffer lever, in world units.

Z (today): the ICD writes GL window z, an affine function of 1/w (fork fxvbtmp.h VIEWPORT_Z),
quantised to D steps: D = 65535 (16 bpp) or 16777215 (24-bit depth at 32 bpp). One step at
eye distance w is dw = (f - n) * w^2 / (D * f * n).

W (lever): the chip turns the iterated 1/w (a 16.32 fixed-point value) into a 4-bit exponent and
a 12-bit mantissa (Napalm spec avenger_spec.doc, fbzMode bits 3 and 21, paraphrased). Two readings:
  full    - the 12 mantissa bits follow the leading one wherever it is (the spec's prose, and what
            86Box's Voodoo emulation does: /home/voidsstr/retro-vm/86box/voodoo_render.c:991-1001).
            For w in (2^e, 2^(e+1)] one step is dw = w^2 * 2^-(e+13), i.e. w/4096 to w/8192.
  literal - the spec's pseudo-code line takes the mantissa from fraction bits [30:16] only, so
            the bits run out past e = 3: one step is then w^2 / 65536 (a plain 16-bit 1/w).
The 24-bit W layout at 32 bpp is not in the spec text found. Glide writes the 16-bit forms
shifted left 8 with 0xff below (h5 gglide.c:1570 clear, 3600-3621 bias): read as "no extra
bits" (W24 = W16) or as "8 more mantissa bits" (dw = w^2 * 2^-(e+21)). Both are printed.

n = 4 is Quake III's r_znear default (code/renderer/tr_init.c:921); f is the engine's
far clip, dynamic in id Tech 3 (2048-8192 shown). Writes precision.json beside this script.
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
D16, D24 = 65535.0, 16777215.0
DIST = [4, 8, 16, 32, 64, 128, 256, 512, 1000, 2000, 4000, 8000]
GAPS = [0.125, 0.5, 1.0, 4.0]


def z_step(w, n, f, D):
    return (f - n) * w * w / (D * f * n)


def w_exp(w):
    """exponent e with w in (2^e, 2^(e+1)]: the leading one of the fraction of 1/w"""
    return max(0, math.ceil(math.log2(w)) - 1)


def w16_full(w):
    return w * w * 2.0 ** -(w_exp(w) + 13) if 1 <= w < 65536 else float("nan")


def w16_literal(w):
    e = w_exp(w)
    bits = min(12, 15 - e)
    return w * w * 2.0 ** -(e + 1 + bits) if 1 <= w < 65536 else float("nan")


def w24_extra8(w):
    return w * w * 2.0 ** -(w_exp(w) + 21) if 1 <= w < 65536 else float("nan")


def first_over(fn, gap, lo=4.0, hi=65535.0):
    """smallest distance where one depth step is larger than gap (scan, then bisect)"""
    w = lo
    while w < hi:
        if fn(w) > gap:
            a, b = w / 1.01, w
            for _ in range(60):
                m = (a + b) / 2
                if fn(m) > gap:
                    b = m
                else:
                    a = m
            return b
        w *= 1.01
    return None


def main():
    n = 4.0
    schemes = {
        "Z16 f=2048": lambda w: z_step(w, n, 2048, D16),
        "Z16 f=4096": lambda w: z_step(w, n, 4096, D16),
        "Z16 f=8192": lambda w: z_step(w, n, 8192, D16),
        "W16 full": w16_full,
        "W16 literal": w16_literal,
        "Z24 f=4096": lambda w: z_step(w, n, 4096, D24),
        "W24 = W16 full": w16_full,
        "W24 8 more bits": w24_extra8,
    }
    table = {name: {str(w): fn(w) for w in DIST} for name, fn in schemes.items()}
    onset = {name: {str(g): first_over(fn, g) for g in GAPS} for name, fn in schemes.items()}
    # where W16 (full) and Z16 cross: (f-n) w / (D f n) = 2^-12 .. 2^-13 (bottom/top of an octave)
    cross = {}
    for f in (2048, 4096, 8192):
        k = D16 * f * n / (f - n)
        cross[f"f={f}"] = [k * 2.0 ** -13, k * 2.0 ** -12]
    out = {"near": n, "step_world_units": table, "first_distance_step_exceeds_gap": onset,
           "W16full_finer_than_Z16_beyond": cross,
           "Z24_over_W16full_at_1000": z_step(1000, n, 4096, D24) / w16_full(1000)}
    with open(os.path.join(HERE, "precision.json"), "w") as fh:
        json.dump(out, fh, indent=1)

    print("one depth step, in world units, at eye distance w (n = 4):")
    print(f"{'w':>6s} " + " ".join(f"{k:>15s}" for k in schemes))
    for w in DIST:
        print(f"{w:6d} " + " ".join(f"{table[k][str(w)]:15.5f}" for k in schemes))
    print("\nfirst distance where one step is larger than a gap between two surfaces:")
    print(f"{'gap':>6s} " + " ".join(f"{k:>15s}" for k in schemes))
    for g in GAPS:
        row = []
        for k in schemes:
            v = onset[k][str(g)]
            row.append(f"{v:15.0f}" if v else f"{'never':>15s}")
        print(f"{g:6.3f} " + " ".join(row))
    print("\nW16 (full) is finer than Z16 beyond (an octave's best and worst mantissa step):",
          {k: f"{a:.0f}-{b:.0f}" for k, (a, b) in cross.items()})
    print(f"at w = 1000, Z24 (f=4096) steps are {out['Z24_over_W16full_at_1000']:.3f} of W16 (full): "
          f"a W buffer with no extra bits at 32 bpp is that much coarser")


if __name__ == "__main__":
    main()
