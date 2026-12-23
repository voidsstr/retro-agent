"""Mutation check, round 2, for tests/native/test_icd_nv10_match.c after the review of
2026-12-22 (finding 1: six one-line mutants of the key and liveness code survived all 15 tests).
Each mutant is a copy of fxnvmatch_pin.h (== the fork's fxnvmatch.h at 883994f, unchanged by
the fix) with one edit; the test is compiled against it exactly as run_all.sh compiles it (gcc
-std=c11 -O0 -g -Wall, -I tests/native -I tests/native/stubs, -lm) in a scratch tree where the
true-source include cannot resolve (so the pin is used), and must FAIL.

  M1-M37, C1, C2  the implementer's round (native_mutants.py beside this file, read from it)
  R0-R25          the review's own mutants (its run_mutants.py, copied here; R0 is a control)
  K1-K33          new: more one-line mutants of the key and liveness code (fxnvm_writer,
                  fxnvm_mark_*, fxnvm_live, fxnvm_in_word, fxnvm_key), to look for more holes
                  of the kind the review found. Two were holes (K13, K31: the tests now kill
                  them); three are EQUIVALENT (EQUIV below, with the measurement behind each)

Controls must SURVIVE (C1 a no-op, C2 an equivalent key[0], R0 no edit). An EQUIVALENT mutant
changes no answer the matcher or the cache gives, so no test can kill it; it is reported in its
own series and is no gap.
Usage: python3 native_mutants_round2.py <scratch dir> [test file] [id ...]"""
import ast, concurrent.futures as cf, os, re, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1]
TEST = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2].endswith(".c") else \
    f"{WT}/tests/native/test_icd_nv10_match.c"
ONLY = set(a for a in sys.argv[2:] if not a.endswith(".c"))

# the implementer's list, read from native_mutants.py (its M = [...] literal)
txt = open(os.path.join(HERE, "native_mutants.py")).read()
tree = ast.parse(txt)
M = None
for node in tree.body:
    if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "M" for t in node.targets):
        M = ast.literal_eval(node.value)
assert M and len(M) == 38, "native_mutants.py's M list"
M = [(name, old, new) for name, old, new in M]

R = [
 ("R0 control: no edit, must SURVIVE", None, None),
 ("R1 SPARE0_PLUS_SECONDARY does not mark SECONDARY's writer live (key)",
  "      fxnvm_mark_read(s, L, FXNVM_R_SEC, 0, s->numGeneral);\n", ""),
 ("R2 E_TIMES_F marks only F live, not E (key)",
  "   if (reg == FXNVM_R_EF) {\n      fxnvm_mark_fin(s, L, 4);\n",
  "   if (reg == FXNVM_R_EF) {\n"),
 ("R2b E_TIMES_F marks only E live, not F (key)",
  "      fxnvm_mark_fin(s, L, 5);\n", ""),
 ("R3 SPARE1's initial value read as 0, not undefined",
  "   case FXNVM_R_SP1:   /* undefined */\n      break;",
  "   case FXNVM_R_SP1:   /* undefined */\n      return fxnvm_x_num(a, 0.0f);"),
 ("R4 the fast path ignores the serial", " && c->lastSerial == s->serial", ""),
 ("R5 the key's component usage does not tell ALPHA from BLUE",
  "in->usage == FXNV_GL_ALPHA ? 1u : 2u;", "1u;"),
 ("R6 a sum output's key flag without its dot bits",
  "flg[2] = (p->abDot ? 1u : 0u) | (p->cdDot ? 2u : 0u) | (p->muxSum ? 4u : 0u);",
  "flg[2] = (p->muxSum ? 4u : 0u);"),
 ("R7 the cd output's key flag dropped (cdDot)", "flg[1] = p->cdDot ? 1u : 0u;", "flg[1] = 0u;"),
 ("R8 a sum output does not mark A and B live",
  "   L->out[st][po][k] = 1;\n   if (k != 1) {", "   L->out[st][po][k] = 1;\n   if (k == 0) {"),
 ("R9 the mux's select marks SPARE0's RGB writer, not its alpha writer",
  "fxnvm_mark_read(s, L, FXNVM_R_SP0, 1, st);", "fxnvm_mark_read(s, L, FXNVM_R_SP0, 0, st);"),
 ("R10 the key's scale index dropped", "                       | fxnvm_scale_index(p->scale) << 4\n", ""),
 ("R11 the final combiner's key words without the register",
  "key[w++] = L.fin[j] ? fxnvm_in_word(&s->fin[j]) : 0u;",
  "key[w++] = L.fin[j] ? (fxnvm_in_word(&s->fin[j]) & ~15u) : 0u;"),
 ("R13 the final combiner reads past numGeneral (both stages, liveness and builder)", "R13", None),
 ("R19 the context's hash not updated on a lookup",
  "   c->hash = h;\n   c->lastState = s;", "   c->lastState = s;"),
 ("R23 the final combiner's A-F mapping ignored",
  "   return fxnvm_x_map(a, (int) ((in->mapping - FXNV_UNSIGNED_IDENTITY) & 7u), raw);\n}\n\nstatic __inline void\nfxnvm_arena_reset",
  "   return fxnvm_x_map(a, 0, raw);\n}\n\nstatic __inline void\nfxnvm_arena_reset"),
 ("R24 the in-word's mapping bits dropped for general inputs only",
  "            key[w++] = L.in[st][po][j] ? fxnvm_in_word(&p->in[j]) : 0u;",
  "            key[w++] = L.in[st][po][j] ? (fxnvm_in_word(&p->in[j]) & ~0x70u) : 0u;"),
 ("R25 the key's bias bit dropped",
  "                       | (p->bias == FXNV_BIAS_BY_NEGATIVE_ONE_HALF ? 1u : 0u) << 6\n", ""),
]

