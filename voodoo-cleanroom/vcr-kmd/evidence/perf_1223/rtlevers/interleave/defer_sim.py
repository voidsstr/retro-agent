#!/usr/bin/env python3
"""defer_sim.py - lever D (call deferral) alone and on top of the interleave (lever B), on RtCW's
FX_GLIDE_FIFOSTAT trace (clean-room lane, host only). Written for review finding 2.

D: when a draw ends, the ICD holds back its last grDrawVertexArray call(s): a list of pointers into
fxMesa->verts, no copy of vertex data. It makes them at its next Glide-touching point: the entry of
fxRunPipeline for the next draw (before fxSetupFXUnits' grTexSource, and before the next draw's
vertex work overwrites fxMesa->verts), or any other ICD Glide call (clear, swap, LFB, finish,
texture download). The held bytes then drain while the CPU does the next draw's setup and vertex
work, time in which the bus is idle today.

THE REPLAY is sequential, because D moves packets past other events (interleave_sim.py's open
loop cannot reorder). Each event keeps the CPU gap before it (from the later of the previous
session's end and any read's end after it); each session keeps its non-stall time; the bus follows
fifosim's law (interleave_sim.py's docstring). Checks, printed: with no change it reproduces every
traced frame exactly; with interleave_sim's B plan and no deferral it gives interleave_sim's gain.

WHERE THE FLUSH GOES ("site"): j = the first session after the draw's last packet.
  - j an IMMEDIATE ICD call (interleave_sim.IMMEDIATE: grTexSource, grTexClampMode,
    grTexMipMapMode, clear, flush, swap): the flush goes right before j. The ICD's own work between
    fxRunPipeline's entry and j really follows the flush; the replay leaves it before the flush,
    which is conservative for D.
  - else j is inside the next draw's grDrawVertexArray (its validate burst) or is its first packet.
    The next draw's vertex work sits at the end of j's gap (interleave_sim.wgap_session); the flush
    goes before it (the ICD's setup before that work is again left before the flush: conservative). With B on, that work has moved into the next draw's slices, so the flush lands
    right before j.
Two bounding placements are printed for D alone:
  - "before j" for every draw (the reviewer's defer.py). In the second case it flushes after the
    next draw's vertex work has overwritten fxMesa->verts, so it cannot be built.
  - "W before j" for every draw (the reviewer's defer2.py). In the first case it puts the flush
    inside the game's own work, which the ICD never sees.
Not deferred: a draw under --min-bytes or with one packet; a draw with a read of the card (LFB
lock, swap, status read) between its first packet and j - the frame's last draw is one (the swap).
The tail: the draw's last packets, at least --tail bytes, never its first packet.
The deferral's own cost (--ovh-us, a draw) stays in the deferring draw, as does B's work for the
held slices: the vertices are built in the slice loop, only the calls wait.

Every number printed is a model output [I] unless the line says measured.

Usage: python3 -B defer_sim.py [--out results]
"""
import argparse
import importlib.util
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("interleave_sim_ro", os.path.join(HERE, "interleave_sim.py"))
ils = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ils)


def frame_sites(fs, tr, row):
    """the site (file, line) of each event of ils.frame_events, in the same order; None for reads"""
    t0 = row["t0"]
    out = []
    for t, dur, a, info in tr.records(row):
        ty = fs.rtype(info)
        ts = t0 + t
        if ty == fs.T_SESSION:
            out.append((ts, 1, fs.site(tr, info)))
        elif ty == fs.T_SWAP:
            out.append((ts + a, 0, None))
        elif ty == fs.T_LFBLOCK:
            if not (a & fs.GR_LFB_NOIDLE):
                out.append((ts + dur, 0, None))
        elif ty in fs.READS:
            out.append((ts + dur, 0, None))
    out.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in out]


def build_items(evs, row, sm):
    """[kind, gap, resid, bytes, noend, vkind, event index] in event order. A session's gap runs
    from the later of the previous session's end and the last read's end; resid = measured
    duration - modelled stall. A read ('r') keeps its end - the previous session's end."""
    items = []
    prev_end = row["t0"]
    last_read = None
    for i, it in enumerate(evs):
        if it[0] == "s":
            _, s, d, B, noend, vk = it
            ref = prev_end if last_read is None else max(prev_end, last_read)
            resid = d if sm[i] is None else d - sm[i]
            items.append(["s", s - ref, resid, B, noend, vk, i])
            prev_end = s + d
            last_read = None
        else:
            items.append(["r", it[1] - prev_end, 0.0, 0, False, "r", i])
            last_read = it[1]
    return items


