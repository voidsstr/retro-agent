#!/usr/bin/env python3
"""Decode the vertex size of every vertex packet in the 094l FIFOSTAT traces, and count what each
"fewer bytes" lever would take off the FIFO.

A vertex session is one Glide room check that carries one packet-3 command:
    gxdraw.c:382  TRILIST (094i+): one packet of nv <= 15 vertices from a GR_TRIANGLES list
    gxdraw.c:511  grDrawTriangle: one packet of 3 vertices
    gstrip.c:201  grDrawVertexArray fan/strip: one packet of <= 15 vertices
Its bytes are 4 (the packet header) + nv * vsize. vsize is 4 * (2 + params): XY plus the
parameters Glide's _grUpdateParamIndex chose (h5 gglide.c:4450-4718). This script finds nv and
vsize from the bytes. Where more than one (nv, vsize) fits, it takes the first vsize in PREFER,
the sizes these titles are known to send (28 and 36 B dominate every TRILIST histogram), and it
counts how many sessions needed that choice.

Levers (per vertex, bytes taken off):
    W      W-buffer depth: OOZ is no longer sent where OOW already is (a textured vertex).
           Taken as vsize >= 20 (XY + Z + W + something). An untextured vertex swaps Z for W
           and saves nothing.
    C36    constant colour on the dual-texture class only (vsize 36 = XY PARGB Z W ST0 ST1):
           PARGB dropped. In Quake III this class is the lightmapped world, rgbGen identity.
    Call   constant colour on every vertex that carries PARGB (vsize 16, 28, 36): the ceiling.
    W+C36, W+Call   both.

Host-only: reads the archived traces, writes vsizes.json beside this script.
"""
import json
import os
import sys
from collections import Counter, defaultdict

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
FS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "perf_1222", "glide094l_fifostat"))
sys.path.insert(0, FS)
import fifosim as fs  # noqa: E402

TRACES = {"rt": "RtCW 1024x768x16", "q3": "Quake III 1024x768x16", "tse": "TSE 1024x768x32",
          "ut": "UT 436 GlideDrv (Glide direct, not our ICD: out of scope)", "d3": "DOOM 3 640x480x32 (loading screen only)"}
VSITES = {("gxdraw.c", 382): "trilist", ("gxdraw.c", 511): "drawtri", ("gstrip.c", 201): "fanstrip"}
# The ICD's layout (fork fxglidew.c:122-150 FX_setupGrVertexLayout) is XY PARGB Q Z ST0, plus ST1
# for two units; Glide may add the fog coordinate. So no vertex is larger than 40 B, and every
# size is a whole number of dwords from that set.
PREFER = [28, 36, 24, 32, 20, 16, 40, 12, 8]
# what each vertex size carries (dwords after XY) - the parameter sets that give these sizes
CARRIES = {8: "XY", 12: "XY Z", 16: "XY PARGB Z", 20: "XY PARGB Z W (fogged, untextured) or XY Z W +1",
           24: "XY Z W ST0 (textured, no colour)", 28: "XY PARGB Z W ST0",
           32: "XY Z W ST0 ST1 (no colour)", 36: "XY PARGB Z W ST0 ST1"}
HAS_PARGB = {16, 28, 36}


def nv_ok(kind, nv):
    if kind == "trilist":
        return nv in (3, 6, 9, 12, 15)
    if kind == "drawtri":
        return nv == 3
    return 3 <= nv <= 15   # a fan or strip of fewer than 3 vertices draws nothing


