#!/usr/bin/env python3
"""Replay the measured FIFOSTAT frames with fewer bytes in every vertex packet and ask the
measured stall model (perf_1222/glide094l_fifostat/fifosim.py model_today) what the frame would
have cost.

The model (fifosim.py:311-350): a session of B bytes starting at s costs I(B) = a + c*B of CPU
when nothing stalls; the bus is free at T and drains R bytes a cycle; the CPU may run L bytes
ahead of it. The session ends at e = max(s + I, max(T, s) + B/R - L/R); e - (s + I) is its
stall. a, c come from fit_intrinsic on the trace's own clean sessions; R = 230 MB/s, L = 940 B.

The replay keeps everything the model does not explain fixed:
  - the time between sessions (the game, our ICD, everything that is not a room check);
  - each session's residual (measured duration - modelled duration).
Only the vertex packets change: B -> B' (vsizes.py decodes nv x vsize and the lever's saving).
Each session then costs I(B') + stall(B'), on a timeline that moves earlier by everything saved
so far. A frame's change is the sum over its sessions of [I(B') - I(B)] + [stall' - stall].
Card reads (status, room checks, LFB reads) are kept at their shifted times and still clamp the
bus, as in model_today. With B' = B the replay reproduces the measured frame exactly (checked).

Two splits are printed: "cpu" (the store loop's I(B) - I(B'), c per byte) and "stall" (the bus).
"bus_ms" is the plain bus time of the bytes removed, B/R - the ceiling on the stall part.

Only traces whose self-check PASSes are modelled: rt, q3, tse. UT fails it; DOOM 3's trace is a
loading screen. Host-only: reads the archived traces, writes levermodel.json beside this script.
"""
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vsizes  # noqa: E402
fs = vsizes.fs

UNTRACED_FPS = {  # the speed of the same cell without the trace, for the fps column [V]
    "rt": (102.0, "perf_1223/glide094m_shadow/speed.txt m0: 102.7 102 100.2 102.7 101.7"),
    "q3": (154.4, "perf_1223/glide094m_shadow/speed.txt m0: 154.3 154.5 154.5"),
    "tse": (52.4, "docs/research/v5-1222/fused-vertex-path.md table: TSE 52.4 (0.1.100 + 094i)"),
}


def items(trace, row):
    """fs._items with each session's vertex kind added (None for non-vertex sessions)"""
    t0 = row["t0"]
    out = []
    for t, dur, a, info in trace.records(row):
        ty, fl = fs.rtype(info), fs.rflags(info)
        ts = t0 + t
        if ty == fs.T_SESSION:
            kind = vsizes.VSITES.get(fs.site(trace, info))
            out.append((ts, 1, ("s", ts, dur, a, bool(fl & fs.F_NOEND), kind)))
            continue
        if ty == fs.T_SWAP:
            out.append((ts + a, 0, ("r", ts + a)))
        elif ty == fs.T_LFBLOCK:
            if not (a & fs.GR_LFB_NOIDLE):
                out.append((ts + dur, 0, ("r", ts + dur)))
        elif ty in fs.READS:
            out.append((ts + dur, 0, ("r", ts + dur)))
    out.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in out]


def newbytes(kind, B, lever):
    if kind is None or lever is None:
        return B
    d = vsizes.decode(kind, B)
    if d is None:
        return B
    nv, vs, _ = d
    return B - nv * vsizes.saved(lever, vs)


def replay(trace, rows, P, intr, lever):
    a, c, delta = intr
    R, L = P.R, P.L
    res = {"cpu": 0.0, "stall": 0.0, "bytes": 0.0, "base_stall": 0.0, "frames": 0, "frame_cycles": 0.0,
           "check_cycles": 0.0}
    T0 = T1 = None
    shift = 0.0
    prev = None
    for row in rows:
        if prev is None or row["frame"] != prev + 1:
            T0 = row["t0"]
            T1 = row["t0"] - shift
        prev = row["frame"]
        res["frames"] += 1
        res["frame_cycles"] += row["cycles"]
        for it in items(trace, row):
            if it[0] == "s":
                _, s, d, B, noend, kind = it
                B1 = newbytes(kind, B, lever)
                res["bytes"] += B - B1
                s1 = s - shift
                if noend:
                    T0 = max(T0, s) + B / R
                    T1 = max(T1, s1) + B1 / R
                    continue
                I0 = a + c * B
                Tp0 = max(T0, s) + B / R
                sm0 = max(s + I0, Tp0 - L / R) - (s + I0)
                T0 = Tp0
                I1 = a + c * B1
                Tp1 = max(T1, s1) + B1 / R
                sm1 = max(s1 + I1, Tp1 - L / R) - (s1 + I1)
                T1 = Tp1
                res["cpu"] += I0 - I1
                res["stall"] += sm0 - sm1
                res["base_stall"] += sm0
                shift += (I0 - I1) + (sm0 - sm1)
            else:
                t = it[1]
                if T0 > t:
                    T0 = t
                if T1 > t - shift:
                    T1 = t - shift
    return res