def measured_end(evs):
    return max((it[1] + it[2]) if it[0] == "s" else it[1] for it in evs)


def replay(items, row, P, a, c):
    """(end of the frame's last event, total stall, read clamps) under fifosim's law"""
    T = row["t0"]
    prev_end = row["t0"]
    last_read = None
    stall = 0.0
    clamps = 0
    end = row["t0"]
    for it in items:
        if it[0] == "r":
            r = prev_end + it[1]
            if T > r:
                T = r
                clamps += 1
            last_read = r
            end = max(end, r)
            continue
        _, gap, resid, B, noend, vk, i = it
        ref = prev_end if last_read is None else max(prev_end, last_read)
        s = ref + gap
        if noend:
            T = max(T, s) + B / P.R
            e_cpu = s + resid
        else:
            I = a + c * B
            Tp = max(T, s) + B / P.R
            e = max(s + I, Tp - P.L / P.R)
            st = e - (s + I)
            stall += st
            T = Tp
            e_cpu = s + resid + st
        prev_end = e_cpu
        last_read = None
        end = max(end, e_cpu)
    return end, stall, clamps


def with_b(items, adj_w, adj_s):
    """B's gap changes applied in place (the same change interleave_sim's open loop makes)"""
    out = []
    for it in items:
        it = list(it)
        if it[0] == "s":
            it[1] += adj_w.get(it[6], 0.0) + adj_s.get(it[6], 0.0)
        out.append(it)
    return out


def defer(items, evs, sites, draws, facts, adj_w, adj_s, dcfg, cnt):
    """the item list with D applied on top of B's gap changes (adj_w/adj_s; empty = B off)"""
    pos = {it[6]: k for k, it in enumerate(items)}
    gap_o = {it[6]: it[1] for it in items if it[0] == "s"}
    moves = {}
    moved = set()
    for n, (dr, f) in enumerate(zip(draws, facts)):
        if f["bytes"] < dcfg["min_bytes"] or len(dr) < 2:
            cnt["small"] += 1
            continue
        j = dr[-1] + 1 if dr[-1] + 1 < len(evs) else None
        if j is None or evs[j][0] != "s" or any(evs[q][0] != "s" for q in range(dr[0], dr[-1] + 1)):
            cnt["read"] += 1
            continue
        tail = []
        acc = 0
        for q in reversed(dr[1:]):
            tail.insert(0, q)
            acc += evs[q][3]
            if acc >= dcfg["tail"]:
                break
        nxt = facts[n + 1] if n + 1 < len(facts) else None
        here = gap_o[j] + adj_w.get(j, 0.0)            # the gap before j, B's removal applied
        imm = sites[j] in ils.IMMEDIATE
        if dcfg["place"] == "site":
            if imm:
                wrem = 0.0
            else:
                wsit = min(nxt["W"], max(0.0, gap_o[j])) if (nxt and nxt["wsess"] == j) else 0.0
                wrem = max(0.0, wsit + adj_w.get(j, 0.0))   # what B left of it before j
        elif dcfg["place"] == "w_before_j":
            wrem = min(nxt["W"], max(0.0, here)) if nxt else 0.0
        else:                                           # before_j
            wrem = 0.0
        pre = max(0.0, here - wrem)
        post = (here - pre) + adj_s.get(j, 0.0)
        left = sum(adj_s.get(t, 0.0) for t in tail) + dcfg["ovh_cyc"]
        moves[j] = (tail, pre, post, left)
        moved.update(tail)
        cnt["deferred"] += 1
        cnt["bytes"] += acc
        cnt["imm" if imm else "entry"] += 1
    out = []
    for it in items:
        i = it[6]
        if it[0] == "s" and i in moved:
            continue
        if it[0] == "s" and i in moves:
            tail, pre, post, left = moves[i]
            for k, t in enumerate(tail):
                ti = items[pos[t]]
                g = (left + pre + gap_o[t]) if k == 0 else gap_o[t]
                out.append(["s", g, ti[2], ti[3], ti[4], ti[5], t])
            out.append(["s", post, it[2], it[3], it[4], it[5], i])
            continue
        if it[0] == "s":
            out.append(["s", gap_o[i] + adj_w.get(i, 0.0) + adj_s.get(i, 0.0)] + list(it[2:]))
        else:
            out.append(list(it))
    return out


