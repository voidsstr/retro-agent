"""Mutation check of the S3 review's changes to tests/native/test_icd_nv10_hw.c (2026-12-23): the
P2 vertex-mode test bounded by region (finding F1) and the palette owner's new P3 sequences
(finding F5). Each mutant is a copy of one header the test compiles - fxnvhw_pin.h (== the fork's
fxnvhw.h at b7a040f and 7e8a6e2), fxd3pal_pin.h (0.1.105's DOT3 table, which P2 is drawn with) or
nvref.h (the GL reference) - with one edit. The test is compiled as tests/run_all.sh compiles a
native test (gcc -std=c11 -O0 -g -Wall, -I <tree> -I tests/native/stubs, -lm) in a scratch tree
where the true-source include cannot resolve (the run must print "pinned copy"), and must FAIL -
in the tests named in its "expect" list at least. C1-C4 must SURVIVE: no edit, a comment, an
equivalent rewrite, and a ratio clamp at 252 (the same 6-bit palette entry as 255: the card keeps
the top 6 bits).
  - V1, V2: the palette owner (F5) - P3/P5 said to own unit 0's table (S3's N10, which then failed
    each_kind_gets_its_state alone: the_palette_owner must fail it now), and A's unpaletted state
    taken for the owner instead of A;
  - V3-V6: P2's vertex mode (F1) - the shift 2, the ratio not clamped (it wraps), the flat term's
    floor 16, the ratio clamped at 1.5;
  - G1, G2: the GL reference broken (expand as half-bias; the unsigned identity not clamped at 0):
    the region bounds against GL must fail, while the model check (code against section 4.2's
    model) cannot see them.
The same mutants run against S3's version of the test (NV10_HW_TEST=<file>; S3's is kept beside
this script as test_icd_nv10_hw_s3.c) show what the review's tests add: under S3's test V1 failed
each_kind_gets_its_state alone. (The old P2 vertex-mode test also compared the code with section
4.2's model bit for bit, so V3-V6 fail under both versions; what F1 changed there is what the test
CLAIMS about GL, region by region.)
Usage: [NV10_HW_TEST=<test file>] python3 native_mutants_s3fix.py <scratch dir> [id ...]"""
import concurrent.futures as cf, os, re, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
TEST = os.environ.get("NV10_HW_TEST", f"{WT}/tests/native/test_icd_nv10_hw.c")
OUT = sys.argv[1]
ONLY = set(sys.argv[2:])
HW, D3, NR = "fxnvhw_pin.h", "fxd3pal_pin.h", "nvref.h"
P2V = "p2_vertex_mode_is_the_first_order_model"
M = [
 ("C1 control: no edit", HW, None, None, []),
 ("C2 control: a comment changed in fxd3pal_pin.h", D3,
  "/* the flat normal's term (fxd3_dot8(128, 128, 255, l)) floored at 32, as",
  "/* the flat normal's term (fxd3_dot8(128, 128, 255, l)) floored at 32 (2), as", []),
 ("C3 control: fxnvh_owns_unit0 written the other way round (equivalent)", HW,
  "   return st == FXNVH_ST_NV_AMB;", "   return FXNVH_ST_NV_AMB == st;", []),
 ("C4 control: the ratio clamped at 252, not 255 (the same 6-bit entry: 252 >> 2 == 255 >> 2)", D3,
  "   return v > 255u ? 255u : v;", "   return v > 252u ? 252u : v;", []),
 ("V1 P3/P5 said to own unit 0's table (S3's N10)", HW,
  "   return st == FXNVH_ST_NV_AMB;", "   return st == FXNVH_ST_NV_AMB || st == FXNVH_ST_NV_COLOR;",
  ["the_palette_owner", "each_kind_gets_its_state"]),
 ("V2 A unpaletted taken for unit 0's owner, A not", HW,
  "   return st == FXNVH_ST_NV_AMB;", "   return st == FXNVH_ST_NV_AMBV;", ["the_palette_owner"]),
 ("V3 P2's vertex mode shifted twice", HW, "         p->up_a.shift = 1;", "         p->up_a.shift = 2;",
  [P2V]),
 ("V4 the ratio not clamped (it wraps)", D3, "   return v > 255u ? 255u : v;", "   return v & 255u;",
  [P2V]),
 ("V5 the flat term floored at 16, not 32", D3, "   return z < 32u ? 32u : z;",
  "   return z < 16u ? 16u : z;", [P2V]),
 ("V6 the ratio clamped at 1.5 (191), not 2", D3, "   return v > 255u ? 255u : v;",
  "   return v > 191u ? 191u : v;", [P2V]),
 ("G1 GL's expand computed as a half bias", NR,
  "   case NVR_EXPAND_NORMAL:     return 2.0f * nvr_max0(e) - 1.0f;",
  "   case NVR_EXPAND_NORMAL:     return nvr_max0(e) - 0.5f;", [P2V]),
 ("G2 GL's unsigned identity not clamped at 0", NR,
  "   case NVR_UNSIGNED_IDENTITY: return nvr_max0(e);",
  "   case NVR_UNSIGNED_IDENTITY: return e;", [P2V]),
]

