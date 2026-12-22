"""voodoo-cleanroom ICD 0.1.105 candidate: RETROGL_D3PALSSE (fork voidsstr/retro3dfx-gl, branch
retro3dfx-0105-d3sse: 23cec7e sources + 3e1020c build tag, on retro3dfx-0104 372aa8a;
src/mesa/drivers/glide/fxd3psse.h, called from fxsetup.c fxd3_ensure, the switch read in
fxDoom3ReadSwitches and logged by fxapi.c; clean-room lane, 2026-12-21).

DOOM 3 builds a DOT3 palette for nearly every DOT3 draw - 747,060 in demo1's 2,148 frames on the
V5 6000 (.124; vcr-kmd/evidence/perf_1220/d3split) - and fxd3_ensure took 1.46 % of the frame
(perf_1219/lsplit prof_ls3_off.report.txt). fxd3psse.h builds four entries at a time with SSE1 and
MMX, and must give fxd3pal.h's integer builders' 256 entries bit for bit.
tests/native/test_icd_d3palsse.c proves that on this host; this file ties it to the TRUE source
and to the code the ICD runs:

* the pin is the fork's fxd3psse.h byte for byte, and the fork's fxd3pal.h and fxdoom3.h are the
  pins the native tests compile (the reference is 0.1.104's integer builders);
* the two commits change what they say and nothing else (fxd3pal.h is untouched, fxd3_ensure's
  0.1.104 call is the else branch argument for argument, the RETROGL_DOT3PAL=0 path is unchanged);
* the header includes fxd3pal.h, <xmmintrin.h> and <cpuid.h> only, and uses no SSE2, reciprocal
  estimate, rounding conversion or double; every aligned load reads a cache slot, which
  fxd3s_slot rounds up to 16 bytes inside the slot's own storage;
* fxDoom3ReadSwitches (behind its read-once guard) reads RETROGL_D3PALSSE with fxd3s_mode
  (fxdm_onoff: on unless 0 or an off word), asks CPUID for SSE and MMX, and fxd3s_on is both;
  nothing else writes them, and nothing else calls the SSE builders;
* fxd3_ensure builds with fxd3s_prepare only when fxd3s_on, with fxd3p_prepare otherwise;
  fxd3s_built counts the SSE builds; fxapi.c logs the switch (after reading it) and the totals;
* the native test passes at the ICD's -O2 -ffast-math as well (run_all builds it at -O0);
* the builders AS MINGW BUILDS THEM WITH THE ICD's FLAGS: SSE1 and MMX only, no x87, no call,
  emms after the last MMX instruction, aligned memory operands only on 16-byte constants - and
  the native test's exhaustive sweeps run on that code in a 32-bit harness
  (tests/native/harness/icd_d3palsse_x86*.c), with MXCSR, the x87 control word and an empty x87
  stack checked after every call and every stack offset mod 16;
* the candidate DLL, when its evidence folder holds it: fxd3s_build and fxd3s_build_ratio are the
  harness's bytes (relocated constants aside, which hold the same values), the switch reader
  tests CPUID's SSE and MMX bits, and the folder's MD5SUMS name what it holds.

Source checks read the candidate from any fork clone that has it (worktrees share one object
store): a checked-out tree that carries fxd3psse.h, else the branch (origin/ or local), else
commit 23cec7e; the commit checks read the two commits themselves. All SKIP loudly when no clone
has them. The mingw checks SKIP loudly without i686-w64-mingw32-gcc, the 32-bit run without a
host gcc -m32, objcopy and ld -m elf_i386, the DLL checks without the DLL.
"""
import functools
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fork_source_support import strip_comments  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
NATIVE = ROOT / "tests" / "native"
HARNESS = NATIVE / "harness"
PIN = NATIVE / "fxd3pal_sse_pin.h"
REF_PINS = {"fxd3pal.h": NATIVE / "fxd3pal_pin.h", "fxdoom3.h": NATIVE / "fxdoom3_pin.h"}
GLIDE = "src/mesa/drivers/glide"
BASE = "372aa8afc68e3ee27cc508fe9621d772bc94e5c6"      # retro3dfx-0104: ICD 0.1.104's build tag
SOURCES = "23cec7eb65541250044f45993d82cae1a4d433bb"   # the candidate's sources
STAMP = "3e1020c8e7d0d8af8912a2509725090faf35cc07"     # its build tag
BRANCH = "retro3dfx-0105-d3sse"
EVID = CR / "vcr-kmd/evidence/perf_1221/icd0105_d3sse"
DLL = EVID / "opengl32_retail_v0.1.105-d3sse_68ab24f1.dll"
# build-mesafx-retail.sh's make compiles fxsetup.c with these (and -D/-I flags that fxd3psse.h,
# fxd3pal.h and fxdoom3.h do not test)
ICD_CFLAGS = ["-O2", "-ffast-math", "-march=pentium3", "-mtune=pentium4", "-mfpmath=sse",
              "-DNDEBUG"]