def run_case(ctx, bcfg, dcfg):
    """bcfg None = B off; dcfg None = D off. Returns per-frame figures."""
    fs, tr, rows, P, intr, pre, sites = ctx["fs"], ctx["tr"], ctx["rows"], ctx["P"], ctx["intr"], \
        ctx["pre"], ctx["sites"]
    a, c, delta = intr
    cyc_ms = P.hz / 1000.0
    cfg = ils.prep_cfg(bcfg or ctx["bdesign"], P, pre)
    allw, alpha = ils.weights_alpha(pre, cfg, cyc_ms)
    cnt = dict(deferred=0, bytes=0, imm=0, entry=0, read=0, small=0)
    tot = dict(shift=0.0, stall=0.0, stall0=0.0, exact=True)
    for (row, evs, draws), ws, st in zip(pre, allw, sites):
        sm, _ = ils.today_closed(evs, row, P, a, c)
        items = build_items(evs, row, sm)
        end0, stall0, _ = replay(items, row, P, a, c)
        if abs(end0 - measured_end(evs)) > 1e-6:
            tot["exact"] = False
        adj, facts, (adj_w, adj_s) = ils.plan_frame(evs, draws, cfg, alpha, ws)
        if bcfg is None:
            adj_w, adj_s = {}, {}
        if dcfg is None:
            new = with_b(items, adj_w, adj_s)
        else:
            d = dict(dcfg)
            d["ovh_cyc"] = d["ovh_us"] * P.hz / 1e6
            new = defer(items, evs, st, draws, facts, adj_w, adj_s, d, cnt)
        end1, stall1, _ = replay(new, row, P, a, c)
        tot["shift"] += end1 - end0
        tot["stall"] += stall1
        tot["stall0"] += stall0
    n = len(pre)
    ms = lambda v: v / n / cyc_ms
    gain = -ms(tot["shift"])
    return dict(gain_ms=gain, fps_gain_pct=100.0 * (ils.BODY_FRAME_MS / (ils.BODY_FRAME_MS - gain) - 1.0),
                stall_today_ms=ms(tot["stall0"]), stall_new_ms=ms(tot["stall"]),
                deferred_per_frame=cnt["deferred"] / n, deferred_bytes_per_frame=cnt["bytes"] / n,
                flush_before_immediate_per_frame=cnt["imm"] / n,
                flush_before_vertex_work_per_frame=cnt["entry"] / n,
                skipped_read_per_frame=cnt["read"] / n, skipped_small_per_frame=cnt["small"] / n,
                replay_exact=tot["exact"])


def j_classes(ctx):
    """measured: what the first session after each draw is, per frame"""
    from collections import Counter
    k = Counter()
    for (row, evs, draws), st in zip(ctx["pre"], ctx["sites"]):
        for dr in draws:
            j = dr[-1] + 1
            if j >= len(evs) or evs[j][0] != "s":
                k["a read (swap, LFB, status)"] += 1
            elif st[j] in ils.IMMEDIATE:
                k["%s:%d (ICD call)" % st[j]] += 1
            elif evs[j][5] in ("L", "F", "T"):
                k["the next draw's first packet"] += 1
            else:
                k["a validate session (%s:%d)" % st[j]] += 1
    n = len(ctx["pre"])
    return {name: v / n for name, v in k.most_common()}