def r13(t):
    a = t.replace("fxnvm_mark_read(s, L, reg, fxnvm_in_part(j == 6, in->usage), s->numGeneral);",
                  "fxnvm_mark_read(s, L, reg, fxnvm_in_part(j == 6, in->usage), FXNV_MAX_GENERAL);")
    a = a.replace("raw, ngc = s->numGeneral;", "raw, ngc = FXNV_MAX_GENERAL;")
    a = a.replace("x = fxnvm_x_read(a, s, fxnvm_reg(in->input), part, s->numGeneral);",
                  "x = fxnvm_x_read(a, s, fxnvm_reg(in->input), part, FXNV_MAX_GENERAL);")
    assert a.count("FXNV_MAX_GENERAL);") >= 2 and "ngc = FXNV_MAX_GENERAL" in a
    return a

K = [
 ("K1 a register's writer looked for in the stage just before only",
  "   for (st = before - 1; st >= 0; st--) {\n      const struct fxnv_portion *p = &s->stage[st][part];",
  "   for (st = before - 1; st >= 0 && st >= before - 1; st--) {\n      const struct fxnv_portion *p = &s->stage[st][part];"),
 ("K2 within a portion the first output naming a register taken as its writer, not the sum",
  "      for (k = 2; k >= 0; k--)\n         if (dst[k] != FXNV_DISCARD && fxnvm_reg(dst[k]) == reg) {",
  "      for (k = 0; k <= 2; k++)\n         if (dst[k] != FXNV_DISCARD && fxnvm_reg(dst[k]) == reg) {"),
 ("K3 a general input's part read with the RGB portion's rule in the alpha portion (liveness)",
  "   fxnvm_mark_read(s, L, fxnvm_reg(in->input), fxnvm_in_part(po, in->usage), st);",
  "   fxnvm_mark_read(s, L, fxnvm_reg(in->input), fxnvm_in_part(0, in->usage), st);"),
 ("K4 the final G's part read with the RGB rule (liveness)",
  "      fxnvm_mark_read(s, L, reg, fxnvm_in_part(j == 6, in->usage), s->numGeneral);",
  "      fxnvm_mark_read(s, L, reg, fxnvm_in_part(0, in->usage), s->numGeneral);"),
 ("K5 an RGB mask makes the final A-C live, not D",
  "      for (j = 0; j < 4; j++)\n         fxnvm_mark_fin(s, L, j);",
  "      for (j = 0; j < 3; j++)\n         fxnvm_mark_fin(s, L, j);"),
 ("K7 the in-word keeps two of the mapping's three bits",
  "        | ((in->mapping - FXNV_UNSIGNED_IDENTITY) & 7u) << 4 | u << 7;",
  "        | ((in->mapping - FXNV_UNSIGNED_IDENTITY) & 3u) << 4 | u << 7;"),
 ("K8 the in-word keeps three of the register's four bits (TEXTURE0 reads as ZERO)",
  "   return 0x80000000u | (unsigned int) fxnvm_reg(in->input)\n",
  "   return 0x80000000u | ((unsigned int) fxnvm_reg(in->input) & 7u)\n"),
 ("K10 the key's scale index: SCALE_BY_FOUR as SCALE_BY_TWO",
  "scale == FXNV_SCALE_BY_FOUR ? 2u", "scale == FXNV_SCALE_BY_FOUR ? 1u"),
 ("K10b the key's scale index: SCALE_BY_FOUR as no scale",
  "scale == FXNV_SCALE_BY_FOUR ? 2u", "scale == FXNV_SCALE_BY_FOUR ? 0u"),
 ("K10c the key's scale index: SCALE_BY_ONE_HALF as no scale",
  "scale == FXNV_SCALE_BY_ONE_HALF ? 3u", "scale == FXNV_SCALE_BY_ONE_HALF ? 0u"),
 ("K10d the key's scale index with its high bit dropped (no scale as SCALE_BY_FOUR; key only)",
  "                       | fxnvm_scale_index(p->scale) << 4\n",
  "                       | (fxnvm_scale_index(p->scale) & 1u) << 4\n"),
 ("K11 the key's bias bit on the scale's bits",
  "| (p->bias == FXNV_BIAS_BY_NEGATIVE_ONE_HALF ? 1u : 0u) << 6",
  "| (p->bias == FXNV_BIAS_BY_NEGATIVE_ONE_HALF ? 1u : 0u) << 4"),
 ("K12 the ab output's key flag dropped (abDot)", "flg[0] = p->abDot ? 1u : 0u;", "flg[0] = 0u;"),
 ("K13 the sum output's key flag without the mux bit",
  "| (p->cdDot ? 2u : 0u) | (p->muxSum ? 4u : 0u);", "| (p->cdDot ? 2u : 0u);"),
 ("K15 the colour-sum clamp in the key even where nothing reads it",
  "| (L.csc ? 2u | (s->colorSumClamp ? 1u : 0u) : 0u) << 8;",
  "| (2u | (s->colorSumClamp ? 1u : 0u)) << 8;"),
 ("K16 the final G live under every mask",
  "   if (mask & FXNVM_MASK_A)\n      fxnvm_mark_fin(s, L, 6);", "   fxnvm_mark_fin(s, L, 6);"),
 ("K17 a sum output does not mark C and D live",
  "   if (k != 0) {\n      fxnvm_mark_in(s, L, st, po, 2);", "   if (k == 1) {\n      fxnvm_mark_in(s, L, st, po, 2);"),
 ("K18 a cd output does not mark C and D live",
  "   if (k != 0) {\n      fxnvm_mark_in(s, L, st, po, 2);", "   if (k == 2) {\n      fxnvm_mark_in(s, L, st, po, 2);"),
 ("K20 SPARE0_PLUS_SECONDARY does not make the colour-sum clamp live", "      L->csc = 1;\n", ""),
 ("K21 only a written red makes the final A-D live",
  "   if (mask & (FXNVM_MASK_R | FXNVM_MASK_G | FXNVM_MASK_B))\n      for (j = 0; j < 4; j++)",
  "   if (mask & FXNVM_MASK_R)\n      for (j = 0; j < 4; j++)"),
 ("K25 key[0] without the number of general combiners",
  "   key[0] = (mask & 15u) | (unsigned int) s->numGeneral << 4", "   key[0] = (mask & 15u) | 0u << 4"),
 ("K27 a general input reads its own stage's outputs (liveness)",
  "   fxnvm_mark_read(s, L, fxnvm_reg(in->input), fxnvm_in_part(po, in->usage), st);",
  "   fxnvm_mark_read(s, L, fxnvm_reg(in->input), fxnvm_in_part(po, in->usage), st + 1);"),
 ("K29 a general input's key word kept by the other portion's liveness",
  "            key[w++] = L.in[st][po][j] ? fxnvm_in_word(&p->in[j]) : 0u;",
  "            key[w++] = L.in[st][!po][j] ? fxnvm_in_word(&p->in[j]) : 0u;"),
 ("K30 an output's key word kept by another output's liveness (ab and sum swapped)",
  "         key[w++] = !L.out[st][po][k] ? 0u", "         key[w++] = !L.out[st][po][2 - k] ? 0u"),
 ("K31 an output's key word without its register",
  "                     : 0x80000000u | (unsigned int) fxnvm_reg(dst[k])\n",
  "                     : 0x80000000u\n"),
 ("K32 the final combiner's key words without the mapping",
  "key[w++] = L.fin[j] ? fxnvm_in_word(&s->fin[j]) : 0u;",
  "key[w++] = L.fin[j] ? (fxnvm_in_word(&s->fin[j]) & ~0x70u) : 0u;"),
 ("K33 a general input's key word without its register",
  "            key[w++] = L.in[st][po][j] ? fxnvm_in_word(&p->in[j]) : 0u;",
  "            key[w++] = L.in[st][po][j] ? (fxnvm_in_word(&p->in[j]) & ~15u) : 0u;"),
]

