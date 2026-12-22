#!/usr/bin/env python3
"""xshot.py's mutation check (part of run_selftest.sh): each mutant weakens ONE thing in a copy of
xshot.py, and xshot_cases.sh must fail on it; the unmutated copy (X0) must pass. The copies live in a
temp dir, so their REPO is set to this checkout. Writes only in that temp dir."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = (HERE.parent / "xshot.py").read_text()
REPO = HERE.parent.parents[4]
LONGER = "        return await plain(box, image, wait_s=max(wait_s, wait))\n"
M = [
    ("X0 none (control: must pass)", "", ""),
    ("X1 the wait is not raised", LONGER, "        return await plain(box, image, wait_s=wait_s)\n"),
    ("X2 the longer close is never installed", "    longer_close(b, b.EXIT_FILE_WAIT_S)\n", ""),
    ("X3 trishot loses its arguments", "    sys.argv = [str(script)] + list(argv[2:])\n",
     "    sys.argv = [str(script)]\n"),
    ("X4 trishot's exit status swallowed",
     '    runpy.run_path(str(script), run_name="__main__")   # trishot.py ends in sys.exit(...)\n',
     '    try:\n        runpy.run_path(str(script), run_name="__main__")\n    except SystemExit:\n        pass\n'),
    ("X5 the shorter wait wins", LONGER, "        return await plain(box, image, wait_s=min(wait_s, wait))\n"),
]
d = Path(tempfile.mkdtemp(prefix="xshot-mutants-"))
bad = 0
for name, old, new in M:
    t = SRC.replace("REPO = HERE.parents[4]\n", f"REPO = Path({str(REPO)!r})\n")
    assert t != SRC, "xshot.py no longer sets REPO = HERE.parents[4]"
    if old:
        assert t.count(old) == 1, (name, t.count(old))
        t = t.replace(old, new)
    f = d / (name.split()[0] + "_xshot.py")
    f.write_text(t)
    r = subprocess.run(["bash", str(HERE / "xshot_cases.sh")], capture_output=True, text=True,
                       env=dict(os.environ, XSHOT=str(f)))
    fails = [l.strip() for l in r.stdout.splitlines() if "FAIL:" in l]
    want_fail = bool(old)
    ok = (r.returncode != 0) == want_fail
    bad += not ok
    word = ("KILLED" if r.returncode else "SURVIVED") if want_fail else ("passes" if not r.returncode else "FAILS")
    print(f"{name}: {word}" + (f"  by {fails[0]}" if fails else ""))
shutil.rmtree(d, ignore_errors=True)
print(f"== {len(M) - 1} mutant(s), {'all killed, control passes' if not bad else 'NOT ALL AS EXPECTED'}")
sys.exit(1 if bad else 0)
