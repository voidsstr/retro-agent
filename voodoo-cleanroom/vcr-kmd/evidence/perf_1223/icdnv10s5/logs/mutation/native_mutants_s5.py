"""Mutation check of tests/native/test_icd_nv10_ratio.c (ICD 0.1.107-nv10s5, stage S5 and its review,
2026-12-24) against the code it guards, fxnvratio.h: each mutant is the pin (tests/native/fxnvratio_pin.h,
byte-equal to the fork's fxnvratio.h at the review's 30e2152) with ONE change, compiled with the test exactly as
run_all.sh compiles a native test (gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs
... -lm) from a directory of its own that holds the test file and the mutated pin (a quoted include
is looked up beside the file first, so the mutated pin shadows tests/native's; the fork clone the
test would prefer is not reachable from there, nor from this worktree's tests/native, so the pin is
what it reads - the control's header line says so). A mutant is killed when the binary exits
non-zero; the TESTs that failed are named. Every TEST must be killed by at least one mutant.
The first run (N1-N47) left N39 and N40 alive (45 of 47 killed): the tests checked H0 and the
spread pass with unit-length H only. h0_samples_indices_not_slots and
the_spread_pass_sees_every_referenced_vertex gained long-H cases (H0 the mean of DIRECTIONS; the
coherence and cull tests scaled by |H|^2), N48 was added for the cull test's length; that run
(48 of 48 killed, 22 tests) is native_mutants_s5_5f1b383.txt.
THE REVIEW (30e2152): the class tables became 256 x 256 over a per-class half-width (finding 1) and
the test gained the_class_tables_resolve_their_peaks and the_cull_against_doom3s_cube (finding 2:
the cull's margin against a 32 x 32 model of DOOM 3's cube read GL's way). N21, N22, N23 and N46
are rewritten for the new code (the same regressions); N49-N56 are new: the table side back to
the design's 64 (5f1b383's) and to 128, the cull's margin 1.0 (the review's Mb2, which 5f1b383's
tests caught only by constant pins) and 1.25 (the largest margin the cube sweep sees light a
culled pair), one mirror image of the octant not written, class 1's half-width back to tan 80,
class 0's cut below its lobe's reach (tan 45), and the widest half-width tan 75. This file's
output is native_mutants_s5.txt.
Usage: python3 native_mutants_s5.py <scratch dir>"""
import os, re, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/nv10s5"
NAT = f"{WT}/tests/native"
OUT = sys.argv[1]
PIN = open(f"{NAT}/fxnvratio_pin.h", encoding="latin-1").read()
M = [
 ("N1", "H0 sampled over the slots [0, count), not through the index list (the old fxd3_mean_dir way)",
  "      const unsigned int v = idx ? fxnvr_index(idx, tsize, p) : p;",
  "      const unsigned int v = p;"),
 ("N2", "the spread pass over the first 32 referenced slots only (the samples' reach)",
  "   for (i = 0; i < span && (a || b); i++) {",
  "   for (i = 0; i < span && i < FXNVR_SAMPLES && (a || b); i++) {"),
 ("N3", "the cull's margin 0 (t = theta0 - beta - 31.4)",
  "   const double t = theta0 - beta - (FXNVS_F_CUT + FXNVR_CULL_MARGIN);",
  "   const double t = theta0 - beta - FXNVS_F_CUT;"),
 ("N4", "no x4 rule: beyond the x2 lobes always the effective lobe",
  "   if (fxnvr_deg(h0z) <= FXNVR_FAR_DEG) {", "   if (0) {"),
 ("N5", "the 75-degree lobe at x2, not x4 (the old value: G clipped at 2 at 70 degrees)",
  "      *shift = 4;\n", "      *shift = 2;\n"),
 ("N6", "G's six bits truncated, not rounded (G = 1 at x2 would be 0x7c, not 0x80)",
  "   const double t = 63.0 * G / (double) shift + 0.5;",
  "   const double t = 63.0 * G / (double) shift;"),
 ("N7", "the board's read-back without the replicated low bits (G = 1 reads 128, not 130)",
  "   return (v6 << 2) | (v6 >> 4);", "   return v6 << 2;"),
 ("N8", "no 1/16 floor under the denominator (G = f / f_c however small f_c is)",
  "      double G = den >= FXNVR_DENOM_MIN ? fxnvs_f(x) / den : 1.0;",
  "      double G = den > 0.0 ? fxnvs_f(x) / den : 1.0;"),
 ("N9", "the G table's key without its shift",
  "   return FXNVH_PAL_SPEC | ((unsigned int) lobe << 4) | (unsigned int) shift;",
  "   return FXNVH_PAL_SPEC | ((unsigned int) lobe << 4);"),
 ("N10", "the G keep ignores the source table's generation",
  "   return inhw && hwkey == key && hwsrc == src && hwgen == gen",
  "   return inhw && hwkey == key && hwsrc == src"),
 ("N11", "the ratio program shifted x2 at shift 4 too",
  "   p->dn_a.shift = (unsigned char) (shift == 4 ? 2 : 1);", "   p->dn_a.shift = 1;"),
 ("N12", "beta_max without the length widening (a long entry lights beyond its own tilt + 31.4)",
  "      if (a > a1)\n         t += a - a1;\n", ""),
 ("N13", "beta_max counts an entry too short to light anything (the null normal's 54.7 degrees)",
  "      if (a < 0.0)\n         continue;\n", ""),
 ("N14", "beta_max skips index 255 by number (design 3.5's rule: a map whose own palette holds a real "
         "normal there)", "      if (!used[k])\n         continue;",
  "      if (!used[k] || k == FXNVR_NULL_INDEX)\n         continue;"),
 ("N15", "E(0) of a map counts index 255", "      if (!hist[k] || k == FXNVR_NULL_INDEX)",
  "      if (!hist[k])"),
 ("N16", "_flat's blue with no tolerance", "       && b >= 255 - FXNVR_FLAT_TOL;", "       && b >= 255;"),
 ("N17", "a texel's tilt from its y, not its z", "   return l > 0.0 ? fxnvr_deg(z / l) : 180.0;",
  "   return l > 0.0 ? fxnvr_deg(y / l) : 180.0;"),
 ("N18", "the classes' medians 5 degrees apart (5, 10, 15, 20)",
  "   return 10.0 * (double) (c + 1);", "   return 5.0 * (double) (c + 1);"),
 ("N19", "the law's mass from 70 degrees on dropped (f(cos 70) = 0: E(0) the same, the curve not)",
  "   w[FXNVR_NBETA] = exp(-FXNVR_TILT_CAP * FXNVR_TILT_CAP * a);", "   w[FXNVR_NBETA] = 0.0;"),
 ("N20", "the curve read at its point below, not interpolated",
  "   return curve[i] + (g - (double) i) * (curve[i + 1] - curve[i]);", "   return curve[i];"),
 ("N21", "every class table over tan 80 (5f1b383's one half-width, at 256 x 256)",
  "   return c == 0 ? 52.0 : c == 1 ? 73.5 : FXNVR_EFF_DEG;", "   return FXNVR_EFF_DEG;"),
 ("N22", "a class's k = 1 / R_c, not 1 / (2 R_c)",
  "   return (float) (1.0 / (2.0 * fxnvr_R_cls(c)));", "   return (float) (1.0 / fxnvr_R_cls(c));"),
 ("N23", "the class tables' texel centres with no half texel in u",
  "         const double u = ((double) i + 0.5) * step - R;\n         unsigned char x = 0;",
  "         const double u = ((double) i) * step - R;\n         unsigned char x = 0;"),
 ("N24", "the decision never culls", "   if (an->cull) {\n      d->map = FXNVR_MAP_CULL;",
  "   if (0) {\n      d->map = FXNVR_MAP_CULL;"),
 ("N25", "an unpaletted map takes the paletted class it was handed",
  "      d->cls = FXNVR_CLASS_UNPAL;", "      d->cls = cls;"),
 ("N26", "a one-TMU board given the ratio", "   if (!two) {", "   if (0) {"),
 ("N27", "an incoherent draw given the ratio", "   if (!an->nsamp || !an->coherent) {",
  "   if (!an->nsamp) {"),
 ("N28", "the partner key ignores the count", "\n       && a->count == b->count;", ";"),
 ("N29", "a COLOR run with no recorded call skipped while armed",
  "   return s->armed && k && fxnvr_key_eq(&s->key, k);",
  "   return s->armed && (!k || fxnvr_key_eq(&s->key, k));"),
 ("N30", "the skip ended by any run that writes alpha, the culled P4 too",
  "   if (s->armed && !culled && !skipped && alpha_writes)",
  "   if (s->armed && !skipped && alpha_writes)"),
 ("N31", "a zero-length H is OK", "   return tiny == 3 ? FXNVR_H_ZERO : FXNVR_H_OK;",
  "   return FXNVR_H_OK;"),
 ("N32", "Inf and huge H not bad (NaN only)", "      if (m >= 0x5d800000u)", "      if (m > 0x7f800000u)"),
 ("N33", "a 2-byte index list read as 4-byte", "   if (tsize == 2) {", "   if (tsize == 3) {"),
 ("N34", "the range's high end never moves", "      if (v > b)\n         b = v;\n", ""),
 ("N35", "the mask counts a vertex at each reference", "      if (!mask[k]) {", "      if (1) {"),
 ("N36", "the ratio mode draws P4 by S1's zero rule (S4's rule)",
  "   return (m == FXNVR_MODE_FLAT || m == FXNVR_MODE_RATIO) ? FXNVS_P4_FLAT : FXNVS_P4_ZERO;",
  "   return m == FXNVR_MODE_FLAT ? FXNVS_P4_FLAT : FXNVS_P4_ZERO;"),
 ("N37", "H0 from 16 samples", "#define FXNVR_SAMPLES    32 ", "#define FXNVR_SAMPLES    16 "),
 ("N38", "the lobes tried from the widest", "   for (l = 0; l < FXNVS_NLOBES; l++)\n      if (fxnvs_fc_cos(l, h0z) >= 0.5) {",
  "   for (l = FXNVS_NLOBES - 1; l >= 0; l--)\n      if (fxnvs_fc_cos(l, h0z) >= 0.5) {"),
 ("N39", "H0 the plain sum of the samples (a long H weighs more)",
  "      sx += x * r;\n      sy += y * r;\n      sz += z * r;", "      sx += x;\n      sy += y;\n      sz += z;"),
 ("N40", "the spread pass's coherence test without H's length",
  "      if (!(d >= 0.0f && d * d >= c2a * l2))\n         a = 0;",
  "      if (!(d >= 0.0f && d * d >= c2a))\n         a = 0;"),
 ("N41", "the cull test made when none was asked (c2b < 0 passes every H)",
  "   int a = 1, b = c2b >= 0.0f, z = 0;", "   int a = 1, b = 1, z = 0;"),
 ("N42", "a run with no readable call culled", "   an.theta0 = 180.0;\n   fxnvr_decide(src, 0, zero, &an, cls, d);",
  "   an.theta0 = 180.0;\n   an.cull = 1;\n   fxnvr_decide(src, 0, zero, &an, cls, d);"),
 ("N43", "the light-angle without the cube's longest H",
  "   const double c = FXNVR_XCUT / (l * FXNVR_HLEN);", "   const double c = FXNVR_XCUT / l;"),
 ("N44", "the cull's t not capped at 89 (a cone of 90 or more is not convex)",
  "   return t > FXNVR_CULL_MAX ? FXNVR_CULL_MAX : t;", "   return t;"),
 ("N45", "a map's class the one whose E(0) is FARTHEST from the map's",
  "      const double d = fabs(e0 - fxnvr_class_e0(c));",
  "      const double d = -fabs(e0 - fxnvr_class_e0(c));"),
 ("N46", "the class tables' outer ring 255, not 0",
  "         unsigned char x = 0;      /* i = 0", "         unsigned char x = 255;      /* i = 0"),
 ("N48", "the spread pass's cull test without H's length",
  "      if (b && !(d >= 0.0f && d * d >= c2b * l2))\n         b = 0;",
  "      if (b && !(d >= 0.0f && d * d >= c2b))\n         b = 0;"),
 ("N47", "the G table's byte in the alpha channel only",
  "      out[k] = (unsigned int) fxnvr_g_byte(G, shift) * 0x01010101u;",
  "      out[k] = (unsigned int) fxnvr_g_byte(G, shift) << 24;"),
 ("N49", "a class table 64 x 64 (the design's side: 5f1b383's tables, over the per-class half-widths)",
  "#define FXNVR_CLASS_SIZE  256 ", "#define FXNVR_CLASS_SIZE  64 "),
 ("N50", "a class table 128 x 128", "#define FXNVR_CLASS_SIZE  256 ", "#define FXNVR_CLASS_SIZE  128 "),
 ("N51", "the cull's margin 1 degree (the review's Mb2)",
  "#define FXNVR_CULL_MARGIN 2.0 ", "#define FXNVR_CULL_MARGIN 1.0 "),
 ("N52", "the cull's margin 1.25 degrees (the largest the cube sweep sees light a culled pair)",
  "#define FXNVR_CULL_MARGIN 2.0 ", "#define FXNVR_CULL_MARGIN 1.25 "),
 ("N53", "one of the octant's eight mirror images not written (row m - j, column m - i)",
  "         out[(m - j) * n + (m - i)] = out[(m - i) * n + (m - j)] = x;",
  "         out[(m - i) * n + (m - j)] = x;"),
 ("N54", "class 1's half-width back to tan 80 (its 5f1b383 value)",
  "   return c == 0 ? 52.0 : c == 1 ? 73.5 : FXNVR_EFF_DEG;",
  "   return c == 0 ? 52.0 : c == 1 ? 80.0 : FXNVR_EFF_DEG;"),
 ("N55", "class 0's table cut at 45 degrees (its 255 E is 0.5 or more to 49)",
  "   return c == 0 ? 52.0 : c == 1 ? 73.5 : FXNVR_EFF_DEG;",
  "   return c == 0 ? 45.0 : c == 1 ? 73.5 : FXNVR_EFF_DEG;"),
 ("N56", "the widest half-width tan 75 (classes 2 and 3 cut where their E is still lit)",
  "#define FXNVR_EFF_DEG     80.0 ", "#define FXNVR_EFF_DEG     75.0 "),
]
TESTS = ["header_under_test", "the_p4_rule", "the_h_classes", "the_index_list",
         "h0_samples_indices_not_slots", "the_spread_pass_sees_every_referenced_vertex",
         "the_culls_angle", "the_lobe_pick", "the_g_bytes", "the_g_table_against_the_oracle",
         "the_g_key_and_keep", "the_ratio_program", "beta_max", "map_e0_flat_and_tilt",
         "the_effective_classes", "the_class_tables_resolve_their_peaks",
         "the_cull_never_fires_where_nvref_lights", "the_cull_against_doom3s_cube",
         "an_unpaletted_map_is_never_culled", "the_decision", "the_analysis", "end_to_end_ratio",
         "end_to_end_effective", "the_partner_skip"]
