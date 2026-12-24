"""Mutation check of tests/python/test_nv10s5_trace.py (2026-12-24) against the code it guards:
tools/nv10s5_trace_check.py (S4's checker with the ratio mode's acts and s5acts, s5skip, s5ratio)
and tools/nv10s5_trace_reduce.py (the ratio line kept in a fixture, the cull pairs). Each mutant is
ONE change to a copy of one of the two tools, in a mirror of the tree (the test file and the other
tools as they are - symlinks - so the test loads the mutated copy by its own relative path); the
whole test file runs against it under pytest. A mutant is KILLED when a test fails; the failing tests
are named. T0, the tools as they are, must pass every test. Every test must be killed by at least
one mutant (a parametrised test counts once per case). The failing tests are read from pytest's
JUnit XML (a parametrised case's id holds spaces).
The first run (T0-T38, 32 tests) left T14, T22 and T29 alive; the tests were extended for them
(test_sm_what_does_not_end_the_skip's rm case, a feedback or select run in its own state 6;
test_s5ratio_the_ratio_line_adds_up's case of one culled run too few; the new
test_s5ratio_the_ratio_line_is_the_last_contexts) and T39 and T40 added; this file's output is the
run after that.
Usage: python3 trace_mutants_s5.py <scratch dir>"""
import collections, os, re, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/nv10s5"
TOOLS = f"{WT}/voodoo-cleanroom/tools"
TEST = "test_nv10s5_trace.py"
OUT = sys.argv[1]
CHK, RED = "nv10s5_trace_check.py", "nv10s5_trace_reduce.py"
M = [
 ("T0", "control: the tools as they are", None, None, None),
 ("T1", "act=cull not one of S1's rule's acts (the kinds check rejects it)", CHK,
  "base.S1_ACTS = base.S1_ACTS + ('cull',)", "base.S1_ACTS = base.S1_ACTS"),
 ("T2", "act=cull expected in d3 state 9, not 2", CHK, "CULL_D3 = 2 ", "CULL_D3 = 9 "),
 ("T3", "P4 drawn by S1's rule in the ratio mode (no P4_MODE switch at the draw)", CHK,
  "        if self.mode() == RATIO_MODE:\n            base.P4_MODE = RATIO_MODE\n        try:\n            super().draw_nv1",
  "        if False:\n            base.P4_MODE = RATIO_MODE\n        try:\n            super().draw_nv1"),
 ("T4", "act=cull accepted in a flat trace", CHK,
  "            if self.mode() != RATIO_MODE:\n                self.p.add('s5acts', seq, 'act=cull in a %s trace",
  "            if False:\n                self.p.add('s5acts', seq, 'act=cull in a %s trace"),
 ("T5", "act=cull accepted with combiners off", CHK, "            if d['nv'] != '1':", "            if False:"),
 ("T6", "a culled spec draw that writes colour accepted", CHK,
  "                if d['why'] != 's2' or d['mask'] != '---a':", "                if d['why'] != 's2':"),
 ("T7", "act=cull accepted for any kind", CHK,
  "            self.p.add('s5acts', seq, 'act=cull for kind %s (only spec and color)' % kind)\n",
  ""),
 ("T8", "a color cull judged whatever the skip's state", CHK,
  "                elif ctx.s5 != 'on':\n                    self.p.add('s5skip'",
  "                elif False:\n                    self.p.add('s5skip'"),
 ("T9", "a color cull of any count accepted while armed (no count rule)", CHK,
  "                elif _num(d['count']) is not None and _num(d['count']) <= max(",
  "                elif _num(d['count']) is not None and 0 <= max("),
 ("T10", "a color cull of a count below every armed one judged a whole call, not a part", CHK,
  "                    self.s5['color_culls_part'] += 1\n", ""),
 ("T11", "an alpha writer does not end the skip", CHK,
  "        if drawn and d['mask'][3:4] == 'a' and ctx.s5 != 'off':",
  "        if False and drawn and d['mask'][3:4] == 'a' and ctx.s5 != 'off':"),
 ("T12", "a run not drawn (d3 2, not software) ends the skip", CHK,
  "        drawn = not (d['d3'] == str(CULL_D3) and act != 'sw')", "        drawn = True"),
 ("T13", "a software run (act sw, d3 2) does not end the skip", CHK,
  "        drawn = not (d['d3'] == str(CULL_D3) and act != 'sw')",
  "        drawn = not (d['d3'] == str(CULL_D3))"),
 ("T14", "a removed run (act rm) ends the skip", CHK,
  "        if act == 'rm':\n            return\n        drawn", "        drawn"),
 ("T15", "a colour clear under an alpha mask does not end the skip", CHK,
  "            elif ctx.S['mask'][3:4] == 'a':", "            elif False:"),
 ("T16", "a depth clear ends the skip (any clear)", CHK,
  "        if mask & COLOUR_BIT and ctx.s5 != 'off':", "        if ctx.s5 != 'off':"),
 ("T17", "a window line leaves the skip armed (state known)", CHK,
  "        self.s5 = 'unknown'\n        self.s5counts = set()", "        self.s5counts = set()"),
 ("T18", "a P4 cut into runs arms with its last run's count only", CHK,
  "                if not ctx.s5open:\n                    ctx.s5counts = set()",
  "                if True:\n                    ctx.s5counts = set()"),
 ("T19", "no ratio line accepted in a ratio run", CHK,
  "        if t['mode'] == RATIO_MODE and self.ratio_text is None:",
  "        if False and self.ratio_text is None:"),
 ("T20", "a ratio line accepted after a flat totals line", CHK,
  "        if t['mode'] != RATIO_MODE and self.ratio_text is not None:",
  "        if False and self.ratio_text is not None:"),
 ("T21", "the totals sum without the culled runs (S4's)", CHK,
  "        ncull = q['nvdcull'] if q else 0", "        ncull = 0"),
 ("T22", "the ratio line's run count not checked against its parts", CHK,
  "        if not (q['runs'] == q['cullrun'] + q['skip'] == q['nvdcull'] == q['fxcull']):",
  "        if not (q['runs'] == q['nvdcull'] == q['fxcull']):"),
 ("T23", "the effective lobe's classes not checked against its reasons", CHK,
  "        if sum(q[k] for k in ('e0', 'e1', 'e2', 'e3')) != sum(",
  "        if False and sum(q[k] for k in ('e0', 'e1', 'e2', 'e3')) != sum("),
 ("T24", "a complete trace's culls not compared exactly", CHK,
  "            if self.tail == 'complete' and v != w:", "            if False:"),
 ("T25", "a capped trace may hold more culls than the line", CHK,
  "            elif v > w:\n                real('s5ratio'", "            elif False:\n                real('s5ratio'"),
 ("T26", "the wrong-TMU and not-P_8 counts not checked", CHK,
  "        if q['place'] or q['notp8']:", "        if False:"),
 ("T27", "S1's-rule message left in the flat mode's words in a ratio run", CHK,
  "            if check == 'kinds' and text == FLAT_S1 and base.P4_MODE == RATIO_MODE:",
  "            if False:"),
 ("T28", "S4's sum message not held back (both sums reported)", CHK,
  "            if check == 'totals' and text.startswith(SUM_PREFIX):\n                held.append(text)\n                return",
  "            if check == 'totals' and text.startswith(SUM_PREFIX):\n                held.append(text)"),
 ("T29", "the ratio line taken from the first totals line, not the last", CHK,
  "            if b'nv10 totals:' in raw:\n                last, rat = raw, None",
  "            if b'nv10 totals:' in raw and last is None:\n                last, rat = raw, None"),
 ("T30", "act=cull with no ratio line accepted", CHK,
  "            if self.acts['cull']:\n                real('s5ratio'", "            if False:\n                real('s5ratio'"),
 ("T31", "the S5 report line without its parts count", CHK,
  "'parts of a cut call %d; after a window not judged %d); skips ended by an alpha '",
  "'parts of a cut call; after a window not judged %d); skips ended by an alpha '"),
 ("T32", "the reducer puts the ratio line before the p4 line", RED,
  "    lines.insert(at[0] + 1, RATIO_COMMENT % _ratio['line'])",
  "    lines.insert(at[0], RATIO_COMMENT % _ratio['line'])"),
 ("T33", "the reducer reduces a log without a ratio line", RED,
  "    if _ratio['line'] is None:\n        sys.stderr.write", "    if False:\n        sys.stderr.write"),
 ("T34", "the reducer keeps a fixture without a cull pair", RED,
  "    if n < a.min_cull:", "    if n < 0:"),
 ("T35", "the reducer pairs across a window line", RED,
  "            if ln.startswith('# window'):\n                armed = None\n                continue",
  "            if ln.startswith('# window'):\n                continue"),
 ("T36", "the reducer pairs a color cull of another count", RED,
  "                if armed is not None and t.get('count') == armed:",
  "                if armed is not None:"),
 ("T37", "the s5ratio rule's message about culls above the line worded as S4's", CHK,
  "                real('s5ratio', '-', '%s: the trace %d, above the ratio line\\'s %s %d'",
  "                real('s5ratio', '-', '%s: the trace %d, over the ratio line\\'s %s %d'"),
 ("T38", "a re-arm by another culled P4 not counted", CHK,
  "                    if ctx.s5 == 'on':\n                        self.s5['rearmed'] += 1\n", ""),
 ("T39", "the ratio line's counts not checked against each other at all", CHK,
  "        if not (q['runs'] == q['cullrun'] + q['skip'] == q['nvdcull'] == q['fxcull']):",
  "        if False:"),
 ("T40", "any drawn run ends the skip (alpha in its mask not needed)", CHK,
  "        if drawn and d['mask'][3:4] == 'a' and ctx.s5 != 'off':",
  "        if drawn and ctx.s5 != 'off':"),
]


