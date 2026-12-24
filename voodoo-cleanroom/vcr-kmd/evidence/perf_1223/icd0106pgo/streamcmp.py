#!/usr/bin/env python3
"""streamcmp.py - compare two recorded Glide call streams frame by frame (d3wine.sh's frames.txt).

    streamcmp.py <run A dir> <run B dir> [--json out] [--max N]
    streamcmp.py --vdump <run A dir> <run B dir> [--frames a-b]   value-level diff of two vertex dumps

A frame line holds, for one grBufferSwap, the frame's own FNV-1a hashes of the vertex stream (every
enabled layout parameter's bytes of every vertex, and each draw call's kind, mode and count), of the
effective Glide state at each draw, and of every texture level downloaded, plus the counts. Two runs
are compared position by position when they have the same number of frames, and by content alignment
(difflib on the full frame keys) otherwise, so a different number of loading frames shows as an offset
and not as a stream of differences.

--vdump: both runs dumped the vertex words of the same frames (D3W_VDUMP=a-b); prints, per frame,
how many draw calls and vertex words differ, the largest absolute and relative difference per
parameter (the words read as IEEE floats), and the first differing vertices.

    streamcmp.py --set --base <plain run>... --cand <run>... [--frame N] [--split K] [--json out]

--set: for when the SAME DLL does not give the same stream twice (DOOM 3 under Wine). The base runs
(one build, several runs) define the run-to-run variance: every vertex word and state entry of frame
N (default 2155) whose value differs between any two base runs. Each candidate run is then compared
with the first base run, and its differences are split into EXPLAINED (at a position the base runs
also disagree on) and UNEXPLAINED (at a position where every base run agrees): only the latter can be
the build's doing. Frame N's call structure must be the same in every run, or nothing is compared.
Also, from frames.txt: frames 1..K-1 (default K = N) must be identical in every run.
Unexplained differences are split into colour (a/rgb/pargb words, constant/fog colour state) and
everything else. Exit 0: none unexplained; 2: colour only; 1: anything else or a structure mismatch.
"""
import argparse
import difflib
import json
import math
import struct
import sys
from collections import defaultdict
from pathlib import Path

PARAMS = {0x01: "xy", 0x02: "z", 0x03: "w", 0x04: "q", 0x05: "fog", 0x10: "a", 0x20: "rgb",
          0x30: "pargb", 0x40: "st0", 0x41: "st1", 0x42: "st2", 0x50: "q0", 0x51: "q1", 0x52: "q2"}


def frames(d):
    res = []
    for ln in (Path(d) / "frames.txt").read_text().splitlines():
        p = ln.split()
        if len(p) != 19 or p[0] != "F" or p[2:16:2] != ["v", "c", "d", "t", "tb", "tp", "tu"]:
            continue
        res.append({"n": int(p[1]), "v": int(p[3]), "c": int(p[5]), "d": int(p[7]), "t": int(p[9]),
                    "tb": int(p[11]), "tp": int(p[13]), "tu": int(p[15]),
                    "fh": p[16], "fsh": p[17], "fth": p[18]})
    return res


def key(f):
    return (f["v"], f["c"], f["d"], f["t"], f["tb"], f["fh"], f["fsh"], f["fth"])


