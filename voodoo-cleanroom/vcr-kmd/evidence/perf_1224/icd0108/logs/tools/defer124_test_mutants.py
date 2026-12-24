"""Run the tests in tests/python/test_defer124_step.py against deliberate mutants of what they guard.

Clean-room lane, ICD 0.1.108-defer (lever D), the two .124 steps in perf_1224/defer124. Host only: no fleet box,
no VM, no share write. Neither step is armed, and nothing here runs one: every helper the tests start runs under
perf_1223/icd0106/checks/guard.py, and run_step.sh only on stub tools (the tests' own design).

Every mutant goes into a SCRATCH tree (argv[2], the DEFER124_TREE the tests run in: a `git archive` of master
with this step folder copied in), never into a checkout. The runner refuses a tree inside the worktree, a tree
whose .git is a worktree link, and a tree that is not its own git top level. Each case runs the named tests as
they are (they must pass), then with one mutant in place (they must fail: RED), then puts the bytes back and
checks their md5 (a file the mutant added is removed and checked absent). A test that skips in either run proves
nothing (SKIPPED); one that passes with the mutant in place is NOT CAUGHT. The whole file runs once before the
first case and once after the last, and the step folder's every file is md5-compared before and after.

A mutant is the state a later change could leave behind: the plan with the contract's numbers changed, a cells
file that drifted, a check that finds nothing, run_step.sh without its READY gate (or an a/READY in the scratch
tree), a recorded dry run that did not end well, an MD5SUMS that no longer covers the folder.

Usage: PYTHONDONTWRITEBYTECODE=1 TMPDIR=<scratch> python3 defer124_test_mutants.py <retro-agent worktree> \
           <scratch tree> <out file>
"""
import hashlib
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
TREE = Path(sys.argv[2]).resolve()
OUT = Path(sys.argv[3])
TEST = "tests/python/test_defer124_step.py"
REL = Path("voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124")
STEPD = TREE / REL


def refuse(why):
    print(f"!!! not run: {why}")
    sys.exit(2)


if TREE == ROOT or ROOT in TREE.parents or TREE in ROOT.parents:
    refuse(f"{TREE} is the worktree, inside it or around it - mutants go into a scratch tree only")
if not (TREE / ".git").is_dir():
    refuse(f"{TREE}/.git is not a directory (a worktree link, or no repository) - not a scratch tree")
top = subprocess.run(["git", "-C", str(TREE), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
if top.returncode != 0 or Path(top.stdout.strip()).resolve() != TREE:
    refuse(f"{TREE} is not its own git top level")
if not (STEPD / "run_step.sh").is_file():
    refuse(f"{STEPD}/run_step.sh is absent")
for s in ("a", "b"):
    if (STEPD / s / "READY").exists():
        refuse(f"{STEPD}/{s}/READY exists before any mutant: the scratch step is armed - look first")

T0 = time.time()
lines = []


def manifest():
    return {p.relative_to(STEPD).as_posix(): hashlib.md5(p.read_bytes()).hexdigest()
            for p in sorted(STEPD.rglob("*")) if p.is_file()}


def run_tests(nodes):
    """pytest on the nodes (tests/pytest.ini adds -q -rfEs) with DEFER124_TREE -> (rc, output, summary line)"""
    env = dict(os.environ, DEFER124_TREE=str(TREE), PYTHONDONTWRITEBYTECODE="1")
    for k in ("V56K_CLEANROOM_ICD", "V56K_CLEANROOM_GLIDE", "V56K_ALLOW_ICD_DOWNGRADE", "DRY_RUN"):
        env.pop(k, None)
    r = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider",
                        *[f"{TEST}::{n}" if n else TEST for n in nodes]], cwd=ROOT, capture_output=True,
                       text=True, env=env, timeout=1200)
    out = r.stdout + r.stderr
    summ = next((ln for ln in reversed(out.splitlines()) if re.search(r"\d+ (passed|failed|skipped|errors?)\b", ln)),
                "(no summary line)")
    return r.returncode, out, summ.strip("= ")


def pytest(nodes):
    rc, out, summ = run_tests(nodes)
    n = {k: int(v) for v, k in re.findall(r"(\d+) (passed|failed|skipped|errors?)\b", summ)}
    if rc == 0:
        return ("skip" if n.get("skipped") else "pass"), summ
    if rc == 1:
        el = [ln[1:].strip() for ln in out.splitlines() if ln.startswith("E ")]
        why = next((x for x in el if x.startswith("assert ")), el[0] if el else summ)
        return "fail", why[:230]
    return "error", f"pytest rc {rc}: {summ[:200]}"