# the equivalent mutants and why (key_equiv_probe.c / .txt beside this file measure the last two)
EQUIV = {
 "K2": "GL refuses two outputs of one portion naming one register (fxnv10.h fxnv_set_output: "
       "INVALID_OPERATION), so at most one output of a portion writes any register and the "
       "order the writer is looked for in cannot matter",
 "K10": "SCALE_BY_TWO, SCALE_BY_FOUR and SCALE_BY_ONE_HALF never separate two kinds: in 200,000 "
        "walks, every change of a live portion's scale among the three (4,922 accepted) changed "
        "no kind; the one form with a scale (SPEC) is SCALE_BY_TWO with BIAS_BY_NEGATIVE_ONE_HALF, "
        "which GL refuses with the other two (no scale against any of them does change kinds: "
        "K10b, K10c and K10d, killed)",
 "K25": "the live words carry the number of general combiners: in 200,000 walks, 136,046 "
        "accepted flips of it changed no kind while every other key word stayed equal",
}

ALL = M + R + K
pin = open(f"{WT}/tests/native/fxnvmatch_pin.h", encoding="latin-1").read()
src = open(TEST, encoding="latin-1").read()
os.makedirs(OUT, exist_ok=True)
tests = re.findall(r"^\s*RUN\((\w+)\);", src, re.M)

