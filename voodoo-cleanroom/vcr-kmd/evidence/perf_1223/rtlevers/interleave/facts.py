#!/usr/bin/env python3
"""Side facts for README.md that interleave_sim.py does not print (host only, read only).

  1. exact-repeat draws: draws whose vertex-packet sizes equal the previous draw's, a proxy for
     a CVA multi-pass re-draw [inferred]; their count and byte share per frame.
  2. the FIFOSTAT hooks' own time a frame: hook_cycles (trace header) times (sessions + empty
     room checks), the same count fifosim.py uses.
  3. partial TRILIST packets when the ICD cuts a draw into calls of k tested triangles:
     survivors S ~ Binomial(k, p), p = 1 - culled/submitted (perf_1219/rtcw/README.md:104,108);
     Glide packs at most 5 triangles a packet (gxdraw.c:340-407, 094l), so a call costs
     E[ceil(S/5)] packets against k*p/5 when packed across the whole draw. Calls a frame =
     array triangles (README.md:105) x the sliced byte share (results/rt_interleave.json) / k.
     Each extra packet costs one 4-byte header on the bus and the fixed part a of I(B).
     These call counts are ideal (no short first call, no draw-end remainders); interleave_sim.py's
     grid prints the replay's own count (985 a frame at k = 10, first call 5).
  4. today's grDrawVertexArray calls, a lower bound: runs of consecutive L packets (one run may be
     several calls with nothing between them) plus F packets (one clipped polygon each). With the
     profile's own time for grDrawVertexArray (perf_1221/rtmodes/analysis.txt:83, 0.021 ms a frame,
     a sampled figure) this bounds Glide's fixed cost a call from above.
  5. the triangle walk today: clip_elt_triangles (tnl/t_vb_render.c:152-180) has 0.063 ms a frame of
     its own time (analysis.txt:66). Spread over all 9,148 array triangles that is the least it can
     cost a triangle; it walks only the triangles of draws whose ClipOrMask is set.

Run: python3 -B facts.py   (writes results/facts.txt and results/facts.json)
"""
import json
import math
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import interleave_sim as isim  # noqa: E402  (this folder's own script; no bytecode is written)

SUBMITTED, CULLED, ARRAY_TRIS = 9693, 2302, 9148      # perf_1219/rtcw/README.md:104,105,108
HDR = 4                                               # one packet header, bytes
GDVA_MS = 0.021                                       # grDrawVertexArray, perf_1221/rtmodes/analysis.txt:83
WALK_MS = 0.063                                       # clip_elt_triangles, analysis.txt:66


def binom_pmf(n, k, p):
    return math.comb(n, k) * p ** k * (1 - p) ** (n - k)


