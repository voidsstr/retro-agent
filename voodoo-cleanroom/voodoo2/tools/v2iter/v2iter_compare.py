#!/usr/bin/env python3
"""v2iter_compare.py - compare V2ITER frames between Glide DLLs, frame by frame and region by
region, and tabulate the FPU control word each DLL left behind (README.md beside this file).

  python3 v2iter_compare.py --raw <dir>/raw --ref g2_3dfx --rep g2_3dfx_b --test g2_ours \\
      [--test g2_cand ...] --json <out.json> [--png <dir>]

<dir>/raw/<label>/frameNN.raw + R??.LOG are what v2iter_run.py brought back. For every frame it
reports: whether --ref is repeatable (--rep, and the in-run repeat frame), the pixels each --test
DLL changes against --ref (by region, and per channel how many went up or down, in 565 steps), which
of the DLL's own whole-number frames (model/round/floor) its fractional frame equals, whether the
x87 control word in force changed the picture, and - from the dither-off comb rows - the start
value each DLL's gradients effectively begin at, against the fractional value the program sent.
Pure host code: reads the frames, never the DLLs.

v2iter 3 adds scene B (frames 15-20: points and lines, grDrawPoint and grDrawLine). Its frames carry
the scene in bits 8-15 of the header's mode word; they are compared by REGIONS_B, and the within/cross
checks are made per scene. A v2iter 2 run (15 frames, scene A only) still reads.
"""
import argparse
import json
import os
import re
import struct
import sys

W, H = 640, 480
MODES = ("exact", "model", "round", "floor")
REGIONS = {                       # name: (x0, y0, x1, y1), half-open
    "comb": (0, 0, 640, 128),
    "shapes": (0, 128, 640, 256),
    "tex_modulate": (0, 256, 128, 384),
    "tex_alpha_blend": (128, 256, 256, 384),
    "tex_add": (256, 256, 384, 384),
    "particles": (384, 256, 512, 384),
    "tex_whole_control": (512, 256, 640, 384),
    "alpha_comb": (0, 384, 640, 448),
    "flat_steps": (0, 448, 160, 480),
    "flat_range": (160, 448, 320, 480),
    "whole_gouraud_control": (320, 448, 480, 480),
    "byte_roundtrip": (480, 448, 640, 480),
}
REGIONS_B = {                     # scene B (v2iter 3): points and lines
    "lines_comb": (0, 0, 640, 96),
    "lines_random": (0, 96, 640, 192),
    "points_grid": (0, 192, 640, 288),
    "points_steps": (0, 288, 320, 320),
    "points_range": (320, 288, 640, 320),
    "lines_range": (0, 320, 640, 352),
    "lines_alpha": (0, 352, 640, 416),
    "points_alpha": (0, 416, 640, 480),
}
SCENE_NAMES = ("A", "B")


def load(path):
    b = open(path, "rb").read()
    if len(b) != 32 + W * H * 2 or b[:4] != b"V2I1":
        raise SystemExit("not a V2ITER frame: %s" % path)
    api, n, fcw, dither, mode, ok, fnv = struct.unpack("<7I", b[4:32])
    px = struct.unpack("<%dH" % (W * H), b[32:])
    return {"api": api, "frame": n, "fcw": None if fcw == 0xFFFFFFFF else fcw, "dither": dither,
            "mode": MODES[mode & 0xFF], "scene": SCENE_NAMES[(mode >> 8) & 0xFF], "read_ok": ok,
            "fnv": fnv, "px": px}


def parse_log(path):
    out = {"fpu": [], "module": None, "frames": []}
    if not os.path.isfile(path):
        return out
    for line in open(path, "rb").read().decode("latin-1").splitlines():
        m = re.match(r"fpu (\S+) cw=([0-9a-f]{4}) sw=([0-9a-f]{4})", line)
        if m:
            out["fpu"].append({"where": m.group(1), "cw": m.group(2), "sw": m.group(3)})
        m = re.match(r"module (.+) size=(\d+)", line)
        if m:
            out["module"] = {"path": m.group(1), "size": int(m.group(2))}
        if line.startswith("grGlideGetVersion ") or line.startswith("grGetString"):
            out["version"] = line
        m = re.match(r"frame (\d+) fcw=([0-9a-f]+) dither=(\d) mode=(\w+) read=(\d) fnv=([0-9a-f]+)", line)
        if m:
            sc = re.search(r" scene=([AB])$", line)
            out["frames"].append({"frame": int(m.group(1)), "fcw": m.group(2), "dither": int(m.group(3)),
                                  "mode": m.group(4), "read": int(m.group(5)), "fnv": m.group(6),
                                  "scene": sc.group(1) if sc else "A"})
        m = re.match(r"scene A vertices=(\d+) ops=(\d+) fnv exact=([0-9a-f]+)", line)
        if m:
            out["scene_a"] = {"vertices": int(m.group(1)), "ops": int(m.group(2)), "fnv_exact": m.group(3)}
        if line.startswith("FAIL"):
            out["fail"] = line
    return out


