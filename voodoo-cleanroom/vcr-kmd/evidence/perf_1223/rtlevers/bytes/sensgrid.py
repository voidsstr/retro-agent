#!/usr/bin/env python3
"""Review finding 4: how far the W lever's modelled saving moves across every bus setting the
stall model accepts. sensitivity.py stepped R and L by 13 % and 32 %; this steps them finely.

  sensgrid.py run <rt|q3|tse>   fit + self-check + W replay at every (R, L) on the grid;
                                writes sensgrid_<key>.json (small: 180 rows of numbers)
  sensgrid.py summary           reads the three, writes sensgrid.json, prints the summary
                                (saved as sensgrid.txt)

Grid: R = 215-250 MB/s in 2.5 steps, L = 700-1200 B in 50 steps plus 940 (the value
levermodel.py uses; overlap2 measured R 230.2-230.8 MB/s and L 937-938 B,
perf_1221/overlap2/README.md:10 and :20). The self-check is fifosim.py's, tolerance 0.25, the
same call levermodel.py makes. Imports levermodel.py read-only; host-only.
"""
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import levermodel as lm  # noqa: E402
fs = lm.fs

RS = [215.0 + 2.5 * i for i in range(15)]
LS = sorted([700.0 + 50.0 * i for i in range(11)] + [940.0])
KEYS = ("rt", "q3", "tse")
REF = "230.0/940"


def run(key):
    tr = fs.Trace.load(os.path.join(lm.vsizes.FS, "traces", f"fifostat_{key}_fs.bin"))
    rows = [r for r in tr.rows if fs.usable(tr, r) is None]
    n = len(rows)
    trick = tr.h["rdtsc_cycles"] + 20
    out = {}
    for R in RS:
        for L in LS:
            P = fs.Params(tr.h["tsc_hz"], R, L, 0, 2000.0, trick, tr.h["hook_cycles"])
            a, c, nclean, delta = fs.fit_intrinsic(tr, rows, P)
            today = fs.model_today(tr, rows, P, (a, c, delta))
            chk = fs.selfcheck(today, P, 0.25)
            r = lm.replay(tr, rows, P, (a, c, delta), "W")
            out[f"{R:.1f}/{L:.0f}"] = {
                "verdict": chk["verdict"], "rel_err": chk["rel_err"],
                "model_stall_ms": P.ms(chk["model_stall_cycles"] / n),
                "meas_stall_ms": P.ms(chk["meas_stall_cycles"] / n),
                "W_ms": P.ms((r["cpu"] + r["stall"]) / n), "W_stall_ms": P.ms(r["stall"] / n),
                "a": a, "c": c}
            print(f"{key} {R:6.1f} {L:6.0f} {chk['verdict']:5s} W {out[f'{R:.1f}/{L:.0f}']['W_ms']:.3f}",
                  file=sys.stderr, flush=True)
    with open(os.path.join(HERE, f"sensgrid_{key}.json"), "w") as fh:
        json.dump(out, fh, indent=0)


def rng(vals):
    return [min(vals), max(vals)] if vals else None


def summary():
    g = {k: json.load(open(os.path.join(HERE, f"sensgrid_{k}.json"))) for k in KEYS}
    passing = {k: sorted(p for p, v in g[k].items() if v["verdict"] == "PASS") for k in KEYS}
    common = sorted(set(passing["rt"]) & set(passing["q3"]) & set(passing["tse"]),
                    key=lambda p: (float(p.split("/")[0]), float(p.split("/")[1])))
    near = [p for p in g["rt"] if 227.5 <= float(p.split("/")[0]) <= 232.5
            and float(p.split("/")[1]) in (900.0, 940.0, 950.0)]
    out = {"grid": {"R": RS, "L": LS}, "ref": REF, "titles": {}}
    lines = [f"grid: R {RS[0]:.1f}-{RS[-1]:.1f} MB/s step 2.5, L {LS[0]:.0f}-{LS[-1]:.0f} B step 50 plus 940;"
             f" {len(RS) * len(LS)} pairs a title; reference {REF} (levermodel.py)",
             f"pairs that pass on all three titles: {len(common)}: {', '.join(common)}"]
    for k in KEYS:
        ref = g[k][REF]["W_ms"]
        allp = rng([g[k][p]["W_ms"] for p in passing[k]])
        com = rng([g[k][p]["W_ms"] for p in common])
        nr = rng([g[k][p]["W_ms"] for p in near if g[k][p]["verdict"] == "PASS"])
        pct = lambda r: [100.0 * (r[0] / ref - 1.0), 100.0 * (r[1] / ref - 1.0)] if r else None
        out["titles"][k] = {"W_ms_at_ref": ref, "ref_verdict": g[k][REF]["verdict"],
                            "passing_pairs": len(passing[k]), "passing": passing[k],
                            "W_ms_over_passing": allp, "pct_vs_ref_over_passing": pct(allp),
                            "W_ms_over_common": com, "pct_vs_ref_over_common": pct(com),
                            "W_ms_near_ref": nr, "pct_vs_ref_near_ref": pct(nr)}
        t = out["titles"][k]
        f = lambda r: f"{r[0]:.3f}-{r[1]:.3f} ms" if r else "none"
        p = lambda r: f"{r[0]:+.1f} % to {r[1]:+.1f} %" if r else "-"
        lines.append(f"{k:4s} W at {REF}: {ref:.3f} ms ({t['ref_verdict']}); {len(passing[k])} passing pairs:"
                     f" W {f(allp)} ({p(pct(allp))}); on the common pairs {f(com)} ({p(pct(com))});"
                     f" R 227.5-232.5 x L 900/940/950 passing: {f(nr)} ({p(pct(nr))})")
    # The review's own grid had no L = 940 column: the same counts without it, for comparison.
    no940 = {k: [p for p in passing[k] if not p.endswith("/940")] for k in KEYS}
    com940 = [p for p in common if not p.endswith("/940")]
    out["without_L940"] = {"passing_pairs": {k: len(no940[k]) for k in KEYS}, "common": com940}
    lines.append("without the L = 940 column (the review's grid): passing pairs "
                 + ", ".join(f"{k} {len(no940[k])}" for k in KEYS) + f"; common {len(com940)}")
    with open(os.path.join(HERE, "sensgrid.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    print("\n".join(lines))


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "run" and sys.argv[2] in KEYS:
        run(sys.argv[2])
    elif len(sys.argv) == 2 and sys.argv[1] == "summary":
        summary()
    else:
        sys.exit("usage: sensgrid.py run <rt|q3|tse> | summary")
