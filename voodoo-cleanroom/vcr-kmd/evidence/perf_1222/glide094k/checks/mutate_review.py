"""Mutation check for tests/python/test_glide094k_gate.py, the tests of the adversarial review's three
findings (2026-12-22). Every mutation is made on a SCRATCH copy of one tool (run_gate.sh,
unstage_glides.py or q2_dynamic.py), named to the test file in an environment variable
(GLIDE094K_MUT_*); nothing in the repo is edited. Each run is a pytest subprocess on that one file.
The gate's own tests start run_gate.sh with python3 replaced by a recorder, so no mutation can reach
a box. Talks to nothing outside this host. Scratch output goes to $H9_WORK or a new temp dir.

  python3 checks/mutate_review.py > checks/mutate_review.log
"""
import os, re, subprocess, sys, tempfile
from pathlib import Path

G = Path(__file__).resolve().parents[1]
WT = Path(__file__).resolve().parents[6]
TEST = WT / "tests/python/test_glide094k_gate.py"
SCR = Path(os.environ.get("H9_WORK") or tempfile.mkdtemp(prefix="h9rev-")) / "mutrev"
SRC = {"GATE": G / "run_gate.sh", "UNSTAGE": G / "unstage_glides.py", "Q2DYN": G / "q2_dynamic.py"}


def sub1(old, new):
    def f(text):
        assert text.count(old) == 1, (old[:70], text.count(old))
        return text.replace(old, new)
    return f


