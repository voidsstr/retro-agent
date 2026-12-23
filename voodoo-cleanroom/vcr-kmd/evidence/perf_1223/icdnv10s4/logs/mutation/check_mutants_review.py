"""Mutation check of the S4 review's changes to tools/nv10s4_check.py (2026-12-23). Two (checker, run)
pairs: OLD = S4's checker as the implementer left it (md5 9df6774cc49b6ee6a6b9ca3dd0eb3256; on S4's
final run, NV10S4_RUN=3, it writes logs/wine/s4_results.txt byte for byte) on that run's s4 folder;
NEW = the review's checker (voodoo-cleanroom/tools/nv10s4_check.py as it stands) on the review's
final run (NV10S4_RUN=9201, logs/wine_review). Each mutant is a copy of a checker with one
expectation changed, or a copy of a run's output with one recorded fact changed, run on its own
copy of the run's s4 folder; it is KILLED when the checker FAILs with a FAIL line naming what was
changed. KR1 and KR3 run on both pairs: the model's rounding made a truncation, and S4's surviving
K33 (the bound 1.0 + 2), must SURVIVE S4's checker (the R8 finding) and be KILLED by the review's.
KR0, each pair as it is, must PASS.
Usage: python3 check_mutants_review.py <S4's checker> <S4's run s4 folder> <the review's run s4 folder> <scratch>"""
import concurrent.futures as cf
import hashlib, os, re, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
NEWCHK = f"{WT}/voodoo-cleanroom/tools/nv10s4_check.py"
OLDCHK, OLDRUN, NEWRUN, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
TGL = "t_gl = int(math.floor(tmu_read(tab, N0, sw, tw, qw, 0.5) + 0.5))"
# (id, what, pairs, kind, file, old, new, the FAIL line must contain)
M = [
 ("KR0", "control: the checker and the run as they are", ("old", "new"), None, None, None, None, None),
 ("KR1", "the model's GL side rounds down (truncation, not rounding to nearest)", ("old", "new"),
  "check", None, TGL, "t_gl = int(math.floor(tmu_read(tab, N0, sw, tw, qw, 0.5)))",
  "over the model's own error"),
 ("KR2", "the lit samples' bound 0.60 + 0.5 (the run's worst lit sample is 1.106)", ("new",),
  "check", None, "LIT = 0.68 ", "LIT = 0.60 ", "over the model's own error"),
 ("KR3", "the end-to-end bound 1.0 (S4's K33, which survived S4's checker)", ("old", "new"),
  "check", None, "BOUND = 3.02 ", "BOUND = 1.0 ", "over the"),
 ("KR4", "every sample counted as lit (LIT_F -1)", ("new",), "check", None,
  "LIT_F = 0.1\n", "LIT_F = -1.0\n", "over the model's own error"),
 ("KR5", "s4_pre_sw's GL_FEEDBACK returned nothing (the probe's FEEDBACK line 0)", ("new",),
  "data", "s4v.out", None, None, "s4_pre_sw: GL_FEEDBACK returned 0"),
 ("KR6", "p2flat_v expected drawn in the draw mode", ("new",), "check", None,
  'NDRAWS_D = {"p2flat_v": 0}', 'NDRAWS_D = {"p2flat_v": 1}', "p2flat_v"),
 ("KR7", "the render starts with no TMU0 scale expected as S4's DLL counts them (s4v 2, s4d 1)",
  ("new",), "check", None, 'NOSCALE = {"s4v": 3, "s4d": 2}', 'NOSCALE = {"s4v": 2, "s4d": 1}',
  "the ICD's counts"),
 ("KR8", "one download of the lobe expected (no re-download after the eviction)", ("new",),
  "check", None, "    if len(dl) != 2 or dl[0][0] > rec", "    if len(dl) != 1 or dl[0][0] > rec",
  "the lobe's downloads"),
 ("KR9", "the RGB-writing P4 (p4rgb) expected drawn", ("new",), "check", None,
  '"s4_pre_sw": 0, "p4rgb": 0,', '"s4_pre_sw": 0, "p4rgb": 1,', "p4rgb"),
]


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def edit(mid, t):
    if mid == "KR5":
        m = re.search(r"^FEEDBACK s4_pre_sw (\d+)(?=\r?$)", t, re.M)     # the .out files are CRLF
        assert m and int(m.group(1)) > 0, "no FEEDBACK line"
        return m.group(0), "FEEDBACK s4_pre_sw 0"
    raise KeyError(mid)


def run(job):
    (mid, what, pairs, kind, f, old, new, want), pair = job
    chk0, run0 = (OLDCHK, OLDRUN) if pair == "old" else (NEWCHK, NEWRUN)
    d = os.path.join(OUT, f"{mid}_{pair}")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    chk, out = chk0, os.path.join(d, "s4")
    shutil.copytree(run0, out, symlinks=True)
    if kind == "check":
        t = open(chk0).read()
        n = t.count(old)
        if n != 1:
            return f"{mid} [{pair}] {what}: SETUP ERROR - pattern found {n} times in the checker"
        chk = os.path.join(d, "nv10s4_check.py")
        open(chk, "w").write(t.replace(old, new))
    elif kind == "data":
        p = os.path.join(out, f)
        t = open(p, encoding="latin-1", newline="").read()
        o, nw = edit(mid, t)
        open(p, "w", encoding="latin-1", newline="").write(t.replace(o, nw, 1))
    r = subprocess.run([sys.executable, "-I", chk, out], capture_output=True, text=True, timeout=3600)
    fails = [ln.strip() for ln in r.stdout.splitlines() if re.match(r"\s*FAIL\b", ln)]
    passed = r.returncode == 0 and r.stdout.rstrip().endswith("RESULT: PASS")
    crashed = "Traceback (most recent call last)" in r.stderr
    shutil.rmtree(d, ignore_errors=True)
    if mid == "KR0":
        return (f"{mid} [{pair}] {what}: {'PASSED as it must' if passed else 'FAILED - the control is broken'}"
                f" (rc {r.returncode})")
    hit = [x for x in fails if want in x]
    v = ("CRASHED (a traceback, no verdict)" if crashed else "KILLED" if not passed and hit else
         "KILLED, but no FAIL line names it" if not passed else "SURVIVED")
    return (f"{mid} [{pair}] {what}: {v} (rc {r.returncode}; {len(fails)} FAIL line(s); the one that "
            f"names it: {hit[0][:260] if hit else '-'})")


print(f"OLD checker {OLDCHK} md5 {md5(OLDCHK)}; NEW checker {NEWCHK} md5 {md5(NEWCHK)}")
jobs = [(m, p) for m in M for p in m[2]]
with cf.ThreadPoolExecutor(max_workers=8) as ex:
    res = list(ex.map(run, jobs))
print("\n".join(res))
new = [r for r in res if " [new] " in r and not r.startswith("KR0")]
old = [r for r in res if " [old] " in r and not r.startswith("KR0")]
print(f"TOTAL NEW: {len(new)} mutants, {sum(': KILLED (' in r for r in new)} killed by a FAIL line naming "
      f"them; OLD (S4's checker): {len(old)} mutants, {sum(': SURVIVED' in r for r in old)} survived; "
      f"controls: {', '.join('passed' if 'PASSED as it must' in r else 'NOT passed' for r in res if r.startswith('KR0'))}")
