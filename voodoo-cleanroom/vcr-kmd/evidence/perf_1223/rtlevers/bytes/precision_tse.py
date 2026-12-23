#!/usr/bin/env python3
"""Lever (i) W-buffer at Serious Sam TSE's scale (review finding 2): the near dead zone, a scaled
1/w, and the depth resolution against the Z-buffer TSE uses today.

Facts used:
  - TSE's front clip is 0.25 (perf_1223/glide094m_shadow/tse_persist_before.ini:352
    plr_fFrontClipDistance=0.25). That the engine's GL near plane equals it, and that the unit is
    the metre, are inferences [I].
  - The chip's float depth from the iterated 1/w (a 16.32 fixed-point value): if any integer bit is
    set (1/w >= 1, w <= 1), the depth is 0; if the top 16 fraction bits are all zero (w > 65536),
    86Box gives 0xF001, not the farthest value. Napalm spec avenger_spec.doc pseudo-code,
    paraphrased; /home/voidsstr/retro-vm/86box/voodoo_render.c:991-1001.
  - The ICD sends oow = 1/clip_w unscaled (fork fxvbtmp.h:160-170), and texture S/T are
    multiplied by that same oow (fxvbtmp.h:232-245). So sending k/w (a scaled 1/w) moves the
    whole W range: the chip sees w' = w / k. Depth then dies for w <= k and wraps past w = 65536 k.
    Texture perspective is unchanged (S/T scale with it). Fog on Q would need its table rebuilt.

Steps (one depth step, world units, at eye distance w):
  Z16, Z24     (f - n) w^2 / (D f n), D = 65535 or 16777215. Shown at f -> infinity, the coarsest
               case (a finite far plane makes Z finer by (f - n) / f).
  W16 full     the 12 mantissa bits follow the leading one: in w' units, w'^2 2^-(e+13) for
               w' in (2^e, 2^(e+1)]; relative step 2^-13..2^-12, the same for any k.
  W16 literal  the spec's pseudo-code reading: the mantissa runs out after fraction bit 16, so
               past w' = 8 one step is w'^2 2^-16; in world units w^2 / (k 65536).
  W24 no-extra the 24-bit layout as W16 << 8 (what Glide's clear assumes, gglide.c:1570-1571):
               the same steps as W16 full.
  W24 +8 bits  8 more mantissa bits: w'^2 2^-(e+21). The 24-bit W layout is NOT in the spec
               text found, so W24 is shown both ways.
TSE runs at 32 bpp: its Z today is the 24-bit one.
Writes precision_tse.json beside this script; the table goes to stdout (precision_tse.txt).
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
N = 0.25
D16, D24 = 65535.0, 16777215.0
KS = {"k=1 (as today)": 1.0, "k=1/8": 0.125, "k=0.249": 0.249}
DIST = [0.25, 0.5, 1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096, 8192]
GAPS = [0.001, 0.01, 0.05, 0.10]


def z_step(w, D, n=N):
    return w * w / (D * n)


def e_of(wp):
    return max(0, math.ceil(math.log2(wp)) - 1)


def w_scheme(kind, k):
    def step(w):
        wp = w / k
        if wp <= 1.0:
            return "dead"            # 1/w' >= 1: depth 0
        if wp >= 65536.0:
            return "wrap"            # 1/w' < 2^-16: 0xF001 in 86Box
        e = e_of(wp)
        if kind == "full":
            d = wp * wp * 2.0 ** -(e + 13)
        elif kind == "literal":
            d = wp * wp * 2.0 ** -(e + 1 + min(12, 15 - e))
        else:                       # "extra8"
            d = wp * wp * 2.0 ** -(e + 21)
        return d * k
    return step


def first_over(fn, gap, lo=N, hi=9000.0):
    w = lo
    while w < hi:
        v = fn(w)
        if isinstance(v, float) and v > gap:
            a, b = w / 1.005, w
            for _ in range(60):
                m = (a + b) / 2
                vm = fn(m)
                if isinstance(vm, float) and vm > gap:
                    b = m
                else:
                    a = m
            return b
        w *= 1.005
    return None


def main():
    schemes = {"Z16": lambda w: z_step(w, D16), "Z24": lambda w: z_step(w, D24)}
    for kname, k in KS.items():
        schemes[f"W16 full {kname}"] = w_scheme("full", k)
        schemes[f"W16 literal {kname}"] = w_scheme("literal", k)
        schemes[f"W24 +8 bits {kname}"] = w_scheme("extra8", k)
    out = {"near_m": N, "k": KS, "dead_zone_m": {k: v for k, v in KS.items()},
           "far_limit_m": {k: 65536.0 * v for k, v in KS.items()}, "steps": {}, "onset": {}}
    for name, fn in schemes.items():
        out["steps"][name] = {str(w): fn(w) for w in DIST}
        out["onset"][name] = {str(g): first_over(fn, g) for g in GAPS}
    # crossovers (relative W step 2^-13..2^-12 against Z's w^2/(D n)): w = D n 2^-13 .. D n 2^-12
    out["W16full_finer_than_Z16_beyond_m"] = [D16 * N * 2.0 ** -13, D16 * N * 2.0 ** -12]
    out["W24noextra_finer_than_Z24_beyond_m"] = [D24 * N * 2.0 ** -13, D24 * N * 2.0 ** -12]
    out["W24extra8_finer_than_Z24_beyond_m"] = [D24 * N * 2.0 ** -21, D24 * N * 2.0 ** -20]
    ratios = {}
    for w in (10.0, 100.0):
        wf = w_scheme("full", 0.125)(w)
        ratios[str(w)] = wf / z_step(w, D24)
    out["W24noextra_over_Z24"] = ratios
    out["W16literal_k_over_Z16"] = {k: (1.0 / (v * 65536.0)) / (1.0 / (D16 * N)) for k, v in KS.items()}
    with open(os.path.join(HERE, "precision_tse.json"), "w") as fh:
        json.dump(out, fh, indent=1)

    print(f"TSE: near {N} m. The chip sees w' = w / k. Depth 0 for every pixel with w <= k; "
          "past w = 65536 k the depth wraps to 0xF001.")
    for kname, k in KS.items():
        print(f"   {kname:15s} dead zone 0.25 m to {k:g} m" if k > N else
              f"   {kname:15s} dead zone none past the near plane (w <= {k:g} m is nearer than 0.25 m); "
              f"far limit {65536 * k:,.0f} m")
    print("\none depth step in metres at eye distance w (dead = depth 0, wrap = past the far limit):")
    names = list(schemes)
    for chunk in (names[:2] + names[2:5], names[:2] + names[5:8], names[:2] + names[8:11]):
        print(f"{'w (m)':>7s} " + " ".join(f"{c[:24]:>24s}" for c in chunk))
        for w in DIST:
            cells = []
            for c in chunk:
                v = out["steps"][c][str(w)]
                cells.append(f"{v:24.6f}" if isinstance(v, float) else f"{v:>24s}")
            print(f"{w:7g} " + " ".join(cells))
        print()
    print("first distance (m) where one depth step is larger than a gap between two surfaces:")
    print(f"{'gap (m)':>8s} " + " ".join(f"{c[:24]:>24s}" for c in names))
    for g in GAPS:
        row = []
        for c in names:
            v = out["onset"][c][str(g)]
            row.append(f"{v:24.1f}" if v else f"{'never (to 9 km)':>24s}")
        print(f"{g:8.3f} " + " ".join(row))
    a, b = out["W16full_finer_than_Z16_beyond_m"]
    print(f"\nW16 full is finer than Z16 beyond {a:.1f}-{b:.1f} m (an octave's best and worst step)")
    a, b = out["W24noextra_finer_than_Z24_beyond_m"]
    print(f"W24 with no extra bits is finer than Z24 only beyond {a:.0f}-{b:.0f} m")
    a, b = out["W24extra8_finer_than_Z24_beyond_m"]
    print(f"W24 with 8 more bits is finer than Z24 beyond {a:.1f}-{b:.1f} m")
    print("W24 no-extra step / Z24 step:", {k: f"{v:.1f}x" for k, v in ratios.items()},
          "(W at k = 1/8, a mid-octave point can be up to 2x either way)")
    print("W16 literal step / Z16 step past w' = 8:", {k: f"{v:.2f}x" for k, v in out["W16literal_k_over_Z16"].items()})


if __name__ == "__main__":
    main()