MUTS = [
    # ---- finding 1: run_gate.sh
    ("GATE", "G0 control (no mutation)", lambda t: t),
    ("GATE", "G1 end path: no box_cleanup (the reviewed end path)",
     sub1("box_cleanup 2>&1 | tee $G/cleanup_after.txt\nCLEANED=1\n", "CLEANED=1\n")),
    ("GATE", "G2 EXIT trap: no box_cleanup (the reviewed trap)",
     sub1('    echo "== the gate is ending before its end path ($(date +%H:%M:%S)): putting the box back"\n'
          "    box_cleanup\n", '    echo "== the gate is ending before its end path ($(date +%H:%M:%S)): putting the box back"\n')),
    ("GATE", "G3 only the k arm unstaged", sub1("unstage_glides.py --arm $GI --arm $GK", "unstage_glides.py --arm $GK")),
    ("GATE", "G4 CLEANED never set (the trap cleans again)", sub1("tee $G/cleanup_after.txt\nCLEANED=1\n",
                                                                  "tee $G/cleanup_after.txt\n")),
    ("GATE", "G5 the ICD restored before the Glides go",
     sub1('  python3 $G/unstage_glides.py --arm $GI --arm $GK\n  local rc=$?\n',
          '  python3 $RESTORE --icd $ICD --want $ICDW --local\n  python3 $G/unstage_glides.py --arm $GI --arm $GK\n'
          '  local rc=$?\n')),
    ("GATE", "G6 trap set before the hold (a refused hold releases another's)",
     sub1('  python3 scripts/fleet/deployhold.py hold $HOST 300 "h5 Glide 094k H9 gate (perf_1222/glide094k/run_gate.sh)"'
          ' || exit 1\n  trap on_exit EXIT\n',
          '  trap on_exit EXIT\n  python3 scripts/fleet/deployhold.py hold $HOST 300 "h5 Glide 094k H9 gate '
          '(perf_1222/glide094k/run_gate.sh)" || exit 1\n')),
    ("GATE", "G6b trap set before the local-copy precheck",
     sub1('if [ "$DRY" = 1 ]; then\n  echo "DRY (not run): python3 $G/local_glides.py > $G/local_glides_before.txt',
          'trap on_exit EXIT\nif [ "$DRY" = 1 ]; then\n  echo "DRY (not run): python3 $G/local_glides.py > '
          '$G/local_glides_before.txt')),
    ("GATE", "G7 no console check after the rounds",
     sub1("  python3 $G/q2_dynamic.py --console $(find $G/round_a1 $G/round_b $G/round_a2 -path '*/q2_*/quake2-*.log' "
          "2>/dev/null | sort) \\\n    > $G/q2_console.txt 2>&1\n  q2_banner $? \"the rounds' Quake II logs, "
          "q2_console.txt\"\n", "")),
    ("GATE", "G7b the console check reads every log, not Quake II's",
     sub1("find $G/round_a1 $G/round_b $G/round_a2 -path '*/q2_*/quake2-*.log'",
          "find $G/round_a1 $G/round_b $G/round_a2 -name '*.log'")),
    ("GATE", "G7c the console check's answer not said", sub1("  q2_banner $? \"the rounds' Quake II logs, "
                                                            "q2_console.txt\"\n", "")),
    ("GATE", "G8 the reviewed header's reason for A B B A",
     sub1("# it - and the lanes stage those same bytes. A round runs ONE Glide: v56k_bench takes it from its own\n"
          "# V56K_CLEANROOM_GLIDE, v56k_aa_round starts every cell's v56k_bench with the round's environment\n"
          "# (subprocess.run with no env=), and a cell's --env K=V reaches only the game's launch batch. So the\n"
          "# arm changes only between rounds, and the timings are an A B B A BLOCK design (not interleaved cell\n"
          "# by cell), three rounds in ONE boot:\n",
          "# it - and the lanes stage those same bytes. v56k_bench reads V56K_CLEANROOM_GLIDE once per process,\n"
          "# so the arm can change only between rounds; three rounds, A B B A, in ONE boot:\n")),
    ("GATE", "G9 no banner for the single-texture path",
     sub1('    3) echo "!!! Quake II on the box takes the SINGLE-TEXTURE path', '    9) echo "!!! Quake II on the box takes the SINGLE-TEXTURE path')),
    # ---- finding 1: unstage_glides.py
    ("UNSTAGE", "U0 control (no mutation)", lambda t: t),
    ("UNSTAGE", "U1 deletes any glide3x.dll, the gate's or not", sub1("            elif h not in arms:\n",
                                                                      "            elif False:\n")),
    ("UNSTAGE", "U2 does not wait for a running game", sub1("end, said = clock() + wait_s, False",
                                                            "end, said = clock(), False")),
    ("UNSTAGE", "U3 trusts the delete's answer, not the listing", sub1("        if n not in names:\n",
                                                                       "        if not out or n not in names:\n")),
    ("UNSTAGE", "U4 the adapter stops the game before deleting",
     sub1("""return await self.b.exec_(f'cmd /c if exist "{path}" del /f /q "{path}"')""",
          """return await self.b.exec_(f'cmd /c taskkill /f /im doom3.exe & if exist "{path}" del /f /q "{path}"')""")),
    ("UNSTAGE", "U5 a held copy is not renamed aside", sub1("        out2 = await _answer(box.rename(p, new))\n",
                                                            "        out2 = 'not tried'\n")),
    ("UNSTAGE", "U6 renamed copies from earlier runs ignored", sub1("if n == DLL or n.startswith(ASIDE)",
                                                                    "if n == DLL")),
    ("UNSTAGE", "U7 a dead agent not noticed", sub1("    if not await box.alive():\n", "    if False:\n")),
    ("UNSTAGE", "U8 a folder that cannot be listed is skipped quietly",
     sub1('            bad.append(f"{d}: could not be listed")\n', "")),
    ("UNSTAGE", "U9 DOOM 3's folder held only by DOOM3_V5.exe", sub1('("doom3.exe", "doom3_v5.exe")',
                                                                     '("doom3_v5.exe",)')),
    ("UNSTAGE", "U10 a held renamed copy reported as clean", sub1("        return 3\n    say(f\"UNSTAGE: no game-local",
                                                                  "        return 0\n    say(f\"UNSTAGE: no game-local")),
    ("UNSTAGE", "U11 a second held copy overwrites the first's aside name", sub1("        while new in names:\n",
                                                                                 "        while False:\n")),
    ("UNSTAGE", "U12 an unreadable copy is deleted anyway",
     sub1('                bad.append(f"{p}: listed but could not be read")\n',
          '                targets.append((d, n, next(iter(arms))))\n')),
    # ---- finding 2: q2_dynamic.py
    ("Q2DYN", "Q0 control (no mutation)", lambda t: t),
    ("Q2DYN", "Q1 gl_ext_multitexture not judged (the reviewed rule)",
     sub1('    single = _num(init["gl_ext_multitexture"]) == 0.0\n', "    single = False\n")),
    ("Q2DYN", "Q2 multitexture read after autoexec.cfg", sub1('RENDERER_AFTER = "config.cfg"',
                                                              'RENDERER_AFTER = "autoexec.cfg"')),
    ("Q2DYN", "Q3 the default of gl_ext_multitexture is 0", sub1('"gl_ext_multitexture": "1"', '"gl_ext_multitexture": "0"')),
    ("Q2DYN", "Q4 console: the first R_Init line wins", sub1("        if i > where:\n", "        if where < 0 <= i:\n")),
    ("Q2DYN", "Q5 console: a single-texture run ignored",
     sub1('    single = [s for s in have if s != "multitexture"]\n', "    single = []\n")),
    ("Q2DYN", "Q6 console: no R_Init line counts as multitexture", sub1("    if not have:\n        print(",
                                                                        "    if False:\n        print(")),
    ("Q2DYN", "Q7 report: the single-texture path exits 0", sub1('''        print("Q2 H9 PATH: SINGLE-TEXTURE PATH only - " + "; ".join(why))
        return 3''', '''        print("Q2 H9 PATH: SINGLE-TEXTURE PATH only - " + "; ".join(why))
        return 0''')),
    ("Q2DYN", "Q8 the extension string counts as the path", sub1('           ("...GL_SGIS_multitexture not found"',
                                                                 '           ("GL_SGIS_multitexture", "multitexture"),\n'
                                                                 '           ("...GL_SGIS_multitexture not found"')),
]