def frames_of(raw, label):
    d = os.path.join(raw, label)
    fr = {}
    for name in sorted(os.listdir(d)):
        m = re.match(r"frame(\d\d)\.raw$", name)
        if m:
            fr[int(m.group(1))] = load(os.path.join(d, name))
    logs = [n for n in os.listdir(d) if n.upper().endswith(".LOG")]
    log = parse_log(os.path.join(d, logs[0])) if logs else {"fpu": [], "frames": []}
    return fr, log


def ch(p):
    return (p >> 11) & 31, (p >> 5) & 63, p & 31


def diff(a, b, region=None):
    """pixels where b differs from a; per channel up/down counts of b - a in 565 steps"""
    x0, y0, x1, y1 = region or (0, 0, W, H)
    n = 0
    up = [0, 0, 0]
    down = [0, 0, 0]
    big = 0
    mag = [0, 0, 0]
    for y in range(y0, y1):
        row = y * W
        for x in range(x0, x1):
            pa, pb = a[row + x], b[row + x]
            if pa == pb:
                continue
            n += 1
            ca, cb = ch(pa), ch(pb)
            worst = 0
            for i in range(3):
                d = cb[i] - ca[i]
                if d > 0:
                    up[i] += 1
                elif d < 0:
                    down[i] += 1
                mag[i] = max(mag[i], abs(d))
                worst = max(worst, abs(d) * (8 if i != 1 else 4))
            if worst > 8:
                big += 1
    return {"pixels": n, "up_rgb": up, "down_rgb": down, "max_step_rgb": mag, "over8_in_8bit": big}


def by_region(a, b, scene="A"):
    regions = REGIONS_B if scene == "B" else REGIONS
    return {name: diff(a, b, r)["pixels"] for name, r in regions.items()}


def comb_starts(px):
    """dither-off comb rows: the x where each channel first steps up, per row (None = no step)"""
    rows = []
    for k in range(32):
        y = 4 * k + 1
        row = [ch(px[y * W + x]) for x in range(W)]
        firsts = []
        for i in range(3):
            first = None
            for x in range(1, W):
                if row[x][i] != row[x - 1][i]:
                    first = x
                    break
            firsts.append(first)
        rows.append({"row": k, "start565": list(row[0]), "first_step_x": firsts})
    return rows


def comb_effective(px):
    """the start value each comb row behaves as if it began at, from where its channels step.
    Row k: R 32+k/32 -> 56+k/32, G 64+f -> 80+f (f = (11k mod 32)/32), B 96+f -> 120+f
    (f = (19k mod 32)/32) across 640 px. With dither off a channel steps where the iterated value
    crosses the next 565 threshold, so  start = threshold - slope * (x_step + c)  for the hardware's
    sampling offset c, which is the same for every DLL (it cancels in a comparison)."""
    out = []
    for k, row in enumerate(comb_starts(px)):
        sent = (32 + k / 32, 64 + ((k * 11) & 31) / 32, 96 + ((k * 19) & 31) / 32)
        slope = (24 / 640, 16 / 640, 24 / 640)
        unit = (8, 4, 8)
        eff = []
        for i in range(3):
            xs = row["first_step_x"][i]
            if xs is None:
                eff.append(None)
                continue
            thr = (row["start565"][i] + 1) * unit[i]
            eff.append(round(thr - slope[i] * xs, 4))
        out.append({"row": k, "sent": [round(v, 5) for v in sent], "effective": eff,
                    "first_step_x": row["first_step_x"]})
    return out


