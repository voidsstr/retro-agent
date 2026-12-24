"""Run tests/python/test_glide3rec_flat.py against deliberate mutants of the two recorder generators.

Clean-room lane, ICD 0.1.108-defer (lever D), the recorders' GLIDE3REC_FLAT=1 mode. Host only: no Wine,
no fleet box, no VM, no share write. Our code, MIT as the ICD.

The test reads the generators from GLIDE3REC_FLAT_TOOLS=<dir> when it is set. Every mutant is a SCRATCH
copy of voodoo-cleanroom/tools/glide3rec_gen.py and glide3pal_gen.py with one edit, whose anchor must occur
exactly once; the worktree's files are never edited. The whole test file runs first on an unmutated copy
(every test must pass), then once per mutant. A mutant is RED when every test it names fails; the runner
also lists every other test that failed. A run that skips anything proves nothing (SKIPPED), and a named
test that passes with the mutant in place is NOT CAUGHT. The worktree's two generators and the test file
are md5-checked before and after.

Usage: PYTHONDONTWRITEBYTECODE=1 TMPDIR=<scratch> python3 glide3rec_flat_mutants.py <retro-agent worktree>
           <scratch dir> <out file>
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
WORK = Path(sys.argv[2]).resolve()
OUT = Path(sys.argv[3])
TEST = ROOT / "tests" / "python" / "test_glide3rec_flat.py"
GENS = ("glide3rec_gen.py", "glide3pal_gen.py")
TOOLS = ROOT / "voodoo-cleanroom" / "tools"
if WORK == ROOT or ROOT in WORK.parents:
    sys.exit("the scratch dir must not be inside the worktree")

T = "test_glide3rec_flat.py::"
A, B, C, V, P = ("test_unset_or_any_other_value_is_the_old_recorder", "test_the_old_recorder_sees_the_split_and_flat_does_not",
                 "test_flat_sees_a_list_made_after_a_state_call_it_precedes",
                 "test_flat_still_sees_vertices_strips_and_triangles",
                 "test_the_palette_recorder_folds_its_state_at_each_steps_first_draw")
HDR = "if (!flat() || kind != 5 || mode != 6)"
FLAT1 = 'v = e && strcmp(e, "1") == 0;'
MUTANTS = (
    # (name, generator, old, new, the tests it must fail, what it is)
    ("rec_header_kept", "glide3rec_gen.py", HDR, "if (1)", (B + "[rec]",),
     "the state recorder hashes a GR_TRIANGLES list's header under FLAT too"),
    ("rec_all_headers_dropped", "glide3rec_gen.py", HDR, "if (!flat())", (V + "[rec]",),
     "FLAT drops every draw's header: strips and grDrawTriangle too"),
    ("rec_no_vertex_count", "glide3rec_gen.py", "      smix(&nverts, sizeof(nverts));\n", "", (C + "[rec]",),
     "the state fold without the vertex count it starts at"),
    ("rec_state_call_not_dirty", "glide3rec_gen.py", "   int i, j;\n   st_dirty = 1;\n", "   int i, j;\n",
     (C + "[rec]",), "a state call does not mark the state for the next draw's fold"),
    ("rec_any_value", "glide3rec_gen.py", FLAT1, "v = e != 0;", (A + "[rec]",),
     "FLAT on for any value of GLIDE3REC_FLAT, not only exactly 1"),
    ("rec_never_flat", "glide3rec_gen.py", FLAT1, "v = 0;", (A + "[rec]", B + "[rec]"),
     "GLIDE3REC_FLAT=1 ignored"),
    ("rec_unset_folds_at_changes", "glide3rec_gen.py",
     "if (flat()) {         /* GLIDE3REC_FLAT=1: after a state call only", "if (1) {         /* planted",
     (A + "[rec]",), "the unset recorder folds the state only after a state call (no longer the old one)"),
    ("pal_header_kept", "glide3pal_gen.py", HDR, "if (1)", (B + "[pal]",),
     "the palette recorder hashes a GR_TRIANGLES list's header under FLAT too"),
    ("pal_all_headers_dropped", "glide3pal_gen.py", HDR, "if (!flat())", (V + "[pal]",),
     "FLAT drops every draw's header: strips and grDrawTriangle too"),
    ("pal_no_vertex_count", "glide3pal_gen.py",
     "      if (flat())\n         mixh(&th, &nverts, sizeof(nverts));\n", "", (C + "[pal]",),
     "the texture-state fold without the vertex count it starts at"),
    ("pal_source_not_dirty", "glide3pal_gen.py", "   src[tmu][5] = info[3];\n   th_dirty = 1;\n",
     "   src[tmu][5] = info[3];\n", (C + "[pal]",), "a grTexSource does not mark the texture state"),
    ("pal_download_not_dirty", "glide3pal_gen.py", "   tab_rehash();\n   th_dirty = 1;\n", "   tab_rehash();\n",
     (C + "[pal]",), "a palette download does not mark the texture state"),
    ("pal_step_not_dirty", "glide3pal_gen.py", "   nverts = ncalls = ndl = 0;\n   th_dirty = 1;\n",
     "   nverts = ncalls = ndl = 0;\n", (P,), "a new step's first draw folds no texture state"),
    ("pal_any_value", "glide3pal_gen.py", FLAT1, "v = e != 0;", (A + "[pal]",),
     "FLAT on for any value of GLIDE3REC_FLAT, not only exactly 1"),
    ("pal_unset_folds_at_changes", "glide3pal_gen.py", "if (!flat() || th_dirty) {", "if (th_dirty) {",
     (A + "[pal]",), "the unset recorder folds the texture state only where it changed (no longer the old one)"),
)


def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest()


def pytest(tools):
    env = dict(os.environ, GLIDE3REC_FLAT_TOOLS=str(tools), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-rA", str(TEST)], cwd=ROOT,
                       env=env, capture_output=True, text=True, timeout=1200)
    res, why, cur = {}, {}, None
    for ln in r.stdout.splitlines():
        m = re.match(r"_{3,} (test_\S+) _{3,}$", ln)          # a failure's section: its first E line
        if m:
            cur = m.group(1)
        elif cur and ln.startswith("E   ") and cur not in why:
            why[cur] = ln[1:].strip()[:150]
        m = re.match(r"(PASSED|FAILED|SKIPPED|ERROR) \S*?(test_glide3rec_flat\.py::\S+)(?: - (.*))?$", ln)
        if m:
            k = m.group(2)[len(T):]
            res[k] = (m.group(1), (m.group(3) or why.get(k, ""))[:150])
        m = re.match(r"SKIPPED \[\d+\] \S*test_glide3rec_flat\.py:\d+: (.*)$", ln)
        if m:
            res.setdefault("(module)", ("SKIPPED", m.group(1)[:150]))
    summary = next((ln for ln in reversed(r.stdout.splitlines()) if re.search(r"\d+ (passed|failed|error)", ln)), "")
    return r.returncode, res, summary


def copy_tools(d):
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    for g in GENS:
        shutil.copy2(TOOLS / g, d / g)


t0 = time.time()
before = {p: md5(p) for p in [TOOLS / g for g in GENS] + [TEST]}
lines = [f"test file: {TEST} (md5 {before[TEST]})",
         "generators: " + ", ".join(f"{g} {before[TOOLS / g]}" for g in GENS),
         f"scratch: {WORK}", ""]
base = WORK / "base"
copy_tools(base)
rc, res, summary = pytest(base)
ok_base = rc == 0 and res and all(v[0] == "PASSED" for v in res.values())
lines.append(f"unmutated copy: rc {rc}, {summary.strip()}")
lines += [f"   {v[0]:7s} {k}" for k, v in sorted(res.items())]
lines.append("")
red = bad = 0
for name, gen, old, new, must, what in MUTANTS:
    d = WORK / name
    copy_tools(d)
    src = (d / gen).read_text()
    n = src.count(old)
    if n != 1:
        lines.append(f"NOT RUN    {name}: the anchor occurs {n} times in {gen}")
        bad += 1
        continue
    (d / gen).write_text(src.replace(old, new))
    rc, res, summary = pytest(d)
    skipped = [k for k, v in res.items() if v[0] == "SKIPPED"]
    missed = [k for k in must if res.get(k, ("absent",))[0] != "FAILED"]
    failed = sorted(k for k, v in res.items() if v[0] in ("FAILED", "ERROR"))
    if not ok_base or skipped:
        verdict = "SKIPPED"
    elif missed:
        verdict = "NOT CAUGHT"
    else:
        verdict = "RED"
    red += verdict == "RED"
    bad += verdict != "RED"
    lines.append(f"{verdict:10s} {name}  <-  {gen}: {what}")
    lines.append(f"           {summary.strip()}")
    for k in failed:
        lines.append(f"           failed: {k}{'  (named)' if k in must else ''} - {res[k][1]}")
    for k in missed:
        lines.append(f"           NAMED AND NOT FAILED: {k} ({res.get(k, ('absent',))[0]})")
    shutil.rmtree(d)
shutil.rmtree(base)
after = {p: md5(p) for p in before}
lines.append("")
lines.append("the worktree's generators and the test file before and after: "
             + ("identical (md5)" if after == before else f"CHANGED: {[str(p) for p in before if before[p] != after[p]]}"))
lines.append(f"summary: {red} RED, {bad} not proven (skipped, not caught or not run); {time.time() - t0:.0f} s")
OUT.write_text("\n".join(lines) + "\n")
print("\n".join(lines[-3:]))
sys.exit(0 if bad == 0 and ok_base and after == before else 1)