def case(nodes, mutant, path, edits=None, create=None):
    """run nodes as they are, then with the mutant in place (edits: [(old, new)] each found exactly once in
    path; create: the bytes of a NEW file at path), then put it back - md5 checked - whatever happens"""
    f = TREE / path
    base, why0 = pytest(nodes)
    before = f.read_bytes() if f.exists() else None
    md5 = hashlib.md5(before).hexdigest() if before is not None else None
    try:
        if create is not None:
            if before is not None:
                raise SystemExit(f"!!! {path} exists - a create mutant needs a new file")
            f.write_bytes(create)
        else:
            text = before.decode("latin-1")
            for old, new in edits:
                if text.count(old) != 1:
                    raise SystemExit(f"!!! {path}: the mutant's text occurs {text.count(old)} times, not once:"
                                     f" {old[:80]!r}")
                text = text.replace(old, new)
            f.write_bytes(text.encode("latin-1"))
        mut, why = pytest(nodes)
    finally:
        if before is None:
            f.unlink(missing_ok=True)
            assert not f.exists(), f"{path} could not be removed"
        else:
            f.write_bytes(before)
            assert hashlib.md5(f.read_bytes()).hexdigest() == md5, f"{path} could not be put back"
    verdict = ("RED" if (base, mut) == ("pass", "fail") else
               "SKIPPED" if "skip" in (base, mut) else
               "NOT CAUGHT" if mut == "pass" else f"BASE {base.upper()}" if base != "pass" else mut.upper())
    lines.append(f"{verdict:10s} {', '.join(nodes)}  <-  {mutant}")
    lines.append(f"           file:     {path}")
    lines.append(f"           as it is: {base}{(' - ' + why0) if why0 else ''}")
    lines.append(f"           mutant:   {mut} - {why}")
    print(lines[-4])
    return verdict


M = REL / "checks" / "mkcells_def.py"
PE = REL / "checks" / "planenv_def.py"
IP = REL / "checks" / "icdpick_def.py"
MS = REL / "checks" / "mksyn_def.py"
DS = REL / "defsum.py"
RS = REL / "run_step.sh"
PLAN = "test_plan_is_the_contracts_with_the_frames_as_triples"
DRIFT = "test_check_catches_a_cells_file_that_drifted_from_the_plan"
CELLS = "test_every_cell_states_its_arms_switches"
PENV = "test_planenv_on_real_plans_and_on_tampered_ones"
PICK = "test_icdpick_lists_both_steps_and_refuses_the_wrong_dll"
SYN = "test_defsum_on_the_synthetic_sets[{}]"
RINGS = "test_keep_rings_keeps_the_rings_and_step_bs_map_logs"
READY = "test_a_real_run_refuses_without_ready"
DRY = "test_the_recorded_dry_run[{}]"
SUMS = "test_md5sums_cover_every_file_and_hold"