def compare(a, b):
    out = {"frames_a": len(a), "frames_b": len(b)}
    if not a or not b:
        out["verdict"] = "NO FRAMES in %s - nothing was compared" % ("A" if not a else "B")
        return out
    if len(a) == len(b):
        diff = defaultdict(list)
        for x, y in zip(a, b):
            for k, name in (("fh", "vertex"), ("fsh", "state"), ("fth", "texture")):
                if x[k] != y[k]:
                    diff[name].append(x["n"])
            if (x["v"], x["c"], x["d"], x["t"], x["tb"]) != (y["v"], y["c"], y["d"], y["t"], y["tb"]):
                diff["counts"].append(x["n"])
        anyd = sorted(set(n for v in diff.values() for n in v))
        out.update({"mode": "positional", "frames_differing": len(anyd),
                    "first_differing": anyd[:10], "last_differing": anyd[-1] if anyd else None,
                    "by_kind": {k: len(v) for k, v in diff.items()},
                    "first_by_kind": {k: v[:5] for k, v in diff.items()}})
        if not anyd:
            out["verdict"] = "IDENTICAL: every frame's vertex, state and texture hash and every count"
            return out
    sm = difflib.SequenceMatcher(None, [key(f) for f in a], [key(f) for f in b], autojunk=False)
    blocks = [m for m in sm.get_matching_blocks() if m.size]
    matched = sum(m.size for m in blocks)
    out.update({"aligned_matching_frames": matched,
                "aligned_blocks": [(a[m.a]["n"], b[m.b]["n"], m.size) for m in blocks[:20]],
                "unmatched_a": len(a) - matched, "unmatched_b": len(b) - matched})
    if "verdict" not in out:
        out["verdict"] = ("DIFFERENT: %d of %d frames (positional)" % (out["frames_differing"], len(a))
                          if out.get("mode") == "positional" else
                          "DIFFERENT FRAME COUNT: %d vs %d, %d frames match by content" % (len(a), len(b), matched))
    return out


def f32(w):
    return struct.unpack("<f", struct.pack("<I", int(w, 16)))[0]


def vdump(path, lo, hi):
    """{frame: [(call, kind, mode, count, [(param, [words])...]) ...]}"""
    res = defaultdict(list)
    cur = None
    for ln in open(path):
        if ln.startswith("C "):
            p = ln.split()
            fr = int(p[1])
            cur = None
            if lo <= fr <= hi:
                cur = [int(p[2]), int(p[3]), int(p[4]), int(p[5]), [], {}]
                res[fr].append(cur)
        elif ln.startswith("S"):
            if cur is not None:
                for tok in ln.split()[1:]:
                    if tok == "FULL":
                        cur[5]["FULL"] = "1"
                    else:
                        k, v = tok.split(":")
                        cur[5][k] = v
        elif cur is not None and ln.strip():
            v = []
            for tok in ln.split():
                pid, ws = tok.split(":")
                v.append((int(pid, 16), ws.split(",")))
            cur[4].append(v)
    return res


def vcompare(da, db, lo, hi, show=5):
    A, B = vdump(Path(da) / "vdump.txt", lo, hi), vdump(Path(db) / "vdump.txt", lo, hi)
    report = {}
    for fr in sorted(set(A) | set(B)):
        ca, cb = A.get(fr, []), B.get(fr, [])
        r = {"calls_a": len(ca), "calls_b": len(cb), "calls_differing": 0, "words": 0,
             "words_differing": 0, "max_abs": {}, "max_rel": {}, "max_ulp": {}, "examples": [],
             "state_calls_differing": 0, "state_entries_differing": defaultdict(int), "state_examples": []}
        for x, y in zip(ca, cb):
            if x[5] != y[5]:
                r["state_calls_differing"] += 1
                for k in sorted(set(x[5]) | set(y[5])):
                    if x[5].get(k) != y[5].get(k):
                        r["state_entries_differing"][k] += 1
                        if len(r["state_examples"]) < show:
                            r["state_examples"].append({"call": x[0], "entry": k, "a": x[5].get(k), "b": y[5].get(k)})
            if x[1:4] != y[1:4] or len(x[4]) != len(y[4]):
                r["calls_differing"] += 1
                if len(r["examples"]) < show:
                    r["examples"].append({"call": x[0], "a": x[1:4], "b": y[1:4], "verts": (len(x[4]), len(y[4]))})
                continue
            cd = False
            for vi, (va, vb) in enumerate(zip(x[4], y[4])):
                for (pa, wa), (pb, wb) in zip(va, vb):
                    for wi, (u, w) in enumerate(zip(wa, wb)):
                        r["words"] += 1
                        if u == w:
                            continue
                        cd = True
                        r["words_differing"] += 1
                        fa, fb = f32(u), f32(w)
                        nm = PARAMS.get(pa, hex(pa)) + ("[%d]" % wi if len(wa) > 1 else "")
                        ab = abs(fa - fb) if math.isfinite(fa) and math.isfinite(fb) else float("inf")
                        rel = ab / max(abs(fa), abs(fb)) if max(abs(fa), abs(fb)) > 0 else 0.0
                        ulp = abs(int(u, 16) - int(w, 16))
                        if ab > r["max_abs"].get(nm, (0,))[0]:
                            r["max_abs"][nm] = (ab, fa, fb, x[0], vi)
                        r["max_rel"][nm] = max(r["max_rel"].get(nm, 0.0), rel)
                        r["max_ulp"][nm] = max(r["max_ulp"].get(nm, 0), ulp)
                        if len(r["examples"]) < show:
                            r["examples"].append({"call": x[0], "vertex": vi, "param": nm, "a": fa, "b": fb,
                                                  "a_hex": u, "b_hex": w})
            if cd:
                r["calls_differing"] += 1
        report[fr] = r
    return report


