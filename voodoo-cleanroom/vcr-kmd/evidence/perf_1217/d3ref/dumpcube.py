#!/usr/bin/env python3
"""Read d3dump.dll's record of DOOM 3's cube-map draws (harness/d3noq.c, NOQ_DUMP_BUILD) and rebuild them
as OpenGL draws them: per vertex the eye-space position, the GL_REFLECTION_MAP vector (u - 2 (n.u) n, u the
unit vector to the vertex, n the eye-space normal) taken through the texture matrix with its q row
stripped - the direction a spec-conformant OpenGL looks the cube map up with - and the window position.

  dumpcube.py <cubedraws.bin> reads              every glReadPixels (one per screenshot) and the draws before it
  dumpcube.py <cubedraws.bin> shot <k> [x0 y0 x1 y1]
                                                 the cube draws behind screenshot k (0-based), each with its
                                                 state and screen box; with a region, the draws reaching it

As a module: load(path) -> (draws, reads); draw_geometry(d) -> per-vertex arrays (see there)."""
import struct
import sys
import numpy as np

GLNAMES = {0x0200: "NEVER", 0x0201: "LESS", 0x0202: "EQUAL", 0x0203: "LEQUAL", 0x0204: "GREATER",
           0x0205: "NOTEQUAL", 0x0206: "GEQUAL", 0x0207: "ALWAYS", 0: "ZERO", 1: "ONE",
           0x0300: "SRC_COLOR", 0x0301: "1-SRC_COLOR", 0x0302: "SRC_ALPHA", 0x0303: "1-SRC_ALPHA",
           0x0304: "DST_ALPHA", 0x0305: "1-DST_ALPHA", 0x0306: "DST_COLOR", 0x0307: "1-DST_COLOR",
           0x0404: "FRONT", 0x0405: "BACK", 0x0408: "FRONT_AND_BACK", 0x0900: "CW", 0x0901: "CCW"}
ES = {0x1405: 4, 0x1403: 2, 0x1401: 1}


def gl(v):
    return GLNAMES.get(v, hex(v))


def load(path):
    buf = open(path, "rb").read()
    pos, draws, reads = 0, [], []

    def ints(n):
        nonlocal pos
        v = struct.unpack_from(f"<{n}i", buf, pos)
        pos += 4 * n
        return v

    def floats(n):
        nonlocal pos
        v = np.frombuffer(buf, "<f4", n, pos).astype(np.float64)
        pos += 4 * n
        return v

    while pos < len(buf):
        tag = buf[pos:pos + 4]
        pos += 4
        if tag == b"READ":
            sw, rd, x, y, w, h = ints(6)
            reads.append(dict(swaps=sw, reads=rd, box=(x, y, w, h)))
            continue
        if tag != b"CDRW":
            raise ValueError(f"bad record tag {tag!r} at {pos - 4}")
        d = {}
        d["swaps"], d["reads"], d["seq"], d["prim"], d["count"], d["type"], d["unit"] = ints(7)
        d["mv"] = floats(16).reshape(4, 4).T          # column-major in GL
        d["proj"] = floats(16).reshape(4, 4).T
        d["tm"] = floats(16).reshape(4, 4).T
        d["viewport"] = ints(4)
        d["depth_range"] = tuple(floats(2))
        (d["depth_test"], d["depth_func"], d["depth_mask"], d["blend"], d["blend_src"], d["blend_dst"],
         d["color_mask"], d["cull"], d["cull_mode"], d["front_face"], d["poly_offset"], d["alpha_test"],
         d["cube_tex"]) = ints(13)
        d["color"] = tuple(floats(4))
        d["color_array"], d["array_buffer"], d["element_buffer"], d["vertex_array"], d["normal_array"] = ints(5)
        d["vsize"], d["vtype"], d["vstride"], d["ntype"], d["nstride"] = ints(5)
        lo = ints(1)[0]
        if lo == -1:
            d["indices"] = None
        else:
            hi = ints(1)[0]
            es = ES[d["type"]]
            d["indices"] = np.frombuffer(buf, {4: "<u4", 2: "<u2"}[es], d["count"], pos).astype(np.int64) - lo
            pos += es * d["count"]
            rec = floats(7 * (hi - lo + 1)).reshape(-1, 7)
            d["pos"], d["normal"] = rec[:, :4], rec[:, 4:7]
            d["lo"] = lo
        draws.append(d)
    return draws, reads