CASES = [
    ([PLAN], "TIMED: the contract's A3 13 timed cells (6 + 6 + the warm-up) as 12", M,
     [('TIMED = {"a3": 13,', 'TIMED = {"a3": 12,')]),
    ([PLAN], "SHOTS: the contract's 1 + 1 frames (6): the three d0r frames and the FX_LOD_BIAS control dropped", M,
     [(' ("a2_rt16_d0r", "rtcw", 16, "d0"),', ""),
      ('               ("a2_q3_16_d0L", "quake3", 16, "d0"), ("a2_q3_16_d0r", "quake3", 16, "d0"),\n', ""),
      ('("a2_q3_32_d940", "quake3", 32, "d940"),\n               ("a2_q3_32_d0r", "quake3", 32, "d0")],',
       '("a2_q3_32_d940", "quake3", 32, "d940")],')]),
    ([PLAN], "A3 not interleaved: six d0 runs, then six d940 runs (a drift in time becomes D's)", M,
     [('("a3", series("rt16", abba("d0", "d940", 6)))', '("a3", series("rt16", ["d0"] * 6 + ["d940"] * 6))')]),
    ([PLAN], "rotate() always in one order: B1's (and A8's) arms no longer at one mean position in time", M,
     [("seq += list(arms) if i % 2 == 0 else list(reversed(arms))", "seq += list(arms)")]),
    ([DRIFT], "mkcells_def.py --check: a cells file in no round of the plan is not reported", M,
     [('            for f in folder.glob("cells_*.json"):\n                if f.name not in planned:',
       '            for f in folder.glob("cells_*.json"):\n                if False:')]),
    ([DRIFT], "mkcells_def.py --check: a cells file's presence checked, not its text", M,
     [("if not f.is_file() or f.read_text() != text:", "if not f.is_file():")]),
    ([CELLS], "a/cells_a3.json: the first d940 cell runs RETROGL_DEFER=0 (both arms the same build)",
     REL / "a" / "cells_a3.json",
     [('"rt16_d940_1",\n  "rtcw:retrogl",\n  "1024x768",\n  16,\n  [\n   "--cvar",\n'
       '   "r_textureMode=GL_LINEAR_MIPMAP_NEAREST",\n   "--cvar",\n   "r_ext_compressed_textures=1",\n'
       '   "--cvar",\n   "nextdemo=quit",\n   "--env",\n   "RETROGL_DEFER=940"',
       '"rt16_d940_1",\n  "rtcw:retrogl",\n  "1024x768",\n  16,\n  [\n   "--cvar",\n'
       '   "r_textureMode=GL_LINEAR_MIPMAP_NEAREST",\n   "--cvar",\n   "r_ext_compressed_textures=1",\n'
       '   "--cvar",\n   "nextdemo=quit",\n   "--env",\n   "RETROGL_DEFER=0"')]),
    ([CELLS], "b_env: FX_GLIDE_SHADOWFIFO_CAP from arm[2:] (k16384 -> 6384, k0 -> '')", M,
     [('"FX_GLIDE_SHADOWFIFO_CAP": arm[1:]}', '"FX_GLIDE_SHADOWFIFO_CAP": arm[2:]}')]),
    ([CELLS], "ENV: A0's c0 arm without FX_PROFILE=1 (no counters in the counter round)", M,
     [('"c0": {**OFF, "FX_PROFILE": "1"}', '"c0": dict(OFF)')]),
    ([PENV], "planenv_def.py judge(): finds no difference, ever", PE,
     [('    """-> [difference, ...]: empty when the planned switches are the arm\'s"""\n',
       '    """-> [difference, ...]: empty when the planned switches are the arm\'s"""\n    return []\n')]),
    ([PENV], "planenv_def.py VARIED without FX_LOD_BIAS (an extra LOD bias on a cell's line goes unsaid)", PE,
     [("|FX_LOD_BIAS)$", ")$")]),
    ([PENV], "planenv_def.py planned(): reads only the first --env of the bench line", PE,
     [('if t == "--env" and i + 1 < len(toks):', 'if t == "--env" and i + 1 < len(toks) and not out:')]),
    ([PICK], "icdpick_def.py: the staged DLL's md5 is not compared with the arm's", IP,
     [("    if not md5.startswith(ARMS[dll][1]):", "    if False:")]),
    ([SYN.format("A-answers")], "defsum.py D_RULE 1.5 -> 0.5 (RtCW +0.59 % would pass the D rule)", DS,
     [("D_RULE = 1.5 ", "D_RULE = 0.5 ")]),
    ([SYN.format("A-good")], "defsum.py D_RULE 1.5 -> 2.5 (RtCW +2.08 % would fail it)", DS,
     [("D_RULE = 1.5 ", "D_RULE = 2.5 ")]),
    ([SYN.format("A-faults")], "defsum.py switch_check(): reports nothing (a switch that never reached the ICD)", DS,
     [('    if dll == "L":\n        want = None', '    return sum(int(m.group(2)) for m in tot), len(tot), len(sw)\n'
                                                 '    if dll == "L":\n        want = None')]),
    ([SYN.format("A-faults")], "mksyn_def.py EXPECTED_FAULT_LINES_A 16 -> 15 (the dry run's count no longer pinned)",
     MS, [("EXPECTED_FAULT_LINES_A = 16", "EXPECTED_FAULT_LINES_A = 15")]),
    ([SYN.format("B-answers")], "mksyn_def.py EXPECTED_ANSWER_NOTES_B 2 -> 3", MS,
     [("EXPECTED_ANSWER_NOTES_B = 2", "EXPECTED_ANSWER_NOTES_B = 3")]),
    ([RINGS], "run_step.sh keep_rings: the rings only (step B's Glide map logs left plain, uncommitted)", RS,
     [(" $G/glidelog/maplog_*.txt $G/glidelog/maplog.txt.last; do", "; do")]),
    ([RINGS], "run_step.sh keep_rings: xz without -k (the plain ring the summary reads is deleted)", RS,
     [('{ xz -k -- "$r" && xz -t -- "$r.xz"; }', '{ xz -- "$r" && xz -t -- "$r.xz"; }')]),
    ([READY], "run_step.sh: the READY gate removed", RS,
     [('if [ "$DRY" != 1 ] && [ ! -f $G/READY ]; then', "if false; then")]),
    ([READY], "run_step.sh: DRY_RUN unset reads as a dry run (so the gate never closes)", RS,
     [("DRY=${DRY_RUN:-0}", "DRY=${DRY_RUN:-1}")]),
    ([READY], ".gitignore without READY (an arming file could be committed)", REL / ".gitignore",
     [("\nREADY\n", "\n")]),
    ([READY], "a/READY present (in the scratch tree only, removed at once)", REL / "a" / "READY", None, b""),
    ([DRY.format("A")], "dryrun_a.txt: the run did not end DRY RUN OK", REL / "dryrun_a.txt",
     [("\nDRY RUN OK\n", "\nDRY RUN FAILED\n")]),
    ([DRY.format("A")], "dryrun_a.txt: a dry run of the contract's 1 + 1 frames (6)", REL / "dryrun_a.txt",
     [("plan: 109 step(s) - 99 piece(s), 10 frame(s)", "plan: 105 step(s) - 99 piece(s), 6 frame(s)")]),
    ([DRY.format("B")], "dryrun_b.txt: one piece's planenv check failed", REL / "dryrun_b.txt",
     [("DRY planenv b1/q3_16_m0_1: ok", "!!! DRY planenv b1/q3_16_m0_1: FAILED")]),
    ([SUMS], "MD5SUMS: run_step.sh's md5 one digit off", REL / "MD5SUMS", None),
    ([SUMS], "MD5SUMS: checks/planenv_def.py's line dropped", REL / "MD5SUMS", None),
    ([SUMS], "a new file in the step folder that MD5SUMS does not list", REL / "notes.txt", None, b"a note\n"),
]