def run(key):
    tr = fs.Trace.load(os.path.join(vsizes.FS, "traces", f"fifostat_{key}_fs.bin"))
    rows = [r for r in tr.rows if fs.usable(tr, r) is None]
    trick = tr.h["rdtsc_cycles"] + 20
    P = fs.Params(tr.h["tsc_hz"], 230.0, 940.0, 0, 2000.0, trick, tr.h["hook_cycles"])
    a, c, nclean, delta = fs.fit_intrinsic(tr, rows, P)
    today = fs.model_today(tr, rows, P, (a, c, delta))
    chk = fs.selfcheck(today, P, 0.25)
    n = len(rows)
    hooks = sum(r["sessions"] + r["empty"] for r in rows)
    frame_ms = P.ms((sum(r["cycles"] for r in rows) - P.hook * hooks) / n)
    out = {"title": vsizes.TRACES[key], "frames": n, "tsc_hz": tr.h["tsc_hz"],
           "intrinsic": {"a_cycles": a, "c_cycles_per_byte": c, "delta_cycles": delta, "clean": nclean},
           "selfcheck": chk["verdict"], "meas_stall_ms": P.ms(chk["meas_stall_cycles"] / n),
           "model_stall_ms": P.ms(chk["model_stall_cycles"] / n), "frame_ms": frame_ms,
           "untraced_fps": UNTRACED_FPS[key][0], "untraced_fps_source": UNTRACED_FPS[key][1],
           "levers": {}}
    ident = replay(tr, rows, P, (a, c, delta), None)
    out["identity_check_ms"] = P.ms((ident["cpu"] + ident["stall"]) / n)   # must be 0
    out["replay_base_stall_ms"] = P.ms(ident["base_stall"] / n)            # = model_stall_ms
    for lv in vsizes.LEVERS:
        r = replay(tr, rows, P, (a, c, delta), lv)
        cpu_ms = P.ms(r["cpu"] / n)
        st_ms = P.ms(r["stall"] / n)
        tot = cpu_ms + st_ms
        bus_ms = (r["bytes"] / n) / (P.bus_mbps * 1e3)        # bytes / (bytes per ms)
        f0 = out["untraced_fps"]
        ft0 = 1000.0 / f0
        out["levers"][lv] = {"bytes_per_frame": r["bytes"] / n, "bus_ms": bus_ms, "cpu_ms": cpu_ms,
                             "stall_ms": st_ms, "total_ms": tot,
                             "stall_over_bus": (st_ms / bus_ms) if bus_ms else None,
                             "pct_of_traced_frame": 100.0 * tot / frame_ms,
                             "fps_if_same_ms": 1000.0 / (ft0 - tot),
                             "fps_if_same_pct": f0 / (1.0 - tot / frame_ms)}
        d = out["levers"][lv]
        # the gain in %: the traced frame's ms for RtCW and Quake III, whose traced frame is the
        # untraced one; the share of the frame for TSE, whose 100-frame window is a heavy stretch
        d["gain_pct"] = 100.0 * ((d["fps_if_same_pct"] if key == "tse" else d["fps_if_same_ms"]) / f0 - 1.0)
    return out


def main():
    res = {k: run(k) for k in ("rt", "q3", "tse")}
    with open(os.path.join(HERE, "levermodel.json"), "w") as f:
        json.dump(res, f, indent=1)
    for k, o in res.items():
        ic = o["intrinsic"]
        print(f"== {k}: {o['title']}  frame {o['frame_ms']:.3f} ms, stall measured {o['meas_stall_ms']:.3f} "
              f"model {o['model_stall_ms']:.3f} ({o['selfcheck']}); I(B) = {ic['a_cycles']:.1f} + "
              f"{ic['c_cycles_per_byte']:.3f} B cycles; identity replay {o['identity_check_ms']:.6f} ms")
        print(f"   untraced {o['untraced_fps']} fps")
        for lv, d in o["levers"].items():
            print(f"   {lv:7s} -{d['bytes_per_frame']:8.0f} B  bus {d['bus_ms']:.3f} ms | saved: cpu "
                  f"{d['cpu_ms']:.3f} + stall {d['stall_ms']:.3f} = {d['total_ms']:.3f} ms "
                  f"({d['pct_of_traced_frame']:.2f} %; stall/bus {d['stall_over_bus']:.2f}) -> "
                  f"{o['untraced_fps']:.1f} to {d['fps_if_same_ms']:.1f} fps (same ms) / "
                  f"{d['fps_if_same_pct']:.1f} (same %); gain {d['gain_pct']:+.2f} %")


if __name__ == "__main__":
    main()
