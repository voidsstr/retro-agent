"""Mutation check of tests/native/test_icd_nv10_spec.c (ICD 0.1.107-nv10, stage S4, 2026-12-23) against
the code it guards, fxnvspec.h: each mutant is the pin (tests/native/fxnvspec_pin.h, byte-equal to the
fork's fxnvspec.h at 97ad2f9) with ONE change, compiled with the test exactly as run_all.sh compiles a
native test (gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs ... -lm) from a directory
of its own that holds the test file and the mutated pin (a quoted include is looked up beside the file
first, so the mutated pin shadows tests/native's; the fork clone the test would prefer is not reachable
from there, so the pin is what it reads). A mutant is killed when the binary exits non-zero; the TESTs
that failed are named. Every TEST must be killed by at least one mutant.
Usage: python3 native_mutants_s4.py <scratch dir>"""
import os, re, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
NAT = f"{WT}/tests/native"
OUT = sys.argv[1]
PIN = open(f"{NAT}/fxnvspec_pin.h", encoding="latin-1").read()
M = [
 ("N1", "R_c = tan(c), not tan(min(c + 3, 80)) (the table's half-width 3 degrees short)",
  "   double a = fxnvs_lobe_deg(lobe) + 3.0;", "   double a = fxnvs_lobe_deg(lobe) + 0.0;"),
 ("N2", "the outer ring not zeroed",
  "         if (i == 0 || j == 0 || i == n - 1 || j == n - 1) {", "         if (0) {"),
 ("N3", "texel centres at i 2R/n - R (no half texel) in u",
  "      const double u = ((double) i + 0.5) * step - R;", "      const double u = ((double) i) * step - R;"),
 ("N4", "the table truncated, not rounded",
  "         t = 255.0 * fxnvs_fc_cos(lobe, 1.0 / sqrt(1.0 + u * u + v * v)) + 0.5;",
  "         t = 255.0 * fxnvs_fc_cos(lobe, 1.0 / sqrt(1.0 + u * u + v * v));"),
 ("N5", "every lobe 64 x 64 (60 and 75 need 128)", "   return lobe < 2 ? 64 : 128;", "   return 64;"),
 ("N6", "f_c not stretched to its cut-off (every lobe the 31.4-degree curve)",
  "   return fxnvs_f(cos(th * FXNVS_F_CUT / c * (FXNVS_PI / 180.0)));",
  "   return fxnvs_f(cos(th * (FXNVS_PI / 180.0)));"),
 ("N7", "f: p, not p's positive part squared", "   q = 2.0 * p * p - 1.0;", "   q = 2.0 * p - 1.0;"),
 ("N8", "s = Hx k + Hz (not Hz / 2)", "   out[0] = h[0] * k + h[2] * 0.5f;", "   out[0] = h[0] * k + h[2];"),
 ("N9", "q = 1 (not projective)", "   out[3] = h[2];", "   out[3] = 1.0f;"),
 ("N10", "the zero corner with q = 0", "   out[2] = 0.0f;\n   out[3] = 1.0f;\n}", "   out[2] = 0.0f;\n   out[3] = 0.0f;\n}"),
 ("N11", "k = 1 / R (not 1 / (2R))", "   return (float) (1.0 / (2.0 * fxnvs_R(lobe)));",
  "   return (float) (1.0 / fxnvs_R(lobe));"),
 ("N12", "a P4 that writes R, G or B drawn with the lobe (no !rgb)",
  "       && in->kind == FXNVM_SPEC && !in->rgb) {", "       && in->kind == FXNVM_SPEC) {"),
 ("N13", "P4 drawn with the lobe whatever its units (no FXNVM_WHY_S2)",
  "   if (p4 == FXNVS_P4_FLAT && in->cmbext && in->why == FXNVM_WHY_S2",
  "   if (p4 == FXNVS_P4_FLAT && in->cmbext"),
 ("N14", "P4 drawn with the lobe with no combine extension",
  "   if (p4 == FXNVS_P4_FLAT && in->cmbext && in->why == FXNVM_WHY_S2",
  "   if (p4 == FXNVS_P4_FLAT && in->why == FXNVM_WHY_S2"),
 ("N15", "P4's vertices carry both units", "   return st == FXNVS_ST_NV_SPEC ? (enabled & 2u) : fxnvh_emit_units(st, enabled);",
  "   return st == FXNVS_ST_NV_SPEC ? enabled : fxnvh_emit_units(st, enabled);"),
 ("N16", "P4's program P3/P5's (modulate) - not P1's with the lobe",
  "      return fxnvh_program(FXNVH_ST_NV_FALLOFF, FXNVM_V_NONE, 0, p);",
  "      return fxnvh_program(FXNVH_ST_NV_COLOR, FXNVM_V_MODULATE, 0, p);"),
 ("N17", "P4's state not an NV state", "   return st == FXNVS_ST_NV_SPEC || fxnvh_is_nv(st);", "   return fxnvh_is_nv(st);"),
 ("N18", "P4's state named spec", '   return st == FXNVS_ST_NV_SPEC ? "p4" : fxnvh_state_name(st);',
  '   return st == FXNVS_ST_NV_SPEC ? "spec" : fxnvh_state_name(st);'),
 ("N19", "the 75-degree lobe at 70", "   return lobe == 0 ? 31.4 : lobe == 1 ? 45.0 : lobe == 2 ? 60.0 : 75.0;",
  "   return lobe == 0 ? 31.4 : lobe == 1 ? 45.0 : lobe == 2 ? 60.0 : 70.0;"),
 ("N20", "a fallback reason unnamed", '   case FXNVS_FB_SIZE:    return "fewer than 3 coordinates";\n', ""),
 ("N21", "P4 drawn with the lobe in every mode (no p4 == FLAT)",
  "   if (p4 == FXNVS_P4_FLAT && in->cmbext", "   if (in->cmbext"),
 ("N22", "the state number 10 moved to 11", "#define FXNVS_ST_NV_SPEC 10", "#define FXNVS_ST_NV_SPEC 11"),
 # N2 is EQUIVALENT: the formula already gives 0 on the outer ring of every lobe (the ring's
 # nearest texel centre is beyond the cut-off: 33.98 > 31.4, 47.55 > 45, 62.82 > 60, 77.91 >
 # 75 degrees), so the explicit zero changes no byte. N23 writes something else there instead.
 ("N23", "the outer ring 255, not 0", "            out[j * n + i] = 0;\n            continue;",
  "            out[j * n + i] = 255;\n            continue;"),
]
TESTS = ["header_under_test", "the_lobes_and_their_sizes", "the_tables", "t_bilinear_error",
         "t_coordinates", "t_state_units_program", "t_end_to_end_against_nvref",
         "t_perspective_interpolation"]


