#!/usr/bin/env python3
"""tricmp.py - per triangle, compare two g2rec logs of the same game frames (iter1222 Apply stage).

  tricmp.py A.log B.log 420,421,422 > out.json

For each grDrawTriangle of each frame (matched by position; the counts must agree): the texture
source address in force on TMU 0 and TMU 1, and the three vertices' fields - all but fields 11 and
14, the per-TMU oow words Half-Life's MiniGL leaves uninitialised and ST_DIFF_TMU1 never reads.
Per frame also the texture downloads (call, address, payload md5). Unlike g2cmp.py, which
normalises every address, this keeps the addresses: it asks WHICH texture a triangle samples.
"band" counts the triangles that reach x 607-640 (the snap bias taken off)."""
import json, re, sys, collections
A, B, frames = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(",")]

def parse(path):
    fr, out = 1, collections.defaultdict(lambda: {"tris": [], "dl": []})
    src = {0: None, 1: None}
    pend = None
    lines = open(path, "rb").read().decode("ascii", "replace").splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("@swap "):
            fr = int(ln.split()[1]) + 1
        elif ln.startswith("grTexSource "):
            p = ln.split()
            src[int(p[1])] = p[2]
        elif ln.startswith(("grTexDownloadMipMap", "grTexDownloadTable", "grTexDownloadMipMapLevel")) and fr in frames:
            md5 = next((l for l in lines[i + 1:i + 4] if l.startswith(".md5")), "")
            out[fr]["dl"].append((re.sub(r",?\b[po]:[0-9a-fA-F]+", "", ln), md5.split(" dump=")[0]))
        elif ln.startswith("grDrawTriangle") and fr in frames:
            vs = [l.split()[1:] for l in lines[i + 1:i + 4] if l.startswith(".v ")]
            out[fr]["tris"].append((src[0], src[1], vs))
        i += 1
    return out

a, b = parse(A), parse(B)
SNAP = 786432.0
import struct
def x_of(h):
    x = struct.unpack(">f", bytes.fromhex(h.rjust(8, "0")))[0]
    return x - SNAP if x > SNAP / 2 else x
rep = {}
for f in frames:
    ta, tb = a[f]["tris"], b[f]["tris"]
    n = min(len(ta), len(tb))
    c = collections.Counter()
    band = collections.Counter()
    for k in range(n):
        s0a, s1a, va = ta[k]; s0b, s1b, vb = tb[k]
        keep = lambda v: [w for j, w in enumerate(v) if j not in (11, 14)]
        d_t0, d_t1 = s0a != s0b, s1a != s1b
        d_v = [keep(x) for x in va] != [keep(x) for x in vb]
        d_junk = va != vb and not d_v
        key = ("tmu1" if d_t1 else "") + ("+tmu0" if d_t0 else "") + ("+vertex" if d_v else "") + ("junk11/14 only" if (d_junk and not d_t0 and not d_t1) else "")
        c[key or "same"] += 1
        xs = [x_of(v[0]) for v in va]
        if xs and max(xs) >= 607 and min(xs) <= 640:
            band[key or "same"] += 1
    dla, dlb = a[f]["dl"], b[f]["dl"]
    rep[f] = {"triangles": [len(ta), len(tb)], "per_triangle": dict(c), "band": dict(band),
              "downloads": [len(dla), len(dlb)], "downloads_differing": sum(1 for x, y in zip(dla, dlb) if x != y),
              "download_examples": [(x, y) for x, y in zip(dla, dlb) if x != y][:3]}
print(json.dumps(rep, indent=1))
