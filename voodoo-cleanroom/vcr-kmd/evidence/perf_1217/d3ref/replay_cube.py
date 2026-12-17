#!/usr/bin/env python3
"""Replay DOOM 3 cube-map draws from d3dump.dll's record through the TRUE RETROGL_CUBEMAP=face binner
(harness/cubereplay.c, the fork's own driver files compiled natively) and compare what it hands the chip
with what OpenGL draws, pixel by pixel.

  replay_cube.py [--prior] <cubedraws.bin> <seq,seq,...> <out dir> [x0 y0 x1 y1]

Both sides are rasterised here in numpy, in draw order, with each draw's culling and depth test (depth
writes as recorded; the depth buffer starts at 1.0, i.e. the draws are compared with each other only):
  - GL: the original triangles; per pixel the direction is interpolated perspective-correctly and the
    face and (s, t) come from table 3.21 - what a conformant OpenGL draws (q ignored);
  - face: the triangles the binner gave the chip, each with its face texture; per pixel (sow, tow, oow)
    of the cube's slot interpolated linearly in screen space and divided (the chip's per-TMU W).
Writes <out>/gl_faces.png and <out>/face_faces.png (each face's colour where a fragment of it passed,
summed), <out>/diff.png, and a text report <out>/replay.txt (counts per face, the pixels where the two
disagree on which faces reach them, and the chip draws in order)."""
import os
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import dumpcube as dc  # noqa: E402

WT = Path(__file__).resolve().parents[5]           # the worktree root (tests/ lives there)
sys.path.insert(0, str(WT / "tests" / "python"))
import test_icd_cubeface_real_driver as recipe  # noqa: E402
import test_icd_cubeface_raster_real as rr  # noqa: E402

NAMES = ["+X", "-X", "+Y", "-Y", "+Z", "-Z"]
COLOURS = np.array([(255, 0, 0), (0, 255, 255), (0, 255, 0), (255, 0, 255), (0, 0, 255), (255, 255, 0)], float)
GL_CCW, GL_FRONT, GL_BACK, GL_FRONT_AND_BACK = 0x0901, 0x0404, 0x0405, 0x0408
GR_CULL_NEGATIVE, GR_CULL_POSITIVE = 1, 2
PRIOR = False
DEPTH_MAX = float(0xFFFFFF)                          # 24-bit Z (32-bit colour on the V5)