def md5sums_edits(which):
    text = (TREE / REL / "MD5SUMS").read_text()
    ln = next(x for x in text.splitlines() if x.endswith("  run_step.sh" if which == 0 else "  checks/planenv_def.py"))
    if which == 0:
        return [(ln, ("0" if ln[0] != "0" else "1") + ln[1:])]
    return [(ln + "\n", "")]


before = manifest()
rc0, _, first = run_tests([""])
lines.append(f"before the first case, the whole file as it is (DEFER124_TREE={TREE}): rc {rc0}, {first}")
if rc0 != 0 or "skipped" in first:
    OUT.write_text("\n".join(lines) + "\n")
    refuse("the tests do not all pass (none skipped) as they are")
n_sums = 0
for c in CASES:
    nodes, what, path = c[0], c[1], c[2]
    edits = c[3] if len(c) > 3 else None
    create = c[4] if len(c) > 4 else None
    if path.name == "MD5SUMS":
        edits = md5sums_edits(n_sums)
        n_sums += 1
    case(nodes, what, path, edits, create)
rc1, _, last = run_tests([""])
after = manifest()
lines.append(f"after the last case, the whole file as it is: rc {rc1}, {last}")
lines.append(f"the step folder's {len(before)} files before and after: "
             + ("identical (md5)" if before == after else f"DIFFER: {sorted(set(before.items()) ^ set(after.items()))}"))
red = sum(ln.startswith("RED ") for ln in lines)
other = sum(1 for ln in lines if ln[:10].strip() in ("SKIPPED", "NOT CAUGHT") or ln.startswith("BASE ")
            or ln.startswith("ERROR "))
lines.append(f"summary: {red} RED, {len(CASES) - red} not proven ({other} skipped, not caught or base not passing);"
             f" {time.time() - T0:.0f} s")
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("\n".join(lines) + "\n")
print(lines[-1])
sys.exit(0 if red == len(CASES) and before == after and rc1 == 0 else 1)