COLOUR_PARAMS = (0x10, 0x20, 0x30)                    # a, rgb, pargb
COLOUR_STATE = ("grConstantColorValueExt", "grConstantColorValue", "grFogColorValue")


def chan_delta(a, b):
    """largest per-byte difference of two packed 32-bit colours (hex strings)"""
    x, y = int(a, 16), int(b, 16)
    return max(abs(((x >> s) & 255) - ((y >> s) & 255)) for s in (0, 8, 16, 24))


def flat(run, fr):
    """frame fr of run/vdump.txt in stream order: call keys, state dicts, vertex words, word positions"""
    calls = vdump(Path(run) / "vdump.txt", fr, fr).get(fr, [])
    keys = [tuple(c[1:4]) + (len(c[4]),) for c in calls]
    states = [c[5] for c in calls]
    words, where = [], []
    for c in calls:
        for vi, v in enumerate(c[4]):
            for pid, ws in v:
                for wi, w in enumerate(ws):
                    words.append(w)
                    where.append((c[0], vi, pid, wi))
    return keys, states, words, where


def setcmp(base, cands, fr, split, show=6):
    out = {"frame": fr, "base": [str(b) for b in base], "cand": [str(c) for c in cands]}
    # frames.txt: the early frames must be identical everywhere
    early = {}
    F0 = frames(base[0])
    for r in list(base[1:]) + list(cands):
        F = frames(r)
        if len(F) != len(F0):
            early[str(r)] = "frame count %d vs %d" % (len(F), len(F0))
            continue
        bad = [x["n"] for x, y in zip(F0, F) if x["n"] < split and key(x) != key(y)]
        late = [x["n"] for x, y in zip(F0, F) if x["n"] >= split and key(x) != key(y)]
        early[str(r)] = {"frames_before_%d_differing" % split: len(bad), "first": bad[:5],
                         "frames_from_%d_differing" % split: len(late), "of": sum(1 for x in F0 if x["n"] >= split)}
    out["frames_txt_vs_base0"] = early
    names = {}
    ids = Path(base[0]) / "rec" / "glide3rec_ids.txt"
    if ids.is_file():
        names = dict(ln.split(None, 1) for ln in ids.read_text().split("\n") if ln.strip())
        names = {k: v.strip() for k, v in names.items()}
    B = [flat(b, fr) for b in base]
    k0, s0, w0, where = B[0]
    out["calls"], out["words"] = len(k0), len(w0)
    for i, (k, s, w, _) in enumerate(B[1:], 1):
        if k != k0 or len(w) != len(w0):
            out["verdict"] = "BASE RUNS DIFFER IN STRUCTURE at frame %d (%s) - nothing compared" % (fr, base[i])
            return out
    var_w = set()
    for (_, _, w, _) in B[1:]:
        var_w.update(i for i, (x, y) in enumerate(zip(w0, w)) if x != y)
    var_s = set()
    for (_, s, _, _) in B[1:]:
        for ci, (x, y) in enumerate(zip(s0, s)):
            for kk in set(x) | set(y):
                if x.get(kk) != y.get(kk):
                    var_s.add((ci, kk))
    vp = defaultdict(int)
    for i in var_w:
        vp[PARAMS.get(where[i][2], hex(where[i][2]))] += 1
    out["base_variance"] = {"words": len(var_w), "by_param": dict(vp), "state_entries": len(var_s),
                            "state_by_entry": dict(sorted(defaultdict(int, {}).items()))}
    se = defaultdict(int)
    for ci, kk in var_s:
        se[kk] += 1
    out["base_variance"]["state_by_entry"] = dict(sorted(se.items(), key=lambda kv: -kv[1])[:12])
    res = {}
    for c in cands:
        k, s, w, _ = flat(c, fr)
        r = {"calls": len(k), "words": len(w)}
        if k != k0 or len(w) != len(w0):
            r["verdict"] = "STRUCTURE DIFFERS from the base at frame %d (calls %d vs %d) - not compared" % (
                fr, len(k), len(k0))
            res[str(c)] = r
            continue
        d = [i for i, (x, y) in enumerate(zip(w0, w)) if x != y]
        un = [i for i in d if i not in var_w]
        r["words_differing"], r["explained"], r["unexplained"] = len(d), len(d) - len(un), len(un)
        up = defaultdict(int)
        mx = {}
        for i in un:
            nm = PARAMS.get(where[i][2], hex(where[i][2]))
            up[nm] += 1
            ulp = abs(int(w0[i], 16) - int(w[i], 16))
            if ulp > mx.get(nm, (0,))[0]:
                mx[nm] = (ulp, f32(w0[i]), f32(w[i]), where[i][0], where[i][1])
        r["unexplained_by_param"] = dict(up)
        r["unexplained_max"] = {nm: {"ulp_or_int_delta": v[0], "base": v[1], "cand": v[2], "call": v[3], "vertex": v[4]}
                                for nm, v in mx.items()}
        r["unexplained_examples"] = [{"call": where[i][0], "vertex": where[i][1],
                                      "param": PARAMS.get(where[i][2], hex(where[i][2])), "word": where[i][3],
                                      "base_hex": w0[i], "cand_hex": w[i]} for i in un[:show]]
        sd = []
        for ci, (x, y) in enumerate(zip(s0, s)):
            for kk in sorted(set(x) | set(y)):
                if x.get(kk) != y.get(kk):
                    sd.append((ci, kk, x.get(kk), y.get(kk)))
        sun = [t for t in sd if (t[0], t[1]) not in var_s]
        r["state_entries_differing"], r["state_unexplained"] = len(sd), len(sun)
        r["state_unexplained_examples"] = [{"call_index": t[0], "entry": t[1], "fn": names.get(t[1].split("/")[0]),
                                            "base": t[2], "cand": t[3]} for t in sun[:show]]
        # colour or not: DOOM 3's own run-to-run variance under Wine is colour (the plain base runs differ in
        # 11,753 packed-colour words, every one by exactly 4 per channel, and nothing else), so an unexplained
        # COLOUR difference and an unexplained geometry/state one are different findings
        geo = [i for i in un if where[i][2] not in COLOUR_PARAMS]
        col = [i for i in un if where[i][2] in COLOUR_PARAMS]
        r["unexplained_geometry_words"], r["unexplained_colour_words"] = len(geo), len(col)
        r["unexplained_packed_colour_max_channel_delta"] = max(
            [chan_delta(w0[i], w[i]) for i in col if where[i][2] == 0x30] or [0])
        scol = [t for t in sun if names.get(t[1].split("/")[0]) in COLOUR_STATE]
        r["state_unexplained_colour"], r["state_unexplained_other"] = len(scol), len(sun) - len(scol)
        r["state_unexplained_colour_max_channel_delta"] = max(
            [chan_delta(t[2].split(",")[-1], t[3].split(",")[-1]) for t in scol if t[2] and t[3]] or [0])
        if not un and not sun:
            r["verdict"] = "NO UNEXPLAINED DIFFERENCE at frame %d" % fr
        elif not geo and not r["state_unexplained_other"]:
            r["verdict"] = ("COLOUR ONLY at frame %d: %d packed/float colour words (max channel delta %d), %d colour "
                            "state entries (max channel delta %d); every geometry word and other state entry equal"
                            % (fr, len(col), r["unexplained_packed_colour_max_channel_delta"], len(scol),
                               r["state_unexplained_colour_max_channel_delta"]))
        else:
            r["verdict"] = "UNEXPLAINED at frame %d: %d geometry words, %d colour words, %d non-colour state entries" % (
                fr, len(geo), len(col), r["state_unexplained_other"])
        res[str(c)] = r
    out["candidates"] = res
    out["verdict"] = "; ".join("%s: %s" % (Path(c).name, res[str(c)]["verdict"]) for c in cands)
    return out


