"""Mutation check for tests/native/test_icd_nv10_match.c: each mutant is a copy of
fxnvmatch_pin.h (== the fork's fxnvmatch.h at 883994f) with one plausible bug; the test is
compiled against it exactly as run_all.sh compiles it (gcc -std=c11 -O0 -g -Wall, -I
tests/native -I tests/native/stubs, -lm), in a scratch tree where the true-source include
cannot resolve (so the pin is used) and S0b's nvref.h sits beside it, and must FAIL. M1 is the
design's own old value (the unclamped BUMP_L form); M10 the other one (a cache that misses on
every pass). C1 and C2 are controls that must SURVIVE: C1 changes nothing; C2 drops the colour
mask from key[0], which is EQUIVALENT - the live words already carry it (the final combiner's
A-D are live exactly when R, G or B is written, G exactly when A is, and a live input's word is
never 0), and a kind depends only on those two facts and the live structure. The first round
(2026-12-22) left 14 of 35 mutants alive; the test gained the key check of every live change,
the E_TIMES_F / mux-select / undefined-read cases, a_hash_match_alone_is_no_hit and
the_builder_keeps_what_a_value_can_cross, and M36/M37 were added for the two tests no mutant
had failed (header_under_test, each_claim_equals_nvref_on_random_inputs)."""
import re, os, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
OUT = sys.argv[1]
M = [
 ("M1 the unclamped BUMP_L form (the design's old value): max(0, dot)",
  "      return fxnvm_x_map(a, 0, fxnvm_x_clamp(a, FXNVM_CL_N1, d));\n   case FXNVM_SPEC:",
  "      return fxnvm_x_map(a, 0, d);\n   case FXNVM_SPEC:"),
 ("M2 a stage output not clamped to [-1, 1]",
  "   x = fxnvm_x_clamp(a, FXNVM_CL_N1, x);\n   if (x >= 0)\n      a->outx[st][po][k] = (short) x;",
  "   if (x >= 0)\n      a->outx[st][po][k] = (short) x;"),
 ("M3 a clamp dropped when only the low end is inside",
  "   if (k->lo >= lo && k->hi <= hi)   /* provably inside: the clamp changes nothing */",
  "   if (k->lo >= lo)   /* provably inside: the clamp changes nothing */"),
 ("M4 a dot product's range taken as one product's (no factor 3)",
  "   z = fxnvm_new(a, FXNVM_OP_DOT, 1, 0, 3.0f * lo, 3.0f * hi);",
  "   z = fxnvm_new(a, FXNVM_OP_DOT, 1, 0, lo, hi);"),
 ("M5 UNSIGNED_INVERT without its clamp", "   case 1:  return 1.0f - fxnvm_clampf(e, 0.0f, 1.0f);",
  "   case 1:  return 1.0f - e;"),
 ("M6 the mux's SPARE0-alpha read not live",
  "   if (k == 2 && s->stage[st][po].muxSum)\n      fxnvm_mark_read(s, L, FXNVM_R_SP0, 1, st);",
  "   (void) 0;"),
 ("M8 the key ignores a live colour-sum clamp",
  "          | (L.csc ? 2u | (s->colorSumClamp ? 1u : 0u) : 0u) << 8;",
  "          | (L.csc ? 2u : 0u) << 8;"),
 ("M9 the last decision kept across a colour-mask change",
  "   if (c->lastValid && c->lastState == s && c->lastSerial == s->serial && c->lastMask == mask)",
  "   if (c->lastValid && c->lastState == s && c->lastSerial == s->serial)"),
 ("M10 a cache that never finds an entry (the old value: a serial-keyed cache misses every pass)",
  "      if (j == FXNVM_KEYW)\n         break;", "      (void) 0;"),
 ("M11 BUMP_L/SPEC accept a 2D texture on unit 1 (no unit-1 reason)",
  "      return u1 == FXNVM_T_CUBE ? FXNVM_WHY_S2 : FXNVM_WHY_UNIT1;",
  "      return u1 != FXNVM_T_OFF ? FXNVM_WHY_S2 : FXNVM_WHY_UNIT1;"),
 ("M12 unit 0 not checked", "   if (u0 != FXNVM_T_2D)\n      return FXNVM_WHY_UNIT0;", "   (void) u0;"),
 ("M13 an RGBA mask matched as alpha only",
  "   if (needG == needRGB)   /* both (no form writes both) or no colour at all */",
  "   if (!needG && !needRGB)"),
 ("M14 BLUE on an alpha portion read as the alpha part", "   return usage == FXNV_GL_BLUE ? 0 : 1;",
  "   return 1;"),
 ("M15 the FIRST writer of a register taken, not the last",
  "   for (st = before - 1; st >= 0; st--) {", "   for (st = 0; st < before; st++) {"),
 ("M16 the operands of a product or a sum not sorted",
  "      for (j = i; j > 0 && fxnvm_cmp(a, t[j - 1], v) > 0; j--)",
  "      for (j = i; j > 0 && 0; j--)"),
 ("M17 max(0, v) dropped for a v that may be negative",
  "   if (m == 6 || (m == 0 && k->lo >= 0.0f))   /* signed identity; max(0, v) of v >= 0 */",
  "   if (m == 6 || m == 0)"),
 ("M18 a kind's log name wrong", "   case FXNVM_BUMP_L:  return \"bump_l\";",
  "   case FXNVM_BUMP_L:  return \"bump\";"),
 ("M19 an undefined register read accepted",
  "   if (e < 0 || a->bad || a->undef)\n      return FXNVM_UNKNOWN;",
  "   if (e < 0 || a->bad)\n      return FXNVM_UNKNOWN;"),
 ("M20 COLOR's INVERSE form reads PRIMARY unmapped",
  "        : variant == FXNVM_V_INVERSE ? fxnvm_x_map(a, 1, fxnvm_x_leaf(a, FXNVM_R_PRI, FXNVM_C_RGB))",
  "        : variant == FXNVM_V_INVERSE ? fxnvm_x_leaf(a, FXNVM_R_PRI, FXNVM_C_RGB)"),
 ("M21 SPEC's second step without its bias",
  "      x = fxnvm_x_clamp(a, FXNVM_CL_N1, fxnvm_x_sb(a, 1, 1, fxnvm_x_mul(a, y, y)));",
  "      x = fxnvm_x_clamp(a, FXNVM_CL_N1, fxnvm_x_sb(a, 1, 0, fxnvm_x_mul(a, y, y)));"),
 ("M22 AMB multiplies by TEXTURE1's RGB, not its alpha",
  "      return fxnvm_x_mul(a, x, fxnvm_x_leaf(a, FXNVM_R_TEX0 + 1, FXNVM_C_ALPHA));",
  "      return fxnvm_x_mul(a, x, fxnvm_x_leaf(a, FXNVM_R_TEX0 + 1, FXNVM_C_RGB));"),
 ("M23 FALLOFF reads TEXTURE1's alpha",
  "      return fxnvm_x_leaf(a, FXNVM_R_TEX0, FXNVM_C_ALPHA);\n   case FXNVM_BUMP_L:",
  "      return fxnvm_x_leaf(a, FXNVM_R_TEX0 + 1, FXNVM_C_ALPHA);\n   case FXNVM_BUMP_L:"),
 ("M24 the key holds every stage output, live or dead",
  "         key[w++] = !L.out[st][po][k] ? 0u", "         key[w++] = 0 ? 0u"),
 ("M25 the key holds every general input, live or dead",
  "            key[w++] = L.in[st][po][j] ? fxnvm_in_word(&p->in[j]) : 0u;",
  "            key[w++] = fxnvm_in_word(&p->in[j]);"),
 ("M26 the key leaves out the final combiner's inputs",
  "      key[w++] = L.fin[j] ? fxnvm_in_word(&s->fin[j]) : 0u;", "      key[w++] = 0u;"),
 ("M27 E_TIMES_F does not make E and F live",
  "   if (reg == FXNVM_R_EF) {\n      fxnvm_mark_fin(s, L, 4);\n      fxnvm_mark_fin(s, L, 5);\n   }",
  "   if (reg == FXNVM_R_EF) {\n   }"),
 ("M28 SPARE0_PLUS_SECONDARY ignores the colour-sum clamp",
  "      if (s->colorSumClamp)\n         raw = fxnvm_x_clamp(a, FXNVM_CL_01, raw);", "      (void) 0;"),
 ("M29 the cache replaces entry 0 every time", "      c->next = (c->next + 1) % FXNVM_CACHE;",
  "      c->next = 0;"),
 ("M30 SECONDARY's alpha taken as defined", "   case FXNVM_R_SEC:   /* its alpha is undefined */\n      if (!part)",
  "   case FXNVM_R_SEC:   /* its alpha is undefined */\n      if (1)"),
 ("M31 an alpha portion's BLUE read takes the RGB value",
  "   if (po && !part)\n      raw = fxnvm_x_blue(a, raw);", "   (void) 0;"),
 ("M32 a product with a zero factor not folded",
  "   if (op == FXNVM_OP_MUL && num == 0.0f)\n      return fxnvm_x_num(a, 0.0f);", "   (void) 0;"),
 ("M33 two numbers compared equal whatever their value",
  "   if (p->op == FXNVM_OP_NUM && p->v != q->v)", "   if (0)"),
 ("M34 the final combiner's sum not limited to 1",
  "                                  fxnvm_x_mul(a, fxnvm_x_sub1(a, v[0]), v[2])), v[3]);\n   return fxnvm_x_clamp(a, FXNVM_CL_HI1, x);",
  "                                  fxnvm_x_mul(a, fxnvm_x_sub1(a, v[0]), v[2])), v[3]);\n   return x;"),
 ("M35 a hash collision taken as a match",
  "      if (e->hash != h)\n         continue;", "      if (e->hash == h)\n         break;\n      continue;"),
 ("M36 the cache holds 4 entries (a frame has 7 keys)", "#define FXNVM_CACHE 8", "#define FXNVM_CACHE 4"),
 ("M37 BUMP_L claimed as SPEC", "         if (fxnvm_cmp(a, e, f) == 0)\n            return k;",
  "         if (fxnvm_cmp(a, e, f) == 0)\n            return k == FXNVM_BUMP_L ? FXNVM_SPEC : k;"),
 ("C1 control: a no-op edit, must SURVIVE", "   mask &= 15u;", "   mask &= 15u;\n   mask |= 0u;"),
 ("C2 control: key[0] without the colour mask - equivalent (the live words carry it), must SURVIVE",
  "   key[0] = (mask & 15u) | (unsigned int) s->numGeneral << 4",
  "   key[0] = 0u | (unsigned int) s->numGeneral << 4"),
]
pin = open(f"{WT}/tests/native/fxnvmatch_pin.h").read()
src = open(f"{WT}/tests/native/test_icd_nv10_match.c").read()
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
    for f in ("munit.h", "nvref.h", "fxnv10_pin.h", "fxcube_pin.h"):
        shutil.copy(f"{WT}/tests/native/{f}", nat)
    open(os.path.join(nat, "test_icd_nv10_match.c"), "w").write(src)
    open(os.path.join(nat, "fxnvmatch_pin.h"), "w").write(pin.replace(old, new))
    exe = os.path.join(d, "t")
    cc = subprocess.run(["gcc", "-std=c11", "-O0", "-g", "-Wall", "-I", nat, "-I", nat + "/stubs",
                         os.path.join(nat, "test_icd_nv10_match.c"), "-lm", "-o", exe],
                        capture_output=True, text=True)
    if cc.returncode:
        log.append(f"{name}: COMPILE ERROR {cc.stderr[:300]}")
        continue
    warn = "; compiler warnings" if cc.stderr.strip() else ""
    r = subprocess.run([exe], capture_output=True, text=True, timeout=600)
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
    log.append(f"{name}: {st} (rc {r.returncode}{warn}; failing tests: {', '.join(failed) or '-'})")
    shutil.rmtree(d)
log.append(f"TOTAL {mutants} mutants, {killed} killed; {controls} controls, {controls_ok} survived as they must")
# every test function of the file must fail under at least one mutant (none may only ever pass)
tests = re.findall(r"^\s*RUN\((\w+)\);", src, re.M)
by = {t: [] for t in tests}
for ln in log:
    m = re.match(r"(\S+) .*: KILLED .*failing tests: (.*)\)$", ln)
    if m:
        for t in m.group(2).split(", "):
            if t.strip() in by:
                by[t.strip()].append(m.group(1))
log.append(f"per test ({len(tests)}): the mutants each one fails under")
for t in tests:
    log.append(f"  {t}: {len(by[t])} ({', '.join(by[t]) or 'NONE - this test guards nothing a mutant reached'})")
log.append(f"tests no mutant fails: {sum(1 for t in tests if not by[t])}")
print("\n".join(log))