NT = len(TESTS)


def build_run(d, pin):
    os.makedirs(d, exist_ok=True)
    shutil.copy(f"{NAT}/test_icd_nv10_ratio.c", d)
    open(f"{d}/fxnvratio_pin.h", "w", encoding="latin-1").write(pin)
    b = subprocess.run(["gcc", "-std=c11", "-O0", "-g", "-Wall", "-I", NAT, "-I", f"{NAT}/stubs",
                        f"{d}/test_icd_nv10_ratio.c", "-lm", "-o", f"{d}/t"],
                       capture_output=True, text=True, cwd=WT)
    if b.returncode:
        return None, "BUILD FAILED: " + (b.stderr.strip().splitlines() or ["?"])[0][:200], b.stderr.count("warning:")
    try:
        r = subprocess.run([f"{d}/t"], capture_output=True, text=True, timeout=600, cwd=d)
    except subprocess.TimeoutExpired:
        return 124, "TIMED OUT after 600 s", []
    out = r.stdout + r.stderr
    failed = [t for t in TESTS if re.search(r"\[FAIL\] %s\b" % t, out)]
    if r.returncode < 0:
        # a crash: the TEST that was running is the one after the last line it finished
        done = re.findall(r"\[(?: ok |FAIL)\] (\w+)", out)
        crashed = TESTS[len(done)] if len(done) < len(TESTS) else "?"
        failed = failed + [crashed]
        out = f"signal {-r.returncode} in {crashed}\n" + out
    return r.returncode, out, failed


rc, out, failed0 = build_run(f"{OUT}/N0", PIN)
w = subprocess.run(["gcc", "-std=c11", "-O0", "-g", "-Wall", "-I", NAT, "-I", f"{NAT}/stubs",
                    f"{OUT}/N0/test_icd_nv10_ratio.c", "-lm", "-o", f"{OUT}/N0/t"],
                   capture_output=True, text=True, cwd=WT).stderr.count("warning:")
ok = f"{NT}/{NT} tests passed"
print(f"N0 control: the pin unmutated: rc {rc}; {ok if ok in out else 'NOT ' + ok}; "
      f"header {re.search(r'header: (.*)', out).group(1)}; warnings {w}")
assert rc == 0 and ok in out and "pinned copy" in out and w == 0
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
        first = [ln.strip() for ln in out.splitlines() if "FAIL" in ln or ln.startswith("signal")][:1]
        print(f"{mid} {desc}: KILLED (rc {rc}; {', '.join(failed) or '?'}; first: {first[0][:220] if first else out[:120]})")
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
