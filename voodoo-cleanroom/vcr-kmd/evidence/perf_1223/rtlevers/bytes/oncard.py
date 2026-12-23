#!/usr/bin/env python3
"""Review finding 5: do the measured on-card byte cuts (the ICD's RETROGL_STRIPS) agree with the
stall model's byte slope - the slope every lever number in this folder rests on?

What a strip changes on the FIFO, per listed GL_TRIANGLES triangle (facts):
  - The list path sends 3 vertices a triangle in packets of <= 15 vertices, after Glide's CPU cull
    (TRILIST, gxdraw.c, _grTriCull test). Back faces and zero-area triangles never reach the FIFO.
  - A strip of t triangles sends t + 2 vertices in one packet. Glide's strip path has no CPU cull
    test (gstrip.c; the cull mode rides in the packet header, cullStripHdr), and the ICD's strip
    builder leaves culling where it was (fork fxstrip.h:21). So back faces inside strips cross the
    FIFO and reach the chip's setup [I: the chip then rejects them].
  - The chip sets up at most 3.78 M triangles/s for RtCW's 36-B vertex (0.2645 us a triangle) and
    5.05 M for a 12-B vertex (0.198 us); lists and strips of 2 are bus-bound, strips of 4+ are
    setup-bound (perf_1220/tris/README.md table). The stall model has the bus, not the setup.
  - Every strip is one Glide call; the strip-mode logs count them. The stall model has no call
    cost outside a session's I(B) = a + c B.

Per case this script computes, for the traced frame (094l FIFOSTAT, ICD 0.1.100: no fans, no
strips - perf_1222/glide094l_fifostat/box_state_before.txt):
  T_f  listed triangles a frame = the trace's list-path triangles / (1 - b), b = the CPU-culled
       share from the title's Glide stats (back face + zero area over list + grDrawTriangle tris);
  S_f, N_f  the triangles that go as strips and the strips, from the strip-mode log's shares;
  b_s  the culled share INSIDE the strips: unknown, bounded by b, p_s: [max(0, (b - (1 - p_s))/p_s),
       min(1, b/p_s)], central b;
  dB   the FIFO bytes removed: (3 S_f (1 - b_s) - (S_f + 2 N_f)) x the list vertex mean, minus
       4 B a packet added (a strip is one packet; a list packet holds 15 vertices);
  model_bytes  the stall model's own saving for that cut: levermodel.replay with every list
       session's vertex bytes cut by the same fraction (R 230, L 940, the trace's fit);
  setup  the FIFO-side time of the converted triangles, per-triangle max(bus, setup) before and
       after (setup time interpolated by vertex size between the two measured points [I]);
       model_setup = cpu part + stall part x (setup-aware time change / bus time change)
       [I: first order - the replay's stall response per ms of bus time, applied to the
       setup-aware change];
  calls  Glide calls a frame added, from the strip-mode log (strips + list calls) against the
       list path's calls with strips off, bounded below by the trace's partial TRILIST packets and
       above by the exact-mode list calls (exact mode splits draws, so it has at least as many);
  implied  the cost per added call that would make model_setup equal each measured gain.
Writes oncard.json; the table goes to stdout (oncard.txt). Host-only.
"""
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import levermodel as lm  # noqa: E402
fs = lm.fs
EV = os.path.normpath(os.path.join(HERE, "..", "..", ".."))

