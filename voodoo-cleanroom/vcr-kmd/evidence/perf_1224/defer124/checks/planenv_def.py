#!/usr/bin/env python3
r"""planenv_def.py - does the bench line v56k_aa_round.py --dry-run planned for one cell carry the cell's ARM?
(lever D on .124, clean-room lane, 2026-12-24.) run_step.sh's dry run calls it after every piece's plan:

    python3 checks/planenv_def.py <A|B> <round> <cell> <plan file>

The arms of this step are cell environments only (v56k_bench --env), so a switch the round runner or the bench
dropped, doubled or changed on the way makes two arms the same build with nothing to say so. The wanted switches
come from checks/mkcells_def.py's ENV (step A) and b_env (step B) for the arm in the cell's own NAME, not from
the cells file the plan was made from - so a cells file that drifted from the plan is caught too. The planned
bench line must carry every wanted K=V exactly once and no other value of the switches this step varies
(RETROGL_*, FX_PROFILE, FX_GLIDE_SHADOWFIFO*, FX_LOD_BIAS). Exit 0 = as the arm wants, 1 = not (each
difference said), 2 = no bench line or a cell the plan does not have. It reads two files and runs nothing.
"""
import importlib.util
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VARIED = re.compile(r"^(RETROGL_[A-Z0-9_]+|FX_PROFILE|FX_GLIDE_SHADOWFIFO[A-Z0-9_]*|FX_LOD_BIAS)$")


def load_mk():
    spec = importlib.util.spec_from_file_location("mkcells_def", HERE / "mkcells_def.py")
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    return mk


def wanted(mk, step, rnd, cell):
    """the switches the cell's arm must run with, or None when the plan has no such cell"""
    for r, cells in mk.ROUNDS[step]:
        if r != rnd:
            continue
        for name, key, arm, _dll in cells:
            if name != cell:
                continue
            m = mk.NAME.match(name)
            if not m:
                return None
            if key == "bq3_16":
                return mk.b_env(arm, name)
            return dict(mk.ENV[arm])
    return None


def planned(text):
    """[(K, V)] of every --env on the plan's bench line(s), in order; None when there is no bench line"""
    lines = [ln for ln in text.splitlines() if "v56k_bench.py --host " in ln]
    if not lines:
        return None
    out = []
    for ln in lines:
        # the round runner prints the bench's argv joined by single spaces, unquoted (v56k_aa_round.py's log of
        # each run): split on whitespace - a backslash in a Windows path is a character, not an escape
        toks = ln[ln.index("v56k_bench.py --host "):].split()
        for i, t in enumerate(toks):
            if t == "--env" and i + 1 < len(toks):
                k, _, v = toks[i + 1].partition("=")
                out.append((k, v))
    return out


def judge(want, got):
    """-> [difference, ...]: empty when the planned switches are the arm's"""
    bad = []
    for k, v in want.items():
        if any(c.isspace() for c in v):
            bad.append(f"{k}={v!r}: a value with a space cannot be read back from the round runner's unquoted line")
            continue
        vals = [gv for gk, gv in got if gk == k]
        if not vals:
            bad.append(f"{k}={v} is not on the bench line")
        elif len(vals) > 1:
            bad.append(f"{k} is on the bench line {len(vals)} times ({', '.join(repr(x) for x in vals)})")
        elif vals[0] != v:
            bad.append(f"{k}={vals[0]!r} on the bench line, the arm's is {v!r}")
    for k, v in got:
        if VARIED.match(k) and k not in want:
            bad.append(f"{k}={v} on the bench line is not one of the arm's switches")
    return bad


def main(argv):
    if len(argv) != 5 or argv[1] not in ("A", "B"):
        print(__doc__)
        return 2
    step, rnd, cell, plan = argv[1:5]
    mk = load_mk()
    want = wanted(mk, step, rnd, cell)
    if want is None:
        print(f"!!! planenv {rnd}/{cell}: the plan (mkcells_def.py ROUNDS[{step!r}]) has no such cell")
        return 2
    try:
        got = planned(Path(plan).read_text(errors="replace"))
    except OSError as e:
        print(f"!!! planenv {rnd}/{cell}: {plan} could not be read ({e})")
        return 2
    if got is None:
        print(f"!!! planenv {rnd}/{cell}: no v56k_bench.py line in {plan}")
        return 2
    bad = judge(want, got)
    if bad:
        for b in bad:
            print(f"!!! planenv {rnd}/{cell}: {b}")
        return 1
    print(f"planenv {rnd}/{cell}: ok - the bench line carries the arm's {len(want)} switch(es): "
          + " ".join(f"{k}={v}" for k, v in want.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