src = open(TEST, encoding="latin-1").read()
os.makedirs(OUT, exist_ok=True)
tests = re.findall(r"^\s*RUN\((\w+)\);", src, re.M)
PINS = ("munit.h", NR, "fxdoom3_pin.h", D3, "fxnv10_pin.h", "fxnvmatch_pin.h", HW)


def run(item):
    name, target, old, new, expect = item
    mid = name.split()[0]
    txt = open(f"{WT}/tests/native/{target}", encoding="latin-1").read()
    if old is not None:
        n = txt.count(old)
        if n != 1:
            return (name, "SETUP ERROR", f"pattern found {n} times in {target}", [], expect, [])
        txt = txt.replace(old, new)
    d = os.path.join(OUT, mid)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    for f in PINS:
        shutil.copy(f"{WT}/tests/native/{f}", d)
    open(os.path.join(d, "test_icd_nv10_hw.c"), "w", encoding="latin-1").write(src)
    open(os.path.join(d, target), "w", encoding="latin-1").write(txt)
    exe = os.path.join(d, "t")
    cc = subprocess.run(["gcc", "-std=c11", "-O0", "-g", "-Wall", "-I", d, "-I",
                         f"{WT}/tests/native/stubs", os.path.join(d, "test_icd_nv10_hw.c"),
                         "-lm", "-o", exe], capture_output=True, text=True)
    if cc.returncode:
        return (name, "COMPILE ERROR", cc.stderr[:300], [], expect, [])
    warn = "; compiler warnings" if cc.stderr.strip() else ""
    r = subprocess.run([exe], capture_output=True, text=True, timeout=900)
    out = r.stdout + r.stderr
    assert "pinned copy" in out, "the mutant was not the header under test"
    failed = [ln.split("]")[1].strip() for ln in out.splitlines() if ln.strip().startswith("[FAIL]")]
    why = sorted({re.sub(r"\s+", " ", re.sub(r"\S*/test_icd_nv10_hw\.c", "test_icd_nv10_hw.c", ln)).strip()
                  for ln in out.splitlines() if re.search(r"test_icd_nv10_hw\.c:\d+", ln)})
    shutil.rmtree(d)
    st = "KILLED" if r.returncode != 0 else "SURVIVED"
    return (name, st, f"{target}, rc {r.returncode}{warn}", failed, expect, why)


todo = [m for m in M if not ONLY or m[0].split()[0] in ONLY]
with cf.ThreadPoolExecutor(max_workers=6) as ex:
    res = list(ex.map(run, todo))
log = [f"test file: {TEST} ({len(tests)} tests); headers mutated: tests/native/{HW} (== the fork's "
       f"fxnvhw.h at b7a040f and 7e8a6e2), tests/native/{D3}, tests/native/{NR}"]
nk = nc = nm = ncs = nexp = 0
for name, st, info, failed, expect, why in res:
    mid = name.split()[0]
    if mid.startswith("C"):
        nc += 1
        ncs += st == "SURVIVED"
        verdict = "SURVIVED as it must" if st == "SURVIVED" else f"{st} - A CONTROL MUST SURVIVE"
    else:
        nm += 1
        nk += st == "KILLED"
        miss = [e for e in expect if e not in failed]
        nexp += not miss
        verdict = st + (f"; expected tests failed: {', '.join(expect)}" if not miss else
                        f"; EXPECTED TESTS THAT DID NOT FAIL: {', '.join(miss)}")
    log.append(f"{name}: {verdict} ({info}; failing tests: {', '.join(failed) or '-'})")
    for w in why[:12]:
        log.append(f"    {w[:200]}")
    if len(why) > 12:
        log.append(f"    ... {len(why) - 12} more failed check(s)")
log.append(f"TOTAL mutants: {nm}, {nk} killed, {nexp} in the tests expected; controls: {nc}, "
           f"{ncs} survived as they must")
print("\n".join(log))
sys.exit(0 if nk == nm == nexp and ncs == nc else 1)