def main():
    fs = isim.load_fifosim()
    tr = fs.Trace.load(isim.DEF_TRACE)
    rows = [r for r in tr.rows if fs.usable(tr, r) is None]
    P = fs.Params(tr.h["tsc_hz"], bus_mbps=230.0, lead=940.0)
    a, c, _ncl, _delta = fs.fit_intrinsic(tr, rows, P)
    n = len(rows)
    cyc_ms = P.hz / 1000.0
    out = {"frames": n, "a": a, "c": c}

    # 1. exact-repeat draws (split as interleave_sim's default: 3 us)
    split_cycles = isim.DEFAULTS["split_us"] * P.hz / 1e6
    draws_n = rep_n = 0
    bytes_all = bytes_rep = 0
    for row in rows:
        evs = isim.frame_events(fs, tr, row)
        prev = None
        for dr in isim.segment_draws(evs, split_cycles):
            seq = tuple(evs[i][3] for i in dr)
            b = sum(seq)
            draws_n += 1
            bytes_all += b
            if prev is not None and seq == prev:
                rep_n += 1
                bytes_rep += b
            prev = seq
    out["draws_per_frame"] = draws_n / n
    out["repeat_draws_per_frame"] = rep_n / n
    out["repeat_byte_share"] = bytes_rep / bytes_all

    # 2. the hooks' own time
    hooks = sum(r["sessions"] + r["empty"] for r in rows)
    out["hook_cycles_per_session"] = tr.h["hook_cycles"]
    out["hook_ms_per_frame"] = tr.h["hook_cycles"] * hooks / n / cyc_ms

    # 3. partial packets
    res = json.load(open(os.path.join(HERE, "results", "rt_interleave.json")))
    share = None
    for r in res.get("runs", [res]) if isinstance(res, dict) else res:
        if isinstance(r, dict) and r.get("label") == "default" and "sliced_byte_share" in r:
            share = r["sliced_byte_share"]
            break
    if share is None:   # the json's layout: find the first sliced_byte_share
        def find(o):
            if isinstance(o, dict):
                if "sliced_byte_share" in o:
                    return o["sliced_byte_share"]
                for v in o.values():
                    x = find(v)
                    if x is not None:
                        return x
            if isinstance(o, list):
                for v in o:
                    x = find(v)
                    if x is not None:
                        return x
            return None
        share = find(res)
    p = 1.0 - CULLED / SUBMITTED
    out["survival_p"] = p
    out["sliced_byte_share"] = share
    table = []
    for k in (5, 10, 15, 20, 30):
        e_pk = sum(binom_pmf(k, s, p) * math.ceil(s / 5) for s in range(k + 1))
        ideal = k * p / 5
        calls = ARRAY_TRIS * share / k
        extra = calls * (e_pk - ideal)
        table.append({"k": k, "packets_per_call": e_pk, "ideal": ideal, "calls_per_frame": calls,
                      "extra_packets": extra, "extra_header_bytes": extra * HDR,
                      "bus_ms": extra * HDR / (230.0 * 1000.0),
                      "session_cpu_ms": extra * a / cyc_ms})
    out["partial_packets"] = table

    # 4. today's calls a frame (lower bound) and Glide's fixed cost a call (upper bound)
    runs = fpk = 0
    for row in rows:
        prev = None
        for it in isim.frame_events(fs, tr, row):
            if it[0] != "s":
                continue
            if it[5] == "L" and prev != "L":
                runs += 1
            if it[5] == "F":
                fpk += 1
            prev = it[5]
    calls_today = (runs + fpk) / n
    out["calls_today_lower_bound_per_frame"] = calls_today
    out["grDrawVertexArray_ms_per_frame"] = GDVA_MS
    out["grDrawVertexArray_cycles_per_call_upper_bound"] = GDVA_MS * cyc_ms / calls_today
    # 5. the walk today
    out["clip_elt_triangles_ms_per_frame"] = WALK_MS
    out["walk_cycles_per_triangle_if_all_walked"] = WALK_MS * cyc_ms / ARRAY_TRIS

    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    lines = [f"trace {os.path.relpath(isim.DEF_TRACE, os.path.join(HERE, '..', '..', '..'))}: {n} usable frames;"
             f" I(B) = {a:.1f} + {c:.3f}*B cycles",
             f"draws/frame {out['draws_per_frame']:.1f}; exact repeats of the previous draw's packet sizes"
             f" {out['repeat_draws_per_frame']:.1f}/frame, {100 * out['repeat_byte_share']:.1f} % of the vertex bytes",
             f"FIFOSTAT hooks: {out['hook_cycles_per_session']} cycles a session -> {out['hook_ms_per_frame']:.3f} ms a frame",
             f"partial packets: p = 1 - {CULLED}/{SUBMITTED} = {p:.4f}; {ARRAY_TRIS} array triangles x sliced share {share:.3f}",
             f"{'k':>3} {'pk/call':>8} {'ideal':>6} {'calls/f':>8} {'extra pk/f':>10} {'hdr B/f':>8} {'bus ms':>7} {'cpu ms':>7}"]
    for t in table:
        lines.append(f"{t['k']:>3} {t['packets_per_call']:8.3f} {t['ideal']:6.3f} {t['calls_per_frame']:8.0f}"
                     f" {t['extra_packets']:10.0f} {t['extra_header_bytes']:8.0f} {t['bus_ms']:7.4f} {t['session_cpu_ms']:7.3f}")
    lines.append(f"grDrawVertexArray calls today >= {runs / n:.1f} L runs + {fpk / n:.1f} F packets = "
                 f"{calls_today:.1f}/frame; {GDVA_MS} ms/frame of its own time -> <= "
                 f"{out['grDrawVertexArray_cycles_per_call_upper_bound']:.0f} cycles a call")
    lines.append(f"walk today: clip_elt_triangles {WALK_MS} ms/frame / {ARRAY_TRIS} array triangles -> >= "
                 f"{out['walk_cycles_per_triangle_if_all_walked']:.1f} cycles a triangle if every one is walked")
    txt = "\n".join(lines) + "\n"
    open(os.path.join(HERE, "results", "facts.txt"), "w").write(txt)
    json.dump(out, open(os.path.join(HERE, "results", "facts.json"), "w"), indent=1)
    sys.stdout.write(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
