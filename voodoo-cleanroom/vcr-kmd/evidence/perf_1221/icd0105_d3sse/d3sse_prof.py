#!/usr/bin/env python3
"""d3sse_prof.py - what the DOT3 palettes cost on .124's own CPU with and without RETROGL_D3PALSSE, from the
ICD's sampling profiler (clean-room lane, ICD 0.1.105 candidate, 2026-12-21). Read-only: it reads two
icdprof.py reports and prints.

The fps difference this candidate is after is ~1 %, so the timed cells alone may not show it; the profile
says where it went. Two profile cells of the gate (RETROGL_PROF, RETROGL_PROF_FRAME=1000), one per arm,
reported by scripts/benchmarks/icdprof.py against the candidate DLL's own symbols:

  off  (RETROGL_D3PALSSE=0): fxd3pal.h's builders are inlined into _fxd3_ensure, so the palette code
       is _fxd3_ensure's samples;
  on   (the default):        the builders are their own functions (noipa) - _fxd3s_build_ratio (DOOM 3's
       default RETROGL_DOT3=vertex) and _fxd3s_build (RETROGL_DOT3=draw) - beside what is left in
       _fxd3_ensure (the key lookup, the cache, fxd3s_prepare inlined).

It prints, per arm, the profile's samples, each of those functions' samples and their share, and the
palette code's samples on / off. A profile that names none of them is refused (exit 2): it is not a DOOM 3
profile of this DLL, or icdprof could not read its symbols.

  python3 d3sse_prof.py prof_d3sse_off.report.txt prof_d3sse_on.report.txt
"""
import re
import sys

FUNCS = ("retroicd.dll!_fxd3_ensure", "retroicd.dll!_fxd3s_build_ratio", "retroicd.dll!_fxd3s_build",
         "retroicd.dll!_fxd3PaletteForDraw", "glide3x.dll!__grTexDownloadPalette@20")
PALETTE_CODE = FUNCS[:3]
LINE = re.compile(r"^\s*([0-9.]+) %\s+(\d+)\s+(\S+)\s*$")
TOTAL = re.compile(r"^samples (\d+)")


def read(path):
    total, funcs, in_funcs = None, {}, False
    for line in open(path, encoding="latin-1"):
        m = TOTAL.match(line)
        if m and total is None:
            total = int(m.group(1))
        if line.startswith("top ") and "functions" in line:
            in_funcs = True
            continue
        m = LINE.match(line)
        if in_funcs and m:
            funcs[m.group(3)] = funcs.get(m.group(3), 0) + int(m.group(2))
    return total, funcs


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    arms, bad = {}, []
    for arm, path in (("off", sys.argv[1]), ("on", sys.argv[2])):
        total, funcs = read(path)
        if not total or not any(funcs.get(f) for f in PALETTE_CODE):
            bad.append(f"{path}: no samples in {', '.join(f.split('!')[1] for f in PALETTE_CODE)} "
                       f"(samples={total})")
        arms[arm] = (total or 0, funcs)
    print(f"{'function':<42s} {'off':>8s} {'off %':>7s} {'on':>8s} {'on %':>7s}")
    for f in FUNCS + ("palette code (the first three)",):
        row = []
        for arm in ("off", "on"):
            total, funcs = arms[arm]
            n = sum(funcs.get(g, 0) for g in PALETTE_CODE) if f.startswith("palette") else funcs.get(f, 0)
            row += [n, 100.0 * n / total if total else 0.0]
        print(f"{f:<42s} {row[0]:>8d} {row[1]:>6.2f}% {row[2]:>8d} {row[3]:>6.2f}%")
    print(f"{'all samples':<42s} {arms['off'][0]:>8d} {'':>7s} {arms['on'][0]:>8d}")
    p_off = sum(arms["off"][1].get(g, 0) for g in PALETTE_CODE)
    p_on = sum(arms["on"][1].get(g, 0) for g in PALETTE_CODE)
    if p_off and arms["off"][0] and arms["on"][0]:
        s_off, s_on = p_off / arms["off"][0], p_on / arms["on"][0]
        print(f"palette code on / off: {p_on / p_off:.3f} of the samples, {s_on / s_off:.3f} of the share; "
              f"share {100 * s_off:.2f} % -> {100 * s_on:.2f} % of the profile")
    for b in bad:
        print("!!!", b)
    return 2 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