def main():
    if "--set" in sys.argv:
        ap = argparse.ArgumentParser()
        ap.add_argument("--set", action="store_true")
        ap.add_argument("--base", nargs="+", required=True)
        ap.add_argument("--cand", nargs="+", required=True)
        ap.add_argument("--frame", type=int, default=2155)
        ap.add_argument("--split", type=int)
        ap.add_argument("--json")
        a = ap.parse_args()
        if len(a.base) < 2:
            sys.exit("--set needs at least two base runs: one run cannot show its own variance")
        out = setcmp(a.base, a.cand, a.frame, a.split or a.frame)
        print(json.dumps(out, indent=1))
        if a.json:
            Path(a.json).write_text(json.dumps(out, indent=1) + "\n")
        # exit 0: no unexplained difference anywhere; 2: unexplained COLOUR differences only (game-side
        # light colours look exactly like this - judge them, do not read 2 as identical); 1: anything else
        cands = out.get("candidates", {}).values()
        early_ok = bool(out.get("candidates")) and all(
            isinstance(v, dict) and v.get("frames_before_%d_differing" % (a.split or a.frame)) == 0
            for v in out["frames_txt_vs_base0"].values())
        if not early_ok or not all(r.get("verdict", "").startswith(("NO UNEXPLAINED", "COLOUR ONLY")) for r in cands):
            return 1
        return 0 if all(r["verdict"].startswith("NO UNEXPLAINED") for r in cands) else 2
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--json")
    ap.add_argument("--vdump", action="store_true")
    ap.add_argument("--frames", default="1-1000000")
    a = ap.parse_args()
    if a.vdump:
        lo, hi = (int(x) for x in a.frames.split("-"))
        rep = vcompare(a.a, a.b, lo, hi)
        for fr, r in rep.items():
            print("frame %d: calls %d/%d, %d calls differ, %d of %d vertex words differ" % (
                fr, r["calls_a"], r["calls_b"], r["calls_differing"], r["words_differing"], r["words"]))
            for nm in sorted(r["max_abs"]):
                ab, fa, fb, call, vi = r["max_abs"][nm]
                print("   %-8s max |diff| %.9g (%.9g vs %.9g, call %d vertex %d), max rel %.3g, max %d ulp" % (
                    nm, ab, fa, fb, call, vi, r["max_rel"][nm], r["max_ulp"][nm]))
            for e in r["examples"][:3]:
                print("   e.g.", e)
            if r["state_calls_differing"]:
                print("   state differs in %d calls; entries (fn/key: calls) %s" % (
                    r["state_calls_differing"], dict(sorted(r["state_entries_differing"].items(), key=lambda kv: -kv[1])[:12])))
                for e in r["state_examples"][:3]:
                    print("   e.g.", e)
        if a.json:
            Path(a.json).write_text(json.dumps({str(k): v for k, v in rep.items()}, indent=1) + "\n")
        return 0
    A, B = frames(a.a), frames(a.b)
    out = compare(A, B)
    out["a"], out["b"] = str(a.a), str(a.b)
    out["totals_a"] = {k: sum(f[k] for f in A) for k in ("v", "c", "d", "t", "tb", "tp", "tu")}
    out["totals_b"] = {k: sum(f[k] for f in B) for k in ("v", "c", "d", "t", "tb", "tp", "tu")}
    print(json.dumps(out, indent=1))
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1) + "\n")
    return 0 if out["verdict"].startswith("IDENTICAL") else 1


if __name__ == "__main__":
    sys.exit(main())