def mirror(d, fn=None, old=None, new=None):
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(f"{d}/tests/python")
    os.makedirs(f"{d}/voodoo-cleanroom/tools")
    shutil.copy(f"{WT}/tests/python/{TEST}", f"{d}/tests/python/")
    for f in os.listdir(TOOLS):
        src = f"{TOOLS}/{f}"
        if f in (CHK, RED):
            shutil.copy(src, f"{d}/voodoo-cleanroom/tools/{f}")
        else:
            os.symlink(src, f"{d}/voodoo-cleanroom/tools/{f}")
    os.symlink(f"{WT}/voodoo-cleanroom/vcr-kmd", f"{d}/voodoo-cleanroom/vcr-kmd")
    if fn:
        p = f"{d}/voodoo-cleanroom/tools/{fn}"
        t = open(p, newline="").read()
        if t.count(old) != 1:
            return f"SETUP ERROR - pattern found {t.count(old)} times in {fn}"
        open(p, "w", newline="").write(t.replace(old, new, 1))
    return None


def junit(path):
    """(every test's name, the failed ones') from pytest's JUnit XML: a parametrised case's
    id holds spaces, so the FAILED lines of the text summary cannot be split reliably"""
    import xml.etree.ElementTree as ET
    names, failed = [], []
    for tc in ET.parse(path).getroot().iter("testcase"):
        names.append(tc.get("name"))
        if tc.find("failure") is not None or tc.find("error") is not None:
            failed.append(tc.get("name"))
    return names, failed