def build_run(d, pin):
    os.makedirs(d, exist_ok=True)
    shutil.copy(f"{NAT}/test_icd_nv10_spec.c", d)
    open(f"{d}/fxnvspec_pin.h", "w", encoding="latin-1").write(pin)
    b = subprocess.run(["gcc", "-std=c11", "-O0", "-g", "-Wall", "-I", NAT, "-I", f"{NAT}/stubs",
                        f"{d}/test_icd_nv10_spec.c", "-lm", "-o", f"{d}/t"],
                       capture_output=True, text=True, cwd=WT)
    if b.returncode:
        return None, "BUILD FAILED: " + (b.stderr.strip().splitlines() or ["?"])[0][:200], b.stderr.count("warning:")
    r = subprocess.run([f"{d}/t"], capture_output=True, text=True, timeout=600, cwd=d)
    out = r.stdout + r.stderr
    failed = [t for t in TESTS if re.search(r"\[FAIL\] %s\b" % t, out)]
    return r.returncode, out, failed if failed else b.stderr.count("warning:")


rc, out, w = build_run(f"{OUT}/N0", PIN)
print(f"N0 control: the pin unmutated: rc {rc}; {'8/8 tests passed' if '8/8 tests passed' in out else 'NOT 8/8'}; "
      f"header {re.search(r'header: (.*)', out).group(1)}; warnings {w}")
assert rc == 0 and "8/8 tests passed" in out and "pinned copy" in out and w == 0
killed_by = {t: [] for t in TESTS}
nk = 0
for mid, desc, old, new in M:
    if PIN.count(old) != 1:
        print(f"{mid} {desc}: SETUP ERROR - pattern found {PIN.count(old)} times")
        continue
    rc, out, failed = build_run(f"{OUT}/{mid}", PIN.replace(old, new))
    if rc is None:
        print(f"{mid} {desc}: KILLED at compile time ({out})")
        nk += 1
        continue
    if rc:
        nk += 1
        first = [ln.strip() for ln in out.splitlines() if "FAIL" in ln or "CHECK" in ln][:2]
        print(f"{mid} {desc}: KILLED (rc {rc}; {', '.join(failed) or '?'}; first: {first[0][:200] if first else '-'})")
        for t in failed:
            killed_by[t].append(mid)
    else:
        print(f"{mid} {desc}: SURVIVED")
print(f"TOTAL {len(M)} mutants: {nk} killed, {len(M) - nk} survived")
for t in TESTS:
    print(f"  {t}: killed by {', '.join(killed_by[t]) or 'NONE'}")
bad = [t for t in TESTS if not killed_by[t]]
print("every TEST killed by at least one mutant" if not bad else f"NOT KILLED: {bad}")
sys.exit(1 if bad else 0)
