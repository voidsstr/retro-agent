"""Mutation check for tests/native/test_icd_nv10_hw.c (NV10 S3). Each mutant is a copy of
tests/native/fxnvhw_pin.h (== the fork's fxnvhw.h at b7a040f) with one edit; the test is compiled
against it exactly as tests/run_all.sh compiles a native test (gcc -std=c11 -O0 -g -Wall,
-I <tree> -I tests/native/stubs, -lm) in a scratch tree where the true-source include cannot
resolve (so the pin is used: the run must print "pinned copy"), and must FAIL. C1-C3 are controls
(no edit, a comment, an equivalent rewrite): they must SURVIVE. The per-test table at the end names
the mutants each test fails under - every test must be killed by at least one.
Usage: python3 native_mutants_s3.py <scratch dir> [id ...]"""
import concurrent.futures as cf, os, re, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
TEST = f"{WT}/tests/native/test_icd_nv10_hw.c"
OUT = sys.argv[1]
ONLY = set(sys.argv[2:])
M = [
 ("C1 control: no edit", None, None),
 ("C2 control: a comment changed", "/* ---- the constants ---", "/* ---- the constants (2) ---"),
 ("C3 control: fxnvh_is_nv's upper bound written as < COLOR + 1 (equivalent)",
  "   return st >= FXNVH_ST_NV_ZERO && st <= FXNVH_ST_NV_COLOR;",
  "   return st >= FXNVH_ST_NV_ZERO && st < FXNVH_ST_NV_COLOR + 1;"),
 # the numbers the ICD and Glide share
 ("N1 FXNVH_PAL_SPEC moved off the kind mask", "#define FXNVH_PAL_SPEC  0x08000000u",
  "#define FXNVH_PAL_SPEC  0x02000000u"),
 ("N2 the ITALPHA mirror wrong (ITRGB's number)", "#define FXNVH_CMBX_ITALPHA              0x08",
  "#define FXNVH_CMBX_ITALPHA              0x09"),
 ("N3 FXNVH_ST_NV_COLOR renumbered", "#define FXNVH_ST_NV_COLOR    9",
  "#define FXNVH_ST_NV_COLOR    10"),
 # the state
 ("N4 A: a paletted bump map taken for unpaletted", "         if (!in->u0_pal)\n            return FXNVH_ST_NV_AMBV;",
  "         if (in->u0_pal)\n            return FXNVH_ST_NV_AMBV;"),
 ("N5 A paletted with a paletted falloff too (two tables, one palette)",
  "         if (in->two_tmus && !in->u1_pal)", "         if (in->two_tmus)"),
 ("N6 P3/P5 with two tables of their own", "         if (in->two_tmus && !(in->u0_pal && in->u1_pal && !in->shared))",
  "         if (in->two_tmus)"),
 ("N7 P2 per vertex (unpaletted, vertex mode) dropped", "            if (in->d3mode == FXNVH_D3_VERTEX)\n               return FXNVH_ST_DOT3V;\n",
  ""),
 ("N8 programs without the combine extension", "   if (in->cmbext && in->why == FXNVM_WHY_S2) {",
  "   if (in->why == FXNVM_WHY_S2) {"),
 ("N9 P2's FXD3S_DOT3 counted an NV state", "   return st >= FXNVH_ST_NV_ZERO && st <= FXNVH_ST_NV_COLOR;",
  "   return st >= FXNVH_ST_DOT3 && st <= FXNVH_ST_NV_COLOR;"),
 ("N10 P3/P5 said to own unit 0's table", "   return st == FXNVH_ST_NV_AMB;",
  "   return st == FXNVH_ST_NV_AMB || st == FXNVH_ST_NV_COLOR;"),
 ("N11 P2's log name", "   case FXNVH_ST_DOT3:       return \"p2\";", "   case FXNVH_ST_DOT3:       return \"p2v\";"),
 # the units
 ("N12 A unpaletted carries unit 0's coordinates too", "   case FXNVH_ST_NV_AMBV:    return enabled & 2u;",
  "   case FXNVH_ST_NV_AMBV:    return enabled & 3u;"),
 ("N13 P1 carries unit 1's coordinates too", "   case FXNVH_ST_NV_FALLOFF: return enabled & 1u;",
  "   case FXNVH_ST_NV_FALLOFF: return enabled & 3u;"),
 # the programs
 ("N14 P1: local and other swapped",
  "   case FXNVH_ST_NV_FALLOFF:              /* G = TEX0.a */\n      fxnvh_pass(&p->up_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA);",
  "   case FXNVH_ST_NV_FALLOFF:              /* G = TEX0.a */\n      fxnvh_pass(&p->up_a, FXNVH_CMBX_OTHER_TEXTURE_ALPHA);"),
 ("N15 A: TMU0 reads iterated alpha, not its own texel",
  "      fxnvh_mul(&p->dn_a, FXNVH_CMBX_OTHER_TEXTURE_ALPHA, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, 0);",
  "      fxnvh_mul(&p->dn_a, FXNVH_CMBX_OTHER_TEXTURE_ALPHA, FXNVH_CMBX_ITALPHA, 0);"),
 ("N16 A unpaletted: the constant's colour, not its alpha",
  "      fxnvh_mul(&p->up_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, FXNVH_CMBX_TMU_CALPHA, 0);",
  "      fxnvh_mul(&p->up_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, FXNVH_CMBX_TMU_CCOLOR, 0);"),
 ("N17 P3/P5: local and other swapped upstream (TMU1 reads its upstream)",
  "      fxnvh_mul(&p->up_c, FXNVH_CMBX_LOCAL_TEXTURE_RGB, FXNVH_CMBX_TMU_CCOLOR, 0);",
  "      fxnvh_mul(&p->up_c, FXNVH_CMBX_OTHER_TEXTURE_RGB, FXNVH_CMBX_TMU_CCOLOR, 0);"),
 ("N18 P3's MODULATE variant ignores the vertex colour",
  "         fxnvh_mul(&p->fbi_c, FXNVH_CMBX_TEXTURE_RGB, FXNVH_CMBX_ITRGB, 0);",
  "         fxnvh_pass(&p->fbi_c, FXNVH_CMBX_TEXTURE_RGB);"),
 ("N19 iterated alpha left in the frame buffer's alpha combine",
  "   fxnvh_pass(&p->fbi_a, FXNVH_CMBX_TEXTURE_ALPHA);\n",
  "   fxnvh_mul(&p->fbi_a, FXNVH_CMBX_TEXTURE_ALPHA, FXNVH_CMBX_ITALPHA, 0);\n"),
 ("N20 P2 (draw mode) reads the primary colour",
  "         fxnvh_pass(&p->up_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA);\n         fxnvh_pass(&p->up_c, FXNVH_CMBX_LOCAL_TEXTURE_RGB);",
  "         fxnvh_mul(&p->up_a, FXNVH_CMBX_ITALPHA, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, 0);\n         fxnvh_pass(&p->up_c, FXNVH_CMBX_LOCAL_TEXTURE_RGB);"),
 ("N21 the shift dropped (P2, vertex mode)", "         p->up_a.shift = 1;", "         p->up_a.shift = 0;"),
 ("N22 P2's vertex mode passes the texel (the per-vertex term not read)",
  "         fxnvh_mul(&p->up_a, FXNVH_CMBX_ITALPHA, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, 0);",
  "         fxnvh_pass(&p->up_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA);"),
 # the constants and A's table
 ("N23 C1 truncated, not rounded", "   return (unsigned int) (v * 255.0f + 0.5f);",
  "   return (unsigned int) (v * 255.0f);"),
 ("N24 the constant's R and G bytes swapped", "   return fxnvh_byte(c[0]) | fxnvh_byte(c[1]) << 8 | fxnvh_byte(c[2]) << 16",
  "   return fxnvh_byte(c[1]) | fxnvh_byte(c[0]) << 8 | fxnvh_byte(c[2]) << 16"),
 ("N25 the light at half scale (a byte light's precision)", "   return (int) (c * 65536.0f + 0.5f) - 32768;",
  "   return ((int) (c * 256.0f + 0.5f) - 128) << 8;"),
 ("N26 a negative term not clamped", "   if (s < 0)\n      s = 0;\n   if (s > 255 * 32768)", "   if (s > 255 * 32768)"),
 ("N27 the 6-bit value truncated, not the nearest", "   for (k = g - 1; k <= g + 1; k++) {",
  "   for (k = g; k <= g; k++) {"),
 ("N28 A's table halved", "      dst[i] = fxnvh_near6(fxnvh_term(n[i], lq)) * 0x01010101u;",
  "      dst[i] = (fxnvh_near6(fxnvh_term(n[i], lq)) >> 1) * 0x01010101u;"),
 ("N29 A unpaletted's constant one too high", "   return q > 256u ? 255u : q - 1u;",
  "   return q > 256u ? 255u : q;"),
 ("N30 A unpaletted's flat normal decoded as (0, 0, 255)", "   static const int flat[4] = { 1, 1, 255, 0 };",
  "   static const int flat[4] = { 0, 0, 255, 0 };"),
 # the palette owner
 ("N31 no saved key: a no-light P2 after A sends +Z", "   if ((hwkey & FXNVH_PAL_KIND) && (saved & FXD3P_KEY_VALID))",
  "   if (0)"),
 ("N32 the saved key read without an NV table", "   if ((hwkey & FXNVH_PAL_KIND) && (saved & FXD3P_KEY_VALID))",
  "   if (saved & FXD3P_KEY_VALID)"),
 ("N33 the last DOT3 key not saved", "   return (hwkey & FXD3P_KEY_VALID) ? hwkey : saved;", "   return saved;"),
 ("N34 A's table kept across a changed light",
  "       && hwlq[0] == lq[0] && hwlq[1] == lq[1] && hwlq[2] == lq[2];",
  "       && hwlq[0] == lq[0] && hwlq[1] == lq[1];"),
 ("N35 A's table kept when the table does not hold it",
  "   return inhw && hwkey == FXNVH_PAL_AMB && hwsrc == src && hwgen == gen",
  "   return hwkey == FXNVH_PAL_AMB && hwsrc == src && hwgen == gen"),
]

