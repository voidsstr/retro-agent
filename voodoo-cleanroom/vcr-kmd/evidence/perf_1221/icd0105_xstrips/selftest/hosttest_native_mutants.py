#!/usr/bin/env python3
"""Mutation check for tests/native/test_icd_xstrips.c (part of run_selftest.sh): each mutant is a copy
of the pin (tests/native/fxstrip_exact_pin.h) with ONE change; the test file is copied beside it (a
quoted include finds the file's own directory first), compiled with the suite's flags and run. A
mutant is KILLED when the build or the run fails. Writes only in a temp dir.
Four mutants are known to survive (README: M3 and M11 look equivalent; M30 and M31 change the
relative margin by less than any triangle the test holds can tell). Exit 0 = exactly those survive.

    hosttest_native_mutants.py [repo]        (default: this checkout)"""
import subprocess, sys, shutil, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[6]
OUT = Path(tempfile.mkdtemp(prefix="xs-native-mutants-"))
KNOWN_SURVIVORS = {"M3", "M11", "M30", "M31"}
PIN = (REPO / "tests/native/fxstrip_exact_pin.h").read_text(encoding="latin-1")
TEST = (REPO / "tests/native/test_icd_xstrips.c").read_text(encoding="latin-1")

MUTANTS = [
    ("M1 no tie check", "if (fxstrip_ytie(xy, stride, tk)) {", "if (0 && fxstrip_ytie(xy, stride, tk)) {"),
    ("M2 no snap term in the area margin", "tol = 2.0f * FXSTRIP_SNAP * (fxstrip_absf(dxAB)",
     "tol = 0.0f * FXSTRIP_SNAP * (fxstrip_absf(dxAB)"),
    ("M3 no 1/16-squared term", "+ 8.0f * FXSTRIP_SNAP * FXSTRIP_SNAP", "+ 0.0f * FXSTRIP_SNAP * FXSTRIP_SNAP"),
    ("M4 no pivot check", "if (tk[0] != t0[0] || tk[1] != tk[-1])", "if (tk[1] != tk[-1])"),
    ("M5 no shared-edge check", "if (tk[0] != t0[0] || tk[1] != tk[-1])", "if (tk[0] != t0[0])"),
    ("M6 first triangle exempt from the area test", "s0 = fxstrip_area_ok(xy, stride, t0);", "s0 = 1;"),
    ("M7 DOOM 3 does not turn it off", "   if (in_doom3) {\n      sel = FXSTRIP_SEL_OFF;",
     "   if (0) {\n      sel = FXSTRIP_SEL_OFF;"),
    ("M8 unset is off", "if (fxdm_unset(e) || fxdm_word(e, \"exact\")) {", "if (fxdm_word(e, \"exact\")) {"),
    ("M9 the tie window excludes its edge", "return !(d > FXSTRIP_YTIE || d < -FXSTRIP_YTIE);",
     "return !(d >= FXSTRIP_YTIE || d <= -FXSTRIP_YTIE);"),
    ("M10 no range test", "   if (!fxstrip_inrange(a[0]) || !fxstrip_inrange(a[1]) || !fxstrip_inrange(b[0])\n"
     "       || !fxstrip_inrange(b[1]) || !fxstrip_inrange(c[0]) || !fxstrip_inrange(c[1]))\n      return 0;\n", ""),
    ("M11 no repeated-index test", "   if (t[0] == t[1] || t[1] == t[2] || t[2] == t[0])\n      return 0;\n   a = ", "   a = "),
    ("M12 the fan sends the wrong vertex", "out[o++] = t0[3 * i + 2];", "out[o++] = t0[3 * i + 1];"),
    ("M13 a fan may pass max_count", "while (t + len < n && len + 2 < max_count) {",
     "while (t + len < n && len + 2 <= max_count) {"),
    ("M14 the tie misses the c-a pair", "return fxstrip_tie(ya, yb) || fxstrip_tie(yb, yc) || fxstrip_tie(yc, ya);",
     "return fxstrip_tie(ya, yb) || fxstrip_tie(yb, yc);"),
    ("M15 the tie misses the a-b pair", "return fxstrip_tie(ya, yb) || fxstrip_tie(yb, yc) || fxstrip_tie(yc, ya);",
     "return fxstrip_tie(yb, yc) || fxstrip_tie(yc, ya);"),
    ("M16 the tie misses the b-c pair", "return fxstrip_tie(ya, yb) || fxstrip_tie(yb, yc) || fxstrip_tie(yc, ya);",
     "return fxstrip_tie(ya, yb) || fxstrip_tie(yc, ya);"),
    ("M17 a tie window of 1/16", "#define FXSTRIP_YTIE      0.125f", "#define FXSTRIP_YTIE      0.0625f"),
    ("M18 shortest fan 1 triangle", "#define FXSTRIP_EXACT_MIN 2", "#define FXSTRIP_EXACT_MIN 1"),
    ("M19 old values change meaning (2 -> exact)", "      m = fxstrip_mode(e, &k);\n      sel = m ? FXSTRIP_SEL_OLD : FXSTRIP_SEL_OFF;",
     "      m = fxstrip_mode(e, &k);\n      sel = m ? FXSTRIP_SEL_EXACT : FXSTRIP_SEL_OFF;"),
    ("M20 list runs unbounded", "|| 3 * (runs[nr - 1].count + 1) > max_count) {", ") {"),
    ("M21 the area test passes everything (sign kept)", "   return area > tol ? 1 : area < -tol ? -1 : 0;\n}",
     "   return area >= 0.0f ? 1 : -1;\n}"),
    # [xstrips2] the cull rule
    ("M22 no cull check", "if (fxstrip_culled(s0, cull) || fxstrip_culled(sk, cull)) {", "if (0) {"),
    ("M23 the first triangle's cull not checked", "if (fxstrip_culled(s0, cull) || fxstrip_culled(sk, cull)) {",
     "if (fxstrip_culled(sk, cull)) {"),
    ("M24 only the first triangle's cull checked", "if (fxstrip_culled(s0, cull) || fxstrip_culled(sk, cull)) {",
     "if (fxstrip_culled(s0, cull)) {"),
    ("M25 the cull sign inverted",
     "return (cull == FXSTRIP_CULL_NEGATIVE && s < 0) || (cull == FXSTRIP_CULL_POSITIVE && s > 0);",
     "return (cull == FXSTRIP_CULL_NEGATIVE && s > 0) || (cull == FXSTRIP_CULL_POSITIVE && s < 0);"),
    ("M26 the cull modes swapped",
     "#define FXSTRIP_CULL_NEGATIVE 1   /* GR_CULL_NEGATIVE: Glide drops a negative area */\n"
     "#define FXSTRIP_CULL_POSITIVE 2",
     "#define FXSTRIP_CULL_NEGATIVE 2   /* GR_CULL_NEGATIVE: Glide drops a negative area */\n"
     "#define FXSTRIP_CULL_POSITIVE 1"),
    ("M27 the area loses its sign (xstrips1's 1/0)", "   return area > tol ? 1 : area < -tol ? -1 : 0;\n}",
     "   return area > tol || area < -tol;\n}"),
    ("M28 the cull refusals not counted", "               (*culls)++;", "               (void) culls;"),
    # [xstrips3] the relative margin (the review's minor 3: it survived 13/13)
    ("M29 no relative margin (norel)", "       + 8.0f * FXSTRIP_SNAP * FXSTRIP_SNAP\n       + FXSTRIP_AREA_REL * (fxstrip_absf(p) + fxstrip_absf(q));",
     "       + 8.0f * FXSTRIP_SNAP * FXSTRIP_SNAP;"),
    ("M30 the relative margin halved", "#define FXSTRIP_AREA_REL  (1.0f / 65536.0f)", "#define FXSTRIP_AREA_REL  (1.0f / 131072.0f)"),
    ("M31 the relative margin on one product", "+ FXSTRIP_AREA_REL * (fxstrip_absf(p) + fxstrip_absf(q));",
     "+ FXSTRIP_AREA_REL * fxstrip_absf(p);"),
]

