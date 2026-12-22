#!/usr/bin/env python3
"""xssum.py's mutation check (part of run_selftest.sh): each mutant weakens ONE rule of a copy of
xssum.py, and xssum_cases.py must fail on it (KILLED). A mutant whose pattern is not found exactly once
stops the run: the check has drifted from the script. Writes only in a temp dir."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = (HERE.parent / "xssum.py").read_text()
M = [
 ("X1 an invalid x shot ignored by the claim", '''        elif not shots[x]["ok"]:
            verdict = f"!!! NO VERDICT: the x shot is not valid ({first(shots[x])})"
''', ""),
 ("X2 a frame that sent no fan accepted", '''        if not pp and arm == "x" and not proc["last"][1]:''', '''        if False:'''),
 ("X3 a terminated x/s process accepted", '''        if arm in ("x", "s"):
            probs.append("TERMINATED (no PROCESS_DETACH): its exit lines were lost")''',
  '''        if False:
            probs.append("TERMINATED (no PROCESS_DETACH): its exit lines were lost")'''),
 ("X4 no totals line accepted", '''        if not p["totals"]:
            probs.append("exited without its strip totals: line")''', ""),
 ("X5 no last-frame line accepted", '''        if p["last"] is None:
            probs.append("exited without its strip last frame: line")''', ""),
 ("X6 the claim not tied to its control", '''        elif not control.get((t, d)):
            verdict = "!!! NO VERDICT: its title and depth's positive control saw no change"
''', ""),
 ("X7 a control of 0 px accepted", '''        elif r[0] == 0:''', '''        elif r[0] < 0:'''),
 ("X9 a round's last cell with no fan accepted", '''            if not fanned:''', '''            if False:'''),
 ("X10 stray lines before the header accepted", '''    if stray:
        probs.append''', '''    if False:
        probs.append'''),
 ("X11 a log with no process accepted", '''    if not procs:
        probs.append("no process loaded''', '''    if False:
        probs.append("no process loaded'''),
 ("X12 a TSE process count that does not match accepted", '''    if procs and len(used) != len(cells):''',
  '''    if False:'''),
 ("X13 a terminated exact TSE process without a FORCE-kill accepted", '''                else:
                    pp.append("TERMINATED, and its cell log shows no FORCE-kill: did it crash?")''', ""),
 ("X13b a terminated TSE process with no cell log accepted", '''                if fk is None:
                    pp.append("TERMINATED, and there is no cell log to say why")
                elif fk:''', '''                if fk:'''),
 ("X14 TSE with every exact process terminated accepted", '''        if not exact_exited:
            probs.append("UNMEASURED''', '''        if False:
            probs.append("UNMEASURED'''),
 ("X15 TSE with no fans accepted", '''        elif not measured:
            probs.append("NO FANS: no exact process sent a triangle in a fan")''', ""),
 ("X16 run.json's RETROGL_STRIPS not checked", '''            probs.append(f"run.json's RETROGL_STRIPS''', '''            pass  # probs.append(f"run.json's RETROGL_STRIPS'''),
 ("X17 run.json's depth not checked", '''            probs.append(f"run.json's depth''', '''            pass  # probs.append(f"run.json's depth'''),
 ("X18 the exe not checked", '''    if exe_word not in p["exe"].lower():''', '''    if False:'''),
 ("X19 the builder not checked", '''    elif words != [want]:''', '''    elif False:'''),
 ("X20 DOOM 3's reason not required", '''    if arm == "d3" and not all(D3 in r for r in reasons):''', '''    if False:'''),
 ("X20b DOOM 3's reason required of one context only", '''    if arm == "d3" and not all(D3 in r for r in reasons):''',
  '''    if arm == "d3" and not any(D3 in r for r in reasons):'''),
 ("X21 DOOM 3's reason outside DOOM 3 accepted", '''    if arm != "d3" and any(D3 in r for r in reasons):''', '''    if False:'''),
 ("X22 exit lines with strips off accepted", '''    elif p["totals"] or p["last"] is not None:''', '''    elif False:'''),
 ("X23 too few rows accepted", '''        if 2 * rows < height:''', '''        if False:'''),
 ("X24 a claim with differing pixels accepted", '''        if r is not None and r[0] > 0:''', '''        if False:'''),
 ("X25 a repeat with differing pixels accepted", '''        elif r[0]:
            verdict = f"!!! {r[0]} pixel(s) differ: the frozen frame does not repeat"''', ""),
 ("X26 a missing framecmp.txt not reported", '''        return {}, ["framecmp.txt is not there (the pictures did not run)"]''', '''        return {}, []'''),
 ("X27 a pair framecmp could not compare ignored", '''        elif " vs " in line:''', '''        elif False:'''),
 ("X28 a reload counted as another process", '''            if cur is not None and cur["pid"] == pid and cur["detach"] == "FreeLibrary":''',
  '''            if False:'''),
 ("X29 a reload keeps the first load's exit", '''                cur["detach"], cur["last"] = None, None''', '''                pass'''),
 ("X31 an arm missing from a round accepted", '''            if "x" not in arms or len(arms) < 2:''', '''            if False:'''),
 ("X32 an s frame with no strip accepted", '''        if not pp and arm == "s" and proc["last"] is not None and not proc["last"][4]:''', '''        if False:'''),
 ("X33 a control from an invalid shot accepted", '''        elif not shots[o]["ok"] or not shots[s]["ok"]:''', '''        elif False:'''),
 ("X34 the last-frame line's words changed", '''LAST = re.compile(r"strip last frame: swap''', '''LAST = re.compile(r"strip final frame: swap'''),
 ("X35 the totals line's words changed", '''TOTALS = re.compile(r"strip totals: (\\d+) of''', '''TOTALS = re.compile(r"strip total: (\\d+) of'''),
 ("X36 the attach header's words changed", '''ATTACH = re.compile(r"### DllMain PROCESS_ATTACH: retrogl LOADED by''', '''ATTACH = re.compile(r"### DllMain PROCESS_ATTACH: retrogl loaded by'''),
 ("X37 a terminated o process flagged", '''            notes.append("terminated (no PROCESS_DETACH); nothing at its exit is needed")''',
  '''            probs.append("terminated (no PROCESS_DETACH); nothing at its exit is needed")'''),
 ("X38 a terminated s shot flagged", '''                pp = [x for x in pp if not x.startswith("TERMINATED")]
        probs += pp''', '''                pass
        probs += pp'''),
 ("X39 TSE processes with no context counted", '''    used = [p for p in procs if p["builders"]]''', '''    used = list(procs)'''),
 ("X41 the round log's first process checked", '''        p = procs[-1]
        pp, nn = check_proc(p, "x", exe_word)''', '''        p = procs[0]
        pp, nn = check_proc(p, "x", exe_word)'''),
 ("X42 the shot log's first process checked", '''        proc = procs[-1]
        pp, nn = check_proc(proc, arm, EXE[title])''', '''        proc = procs[0]
        pp, nn = check_proc(proc, arm, EXE[title])'''),
 ("X43 the DOOM 3 log's first process checked", '''        pp, nn = check_proc(procs[-1], "d3", "doom3")''', '''        pp, nn = check_proc(procs[0], "d3", "doom3")'''),
 ("X44 the verdict ignores the pictures", '''    bad |= pictures(root)''', '''    pictures(root)'''),
 ("X45 the verdict ignores the TSE log", '''    bad |= tse_log(root)''', '''    tse_log(root)'''),
 ("X46 the exit code always 0", '''    return 1 if bad else 0


if __name__''', '''    return 0


if __name__'''),
 ("X47 the x arm's run.json may carry RETROGL_STRIPS", '''        if (val not in (None, "")) if arm == "x" else (val != STRIPS_ENV[arm]):''',
  '''        if False if arm == "x" else (val != STRIPS_ENV[arm]):'''),
 ("X48 a TSE cell's name not checked against its arguments", '''        if m and m["arm"] != arm:
            arm = "?"''', ""),
 ("X49 a round cell's name not checked against its arguments", '''            if m and arm_of(c.get("extra")) != m["arm"]:''',
  '''            if False:'''),
 ("X50 a TSE cell with no arm accepted", '''            if arm == "?":
                probs.append(f"{cell}: its RETROGL_STRIPS is no arm, or not the arm its name says")
                continue''', '''            if arm == "?":
                continue'''),
]
d = Path(tempfile.mkdtemp(prefix="xssum-mutants-"))
killed = 0
fx = os.environ.get("FXAPI")
for name, old, new in M:
    assert SRC.count(old) == 1, (name, SRC.count(old))
    f = d / (name.split()[0] + "_xssum.py")
    f.write_text(SRC.replace(old, new))
    w = d / ("w_" + name.split()[0])
    r = subprocess.run([sys.executable, str(HERE / "xssum_cases.py")], capture_output=True, text=True,
                       env=dict(os.environ, XSSUM=str(f), XSWORK=str(w), **({"FXAPI": fx} if fx else {})))
    fails = [l for l in r.stdout.splitlines() if l.startswith("FAIL")]
    if r.returncode and not fails:
        print(f"{name}: the cases did not run - {(r.stdout + r.stderr).strip()[-200:]}")
        sys.exit(2)
    killed += r.returncode != 0
    print(f"{name}: {'KILLED' if r.returncode else 'SURVIVED'}" + (f"  by {fails[0][5:60]}" if fails else ""))
    shutil.rmtree(w, ignore_errors=True)
shutil.rmtree(d, ignore_errors=True)
print(f"== {killed} of {len(M)} killed")
sys.exit(0 if killed == len(M) else 1)