TAILS = (433, 940, 1300, 2000)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--trace", default=ils.DEF_TRACE)
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    args = ap.parse_args(argv)
    fs = ils.load_fifosim()
    tr = fs.Trace.load(args.trace)
    rows = [r for r in tr.rows if fs.usable(tr, r) is None]
    P = fs.Params(tr.h["tsc_hz"], bus_mbps=230.0, lead=940.0)
    a, c, ncl, delta = fs.fit_intrinsic(tr, rows, P)
    intr = (a, c, delta)
    bdesign = dict(ils.DEFAULTS)
    pre = ils.prepare(fs, tr, rows, P, bdesign["split_us"])
    sites = [frame_sites(fs, tr, row) for row in rows]
    for (row, evs, draws), st in zip(pre, sites):
        assert len(evs) == len(st)
    ctx = dict(fs=fs, tr=tr, rows=rows, P=P, intr=intr, pre=pre, sites=sites, bdesign=bdesign)
    out = {"trace": os.path.relpath(args.trace, ils.EV), "frames": len(rows), "cases": []}
    L = [f"trace {out['trace']}: {len(rows)} usable frames; I(B) = {a:.1f} + {c:.3f}*B cycles; "
         f"R 230 MB/s, L 940 B; gains applied to the {ils.BODY_FRAME_MS} ms body frame",
         "every figure below is a model output [I] unless marked measured", ""]
    jc = j_classes(ctx)
    out["first_session_after_a_draw"] = jc
    L.append("measured: the first event after a draw's last packet, per frame")
    for name, v in jc.items():
        L.append(f"  {v:6.1f}  {name}")
    L.append("")

    nob = run_case(ctx, None, None)
    bopen = ils.run(fs, tr, rows, P, intr, bdesign, {})
    bseq = run_case(ctx, bdesign, None)
    L.append(f"check: no change reproduces every frame exactly: {nob['replay_exact']} "
             f"(gain {nob['gain_ms']:.6f} ms)")
    L.append(f"check: B design, this sequential replay {bseq['gain_ms']:.4f} ms; interleave_sim's open "
             f"loop {bopen['gain_ms']:.4f} ms")
    L.append("")
    hdr = (f"{'case':<58} | {'gain ms':>7} {'fps':>6} | {'stall ms':>13} | {'defer/f':>7} "
           f"{'B/f':>6} {'imm':>5} {'entry':>5}")
    L.append(hdr)

    def row(label, r):
        out["cases"].append(dict(r, label=label))
        L.append(f"{label[:58]:<58} | {r['gain_ms']:7.3f} {r['fps_gain_pct']:+5.2f}% | "
                 f"{r['stall_today_ms']:5.3f}->{r['stall_new_ms']:5.3f} | {r['deferred_per_frame']:7.1f} "
                 f"{r['deferred_bytes_per_frame']:6.0f} {r['flush_before_immediate_per_frame']:5.1f} "
                 f"{r['flush_before_vertex_work_per_frame']:5.1f}")

    def D(tail, place="site", ovh=0.2, minb=1880):
        return dict(tail=tail, place=place, ovh_us=ovh, min_bytes=minb)

    row("B alone, the design (k 10, first 5)", bseq)
    for t in TAILS:
        row(f"D alone, tail >= {t} B, flush site-aware", run_case(ctx, None, D(t)))
    row("D alone, tail >= 940 B, site-aware, ovh 0.5 us", run_case(ctx, None, D(940, ovh=0.5)))
    row("D alone, tail >= 940 B, site-aware, ovh 1.0 us", run_case(ctx, None, D(940, ovh=1.0)))
    row("D alone, tail >= 940 B, site-aware, every draw (min 0)", run_case(ctx, None, D(940, minb=0)))
    row("D alone, tail >= 940 B, flush before j (bound, not buildable)",
        run_case(ctx, None, D(940, "before_j")))
    row("D alone, tail >= 940 B, flush W before j (bound, optimistic)",
        run_case(ctx, None, D(940, "w_before_j")))
    row("D alone, tail >= 1300 B, flush W before j (bound, optimistic)",
        run_case(ctx, None, D(1300, "w_before_j")))
    for t in (940, 1300):
        row(f"B + D, tail >= {t} B, site-aware", run_case(ctx, bdesign, D(t)))
    row("B + D, tail >= 940 B, site-aware, ovh 0.5 us", run_case(ctx, bdesign, D(940, ovh=0.5)))
    b2 = dict(bdesign, ovh_mult=2.0)
    row("B at overhead x2 alone", run_case(ctx, b2, None))
    row("B at overhead x2 + D, tail >= 940 B, site-aware", run_case(ctx, b2, D(940)))
    b3 = dict(bdesign, ovh_mult=3.0)
    row("B at overhead x3 alone", run_case(ctx, b3, None))
    row("B at overhead x3 + D, tail >= 940 B, site-aware", run_case(ctx, b3, D(940)))
    text = "\n".join(L) + "\n"
    print(text, end="")
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "rt_defer.txt"), "w") as f:
        f.write(text)
    with open(os.path.join(args.out, "rt_defer.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