def to_rgb(px):
    out = bytearray(W * H * 3)
    for i, p in enumerate(px):
        r, g, b = ch(p)
        out[3 * i] = (r << 3) | (r >> 2)
        out[3 * i + 1] = (g << 2) | (g >> 4)
        out[3 * i + 2] = (b << 3) | (b >> 2)
    return bytes(out)


def diffmap(a, b):
    """black = equal; red = b's red lower, green = b's green lower, blue = b's blue lower;
    a channel HIGHER in b is drawn at half strength in the same colour, plus white for over 1 step"""
    out = bytearray(W * H * 3)
    for i, (pa, pb) in enumerate(zip(a, b)):
        if pa == pb:
            continue
        ca, cb = ch(pa), ch(pb)
        for c in range(3):
            d = cb[c] - ca[c]
            if d < 0:
                out[3 * i + c] = 255
            elif d > 0:
                out[3 * i + c] = 110
        if max(abs(cb[c] - ca[c]) for c in range(3)) > 1:
            out[3 * i:3 * i + 3] = b"\xff\xff\xff"
    return bytes(out)


def save_png(path, rgb):
    from PIL import Image
    Image.frombytes("RGB", (W, H), rgb).save(path, optimize=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--raw", required=True)
    ap.add_argument("--ref", required=True, help="the label of 3dfx's run")
    ap.add_argument("--rep", action="append", default=[], help="another run of 3dfx's DLL")
    ap.add_argument("--test", action="append", default=[], help="a run to compare with --ref")
    ap.add_argument("--json", required=True)
    ap.add_argument("--png", help="write renders and difference maps of frames 1 and 3 here")
    a = ap.parse_args()
    labels = [a.ref] + a.rep + a.test
    runs = {lab: frames_of(a.raw, lab) for lab in labels}
    res = {"ref": a.ref, "rep": a.rep, "test": a.test, "fpu": {}, "modules": {}, "frames": {},
           "within": {}, "fpu_effect": {}, "comb": {}}
    for lab in labels:
        fr, log = runs[lab]
        res["fpu"][lab] = log["fpu"]
        res["modules"][lab] = {"module": log.get("module"), "version": log.get("version"),
                               "fail": log.get("fail")}
    ref = runs[a.ref][0]
    for n in sorted(ref):
        f = ref[n]
        row = {"fcw": "inherit" if f["fcw"] is None else "%04x" % f["fcw"], "dither": f["dither"],
               "mode": f["mode"], "scene": f["scene"], "ref_fnv": "%08x" % f["fnv"]}
        for lab in a.rep:
            other = runs[lab][0].get(n)
            row["repeat_" + lab] = None if other is None else diff(f["px"], other["px"])["pixels"]
        for lab in a.test:
            other = runs[lab][0].get(n)
            if other is None:
                row[lab] = None
                continue
            d = diff(f["px"], other["px"])
            d["regions"] = by_region(f["px"], other["px"], f["scene"]) if d["pixels"] else {}
            row[lab] = d
        res["frames"]["%02d" % n] = row
    for lab in labels:
        fr = runs[lab][0]
        w = {}
        # which whole-number frame the fractional dither-off frame equals (frames found by meta)
        def find(fcw, dither, mode, scene="A"):
            for n, f in sorted(fr.items()):
                if f["fcw"] == fcw and f["dither"] == dither and f["mode"] == mode and f["scene"] == scene:
                    return n, f
            return None, None
        n_ex, ex = find(0x027F, 0, "exact")
        for mode in ("model", "round", "floor"):
            n_m, fm = find(0x027F, 0, mode)
            if ex and fm:
                d = diff(fm["px"], ex["px"])
                d["regions"] = by_region(fm["px"], ex["px"]) if d["pixels"] else {}
                w["exact_vs_" + mode + "_dither_off"] = d
        n4, ex4 = find(0x027F, 2, "exact")
        n4m, m4 = find(0x027F, 2, "model")
        if ex4 and m4:
            d = diff(m4["px"], ex4["px"])
            w["exact_vs_model_dither_4x4"] = d
        reps = [f for n, f in sorted(fr.items())
                if f["fcw"] == 0x027F and f["dither"] == 0 and f["mode"] == "exact" and f["scene"] == "A"]
        if len(reps) >= 2:
            w["in_run_repeat_dither_off"] = diff(reps[0]["px"], reps[-1]["px"])["pixels"]
        # scene B (v2iter 3): the same questions for points and lines
        nb, exb = find(0x027F, 0, "exact", "B")
        for mode in ("model", "round"):
            n_m, fm = find(0x027F, 0, mode, "B")
            if exb and fm:
                d = diff(fm["px"], exb["px"])
                d["regions"] = by_region(fm["px"], exb["px"], "B") if d["pixels"] else {}
                w["B_exact_vs_" + mode + "_dither_off"] = d
        repb = [f for n, f in sorted(fr.items())
                if f["fcw"] == 0x027F and f["dither"] == 0 and f["mode"] == "exact" and f["scene"] == "B"]
        if len(repb) >= 2:
            w["B_in_run_repeat_dither_off"] = diff(repb[0]["px"], repb[-1]["px"])["pixels"]
        res["within"][lab] = w
        eff = {}
        for n, f in sorted(fr.items()):
            if f["mode"] != "exact" or f["fcw"] in (0x027F,):
                continue
            n0, base = find(0x027F, f["dither"], "exact", f["scene"])
            if base is None:
                continue
            eff["%s%s_dither%d" % ("B_" if f["scene"] == "B" else "",
                                   "inherit" if f["fcw"] is None else "%04x" % f["fcw"], f["dither"])] = \
                diff(base["px"], f["px"])["pixels"]
        res["fpu_effect"][lab] = eff
        if ex:
            res["comb"][lab] = comb_effective(ex["px"])
        nm, fmod = find(0x027F, 0, "model")
        if fmod:
            res["comb"][lab + "/model"] = comb_effective(fmod["px"])
    # cross-DLL: does the test DLL's fractional frame equal the reference's whole-number frames?
    cross = {}

    def first(frames, mode, scene):
        for n, f in sorted(frames.items()):
            if f["fcw"] == 0x027F and f["dither"] == 0 and f["mode"] == mode and f["scene"] == scene:
                return f
        return None
    for lab in a.test:
        fr = runs[lab][0]
        for scene, pre in (("A", ""), ("B", "B_")):
            g = first(fr, "exact", scene)
            for mode in ("model", "round", "floor"):
                f = first(ref, mode, scene)
                if f and g:
                    cross["%s%s_exact_vs_%s_%s" % (pre, lab, a.ref, mode)] = diff(f["px"], g["px"])["pixels"]
            f = first(ref, "exact", scene)
            gm = first(fr, "model", scene)
            if f and gm:
                cross["%s%s_model_vs_%s_exact" % (pre, lab, a.ref)] = diff(f["px"], gm["px"])["pixels"]
    res["cross"] = cross
    with open(a.json, "w") as fh:
        json.dump(res, fh, indent=1)
    if a.png:
        os.makedirs(a.png, exist_ok=True)
        for n in (1, 3, 15, 16):
            if n not in ref:
                continue
            save_png(os.path.join(a.png, "%s_frame%02d.png" % (a.ref, n)), to_rgb(ref[n]["px"]))
            for lab in a.test:
                other = runs[lab][0].get(n)
                if other is None:
                    continue
                save_png(os.path.join(a.png, "%s_frame%02d.png" % (lab, n)), to_rgb(other["px"]))
                save_png(os.path.join(a.png, "diff_%s_vs_%s_frame%02d.png" % (lab, a.ref, n)),
                         diffmap(ref[n]["px"], other["px"]))
    # a short text summary
    print("frame fcw     dither mode   sc ref_fnv   " + "  ".join("%-24s" % t for t in a.rep + a.test))
    for k, row in res["frames"].items():
        cells = []
        for t in a.rep:
            cells.append("%-24s" % ("rep=%s" % row.get("repeat_" + t)))
        for t in a.test:
            d = row.get(t)
            cells.append("%-24s" % ("-" if d is None else "%d px dn%s up%s" % (d["pixels"], d["down_rgb"], d["up_rgb"])))
        print("%s    %-7s %d      %-6s %s  %s  %s" % (k, row["fcw"], row["dither"], row["mode"], row["scene"],
                                                    row["ref_fnv"], "  ".join(cells)))
    for lab, w in res["within"].items():
        print("within", lab, {k: (v["pixels"] if isinstance(v, dict) else v) for k, v in w.items()})
    for lab, e in res["fpu_effect"].items():
        print("fpu effect", lab, e)
    print("cross", res["cross"])


if __name__ == "__main__":
    main()