def build(out):
    fork, cc = recipe._fork(), recipe._cc()
    out.mkdir(parents=True, exist_ok=True)
    exe = out / "cubereplay"
    if exe.exists():
        return exe
    srcdir = fork / rr.GLIDE
    common = rr._common_objects(fork, cc, out)
    (out / "cubeface_extract.inc").write_text(recipe._extract_src((srcdir / "fxsetup.c").read_text(errors="replace")))
    (out / "raster_extract.inc").write_text(rr._raster_extract((srcdir / "fxsetup.c").read_text(errors="replace")))
    flags, inc = rr._flags_and_inc(fork, out)
    inc = ["-I", str(srcdir)] + inc
    objs = list(common)
    for s in recipe.DRIVER_SOURCES:
        objs.append(rr._cc_obj(cc, flags, inc, srcdir / f"{s}.c", out / f"{s}.o"))
    r = subprocess.run([cc, *flags, *inc, str(HERE / "harness" / "cubereplay.c"), *objs, "-o", str(exe), "-lm",
                        "-no-pie", "-Wl,--unresolved-symbols=ignore-all"], capture_output=True, text=True)
    if r.returncode:
        sys.exit("the replay harness did not build:\n" + r.stderr[-3000:])
    head = subprocess.run(["git", "-C", str(fork), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    (out / "fork_head.txt").write_text(f"{fork}\n{head}\n")
    return exe


def mesa_vertices(d):
    """per vertex, in float32 as Mesa's tnl computes them: clip, texcoord (s, t, r, q) of GL_REFLECTION_MAP
    through the texture matrix, and the emit's window (x, y, ooz, oow) with y up"""
    f4 = np.float32
    pos = d["pos"].astype(f4)
    mv, proj, tm = d["mv"].astype(f4), d["proj"].astype(f4), d["tm"].astype(f4)
    eye = pos @ mv.T
    clip = pos @ (proj @ mv).T
    nmat = np.linalg.inv(d["mv"][:3, :3]).T.astype(f4)
    n = d["normal"].astype(f4) @ nmat.T
    u = eye[:, :3] / eye[:, 3:4]
    u = u / np.sqrt((u * u).sum(axis=1, keepdims=True))
    f = u - n * (f4(2) * (n * u).sum(axis=1, keepdims=True))
    tc = np.hstack([f, np.ones((len(f), 1), f4)]) @ tm.T
    vx, vy, vw, vh = d["viewport"]
    n0, f0 = d["depth_range"]
    oow = f4(1) / clip[:, 3]
    ndc = clip[:, :3] * oow[:, None]
    win = np.stack([f4(vw / 2) * ndc[:, 0] + f4(vx + vw / 2), f4(vh / 2) * ndc[:, 1] + f4(vy + vh / 2),
                    f4(DEPTH_MAX * (f0 - n0) / 2) * ndc[:, 2] + f4(DEPTH_MAX * ((f0 - n0) / 2 + n0)), oow], axis=1)
    winmap = np.zeros(16, f4)
    winmap[0], winmap[12] = vw / 2, vx + vw / 2
    winmap[5], winmap[13] = vh / 2, vy + vh / 2
    winmap[10], winmap[14] = DEPTH_MAX * (f0 - n0) / 2, DEPTH_MAX * ((f0 - n0) / 2 + n0)
    winmap[15] = 1
    return clip.astype(f4), tc.astype(f4), win.astype(f4), winmap


def write_input(path, draws):
    with open(path, "wb") as fo:
        fo.write(b"CRPL" + struct.pack("<i", len(draws)))
        fo.write(mesa_vertices(draws[0])[3].tobytes())
        for d in draws:
            clip, tc, win, _ = mesa_vertices(d)
            idx = d["indices"].astype("<i4")
            fo.write(struct.pack("<13i", d["seq"], len(clip), len(idx), d["cull"], d["cull_mode"], d["front_face"],
                                 d["depth_test"], d["depth_func"], d["depth_mask"], d["blend"], d["blend_src"],
                                 d["blend_dst"], d["color_mask"]))
            fo.write(struct.pack("<4f", *d["color"]))
            fo.write(np.hstack([clip, tc, win]).astype("<f4").tobytes())
            fo.write(idx.tobytes())


def read_output(path):
    buf = open(path, "rb").read()
    pos, recs = 0, []
    while pos < len(buf):
        assert buf[pos:pos + 4] == b"TRIS"
        seq, face, cull, zfunc, bias, mode, n, state = struct.unpack_from("<8i", buf, pos + 4)
        ss, ts = struct.unpack_from("<2f", buf, pos + 36)
        v = np.frombuffer(buf, "<f4", 10 * n, pos + 44).reshape(n, 10).astype(np.float64)
        pos += 44 + 40 * n
        recs.append(dict(seq=seq, face=face, cull=cull, zfunc=zfunc, bias=bias, mode=mode, n=n, state=state,
                         ss=ss, ts=ts, v=v))
    return recs


def gl_face(r):
    a = np.abs(r)
    ax = np.where((a[..., 0] >= a[..., 1]) & (a[..., 0] >= a[..., 2]), 0, np.where(a[..., 1] >= a[..., 2], 1, 2))
    neg = np.take_along_axis(r, ax[..., None], -1)[..., 0] < 0
    return 2 * ax + neg


def gl_st(r, face):
    """table 3.21: (s, t) of direction r on its face"""
    x, y, z = r[..., 0], r[..., 1], r[..., 2]
    sc = np.select([face == 0, face == 1, face == 2, face == 3, face == 4, face == 5], [-z, z, x, x, x, -x])
    tc = np.select([face == 0, face == 1, face == 2, face == 3, face == 4, face == 5], [-y, -y, z, -z, -y, -y])
    ma = np.abs(np.take_along_axis(r, (face // 2)[..., None], -1)[..., 0])
    return (sc / ma + 1) / 2, (tc / ma + 1) / 2


class Raster:
    """an additive frame: per pixel the faces whose fragments passed, a depth buffer, and the last (s, t)"""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.depth = np.full((h, w), np.inf)
        self.hits = np.zeros((6, h, w), np.int32)
        self.st = np.full((6, h, w, 2), np.nan)
        self.owner = {}

    def tri(self, P, z, attrs, zfunc, zmask, tag, shade, depth_only=False):
        """P: 3x2 window (y up); z: 3 depths; attrs: 3xk, interpolated linearly in screen space;
        shade(attrs per pixel) -> (face, s, t)"""
        x0, x1 = int(np.floor(P[:, 0].min())), int(np.ceil(P[:, 0].max()))
        y0, y1 = int(np.floor(P[:, 1].min())), int(np.ceil(P[:, 1].max()))
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, self.w - 1), min(y1, self.h - 1)
        if x0 > x1 or y0 > y1:
            return 0
        X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        (ax, ay), (bx, by), (cx, cy) = P
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if area == 0:
            return 0
        l0 = ((bx - X) * (cy - Y) - (cx - X) * (by - Y)) / area
        l1 = ((cx - X) * (ay - Y) - (ax - X) * (cy - Y)) / area
        l2 = 1 - l0 - l1
        inside = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
        if not inside.any():
            return 0
        zz = l0 * z[0] + l1 * z[1] + l2 * z[2]
        rows = self.h - 1 - (np.arange(y0, y1 + 1))
        cur = self.depth[rows[:, None], np.arange(x0, x1 + 1)[None, :]]
        ok = inside & ({"LEQUAL": zz <= cur, "LESS": zz < cur, "EQUAL": zz == cur, "ALWAYS": True}[zfunc]
                       if zfunc != "ALWAYS" else inside)
        if not ok.any():
            return 0
        A = l0[..., None] * attrs[0] + l1[..., None] * attrs[1] + l2[..., None] * attrs[2]
        face, s, t = shade(A)
        ys, xs = np.nonzero(ok)
        R, C = rows[ys], x0 + xs
        if zmask:
            self.depth[R, C] = zz[ys, xs]
        if depth_only:
            return len(ys)
        f = face[ys, xs] if np.ndim(face) else np.full(len(ys), face)
        np.add.at(self.hits, (f, R, C), 1)
        self.st[f, R, C, 0] = s[ys, xs]
        self.st[f, R, C, 1] = t[ys, xs]
        return len(ys)


def gl_cull(area, d):
    if not d["cull"]:
        return False
    front = (area > 0) == (d["front_face"] == GL_CCW)
    return {GL_FRONT: front, GL_BACK: not front, GL_FRONT_AND_BACK: True}[d["cull_mode"]]


def main():
    global PRIOR
    args = [a for a in sys.argv[1:] if a != "--prior"]
    PRIOR = "--prior" in sys.argv
    dump, seqs, out = args[0], [int(s) for s in args[1].split(",")], Path(args[2])
    region = tuple(int(v) for v in args[3:7]) if len(args) >= 7 else None
    draws, _ = dc.load(dump)
    by = {d["seq"]: d for d in draws}
    sel = [by[s] for s in seqs]
    exe = build(out / "build")
    write_input(out / "replay_in.bin", sel)
    r = subprocess.run([str(exe), str(out / "replay_in.bin"), str(out / "replay_out.bin")], capture_output=True,
                       text=True, timeout=300)
    if r.returncode:
        sys.exit(f"the replay failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
    recs = read_output(out / "replay_out.bin")
    vw, vh = sel[0]["viewport"][2:]
    rep = [r.stdout.strip()] + ([r.stderr.strip()] if r.stderr.strip() else [])

    # Both rasters, draw by draw. With --prior each draw's own triangles go first as a depth-only pass
    # (the draw's culling, depth function and writes): DOOM 3's post-process glass draws its
    # "maskcolor / makealpha" stage, LEQUAL with depth writes, right before the reflection stage.
    gl = Raster(vw, vh)
    fm = Raster(vw, vh)
    zname = {1: "LESS", 2: "EQUAL", 3: "LEQUAL", 7: "ALWAYS"}
    seen = {}

    def gl_shade(A):
        rr_ = A[..., :3] / A[..., 3:4]
        fc = gl_face(rr_)
        s, t = gl_st(rr_, fc)
        return fc, s, t

    def originals(d, R, depth_only):
        clip, tc, win, _ = mesa_vertices(d)
        tcd = tc.astype(np.float64)
        zf = dc.gl(d["depth_func"]) if d["depth_test"] else "ALWAYS"
        drawn = culled = px = 0
        for a, b, c in d["indices"].reshape(-1, 3):
            P = win[[a, b, c], :2].astype(np.float64)
            area = (P[1, 0] - P[0, 0]) * (P[2, 1] - P[0, 1]) - (P[2, 0] - P[0, 0]) * (P[1, 1] - P[0, 1])
            if gl_cull(area, d):
                culled += 1
                continue
            oow = win[[a, b, c], 3].astype(np.float64)
            attrs = np.hstack([tcd[[a, b, c], :3] * oow[:, None], oow[:, None]])
            px += R.tri(P, win[[a, b, c], 2].astype(np.float64), attrs, zf, d["depth_mask"], d["seq"], gl_shade,
                        depth_only=depth_only)
            drawn += 1
        return drawn, culled, px

    for d in sel:
        if PRIOR:
            originals(d, gl, True)
            originals(d, fm, True)
        drawn, culled, px = originals(d, gl, False)
        rep.append(f"GL draw {d['seq']}: {drawn} triangle(s) drawn, {culled} culled, {px} fragment(s) passed")
        fpx = ppx = 0
        for rec in [q for q in recs if q["seq"] == d["seq"]]:
            v = rec["v"]
            n_drawn = n_culled = 0
            zmask, crgb = rec["state"] & 1, (rec["state"] >> 1) & 1
            for k in range(0, rec["n"] - 2, 3):
                T = v[k:k + 3]
                P = T[:, :2]
                area = (P[1, 0] - P[0, 0]) * (P[2, 1] - P[0, 1]) - (P[2, 0] - P[0, 0]) * (P[1, 1] - P[0, 1])
                if (rec["cull"] == GR_CULL_POSITIVE and area > 0) or (rec["cull"] == GR_CULL_NEGATIVE and area < 0):
                    n_culled += 1
                    continue
                face = rec["face"]

                def shade(A, face=face, ss=rec["ss"], ts=rec["ts"]):
                    return face, A[..., 0] / A[..., 2] / ss, A[..., 1] / A[..., 2] / ts
                got = fm.tri(P, T[:, 2] + rec["bias"], T[:, 4:7], zname.get(rec["zfunc"], "LEQUAL"), zmask,
                             rec["seq"], shade, depth_only=not crgb)
                fpx += got if crgb else 0          # a depth-only prime colours nothing
                ppx += 0 if crgb else got
                n_drawn += 1
            seen.setdefault(rec["seq"], []).append(
                f"face {NAMES[rec['face']] if rec['face'] >= 0 else rec['face']}: {rec['n'] // 3} tri(s), "
                f"{n_drawn} drawn {n_culled} culled, cull {rec['cull']} zfunc {rec['zfunc']} bias {rec['bias']}"
                f"{'' if zmask else ' no-zwrite'}{'' if crgb else ' depth-only'}")
        rep.append(f"face draw {d['seq']}: {fpx} fragment(s) passed"
                   + (f" (plus {ppx} depth-only, the binner's prime of its split triangles)" if ppx else ""))
    for s in seqs:
        rep.append(f"face draw {s}: " + "; ".join(seen.get(s, ["nothing handed to the chip"])))

    def img(R):
        im = np.minimum((R.hits[:, :, :, None] > 0) * COLOURS[:, None, None, :], 255).sum(axis=0)
        return np.clip(im, 0, 255).astype(np.uint8)
    from PIL import Image
    gi, fi = img(gl), img(fm)
    Image.fromarray(gi).save(out / "gl_faces.png")
    Image.fromarray(fi).save(out / "face_faces.png")
    gmask, fmask = gl.hits > 0, fm.hits > 0
    diff = (gmask != fmask).any(axis=0)
    Image.fromarray((diff * 255).astype(np.uint8)).save(out / "diff.png")
    for f in range(6):
        rep.append(f"face {NAMES[f]}: GL {gmask[f].sum()} px, binner {fmask[f].sum()} px, GL only "
                   f"{(gmask[f] & ~fmask[f]).sum()}, binner only {(fmask[f] & ~gmask[f]).sum()}")
    rep.append(f"pixels where the faces reaching them differ: {diff.sum()}")
    both = gmask & fmask
    for f in range(6):
        if both[f].any():
            ds = np.abs(gl.st[f][both[f]] - fm.st[f][both[f]])
            rep.append(f"face {NAMES[f]}: (s, t) where both draw it - max |diff| {np.nanmax(ds):.4f}, "
                       f"mean {np.nanmean(ds):.5f}")
    if region:
        x0, y0, x1, y1 = region
        rep.append(f"region x {x0}..{x1} rows {y0}..{y1} (rows from the top): faces per column at the middle row")
        ym = (y0 + y1) // 2
        for x in range(x0, x1 + 1):
            g = [NAMES[f] for f in range(6) if gmask[f, ym, x]]
            b = [NAMES[f] for f in range(6) if fmask[f, ym, x]]
            rep.append(f"  x {x:3d}: GL {','.join(g) or '-':10s} binner {','.join(b) or '-':10s}"
                       + ("" if g == b else "   <- differ"))
    (out / "replay.txt").write_text("\n".join(rep) + "\n")
    print("\n".join(rep[:40]))


if __name__ == "__main__":
    main()
