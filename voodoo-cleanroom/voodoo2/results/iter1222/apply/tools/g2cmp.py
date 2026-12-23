#!/usr/bin/env python3
"""g2cmp.py - compare the Glide calls two g2rec logs of the same game run carry, frame by frame,
as recorded (no state replay: that is g2diff's job). Used by iter1222's Apply stage to ask whether
Half-Life's MiniGL sends the same calls and vertices to 3dfx's Glide and to ours.

  g2cmp.py A.log B.log [--frames 420-425] [--band 608-639] [--json out.json]

Normalisation: pointer-like tokens (p: h: o: fn:) keep only null/non-null, an .md5 line drops its
dump= offset; everything else - every argument, every vertex float's bits - is compared exactly.
Per frame: lines, triangles, differing lines (difflib opcodes), triangles that reach the x band and
how many of those differ; and every grLfbReadRegion with its arguments and the number of draws before
it in its frame.
"""
import argparse
import difflib
import json
import re
import struct

PTR = re.compile(r"\b(p|h|o|fn|a):([0-9a-fA-F]+)\b")


def norm(ln):
    ln = re.sub(r" dump=\d+$", "", ln)
    return PTR.sub(lambda m: "%s:%s" % (m.group(1), "0" if int(m.group(2), 16) == 0 else "*"), ln)


def frames_of(path, want):
    fr, cur, out = 1, [], {}
    for raw in open(path, "rb"):
        ln = raw.decode("ascii", "replace").rstrip("\r\n")
        if ln.startswith("@swap "):
            n = int(ln.split()[1])
            if n in want:
                out[n] = cur
            cur, fr = [], n + 1
            continue
        if ln.startswith(("@window", "@cw ", "@cwseen", "@count", "@end", "#", "@env", "@thread", "@cap")):
            continue
        if fr in want:
            cur.append(ln)
    return out


def f32(h):
    return struct.unpack(">f", bytes.fromhex(h.rjust(8, "0")))[0]


SNAP = 786432.0     # 3 * 2^18: the snap bias Half-Life's MiniGL adds to x and y (as g2rec2play's draw_xs)


def tris(lines):
    """(index of the call line, [x0,x1,x2]) for each grDrawTriangle, the snap bias taken off"""
    out = []
    for i, ln in enumerate(lines):
        if ln.startswith("grDrawTriangle"):
            xs = []
            for v in lines[i + 1:i + 4]:
                if v.startswith(".v "):
                    x = f32(v.split()[1])
                    xs.append(x - SNAP if x > SNAP / 2 else x)
            out.append((i, xs))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--frames", default="420-425")
    ap.add_argument("--band", default="608-639")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    f0, f1 = [int(x) for x in a.frames.split("-")]
    b0, b1 = [int(x) for x in a.band.split("-")]
    want = set(range(f0, f1 + 1))
    A, B = frames_of(a.a, want), frames_of(a.b, want)
    rep = {"a": a.a, "b": a.b, "frames": {}}
    for n in sorted(want):
        la, lb = A.get(n), B.get(n)
        if la is None or lb is None:
            rep["frames"][n] = {"missing": [k for k, v in (("a", la), ("b", lb)) if v is None]}
            continue
        na, nb = [norm(x) for x in la], [norm(x) for x in lb]
        sm = difflib.SequenceMatcher(None, na, nb, autojunk=False)
        ops = [o for o in sm.get_opcodes() if o[0] != "equal"]
        diff_a = set()
        for tag, i1, i2, j1, j2 in ops:
            diff_a.update(range(i1, i2))
        ta = tris(la)
        band = [(i, xs) for i, xs in ta if xs and max(xs) >= b0 - 1 and min(xs) <= b1 + 1]
        band_diff = [i for i, xs in band if any(k in diff_a for k in range(i, i + 4))]
        reads = []
        draws = 0
        for i, ln in enumerate(la):
            if ln.startswith("grDrawTriangle"):
                draws += 1
            if ln.startswith("grLfbReadRegion"):
                reads.append({"line": ln, "draws_before": draws, "call_index": i})
        first = None
        if ops:
            tag, i1, i2, j1, j2 = ops[0]
            first = {"tag": tag, "a": la[i1:min(i2, i1 + 4)], "b": lb[j1:min(j2, j1 + 4)], "a_line": i1}
        rep["frames"][n] = {"lines": [len(la), len(lb)], "triangles": [len(ta), len(tris(lb))],
                            "differing_lines_a": len(diff_a), "diff_blocks": len(ops),
                            "band_triangles": len(band), "band_triangles_differing": len(band_diff),
                            "reads_a": reads, "reads_b": [x for x in lb if x.startswith("grLfbReadRegion")],
                            "first_difference": first}
        r = rep["frames"][n]
        print("frame %d: lines %d/%d, triangles %d/%d, differing lines %d in %d block(s), band triangles %d"
              " (%d differ), reads %s" % (n, r["lines"][0], r["lines"][1], r["triangles"][0], r["triangles"][1],
                                         r["differing_lines_a"], r["diff_blocks"], r["band_triangles"],
                                         r["band_triangles_differing"],
                                         [(x["line"], x["draws_before"]) for x in reads]))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rep, f, indent=1)


if __name__ == "__main__":
    main()
