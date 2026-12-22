#!/usr/bin/env python3
"""Reviewer's own mutants of fxnv10_pin.h against tests/native/test_icd_nv10_state.c.
Each mutant: a copy of the pin with ONE text substitution, compiled exactly as run_all.sh does
(gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs ... -lm) from a scratch dir so
the true-source include cannot resolve and the quoted "fxnv10_pin.h" finds the mutant."""
import os, shutil, subprocess, sys
ROOT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
NAT = ROOT + "/tests/native"
OUT = sys.argv[1]
PIN = open(NAT + "/fxnv10_pin.h").read()
TEST = open(NAT + "/test_icd_nv10_state.c").read()

MUTANTS = [
 ("R1 init: colour-sum clamp TRUE (the spec's table)",
  "   s->colorSumClamp = 0u;\n", "   s->colorSumClamp = 1u;\n"),
 ("R2 FOG+ALPHA rejected on the RGB portion only",
  "   if (input == FXNV_GL_FOG && usage == FXNV_GL_ALPHA)\n",
  "   if (po == 0 && input == FXNV_GL_FOG && usage == FXNV_GL_ALPHA)\n"),
 ("R3 muxSum stored raw (not normalised to 1)",
  "mux = muxSum ? 1u : 0u;", "mux = (unsigned int) muxSum;"),
 ("R4 cdDot stored raw (not normalised to 1)",
  "cdd = cdDot ? 1u : 0u,", "cdd = (unsigned int) cdDot,"),
 ("R5 glGet COLOR_SUM_CLAMP answers the enable",
  "      out[0] = s->colorSumClamp ? 1.0f : 0.0f;\n", "      out[0] = s->enabled ? 1.0f : 0.0f;\n"),
 ("R6 restore keeps the current enable (TEXTURE_BIT pop loses it)",
  "      *s = *saved;\n      s->serial = serial + 1u;\n",
  "      { unsigned int en = s->enabled; *s = *saved; s->enabled = en; }\n      s->serial = serial + 1u;\n"),
 ("R7 final G may take SPARE0_PLUS_SECONDARY (E,F only)",
  "   if (va >= 4 && product)\n", "   if ((va == 4 || va == 5 || (va == 6 && input == FXNV_E_TIMES_F)) && product)\n"),
 ("R8 final: BLUE usage of a product allowed on G (rule dropped for BLUE only) - control",
  "   if (product && usage == FXNV_GL_ALPHA)\n", "   if (product && usage == FXNV_GL_ALPHA && 1)\n"),
 ("R9 general input: TEXTURE register bound ignores nunits (any TEXTUREi < 8)",
  "   return r >= FXNV_GL_TEXTURE0 && r < FXNV_GL_TEXTURE0 + (unsigned int) (nunits > 0 ? nunits : 0);",
  "   return r >= FXNV_GL_TEXTURE0 && r < FXNV_GL_TEXTURE0 + 8u;"),
 ("R10 scale 4 accepted with bias -1/2",
  "&& (scale == FXNV_SCALE_BY_ONE_HALF || scale == FXNV_SCALE_BY_FOUR))",
  "&& (scale == FXNV_SCALE_BY_ONE_HALF))"),
 ("R11 duplicate check misses cd == sum",
  "|| (cd != FXNV_DISCARD && cd == sum))", ")"),
 ("R12 NUM_GENERAL: float form truncates (2.4 ok, 1.49 ok, 2.5 -> 2 accepted)",
  "   return v >= 0.0f ? (int) (v + 0.5f) : -(int) (-v + 0.5f);",
  "   return v >= 0.0f ? (int) (v) : -(int) (-v);"),
 ("R13 enable: a re-enable bumps the serial",
  "   if (b == s->enabled)\n      return 0;\n", "   if (b == s->enabled && !commit)\n      return 0;\n"),
 ("R14 getter output: SUM_OUTPUT answers cd",
  "   case FXNV_COMBINER_SUM_OUTPUT:     *out = p->sum; return FXNV_OK;",
  "   case FXNV_COMBINER_SUM_OUTPUT:     *out = p->cd; return FXNV_OK;"),
 ("R15 constants: +inf stored as inf (no upper clamp for inf)",
  "   if (u >= 0x3F800000u)      /* 1.0 and above, +infinity */\n      return 1.0f;",
  "   if (u >= 0x3F800000u && u < 0x7F800000u)\n      return 1.0f;"),
 ("R16 the switch: 'on' is not a mode",
  'fxnv10_word(e, "flat") || fxnv10_word(e, "1") || fxnv10_word(e, "on")',
  'fxnv10_word(e, "flat") || fxnv10_word(e, "1")'),
 ("R17 alpha-portion BLUE usage refused",
  "   if (po == 0 && usage == FXNV_GL_BLUE)\n", "   if (usage == FXNV_GL_BLUE)\n"),
 ("R18 final: mapping may be any of the eight",
  "   if (va < 0 || !fxnv_is_input_reg(input, nunits, 1) || !fxnv_is_mapping(mapping, 1)",
  "   if (va < 0 || !fxnv_is_input_reg(input, nunits, 1) || !fxnv_is_mapping(mapping, 0)"),
 ("R19 init: final B = SPARE0 (not SPARE0 + SECONDARY)",
  "   fxnv_set_in(&s->fin[1], FXNV_SPARE0_PLUS_SECONDARY_COLOR, FXNV_UNSIGNED_IDENTITY, FXNV_GL_RGB);",
  "   fxnv_set_in(&s->fin[1], FXNV_SPARE0, FXNV_UNSIGNED_IDENTITY, FXNV_GL_RGB);"),
 ("R20 colour-sum clamp: only exactly 1 is TRUE",
  "      unsigned int b = v[0] != 0.0f ? 1u : 0u;", "      unsigned int b = v[0] == 1.0f ? 1u : 0u;"),
]

os.makedirs(OUT, exist_ok=True)
cc = shutil.which("gcc")
rows = []
def build_run(tag, pin):
    d = os.path.join(OUT, tag)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "fxnv10_pin.h"), "w").write(pin)
    open(os.path.join(d, "test_icd_nv10_state.c"), "w").write(TEST)
    exe = os.path.join(d, "t")
    b = subprocess.run([cc, "-std=c11", "-O0", "-g", "-Wall", "-I", NAT, "-I", NAT + "/stubs",
                        os.path.join(d, "test_icd_nv10_state.c"), "-lm", "-o", exe],
                       capture_output=True, text=True)
    if b.returncode != 0:
        return "BUILD-FAIL", b.stderr[-400:]
    warn = b.stderr.count("warning:")
    r = subprocess.run([exe], capture_output=True, text=True, timeout=60)
    fails = [ln.strip() for ln in (r.stdout + r.stderr).splitlines() if "FAIL" in ln or "fail" in ln.lower()][:6]
    return ("KILLED" if r.returncode != 0 else "SURVIVED") + (f" (warnings {warn})" if warn else ""), "\n      ".join(fails)

st, why = build_run("base", PIN)
print(f"base: {st}")
for i, (name, a, b) in enumerate(MUTANTS, 1):
    n = PIN.count(a)
    if n != 1:
        print(f"{name}: ANCHOR COUNT {n} - not applied")
        continue
    st, why = build_run(f"m{i:02d}", PIN.replace(a, b))
    print(f"{name}: {st}")
    if why:
        print("      " + why)
