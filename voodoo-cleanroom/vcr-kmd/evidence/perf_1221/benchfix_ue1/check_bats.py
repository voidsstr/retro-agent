"""Read-only: every queued cell's launch batch (bench_env + launch_bat, as ue1step's do_bat builds it)
from the q2once bench, round 1 (f7c93309) and round 2 - nothing touches a box."""
import importlib.util, inspect, json, sys
from pathlib import Path
sys.dont_write_bytecode = True
Q = Path("/home/voidsstr/development/retro-agent/.claude/worktrees/q2once")

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

benches = {k: load("b_" + k, p) for k, p in (("old", sys.argv[1]), ("r1", sys.argv[2]), ("r2", sys.argv[3]))}
aa = load("aa_ro", Q / "scripts/benchmarks/v56k_aa_round.py")
roots = [Q / "voodoo-cleanroom/vcr-kmd/evidence" / d for d in ("perf_1219", "perf_1220", "perf_1221", "perf_1222")]
files = sorted(p for r in roots for p in r.rglob("cells*.json"))
n = 0
r1_r2_diff, old_r2_diff, errs = [], {}, []
for f in files:
    for cell in json.loads(f.read_text()):
        if not (isinstance(cell, list) and len(cell) == 5):
            continue
        n += 1
        argv = aa.bench_argv(cell, 5, "192.0.2.1", "OUTDIR")
        envs = [argv[i + 1] for i, a in enumerate(argv) if a == "--env"]
        extra = dict(e.split("=", 1) for e in envs)
        base, _, api = cell[1].partition(":")
        bats = {}
        for k, vb in benches.items():
            try:
                t = vb.TITLES[base](api) if api else vb.TITLES[base]()
                w, h = (int(x) for x in str(cell[2]).lower().split("x"))
                env = vb.bench_env(5, dict(extra))
                npar = len(inspect.signature(t.launch_bat).parameters)
                bats[k] = t.launch_bat(w, h, int(cell[3]), env) if npar == 4 else t.launch_bat(env)
            except Exception as e:
                bats[k] = f"EXC {type(e).__name__}: {e}"
        if bats["r1"] != bats["r2"]:
            r1_r2_diff.append((str(f.relative_to(Q)), cell[0], cell[1], str(bats["r1"])[:300], str(bats["r2"])[:300]))
        if bats["old"] != bats["r2"]:
            old_r2_diff.setdefault(cell[1], 0)
            old_r2_diff[cell[1]] += 1
        if any(str(b).startswith("EXC") for b in bats.values()):
            errs.append((cell[1], {k: str(v)[:80] for k, v in bats.items() if str(v).startswith("EXC")}))
print(f"cells {n} in {len(files)} files")
print(f"round 1 vs round 2 batch differs on {len(r1_r2_diff)} cell(s)", r1_r2_diff[:5])
print(f"q2once bench vs round 2 batch differs on {sum(old_r2_diff.values())} cell(s), by lane: {old_r2_diff}")
print(f"constructor/launch_bat exceptions: {len(errs)}", errs[:5])
