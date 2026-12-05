"""Our Voodoo 2 (cvg) Glide 2 for a plain Pentium - the fixes that made it run.

Fork voidsstr/retro3dfx-glide branch `voodoo2` (38d0bfc and on), built by
voodoo-cleanroom/voodoo2/build-v2.sh. Verified on .243 (Compaq Deskpro 2000,
P54C 166, Win98 SE, Voodoo 2 12 MB) 2026-12-05: before the volatile/fence fix
every grSstQueryBoards hung forever in sst1InitDacDetect (FX_V2_TRACE showed the
last step; the disassembly showed the status register read ONCE, before the
loop). After: glide2probe open/60 swaps/close OK, Quake II timedemo 25.2/23.6 fps
(stock 3dfx 3.02.02: 24.0/23.4).

Reads the fork clone under voodoo-cleanroom/build/retro3dfx-glide-v2
(gitignored) and SKIPS loudly when it is absent.
"""
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

CR = Path(__file__).resolve().parents[2] / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
TREE = next((p / "build/retro3dfx-glide-v2/glide2x/cvg" for p in (CR, MAIN_CR)
             if (p / "build/retro3dfx-glide-v2/glide2x/cvg").is_dir()), None)
OUT = CR / "voodoo2/out"


def src(rel):
    if TREE is None:
        pytest.skip("retro3dfx-glide-v2 clone absent - Voodoo 2 fixes NOT checked "
                    "(git worktree add voodoo-cleanroom/build/retro3dfx-glide-v2 voodoo2)")
    return (TREE / rel).read_text(errors="replace")


# ---- the hang: gcc hoisted the status read out of the idle loop ----------------

def test_mmio_get_set_are_volatile():
    h = src("incsrc/fxhal.h")
    assert "#define GET(s) (*(volatile FxU32 *)&(s))" in h
    assert "#define SET(d,s) (*(volatile FxU32 *)&(d)) = (s)" in h
    # the OLD plain-lvalue form is gone
    assert "\t#define GET(s) s\n" not in h
    u = src("init/util.c")
    assert "#define GET(s)       (*(volatile FxU32 *)(s))" in u


def test_gcc_p6fence_is_volatile_with_memory_clobber():
    h = src("init/sst1init.h")
    gcc = h.split("#elif defined(__GNUC__) && (defined(__i386__) || defined(__x86_64__))", 1)[1][:400]
    assert "__asm__ __volatile__" in gcc and '"memory"' in gcc


def test_idle_fbi_loop_is_bounded():
    u = src("init/util.c")
    body = u.split("FX_EXPORT FxBool FX_CSTYLE sst1InitIdleFBINoNOP(FxU32 *sstbase)", 1)[1][:1800]
    assert "if(++spins > 0x100000)" in body
    assert "return(FXFALSE);" in body


def test_built_idle_loop_rereads_status_each_iteration():
    """The binary check that caught the bug: inside sst1InitIdleFBINoNOP every
    fence (xchg) must be followed by a fresh load of the status register."""
    dll = OUT / "glide2x_v2.dll"
    od = shutil.which("i686-w64-mingw32-objdump")
    if not dll.is_file() or not od:
        pytest.skip("glide2x_v2.dll or mingw objdump absent - run build-v2.sh")
    asm = subprocess.run([od, "-d", str(dll)], capture_output=True, text=True).stdout
    fn = asm.split("<_sst1InitIdleFBINoNOP@4>:", 1)[1].split("\n\n", 1)[0]
    lines = [l.split("\t")[-1].strip() for l in fn.splitlines() if "\t" in l]
    xchg = [i for i, l in enumerate(lines) if l.startswith("xchg") and "%eax,0x" in l]
    assert xchg, "no fence in the loop"
    for i in xchg:
        assert lines[i + 1].startswith("mov    (%"), "fence not followed by a status load: %r" % lines[i + 1]


# ---- MTRRs on a CPU that has none -------------------------------------------

