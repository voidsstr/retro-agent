"""Read-only: run every queued cell's v56k_bench command line through main()'s parse-time checks,
old bench vs new bench, with amain stubbed - nothing touches a box or the network."""
import asyncio, importlib.util, json, os, sys
from pathlib import Path
sys.dont_write_bytecode = True
Q = Path("/home/voidsstr/development/retro-agent/.claude/worktrees/q2once")
OLD, NEW = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(Q / "scripts" / "benchmarks"))   # aa_round's bench_argv / cell_env (read only)

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

old, new = load("bench_old", OLD), load("bench_new", NEW)
aa = load("aa_round_ro", Q / "scripts/benchmarks/v56k_aa_round.py")

def verdict(mod, argv):
    reached = []
    async def stub(args):
        reached.append(args)
        return 0
    saved_argv, saved_amain = sys.argv, mod.amain
    sys.argv, mod.amain = ["v56k_bench.py", *argv], stub
    err = []
    import io, contextlib
    buf = io.StringIO()
    try:
        with contextlib.redirect_stderr(buf):
            mod.main()
        code = 0
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    finally:
        sys.argv, mod.amain = saved_argv, saved_amain
    return code, bool(reached), buf.getvalue().strip().splitlines()[-1:] if buf.getvalue().strip() else []

roots = [Q / "voodoo-cleanroom/vcr-kmd/evidence" / d for d in ("perf_1219", "perf_1220", "perf_1221", "perf_1222")]
files = sorted(p for r in roots for p in r.rglob("cells*.json"))
n_cells = n_g2 = 0
diffs, refusals_both = [], []
out = Path(sys.argv[3])
for f in files:
    try:
        cells = json.loads(f.read_text())
    except Exception as e:
        print("UNREADABLE", f, e); continue
    for cell in cells:
        if not (isinstance(cell, list) and len(cell) == 5):
            continue
        n_cells += 1
        env = aa.cell_env(cell[4])
        if any(k.upper().startswith("FX_G2ON3") for k in env):
            n_g2 += 1
        argv = aa.bench_argv(cell, 5, "192.0.2.1", str(out))[2:]
        vo, vn = verdict(old, argv), verdict(new, argv)
        if (vo[0], vo[1]) != (vn[0], vn[1]):
            diffs.append((str(f.relative_to(Q)), cell[0], cell[1], vo, vn))
        elif vo[0] != 0:
            refusals_both.append((str(f.relative_to(Q)), cell[0], cell[1], vo))
print(f"cells files {len(files)}, cells {n_cells}, cells naming FX_G2ON3_* {n_g2}")
print(f"old and new disagree on {len(diffs)} cell(s)")
for d in diffs:
    print("  DIFF", d)
print(f"refused by BOTH (not this change): {len(refusals_both)}")
for d in refusals_both[:15]:
    print("  BOTH", d)
