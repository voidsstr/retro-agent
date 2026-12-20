#!/usr/bin/env python3
"""Where a switch's extra time goes: two icdprof.py reports of the same timedemo (switch off, switch
on), compared function by function. The sampler runs at a fixed rate, so a function's sample count is
its time; the difference between the arms is what the switch added (or saved) there.

The header's `samples` are the RECORDED samples only: fxprof.c counts a sample it takes while
wglSwapBuffers ran in the last 100 ms in `samples` and one it skips in `idle`, separately (the
module rows sum to `samples`). So busy time is `samples` itself - never samples - idle. A frame
longer than 100 ms sheds its tail into `idle`, which at DOOM 3's ~10 fps is real demo time: the
recorded difference is a lower bound on what the switch added.

    python3 cmp_prof.py prof_ls3_off.report.txt prof_ls3_on.report.txt [--top 30]
"""
import re, sys

def read(path):
    txt = open(path, encoding="utf-8", errors="replace").read()
    head = re.search(r"samples (\d+) \(header: \{'samples': (\d+), 'idle': (\d+)", txt)
    funcs, mods, sect = {}, {}, None
    for line in txt.splitlines():
        if line.startswith("by module:"):
            sect = mods
            continue
        if line.startswith("top ") and "functions" in line:
            sect = funcs
            continue
        m = re.match(r"\s+([\d.]+) %\s+(\d+)\s+(\S.*)$", line)
        if m and sect is not None:
            sect[m.group(3).strip()] = int(m.group(2))
    return (int(head.group(2)), int(head.group(3))) if head else (None, None), mods, funcs

def main(a):
    top = 30
    if "--top" in a:
        i = a.index("--top"); top = int(a[i + 1]); del a[i:i + 2]
    (s0, i0), m0, f0 = read(a[0])
    (s1, i1), m1, f1 = read(a[1])
    print(f"recorded (busy) samples: off {s0}, on {s1}, added {s1 - s0} "
          f"({100.0 * (s1 - s0) / max(1, s0):+.1f} %); skipped as idle (>100 ms since a swap): "
          f"off {i0}, on {i1}")
    print("\nby module (on - off):")
    for k in sorted(set(m0) | set(m1), key=lambda k: -(m1.get(k, 0) - m0.get(k, 0))):
        d = m1.get(k, 0) - m0.get(k, 0)
        if abs(d) >= 20:
            print(f"  {d:+8d}  {m0.get(k, 0):8d} -> {m1.get(k, 0):8d}  {k}")
    print(f"\nby function (on - off), the {top} largest changes (a function outside a report's "
          f"top list counts 0 there):")
    keys = sorted(set(f0) | set(f1), key=lambda k: -abs(f1.get(k, 0) - f0.get(k, 0)))[:top]
    for k in keys:
        print(f"  {f1.get(k, 0) - f0.get(k, 0):+8d}  {f0.get(k, 0):8d} -> {f1.get(k, 0):8d}  {k}")

if __name__ == "__main__":
    main(sys.argv[1:])
