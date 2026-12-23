#!/usr/bin/env python3
"""How much the lever answer depends on the model's two bus constants.

levermodel.py uses the stall model's measured constants: R = 230 MB/s (the CPU's write-combined
writes to the card over PCI-66) and L = 940 B (how far the CPU can run ahead of the bus).
This re-runs the W lever (the largest single lever) for every pair of R in {200, 230, 260} MB/s
and L in {640, 940, 1240} B, refitting nothing else, and prints the time saved per frame.
Host-only: reads the archived traces, writes sensitivity.json beside this script.
"""
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import levermodel as lm  # noqa: E402
fs = lm.fs

RS = (200.0, 230.0, 260.0)
LS = (640.0, 940.0, 1240.0)


def main():
    out = {}
    for key in ("rt", "q3", "tse"):
        tr = fs.Trace.load(os.path.join(lm.vsizes.FS, "traces", f"fifostat_{key}_fs.bin"))
        rows = [r for r in tr.rows if fs.usable(tr, r) is None]
        n = len(rows)
        trick = tr.h["rdtsc_cycles"] + 20
        res = {}
        for R in RS:
            for L in LS:
                P = fs.Params(tr.h["tsc_hz"], R, L, 0, 2000.0, trick, tr.h["hook_cycles"])
                a, c, nclean, delta = fs.fit_intrinsic(tr, rows, P)
                today = fs.model_today(tr, rows, P, (a, c, delta))
                chk = fs.selfcheck(today, P, 0.25)
                r = lm.replay(tr, rows, P, (a, c, delta), "W")
                res[f"R{R:.0f}_L{L:.0f}"] = {
                    "model_stall_ms": P.ms(chk["model_stall_cycles"] / n),
                    "meas_stall_ms": P.ms(chk["meas_stall_cycles"] / n),
                    "selfcheck": chk["verdict"],
                    "W_saved_ms": P.ms((r["cpu"] + r["stall"]) / n),
                    "W_stall_ms": P.ms(r["stall"] / n)}
        out[key] = res
        print(f"== {key}")
        for k, v in res.items():
            print(f"   {k:12s} model stall {v['model_stall_ms']:.3f} (measured {v['meas_stall_ms']:.3f}, "
                  f"{v['selfcheck']}) -> W saves {v['W_saved_ms']:.3f} ms ({v['W_stall_ms']:.3f} of it stall)")
    with open(os.path.join(HERE, "sensitivity.json"), "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