def draw_geometry(d):
    """per vertex: eye (x, y, z, w), dir (s', t', r') - the cube lookup direction - and win (x, y in image
    pixels, rows from the top; z in [0, 1]; w = clip w)"""
    eye = d["pos"] @ d["mv"].T
    nmat = np.linalg.inv(d["mv"][:3, :3]).T
    n = d["normal"] @ nmat.T
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    u = eye[:, :3] / eye[:, 3:4]
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    r = u - 2.0 * (n * u).sum(axis=1, keepdims=True) * n
    tm = d["tm"].copy()
    tm[3, :3] = 0.0                                    # the q row stripped: q' = q = 1
    rq = np.hstack([r, np.ones((len(r), 1))]) @ tm.T
    clip = eye @ d["proj"].T
    vx, vy, vw, vh = d["viewport"]
    ndc = clip[:, :3] / clip[:, 3:4]
    wx = vx + (ndc[:, 0] + 1) * vw / 2
    wy = vy + (ndc[:, 1] + 1) * vh / 2
    n0, f0 = d["depth_range"]
    wz = n0 + (ndc[:, 2] + 1) * (f0 - n0) / 2
    return dict(eye=eye, dir=rq[:, :3], q_orig=(np.hstack([r, np.ones((len(r), 1))]) @ d["tm"].T)[:, 3],
                win=np.stack([wx, vh - wy, wz, clip[:, 3]], axis=1), clip=clip)


def describe(d, g=None):
    s = (f"draw {d['seq']} (swaps {d['swaps']}): {d['count'] // 3} triangles, unit {d['unit']}, cube texture "
         f"{d['cube_tex']}; depth {'on ' + gl(d['depth_func']) if d['depth_test'] else 'off'}, "
         f"mask {d['depth_mask']}; blend {gl(d['blend_src']) + ',' + gl(d['blend_dst']) if d['blend'] else 'off'}; "
         f"colour mask {d['color_mask']:04b}; cull {gl(d['cull_mode']) if d['cull'] else 'off'}; "
         f"colour {tuple(round(c, 3) for c in d['color'])}; offset {d['poly_offset']}")
    if g is not None:
        w = g["win"]
        s += f"; screen x {w[:, 0].min():.0f}..{w[:, 0].max():.0f} y {w[:, 1].min():.0f}..{w[:, 1].max():.0f}"
    return s


def main():
    draws, reads = load(sys.argv[1])
    if sys.argv[2] == "reads":
        print(f"{len(draws)} cube draws, {len(reads)} glReadPixels")
        for k, r in enumerate(reads):
            before = [d for d in draws if d["reads"] == r["reads"] and d["swaps"] == r["swaps"]]
            print(f"  read {k}: after swap {r['swaps']}, box {r['box']}, {len(before)} cube draws since that swap")
        return
    k = int(sys.argv[3])
    r = reads[k]
    sel = [d for d in draws if d["reads"] == r["reads"] and d["swaps"] == r["swaps"]]
    region = tuple(int(v) for v in sys.argv[4:8]) if len(sys.argv) >= 8 else None
    print(f"screenshot {k}: read after swap {r['swaps']}; {len(sel)} cube draws since that swap")
    for d in sel:
        if d["indices"] is None:
            print("  " + describe(d) + "  [no client-side arrays: not rebuilt]")
            continue
        g = draw_geometry(d)
        w = g["win"]
        if region:
            x0, y0, x1, y1 = region
            tri = d["indices"].reshape(-1, 3)
            reach = [t for t in range(len(tri)) if w[tri[t], 0].max() >= x0 and w[tri[t], 0].min() <= x1
                     and w[tri[t], 1].max() >= y0 and w[tri[t], 1].min() <= y1 and (w[tri[t], 3] > 0).all()]
            if not reach:
                continue
            print("  " + describe(d, g) + f"; {len(reach)} triangle(s) reach the region: {reach[:20]}")
        else:
            print("  " + describe(d, g))


if __name__ == "__main__":
    main()
