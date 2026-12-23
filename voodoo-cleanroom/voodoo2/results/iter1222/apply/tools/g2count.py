#!/usr/bin/env python3
"""g2count.py LOG [--json out.json] - what a g2rec log recorded with G2REC_FRAMES=1-1 and OUTSIDE=none says:
every Glide entry's call count over the whole session (@count lines, logged or not), the draw entries
first; and the swap map: how many swaps, the long gaps between them (a level load), the first swap after
the longest gap, and per-swap call counts around it. Read-only; the Apply stage's points/lines counts
and the Half-Life frame-to-swap map for the capture come from here."""
import argparse, json, re, statistics

DRAW = ("grDrawPoint", "grDrawLine", "grAADrawPoint", "grAADrawLine", "grAADrawTriangle", "grAADrawPolygon",
        "grAADrawPolygonVertexList", "grDrawTriangle", "grDrawPolygon", "grDrawPolygonVertexList",
        "grDrawPlanarPolygon", "grDrawPlanarPolygonVertexList", "guDrawTriangleWithClip", "guAADrawTriangleWithClip",
        "guDrawPolygonVertexListWithClip", "grLfbReadRegion", "grLfbLock", "grLfbUnlock", "grLfbWriteRegion",
        "guFbWriteRegion", "grBufferClear", "grBufferSwap")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    counts, swaps, hdr, sessions = {}, [], [], 0
    for line in open(a.log, encoding="latin-1"):
        line = line.rstrip("\r\n")
        if line.startswith("# g2rec "):
            sessions += 1
        if line.startswith("#"):
            hdr.append(line)
            continue
        m = re.match(r"^@count (\S+) (\d+)$", line)
        if m:
            counts[m.group(1)] = counts.get(m.group(1), 0) + int(m.group(2))
            continue
        m = re.match(r"^@swap (\d+) interval=(\d+) tick=(\d+) .*calls=(\d+)", line)
        if m:
            swaps.append((int(m.group(1)), int(m.group(3)), int(m.group(4))))
    gaps = sorted(((swaps[i][1] - swaps[i - 1][1], swaps[i][0]) for i in range(1, len(swaps))), reverse=True)[:6]
    first_after = gaps[0][1] if gaps else None
    res = {"log": a.log, "sessions": sessions, "header": hdr[:6], "swaps": len(swaps),
           "last_swap": swaps[-1][0] if swaps else None,
           "draw_counts": {k: counts.get(k, 0) for k in DRAW},
           "all_counts": dict(sorted(counts.items())),
           "longest_gaps_ms": [{"gap_ms": g, "before_swap": n} for g, n in gaps],
           "first_swap_after_longest_gap": first_after}
    if first_after:
        idx = [s[0] for s in swaps].index(first_after)
        res["around"] = [{"swap": n, "tick": t, "calls": c} for n, t, c in swaps[max(0, idx - 4): idx + 12]]
        demo = [c for n, t, c in swaps[idx:]]
        res["calls_per_swap_after"] = {"median": statistics.median(demo) if demo else None,
                                       "min": min(demo) if demo else None, "max": max(demo) if demo else None}
    out = json.dumps(res, indent=1)
    if a.json:
        open(a.json, "w").write(out)
    print(out)


main()
