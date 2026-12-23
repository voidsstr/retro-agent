#!/usr/bin/env python3
"""v2play_compare.py - compare V2PLAY runs' reads (README.md beside this file).

  python3 v2play_compare.py --meta play.json --capture-bin g2rec.log.bin --ref p_3dfx \\
      --runs-dir <out of v2play_run.py> [--json out.json] [--png-dir DIR]

For every READ: each run against the reference run, pixel for pixel (RGB565 expanded to 8 bits a
channel): pixels that differ at all, and pixels that differ by more than 8 in a channel. The game's
own snapshot reads are also compared with the bytes the game got back from 3dfx's Glide in the
capture (the log's lfbr dump): a replay that reproduces those exactly is a faithful replay. For a
bisect, the first read after which a run differs from the reference names the draw that made the
difference, and for each draw the pixels it newly made different are counted.
"""
import argparse
import hashlib
import json
import os
import re
import struct


def read_rd(path):
    d = open(path, "rb").read()
    out, p = {}, 0
    while p + 32 <= len(d):
        magic, rid, buf, x, y, w, h, ok = struct.unpack_from("<4sIIIIIII", d, p)
        if magic != b"RD01":
            raise SystemExit("%s: bad record at %d" % (path, p))
        p += 32
        n = w * h * 2
        out[rid] = {"buffer": buf, "x": x, "y": y, "w": w, "h": h, "ok": ok, "px": d[p:p + n]}
        p += n
    return out


def rgb(px):
    v = struct.unpack("<%dH" % (len(px) // 2), px)
    return [((c >> 11) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31) for c in v]


def diff(a, b, w):
    """(differing pixels, pixels off by more than 8, [(x, y, a, b)...] first 8, bbox)"""
    if a == b:
        return 0, 0, [], None
    ra, rb = rgb(a), rgb(b)
    n = n8 = 0
    ex, bb = [], None
    for i, (p, q) in enumerate(zip(ra, rb)):
        if p != q:
            n += 1
            m = max(abs(p[k] - q[k]) for k in range(3))
            if m > 8:
                n8 += 1
            x, y = i % w, i // w
            if len(ex) < 8:
                ex.append([x, y, p, q])
            bb = [x, y, x, y] if bb is None else [min(bb[0], x), min(bb[1], y), max(bb[2], x), max(bb[3], y)]
    return n, n8, ex, bb


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--meta", required=True)
    ap.add_argument("--capture-bin", default="")
    ap.add_argument("--runs-dir", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    meta = json.load(open(a.meta))
    runs = {}
    raw = os.path.join(a.runs_dir, "raw")
    for label in sorted(os.listdir(raw)):
        p = os.path.join(raw, label, "reads.rd")
        if os.path.isfile(p):
            runs[label] = read_rd(p)
    if a.ref not in runs:
        raise SystemExit("no reads for the reference run %s" % a.ref)
    res = {"meta": os.path.abspath(a.meta), "ref": a.ref, "runs": sorted(runs), "snap": [], "bisect": {}}
    binf = open(a.capture_bin, "rb") if a.capture_bin else None
    reads = {r["id"]: r for r in meta["reads"]}
    # the game's snapshot reads: each run against what 3dfx's Glide gave the game
    for rid in meta["snap_reads"]:
        r = reads[rid]
        row = {"id": rid, "frame": r["frame"], "region": [r["x"], r["y"], r["w"], r["h"]], "runs": {}}
        game = None
        if binf and r.get("game_dump"):
            m = re.match(r"^\.md5 (\S+) n=(\d+) .* dump=(\d+)$", r["game_dump"])
            if m:
                binf.seek(int(m.group(3)))
                game = binf.read(int(m.group(2)))
                if hashlib.md5(game).hexdigest() != m.group(1):
                    game = None
        for label, rd in sorted(runs.items()):
            got = rd.get(rid)
            if got is None:
                row["runs"][label] = None
                continue
            ent = {"md5": hashlib.md5(got["px"]).hexdigest(), "ok": got["ok"]}
            if game is not None:
                n, n8, ex, bb = diff(game, got["px"], r["w"])
                ent["vs_game"] = {"px": n, "px_gt8": n8, "bbox": bb, "examples": ex}
            if label != a.ref:
                n, n8, ex, bb = diff(runs[a.ref][rid]["px"], got["px"], r["w"])
                ent["vs_ref"] = {"px": n, "px_gt8": n8, "bbox": bb, "examples": ex}
            row["runs"][label] = ent
        res["snap"].append(row)
    # bisect reads
    bis = [r for r in meta["reads"] if r["kind"] == "bisect"]
    for label, rd in sorted(runs.items()):
        if label == a.ref:
            continue
        prev_bad = None
        rows, first = [], None
        for r in bis:
            got, ref = rd.get(r["id"]), runs[a.ref].get(r["id"])
            if got is None or ref is None:
                continue
            ra, rb = rgb(ref["px"]), rgb(got["px"])
            bad = {i for i, (p, q) in enumerate(zip(ra, rb)) if p != q}
            new = bad - prev_bad if prev_bad is not None else bad
            gone = prev_bad - bad if prev_bad is not None else set()
            if bad and first is None:
                first = r["id"]
            if new or gone or r is bis[0]:
                b8 = sum(1 for i in new if max(abs(ra[i][k] - rb[i][k]) for k in range(3)) > 8)
                ex = []
                for i in sorted(new)[:6]:
                    ex.append([r["x"] + i % r["w"], r["y"] + i // r["w"], ra[i], rb[i]])
                rows.append({"id": r["id"], "after": r.get("after"), "xs": r.get("xs"), "cw": r.get("cw"),
                             "differ": len(bad), "new": len(new), "new_gt8": b8, "fixed": len(gone),
                             "examples": ex})
            prev_bad = bad
        res["bisect"][label] = {"first_differing_read": first, "reads": len(bis), "changes": rows}
    out = json.dumps(res, indent=1)
    if a.json:
        open(a.json, "w").write(out)
    for row in res["snap"]:
        print("snap read %d frame %d region %s" % (row["id"], row["frame"], row["region"]))
        for label, ent in row["runs"].items():
            if ent is None:
                print("   %-10s (missing)" % label)
                continue
            g = ent.get("vs_game")
            rr = ent.get("vs_ref")
            print("   %-10s md5 %s  vs game: %s  vs %s: %s" % (
                label, ent["md5"][:8], "-" if g is None else "%d px (%d >8)" % (g["px"], g["px_gt8"]),
                a.ref, "-" if rr is None else "%d px (%d >8) bbox %s" % (rr["px"], rr["px_gt8"], rr["bbox"])))
    for label, b in res["bisect"].items():
        print("bisect %s: first differing read %s of %d; %d change(s)" % (
            label, b["first_differing_read"], b["reads"], len(b["changes"])))
        for ch in b["changes"][:40]:
            print("   read %4d differ %5d new %5d (>8 %4d) fixed %4d  after: %s" % (
                ch["id"], ch["differ"], ch["new"], ch["new_gt8"], ch["fixed"], (ch["after"] or "")[:90]))


if __name__ == "__main__":
    main()
