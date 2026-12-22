"""Mutation check of fifostep.py's selftest (clean-room lane, perf_1222/glide094l_fifostat): plant a
fault in a temporary copy of fifostep.py (beside a copy of fifosim.py and the cells files, so it
imports what it would import), run `fifostep.py selftest` under the guard (no socket, no child
process), expect it to fail. Host only - nothing here talks to a box.

    python3 checks/mut_step.py     (output: checks/mut_step.txt)
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent          # glide094l_fifostat
ROOT = HERE.parents[4]                                 # perf_1222 -> evidence -> vcr-kmd -> voodoo-cleanroom -> repo
GUARD = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094j_copyplan/checks/guard.py"
STEP = HERE / "fifostep.py"

MUTS = [
    ("delete_proven: DELETE trusted, folder never listed",
     "    return names is not None and name.lower() not in names", "    return True"),
    ("clear: old copies not deleted", "        if n.lower() in cr:\n            ok = await delete_proven(b, CR, n)",
     "        if False:\n            ok = await delete_proven(b, CR, n)"),
    ("clear: an old fifostat.err kept on the box",
     "        ok = await delete_proven(b, d, ERR_NAME)\n        print(rf\"  {d}\\{ERR_NAME}: an earlier run's",
     "        ok = True\n        print(rf\"  {d}\\{ERR_NAME}: an earlier run's"),
    ("clear: an unlistable title folder passes",
     "            print(f\"!!! {d} cannot be listed - is the title installed?\")\n            bad += 1",
     "            print(f\"!!! {d} cannot be listed - is the title installed?\")"),
    ("clear: cr unlistable passes", "        print(f\"!!! {CR} cannot be listed - the traces would have nowhere to go\")\n        return 1",
     "        print(f\"!!! {CR} cannot be listed - the traces would have nowhere to go\")\n        return 0"),
    ("fetch: a short copy deletes the box's file", "        if len(data) != size:", "        if False:"),
    ("fetch: a missing trace passes", "            missing.append(n)\n", "            pass\n"),
    ("fetch: a fifostat.err does not fail", "        errs.append(keep.name)", "        pass"),
    ("fetch: a fifostat.err left on the box",
     "        if not await delete_proven(b, d, ERR_NAME):\n            print(rf\"  !!! {d}\\{ERR_NAME} is STILL THERE after DELETE\")",
     "        if False:\n            print(rf\"  !!! {d}\\{ERR_NAME} is STILL THERE after DELETE\")"),
    ("unstage: any glide3x.dll deleted", "        if h is None or not h.startswith(want.lower()):", "        if h is None:"),
    ("unstage: running games not looked for", "        if not run:\n            if waited:", "        if True:\n            if waited:"),
    ("unstage: no wait for a running game", "        if waited >= wait:\n            print(f\"  !!! still running after {waited} s:",
     "        if True:\n            print(f\"  !!! still running after {waited} s:"),
    ("unstage: a running game is stopped",
     "for it to exit (never stopped)\")\n        await sleep(poll)\n        waited += poll",
     "for it to exit (never stopped)\")\n        await b.cmd(\"PROCKILL 100\")\n        await sleep(poll)\n        waited += poll"),
    ("close: a running game is stopped",
     "for it to leave by itself\")\n        await sleep(poll)\n        waited += poll",
     "for it to leave by itself\")\n        await b.cmd(\"PROCKILL 100\")\n        await sleep(poll)\n        waited += poll"),
    ("unstage: process names compared case-sensitively",
     "    return sorted(names & {e.lower() for e in exes})", "    return sorted(names & set(exes))"),
    ("unstage: an unreadable PROCLIST passes",
     "            print(\"  !!! PROCLIST cannot be read - a game still holding its glide3x.dll would not be seen\")\n            bad += 1",
     "            print(\"  !!! PROCLIST cannot be read - a game still holding its glide3x.dll would not be seen\")"),
    ("check: build not checked", "    if h[\"build\"] != fifosim.BUILD_C:", "    if False:"),
    ("check: any 094l build accepted (the v1 build's swap is timed from its loop)",
     "    if h[\"build\"] != fifosim.BUILD_C:", "    if not h[\"build\"].startswith(fifosim.BUILD_PREFIX):"),
    ("check: the window write's cost not said", "        if h[\"flags\"] & fifosim.H_AT_WINDOW:", "        if False:"),
    ("check: the window write's cost said of every copy", "        if h[\"flags\"] & fifosim.H_AT_WINDOW:", "        if True:"),
    ("check: exe not checked", "    if h[\"exe\"].lower() != c.exe.lower():", "    if False:"),
    ("check: window not checked", "    if (h[\"first\"], h[\"count\"]) != c.frames:", "    if False:"),
    ("check: an unfinished window passes", "    if not h[\"flags\"] & fifosim.H_WINDOW_DONE:", "    if False:"),
    ("check: the asm build passes", "    if not h[\"flags\"] & fifosim.H_CTRISETUP:", "    if False:"),
    ("check: chip count not checked", "    if h[\"chips\"] != CFG5_CHIPS or h[\"aa\"] > 1:", "    if h[\"aa\"] > 1:"),
    ("loads: md5 not checked", "            if lower(path) != lower(c.staged) or not h.startswith(want.lower()):",
     "            if lower(path) != lower(c.staged):"),
    ("loads: g2on3's Glide not checked", "            elif lower(m.group(1).strip()) != lower(c.staged):", "            elif False:"),
    ("cells: a trace for another cell accepted",
     "            if not m or m.group(\"cell\") != self.name:\n                raise CellError(f\"{self.name}: FX_GLIDE_FIFOSTAT=",
     "            if not m:\n                raise CellError(f\"{self.name}: FX_GLIDE_FIFOSTAT="),
    ("cells: a trace anywhere accepted",
     "TRACE_RE = re.compile(r\"C:\\\\RETRO_AGENT\\\\cr\\\\fifostat_",
     "TRACE_RE = re.compile(r\"[^\\0]*?fifostat_"),
    ("cells: a window of one number accepted (a default count)",
     "            m = re.fullmatch(r\"(\\d+),(\\d+)\", fr or \"\")",
     "            m = re.fullmatch(r\"(\\d+),(\\d+)\", (fr or \"\") if \",\" in (fr or \"\") else (fr or \"\") + \",100\")"),
    ("cells: UE1 without g2on3 pointed at the staged Glide accepted",
     "            if lower(self.env.get(\"FX_G2ON3_GLIDE3\", \"\")) != lower(self.staged) or self.g2log is None:",
     "            if False:"),
    # the close command (review, 094l: a round stopped mid-cell leaves its game up)
    ("close: a running game never asked", "        if waited >= wait:\n            for e in (spell.get(x, x) for x in run):",
     "        if False:\n            for e in (spell.get(x, x) for x in run):"),
    ("close: asked at once, no wait", "        if waited >= wait:\n            for e in (spell.get(x, x) for x in run):",
     "        if True:\n            for e in (spell.get(x, x) for x in run):"),
    ("close: forced (taskkill /f)", "    return f'EXEC cmd /c taskkill /im \"{exe}\" 2>nul'",
     "    return f'EXEC cmd /c taskkill /f /im \"{exe}\" 2>nul'"),
    ("close: the image name unquoted", "    return f'EXEC cmd /c taskkill /im \"{exe}\" 2>nul'",
     "    return f'EXEC cmd /c taskkill /im {exe} 2>nul'"),
    ("close: asked again on every poll", "                if e not in asked:", "                if True:"),
    ("close: a game that stays passes", "            print(\"CLOSE: !!! a game of the cells is still running - close it at the box\")\n            return 1",
     "            print(\"CLOSE: !!! a game of the cells is still running - close it at the box\")\n            return 0"),
    ("close: no give-up (waits forever)", "        if waited >= wait + close_wait:", "        if False and waited:"),
    ("close: an unreadable PROCLIST passes", "            print(\"CLOSE: !!! the box's processes cannot be read\")\n            return 2",
     "            print(\"CLOSE: !!! the box's processes cannot be read\")\n            return 0"),
    ("close: the title's own spelling lost", "            for e in (spell.get(x, x) for x in run):",
     "            for e in run:"),
    ("synth: the v1 build by default", "def synth_trace(c, build=fifosim.BUILD_C,",
     "def synth_trace(c, build=fifosim.BUILD_PREFIX + \" h5 glide3x c-trisetup v1\","),
    ("sim: fifosim's exit ignored", "        worst = max(worst, rc)", "        worst = max(worst, 0)"),
    ("err dirs: only the game root", "        out = [self.root, self.stage_dir, self.title.bat.rsplit(\"\\\\\", 1)[0]]",
     "        out = [self.root]"),
]

src = STEP.read_text()
ok = True
for name, old, new in MUTS:
    if src.count(old) != 1:
        print(f"SETUP {name}: pattern found {src.count(old)} times")
        ok = False
        continue
    d = Path(tempfile.mkdtemp(prefix="fifostep_mut_"))
    try:
        # a copy of the evidence folder's layout four levels below a fake repo root that links the
        # real scripts/benchmarks, so REPO = HERE.parents[4] still finds v56k_bench and v56k_aa_round
        e = d / "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094l_fifostat"
        e.mkdir(parents=True)
        (d / "scripts").mkdir()
        os.symlink(ROOT / "scripts/benchmarks", d / "scripts/benchmarks")
        for f in HERE.glob("cells_*.json"):
            shutil.copy(f, e / f.name)
        shutil.copy(HERE / "fifosim.py", e / "fifosim.py")
        (e / "fifostep.py").write_text(src.replace(old, new))
        r = subprocess.run([sys.executable, str(GUARD), str(e / "fifostep.py"), "selftest"],
                           capture_output=True, text=True, timeout=600,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    out = r.stdout + r.stderr
    failed = [l.strip() for l in out.splitlines() if l.lstrip().startswith("FAIL ")]
    if r.returncode != 0 and failed:
        print(f"KILLED {name}: {failed[0][5:110]}")
    elif r.returncode != 0:
        tail = " | ".join(out.strip().splitlines()[-2:])[:200]
        print(f"KILLED? {name}: rc {r.returncode} (no FAIL line - crashed?) {tail}")
    else:
        print(f"SURVIVED {name}")
        ok = False
# and the unmutated copy, by the same route, must pass
d = Path(tempfile.mkdtemp(prefix="fifostep_mut_"))
try:
    e = d / "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094l_fifostat"
    e.mkdir(parents=True)
    (d / "scripts").mkdir()
    os.symlink(ROOT / "scripts/benchmarks", d / "scripts/benchmarks")
    for f in HERE.glob("cells_*.json"):
        shutil.copy(f, e / f.name)
    shutil.copy(HERE / "fifosim.py", e / "fifosim.py")
    shutil.copy(STEP, e / "fifostep.py")
    r = subprocess.run([sys.executable, str(GUARD), str(e / "fifostep.py"), "selftest"],
                       capture_output=True, text=True, timeout=600, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
finally:
    shutil.rmtree(d, ignore_errors=True)
last = [l for l in r.stdout.splitlines() if l.startswith("SELFTEST")]
print(f"UNMUTATED copy: rc {r.returncode} {last[0] if last else 'no SELFTEST line'}")
ok = ok and r.returncode == 0
print("ALL MUTANTS KILLED" if ok else "SOME MUTANTS SURVIVED (or the unmutated copy failed)")
