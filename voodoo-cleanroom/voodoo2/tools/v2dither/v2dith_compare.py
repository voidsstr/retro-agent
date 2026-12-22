#!/usr/bin/env python3
"""v2dith_compare.py - compare V2DITH frames pixel for pixel against a reference run, and read the
dither each frame shows (README.md beside this file).

  python3 v2dith_compare.py --raw <dir>/raw --ref g2_3dfx --runs <dir>/runs_*.json \
      [--labels a,b,...] [--png <dir>/png] > compare.json
  python3 v2dith_compare.py --table compare.json     # the markdown table README.md carries

<dir>/raw/<label>/scene<n>.raw are v2dith_run.py's downloads. For every run and scene it reports:
  differ        pixels whose 16-bit value differs from the reference run's same scene (of 307,200)
  tiles         the same count per 128x128 tile of the scene (row-major, 5 x 4)
  pattern       the dither the flat grey ladder shows: "4x4", "2x2" or "none" - the smallest period
                that repeats every one of its 256 flat 8x8 squares (R, G and B channels)
  readback      what 8 blends that leave the destination unchanged in exact arithmetic did to it:
                pixels that differ from the single-pass copy of the same gradient (0 = the blend
                unit took the dither back out before it blended, or nothing was dithered)
With --png: every distinct frame once (565 widened to 888) with an 8x zoom of a strip of the grey
ladder, and every distinct mask of the pixels that differ from the reference (white = differs);
each run's scenes name the PNGs that show them.
"""
import argparse
import hashlib
import json
import os
import struct
import sys

W, H = 640, 480
HDR = 32
SCENE_NAMES = {0: "no grDitherMode call", 1: "GR_DITHER_4x4", 2: "GR_DITHER_2x2", 3: "GR_DITHER_DISABLE",
               4: "GR_DITHER_4x4 again", 5: "GR_DITHER_2x2, re-called after every blend change"}
# tile pairs: (changed tile, its single-pass twin) - see v2dither.c draw_scene()
READBACK = {"zero_one_x8": ((512, 0), (128, 0)),
            "alpha0_x8": ((0, 256), (256, 0)),
            "add_black_x8": ((128, 256), (128, 0))}


def load(path):
    b = open(path, "rb").read()
    if len(b) != HDR + W * H * 2 or b[:4] != b"V2D1":
        raise ValueError("%s is not a V2DITH frame" % path)
    api, scene, dither, w, h, flags, fnv = struct.unpack_from("<7I", b, 4)
    px = struct.unpack_from("<%dH" % (W * H), b, HDR)
    return {"api": api, "scene": scene, "dither": dither if dither != 0xFFFFFFFF else None,
            "read_ok": bool(flags & 1), "redither": bool(flags & 2), "fnv": fnv, "px": px,
            "md5": hashlib.md5(b[HDR:]).hexdigest()}


def chans(v):
    return v >> 11, (v >> 5) & 63, v & 31


def period(px, x0, y0, n=8):
    """1, 2 or 4: the smallest p (of 1, 2, 4) with square[y][x] == square[y % p][x % p] for every
    pixel of the n x n square at (x0, y0), per channel; 8 when even 4 does not repeat"""
    for p in (1, 2, 4):
        ok = True
        for y in range(n):
            for x in range(n):
                if px[(y0 + y) * W + x0 + x] != px[(y0 + y % p) * W + x0 + x % p]:
                    ok = False
                    break
            if not ok:
                break
        if ok:
            return p
    return 8


def pattern(px):
    """the dither the 256-level flat ladder at (0,0) shows"""
    seen = {}
    for i in range(16):
        for j in range(16):
            p = period(px, j * 8, i * 8)
            seen[p] = seen.get(p, 0) + 1
    worst = max(seen)
    name = {1: "none", 2: "2x2", 4: "4x4"}.get(worst, "other")
    return name, {str(k): v for k, v in sorted(seen.items())}