OUT.mkdir(parents=True, exist_ok=True)
rows, killed = [], 0
for name, old, new in MUTANTS:
    n = PIN.count(old)
    if n != 1:
        rows.append((name, f"NOT APPLIED (pattern found {n} times)"))
        continue
    d = OUT / name.split()[0]
    if d.exists():
        shutil.rmtree(d)
    d.mkdir()
    (d / "fxstrip_exact_pin.h").write_text(PIN.replace(old, new), encoding="latin-1")
    (d / "test_icd_xstrips.c").write_text(TEST, encoding="latin-1")
    b = subprocess.run(["gcc", "-std=c11", "-O0", "-g", "-Wall", "-I", str(REPO / "tests/native"),
                        "-I", str(REPO / "tests/native/stubs"), str(d / "test_icd_xstrips.c"), "-lm",
                        "-o", str(d / "t")], capture_output=True, text=True)
    if b.returncode != 0:
        rows.append((name, "KILLED (build failed)")); killed += 1
        continue
    try:
        r = subprocess.run([str(d / "t")], capture_output=True, text=True, timeout=300)
        rc, out = r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        rc, out = -9, "TIMEOUT"
    (d / "run.log").write_text(out)
    fails = [ln.strip() for ln in out.splitlines() if "[FAIL]" in ln or "FAIL" in ln[:12]]
    summ = [ln for ln in out.splitlines() if ln.startswith("--")]
    if rc != 0:
        killed += 1
        rows.append((name, f"KILLED rc={rc} {summ[-1] if summ else ''}; first failing: "
                           f"{fails[0] if fails else '?'}"))
    else:
        rows.append((name, f"SURVIVED rc=0 {summ[-1] if summ else ''}"))
for name, res in rows:
    print(f"{name}: {res}")
shutil.rmtree(OUT, ignore_errors=True)
survivors = {n.split()[0] for n, r in rows if not r.startswith("KILLED")}
print(f"== {killed} of {len(MUTANTS)} mutants killed =="
      + ("" if survivors == KNOWN_SURVIVORS else
         f"  !!! the survivors are {sorted(survivors)}, not the known {sorted(KNOWN_SURVIVORS)}"))
sys.exit(0 if survivors == KNOWN_SURVIVORS else 1)
