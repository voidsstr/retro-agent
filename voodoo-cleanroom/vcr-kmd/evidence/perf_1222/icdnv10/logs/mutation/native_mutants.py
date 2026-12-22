"""Mutation check for tests/native/test_icd_nv10_state.c: each mutant is a copy of
fxnv10_pin.h (== the fork's fxnv10.h at cff1231, after the review fixes) with one plausible bug;
the test is compiled against it exactly as run_all.sh compiles it, in a scratch tree where the
true-source include cannot resolve (so the pin is used) and S0b's nvref.h sits beside it (so the
cross-check runs), and must FAIL. N1-N36 are the first round's (N21 re-anchored on the new
rounding); N37-N54 the review round's, R*/m2* naming the reviewer's mutant each one repeats.
C1 and C2 are controls that must SURVIVE: C1 changes nothing, C2 is equivalent under the core's
ask-then-commit protocol (a commit call is only ever made after an ask call said 'changed')."""
import os, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
OUT = sys.argv[1]
M = [
 ("N1 spec-literal limit (rejects NUM=2)", "if (n < 1 || n > FXNV_MAX_GENERAL)", "if (n < 1 || n >= FXNV_MAX_GENERAL)"),
 ("N2 constants not clamped", "   unsigned int u = fxnv_fbits(v);\n   if (u >= 0x80000000u)", "   unsigned int u = fxnv_fbits(v);\n   (void) u;\n   return v;\n   if (u >= 0x80000000u)"),
 ("N3 pop rewinds the serial", "s->serial = serial + 1u;", "s->serial = saved->serial; (void) serial;"),
 ("N4 FOG with ALPHA usage accepted", "   if (input == FXNV_GL_FOG && usage == FXNV_GL_ALPHA)\n      return FXNV_INVALID_OPERATION;\n", ""),
 ("N5 advertised without DOT3", "return mode != FXNV_OFF && in_scope && cube && dot3;", "return mode != FXNV_OFF && in_scope && cube;"),
 ("N6 fallback bits compared with ==", "if (!fallback || (fallback & render_mode_bit))", "if (!fallback || fallback == render_mode_bit)"),
 ("N7 a constant always 'changes'", "         if (n[k] != c[k])\n            *changed = 1;", "         *changed = 1;"),
 ("N8 final A takes SPARE0_PLUS_SECONDARY", "   if (va == 0 && input == FXNV_SPARE0_PLUS_SECONDARY_COLOR)\n      return FXNV_INVALID_OPERATION;\n", ""),
 ("N9 scale x4 with bias accepted", "&& (scale == FXNV_SCALE_BY_ONE_HALF || scale == FXNV_SCALE_BY_FOUR))", "&& (scale == FXNV_SCALE_BY_ONE_HALF))"),
 ("N10 two DISCARD outputs rejected", "if ((ab != FXNV_DISCARD && (ab == cd || ab == sum)) || (cd != FXNV_DISCARD && cd == sum))", "if (ab == cd || ab == sum || cd == sum)"),
 ("N11 'on' not read", 'else if (fxnv10_word(e, "flat") || fxnv10_word(e, "1") || fxnv10_word(e, "on"))', 'else if (fxnv10_word(e, "flat") || fxnv10_word(e, "1"))'),
 ("N12 exe name split at backslash only", "if (*p == '\\\\' || *p == '/' || *p == ':')", "if (*p == '\\\\')"),
 ("N13 mapping getter returns the usage", "      *out = i->mapping;", "      *out = i->usage;"),
 ("N14 initial B unsigned identity", "fxnv_set_in(&p->in[1], FXNV_GL_ZERO, FXNV_UNSIGNED_INVERT, u);", "fxnv_set_in(&p->in[1], FXNV_GL_ZERO, FXNV_UNSIGNED_IDENTITY, u);"),
 ("N15 enable always changes", "   if (b == s->enabled)\n      return 0;", "   if (0)\n      return 0;"),
 ("N16 TEXTURE<nunits> accepted", "return r >= FXNV_GL_TEXTURE0 && r < FXNV_GL_TEXTURE0 +", "return r >= FXNV_GL_TEXTURE0 && r <= FXNV_GL_TEXTURE0 +"),
 ("N17 installs for flat only", "   return mode != FXNV_OFF;\n}", "   return mode == FXNV_FLAT;\n}"),
 ("N18 dot products on alpha accepted", "   if (po == 1 && (abd || cdd))\n      return FXNV_INVALID_VALUE;\n", ""),
 ("N19 bad general mapping not an enum error", "       || !fxnv_is_mapping(mapping, 0)\n", "\n"),
 ("N20 final takes signed mappings", "!fxnv_is_mapping(mapping, 1)", "!fxnv_is_mapping(mapping, 0)"),
 ("N21 count truncated, not rounded", "   if (v >= 0.0f) {\n      if (v - (float) n >= 0.5f)\n         n++;\n   }\n   else if ((float) n - v >= 0.5f)\n      n--;\n   return n;", "   return n;"),
 ("N22 restore always reports a change", "   if (fxnv_same(s, saved))\n      return 0;", "   if (0)\n      return 0;"),
 ("N23 alpha-only draws dropped too", "return (r || g || b) ? FXNV_S1_DROP : FXNV_S1_ZERO;", "return FXNV_S1_DROP;"),
 ("N24 COLOR_SUM_CLAMP always 'changes'", "*changed = b != s->colorSumClamp;", "*changed = 1;"),
 ("N25 NUM always 'changes'", "*changed = n != s->numGeneral;", "*changed = 1;"),
 ("N26 MAX reads NUM", "out[0] = (float) FXNV_MAX_GENERAL;", "out[0] = (float) s->numGeneral;"),
 ("N27 COMBINER2 accepted", "stage < FXNV_COMBINER0 + FXNV_MAX_GENERAL", "stage <= FXNV_COMBINER0 + FXNV_MAX_GENERAL"),
 ("N28 BLUE usage on RGB accepted", "   if (po == 0 && usage == FXNV_GL_BLUE)\n      return FXNV_INVALID_OPERATION;\n", ""),
 ("N29 final G with RGB accepted", "   if (va == 6 && usage == FXNV_GL_RGB)\n      return FXNV_INVALID_OPERATION;\n", ""),
 ("N30 scalar CONSTANT_COLOR accepted", "      if (!vec)\n         return FXNV_INVALID_ENUM;\n", ""),
 ("N31 init resets the serial", "   s->serial = serial;\n}", "   s->serial = 0u; (void) serial;\n}"),
 ("N32 a NaN constant stored as 1", "   if (u > 0x7F800000u)       /* a NaN */\n      return 0.0f;", "   if (u > 0x7F800000u)       /* a NaN */\n      return 1.0f;"),
 ("N33 unknown values not flagged", "   else\n      k = 0;\n", "   else\n      k = 1;\n"),
 ("N34 BLUE usage allowed on final A-F", "   if (va < 6 && usage == FXNV_GL_BLUE)\n      return FXNV_INVALID_OPERATION;\n", ""),
 ("N35 product with ALPHA usage accepted", "   if (product && usage == FXNV_GL_ALPHA)\n      return FXNV_INVALID_OPERATION;\n", ""),
 ("N36 fxnv_same ignores the constants", "   for (n = 0; n < offsetof(struct fxnv_state, serial); n++)", "   for (n = offsetof(struct fxnv_state, stage); n < offsetof(struct fxnv_state, serial); n++)"),
 ("N37 (review F1, R1) the clamp starts FALSE - the reviewed init", "   s->colorSumClamp = 1u;\n", "   s->colorSumClamp = 0u;\n"),
 ("N38 (review F3, R2/m22) FOG+ALPHA refused on the RGB portion only", "   if (input == FXNV_GL_FOG && usage == FXNV_GL_ALPHA)\n", "   if (po == 0 && input == FXNV_GL_FOG && usage == FXNV_GL_ALPHA)\n"),
 ("N39 (review F3, m21) final G may take E_TIMES_F and SPARE0_PLUS_SECONDARY", "   if (va >= 4 && product)\n", "   if ((va == 4 || va == 5) && product)\n"),
 ("N40 (review R7) final G may take SPARE0_PLUS_SECONDARY", "   if (va >= 4 && product)\n", "   if ((va == 4 || va == 5 || (va == 6 && input == FXNV_E_TIMES_F)) && product)\n"),
 ("N41 (review F5, R3) muxSum stored as given", "mux = muxSum ? 1u : 0u;", "mux = (unsigned int) muxSum;"),
 ("N42 (review F5, R4) cdDot stored as given", "cdd = cdDot ? 1u : 0u,", "cdd = (unsigned int) cdDot,"),
 ("N43 (review F5, R5) glGet COLOR_SUM_CLAMP answers the enable", "      out[0] = s->colorSumClamp ? 1.0f : 0.0f;\n", "      out[0] = s->enabled ? 1.0f : 0.0f;\n"),
 ("N44 (review F2, R6) a restore keeps the current enable", "      *s = *saved;\n      s->serial = serial + 1u;\n", "      { unsigned int en = s->enabled; *s = *saved; s->enabled = en; }\n      s->serial = serial + 1u;\n"),
 ("N45 the reviewed rounding, (int) (v + 0.5f)", "   n = (int) v;                 /* towards zero */\n   if (v >= 0.0f) {\n      if (v - (float) n >= 0.5f)\n         n++;\n   }\n   else if ((float) n - v >= 0.5f)\n      n--;\n   return n;", "   n = 0;\n   (void) n;\n   return v >= 0.0f ? (int) (v + 0.5f) : -(int) (-v + 0.5f);"),
 ("N46 a half rounds down", "      if (v - (float) n >= 0.5f)", "      if (v - (float) n > 0.5f)"),
 ("N47 a negative half rounds towards zero", "      n--;\n   return n;", "      n++;\n   return n;"),
 ("N48 (review R20) only exactly 1 is a TRUE clamp", "      unsigned int b = v[0] != 0.0f ? 1u : 0u;", "      unsigned int b = v[0] == 1.0f ? 1u : 0u;"),
 ("N49 (review R11) the duplicate check misses cd == sum", "|| (cd != FXNV_DISCARD && cd == sum))", ")"),
 ("N50 (review R14) the SUM_OUTPUT getter answers cd", "   case FXNV_COMBINER_SUM_OUTPUT:     *out = p->sum; return FXNV_OK;", "   case FXNV_COMBINER_SUM_OUTPUT:     *out = p->cd; return FXNV_OK;"),
 ("N51 (review R15) +inf stored as inf", "   if (u >= 0x3F800000u)      /* 1.0 and above, +infinity */\n      return 1.0f;", "   if (u >= 0x3F800000u && u < 0x7F800000u)\n      return 1.0f;"),
 ("N52 (review R9) the TEXTURE bound ignores the unit count", "   return r >= FXNV_GL_TEXTURE0 && r < FXNV_GL_TEXTURE0 + (unsigned int) (nunits > 0 ? nunits : 0);", "   return r >= FXNV_GL_TEXTURE0 && r < FXNV_GL_TEXTURE0 + 8u;"),
 ("N53 (review R17) BLUE usage refused on the alpha portion too", "   if (po == 0 && usage == FXNV_GL_BLUE)\n", "   if (usage == FXNV_GL_BLUE)\n"),
 ("N54 (review R19) the initial final B is SPARE0", "   fxnv_set_in(&s->fin[1], FXNV_SPARE0_PLUS_SECONDARY_COLOR, FXNV_UNSIGNED_IDENTITY, FXNV_GL_RGB);", "   fxnv_set_in(&s->fin[1], FXNV_SPARE0, FXNV_UNSIGNED_IDENTITY, FXNV_GL_RGB);"),
 ("C1 control (review R8): a no-op edit, must SURVIVE", "   if (product && usage == FXNV_GL_ALPHA)\n", "   if (product && usage == FXNV_GL_ALPHA && 1)\n"),
 ("C2 control (review R13): a re-enable commit bumps the serial - unreachable through ask-then-commit, must SURVIVE", "   if (b == s->enabled)\n      return 0;\n", "   if (b == s->enabled && !commit)\n      return 0;\n"),
]
pin = open(f"{WT}/tests/native/fxnv10_pin.h").read()
src = open(f"{WT}/tests/native/test_icd_nv10_state.c").read()
os.makedirs(OUT, exist_ok=True)
log = []
killed = mutants = controls = controls_ok = 0
for name, old, new in M:
    n = pin.count(old)
    if n != 1:
        log.append(f"{name}: SETUP ERROR - pattern found {n} times")
        continue
    d = os.path.join(OUT, name.split()[0])
    nat = os.path.join(d, "tests", "native")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(nat)
    shutil.copytree(f"{WT}/tests/native/stubs", os.path.join(nat, "stubs"))
    shutil.copy(f"{WT}/tests/native/munit.h", nat)
    if os.path.exists(f"{WT}/tests/native/nvref.h"):      # S0b's: the cross-check runs too
        shutil.copy(f"{WT}/tests/native/nvref.h", nat)
    open(os.path.join(nat, "test_icd_nv10_state.c"), "w").write(src)
    open(os.path.join(nat, "fxnv10_pin.h"), "w").write(pin.replace(old, new))
    exe = os.path.join(d, "t")
    cc = subprocess.run(["gcc", "-std=c11", "-O0", "-g", "-Wall", "-I", nat, "-I", nat + "/stubs",
                         os.path.join(nat, "test_icd_nv10_state.c"), "-lm", "-o", exe],
                        capture_output=True, text=True)
    if cc.returncode:
        log.append(f"{name}: COMPILE ERROR {cc.stderr[:300]}")
        continue
    r = subprocess.run([exe], capture_output=True, text=True, timeout=60)
    out = r.stdout + r.stderr
    assert "pinned copy" in out, "the mutant was not the header under test"
    failed = [ln.split("]")[1].strip() for ln in out.splitlines() if ln.strip().startswith("[FAIL]")]
    st = "KILLED" if r.returncode != 0 else "SURVIVED"
    if name.startswith("C"):
        controls += 1
        controls_ok += r.returncode == 0
    else:
        mutants += 1
        killed += r.returncode != 0
    xc = "cross-check ran" if "nvref.h:" in out else "cross-check NOT RUN"
    log.append(f"{name}: {st} (rc {r.returncode}; {xc}; failing tests: {', '.join(failed) or '-'})")
log.append(f"TOTAL {mutants} mutants, {killed} killed; {controls} controls, {controls_ok} survived as they must")
print("\n".join(log))
