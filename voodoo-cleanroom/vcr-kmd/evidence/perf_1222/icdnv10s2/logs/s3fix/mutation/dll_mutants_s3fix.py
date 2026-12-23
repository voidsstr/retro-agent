"""Mutation check of the S3 review's Wine cases (2026-12-23) against the code they guard. Each mutant
is the fork at the review's head 7e8a6e2 with ONE regression, built as the shipping DLL was built
(build-mesafx-retail.sh, DRVSUFFIX=-nv10, the shipping flags, a .buildnum of 106 so the tag comes
out 0.1.107-nv10, in a candidate tree of its own with the fork extracted by git archive: the fork's
worktree is never touched), then run through the WHOLE matrix twice: the review's harness
(tools/nv10s3_wine.sh, 20 arms) and S3's (s3harness/: S3's nv10s3_wine.sh, nv10s3_probe.c and
nv10s3_check.py, kept beside this script; 18 arms, the other tools as they are). The review's
checker must answer FAIL; S3's answer shows whether the review's cases were needed for it.
D0 is the control: unmutated, it must PASS both and equal the shipped DLL (65630394) once the PE
header's TimeDateStamp and CheckSum and the export directory's TimeDateStamp are zeroed.

  - R1 (F5): fxnvh_owns_unit0 true for P3/P5 too - a P3 hides the record, so its paletted unit-0
    texture gets no global palette back and is read through the DOT3 table;
  - R2 (F5): fxd3_palette_for_setup's restore skipped for every NV state - what design 5.6 and the
    old fxnvsetup.h comment said the code does;
  - R3 (F2): tnl/t_reuse.h's key without the modelview-projection - a draw under a moved modelview
    reuses the positions transformed under the old one.
Usage: python3 dll_mutants_s3fix.py <scratch dir> [id ...]"""
import concurrent.futures as cf
import hashlib, os, shutil, struct, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
CAND = f"{WT}/voodoo-cleanroom/build/cand-nv10"
FORK = f"{CAND}/build/retro3dfx-gl"
HEAD = "7e8a6e24795d9df8083ad4c9e4c622ace8036498"
EV = f"{WT}/voodoo-cleanroom/vcr-kmd/evidence/perf_1222"
REF = f"{WT}/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll"
SHIP = f"{EV}/icdnv10s2/opengl32_retail_v0.1.107-nv10_65630394.dll"
HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = f"{WT}/voodoo-cleanroom/tools"
OUT = sys.argv[1]
ONLY = set(sys.argv[2:])
G = "src/mesa/drivers/glide"
M = [
 ("D0", "control: unmutated, must PASS", None, None, None),
 ("R1", "fxnvh_owns_unit0 true for P3/P5 too (a P3 hides the record: no global palette goes back)",
  f"{G}/fxnvhw.h", "   return st == FXNVH_ST_NV_AMB;",
  "   return st == FXNVH_ST_NV_AMB || st == FXNVH_ST_NV_COLOR;"),
 ("R2", "the global-palette restore skipped for every NV state (design 5.6's wording)",
  f"{G}/fxsetup.c",
  "   if (fxMesa->d3palInHw) {\n      fxMesa->d3palInHw = GL_FALSE;\n"
  "      if (fxMesa->haveGlobalPaletteTexture)\n",
  "   if (fxMesa->d3palInHw && !FXD3S_IS_NV(fxMesa->d3state)) {\n      fxMesa->d3palInHw = GL_FALSE;\n"
  "      if (fxMesa->haveGlobalPaletteTexture)\n"),
 ("R3", "the reuse key without the modelview-projection (tnl/t_reuse.h)", "src/mesa/tnl/t_reuse.h",
  "   memcpy(k->mvp, mvp, sizeof(k->mvp));\n   k->mvp_type = mvp_type;\n", ""),
]


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def norm_md5(p):
    """md5 with the PE header's TimeDateStamp and CheckSum and the export directory's
    TimeDateStamp zeroed (the three fields a rebuild of the same source changes)"""
    b = bytearray(open(p, "rb").read())
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    b[pe + 8:pe + 12] = b"\0\0\0\0"
    opt = pe + 24
    b[opt + 64:opt + 68] = b"\0\0\0\0"
    erva = struct.unpack_from("<I", b, opt + 96)[0]
    nsec, optsz = struct.unpack_from("<H", b, pe + 6)[0], struct.unpack_from("<H", b, pe + 20)[0]
    for i in range(nsec):
        vsz, va, rsz, rptr = struct.unpack_from("<IIII", b, opt + optsz + 40 * i + 8)
        if erva and va <= erva < va + max(vsz, rsz):
            off = erva - va + rptr
            b[off + 4:off + 8] = b"\0\0\0\0"
            break
    return hashlib.md5(bytes(b)).hexdigest()


def s3_harness():
    """S3's harness: a voodoo-cleanroom/tools of its own with S3's three files and the rest as they
    are, and tests/native (the evaluator's nvref.h) as it is"""
    root = os.path.join(OUT, "s3harness_tree")
    shutil.rmtree(root, ignore_errors=True)
    t = os.path.join(root, "voodoo-cleanroom", "tools")
    os.makedirs(t)
    for f in ("glide3rec_gen.py", "glide3pal_gen.py", "nv10_probe.c", "d3pal_probe.c", "nv10s3_eval.c"):
        shutil.copy(f"{TOOLS}/{f}", t)
    for f in ("nv10s3_wine.sh", "nv10s3_probe.c", "nv10s3_check.py"):
        shutil.copy(f"{HERE}/s3harness/{f}", t)
    os.makedirs(os.path.join(root, "tests"))
    os.symlink(f"{WT}/tests/native", os.path.join(root, "tests", "native"))
    return f"{t}/nv10s3_wine.sh"


