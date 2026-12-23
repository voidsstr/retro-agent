"""Mutation check of S4's tests in tests/python/test_nv10_trace.py (2026-12-23) against the code they
guard: tools/nv10_trace_check.py's S4 additions (the p4 act, its state and mode, the S4 stage, the
"nv10 p4" line, the flat mode's spec-by-S1 rule) and tools/nv10_trace_reduce.py's p4 line. Each
mutant is ONE change to a copy of one of the two tools, in a mirror of the tree (the test file and
the other tools as they are - symlinks - so the test loads the mutated copy by its own relative
path); the whole test file runs against it under pytest. A mutant is KILLED when a test fails; the
failing tests are named. T0, the tools as they are, must pass every test.
Usage: python3 trace_mutants_s4.py <scratch dir>"""
import os, re, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
TOOLS = f"{WT}/voodoo-cleanroom/tools"
OUT = sys.argv[1]
CHK, RED = "nv10_trace_check.py", "nv10_trace_reduce.py"
FIX4 = "fixtures/nv10_live_demo1_s4.trace"     # a fixture: FIRST occurrence replaced
M = [
 ("T0", "control: the tools as they are", None, None, None),
 ("T1", "p4 taken for a falloff program", CHK, "'p2v': 'bump_l', 'p4': 'spec'}", "'p2v': 'bump_l', 'p4': 'falloff'}"),
 ("T2", "p4 drawn in P3/P5's state (9, not 10)", CHK, "             'p4': 10}", "             'p4': 9}"),
 ("T3", "S4's acts without p4", CHK, "              'S4': S1_ACTS + PROGRAM_NAMES + ('p4',)}",
  "              'S4': S1_ACTS + PROGRAM_NAMES}"),
 ("T4", "P4 drawn with the lobe in the ratio mode (P4_MODE)", CHK, "P4_MODE = 'flat'", "P4_MODE = 'ratio'"),
 ("T5", "the flat mode's spec-by-S1 rule not judged", CHK, "            if t['mode'] == P4_MODE:\n                for seq in self.spec_by_s1:",
  "            if False:\n                for seq in self.spec_by_s1:"),
 ("T6", "an S4 totals line without its p4 line accepted", CHK,
  "            if p4 is None:\n                self.p.add('totals', '-', 'an S4 totals line with no",
  "            if False:\n                self.p.add('totals', '-', 'an S4 totals line with no"),
 ("T7", "the programs' sum without P4's draws", CHK,
  "        nprog = (sum(self.programs.values()) if self.programs else 0) + (self.p4line or 0)",
  "        nprog = (sum(self.programs.values()) if self.programs else 0)"),
 ("T8", "the p4 line not compared with the trace's p4 acts", CHK,
  "            pairs.append(('drawn p4', self.acts['p4'], self.p4line, 'the p4 line'))", "            pass"),
 ("T9", "a p4 line before the last totals line kept", CHK, "                prog = p4 = None", "                prog = None"),
 ("T10", "a p4 line after an S2 or S3 totals line accepted", CHK,
  "        elif self.stage in ('S2', 'S3') and p4 is not None:", "        elif False:"),
 ("T11", "the p4 line read as the ratio mode's", CHK,
  "P4LINE = re.compile(r\"nv10 p4: drawn (?P<p4>\\d+) \\(the flat mode's true lobe\\); \")",
  "P4LINE = re.compile(r\"nv10 p4: drawn (?P<p4>\\d+) \\(the ratio mode's true lobe\\); \")"),
 ("T12", "the report without the p4 line", CHK, "'' if r['p4_line'] is None else '; p4 line: drawn %d' % r['p4_line']",
  "''"),
 ("T13", "a spec draw by S1's rule recorded only when it writes every channel", CHK,
  "why == 's2' and d['mask'] == '---a':", "why == 's2' and d['mask'] == 'rgba':"),
 ("T14", "act=p4 accepted in any mode", CHK, "        if act == 'p4' and mode != P4_MODE:", "        if False:"),
 ("T15", "the reducer drops the p4 line", RED, "        if p4_line is not None:            # S4: the line after the programs line",
  "        if False:            # S4: the line after the programs line"),
 ("T16", "the p4 line's value not read (None)", CHK, "                    self.p4line = int(pm.group('p4'))",
  "                    self.p4line = None"),
 ("T17", "the S4 fixture without its p4 line (the reducer's third comment)", FIX4, "\n# run p4 (", "\n# run p4x ("),
 ("T18", "the S4 fixture with a texgen plane as the game set it (not scrubbed)", FIX4, "u0.s=obj:-",
  "u0.s=obj:0.5,0,0,0.25"),
 ("T19", "a stage S5 known to the checker", CHK, "              'S4': S1_ACTS + PROGRAM_NAMES + ('p4',)}",
  "              'S4': S1_ACTS + PROGRAM_NAMES + ('p4',), 'S5': S1_ACTS}"),
]