def fits_of(kind, B):
    """every (nv, vsize) that fits, in PREFER order"""
    return [((B - 4) // vs, vs) for vs in PREFER if (B - 4) % vs == 0 and nv_ok(kind, (B - 4) // vs)]


def decode(kind, B):
    """(nv, vsize, ambiguous) or None"""
    fits = []
    for vs in PREFER:
        if (B - 4) % vs == 0 and nv_ok(kind, (B - 4) // vs):
            fits.append(((B - 4) // vs, vs))
    if not fits:
        return None
    return fits[0][0], fits[0][1], len(fits) > 1


def saved(lever, vs):
    """bytes a vertex of this size loses under the lever"""
    w = 4 if vs >= 20 else 0
    c36 = 4 if vs == 36 else 0
    call = 4 if vs in HAS_PARGB else 0
    return {"W": w, "C36": c36, "Call": call, "W+C36": w + c36, "W+Call": w + call}[lever]


LEVERS = ["W", "C36", "Call", "W+C36", "W+Call"]


def analyse(key):
    tr = fs.Trace.load(os.path.join(FS, "traces", f"fifostat_{key}_fs.bin"))
    rows = [r for r in tr.rows if fs.usable(tr, r) is None]
    n = len(rows)
    tot = 0
    vbytes = 0
    hdr = 0
    verts = Counter()           # vsize -> vertices
    vsbytes = Counter()         # vsize -> vertex bytes (no header)
    by_kind = defaultdict(Counter)   # kind -> vsize -> vertices
    undecoded = Counter()
    ambiguous = 0
    sessions_v = 0
    lever_saved = Counter()
    lever_lo = Counter()        # the lever's bytes if every ambiguous session took its least-saving fit
    lever_hi = Counter()        # ... its most-saving fit
    sessions_by = Counter()     # (kind, vsize) -> sessions
    partial = Counter()         # vsize -> TRILIST packets with nv < 15 (a list draw's last packet)
    for r in rows:
        for t, dur, a, info in tr.records(r):
            if fs.rtype(info) != fs.T_SESSION:
                continue
            tot += a
            kind = VSITES.get(fs.site(tr, info))
            if kind is None:
                continue
            d = decode(kind, a)
            if d is None:
                undecoded[(kind, a)] += 1
                continue
            nv, vs, amb = d
            sessions_v += 1
            ambiguous += amb
            vbytes += a
            hdr += 4
            verts[vs] += nv
            vsbytes[vs] += nv * vs
            sessions_by[(kind, vs)] += 1
            if kind == "trilist" and nv < 15:
                partial[vs] += 1
            by_kind[kind][vs] += nv
            alts = fits_of(kind, a)
            for lv in LEVERS:
                lever_saved[lv] += nv * saved(lv, vs)
                opts = [n_ * saved(lv, v_) for n_, v_ in alts]
                lever_lo[lv] += min(opts)
                lever_hi[lv] += max(opts)
    nverts = sum(verts.values())
    out = {"title": TRACES[key], "trace": f"perf_1222/glide094l_fifostat/traces/fifostat_{key}_fs.bin",
           "exe": tr.h["exe"], "bpp": tr.h["bpp"], "usable_frames": n,
           "fifo_bytes_per_frame": tot / n if n else 0,
           "vertex_session_bytes_per_frame": vbytes / n if n else 0,
           "vertex_share_of_fifo": vbytes / tot if tot else 0,
           "vertex_sessions_per_frame": sessions_v / n if n else 0,
           "ambiguous_sessions_per_frame": ambiguous / n if n else 0,
           "undecoded_per_frame": {f"{k[0]}:{k[1]}B": v / n for k, v in undecoded.items()},
           "vertices_per_frame": nverts / n if n else 0,
           "mean_vertex_bytes": (sum(vsbytes.values()) / nverts) if nverts else 0,
           "by_vsize": {str(vs): {"vertices_per_frame": verts[vs] / n, "bytes_per_frame": vsbytes[vs] / n,
                                  "share_of_vertices": verts[vs] / nverts, "carries": CARRIES.get(vs, "?")}
                        for vs in sorted(verts)},
           "by_path": {k: {str(vs): c / n for vs, c in sorted(v.items())} for k, v in by_kind.items()},
           "sessions_per_frame": {f"{k}:{vs}": c / n for (k, vs), c in sorted(sessions_by.items())},
           # a GR_TRIANGLES draw ends in a packet of fewer than 15 vertices unless its count is a
           # multiple of 15, so these count list draws from below [I]
           "trilist_partial_packets_per_frame": {str(vs): c / n for vs, c in sorted(partial.items())},
           "levers": {lv: {"bytes_per_frame": lever_saved[lv] / n,
                           "share_of_fifo_bytes": lever_saved[lv] / tot if tot else 0,
                           "ambiguity_range_share": [lever_lo[lv] / tot if tot else 0,
                                                     lever_hi[lv] / tot if tot else 0]}
                      for lv in LEVERS}}
    return out


def main():
    res = {k: analyse(k) for k in TRACES}
    with open(os.path.join(HERE, "vsizes.json"), "w") as f:
        json.dump(res, f, indent=1)
    for k, o in res.items():
        print(f"== {k}: {o['title']} ({o['usable_frames']} frames)")
        print(f"   FIFO {o['fifo_bytes_per_frame']:.0f} B/frame; vertex packets "
              f"{o['vertex_session_bytes_per_frame']:.0f} B ({100 * o['vertex_share_of_fifo']:.1f} %); "
              f"{o['vertices_per_frame']:.0f} vertices, mean {o['mean_vertex_bytes']:.2f} B; "
              f"ambiguous sessions {o['ambiguous_sessions_per_frame']:.1f}/frame")
        for vs, d in o["by_vsize"].items():
            print(f"     {vs:>2} B  {d['vertices_per_frame']:9.1f} vertices/frame "
                  f"({100 * d['share_of_vertices']:5.1f} %)  {d['carries']}")
        for lv, d in o["levers"].items():
            lo, hi = d["ambiguity_range_share"]
            print(f"     lever {lv:7s} -{d['bytes_per_frame']:9.0f} B/frame = "
                  f"{100 * d['share_of_fifo_bytes']:5.2f} % of FIFO bytes "
                  f"(every ambiguous decode taken the other way: {100 * lo:.2f}-{100 * hi:.2f} %)")
        print("     sessions/frame:", {k: round(v, 1) for k, v in o["sessions_per_frame"].items()})
        print("     TRILIST partial packets/frame (list draws, from below):",
              {k: round(v, 1) for k, v in o["trilist_partial_packets_per_frame"].items()})
        if o["undecoded_per_frame"]:
            print("     undecoded:", o["undecoded_per_frame"])


if __name__ == "__main__":
    main()