HARNESS = {"review": f"{TOOLS}/nv10s3_wine.sh", "s3": None}


def run_matrix(run, which, dll, d):
    w = subprocess.run(["bash", HARNESS[which], dll, f"{d}/wine_{which}", REF],
                       env=dict(os.environ, NV10S3_RUN=str(run)), capture_output=True,
                       text=True, timeout=5400)
    open(f"{d}/harness_{which}.txt", "w").write(w.stdout + w.stderr)
    for f in os.listdir(f"{d}/wine_{which}"):        # keep the text a kill is read from
        if f.endswith((".dump", ".dll", ".exe", ".c", ".def")) or f == "nv10s3_eval":
            os.remove(f"{d}/wine_{which}/{f}")
    fails = [ln.strip() for ln in w.stdout.splitlines() if ln.strip().startswith("FAIL")]
    return w.returncode, w.returncode == 0 and "RESULT: PASS" in w.stdout, fails


def verdict(mid, which, rc, passed, fails):
    if mid == "D0":
        v = "PASSED as it must" if passed else "FAILED - the control is broken"
    else:
        v = "SURVIVED" if passed else "KILLED"
    return (f"  {which} harness: {v} (rc {rc}; {len(fails)} FAIL line(s); first: "
            f"{fails[0][:260] if fails else '-'})" + "".join(f"\n      also: {f[:220]}" for f in fails[1:4]))


def one(i, m):
    mid, desc, path, old, new = m
    d = os.path.join(OUT, mid)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(f"{d}/build/retro3dfx-gl")
    os.makedirs(f"{d}/out")
    for f in ("build-mesafx-retail.sh", "VERSION"):
        shutil.copy(f"{CAND}/{f}", d)
    open(f"{d}/.buildnum", "w").write("106\n")
    shutil.copytree(f"{CAND}/glide-implib", f"{d}/glide-implib")
    shutil.copytree(f"{CAND}/out/sdk", f"{d}/out/sdk")
    subprocess.run(f"git -C '{FORK}' archive {HEAD} | tar -x -C '{d}/build/retro3dfx-gl'",
                   shell=True, check=True)
    if path:
        p = f"{d}/build/retro3dfx-gl/{path}"
        t = open(p, encoding="latin-1").read()
        n = t.count(old)
        if n != 1:
            return f"{mid} {desc}: SETUP ERROR - pattern found {n} times in {path}"
        open(p, "w", encoding="latin-1").write(t.replace(old, new))
    env = dict(os.environ, DRVSUFFIX="-nv10", MESA_LOG=f"{d}/mesa.log", MAKEFLAGS="-j6")
    r = subprocess.run(["bash", f"{d}/build-mesafx-retail.sh"], env=env, capture_output=True,
                       text=True, timeout=3600)
    dll = f"{d}/out/opengl32_retail_v0.1.107-nv10.dll"
    if r.returncode or not os.path.exists(dll):
        return f"{mid} {desc}: BUILD FAILED rc {r.returncode} {r.stdout[-300:]}"
    tag = b"[voodoo-cleanroom 0.1.107-nv10]" in open(dll, "rb").read()
    dm, dn = md5(dll), norm_md5(dll)
    shutil.copy(dll, f"{d}/icd.dll")
    shutil.rmtree(f"{d}/build")                     # the tree and its objects: ~60 MB
    head = (f"{mid} {desc}: md5 {dm} (PE and export time/checksum zeroed {dn}), "
            f"tag {'ok' if tag else 'MISSING'}")
    if mid == "D0":
        head += ("; identical to the shipped DLL" if dm == md5(SHIP) else
                 "; equal to the shipped DLL but for the PE and export time stamps and the checksum"
                 if dn == norm_md5(SHIP) else "; DIFFERENT from the shipped DLL")
    lines = [head]
    for k, which in enumerate(("review", "s3")):
        rc, passed, fails = run_matrix(500 + 10 * k + i, which, f"{d}/icd.dll", d)
        lines.append(verdict(mid, which, rc, passed, fails))
    return "\n".join(lines)


HARNESS["s3"] = s3_harness()
todo = [(i, m) for i, m in enumerate(M) if not ONLY or m[0] in ONLY]
with cf.ThreadPoolExecutor(max_workers=4) as ex:
    res = list(ex.map(lambda a: one(*a), todo))
print("\n".join(res))
body = "\n".join(res)
mut = [m[0] for _, m in todo if m[0] != "D0"]
kill_review = sum(1 for r in res if not r.startswith("D0") and "review harness: KILLED" in r)
kill_s3 = sum(1 for r in res if not r.startswith("D0") and "s3 harness: KILLED" in r)
d0 = [r for r in res if r.startswith("D0")]
print(f"TOTAL {len(mut)} mutants: the review's harness killed {kill_review}, S3's {kill_s3}"
      + (f"; D0 control: review {'passed' if 'review harness: PASSED as it must' in d0[0] else 'NOT passed'}, "
         f"S3 {'passed' if 's3 harness: PASSED as it must' in d0[0] else 'NOT passed'}" if d0 else ""))