def control(name):
    return name.startswith("C") or name.startswith("R0 ")

def run(item):
    name, old, new = item
    mid = name.split()[0]
    if old == "R13":
        txt = r13(pin)
    elif old is None:
        txt = pin
    else:
        n = pin.count(old)
        if n != 1:
            return (name, "SETUP ERROR", f"pattern found {n} times", [])
        txt = pin.replace(old, new)
    d = os.path.join(OUT, mid)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    for f in ("munit.h", "nvref.h", "fxnv10_pin.h", "fxcube_pin.h"):
        shutil.copy(f"{WT}/tests/native/{f}", d)
    open(os.path.join(d, "test_icd_nv10_match.c"), "w", encoding="latin-1").write(src)
    open(os.path.join(d, "fxnvmatch_pin.h"), "w", encoding="latin-1").write(txt)
    exe = os.path.join(d, "t")
    cc = subprocess.run(["gcc", "-std=c11", "-O0", "-g", "-Wall", "-I", d, "-I",
                         f"{WT}/tests/native/stubs", os.path.join(d, "test_icd_nv10_match.c"),
                         "-lm", "-o", exe], capture_output=True, text=True)
    if cc.returncode:
        return (name, "COMPILE ERROR", cc.stderr[:300], [])
    warn = "; compiler warnings" if cc.stderr.strip() else ""
    r = subprocess.run([exe], capture_output=True, text=True, timeout=900)
    out = r.stdout + r.stderr
    assert "pinned copy" in out, "the mutant was not the header under test"
    failed = [ln.split("]")[1].strip() for ln in out.splitlines() if ln.strip().startswith("[FAIL]")]
    shutil.rmtree(d)
    st = "KILLED" if r.returncode != 0 else "SURVIVED"
    return (name, st, f"rc {r.returncode}{warn}", failed)

todo = [m for m in ALL if not ONLY or m[0].split()[0] in ONLY]
with cf.ThreadPoolExecutor(max_workers=8) as ex:
    res = list(ex.map(run, todo))
log = [f"test file: {TEST} ({len(tests)} tests); pin: tests/native/fxnvmatch_pin.h (unchanged)"]
by = {t: [] for t in tests}
tot = {}
for name, st, info, failed in res:
    mid = name.split()[0]
    series = "control" if control(name) else "equivalent" if mid in EQUIV else mid[0]
    a = tot.setdefault(series, [0, 0])
    a[0] += 1
    if control(name):
        a[1] += st == "SURVIVED"
        verdict = "SURVIVED as it must" if st == "SURVIVED" else f"{st} - A CONTROL MUST SURVIVE"
    elif mid in EQUIV:
        a[1] += st == "SURVIVED"
        verdict = f"{st} - EQUIVALENT: {EQUIV[mid]}"
    else:
        a[1] += st == "KILLED"
        verdict = st
        for t in failed:
            if t in by:
                by[t].append(mid)
    log.append(f"{name}: {verdict} ({info}; failing tests: {', '.join(failed) or '-'})")
for s in sorted(tot):
    n, ok = tot[s]
    log.append(f"TOTAL {s}: {n} mutant(s), {ok} " + {"control": "survived as they must",
               "equivalent": "survived (equivalent: no test can kill them)"}.get(s, "killed"))
log.append(f"per test ({len(tests)}): the mutants each one fails under")
for t in tests:
    log.append(f"  {t}: {len(by[t])} ({', '.join(by[t]) or 'NONE'})")
log.append(f"tests no mutant fails: {sum(1 for t in tests if not by[t])}")
print("\n".join(log))
