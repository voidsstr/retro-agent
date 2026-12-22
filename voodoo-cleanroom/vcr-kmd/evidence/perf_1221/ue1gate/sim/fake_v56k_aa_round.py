# ue1gate/sim: installed as scripts/benchmarks/v56k_aa_round.py in the simulation's scratch repo. The REAL
# round's names ($REAL_REPO), so `import v56k_aa_round` (test_g2on3_check.py) gets the real cell_env and
# load_cells; only main() is replaced: each cell is fakebox.run_game instead of a v56k_bench process, and
# round.json is written as the round writes it (name, title, res, depth, fps, seconds, bench_rc), with
# each cell's output in <outdir>/<cell>.log as the round keeps it.
# Knobs: SIM_BENCH_RC=<cell>=<rc|None>[,...] - that cell's v56k_bench exit (None: the cell timed out; the
# round still parses its fps from the partial output); SIM_HANG=<cell> - that cell's game runs 600 s and
# $FAKEBOX.hang names this process once it runs (run_sim.sh's SIM_SIGNAL stops the step there);
# SIM_LEAVE_GAME=<cell> - that cell's game is left running, its staged copy too. SIM_SLOW_DEATH=<s> - after a
# TERM the round takes that many seconds to end (a round blocked in a call no signal interrupts, or one that
# runs its own cleanup on a signal); its game stays on the fake box, as a killed bench leaves it.
import argparse
import importlib.util
import json
import os
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
_spec = importlib.util.spec_from_file_location("_v56k_aa_round_real",
                                               os.environ["REAL_REPO"] + "/scripts/benchmarks/v56k_aa_round.py")
_real = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_real)
globals().update({k: v for k, v in vars(_real).items() if not k.startswith("__")})   # cell_env, load_cells...
BASE = {"ut99": 65.3, "unrealgold": 180.2, "deusex": 132.5}


def main():
    import fakebox
    ap = argparse.ArgumentParser()
    for o in ("--host", "--cfg", "--cell-timeout", "--cells-file", "--outdir"):
        ap.add_argument(o)
    for o in ("--no-reboot", "--no-shots", "--dry-run"):
        ap.add_argument(o, action="store_true")
    a = ap.parse_args()
    slow = float(os.environ.get("SIM_SLOW_DEATH") or 0)
    if slow:
        def dying(signum, frame):
            time.sleep(slow)                        # a real sleep: the round is still alive meanwhile
            os._exit(128 + signum)
        signal.signal(signal.SIGTERM, dying)
    cells = _real.load_cells(a.cells_file)
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    if a.dry_run:
        print(f"(sim) dry run: {len(cells)} cell(s)")
        return 0
    brc = dict(kv.split("=", 1) for kv in os.environ.get("SIM_BENCH_RC", "").split(",") if kv)
    rec = {"cells": []}
    for i, c in enumerate(cells, 1):
        name, title, res, depth = c[0], c[1], c[2], c[3]
        env = _real.cell_env(c[4] if len(c) > 4 else [])
        hang = os.environ.get("SIM_HANG") == name
        loaded = fakebox.run_game(title, env, 600 if hang else 1.5 if "_pic" in name else 0.05,
                                  marker=os.environ["FAKEBOX"] + ".hang" if hang else None,
                                  leave=os.environ.get("SIM_LEAVE_GAME") == name)
        fps = BASE[title.split(":")[0]] + 0.2 * (i % 3)
        if title.endswith("+ours"):
            fps += float(os.environ.get("SIM_B_DELTA", "0.4"))
        rc = brc.get(name, "0")
        rc = None if rc == "None" else int(rc)
        (out / f"{name}.log").write_text(f"-> {fps:.1f} fps (sim)\n"
                                         + ("[v56k_aa_round: cell timed out after 1500 s]\n" if rc is None else ""))
        rec["cells"].append({"name": name, "title": title, "res": res, "depth": depth, "fps": round(fps, 1),
                             "seconds": 1, "bench_rc": rc})
        (out / "round.json").write_text(json.dumps(rec, indent=1))
        print(f"[{datetime.now():%H:%M:%S}]   [{i}/{len(cells)}] {name} {title} {res}x{depth}  {fps:.1f} fps"
              + ("" if rc == 0 else "  (timed out)" if rc is None else f"  (v56k_bench exit {rc})")
              + f"   (sim: g2on3 over {loaded})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
