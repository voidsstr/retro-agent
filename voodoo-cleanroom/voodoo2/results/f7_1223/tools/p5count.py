#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""p5count.py - per-vertex P5 counts for plan F7's WHY.md (clean-room lane, mglx, 2026-12-23).

    python3 p5count.py <minigl/tools> <dis.txt> <demo1u.trace> [drain] > counts.json

p5model.py's Model.run, instruction for instruction (it reproduces pktcost.py p5's clocks a
vertex, as model/p5u.txt lists them), plus counters the model does not keep: pairs, AGI clocks
and events, x87 instructions, FP-latency stall clocks (and the part spent waiting for an FDIV),
FXCH and paired FXCH, FDIV, an FDIV's shadow (clocks of other work between its issue and the
next x87 instruction) and its wait, loads, stores, FIFO stores (pktcost.FifoStores: since the
review of 2026-12-23 the x87 bodies' drain into the SINK on the stack is not one),
branches, taken, mispredicts and their clocks - per pass and layout, per function group, per
vertex written (all in, the bus left out) and as least-squares slopes over the emitting calls.
<dis.txt>: i686-w64-mingw32-objdump -d -M intel --insn-width=16 of pkttime.full.exe;
<demo1u.trace>: pkttime traceu's output (its index beside it). An estimate, not a timing."""
import json
import sys
from collections import defaultdict

sys.path.insert(0, sys.argv[1])            # minigl/tools
import p5model as P
from pktcost import FifoStores           # the FIFO's stores: not the drain's into the SINK

LONG_AGO = P.LONG_AGO
PASSES = ("UA", "UC", "PA", "PC", "UX")
SKIP = ("_pt_one.isra.0", "_pt_one", "_tr_put")


def group(f):
    if f.startswith("_mgl_pkt_x87_"):
        return f[1:]
    if f in ("_pk_body_c", "_pk_put", "_mgl_xform", "_mgl_emit_pkt", "_pk_vok", "_pk_keep_t"):
        return f[1:]
    if f.startswith("_pk_prep"):
        return "pk_prep"
    return "other"


class M(P.Model):
    def run(self, eips, skip_funcs=()):
        ins = self.ins
        now = 0.0
        reg_ready = defaultdict(lambda: LONG_AGO)
        reg_esp_impl = {}
        fst = [LONG_AGO] * 8
        fpu_busy = 0.0
        last_fmul = -9.0
        prev = None
        prev_t = 0.0
        wb = []
        st = defaultdict(lambda: defaultdict(float))     # group -> counter -> value
        n = len(eips)
        k = 0
        last_eip = None
        div_t = None
        fifo_store = FifoStores()
        while k < n:
            eip = eips[k]
            i = ins.get(eip)
            if i is None:
                self.unknown += 1
                now += 1
                prev = None
                k += 1
                continue
            if i.func in skip_funcs or i.mn == "int3":
                k += 1
                prev = None
                continue
            g = st[group(i.func)]
            if eip == last_eip and i.rep:
                now += 1
                g["rep"] += 1
                g["clocks"] += 1
                k += 1
                continue
            last_eip = eip
            now_before = now
            nxt = eips[k + 1] if k + 1 < n else None
            t0 = 0.0
            for r in i.reads:
                if r in i.areg or (r == "esp" and i.esp_impl and reg_esp_impl.get("esp")):
                    continue
                if reg_ready[r] > t0:
                    t0 = reg_ready[r]
            for r in i.areg:
                need = reg_ready[r] + (0 if (r == "esp" and reg_esp_impl.get("esp")) else 1)
                if need > t0:
                    if need > now and reg_ready[r] <= now:
                        g["agi"] += need - now
                        g["agis"] += 1
                    t0 = need
            fp = i.fp
            t0_int = t0
            if fp is not None:
                kind = fp[0]
                ready = 0.0
                for s in fp[5]:
                    ready = max(ready, fst[s] + (1 if kind == "store" else 0))
                divwait = 0.0
                if kind != "fxch" and fpu_busy > ready:
                    if fpu_busy > max(now, t0, ready):
                        divwait = fpu_busy - max(now, t0, ready)
                    ready = fpu_busy
                if kind == "mul":
                    ready = max(ready, last_fmul + 2)
                if ready > t0:
                    if ready > now:
                        g["fpstall"] += ready - max(now, t0)
                        g["fpstall_div"] += min(divwait, ready - max(now, t0))
                    t0 = ready
            if fp is not None and fp[0] != "fxch" and div_t is not None:
                # the first x87 instruction after a divide: what it waited, and what ran meanwhile
                start = max(now, t0_int)
                w = max(0.0, t0 - start)
                g["div_wait"] += w
                g["div_shadow"] += max(0.0, start - (div_t + 1))
                div_t = None
            paired = False
            if prev is not None and t0 <= prev_t:
                if fp is not None and fp[0] == "fxch" and prev.fp is not None and prev.fp[6]:
                    paired = True
                elif fp is None and prev.fp is None and prev.pair in ("UV", "U") and i.pair in ("UV", "V"):
                    dep = (i.reads | i.writes | i.areg) & prev.writes
                    if prev.esp_impl and i.esp_impl:
                        dep.discard("esp")
                    paired = not dep
            if paired:
                t = prev_t
                end = t + (0 if fp is not None else i.dur)
                if end > now:
                    now = end
                prev = None
                g["pairs"] += 1
            else:
                t = t0 if t0 > now else now
                now = t + i.dur
                prev, prev_t = i, t
            if fp is None:
                lat = i.dur if i.dur > 1 else 1
                for r in i.writes:
                    reg_ready[r] = t + lat
                    reg_esp_impl[r] = i.esp_impl
            else:
                kind = fp[0]
                if kind == "load":
                    fst = [t + fp[2]] + fst[:7]
                elif kind == "store":
                    if fp[4]:
                        fst = fst[1:] + [0.0]
                elif kind == "move":
                    dst = fp[7]
                    fst[dst] = fst[0]
                    if fp[4]:
                        fst = fst[1:] + [0.0]
                elif kind == "fxch":
                    s = fp[7]
                    fst[0], fst[s] = fst[s], fst[0]
                elif kind in ("add", "mul", "div", "unary", "other"):
                    dst = fp[7]
                    fst[dst] = t + fp[2]
                    if fp[4]:
                        fst = fst[1:] + [0.0]
                    if kind == "mul":
                        last_fmul = t
                    if kind == "div":
                        fpu_busy = t + fp[2]
                        g["fdiv"] += 1
                        div_t = t
                elif kind == "cmp":
                    for _ in range(fp[4]):
                        fst = fst[1:] + [0.0]
                if "eax" in i.writes:
                    reg_ready["eax"] = t + i.dur
                g["fp_ins"] += 1
                if kind == "fxch":
                    g["fxch"] += 1
                    g["fxch_free"] += 1 if paired else 0
            if i.store and fifo_store(i):
                g["fifo_stores"] += 1
                wb = [x for x in wb if x > t]
                if len(wb) >= 2:
                    wait = min(wb) - t
                    g["bus"] += wait
                    now += wait
                    t += wait
                    wb = [x for x in wb if x > t]
                wb.append((max(wb) if wb else t) + self.drain)
            fifo_store.see(i)
            if i.load:
                g["loads"] += 1
            if i.store:
                g["stores"] += 1
            if i.br is not None and nxt is not None:
                fall = eip + i.size
                taken = nxt != fall
                e = self.btb.get(eip)
                if i.br == "jcc":
                    pred_taken = e is not None and e[0] >= 2
                    miss = pred_taken != taken or (taken and e is not None and e[1] != nxt)
                    if e is None:
                        cnt = 3
                    else:
                        cnt = min(3, e[0] + 1) if taken else max(0, e[0] - 1)
                    if taken or e is not None:
                        self.btb[eip] = (cnt, nxt if taken else (e[1] if e else None))
                else:
                    miss = e is None or e[1] != nxt
                    self.btb[eip] = (3, nxt)
                g["branches"] += 1
                g["taken"] += 1 if taken else 0
                if miss:
                    pen = 4 if paired else 3
                    now += pen
                    g["mispredict"] += pen
                    g["mispredicts"] += 1
                prev = None
            g["clocks"] += now - now_before
            g["instructions"] += 1
            k += 1
        return now, st


def main():
    tools, dis, trace = sys.argv[1:4]
    drain = float(sys.argv[4]) if len(sys.argv) > 4 else 7.56
    ins = P.load_disasm(open(dis).read())
    calls = P.read_trace(open(trace, "rb").read())
    index = P.read_index(open(trace + ".idx", "rb").read())
    out = {}
    for bus in (False, True):
        m = M(ins, drain=drain)
        if not bus:
            m.drain = 0.0      # no bus: two buffers that drain at once
        agg = {}
        for cid, eips in calls:
            r = index.get(cid)
            if r is None:
                continue
            clk, st = m.run(eips, SKIP)
            key = "%s 0x%08x" % (PASSES[r["pass_"]], r["pm"])
            a = agg.setdefault(key, {"calls": 0, "refused": 0, "verts": 0, "clocks": 0.0, "fit": [],
                                     "g": defaultdict(lambda: defaultdict(float))})
            a["calls"] += 1
            a["refused"] += r["ret"] == 0
            a["verts"] += r["verts"]
            a["clocks"] += clk
            if r["ret"] != 0:
                a["fit"].append((r["verts"], clk, {gn: dict(c) for gn, c in st.items()}))
            for gn, c in st.items():
                for kk, v in c.items():
                    a["g"][gn][kk] += v
        out["bus" if bus else "nobus"] = agg
    res = {}
    for which, agg in out.items():
        for key, a in agg.items():
            row = res.setdefault(key, {"calls": a["calls"], "refused": a["refused"], "verts": a["verts"]})
            row["clocks_" + which] = a["clocks"]
            row["per_vertex_" + which] = a["clocks"] / a["verts"] if a["verts"] else None
            # least squares on emitting calls: clocks = a + b verts
            xs = [f[0] for f in a["fit"]]
            ys = [f[1] for f in a["fit"]]
            if len(set(xs)) >= 3:
                n = len(xs); mx = sum(xs) / n; my = sum(ys) / n
                sxx = sum((x - mx) ** 2 for x in xs); sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
                row["fit_per_vertex_" + which] = sxy / sxx
                row["fit_per_call_" + which] = my - sxy / sxx * mx
            if which == "nobus":
                gs = {}
                for gn, c in a["g"].items():
                    gs[gn] = {kk: v / a["verts"] if a["verts"] else None for kk, v in c.items()}
                    gs[gn]["_total_clocks"] = c["clocks"]
                row["per_vertex_by_group"] = gs
                # per-vertex slope of each counter (emitting calls), summed over groups
                slopes = {}
                if len(set(xs)) >= 3:
                    keys = set()
                    for f in a["fit"]:
                        for gn, c in f[2].items():
                            keys |= {(gn, kk) for kk in c}
                    for gk in keys:
                        yy = [f[2].get(gk[0], {}).get(gk[1], 0.0) for f in a["fit"]]
                        my2 = sum(yy) / n
                        sxy2 = sum((x - mx) * (y - my2) for x, y in zip(xs, yy))
                        slopes.setdefault(gk[0], {})[gk[1]] = sxy2 / sxx
                row["slope_by_group"] = slopes
    json.dump(res, sys.stdout, indent=1, sort_keys=True)


main()
