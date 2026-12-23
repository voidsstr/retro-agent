"""The mutation check of the integration's three tests at the end of
tests/python/test_icd_nv10_source.py (2026-12-23):

  - test_integ_the_evidence_folder_lists_the_integrations_files (MD5SUMS),
  - test_integ_the_final_dlls_live_run_passes_s0es_check_with_s3s_acts (run 71's verdicts),
  - test_integ_the_whole_run_counts_vary_with_the_run_not_the_dll (run 72).

Each mutant is an edited COPY of the evidence the tests read, in a scratch folder; the worktree is
never written. The tests' module globals EVID2 (the folder) and INTEG (its logs/integ/) are pointed
at the copy for one run, and every test runs against every mutant. A mutant is killed when a test
fails; a skip is not a kill and is printed. A control folder (the real files, unchanged) must pass
all three tests first.

  - I1-I7: MD5SUMS and the files it lists;
  - J1-J14: run 71's two checker verdicts (run71_check.json, check_run71_asis.json) and its run
    record (run71_run.txt);
  - K1-K4: run 72's verdict and its retrogl.log.

Usage: python3 source_integ_mutants.py <scratch dir>"""
import hashlib, importlib.util, json, os, re, shutil, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
sys.path.insert(0, f"{WT}/tests/python")
spec = importlib.util.spec_from_file_location("nvsrc", f"{WT}/tests/python/test_icd_nv10_source.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
OUT = t.Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
REAL = t.EVID2
TESTS = [getattr(t, n) for n in sorted(dir(t)) if n.startswith("test_integ_")]
assert len(TESTS) == 3, [f.__name__ for f in TESTS]
src = open(f"{WT}/tests/python/test_icd_nv10_source.py", "rb").read()
print(f"# against tests/python/test_icd_nv10_source.py md5 {hashlib.md5(src).hexdigest()}")
# the names the MD5SUMS test needs, beside every logs/integ file there is
NEED = (tuple("logs/integ/" + f for f in t.INTEG_FILES) +
        (t.DLL5.name, t.DLL4.name, t.DLL3.name, t.DLL2.name, "logs/s3fix/wine/results.txt",
         "logs/s3/wine/results.txt", "README.md"))
INTEG_REAL = sorted(str(p.relative_to(REAL)) for p in (REAL / "logs/integ").rglob("*")
                    if p.is_file())
DLL_MD5 = {t.DLL2.name: t.DLL2_MD5, t.DLL3.name: t.DLL3_MD5, t.DLL4.name: t.DLL4_MD5,
           t.DLL5.name: t.DLL5_MD5}


def run(tests=TESTS):
    fails, skips = [], []
    for f in tests:
        try:
            f()
        except t.pytest.skip.Exception as e:
            skips.append(f"{f.__name__} ({e})")
        except Exception:
            fails.append(f.__name__)
    return fails, skips


def folder(name, drop=(), extra=(), wrong=None, change=None, edit=None):
    """A copy of the evidence the tests read: logs/integ/ whole, and an MD5SUMS listing NEED and
    every logs/integ file (less drop, plus extra; wrong: a name whose md5 is written wrong);
    change: a file appended to after MD5SUMS; edit(d): edits made BEFORE MD5SUMS is written."""
    d = OUT / name
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(REAL / "logs/integ", d / "logs/integ")
    if edit:
        edit(d)
    sums = []
    for nm in sorted(set(NEED) | set(INTEG_REAL) | set(extra)):
        if nm in drop:
            continue
        p = d / nm
        md5 = DLL_MD5.get(nm) or (hashlib.md5(p.read_bytes()).hexdigest() if p.exists()
                                  else hashlib.md5(nm.encode()).hexdigest())
        if nm == wrong:
            md5 = hashlib.md5(md5.encode()).hexdigest()
        sums.append(f"{md5}  {nm}")
    (d / "MD5SUMS").write_text("\n".join(sums) + "\n")
    if change:
        with open(d / change, "a") as f:
            f.write("changed after MD5SUMS\n")
    return d


def with_evid(d):
    old = t.EVID2, t.INTEG
    t.EVID2, t.INTEG = d, d / "logs/integ"
    try:
        return run()
    finally:
        t.EVID2, t.INTEG = old


log, killed, n = [], 0, 0


def record(name, d):
    global n, killed
    fails, sk = with_evid(d)
    n += 1
    killed += bool(fails)
    log.append(f"{name}: {'KILLED' if fails else 'SURVIVED'} ({', '.join(fails) or '-'})"
               + (f" [skipped: {'; '.join(sk)}]" if sk else ""))


def jedit(fname, fn):
    """edit(d) for a JSON file in logs/integ"""
    def e(d):
        p = d / "logs/integ" / fname
        j = json.loads(p.read_text())
        fn(j)
        p.write_text(json.dumps(j, indent=1, sort_keys=True))
    return e


def tedit(fname, old, new, count=1):
    """edit(d) for a text file in logs/integ: old must occur `count` times (0 = at least once)"""
    def e(d):
        p = d / "logs/integ" / fname
        s = p.read_text()
        assert (s.count(old) == count) if count else (old in s), (fname, old, s.count(old))
        p.write_text(s.replace(old, new))
    return e


base = with_evid(REAL)
print(f"unmutated (the real folder): failing {base[0]}, skipped {base[1]}")
assert base == ([], []), "the unmutated tests must pass on the real folder, none skipped"
ctl = with_evid(folder("ctl"))
print(f"control (a copy, MD5SUMS rewritten): failing {ctl[0]}, skipped {ctl[1]}")
assert ctl == ([], []), "the control folder must pass"

# ---- I: MD5SUMS ----
record("I1 MD5SUMS without run 71's verdict (run71_check.json)",
       folder("i1", drop=("logs/integ/run71_check.json",)))
record("I2 MD5SUMS without the key scan", folder("i2", drop=("logs/integ/keyscan.txt",)))
record("I3 run 71's verdict changed after MD5SUMS was written",
       folder("i3", change="logs/integ/run71_check.txt"))
record("I4 a fifth DLL listed (a rebuild the integration did not record)",
       folder("i4", extra=("opengl32_retail_v0.1.107-nv10_00000000.dll",)))
record("I5 the final DLL's md5 written wrong", folder("i5", wrong=t.DLL5.name))
record("I6 MD5SUMS without the S3 review's Wine verdict",
       folder("i6", drop=("logs/s3fix/wine/results.txt",)))
record("I7 a file below logs/integ/ changed after MD5SUMS (the mutation log)",
       folder("i7", change="logs/integ/mutation/trace_check_mutants.txt"))

# ---- J: run 71 ----
NEW, OLD = "run71_check.json", "check_run71_asis.json"


def j(name, fname, fn):
    record(name, folder(name.split()[0].lower(), edit=jedit(fname, fn)))


j("J1 the verdict a fail on kinds (as S0e's checker gave)", NEW,
  lambda x: x.update({"pass": False, "failed": ["kinds"]}))
j("J2 the totals line's stage S2", NEW, lambda x: x.update({"stage": "S2"}))
j("J3 the programs line's p2 one short", NEW, lambda x: x["programs_line"].update({"p2": 804985}))
j("J4 a P1 draw on spec (S3's program on another kind)", NEW,
  lambda x: x["act_by_kind"].update({"falloff p1": 65228, "spec p1": 1}))
j("J5 a P2 draw whose primary colour is not the depth fill's black", NEW,
  lambda x: x.update({"p2_primary_colour": {"0,0,0,1": 65228, "1,1,1,1": 1}}))
j("J6 the totals line one draw more (the four sums broken)", NEW,
  lambda x: x["totals"].update({"draws": 4330747}))
j("J7 a P4 draw dropped (S1's drop on spec)", NEW,
  lambda x: x["totals"].update({"act_drop": 1, "act_zero": 799738}))
j("J8 one check fewer", NEW, lambda x: x["checks"].pop("foglight"))
j("J9 the run made with a 4000 MB cap (another run)", NEW,
  lambda x: x["header"].update({"cap_mb": 4000}))
j("J10 S0e's checker passed (the old value lost)", OLD,
  lambda x: x.update({"pass": True, "failed": []}))
j("J11 S0e's checker failed kinds once less", OLD,
  lambda x: x["checks"]["kinds"].update({"failures": 257664}))
j("J12 S0e's verdict made by the new checker (it names a stage)", OLD,
  lambda x: x.update({"stage": "S3"}))
record("J13 the run made on S3's DLL (aed1d79c), not the final one",
       folder("j13", edit=tedit("run71_run.txt", t.DLL5_MD5, t.DLL4_MD5, count=0)))
record("J14 the run never exited (doom3 hung in its quit)",
       folder("j14", edit=tedit("run71_run.txt", "doom3: exited rc=0", "doom3: killed after the "
                                "timeout", count=0)))

# ---- K: run 72 ----
record("K1 run 72's verdict a fail",
       folder("k1", edit=tedit("run72_check.txt", "RESULT: PASS", "RESULT: FAIL")))
r72 = (REAL / "logs/integ/run72_retrogl.log").read_text()
last = re.findall(r"nv10 totals: .*? - (\d+) draw\(s\) under combiners", r72)[-1]
assert last == "4331768", last
record("K2 run 72's totals line run 71's count (the counts a constant of the DLL)",
       folder("k2", edit=tedit("run72_retrogl.log", " - 4331768 draw(s) under combiners",
                               " - 4330746 draw(s) under combiners", count=0)))
record("K3 run 72's totals line S0e's run 3's count",
       folder("k3", edit=tedit("run72_retrogl.log", " - 4331768 draw(s) under combiners",
                               " - 4332147 draw(s) under combiners", count=0)))
record("K4 run 72's verdict reads run 71's programs line",
       folder("k4", edit=tedit("run72_check.txt", "programs line: drawn p1 912592,",
                               "programs line: drawn p1 912387,")))

log.append(f"TOTAL {n} mutants, {killed} killed")
by = {f.__name__: [] for f in TESTS}
for ln in log:
    m = re.match(r"([IJK]\d+) .*: KILLED \((.*?)\)(?: \[|$)", ln)
    if m:
        for f in m.group(2).split(", "):
            if f in by:
                by[f].append(m.group(1))
log.append(f"per test ({len(by)}): the mutants each one fails under")
for f, ms in by.items():
    log.append(f"  {f}: {len(ms)} ({', '.join(ms) or 'NONE'})")
log.append(f"tests no mutant fails: {sum(1 for ms in by.values() if not ms)}")
print("\n".join(log))