# tests/python/test_h5_lfb_dstalign.py's freestanding 32-bit flags
X86_CFLAGS = ["-m32", "-std=gnu11", "-O1", "-Wall", "-ffreestanding", "-fno-builtin", "-fno-pie",
              "-fno-stack-protector", "-fno-asynchronous-unwind-tables",
              "-fno-tree-loop-distribute-patterns", "-mno-sse"]
GIT = shutil.which("git")
CC = shutil.which("gcc")
MINGW = shutil.which("i686-w64-mingw32-gcc")
MOBJDUMP = shutil.which("i686-w64-mingw32-objdump")
MNM = shutil.which("i686-w64-mingw32-nm")
MOBJCOPY = shutil.which("i686-w64-mingw32-objcopy")
OBJCOPY = shutil.which("objcopy")
LD = shutil.which("ld")
BUILDERS = ("_fxd3s_build", "_fxd3s_build_ratio")


# ---- the candidate's source -----------------------------------------------------------------

def _git(root, *args):
    r = subprocess.run([GIT, "-C", str(root), *args], capture_output=True)
    return r.returncode, r.stdout


def _clones():
    out, seen = [], set()
    for cr in (CR, MAIN_CR):
        b = cr / "build"
        if not b.is_dir():
            continue
        for c in sorted(b.iterdir()):
            if (c / ".git").exists() and c.resolve() not in seen:
                seen.add(c.resolve())
                out.append(c)
    return out


def _has(c, ref):
    return _git(c, "rev-parse", "--verify", "--quiet", ref + "^{commit}")[0] == 0


@functools.lru_cache(maxsize=None)
def _source():
    """(clone, ref, why); ref None = the clone's checked-out tree carries the candidate."""
    if GIT is None:
        return None, None, "no git"
    clones = _clones()
    for c in clones:
        if (c / GLIDE / "fxd3psse.h").is_file():
            return c, None, ""
    for c in clones:
        for ref in ("origin/" + BRANCH, BRANCH, SOURCES):
            if _has(c, ref) and _git(c, "merge-base", "--is-ancestor", SOURCES, ref)[0] == 0:
                return c, ref, ""
    return None, None, (f"no clone under {CR / 'build'} or {MAIN_CR / 'build'} carries "
                        f"fxd3psse.h or has {SOURCES[:8]}")


def _need():
    c, ref, why = _source()
    if c is None:
        pytest.skip("no retro3dfx-gl clone has the RETROGL_D3PALSSE candidate (" + why + ") - the "
                    "ICD 0.1.105 RETROGL_D3PALSSE source checks did NOT run")
    return c, ref


def _bytes(name, ref=None):
    """A glide driver file of the candidate (or at `ref`, from the same clone)."""
    c, at = _need()
    at = ref or at
    if at is None:
        return (c / GLIDE / name).read_bytes()
    rc, out = _git(c, "show", f"{at}:{GLIDE}/{name}")
    if rc != 0:
        raise FileNotFoundError(f"{GLIDE}/{name} at {at} in {c}")
    return out


def _code(name, ref=None):
    return strip_comments(_bytes(name, ref).decode("latin-1"))


def _glide_sources():
    """Every .c and .h of the candidate's glide driver: {name: comment-stripped text}."""
    c, ref = _need()
    if ref is None:
        names = sorted(p.name for p in (c / GLIDE).iterdir() if p.suffix in (".c", ".h"))
    else:
        rc, out = _git(c, "ls-tree", "--name-only", f"{ref}:{GLIDE}")
        assert rc == 0, f"ls-tree {ref}:{GLIDE} failed in {c}"
        names = [n for n in out.decode().split() if n.endswith((".c", ".h"))]
    return {n: _code(n) for n in names}


def _commits():
    """The clone holding the two commits and their parent; skips loudly when none does."""
    c, _ = _need()
    if not all(_has(c, h) for h in (BASE, SOURCES, STAMP)):
        pytest.skip(f"{c} does not hold {BASE[:8]}, {SOURCES[:8]} and {STAMP[:8]} - the "
                    "RETROGL_D3PALSSE commit checks did NOT run")
    return c