def tile_diff(px, a, b, w=128, h=128):
    n = 0
    for y in range(h):
        ra, rb = (a[1] + y) * W + a[0], (b[1] + y) * W + b[0]
        for x in range(w):
            if px[ra + x] != px[rb + x]:
                n += 1
    return n


def readback(px):
    return {k: tile_diff(px, a, b) for k, (a, b) in READBACK.items()}


def diff(pa, pb):
    n = 0
    tiles = [0] * 20
    for i in range(W * H):
        if pa[i] != pb[i]:
            n += 1
            y, x = divmod(i, W)
            tiles[(y // 128) * 5 + x // 128] += 1
    return n, tiles


def ladder_rank(px):
    """the order in which the 16 (x mod 4, y mod 4) positions round UP: the R channel summed over
    the ladder's 256 flat greys at each position of their top-left 4x4 cells, ranked (0 = the
    position that rounds up least often; equal sums share a rank) - the dither matrix the chip
    applied, as far as one channel shows it"""
    sums = [[0] * 4 for _ in range(4)]
    for i in range(16):
        for j in range(16):
            for y in range(4):
                for x in range(4):
                    sums[y][x] += px[(i * 8 + y) * W + j * 8 + x] >> 11
    order = sorted(set(v for row in sums for v in row))
    return [[order.index(v) for v in row] for row in sums]


def ladder_matrix(px, grey):
    """the 4x4 cell of the flat grey `grey` square: R channel values (5-bit)"""
    i, j = divmod(grey, 16)
    return [[px[(i * 8 + y) * W + j * 8 + x] >> 11 for x in range(4)] for y in range(4)]


def to_rgb(px):
    out = bytearray(W * H * 3)
    for i, v in enumerate(px):
        r, g, b = chans(v)
        out[3 * i] = (r << 3) | (r >> 2)
        out[3 * i + 1] = (g << 2) | (g >> 4)
        out[3 * i + 2] = (b << 3) | (b >> 2)
    return bytes(out)


def save_png(path, rgb, w, h, mode="RGB"):
    from PIL import Image
    Image.frombytes(mode, (w, h), rgb).save(path, optimize=True)


def zoom(px, x0=0, y0=48, w=64, h=16, k=8):
    """an 8x zoom of a strip of the grey ladder: greys 96-103 over 112-119 at the default origin"""
    rgb = to_rgb(px)
    out = bytearray(w * k * h * k * 3)
    for y in range(h * k):
        for x in range(w * k):
            s = ((y0 + y // k) * W + x0 + x // k) * 3
            d = (y * w * k + x) * 3
            out[d:d + 3] = rgb[s:s + 3]
    return bytes(out), w * k, h * k


def run_records(paths):
    """label -> what v2dith_run.py recorded about the run: the API, the DLL staged (or system), the
    environment set, and the loaded module and version lines of its log"""
    out = {}
    for p in paths:
        for r in json.load(open(p)).get("runs", []):
            log = r.get("log", "")
            mod = [ln for ln in log.splitlines() if ln.startswith(("module ", "grGlideGetVersion ", "grGetString"))]
            dll = r.get("dll")
            if isinstance(dll, dict):
                dll = {"md5": dll.get("md5"), "size": dll.get("size"), "file": os.path.basename(dll.get("file", ""))}
            out[r["label"]] = {"api": r.get("api"), "dll": dll, "env": r.get("env", {}), "loaded": mod,
                               "clean": "error" not in r}
    return out


TABLE_HEAD = ("| run | Glide | DLL | environment | " + " | ".join(
    ("no call", "4x4", "2x2", "DISABLE", "4x4 again", "2x2 re-set")) + " |")


def table_rows(res):
    """compare.json's table as markdown rows: per run, the pixels (of 307,200) that differ from the
    reference run's frame of the same scene. A run's DLL is 3dfx's (system, with the version its
    log printed) or ours (the md5 of the file staged); "unset" = neither dither variable set."""
    rows = []
    for t in res["table"]:
        run = res["runs"][t["run"]]
        if t["dll"] == "system":
            ver = [ln.split()[-1] for ln in run.get("loaded", []) if not ln.startswith("module ")]
            dll = "3dfx %s" % (ver[0] if ver else "?")
        else:
            dll = "ours %s" % t["dll"][:8]
        env = ", ".join("%s=%s" % kv for kv in sorted(t["env"].items())) or "unset"
        rows.append("| %s | %s | %s | %s | %s |" % (t["run"], t["api"], dll, env, " | ".join(
            "-" if n is None else "{:,}".format(n) for n in t["differ"])))
    return rows


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--table":
        res = json.load(open(sys.argv[2]))
        print(TABLE_HEAD)
        print("|" + "---|" * (4 + 6))
        print("\n".join(table_rows(res)))
        return
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--raw", required=True)
    ap.add_argument("--ref", required=True, help="the reference run's label (3dfx's Glide)")
    ap.add_argument("--labels", default="", help="comma list; default every run under --raw")
    ap.add_argument("--runs", nargs="*", default=[], help="v2dith_run.py's runs_*.json, for each run's DLL and env")
    ap.add_argument("--png", default="")
    a = ap.parse_args()
    labels = [x for x in a.labels.split(",") if x] or sorted(
        d for d in os.listdir(a.raw) if os.path.isfile(os.path.join(a.raw, d, "scene0.raw")))
    recs = run_records(a.runs)
    ref = {s: load(os.path.join(a.raw, a.ref, "scene%d.raw" % s)) for s in range(6)}
    res = {"ref": a.ref, "pixels": W * H, "scenes": {str(k): v for k, v in SCENE_NAMES.items()},
           "runs": {}, "table": []}
    written = {}
    if a.png:
        os.makedirs(a.png, exist_ok=True)
    for lab in labels:
        rr = dict(recs.get(lab, {}))
        rr["scenes"] = {}
        for s in range(6):
            p = os.path.join(a.raw, lab, "scene%d.raw" % s)
            if not os.path.isfile(p):
                continue
            f = load(p)
            n, tiles = diff(f["px"], ref[s]["px"])
            pat, periods = pattern(f["px"])
            e = {"md5": f["md5"], "read_ok": f["read_ok"], "differ": n, "tiles": tiles, "pattern": pat,
                 "periods": periods, "readback": readback(f["px"]),
                 "grey104_r5": ladder_matrix(f["px"], 104), "ladder_rank_r": ladder_rank(f["px"])}
            if a.png:
                name = written.get(f["md5"])
                if not name:
                    name = "frame_%s_s%d.png" % (lab, s)
                    save_png(os.path.join(a.png, name), to_rgb(f["px"]), W, H)
                    z, zw, zh = zoom(f["px"])
                    save_png(os.path.join(a.png, name.replace(".png", "_zoom.png")), z, zw, zh)
                    written[f["md5"]] = name
                e["png"] = name
                if n:
                    mask = bytes(255 if f["px"][i] != ref[s]["px"][i] else 0 for i in range(W * H))
                    key = hashlib.md5(mask).hexdigest()
                    mname = written.get("mask " + key)
                    if not mname:
                        mname = "mask_%s_s%d.png" % (lab, s)
                        save_png(os.path.join(a.png, mname), mask, W, H, "L")
                        written["mask " + key] = mname
                    e["mask_png"] = mname
            rr["scenes"][str(s)] = e
        res["runs"][lab] = rr
        dll = rr.get("dll")
        res["table"].append({"run": lab, "api": rr.get("api"),
                             "dll": dll if isinstance(dll, str) or dll is None else dll["md5"],
                             "env": rr.get("env", {}),
                             "differ": [rr["scenes"][str(s)]["differ"] if str(s) in rr["scenes"] else None
                                        for s in range(6)],
                             "pattern": [rr["scenes"][str(s)]["pattern"] if str(s) in rr["scenes"] else None
                                         for s in range(6)],
                             "zero_one_x8": [rr["scenes"][str(s)]["readback"]["zero_one_x8"]
                                             if str(s) in rr["scenes"] else None for s in range(6)]})
    json.dump(res, sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
