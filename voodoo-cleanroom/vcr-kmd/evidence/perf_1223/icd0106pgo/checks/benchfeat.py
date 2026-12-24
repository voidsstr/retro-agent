#!/usr/bin/env python3
r"""benchfeat.py - is scripts/benchmarks/v56k_bench.py a bench this gate can run on? (ICD 0.1.106 gate,
clean-room lane, 2026-12-23; copied unchanged but for this note into perf_1223/icd0106pgo for the PGO
step, which runs the same cells.) It READS the bench's source (Python's ast) and imports nothing from it,
so it runs nothing and talks to nothing.

    python3 checks/benchfeat.py [--bench <v56k_bench.py>] [--aa-round <v56k_aa_round.py>]

The gate leans on two things master's bench (3288fa10 / 73092078, md5 54c0b054) has and older copies
in other worktrees do not:
  1. DOOM 3 gets 60 s to close after WM_CLOSE: class Doom3 sets close_allowance_s >= 60, and the
     module's close_wait_s() reads the title's close_allowance_s (the run_one close and the cell
     put-back both call it with the title). With 10 s, every DOOM 3 close of the 0.1.106-quality gate
     was force-killed, and one forced close emptied base\doomkey.
  2. DOOM 3's CD key is guarded: Doom3.ensure_key() exists and is called before the launch, after the
     close and after the cell, and the library's copy (DOOM3_KEY_LIBRARY) is defined.
Exit 0 when all of it is there, 1 when anything is missing (each missing piece is said), 2 when the
file cannot be read or parsed. The md5s of the bench and of v56k_aa_round.py are printed beside the
ones the gate was dry-run with (54c0b054, b197dd02) - a different md5 is said, not refused: the
features above are what the gate needs, and the dry run checks the rest against whatever bench is
there.
"""
import argparse
import ast
import hashlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[6]
BENCH = REPO / "scripts" / "benchmarks" / "v56k_bench.py"
AA_ROUND = REPO / "scripts" / "benchmarks" / "v56k_aa_round.py"
DRY_RUN_MD5 = {"bench": "54c0b054", "aa_round": "b197dd02"}
MIN_DOOM3_CLOSE_S = 60
KEY_CHECKS = ("BEFORE THE LAUNCH", "AFTER THE CLOSE", "AFTER THE CELL")


def _const(node):
    return node.value if isinstance(node, ast.Constant) else None


def features(src):
    """-> [missing feature, ...] for the bench's source text ([] = everything the gate needs is there)"""
    tree = ast.parse(src)
    missing = []
    top = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    assigned = {t.id for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}

    doom3 = top.get("Doom3")
    if not isinstance(doom3, ast.ClassDef):
        return ["class Doom3 (DOOM 3's title) is not in the bench"]
    allowance = None
    for n in doom3.body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "close_allowance_s" for t in n.targets):
            allowance = _const(n.value)
    if not isinstance(allowance, (int, float)) or allowance < MIN_DOOM3_CLOSE_S:
        missing.append(f"Doom3.close_allowance_s is {allowance!r}, not >= {MIN_DOOM3_CLOSE_S} s "
                       f"(DOOM 3 would be force-killed after the default 10 s)")

    cws = top.get("close_wait_s")
    if not isinstance(cws, ast.FunctionDef) or "close_allowance_s" not in ast.get_source_segment(src, cws):
        missing.append("close_wait_s() does not read the title's close_allowance_s")
    else:
        callers = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                   and n.func.id == "close_wait_s" and len(n.args) >= 2]
        if not callers:
            missing.append("nothing calls close_wait_s() with the title")

    methods = {n.name for n in doom3.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    if "ensure_key" not in methods:
        missing.append("Doom3.ensure_key() (the CD-key guard) is not in the bench")
    else:
        whens = {_const(n.args[1]) for n in ast.walk(doom3) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Attribute) and n.func.attr == "ensure_key" and len(n.args) >= 2}
        for w in KEY_CHECKS:
            if w not in whens:
                missing.append(f"Doom3 does not check the CD key {w} (ensure_key(..., {w!r}))")
    if "DOOM3_KEY_LIBRARY" not in assigned:
        missing.append("DOOM3_KEY_LIBRARY (the library's copy of the key) is not defined")
    return missing


def md5_line(path, role):
    want = DRY_RUN_MD5[role]
    try:
        got = hashlib.md5(path.read_bytes()).hexdigest()[:8]
    except OSError as e:
        return f"{path.name}: unreadable ({e})"
    return (f"{path.name}: md5 {got}" + (" - the one the gate was dry-run with" if got == want else
                                         f" - NOT the one the gate was dry-run with ({want}): said, not refused"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bench", type=Path, default=BENCH)
    ap.add_argument("--aa-round", type=Path, default=AA_ROUND)
    a = ap.parse_args()
    try:
        src = a.bench.read_text()
        missing = features(src)
    except (OSError, SyntaxError, ValueError) as e:
        print(f"benchfeat: {a.bench} could not be read or parsed: {type(e).__name__}: {e}")
        return 2
    print("benchfeat: " + md5_line(a.bench, "bench") + "; " + md5_line(a.aa_round, "aa_round"))
    if missing:
        for m in missing:
            print(f"benchfeat: MISSING - {m}")
        print(f"benchfeat: {a.bench} is NOT a bench this gate can run on")
        return 1
    print(f"benchfeat: ok - DOOM 3 closes get >= {MIN_DOOM3_CLOSE_S} s (close_allowance_s, read by close_wait_s),"
          f" and its CD key is checked {', '.join(w.lower() for w in KEY_CHECKS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