# Glide stats of the same title and mode (whole process): culled = back face + zero area [V]
GSTATS = {
    "rt": ("perf_1219/rtcw/gs_rtcw16q.jsonl", 955500, 11388, 3842896, 76095),
    "q3": ("perf_1215/reinventfx/pixstats_cfg5/gstats_q3_1024x32.jsonl", 1475468, 92798, 4019476, 419963),
    "tse": ("perf_1215/prof/gstats_tse.jsonl", 36767357, 88419, 85917239, 2299876),
}
# exact-mode list calls per listed triangle: the ceiling on the list path's calls with strips off [V]
EXACT = {
    "rt": (230257, 3843020, "perf_1221/icd0105_xstrips/icdlog_rt.log:55"),
    "q3": (403614, 4019476, "perf_1221/icd0105_xstrips/icdlog_main.log:52"),
    "tse": (4421525, 60945930, "perf_1221/icd0105_xstrips/icdlog_tse.log (first exact process)"),
}
# strip-mode totals (whole process) and the measured gains of the same switch alone [V]
CASES = [
    {"id": "rt_s2", "key": "rt", "what": "RtCW 1024x768x16, RETROGL_STRIPS=2",
     "S": 3615440, "T": 3843080, "N": 1422580, "lc": 132300,
     "src": "perf_1220/ubcolor/retrogl_c_ub_log.log (UBCOLOR+STRIPS=2 run)",
     "meas": [(2.3, "perf_1220/ubcolor/README.md:120 (median of 3)"),
              (3.3, "perf_1220/strips/README.md:61 (one cell)"),
              (4.6, "perf_1221/icd0105_xstrips/xssum.txt rt16 (median of 3)")]},
    {"id": "rt_s4", "key": "rt", "what": "RtCW 1024x768x16, RETROGL_STRIPS=4",
     "S": 1161720, "T": 3843014, "N": 197820, "lc": 180275,
     "src": "perf_1220/strips/retrogl_c_s4_log.log",
     "meas": [(-0.1, "perf_1220/strips/README.md:61 (A-B-A-B-A-B)")]},
    {"id": "q3_s2", "key": "q3", "what": "Quake III 1024x768x16, RETROGL_STRIPS=2",
     "S": 12815646, "T": 13574661, "N": 3448749, "lc": 592506,
     "src": "perf_1221/icd0105_xstrips/xssum.txt q3s16 shot run",
     "meas": [(1.2, "perf_1220/ubcolor/README.md:111 (median of 2)"),
              (0.9, "perf_1220/strips/README.md:60 (one cell)"),
              (1.0, "perf_1221/icd0105_xstrips/xssum.txt q3_16 (median of 3)")]},
    {"id": "tse_s2", "key": "tse", "what": "TSE 1024x768x32, RETROGL_STRIPS=2",
     "S": 52770230, "T": 61996963, "N": 19410479, "lc": 4061779,
     "src": "perf_1221/icd0105_xstrips/xssum.txt (first 0.1.102 TSE process)",
     "meas": [(-0.9, "perf_1221/icd0105_xstrips/xssum.txt tse (median of 2)")]},
]
SETUP_US = (12.0, 0.198, 36.0, 0.2645)   # (vertex B, us a triangle) x 2, perf_1220/tris/README.md
R_MBPS = 230.0


def setup_us(vbytes):
    v0, t0, v1, t1 = SETUP_US
    return t0 + (t1 - t0) * (vbytes - v0) / (v1 - v0)


def uniform_list_cut(frac):
    def nb(kind, B, lever):
        if kind != "trilist" or lever is None:
            return B
        return B - frac * (B - 4)
    return nb


def gain_pct(key, saved_ms, f0, frame_ms):
    if key == "tse":   # levermodel's rule: the share of the traced (heavy) frame
        return 100.0 * (1.0 / (1.0 - saved_ms / frame_ms) - 1.0)
    ft0 = 1000.0 / f0
    return 100.0 * (ft0 / (ft0 - saved_ms) - 1.0)


def saved_from_gain(key, g, f0, frame_ms):
    base = frame_ms if key == "tse" else 1000.0 / f0
    return base * (1.0 - 1.0 / (1.0 + g / 100.0))