def run(var, name, mut):
    d = SCR / re.sub(r"[^A-Za-z0-9_]", "_", name)
    d.mkdir(parents=True, exist_ok=True)
    src = SRC[var]
    try:
        text = mut(src.read_text())
    except AssertionError as e:
        return f"MUTATION DID NOT APPLY: {e}"
    f = d / src.name
    f.write_text(text)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GLIDE094K_MUT_")}
    env[f"GLIDE094K_MUT_{var}"] = str(f)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    # tests/pytest.ini already adds -q -rfEs; a second -q would drop the "N passed" line
    r = subprocess.run([sys.executable, "-m", "pytest", str(TEST), "-p", "no:cacheprovider", "--tb=no"],
                       capture_output=True, text=True, cwd=str(WT), env=env, timeout=900)
    fails = sorted(set(re.findall(r"^FAILED \S+::(\S+)", r.stdout, re.M)))
    total = re.search(r"(\d+) passed", r.stdout)
    nfail = re.search(r"(\d+) failed", r.stdout)
    errs = re.search(r"(\d+) error", r.stdout)
    return (f"rc {r.returncode}; {nfail.group(1) if nfail else 0} failed, {total.group(1) if total else 0} passed"
            + (f", {errs.group(1)} errors" if errs else "") + (f": {', '.join(fails)}" if fails else ""))


def main():
    print(f"== tests/python/test_glide094k_gate.py against mutated copies (scratch {SCR})")
    bad = 0
    for var, name, mut in MUTS:
        res = run(var, name, mut)
        control = "control" in name
        caught = not res.startswith("rc 0")
        ok = (not caught) if control else caught
        bad += not ok
        print(f"{'ok  ' if ok else 'BAD '} [{var}] {name}: {res}")
    print("RESULT:", "every mutation caught, every control passes" if not bad else f"{bad} PROBLEM(S)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