pin = open(f"{WT}/tests/native/fxnvhw_pin.h", encoding="latin-1").read()
src = open(TEST, encoding="latin-1").read()
os.makedirs(OUT, exist_ok=True)
tests = re.findall(r"^\s*RUN\((\w+)\);", src, re.M)
PINS = ("munit.h", "nvref.h", "fxdoom3_pin.h", "fxd3pal_pin.h", "fxnv10_pin.h", "fxnvmatch_pin.h")


def run(item):
    name, old, new = item
    mid = name.split()[0]
    if old is None:
        txt = pin
    else:
        n = pin.count(old)
        if n != 1:
            return (name, "SETUP ERROR", f"pattern found {n} times", [])
        txt = pin.replace(old, new)
    d = os.path.join(OUT, mid)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    for f in PINS:
        shutil.copy(f"{WT}/tests/native/{f}", d)
    open(os.path.join(d, "test_icd_nv10_hw.c"), "w", encoding="latin-1").write(src)
    open(os.path.join(d, "fxnvhw_pin.h"), "w", encoding="latin-1").write(txt)
    exe = os.path.join(d, "t")
    cc = subprocess.run(["gcc", "-std=c11", "-O0", "-g", "-Wall", "-I", d, "-I",
                         f"{WT}/tests/native/stubs", os.path.join(d, "test_icd_nv10_hw.c"),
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


todo = [m for m in M if not ONLY or m[0].split()[0] in ONLY]
with cf.ThreadPoolExecutor(max_workers=8) as ex:
    res = list(ex.map(run, todo))
log = [f"test file: {TEST} ({len(tests)} tests); pin: tests/native/fxnvhw_pin.h (== the fork's "
       "fxnvhw.h at b7a040f)"]
by = {t: [] for t in tests}
nk = nc = nm = ncs = 0
for name, st, info, failed in res:
    mid = name.split()[0]
    if mid.startswith("C"):
        nc += 1
        ncs += st == "SURVIVED"
        verdict = "SURVIVED as it must" if st == "SURVIVED" else f"{st} - A CONTROL MUST SURVIVE"
    else:
        nm += 1
        nk += st == "KILLED"
        verdict = st
        for t in failed:
            if t in by:
                by[t].append(mid)
    log.append(f"{name}: {verdict} ({info}; failing tests: {', '.join(failed) or '-'})")
log.append(f"TOTAL mutants: {nm}, {nk} killed; controls: {nc}, {ncs} survived as they must")
log.append(f"per test ({len(tests)}): the mutants each one fails under")
for t in tests:
    log.append(f"  {t}: {len(by[t])} ({', '.join(by[t]) or 'NONE'})")
log.append(f"tests no mutant fails: {sum(1 for t in tests if not by[t])}")
print("\n".join(log))