def main():
    vs = json.load(open(os.path.join(HERE, "vsizes.json")))
    cache = {}
    out = {"cases": {}}
    lines = []
    orig_nb = lm.newbytes
    try:
        for cs in CASES:
            key = cs["key"]
            if key not in cache:
                tr = fs.Trace.load(os.path.join(lm.vsizes.FS, "traces", f"fifostat_{key}_fs.bin"))
                rows = [r for r in tr.rows if fs.usable(tr, r) is None]
                trick = tr.h["rdtsc_cycles"] + 20
                P = fs.Params(tr.h["tsc_hz"], 230.0, 940.0, 0, 2000.0, trick, tr.h["hook_cycles"])
                a, c, nclean, delta = fs.fit_intrinsic(tr, rows, P)
                n = len(rows)
                hooks = sum(r["sessions"] + r["empty"] for r in rows)
                frame_ms = P.ms((sum(r["cycles"] for r in rows) - P.hook * hooks) / n)
                cache[key] = (tr, rows, P, (a, c, delta), n, frame_ms)
            tr, rows, P, intr, n, frame_ms = cache[key]
            v = vs[key]
            tl = v["by_path"]["trilist"]
            list_verts = sum(tl.values())
            vbar = sum(float(s) * k for s, k in tl.items()) / list_verts
            # the trilist sessions' vertex bytes (no headers) a frame
            list_vbytes = sum(float(s) * k for s, k in tl.items())
            fifo = v["fifo_bytes_per_frame"]
            partial = sum(v["trilist_partial_packets_per_frame"].values())
            f0 = lm.UNTRACED_FPS[key][0]
            _, bf, za, arr, dtri = GSTATS[key]
            b = (bf + za) / (arr + dtri)
            T_f = (list_verts / 3.0) / (1.0 - b)
            p = cs["S"] / cs["T"]
            t_s = cs["S"] / cs["N"]
            S_f = p * T_f
            N_f = S_f / t_s
            calls_on = (cs["N"] + cs["lc"]) / cs["T"] * T_f
            ex_calls, ex_T, _ = EXACT[key]
            calls_off = (partial, ex_calls / ex_T * T_f)          # (fewest, most) a frame
            dcalls = (calls_on - calls_off[1], calls_on - calls_off[0])
            bs_lo = max(0.0, (b - (1.0 - p)) / p)
            bs_hi = min(1.0, b / p)
            tset = setup_us(vbar)
            res = {"what": cs["what"], "src": cs["src"], "b": b, "T_f": T_f, "p_s": p, "t_s": t_s,
                   "S_f": S_f, "N_f": N_f, "list_vertex_mean_B": vbar, "setup_us_a_tri": tset,
                   "counted_vertex_cut_pct": 100.0 * 2 * (cs["S"] - cs["N"]) / (3 * cs["T"]),
                   "calls_on_per_frame": calls_on, "calls_off_per_frame": calls_off,
                   "added_calls_per_frame": dcalls, "b_s": {}, "measured": []}
            def ev(bs):
                Vb = 3.0 * S_f * (1.0 - bs)
                Va = S_f + 2.0 * N_f
                dpk = N_f - Vb / 15.0
                dB = (Vb - Va) * vbar - 4.0 * dpk
                frac = dB / list_vbytes
                lm.newbytes = uniform_list_cut(frac)
                try:
                    r = lm.replay(tr, rows, P, intr, "U")
                finally:
                    lm.newbytes = orig_nb
                cpu = P.ms(r["cpu"] / n)
                st = P.ms(r["stall"] / n)
                bus_b = (Vb * vbar + 4.0 * Vb / 15.0) / (R_MBPS * 1e3)        # ms
                bus_a = (Va * vbar + 4.0 * N_f) / (R_MBPS * 1e3)
                set_b = S_f * (1.0 - bs) * tset / 1e3
                set_a = S_f * tset / 1e3
                dbus = bus_b - bus_a
                dstream = max(bus_b, set_b) - max(bus_a, set_a)
                share = dstream / dbus if abs(dbus) > 1e-9 else 1.0
                m_setup = cpu + st * share
                return {
                    "b_s": bs, "bytes_removed": dB, "pct_of_fifo": 100.0 * dB / fifo,
                    "replay_bytes_removed": r["bytes"] / n,
                    "model_bytes_ms": cpu + st, "cpu_ms": cpu, "stall_ms": st,
                    "model_bytes_gain_pct": gain_pct(key, cpu + st, f0, frame_ms),
                    "bus_ms_before_after": [bus_b, bus_a], "setup_ms_before_after": [set_b, set_a],
                    "setup_share": share, "model_setup_ms": m_setup,
                    "model_setup_gain_pct": gain_pct(key, m_setup, f0, frame_ms),
                    "added_packets": dpk, "model_session_cost_ms": P.ms(dpk * intr[0])}
            for tag, bs in (("lo", bs_lo), ("central", b), ("hi", bs_hi)):
                res["b_s"][tag] = ev(bs)
            # the culled share inside the strips at which the setup-aware model equals the mean
            # measured gain (no call cost): bisection, model_setup falls as b_s rises
            target = sum(saved_from_gain(key, g, f0, frame_ms) for g, _ in cs["meas"]) / len(cs["meas"])
            lo_, hi_ = bs_lo, bs_hi
            f_lo, f_hi = ev(lo_)["model_setup_ms"], ev(hi_)["model_setup_ms"]
            if (f_lo - target) * (f_hi - target) > 0:
                res["b_s_matching_mean_measured"] = None
            else:
                for _ in range(14):
                    mid = 0.5 * (lo_ + hi_)
                    fm = ev(mid)["model_setup_ms"]
                    if (fm - target) * (f_lo - target) > 0:
                        lo_, f_lo = mid, fm
                    else:
                        hi_ = mid
                res["b_s_matching_mean_measured"] = 0.5 * (lo_ + hi_)
            res["mean_measured_saved_ms"] = target
            cen = res["b_s"]["central"]
            for g, src in cs["meas"]:
                ms = saved_from_gain(key, g, f0, frame_ms)
                imp = [(cen["model_setup_ms"] - ms) / dc * 1e3 for dc in dcalls]
                res["measured"].append({"gain_pct": g, "src": src, "saved_ms": ms,
                                        "implied_us_per_added_call (most calls, fewest)": imp})
            out["cases"][cs["id"]] = res
            lines.append(f"== {cs['id']}: {cs['what']}  [{cs['src']}]")
            lines.append(f"   b {b:.3f}; listed a frame {T_f:.0f}; {100 * p:.1f} % in strips of {t_s:.2f} -> "
                         f"{S_f:.0f} tris in {N_f:.0f} strips a frame; list vertex {vbar:.2f} B, setup "
                         f"{tset:.3f} us a triangle [I]")
            lines.append(f"   the ICD's counted vertex cut (no CPU cull) {res['counted_vertex_cut_pct']:.1f} %;"
                         f" Glide calls a frame {calls_on:.0f} on, {calls_off[0]:.0f}-{calls_off[1]:.0f} off"
                         f" -> +{dcalls[0]:.0f} to +{dcalls[1]:.0f}")
            for tag in ("lo", "central", "hi"):
                d = res["b_s"][tag]
                bb, ba = d["bus_ms_before_after"]
                sb, sa = d["setup_ms_before_after"]
                lines.append(f"   b_s {d['b_s']:.3f} ({tag:7s}): FIFO bytes removed {d['bytes_removed']:7.0f} "
                             f"({d['pct_of_fifo']:5.1f} %); model, bytes only {d['model_bytes_ms']:.3f} ms "
                             f"({d['model_bytes_gain_pct']:+.1f} %); FIFO-side time {bb - ba:+.3f} ms on the bus, "
                             f"{max(bb, sb) - max(ba, sa):+.3f} ms with the setup ceiling -> "
                             f"{d['model_setup_ms']:.3f} ms ({d['model_setup_gain_pct']:+.1f} %); "
                             f"{d['added_packets']:+.0f} packets ({d['model_session_cost_ms']:+.3f} ms at a)")
            bm = res["b_s_matching_mean_measured"]
            lines.append(f"   the model (setup-aware, no call cost) equals the mean measured gain at b_s = "
                         + (f"{bm:.3f}" if bm is not None else "none in the bounds")
                         + f" (bounds {bs_lo:.3f}-{bs_hi:.3f}, central {b:.3f})")
            for m in res["measured"]:
                imp = m["implied_us_per_added_call (most calls, fewest)"]
                lines.append(f"   measured {m['gain_pct']:+.1f} % = {m['saved_ms']:.3f} ms  [{m['src']}]"
                             f" -> a call would cost {imp[0]:.3f}-{imp[1]:.3f} us to match (central b_s)")
    finally:
        lm.newbytes = orig_nb
    # W on the list path, for contrast: same packets, same calls, same CPU cull; is a list
    # triangle still bus-bound once each vertex loses its 4-byte Z?
    out["W_list_triangle"] = {}
    lines.append("== W on the list path (no packets or calls added, culling unchanged)")
    for key in ("rt", "q3", "tse"):
        tl = vs[key]["by_path"]["trilist"]
        vbar = sum(float(s) * k for s, k in tl.items()) / sum(tl.values())
        bus0 = (3 * vbar + 4.0 / 5.0) / R_MBPS          # us a triangle, a full 15-vertex packet
        bus1 = (3 * (vbar - 4.0) + 4.0 / 5.0) / R_MBPS
        su0, su1 = setup_us(vbar), setup_us(vbar - 4.0)
        out["W_list_triangle"][key] = {"bus_us_before_after": [bus0, bus1], "setup_us_before_after": [su0, su1],
                                       "worst_setup_us": SETUP_US[3]}
        lines.append(f"   {key:4s} list triangle: bus {bus0:.3f} -> {bus1:.3f} us; setup {su0:.3f} -> {su1:.3f} us [I]"
                     f" (at most {SETUP_US[3]:.4f}, the 36-B vertex): still bus-bound by "
                     f"{100 * (bus1 / SETUP_US[3] - 1):.0f} % or more")
    # The strip case most like W: RtCW strips of 2 (bus-bound, central b_s). What share of the
    # setup-aware model's saving did each measurement get, and what does that make W's RtCW model?
    # Added calls are costed at zero here, so if they cost anything the slope did better than this.
    lev = json.load(open(os.path.join(HERE, "levermodel.json")))
    w_ms = lev["rt"]["levers"]["W"]["total_ms"]
    f0 = lm.UNTRACED_FPS["rt"][0]
    s2 = out["cases"]["rt_s2"]
    model = s2["b_s"]["central"]["model_setup_ms"]
    ratios = [m["saved_ms"] / model for m in s2["measured"]]
    w_fps = [1000.0 / (1000.0 / f0 - w_ms * q) for q in ratios]
    out["W_rt_scaled_by_s2"] = {"ratios_measured_over_model": ratios, "W_model_ms": w_ms,
                                "W_ms_scaled": [w_ms * q for q in ratios], "fps": w_fps,
                                "gain_pct": [100.0 * (f / f0 - 1.0) for f in w_fps]}
    lines.append("== RtCW strips of 2 as a slope check for W (calls costed at zero)")
    lines.append("   measured / model: " + ", ".join(f"{q:.2f}" for q in ratios)
                 + f" -> W's RtCW {w_ms:.3f} ms becomes "
                 + ", ".join(f"{w_ms * q:.3f} ms ({f:.1f} fps, {100 * (f / f0 - 1):+.1f} %)" for q, f in zip(ratios, w_fps)))
    with open(os.path.join(HERE, "oncard.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