def test_caching_skips_mtrr_without_cpuid_mtrr_bit():
    c = src("init/sst1init.c")
    assert "static FxBool sst1InitCpuHasMtrr(void)" in c
    assert "(edx & (1UL << 12))" in c
    fn = c.split("sst1InitCaching(FxU32* sstBase, FxBool enableP)\n{", 1)[1][:900]
    assert "if (enableP && !sst1InitCpuHasMtrr())" in fn


# ---- fxgasm offsets from the TARGET compiler ------------------------------------

def test_fxgasm_cross_offsets_are_32bit():
    inl = src("glide/src/fxinline.h") if TREE and (TREE / "glide/src/fxinline.h").is_file() else None
    if inl is None:
        pytest.skip("fxinline.h not generated - run build-v2.sh")
    # 0x40 two-byte fog entries (the 64-bit host fxgasm wrote 0x80)
    assert "#define kInternalFogTableEntryCount 0x40" in inl
    asmh = (TREE / "glide/src/fxgasm.h").read_text()
    reg = [l for l in asmh.splitlines() if l.startswith("reg_ptr")]
    assert reg and reg[0].split()[-1] == "00000004h", reg   # 64-bit host: 08h


# ---- pow() without CMOV/FCOMI ------------------------------------------------

def test_p5_pow_matches_libm():
    p = TREE / "init/p5math.c" if TREE else None
    cc = shutil.which("gcc")
    if p is None or not p.is_file() or not cc:
        pytest.skip("p5math.c or gcc absent")
    with tempfile.TemporaryDirectory() as d:
        drv = Path(d) / "t.c"
        # p5math.c includes <math.h> itself; rename its pow AFTER that header
        # so the host libm's declaration is left alone
        wrap = Path(d) / "w.c"
        wrap.write_text('#include <math.h>\n#define pow p5_pow\n#include "%s"\n' % p)
        drv.write_text('#include <stdio.h>\ndouble p5_pow(double,double);\n'
                       'int main(void){double xs[]={0.0,0.001,0.25,0.5,0.73,1.0,2.0,10.0};'
                       'double ys[]={0.0,0.4545,0.769,1.0,1.3,2.2,3.0,-1.5};'
                       'for(int i=0;i<8;i++)for(int j=0;j<8;j++)'
                       'printf("%.17g %.17g %.17g\\n",xs[i],ys[j],p5_pow(xs[i],ys[j]));'
                       'printf("%.17g\\n",p5_pow(-2.0,3.0));return 0;}\n')
        exe = Path(d) / "t"
        r = subprocess.run([cc, "-O1", "-fno-builtin", str(wrap), str(drv), "-o", str(exe), "-lm"],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout.split("\n")
    for line in out[:64]:
        x, y, v = map(float, line.split())
        want = math.pow(x, y) if not (x == 0.0 and y < 0) else math.inf
        if math.isinf(want):
            assert math.isinf(v)
        else:
            assert abs(v - want) <= 1e-12 * max(1.0, abs(want)), (x, y, v, want)
    assert float(out[64]) == -8.0


# ---- image quality: the output filter threshold ----------------------------------

def test_video_filter_default_threshold_covers_a_dither_step():
    """One RGB565 dither step is 8/4/8 in 8-bit terms. The 3dfx default
    0x080408 sat ON that step; ours is 3dfx's own commented-out 0x180c18."""
    v = src("init/video.c")
    blk = v.split('GETENV(("SSTV2_VIDEO_FILTER_THRESHOLD"))', 1)[1][:1500]
    assert "ISET(sst->videoFilterRgbThreshold, 0x180c18);" in blk
    assert "ISET(sst->videoFilterRgbThreshold, 0x080408);" not in blk
    thr = 0x180c18
    r, g, b = thr >> 16, (thr >> 8) & 0xFF, thr & 0xFF
    assert r > 8 and g > 4 and b > 8          # strictly above one dither step
