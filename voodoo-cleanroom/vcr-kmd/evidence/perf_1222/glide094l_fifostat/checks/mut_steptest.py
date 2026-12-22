"""Mutation check of tests/python/test_fifostep.py (clean-room lane, perf_1222/glide094l_fifostat):
plant a fault in fifostep.py, a cells file or run_fifostat.sh, run the tests that pin it against the
mutant, expect a failure. fifostep.py and cells mutants run from a copy of this folder under a
scratch root that links the real scripts/benchmarks (FIFOSTEP_DIR); a run_fifostat.sh mutant runs
from checks/_mut_run_fifostat.sh (FIFOSTEP_SCRIPT: the script finds the repo from its own folder),
removed after each run. Host only: every run is a DRY run or the flow test's stub.

    python3 checks/mut_steptest.py     (output: checks/mut_steptest.txt)
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent          # glide094l_fifostat
ROOT = HERE.parents[4]
REL = HERE.relative_to(ROOT)
TEST = ROOT / "tests/python/test_fifostep.py"
STEP_SRC = (HERE / "fifostep.py").read_text()
SCRIPT_SRC = (HERE / "run_fifostat.sh").read_text()


def env_pairs(extra):
    return [extra[i + 1] for i, x in enumerate(extra) if x == "--env"]


def cells_mut(name, fn):
    data = json.loads((HERE / name).read_text())
    fn(data)
    return name, "[\n" + ",\n".join(" " + json.dumps(c) for c in data) + "\n]\n"


def drop_frames(d):
    d[1][4] = [x for i, x in enumerate(d[1][4]) if not x.startswith("FX_GLIDE_FIFOSTAT_FRAMES")
               and not (x == "--env" and d[1][4][i + 1].startswith("FX_GLIDE_FIFOSTAT_FRAMES"))]


def trace_untraced(d):
    d[2][4] = d[2][4] + ["--env", r"FX_GLIDE_FIFOSTAT=C:\RETRO_AGENT\cr\fifostat_tse_t.bin",
                         "--env", "FX_GLIDE_FIFOSTAT_FRAMES=2000,100"]


def ut_no_g2on3(d):
    d[2][4] = [x for i, x in enumerate(d[2][4]) if not x.startswith("FX_G2ON3_GLIDE3")
               and not (x == "--env" and d[2][4][i + 1].startswith("FX_G2ON3_GLIDE3"))]


def q3_traced_differs(d):
    d[1][4] = d[1][4] + ["--cvar", "r_picmip=1"]


STEP_MUTS = [   # (name, old, new, -k)
    ("fifostep: unstage deletes any glide3x.dll", "        if h is None or not h.startswith(want.lower()):",
     "        if h is None:", "selftest"),
    ("fifostep: a trace anywhere accepted", "TRACE_RE = re.compile(r\"C:\\\\RETRO_AGENT\\\\cr\\\\fifostat_",
     "TRACE_RE = re.compile(r\"[^\\0]*?fifostat_", "refused"),
    ("fifostep: UE1 without g2on3 at the staged Glide accepted",
     "            if lower(self.env.get(\"FX_G2ON3_GLIDE3\", \"\")) != lower(self.staged) or self.g2log is None:",
     "            if False:", "ue1"),
    # the review (094l): the selftest's cases for the close command and the exact build must stay
    ("fifostep: a selftest case dropped (the floor of 56)",
     "        expect(\"close: an image name with a space is quoted (unquoted, taskkill closes nothing)\",\n"
     "               close_command(\"Descent 3.exe\"), 'EXEC cmd /c taskkill /im \"Descent 3.exe\" 2>nul')\n",
     "", "selftest"),
]
CELL_MUTS = [   # (name, (file, text), -k)
    ("cells: rt_fs has no window", cells_mut("cells_rt.json", drop_frames), "each_title or reads_the_cells"),
    ("cells: tse_t traced too", cells_mut("cells_tse.json", trace_untraced), "each_title"),
    ("cells: ut_t lets g2on3 pick its Glide", cells_mut("cells_ut.json", ut_no_g2on3), "each_title or reads_the_cells"),
    ("cells: q3_fs runs another picmip than q3_t", cells_mut("cells_q3.json", q3_traced_differs), "each_title"),
]
SCRIPT_MUTS = [  # (name, old, new, -k)
    ("script: DOOM 3 dropped", "TITLES=\"rt tse q3 ut d3\"", "TITLES=\"rt tse q3 ut\"", "dry_run"),
    ("script: arms itself", "echo \"start $(date +%H:%M:%S)", ": READY\necho \"start $(date +%H:%M:%S)", "never_arms"),
    ("script: the dry run writes into the evidence folder", "  OUT=$DRYDIR\n", "  OUT=$S\n", "dry_run"),
    ("script: every round reboots", "  NEXT=--no-reboot\n", "  NEXT=\"\"\n", "dry_run or control_flow"),
    ("script: 0104 stages 0.1.100", "  0104) ICD=$D104; ICDW=c8a1f86d;", "  0104) ICD=$D100; ICDW=aa5b20e2;", "dry_run"),
    # the review's major finding (094l): the round in the foreground again, and the games not closed
    ("script: the round in the foreground (not a stoppable step)",
     "  run_step V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$GF python3 scripts/benchmarks/v56k_aa_round.py \\\n",
     "  V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$GF python3 scripts/benchmarks/v56k_aa_round.py \\\n",
     "control_flow"),
    ("script: the games not closed before the fetch",
     "  run_step python3 $S/fifostep.py close $CELLS\n  rc=$?\n",
     "  rc=0\n", "control_flow"),
]


def pytest_k(k, env):
    r = subprocess.run([sys.executable, "-m", "pytest", str(TEST), "-p", "no:cacheprovider", "-o", "addopts=",
                        "-q", "-x", "-k", k], capture_output=True, text=True, timeout=900, cwd=str(ROOT),
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **env))
    failed = [l for l in r.stdout.splitlines() if l.startswith("FAILED")]
    ran = "passed" in r.stdout or "failed" in r.stdout
    return r.returncode, failed, ran, r.stdout


def fake_dir(changes):
    d = Path(tempfile.mkdtemp(prefix="fifostep_tmut_"))
    e = d / REL
    e.mkdir(parents=True)
    (d / "scripts").mkdir()
    os.symlink(ROOT / "scripts/benchmarks", d / "scripts/benchmarks")
    for f in list(HERE.glob("cells_*.json")) + [HERE / "fifosim.py", HERE / "fifostep.py"]:
        shutil.copy(f, e / f.name)
    for name, text in changes.items():
        (e / name).write_text(text)
    return d, e


ok = True
report = []


def verdict(name, rc, failed, ran, out):
    global ok
    if rc != 0 and failed:
        report.append(f"KILLED {name}: {failed[0].split('::')[-1][:100]}")
    elif rc != 0 and ran:
        report.append(f"KILLED? {name}: rc {rc} {out.strip().splitlines()[-1:]}")
    elif rc != 0:
        report.append(f"SETUP {name}: no test ran (rc {rc}) {out.strip().splitlines()[-1:]}")
        ok = False
    else:
        report.append(f"SURVIVED {name}")
        ok = False
    print(report[-1], flush=True)


for name, old, new, k in STEP_MUTS:
    if STEP_SRC.count(old) != 1:
        print(f"SETUP {name}: pattern found {STEP_SRC.count(old)} times"); ok = False; continue
    d, e = fake_dir({"fifostep.py": STEP_SRC.replace(old, new)})
    try:
        verdict(name, *pytest_k(k, {"FIFOSTEP_DIR": str(e)}))
    finally:
        shutil.rmtree(d, ignore_errors=True)
for name, (fname, text), k in CELL_MUTS:
    d, e = fake_dir({fname: text})
    try:
        verdict(name, *pytest_k(k, {"FIFOSTEP_DIR": str(e)}))
    finally:
        shutil.rmtree(d, ignore_errors=True)
mut = HERE / "checks/_mut_run_fifostat.sh"
for name, old, new, k in SCRIPT_MUTS:
    if SCRIPT_SRC.count(old) != 1:
        print(f"SETUP {name}: pattern found {SCRIPT_SRC.count(old)} times"); ok = False; continue
    before = {p.name for p in HERE.iterdir()}
    mut.write_text(SCRIPT_SRC.replace(old, new))
    try:
        verdict(name, *pytest_k(k, {"FIFOSTEP_SCRIPT": str(mut)}))
    finally:
        mut.unlink()
        for p in HERE.iterdir():          # what a mutant's dry run left in the evidence folder
            if p.name not in before and p.is_file() and p.suffix == ".txt":
                print(f"   (removed {p.name}, written by the mutant)")
                p.unlink()
rc, failed, ran, out = pytest_k("fifostep", {})
print(f"UNMUTATED: rc {rc} {out.strip().splitlines()[-1:]}")
ok = ok and rc == 0
print("ALL MUTANTS KILLED" if ok else "SOME MUTANTS SURVIVED (or the unmutated tests failed)")
