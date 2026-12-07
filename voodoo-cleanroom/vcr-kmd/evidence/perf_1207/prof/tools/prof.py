"""prof.py <ring.tsv> [--mhz 2004] - the Direct3D frame profile (Diag\\D3DFeat bit 1,
include/vcr_prof.h) out of a vcr-kmd ring dump: one row per report window, the
per-frame milliseconds of each counter, and the whole run's per-frame average.

Counters are INCLUSIVE (a sync inside a Lock counts in sync and in lock), so
they do not sum to the frame; `outside` = frame - (d3d + lock + flip) is what
the game, the D3D runtime and the other DirectDraw calls spent outside them.
"""
import argparse
import re
import sys

LINES = {
    28: re.compile(r"prof (\d+) frames (\d+) kc: d3d (\d+) kc/(\d+) calls, (\d+) tris \(([^)]*)\)"),
    29: re.compile(r"prof room (\d+) kc/(\d+) calls/(\d+) reads, sync (\d+) kc/(\d+)"),
    30: re.compile(r"prof lock (\d+) kc/(\d+) calls, copy (\d+) kc/(\d+) copies"),
    31: re.compile(r"prof flip (\d+) kc/(\d+) calls, (\d+) answered WASSTILLDRAWING"),
    32: re.compile(r"prof log (\d+) kc/(\d+) IOCTLs sent, (\d+) dropped by the gate"),
}


def parse(path):
    reps, cur = [], None
    for ln in open(path, encoding="utf-8", errors="replace"):
        if ln.startswith("#"):
            continue
        f = ln.rstrip("\n").split("\t")
        if len(f) < 11 or f[4] != "513":
            continue
        text = f[-1]
        for what, rx in LINES.items():
            m = rx.search(text)
            if not m:
                continue
            v = [int(x) if x.isdigit() else x for x in m.groups()]
            if what == 28:
                cur = {"t": int(f[1]), "frames": v[0], "window": v[1], "d3d": v[2], "d3d_n": v[3],
                       "tris": v[4], "at": v[5]}
                reps.append(cur)
            elif cur is not None and what == 29:
                cur.update(room=v[0], room_n=v[1], room_reads=v[2], sync=v[3], sync_n=v[4])
            elif cur is not None and what == 30:
                cur.update(lock=v[0], lock_n=v[1], copy=v[2], copy_n=v[3])
            elif cur is not None and what == 31:
                cur.update(flip=v[0], flip_n=v[1], flip_busy=v[2])
            elif cur is not None and what == 32:
                cur.update(log=v[0], log_n=v[1], log_dropped=v[2])
    return reps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ring")
    ap.add_argument("--mhz", type=float, default=2004.0)
    a = ap.parse_args()
    ms = 1024.0 / a.mhz / 1000.0            # one kc in ms
    reps = [r for r in parse(a.ring) if r.get("flip_n") is not None]
    if not reps:
        print("no profile reports in", a.ring)
        return 1
    cols = ("frame", "fps", "d3d", "room", "sync", "copy", "lock", "flip", "outside",
            "tris/f", "calls/f", "reads/f", "locks/f", "copies/f", "busy/f")
    print("  ".join(f"{c:>8}" for c in cols) + "   at")
    tot = {k: 0 for k in ("frames", "window", "d3d", "room", "sync", "copy", "lock", "flip",
                          "tris", "d3d_n", "room_reads", "lock_n", "copy_n", "flip_busy")}
    for r in reps:
        n = r["frames"]
        frame = r["window"] * ms / n
        row = [frame, 1000.0 / frame] + [r[k] * ms / n for k in ("d3d", "room", "sync", "copy", "lock", "flip")]
        row.append(frame - (r["d3d"] + r["lock"] + r["flip"]) * ms / n)
        row += [r["tris"] / n, r["d3d_n"] / n, r["room_reads"] / n, r["lock_n"] / n, r["copy_n"] / n,
                r["flip_busy"] / n]
        print("  ".join(f"{x:8.2f}" for x in row) + f"   {r['at']} ({n} frames)")
        for k in tot:
            tot[k] += r[k]
    n = tot["frames"]
    frame = tot["window"] * ms / n
    print(f"\nALL {n} frames: {frame:.2f} ms/frame = {1000.0 / frame:.2f} fps")
    for k in ("d3d", "room", "sync", "copy", "lock", "flip"):
        print(f"  {k:5s} {tot[k] * ms / n:7.2f} ms/frame ({100.0 * tot[k] / tot['window']:5.1f} %)")
    out = frame - (tot["d3d"] + tot["lock"] + tot["flip"]) * ms / n
    print(f"  outside the timed calls {out:.2f} ms/frame ({100.0 * out / frame:.1f} %)")
    print(f"  per frame: {tot['tris'] / n:.0f} triangles, {tot['d3d_n'] / n:.1f} D3D calls, "
          f"{tot['room_reads'] / n:.0f} FIFO status reads, {tot['lock_n'] / n:.1f} Locks, "
          f"{tot['copy_n'] / n:.2f} shadow copies, {tot['flip_busy'] / n:.1f} busy flips")
    return 0


if __name__ == "__main__":
    sys.exit(main())