res, killed = [], 0
killed_by = collections.defaultdict(list)
alltests = None
for mid, desc, fn, old, new in M:
    d = f"{OUT}/{mid}"
    err = mirror(d, fn, old, new)
    if err:
        res.append(f"{mid} {desc}: {err}")
        print(res[-1], flush=True)
        continue
    r = subprocess.run(["timeout", "1800", "python3", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        f"--junitxml={d}/junit.xml", f"{d}/tests/python/{TEST}"],
                       capture_output=True, text=True, cwd=d, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    out = r.stdout + r.stderr
    names, failed = junit(f"{d}/junit.xml") if os.path.exists(f"{d}/junit.xml") else ([], [])
    failed = sorted(set(failed))
    if alltests is None:
        alltests = names
    summ = (re.findall(r"(\d+ (?:passed|failed)[^\n=]*)", out) or ["?"])[-1]
    if mid == "T0":
        res.append(f"{mid} {desc}: {'PASSED as it must' if r.returncode == 0 else 'FAILED - the control is broken'} ({summ.strip()})")
    else:
        killed += bool(failed) or r.returncode != 0
        for f in failed:
            killed_by[f].append(mid)
        res.append(f"{mid} {desc}: {'KILLED' if (failed or r.returncode) else 'SURVIVED'} ({summ.strip()}; "
                   f"{', '.join(f[:70] for f in failed[:6]) or '-'}{' ...' if len(failed) > 6 else ''})")
    print(res[-1], flush=True)
    shutil.rmtree(d, ignore_errors=True)
print(f"TOTAL {len(M) - 1} mutants: {killed} killed, {len(M) - 1 - killed} survived")
print(f"{len(alltests or [])} tests (a parametrised case each):")
for t in alltests or []:
    print(f"  {t}: killed by {', '.join(killed_by.get(t, [])) or 'NONE'}")
bad = [t for t in alltests or [] if not killed_by.get(t)]
print("every test killed by at least one mutant" if not bad else f"NOT KILLED: {bad}")
sys.exit(1 if bad else 0)
