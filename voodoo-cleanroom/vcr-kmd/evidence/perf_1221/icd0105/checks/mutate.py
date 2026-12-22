#!/usr/bin/env python3
r"""mutate.py - does tests/python/test_icd0105_gate.py catch each fix being undone? (clean-room lane,
ICD 0.1.105 release gate, 2026-12-22). Host only.

    mutate.py [name ...]

Each mutation is a copy of one gate file with one fix taken out (or the reviewed file whole), written
to a scratch folder; the test file runs with ICD0105_MUT_<FILE> naming that copy, and must FAIL
(pytest exit 1). The real files are never touched. A control run with no mutation must pass. Prints
one line per mutation - CAUGHT or MISSED - and exits 0 only when the control passed and every
mutation was caught.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent            # icd0105/checks
GATE = HERE.parent
REPO = GATE.parents[4]
TEST = REPO / "tests" / "python" / "test_icd0105_gate.py"
FILES = {"GATESUM": ("gatesum.py", "test_gs_"), "GATE": ("run_gate.sh", "test_gate_"),
         "D3FRAMES": ("d3frames.py", "test_d3f_"), "GATEBOX": ("gatebox.py", "test_box_")}
# (name, finding, file, old text, new text); old=None: the reviewed file (checks/*.pre-review.txt) whole
MUTATIONS = (
    ("gs-frames-nov-never-decides", 1, "GATESUM", "crit.append((decides, v, t, lines))",
     "crit.append((v != 'NO VERDICT', v, t, lines))"),
    ("gs-frames-problems-do-not-decide", 1, "GATESUM",
     '"frames were not compared, and that decides"), lines, True',
     '"frames were not compared, and that decides"), lines, False'),
    ("gs-frames-any-count", 1, "GATESUM", "            if sorted(f) != want:", "            if not f:"),
    ("gs-no-spread-ceiling", 2, "GATESUM", "    if wide:\n", "    if False:\n"),
    ("gs-untagged-log-passes", 3, "GATESUM", "                if g in GLVER:", "                if False:"),
    ("gs-compact2-not-required", 5, "GATESUM", "    v, t, lines = compact2_card(root, cs)\n    crit.append((True,",
     "    v, t, lines = compact2_card(root, cs)\n    crit.append((False,"),
    ("gs-compact2-off-arm-may-print", 5, "GATESUM",
     "            if has_c2:\n                faults.append(f\"{where} (arm {arm}): wrote compact2",
     "            if False:\n                faults.append(f\"{where} (arm {arm}): wrote compact2"),
    ("gs-compact2-counters-unchecked", 5, "GATESUM", "        if one + chunk != gathered:", "        if False:"),
    ("gs-pairs-coin-toss", 5, "GATESUM", "    elif all(d > noise for d in ds):", "    elif all(d > 0 for d in ds):"),
    ("gs-first-totals-line", 5, "GATESUM",
     "        tn = TNLTOT.match(t) or tn\n        c2 = C2TOT.match(t) or c2\n        d3 = D3TOT.match(t) or d3",
     "        tn = tn or TNLTOT.match(t)\n        c2 = c2 or C2TOT.match(t)\n        d3 = d3 or D3TOT.match(t)"),
    ("gs-reviewed", 0, "GATESUM", None, None),
    ("gate-no-probe-after-shot", 4, "GATE", '  probe "shot $label"\n', ""),
    ("gate-no-probe-after-frames", 4, "GATE", '  probe "d3frames $tag"\n', ""),
    ("gate-shot-rc-ignored", 4, "GATE", '  [ $rc = 0 ] || [ $ok = 0 ] || stop "trishot $label exited $rc"\n', ""),
    ("gate-frames-rc-ignored", 4, "GATE", '  [ $rc = 0 ] || [ $ok = 0 ] || stop "d3frames $tag exited $rc"\n', ""),
    ("gate-no-verdict-probe-stops", 4, "GATE",
     '    2) echo "!!! after $1 the board\'s health could not be determined - going on, as the bench does" ;;',
     '    2) stop "after $1: no verdict" ;;'),
    ("gate-hold-not-refreshed", 6, "GATE",
     '  out=$(python3 $E/gatebox.py hold --by "$HOLDBY" 240 "$HOLDWHY" 2>&1) \\\n',
     '  out=ok \\\n'),
    ("gate-trap-releases-any-hold", 6, "GATE",
     "trap 'restore; python3 $E/gatebox.py release --by \"$HOLDBY\"' EXIT",
     "trap 'restore; python3 scripts/fleet/deployhold.py release '$HOST EXIT"),
    ("gate-one-baseline", 8, "GATE", 'for base in "$BASE_A" "$BASE_B"; do', 'for base in "$BASE_A"; do'),
    ("gate-restore-fixed-baseline", 8, "GATE",
     "  if ! python3 $RESTORE --icd $FOUND_DLL --want $FOUND_ICD --local; then",
     "  if ! python3 $RESTORE --icd $D100 --want aa5b20e2 --local; then"),
    ("gate-reviewed", 0, "GATE", None, None),
    ("d3f-always-0", 4, "D3FRAMES", "    return 1 if probs else 0", "    return 0"),
    ("d3f-glide-gone-unchecked", 4, "D3FRAMES", '    if "(folder listed: gone)" not in said:', "    if False:"),
    ("d3f-old-frames-count", 4, "D3FRAMES", "if f.stat().st_mtime >= since - 2", "if True"),
    ("d3f-reviewed", 0, "D3FRAMES", None, None),
    ("box-wedge-is-ok", 4, "GATEBOX", "    if health is False:", "    if False:"),
    ("box-dead-agent-unasked", 4, "GATEBOX", "    if not await agent_alive(box):", "    if False:"),
    ("box-taken-hold-is-ok", 6, "GATEBOX", "another job's hold, left alone\")\n        return 3",
     "another job's hold, left alone\")\n        return 0"),
    ("box-release-any-hold", 6, "GATEBOX", "by=a.by)", "by=None)"),
    ("box-reviewed", 0, "GATEBOX", None, None),
)


def pytest(env_extra, k):
    env = {k2: v for k2, v in os.environ.items() if not k2.startswith("ICD0105_")}
    env.update(env_extra)
    r = subprocess.run([sys.executable, "-m", "pytest", str(TEST), "-p", "no:cacheprovider", "-q", "-x", "-k", k],
                       cwd=str(REPO), env=env, capture_output=True, text=True, timeout=1800)
    failed = [ln.split("::", 1)[-1] for ln in r.stdout.splitlines() if ln.startswith(("FAILED ", "ERROR "))]
    last = [ln for ln in r.stdout.splitlines() if ln.strip()][-1:] or [r.stderr.strip()[-200:]]
    return r.returncode, (failed[0][:150] if failed else last[0])


def main():
    want = set(sys.argv[1:])
    work = Path(tempfile.mkdtemp(prefix="icd0105mut_"))
    rc, last = pytest({}, "test_")
    print(f"{'control (no mutation)':<34s} {'passes' if rc == 0 else 'FAILS - the mutations mean nothing'}: {last}")
    bad = rc != 0
    for name, finding, key, old, new in MUTATIONS:
        if want and name not in want:
            continue
        fname, k = FILES[key]
        if old is None:
            text = (HERE / f"{Path(fname).stem}.pre-review.txt").read_text()
        else:
            real = (GATE / fname).read_text()
            if real.count(old) != 1:
                print(f"{name:<34s} NOT APPLICABLE: the text to replace is in {fname} {real.count(old)} times")
                bad = True
                continue
            text = real.replace(old, new)
        p = work / f"{name}_{fname}"
        p.write_text(text)
        rc, last = pytest({f"ICD0105_MUT_{key}": str(p)}, k)
        caught = rc == 1
        bad |= not caught
        print(f"{name:<34s} {'CAUGHT' if caught else 'MISSED (pytest exit %d)' % rc} "
              f"[finding {finding or 'all: the reviewed file'}]: {last}")
    print("ALL CAUGHT" if not bad else "!!! NOT ALL CAUGHT")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