def mirror(d, fn=None, old=None, new=None):
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(f"{d}/tests/python")
    os.makedirs(f"{d}/voodoo-cleanroom/tools")
    shutil.copy(f"{WT}/tests/python/test_nv10_trace.py", f"{d}/tests/python/")
    for f in os.listdir(TOOLS):
        src = f"{TOOLS}/{f}"
        if f in (CHK, RED):
            shutil.copy(src, f"{d}/voodoo-cleanroom/tools/{f}")
        elif f == "fixtures":
            os.makedirs(f"{d}/voodoo-cleanroom/tools/fixtures")
            for g in os.listdir(src):
                if f"fixtures/{g}" == FIX4:
                    shutil.copy(f"{src}/{g}", f"{d}/voodoo-cleanroom/tools/fixtures/{g}")
                else:
                    os.symlink(f"{src}/{g}", f"{d}/voodoo-cleanroom/tools/fixtures/{g}")
        else:
            os.symlink(src, f"{d}/voodoo-cleanroom/tools/{f}")
    os.symlink(f"{WT}/voodoo-cleanroom/vcr-kmd", f"{d}/voodoo-cleanroom/vcr-kmd")
    if fn:
        p = f"{d}/voodoo-cleanroom/tools/{fn}"
        t = open(p, newline="").read()
        if t.count(old) != 1 and not (fn == FIX4 and t.count(old) > 1):
            return f"SETUP ERROR - pattern found {t.count(old)} times in {fn}"
        open(p, "w", newline="").write(t.replace(old, new, 1))
    return None


res, killed = [], 0
for mid, desc, fn, old, new in M:
    d = f"{OUT}/{mid}"
    err = mirror(d, fn, old, new)
    if err:
        res.append(f"{mid} {desc}: {err}")
        continue
    r = subprocess.run(["timeout", "1800", "python3", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        f"{d}/tests/python/test_nv10_trace.py"],
                       capture_output=True, text=True, cwd=d, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    out = r.stdout + r.stderr
    failed = sorted(set(re.findall(r"^FAILED \S+::(\S+)", out, re.M)))
    summ = (re.findall(r"(\d+ (?:passed|failed)[^\n=]*)", out) or ["?"])[-1]
    if mid == "T0":
        res.append(f"{mid} {desc}: {'PASSED as it must' if r.returncode == 0 else 'FAILED - the control is broken'} ({summ.strip()})")
    else:
        killed += bool(failed) or r.returncode != 0
        res.append(f"{mid} {desc}: {'KILLED' if (failed or r.returncode) else 'SURVIVED'} ({summ.strip()}; "
                   f"{', '.join(failed[:6]) or '-'}{' ...' if len(failed) > 6 else ''})")
    print(res[-1], flush=True)
    shutil.rmtree(d, ignore_errors=True)
print(f"TOTAL {len(M) - 1} mutants: {killed} killed, {len(M) - 1 - killed} survived")