def _function(src, name):
    """A top-level C function's text, from its name at the start of a line to its closing brace."""
    m = re.search(r"^" + re.escape(name) + r"\([^)]*\)\s*\{", src, re.M)
    assert m, name + " not found"
    depth = 0
    for j in range(m.end() - 1, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[m.start():j + 1]
    raise AssertionError(name + ": unbalanced braces")


def _flat(s):
    return re.sub(r"\s+", " ", s).strip()


# ---- the pins and the commits ----------------------------------------------------------------

def test_the_pin_is_the_forks_header_byte_for_byte():
    assert PIN.read_bytes() == _bytes("fxd3psse.h"), (
        "tests/native/fxd3pal_sse_pin.h is not the fork's fxd3psse.h byte for byte - copy it again")


def test_the_reference_the_native_tests_compile_is_the_forks():
    for name, pin in REF_PINS.items():
        assert pin.read_bytes() == _bytes(name), (
            f"tests/native/{pin.name} is not the candidate's {name}: the native test and the "
            f"harness would not compare with the integer builders the ICD falls back to")


def test_the_two_commits_change_what_they_say_and_nothing_else():
    c = _commits()
    parent = lambda h: _git(c, "rev-parse", h + "^")[1].decode().strip()   # noqa: E731
    assert parent(SOURCES) == BASE and parent(STAMP) == SOURCES, "not a line on 372aa8a"

    def files(h):
        return set(_git(c, "show", "--name-only", "--format=", h)[1].decode().split())

    assert files(SOURCES) == {f"{GLIDE}/{n}" for n in ("fxapi.c", "fxd3psse.h", "fxdrv.h",
                                                       "fxsetup.c")}, files(SOURCES)
    assert files(STAMP) == {f"{GLIDE}/fxdd.c"}, files(STAMP)
    diff = _git(c, "show", "--format=", STAMP)[1].decode("latin-1").splitlines()
    changed = [ln for ln in diff if ln[:1] in "+-" and ln[:3] not in ("+++", "---")]
    assert changed == ['-static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.104]";',
                       '+static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.105-d3sse]";'
                       ], changed


def test_fxd3_ensure_keeps_0_1_104s_call_in_the_else_and_its_dot3pal_0_path():
    _commits()
    old = _function(_code("fxsetup.c", BASE), "fxd3_ensure")
    new = _function(_code("fxsetup.c", SOURCES), "fxd3_ensure")
    mo = re.search(r"r = fxd3p_prepare\((.*?)\);", old, re.S)
    mn = re.search(r"if \(fxd3s_on\)\s*r = fxd3s_prepare\((.*?)\);\s*else\s*"
                   r"r = fxd3p_prepare\((.*?)\);", new, re.S)
    assert mo and mn, "fxd3_ensure's prepare call(s) not found"
    assert _flat(mn.group(2)) == _flat(mo.group(1)), "the else branch is not 0.1.104's call"
    assert _flat(mn.group(1)) == _flat(mo.group(1)).replace("&fxd3p_cache", "&fxd3s_cache"), (
        "fxd3s_prepare is not given fxd3p_prepare's arguments with its own cache")
    # before the call - RETROGL_DOT3PAL=0's 0.1.93 path among it - nothing changed
    assert _flat(new[:mn.start()]) == _flat(old[:mo.start()])
    assert "FXD3P_REF" in old[:mo.start()]
    counter = "if (fxd3s_on && !fxd3p_flat(key, vertex)) fxd3s_built++;"
    after = _flat(new[mn.end():])
    assert after.count(counter) == 1, "fxd3s_built is not counted as it should be"
    assert after.replace(counter + " ", "", 1) == _flat(old[mo.end():])


# ---- the header ------------------------------------------------------------------------------

def test_the_header_includes_its_reference_and_sse1_only():
    code = _code("fxd3psse.h")
    incs = re.findall(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]', code, re.M)
    assert incs == ["fxd3pal.h", "xmmintrin.h", "cpuid.h"], incs
    for pat, why in ((r"_mm_\w*_pd\b|__m128[di]\b|_mm_\w*_epi\d+|_mm_\w*si128|_mm_\w*_sd\b",
                      "SSE2 (the Athlon XP has none)"),
                     (r"_mm_rcp_|_mm_rsqrt_", "a reciprocal estimate (not exact)"),
                     (r"_mm_cvt_?ps_?pi(?:32|16|8)\b|_mm_cvt_ps2pi\b|_mm_cvt_?ss_?si32\b|"
                      r"_mm_cvt_ss2si\b", "a conversion that rounds (the proof needs truncation)"),
                     (r"\bdouble\b|\blong double\b", "a double (x87 code on -march=pentium3)")):
        assert not re.search(pat, code), why


def test_every_aligned_load_reads_a_cache_slot():
    code = _code("fxd3psse.h")
    loads = re.findall(r"_mm_load_ps\(((?:[^()]|\([^()]*\))*)\)", code)
    assert loads and all(re.fullmatch(r"n[xyz] \+ \(i\)", a.strip()) for a in loads), loads
    assert not re.search(r"_mm_store_ps|_mm_stream_ps|_mm_storer_ps|_mm_loadr_ps|_mm_store1_ps|"
                         r"\(\s*(?:const\s+)?__m128\s*\*\s*\)", code), "another aligned access"
    for fn in ("fxd3s_build", "fxd3s_build_ratio"):
        body = _function(code, fn)
        assert "const float *nx = n, *ny = n + 256, *nz = n + 512;" in body, fn
        assert "i < 256; i += 4" in body, fn
        assert not re.search(r"\b\d+\.\d*(?![0-9fFeE])|\b\d+\.\d*[eE][-+]?\d+(?![fF])", body), (
            fn + ": an unsuffixed (double) literal")
    stores = re.findall(r"\*\s*\(\s*(__m\w+)\s*\*\s*\)\s*\(dst", code)
    assert stores == ["__m64_u", "__m64_u"], f"the output is not stored unaligned: {stores}"
    # the builders are called only from fxd3s_prepare, with what fxd3s_normals hands back
    prep = _function(code, "fxd3s_prepare")
    assert "const float *n = fxd3s_normals(c, srcpal, gen, decoded);" in prep
    assert "fxd3s_build_ratio(n, lr, lg, lb, out);" in prep and "fxd3s_build(n, lr, lg, lb, out);" \
        in prep
    calls = re.findall(r"\bfxd3s_build(?:_ratio)?\s*\(", code)
    assert len(calls) == 4, f"{len(calls)} mentions of the builders (2 definitions, 2 calls)"
    rets = re.findall(r"return\s+([^;]+);", _function(code, "fxd3s_normals"))
    assert rets and all(r.strip() == "fxd3s_slot(c, i)" for r in rets), rets
    slot = _function(code, "fxd3s_slot")
    assert "(((__UINTPTR_TYPE__) c->raw[i] + 15u) & ~(__UINTPTR_TYPE__) 15u)" in slot
    assert "float raw[FXD3P_CACHE][FXD3S_SOA + 4];" in code, "a slot has no room to round up"
    assert "#define FXD3S_SOA (3 * 256)" in code


def test_the_cpu_check_and_the_switch_semantics():
    code = _code("fxd3psse.h")
    cpu = _flat(_function(code, "fxd3s_cpu_sse"))
    assert "if (!__get_cpuid(1, &a, &b, &c, &d)) return 0; return (d & bit_SSE) && (d & bit_MMX);" \
        in cpu, cpu
    assert "return fxdm_onoff(e, known);" in _function(code, "fxd3s_mode")
    assert "return mode == FXDM_ON && cpu_sse;" in _function(code, "fxd3s_active")
    for fn in ("fxd3s_build", "fxd3s_build_ratio"):
        assert re.search(r"static void FXD3S_OPAQUE\s*\n" + fn + r"\(", code), fn
        assert _function(code, fn).rstrip().endswith("_mm_empty();\n}"), fn + " does not end in emms"
    assert "#define FXD3S_OPAQUE __attribute__((__noipa__, __unused__))" in code


# ---- the driver ------------------------------------------------------------------------------

def test_the_switch_is_read_once_with_the_others():
    srcs = _glide_sources()
    rs = _function(srcs["fxsetup.c"], "fxDoom3ReadSwitches")
    assert re.match(r"fxDoom3ReadSwitches\(void\)\s*\{\s*if \(fxem_mode_cur >= 0\)\s*return;", rs), (
        "fxDoom3ReadSwitches lost its read-once guard")
    assert "int fxem_mode_cur = -1," in srcs["fxsetup.c"]
    trio = ('fxd3s_cfg = fxd3s_mode(getenv("RETROGL_D3PALSSE"), &fxd3s_known); '
            'fxd3s_cpu = fxd3s_cpu_sse(); fxd3s_on = fxd3s_active(fxd3s_cfg, fxd3s_cpu);')
    assert trio in _flat(rs), "the switch, the CPU check and their product are not read together"
    reads = sum(t.count('getenv("RETROGL_D3PALSSE")') for t in srcs.values())
    assert reads == 1, f"RETROGL_D3PALSSE read {reads} times"
    writes = {n: re.findall(r"\bfxd3s_(on|cfg|cpu|known)\s*=(?!=)", t) for n, t in srcs.items()}
    writes = {n: w for n, w in writes.items() if w}
    assert writes == {"fxsetup.c": ["on", "known", "cfg", "cpu", "cfg", "cpu", "on"]}, writes
    assert "int fxd3s_on = 0, fxd3s_known = 1, fxd3s_cfg = -1, fxd3s_cpu = 0;" in srcs["fxsetup.c"]
    # the header is included once, by fxsetup.c, and its builders are called only through
    # fxd3s_prepare there
    inc = sorted(n for n, t in srcs.items() if re.search(r'#\s*include\s*"fxd3psse\.h"', t))
    assert inc == ["fxsetup.c"], inc
    assert "fxd3s_build" not in srcs["fxsetup.c"].replace("fxd3s_built", "")
    assert srcs["fxsetup.c"].count("fxd3s_prepare(") == 1


def test_fxd3_ensure_builds_with_sse_only_when_on():
    body = _function(_code("fxsetup.c"), "fxd3_ensure")
    i_ref, i_if = body.find("FXD3P_REF"), body.find("if (fxd3s_on)")
    assert 0 <= i_ref < i_if, "the RETROGL_DOT3PAL=0 path no longer comes first"
    m = re.search(r"if \(fxd3s_on\)\s*r = fxd3s_prepare\(.*?&fxd3s_cache,.*?\);\s*else\s*"
                  r"r = fxd3p_prepare\(.*?&fxd3p_cache,.*?\);", body, re.S)
    assert m, "fxd3_ensure does not choose between the two prepares on fxd3s_on"
    assert "if (fxd3s_on && !fxd3p_flat(key, vertex)) fxd3s_built++;" in _flat(body)
    assert "static fxd3s_cache_t fxd3s_cache;" in _code("fxsetup.c")


def test_fxapi_logs_the_switch_after_reading_it_and_the_totals():
    code = _code("fxapi.c")
    create = _function(code, "fxMesaCreateContext")
    i_read, i_log = create.find("fxSetupShadowReset();"), create.find('"d3palsse: RETROGL_D3PALSSE=')
    assert 0 <= i_read < i_log, "the switch is logged before it is read (or not at all)"
    assert ('rgl_log("d3palsse: RETROGL_D3PALSSE=%d%s (fxd3psse.h) - %s", fxd3s_cfg == FXDM_ON,'
            in create)
    for word in ("fxd3p_mode_cur == FXD3P_REF", "fxd3s_on", "CPUID reports no SSE"):
        assert word in create[i_log:i_log + 900], word
    destroy = _flat(_function(code, "fxMesaDestroyContext"))
    assert re.search(r'if \(fxem_scope && fxd3p_built\) rgl_log\("d3palsse totals: '
                     r'RETROGL_D3PALSSE=%d - %lu of the %lu palette\(s\) built above ".*?'
                     r'fxd3s_on, fxd3s_built, fxd3p_built\);', destroy), "no totals line"
    drv = _code("fxdrv.h")
    assert "extern int fxd3s_on, fxd3s_known, fxd3s_cfg, fxd3s_cpu;" in drv
    assert "extern unsigned long fxd3s_built;" in drv


# ---- the native test at the ICD's optimisation ------------------------------------------------

def test_the_native_test_passes_at_the_icds_optimisation(tmp_path):
    if CC is None:
        pytest.skip("no host gcc - test_icd_d3palsse.c was NOT built at -O2 -ffast-math -msse")
    exe = tmp_path / "test_icd_d3palsse_o2"
    r = subprocess.run([CC, "-std=c11", "-O2", "-ffast-math", "-msse", "-Wall", "-I", str(NATIVE),
                        "-I", str(NATIVE / "stubs"), str(NATIVE / "test_icd_d3palsse.c"), "-lm",
                        "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, (r.stdout[-4000:] + r.stderr[-2000:])


# ---- the builders as the ICD's compiler builds them ------------------------------------------

def _doom3_palette():
    """tests/native/test_icd_d3palsse.c doom3_palette, the same doubles"""
    import math
    c2o = [0] * 16
    for i in range(8):
        f = (i + 1) / 8.5
        y = 1.0 - math.sqrt(1.0 - f * f)
        c2o[7 - i] = 127 - int(y * 127 + 0.5)
        c2o[8 + i] = 128 + int(y * 127 + 0.5)
    pal = []
    for i in range(16):
        for j in range(16):
            v0, v1 = (c2o[i] - 127.5) / 128, (c2o[j] - 127.5) / 128
            t = 1.0 - (v0 * v0 + v1 * v1)
            v2 = math.sqrt(0 if t < 0 else t)
            r = int(128 + math.floor(127 * v0 + 0.5))
            g = int(128 + math.floor(127 * v1))
            b = int(128 + math.floor(127 * v2))
            pal.append(0xff000000 | (r << 16) | (g << 8) | b)
    pal[255] = 0xff808080
    return pal


def _normcube_keys():
    """tests/native/test_icd_d3palsse.c normcube_keys"""
    import math
    keys = []
    for f in range(6):
        for y in range(32):
            for x in range(32):
                s, t = (x + 0.5) / 16.0 - 1.0, (y + 0.5) / 16.0 - 1.0
                v = [(1, -t, -s), (-1, -t, s), (s, 1, t), (s, -1, -t), (s, -t, 1),
                     (-s, -t, -1)][f]
                ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
                b = [int(128.0 + 127.0 * v[c] / ln) for c in range(3)]
                keys.append((b[0] << 16) | (b[1] << 8) | b[2])
    return keys


def _fixture_header():
    out = ["/* generated by tests/python/test_icd_d3palsse_source.py */"]
    for name, vals in (("fix_d3pal", _doom3_palette()), ("fix_keys", _normcube_keys())):
        out.append(f"static const unsigned int {name}[{len(vals)}] = {{")
        for i in range(0, len(vals), 8):
            out.append("   " + ", ".join(f"0x{v:08x}u" for v in vals[i:i + 8]) + ",")
        out.append("};")
    return "\n".join(out) + "\n"


@pytest.fixture(scope="module")
def mingw_obj(tmp_path_factory):
    """icd_d3palsse_x86_obj.c compiled by mingw with the ICD's flags, against the candidate's
    fxdoom3.h, fxd3pal.h and fxd3psse.h: (dir, object)"""
    if MINGW is None or MNM is None or MOBJDUMP is None:
        pytest.skip("i686-w64-mingw32 gcc/nm/objdump absent - the builders were NOT checked as "
                    "the ICD's compiler builds them")
    d = tmp_path_factory.mktemp("d3palsse_x86")
    for name in ("fxdoom3.h", "fxd3pal.h", "fxd3psse.h"):
        (d / name).write_bytes(_bytes(name))
    obj = d / "obj.obj"
    r = subprocess.run([MINGW, "-c", "-Wall", *ICD_CFLAGS, "-I", str(d),
                        str(HARNESS / "icd_d3palsse_x86_obj.c"), "-o", str(obj)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    und = subprocess.run([MNM, "-u", str(obj)], capture_output=True, text=True).stdout.split()
    assert und == [], f"the object needs {und}: the harness has no C library"
    return d, obj


def _disasm(path, start=None, stop=None):
    """[(addr, mnemonic, operands, [(reloc offset, type, symbol)])] of path's .text (objdump)"""
    args = [MOBJDUMP, "-d", "-r", "--no-show-raw-insn", "-j", ".text"]
    if start is not None:
        args += [f"--start-address=0x{start:x}", f"--stop-address=0x{stop:x}"]
    out = subprocess.run(args + [str(path)], capture_output=True, text=True).stdout
    funcs, cur = {}, None
    for line in out.splitlines():
        m = re.match(r"^([0-9a-f]+) <([^>]+)>:$", line)
        if m:
            cur = funcs.setdefault(m.group(2), [])
            continue
        m = re.match(r"^\s+([0-9a-f]+): (dir32|DISP32|secrel32|rva32)\s+(\S+)", line)
        if m and cur:
            cur[-1][3].append((int(m.group(1), 16), m.group(2), m.group(3)))
            continue
        m = re.match(r"^\s*([0-9a-f]+):\t(\S+)\s*(.*)$", line)
        if m and cur is not None:
            cur.append((int(m.group(1), 16), m.group(2), m.group(3).strip(), []))
    return funcs


SSE1_XMM = {"movups", "movaps", "movss", "movhlps", "movlhps", "movlps", "movhps", "shufps",
            "unpcklps", "unpckhps", "addps", "addss", "subps", "subss", "mulps", "mulss",
            "divps", "divss", "maxps", "maxss", "minps", "minss", "andps", "andnps", "orps",
            "xorps", "cmpps", "cmpss", "cvtsi2ss", "cvtsi2ssl", "cvttss2si", "cvtpi2ps",
            "cvttps2pi", "comiss", "ucomiss", "movmskps", "sqrtps", "sqrtss"}
MMX_OK = {"movq", "movd", "packssdw", "packsswb", "packuswb", "punpcklbw", "punpcklwd",
          "punpckldq", "punpckhbw", "punpckhwd", "punpckhdq", "pxor", "por", "pand", "pandn",
          "paddb", "paddw", "paddd", "psubb", "psubw", "psubd", "pslld", "psllq", "psrld",
          "psrlq", "pcmpeqb", "pcmpeqw", "pcmpeqd", "cvtpi2ps", "cvttps2pi", "pshufw", "pmaxsw",
          "pminsw", "pmaxub", "pminub", "pmulhuw", "pmullw", "pextrw", "pinsrw", "movntq"}
ALIGNED = {"movaps", "movntps", "addps", "subps", "mulps", "divps", "minps", "maxps", "andps",
           "andnps", "orps", "xorps", "sqrtps", "cmpps", "shufps", "unpcklps", "unpckhps"}


def _memory_operand(ops):
    for o in ops.split(",") if "(" not in ops else re.findall(r"[^,(]*\([^)]*\)|[^,]+", ops):
        o = o.strip()
        if o and not o.startswith(("%", "$")):
            return o
    return None


def test_the_builders_as_mingw_builds_them_are_sse1_and_mmx_only(mingw_obj):
    d, obj = mingw_obj
    funcs = _disasm(obj)
    hdr = subprocess.run([MOBJDUMP, "-h", str(obj)], capture_output=True, text=True).stdout
    rdata = re.search(r"\.rdata\s+\S+\s+\S+\s+\S+\s+\S+\s+2\*\*(\d+)", hdr)
    for fn in BUILDERS:
        ins = funcs[fn]
        realigns = any(m == "and" and o == "$0xfffffff0,%esp" for _, m, o, _ in ins)
        last_mmx = max((i for i, (_, m, o, _) in enumerate(ins) if re.search(r"%mm\d", o)),
                       default=-1)
        emms = [i for i, (_, m, _, _) in enumerate(ins) if m == "emms"]
        rets = [i for i, (_, m, _, _) in enumerate(ins) if m.startswith("ret")]
        assert emms and rets and all(any(last_mmx < e < r for e in emms) for r in rets), (
            fn + ": an MMX instruction after the last emms, or a return without it")
        for addr, m, ops, rel in ins:
            where = f"{fn}+0x{addr:x}: {m} {ops}"
            assert not m.startswith("f"), "x87 in a builder (MMX shares its registers): " + where
            assert not m.startswith("call"), "a call in a builder: " + where
            assert m not in ("rcpps", "rcpss", "rsqrtps", "rsqrtss"), where
            if "%xmm" in ops:
                assert m in SSE1_XMM, "not an SSE1 instruction: " + where
            if re.search(r"%mm\d", ops):
                assert m in MMX_OK, "not an MMX (or SSE1 MMX) instruction: " + where
            mem = _memory_operand(ops) if m in ALIGNED else None
            if mem is None:
                continue
            if re.fullmatch(r"0x[0-9a-f]+", mem):
                assert any(t == "dir32" and s == ".rdata" for _, t, s in rel), where
                assert int(mem, 16) % 16 == 0 and rdata and int(rdata.group(1)) >= 4, (
                    "an aligned operand on a constant that is not 16-byte aligned: " + where)
            else:
                assert realigns and mem.endswith("(%esp)"), (
                    "an aligned memory operand the builder does not align itself: " + where +
                    " (the normals are aligned only by fxd3s_slot - with this toolchain their"
                    " loads are movups; re-check the guard before allowing it)")


def test_the_builders_as_mingw_builds_them_are_exact_in_a_32_bit_harness(mingw_obj):
    if CC is None or LD is None or OBJCOPY is None:
        pytest.skip("host gcc / ld / objcopy absent - the 32-bit harness did NOT run")
    d, obj = mingw_obj
    (d / "icd_d3palsse_fix.h").write_text(_fixture_header())
    elf = d / "obj.o"
    r = subprocess.run([OBJCOPY, "-I", "pe-i386", "-O", "elf32-i386", str(obj), str(elf)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("this objcopy cannot turn pe-i386 into elf32-i386 - the harness did NOT run: "
                    + r.stderr.strip())
    drv = d / "drv.o"
    r = subprocess.run([CC, *X86_CFLAGS, "-I", str(d), "-c", str(HARNESS / "icd_d3palsse_x86.c"),
                        "-o", str(drv)], capture_output=True, text=True)
    if r.returncode != 0 and ("-m32" in r.stderr or "elf_i386" in r.stderr):
        pytest.skip("no 32-bit host build - the harness did NOT run: " + r.stderr[-400:])
    assert r.returncode == 0, r.stderr
    exe = d / "icd_d3palsse_x86"
    r = subprocess.run([LD, "-m", "elf_i386", "-static", "-nostdlib", "-e", "_start", "-o",
                        str(exe), str(drv), str(elf)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=600)
    out = r.stdout
    assert r.returncode != 2, "the control failed - this host cannot judge emms:\n" + out
    assert r.returncode == 0 and "RESULT PASS 0" in out, out[-4000:]
    for want in ("ok control: tag word",
                 "ok fxd3s_cpu_sse",
                 "x 6 MXCSR settings x 4 stack offsets: 2352006 sums, 0 differences",
                 "x 4 stack offsets: 90049344 (s, z) pairs, 0 differences",
                 "both builders: 20480 palettes, 0 differences",
                 "10240000 (normal, light) pairs per builder, 0 differences",
                 "nothing outside written: 16 builds",
                 "slots aligned and inside:",
                 "x87 stack kept:"):
        assert want in out, f"missing {want!r}:\n{out}"


# ---- the candidate DLL -----------------------------------------------------------------------

def _sections(path):
    hdr = subprocess.run([MOBJDUMP, "-h", str(path)], capture_output=True, text=True).stdout
    return {m.group(1): (int(m.group(2), 16), int(m.group(3), 16), int(m.group(4), 16))
            for m in re.finditer(r"^\s*\d+\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+[0-9a-f]+\s+"
                                 r"([0-9a-f]+)\s+2\*\*\d+", hdr, re.M)}   # name: (size, vma, off)


def _symbols(path):
    out = subprocess.run([MNM, str(path)], capture_output=True, text=True).stdout
    return {p[2]: int(p[0], 16) for p in (ln.split() for ln in out.splitlines()) if len(p) == 3}


def test_the_candidate_dll_runs_the_harness_code(mingw_obj):
    if not DLL.exists():
        pytest.skip(f"{DLL} absent (it is never committed) - the DLL's builders were NOT compared")
    data = DLL.read_bytes()
    assert hashlib.md5(data).hexdigest()[:8] == "68ab24f1", "not the candidate DLL"
    d, obj = mingw_obj
    odata = obj.read_bytes()
    osec, dsec = _sections(obj), _sections(DLL)
    otext_size, _, otext_off = osec[".text"]
    otext = odata[otext_off:otext_off + otext_size]
    ordata_size, _, ordata_off = osec[".rdata"]
    ordata = odata[ordata_off:ordata_off + ordata_size]
    osym, dsym = _symbols(obj), _symbols(DLL)

    def dll_at(va, n):
        for size, vma, off in dsec.values():
            if vma <= va and va + n <= vma + size:
                return data[off + va - vma:off + va - vma + n]
        raise AssertionError(f"0x{va:x} is in no section of {DLL.name}")

    funcs = _disasm(obj)
    for fn in BUILDERS:
        ins = funcs[fn]
        start, end = osym[fn], max(a for a, m, _, _ in ins if m.startswith("ret")) + 1
        mine = bytearray(otext[start:end])
        theirs = bytearray(dll_at(dsym[fn], end - start))
        n_const = 0
        for addr, m, ops, rel in ins:
            for off, typ, sym in rel:
                assert typ == "dir32" and sym == ".rdata", f"{fn}: a {typ} to {sym}"
                k = off - start
                addend = int.from_bytes(mine[k:k + 4], "little")
                va = int.from_bytes(theirs[k:k + 4], "little")
                size = 4 if m.endswith("ss") else 16
                assert dll_at(va, size) == ordata[addend:addend + size], (
                    f"{fn}+0x{addr - start:x} {m}: the DLL's constant at 0x{va:x} is not the "
                    f"harness's")
                if size == 16:
                    assert va % 16 == 0, f"{fn}: the DLL's vector constant 0x{va:x} is unaligned"
                mine[k:k + 4] = theirs[k:k + 4] = b"\0\0\0\0"
                n_const += 1
        assert mine == theirs, f"{fn}: the DLL's code is not the harness's"
        assert n_const == {"_fxd3s_build": 3, "_fxd3s_build_ratio": 6}[fn], (fn, n_const)
    # the switch reader asks CPUID leaf 1 and tests EDX's SSE (bit 25) and MMX (bit 23) together
    rd = [k for k in dsym if k.startswith("_fxDoom3ReadSwitches")]
    text = ""
    for k in rd:
        lo = dsym[k]
        hi = min((v for v in dsym.values() if v > lo), default=lo + 0x4000)
        out = subprocess.run([MOBJDUMP, "-d", "--no-show-raw-insn", f"--start-address=0x{lo:x}",
                              f"--stop-address=0x{hi:x}", str(DLL)], capture_output=True,
                             text=True).stdout
        text += out
    assert "cpuid" in text and re.search(r"and\s+\$0x2800000,%e[a-d]x", text), (
        "the DLL's fxDoom3ReadSwitches does not test CPUID's SSE and MMX bits")
    assert b"[voodoo-cleanroom 0.1.105-d3sse]" in data and b"RETROGL_D3PALSSE" in data


def test_the_evidence_folder_holds_what_its_md5sums_say():
    sums = EVID / "MD5SUMS"
    if not sums.exists():
        pytest.skip("perf_1221/icd0105_d3sse/MD5SUMS absent - NOT checked")
    n = 0
    for line in sums.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        md5, name = line.split(None, 1)
        p = EVID / name.strip()
        if name.strip().endswith(".dll"):
            assert md5[:8] in name, f"{name}: its name does not carry its md5"
        if not p.exists():
            continue                                   # a DLL is untracked: not in a plain clone
        assert hashlib.md5(p.read_bytes()).hexdigest() == md5, name
        n += 1
    if not n:
        # MD5SUMS names only the DLL, and the DLL is never committed: a clean checkout (the push
        # worktree, CI) has none of it. That is not a pass either, so say so.
        pytest.skip("perf_1221/icd0105_d3sse: no file MD5SUMS names is in this checkout "
                    "(the DLL lives on the dev host only) - NOT checked")
