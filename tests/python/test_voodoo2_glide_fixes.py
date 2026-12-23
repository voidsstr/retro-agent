"""Our Voodoo 2 (cvg) Glide 2 for a plain Pentium - the fixes that made it run.

Fork voidsstr/retro3dfx-glide branch `voodoo2` (38d0bfc and on), built by
voodoo-cleanroom/voodoo2/build-v2.sh. Verified on .243 (Compaq Deskpro 2000,
P54C 166, Win98 SE, Voodoo 2 12 MB) 2026-12-05: before the volatile/fence fix
every grSstQueryBoards hung forever in sst1InitDacDetect (FX_V2_TRACE showed the
last step; the disassembly showed the status register read ONCE, before the
loop). After: glide2probe open/60 swaps/close OK, Quake II timedemo 25.2/23.6 fps
(stock 3dfx 3.02.02: 24.0/23.4).

Reads the fork at fork_source_support.V2_PIN, from the gitignored clone under
voodoo-cleanroom/build/retro3dfx-glide-v2, and SKIPS loudly when there is none.
"""
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

CR = Path(__file__).resolve().parents[2] / "voodoo-cleanroom"
# The fork's source AT fss.V2_PIN: the clone's working tree when its HEAD contains the
# pin, else that commit exported from the clone's object store (fss.v2_fork) - so a
# clone on an older branch tests the pinned source instead of failing on what it lacks.
FORK, FORK_GIT, FORK_WHY = fss.v2_fork(CR.parent)
TREE = FORK / "glide2x/cvg" if FORK else None
TREE3 = FORK / "glide3x/cvg" if FORK else None
OUT = CR / "voodoo2/out"
OUT_WHY = fss.v2_out_why(OUT, FORK_GIT)    # DLLs built from a tree older than the pin


def src(rel):
    if TREE is None:
        pytest.skip(FORK_WHY + " - Voodoo 2 fixes NOT checked")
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
    # the shipped DLL is stripped (build-v2.sh); .full keeps the symbols
    dll = OUT / "glide2x_v2.dll.full"
    if not dll.is_file():
        dll = OUT / "glide2x_v2.dll"
    od = shutil.which("i686-w64-mingw32-objdump")
    if not dll.is_file() or not od:
        pytest.skip("glide2x_v2.dll or mingw objdump absent - run build-v2.sh")
    if OUT_WHY:
        pytest.skip(OUT_WHY)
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


# ======================================================================
# 2026-12-19, fork branch voodoo2-g3: Glide 3 for cvg, our splash, bounded
# waits (G3), FX_V2_SHOT. Built by build-v2.sh; NOT yet run on hardware.
# ======================================================================

def src3(rel):
    if TREE3 is None:
        pytest.skip(FORK_WHY + " - Glide 3 fixes NOT checked")
    return (TREE3 / rel).read_text(errors="replace")


def both(rel_g2, rel_g3=None):
    """(name, text) for the same file in the Glide 2 and Glide 3 cvg trees."""
    return [("glide2x", src(rel_g2)), ("glide3x", src3(rel_g3 or rel_g2))]


def test_glide3_carries_every_p5_fix():
    h = src3("incsrc/fxhal.h")
    assert "#define GET(s) (*(volatile FxU32 *)&(s))" in h
    assert "#define SET(d,s) (*(volatile FxU32 *)&(d)) = (s)" in h
    u = src3("init/util.c")
    assert "#define GET(s)       (*(volatile FxU32 *)(s))" in u
    gcc = src3("init/sst1init.h").split(
        "#elif defined(__GNUC__) && (defined(__i386__) || defined(__x86_64__))", 1)[1][:400]
    assert "__asm__ __volatile__" in gcc and '"memory"' in gcc
    c = src3("init/sst1init.c")
    assert "if (enableP && !sst1InitCpuHasMtrr())" in c
    assert (TREE3 / "init/p5math.c").is_file()
    mk = src3("glide3/src/Makefile.mingw")
    assert "../../init/p5math.o" in mk
    assert 'sh fxgasm_cross.sh "$(CC)" "$(CFLAGS)"' in mk
    assert "ISET(sst->videoFilterRgbThreshold, 0x180c18);" in src3("init/video.c")


def test_glide3_fxgasm_cross_offsets_are_32bit():
    sh = src3("glide3/src/fxgasm_cross.sh")
    assert "kGCStateInvalid" in sh and "kCurGCOffset" in sh
    inl = TREE3 / "glide3/src/fxinline.h"
    if not inl.is_file():
        pytest.skip("glide3x fxinline.h not generated - run build-v2.sh")
    t = inl.read_text()
    # measured from the target compiler 2026-12-19; a 64-bit host fxgasm gives
    # other values (it gave reg_ptr 0x08 and fog 0x80 for Glide 2)
    assert "#define kCurGCOffset 0x2CUL" in t
    assert "#define kTriProcOffset 0x344UL" in t
    assert "#define kGCStateInvalid 0x280UL" in t
    assert "#define kInternalFogTableEntryCount 0x40" in t


# ---- G3: no wait on the chip may spin forever ------------------------------------

def _spin_limits():
    h = (FORK / "swlibs/fxmisc/v2trace.h").read_text() if FORK else pytest.skip(FORK_WHY)
    import re
    lim = int(re.search(r"#define V2_SPIN_LIMIT\s+(0x[0-9A-Fa-f]+)", h).group(1), 16)
    wed = int(re.search(r"#define V2_SPIN_WEDGED\s+(0x[0-9A-Fa-f]+)", h).group(1), 16)
    return lim, wed


def test_spin_limit_is_seconds_not_microseconds():
    lim, wed = _spin_limits()
    # one PCI status read is ~0.5-1 us: >= 1M reads is >= ~1 s, far past any
    # real wait (a fill is ms, a vsync 16 ms); < 64M keeps a hang under a minute
    assert 0x100000 <= lim < 0x4000000
    assert 0 < wed <= 0x10000 and wed < lim


def test_every_chip_wait_is_bounded_in_both_trees():
    for name, f in both("glide/src/fifo.c", "glide3/src/fifo.c"):
        assert 'sst1InitNoteWedged("_FifoMakeRoom"' in f, name
        assert "v2limit = sst1InitSpinLimit()" in f, name
    for name, g in both("glide/src/gglide.c", "glide3/src/gglide.c"):
        assert 'sst1InitNoteWedged("grBufferSwap pending"' in g, name
        assert "while (grBufferNumPending() > 6)\n    ;" not in g, name   # the old spin
    for name, u in both("init/util.c"):
        for where in ("sst1InitIdleLoop", "sst1InitPciFifoIdleLoop", "sst1InitIdleFBI",
                      "sst1InitClearSwapPending vsync"):
            assert 'sst1InitNoteWedged("%s"' % where in u, (name, where)
        assert "volatile FxU32 sst1InitWedged = 0;" in u, name
    for name, v in both("init/video.c"):
        assert 'sst1InitNoteWedged("sst1InitMonitorDetect vsync"' in v, name
        assert 'sst1InitNoteWedged("sst1InitMonitorDetect beam"' in v, name


def test_wedge_state_clears_at_init_and_shutdown():
    for name, c in both("init/sst1init.c"):
        shut = c.split("FX_EXPORT FxBool FX_CSTYLE sst1InitShutdown(FxU32 *sstbase)", 1)[1]
        shut = shut[:shut.index("\n}\n")]
        assert "sst1InitClearWedged();" in shut, name
        reg = c.split("FX_EXPORT FxBool FX_CSTYLE sst1InitRegisters(FxU32 *sstbase)", 1)[1][:1200]
        assert "sst1InitClearWedged();" in reg, name


# ---- the splash is ours: no 3dfx art, no plugin -------------------------------------

PIN = Path(__file__).resolve().parents[1] / "native/vcrsplash_pin.h"


def test_splash_is_compiled_in_from_our_art():
    if FORK is None:
        pytest.skip(FORK_WHY + " - splash NOT checked")
    art = FORK / "swlibs/fxmisc/vcrsplash_art.h"     # at the pin: absent is a regression
    # the same art as the V5's splash plugin, byte for byte
    assert art.read_bytes() == PIN.read_bytes()
    for name, g in both("glide/src/gsplash.c", "glide3/src/gsplash.c"):
        assert '#include "vcrsplash_art.h"' in g, name
        assert '#include "splshdat.c"' not in g, name          # 3dfx's logo mesh + textures
        assert "vs_frame(L, t_ms, vs_verts, VS_MAX_TRIS)" in g, name
        assert "QueryPerformanceCounter" in g, name
    for rel in ("glide2x/cvg/glide/src/splshdat.c", "glide3x/cvg/glide3/src/splshdat.c",
                "glide2x/cvg/glide/src/banner.inc", "glide3x/cvg/glide3/src/banner.inc"):
        assert not (FORK / rel).exists(), rel


def test_no_splash_plugin_is_loaded():
    import re
    for name, g in both("glide/src/gsst.c", "glide3/src/gsst.c"):
        code = re.sub(r"/\*.*?\*/", "", g, flags=re.S)
        assert not re.search(r'LoadLibrary\w*\s*\(\s*"3dfxspl', code, re.I), name
        assert "grSplash(0.0f, 0.0f," in code, name      # the built-in one still plays
    for name, mk in both("glide/src/Makefile.mingw", "glide3/src/Makefile.mingw"):
        assert "-DGLIDE_SPLASH" in mk, name
        assert "-DGLIDE_PLUG" not in mk.replace("no -DGLIDE_PLUG", ""), name


def _old_art_bytes():
    """The art the signatures must come from: the fork's cvg sources before
    voodoo2-g3 deleted them (commit 83ca6d9)."""
    import re, struct
    def show(rel):
        if FORK_GIT is None:
            pytest.skip(FORK_WHY)
        r = subprocess.run(["git", "-C", str(FORK_GIT), "show", "83ca6d9:" + rel],
                           capture_output=True, text=True)
        if r.returncode:
            pytest.skip("fork history unavailable")
        return r.stdout
    sd = show("glide2x/cvg/glide/src/splshdat.c")
    def arr(name):
        i = sd.index(name); j = sd.index("{", i); return sd[j + 1:sd.index("};", j)]
    blobs = []
    for name in ("text_3dfinfo_image[]", "hilite_3dfinfo_image[]"):
        blobs.append(bytes(int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\b\d+\b", arr(name))))
    fl = [float(x) for x in re.findall(r"-?\d+\.\d+(?:e-?\d+)?", arr("vert_0[]"))]
    blobs.append(struct.pack("<%df" % len(fl), *fl))
    ban = show("glide2x/cvg/glide/src/banner.inc")
    sh = [int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{4})", ban)]
    blobs.append(struct.pack("<%dH" % len(sh), *sh))
    return blobs


def _signatures():
    rows = [l.split() for l in (CR / "voodoo2/art-signatures.txt").read_text().splitlines()
            if l.strip() and not l.startswith("#")]
    return [(n, bytes.fromhex(h)) for n, h in rows]


def test_art_signatures_really_are_3dfx_art():
    """The check must be able to fail: every signature is a window of 3dfx's
    own splash or banner data."""
    if FORK is None:
        pytest.skip("no fork clone")
    blobs = _old_art_bytes()
    sigs = _signatures()
    assert len(sigs) == 4
    for (name, sig), blob in zip(sigs, blobs):
        assert len(sig) == 32 and sig in blob, name


def test_built_dlls_carry_no_3dfx_art():
    dlls = [OUT / n for n in ("glide2x_v2.dll", "glide2x_v2_c.dll", "glide3x_v2.dll")]
    if not all(d.is_file() for d in dlls):
        pytest.skip("Voodoo 2 DLLs not built - run build-v2.sh")
    if OUT_WHY:
        pytest.skip(OUT_WHY)
    sigs = _signatures()
    for d in dlls:
        data = d.read_bytes()
        assert [n for n, s in sigs if s in data] == [], d.name


# ---- FX_V2_SHOT: the frame capture's arithmetic ------------------------------------

def test_v2shot_converts_and_lays_out_a_bmp():
    if FORK is None:
        pytest.skip(FORK_WHY + " - FX_V2_SHOT NOT checked")
    hdr = FORK / "swlibs/fxmisc/v2shot.h"            # at the pin: absent is a regression
    cc = shutil.which("gcc")
    if not cc:
        pytest.skip("gcc absent - FX_V2_SHOT NOT checked")
    drv = r"""
#include <stdio.h>
#include <string.h>
#include "%s"
int main(void){
  unsigned long l[8]; unsigned char h[54], row[16]; unsigned short px[3] = {0xffff, 0x0000, 0xf800};
  unsigned n = v2shot_parse_list(" 30,300;900, x", l, 8);
  printf("%%u %%lu %%lu %%lu\n", n, l[0], l[1], l[2]);
  printf("%%d %%d\n", v2shot_wanted(l, n, 300), v2shot_wanted(l, n, 31));
  printf("%%lu %%lu\n", v2shot_row_bytes(640), v2shot_row_bytes(3));
  printf("%%lu\n", v2shot_bmp_header(h, 640, 480));
  printf("%%c%%c %%u %%u %%u\n", h[0], h[1], h[18] | (h[19] << 8), h[22] | (h[23] << 8), h[28]);
  memset(row, 0xAA, sizeof row);
  v2shot_565_row(px, 3, row);
  for (int i = 0; i < 12; i++) printf("%%02x", row[i]); printf("\n");
  n = v2shot_parse_list("", l, 8); printf("%%u\n", n);
  return 0; }
""" % hdr
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / "t.c"; c.write_text(drv)
        exe = Path(d) / "t"
        r = subprocess.run([cc, "-O1", str(c), "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout.splitlines()
    assert out[0] == "3 30 300 900"
    assert out[1] == "1 0"
    assert out[2] == "1920 12"                 # 3 px * 3 B = 9 -> padded to 12
    assert out[3] == str(54 + 1920 * 480)
    assert out[4] == "BM 640 480 24"
    # white -> ffffff, black -> 000000, pure red -> BGR 0000ff; pad zeroed (was 0xAA)
    assert out[5] == "ffffff" "000000" "0000ff" "000000"
    assert out[6] == "0"


# ======================================================================
# 2026-12-19: Glide 3 stopped 86Box at Quake II's first triangle through
# 3dfxvgl - "Bad CMDFIFO packet 437fffff". Found by freezing the emulator at
# the fault and walking its frame-buffer memory (voodoo2/tools/vmsup.py,
# fifoparse.py): the packet before it was a triangle with mask A+Wb+ST1 and
# the packed-colour bit, 6 words a vertex. The chip takes the packed word
# under RGB OR A (3dfx's own register path: `if (hasColor || hasAlpha)`);
# 86Box reads it only under RGB, so it read 5, and took the third vertex's
# T (255.99998f = 0x437fffff) as the next header.
# ======================================================================

def _fifoparse():
    import importlib.util
    p = CR / "voodoo2/tools/fifoparse.py"
    if not p.is_file():
        pytest.skip("voodoo2/tools/fifoparse.py absent")
    spec = importlib.util.spec_from_file_location("fifoparse", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _chip_pkt3_words(h):
    """Packet-3 length as the Voodoo 2 reads it: one packed ARGB word when the
    packed-colour bit is set and RGB or A is in the mask."""
    nv, mask, pc = (h >> 6) & 0xF, (h >> 10) & 0xFF, bool(h & (1 << 28))
    per = 2
    if pc:
        per += 1 if mask & 3 else 0
    else:
        per += (3 if mask & 1 else 0) + (1 if mask & 2 else 0)
    per += sum(w for bit, w in ((2, 1), (3, 1), (4, 1), (5, 2), (6, 1), (7, 2)) if mask & (1 << bit))
    return 1 + nv * per + ((h >> 29) & 7)


# the faulting packet, as the dump held it at 0x1c3a0c (3 vertices x
# x, y, ARGB, W, S, T), and the header of the packet after it
FAULT_PKT = [0x120228C3,
             0x00000000, 0xBD800000, 0xFFFFFFFF, 0x3F800000, 0x04000000, 0x04000000,
             0x44200000, 0xBD800000, 0xFFFFFFFF, 0x3F800000, 0x43800000, 0x04000000,
             0x44200000, 0x43EFF800, 0x00000000, 0x3F800000, 0x43800000, 0x437FFFFF,
             0x120228C3]


def test_86box_and_the_chip_disagree_on_alpha_only_packed_colour():
    fp = _fifoparse()
    import struct
    old = FAULT_PKT[0]
    fixed = old | (1 << 10)                       # + SST_SETUP_RGB
    blob = b"".join(struct.pack("<I", w) for w in FAULT_PKT)

    def next_header(hdr):
        b = struct.pack("<I", hdr) + blob[4:]
        n, _ = fp.pkt_words(b, 0, hdr)
        return n, struct.unpack_from("<I", b, 4 * n)[0] if 4 * n < len(b) else None

    # the old header: 86Box (fifoparse mirrors it) reads 16 words, the chip 19
    n86, nxt = next_header(old)
    assert (n86, _chip_pkt3_words(old)) == (16, 19)
    assert nxt == 0x3F800000                      # ...then NOP, NOP, and 0x437fffff
    # with RGB set as well both read 19, and the next word is the real header
    n86, nxt = next_header(fixed)
    assert (n86, _chip_pkt3_words(fixed)) == (19, 19)
    assert nxt == 0x120228C3


def test_alpha_only_packed_colour_also_sets_the_rgb_bit():
    g = src3("glide3/src/gglide.c")
    blk = g.split("else if (!(i & STATE_REQUIRES_IT_DRGB)) {", 1)[1]
    blk = blk[:blk.index("\n    }\n")]
    assert "gc->tsuDataList[curTriSize] = gc->state.vData.pargbInfo.offset;" in blk
    assert "gc->cmdTransportInfo.paramMask |= SST_SETUP_RGB;" in blk
    # still ONE data-list entry: the packed word, not three float colours
    assert blk.count("tsuDataList[") == 1


# ---- the FIFO and swap waits count only polls that see no progress ------------------

def _wait_model(polls_per_word, limit, progress_only):
    """Spins until a give-up for a FIFO whose reader advances one word every
    polls_per_word polls (0 = never), counted the old way or the new way."""
    spins = 0
    for poll in range(1, 50 * limit):
        moved = polls_per_word and poll % polls_per_word == 0
        if progress_only and moved:
            spins = 0
            continue
        spins += 1
        if spins > limit:
            return poll
    return None


def test_a_slow_drain_is_not_a_hang_but_a_stuck_reader_is():
    assert _wait_model(10, 1000, progress_only=False) == 1001   # old: gave up on a busy chip
    assert _wait_model(10, 1000, progress_only=True) is None    # new: never, while it moves
    assert _wait_model(0, 1000, progress_only=True) == 1001     # and still bounded when stuck


def test_waits_reset_on_progress_in_both_trees():
    for name, f in both("glide/src/fifo.c", "glide3/src/fifo.c"):
        body = f.split('sst1InitNoteWedged("_FifoMakeRoom"', 1)[0][-1500:]
        assert "if (curReadDist != 0) {\n          v2spins = 0;" in body, name
        assert "} else if (++v2spins > v2limit) {" in body, name
        assert '#include "v2trace.h"' in f, name
    for name, g in both("glide/src/gglide.c", "glide3/src/gglide.c"):
        # the swap wait's progress is the FIFO read pointer: the pending count
        # is 3 bits and the loop only runs at 7, so it cannot show progress
        w = g.split('sst1InitNoteWedged("grBufferSwap pending"', 1)[0][-900:]
        assert "while (grBufferNumPending() > 6) {" in w, name
        assert "v2now = (FxU32)HW_FIFO_PTR(FXTRUE);" in w, name
        assert "if (v2now != v2rp) {" in w and "sst1InitClearWedged();" in w, name


def test_glide2_never_packs_alpha_alone():
    # Glide 2 meets the same rule the other way: with only alpha in the mask it
    # drops the packed bit and sends a float alpha, in both header paths. 3dfx's
    # shipped Glide 3 instead sends RGB+A (64 snapshots of its FIFO, 2026-12-19:
    # 0 alpha-only packed headers), which is what our Glide 3 now does.
    g = src("glide/src/gglide.c")
    # the definition to its own end: a comment inside it may name _grRebuildDataList (e2706dd's does)
    hdr = g.rsplit("_grUpdateTriPacketHdr(FxU32 paramMask,", 1)[1].split("#endif /* GLIDE_HW_TRI_SETUP */", 1)[0]
    assert hdr.count("paramMask &= ~SSTCP_PKT3_PACKEDCOLOR;") == 2
    assert "gc->cmdTransportInfo.paramMask = paramMask;" in hdr


# ======================================================================
# 2026-12-20: FX_V2_PROF (fork swlibs/fxmisc/v2prof.h) - a sampling profiler
# inside both cvg Glides. .243 is a P166 and CPU-bound: Quake II runs the same
# frame rate at 640x480 and 800x600, and Windows 98 has no profiler to say
# whether the time is the game's, 3dfx's MiniGL's, our Glide's or the
# kernel's. The file it writes is the MesaFX ICD's fxprof format, so
# scripts/benchmarks/icdprof.py reads it (v2run.py --prof fetches it).
# ======================================================================

def _v2prof_h():
    if FORK is None:
        pytest.skip(FORK_WHY + " - FX_V2_PROF NOT checked")
    h = FORK / "swlibs/fxmisc/v2prof.h"              # at the pin: absent is a regression
    assert h.is_file(), h
    return h


def test_v2prof_table_gate_and_number_parse():
    hdr = _v2prof_h()
    cc = shutil.which("gcc")
    if not cc:
        pytest.skip("gcc absent - FX_V2_PROF helpers NOT checked")
    drv = r"""
#include <stdio.h>
#include <string.h>
#include "%s"
static v2prof_table t;
int main(void){
  unsigned long k, n = 0, c = 0, want, a, got = 0;
  v2prof_add(&t, 0x10001234UL); v2prof_add(&t, 0x10001234UL); v2prof_add(&t, 0x10005678UL);
  for (k = 0; k < V2PROF_SLOTS; k++) if (t.eip[k]) { n++; if (t.eip[k] == 0x10001234UL) c = t.cnt[k]; }
  printf("%%lu %%lu %%lu\n", n, c, t.dropped);
  { int r0 = v2prof_add(&t, 0); printf("%%d %%lu\n", r0, t.dropped); }
  memset(&t, 0, sizeof t);
  want = v2prof_hash(0x00400000UL);
  for (a = 0x00400000UL; got < V2PROF_PROBES + 3 && a < 0x80000000UL; a++)
    if (v2prof_hash(a) == want) { v2prof_add(&t, a); got++; }
  printf("%%lu %%lu\n", got, t.dropped);
  printf("%%d %%d %%d %%d %%d\n", v2prof_gate(1100, 1000, 1), v2prof_gate(1101, 1000, 1),
         v2prof_gate(1050, 1000, 0), v2prof_gate(0x10UL, 0xfffffff0UL, 1), v2prof_gate(1000, 1000, 1));
  printf("%%lu %%lu %%lu %%lu %%lu\n", v2prof_parse_ulong("1200"), v2prof_parse_ulong(" 42x"),
         v2prof_parse_ulong(""), v2prof_parse_ulong(NULL), v2prof_parse_ulong("99999999999"));
  printf("%%lu\n", v2prof_hash(0x1234UL) == v2prof_hash(0x1234UL + 0x100000000ULL * (sizeof(long) > 4)));
  return 0; }
""" % hdr
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / "t.c"
        c.write_text(drv)
        exe = Path(d) / "t"
        r = subprocess.run([cc, "-O1", "-Wall", str(c), "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout.splitlines()
    assert out[0] == "2 2 0"            # one slot per address, counts kept
    assert out[1] == "0 1"              # EIP 0 is the empty-slot marker: dropped, never stored
    assert out[2] == "67 3"             # one start slot: 64 probes fit, the next 3 are dropped
    # 100 ms is inside the gate, 101 is not; nothing counts before the first swap;
    # the 32-bit tick count wraps
    assert out[3] == "1 0 0 1 1"
    assert out[4] == "1200 42 0 0 999999999"
    assert out[5] == "1"                # the hash sees only the low 32 bits on a 64-bit host


def test_v2prof_is_hooked_at_open_swap_close_shutdown_and_detach_in_both_glides():
    _v2prof_h()
    for tree in (TREE, TREE3):
        if tree is None:
            pytest.skip(FORK_WHY + " - FX_V2_PROF hooks NOT checked")
        src_dir = tree / ("glide/src" if (tree / "glide/src").is_dir() else "glide3/src")
        gsst = (src_dir / "gsst.c").read_text(errors="replace")
        gglide = (src_dir / "gglide.c").read_text(errors="replace")
        gpci = (src_dir / "gpci.c").read_text(errors="replace")
        # after the splash: the splash's own swaps are not the game's frames. It follows the
        # windowsInit that ends a successful open, before BAILOUT - not necessarily on the next
        # line: 7ab0eb3 put V2TC_FORGET() between them in Glide 2, and an adjacency check
        # failed on that (2026-12-20, found when the V2 tests began reading the pin)
        wi = gsst.index("  _GlideRoot.windowsInit = FXTRUE; /* to avoid race with grSstControl() */\n")
        po = gsst.index("  v2prof_open();")
        assert wi < po < gsst.index("BAILOUT:", wi), src_dir
        assert gsst.index("v2prof_open();") > gsst.index("grSplash(0.0f, 0.0f,")
        close = gsst.split("GR_ENTRY(grSstWinClose", 1)[1][:1200]
        assert 'v2prof_snapshot("close");' in close
        swap = gglide.split("GR_ENTRY(grBufferSwap", 1)[1][:900]
        assert "v2prof_swap();" in swap
        shut = gglide.split("GR_ENTRY(grGlideShutdown", 1)[1][:400]
        assert 'v2prof_close("shutdown");' in shut
        det = gpci.split("case DLL_PROCESS_DETACH:", 1)[1][:500]
        assert det.index('v2prof_close("detach");') < det.index("grGlideShutdown();")
        # the implementation is compiled in exactly one file per Glide
        impl = [p.name for p in src_dir.glob("*.c")
                if "#define V2PROF_IMPL" in p.read_text(errors="replace")]
        assert impl == ["gglide.c"], (src_dir, impl)


def test_v2prof_sampler_holds_nothing_while_the_target_is_suspended():
    h = _v2prof_h().read_text()
    loop = h.split("v2prof_main(LPVOID unused)", 1)[1].split("return 0;", 1)[0]
    held = loop.split("SuspendThread(v2prof_target)", 1)[1].split("ResumeThread(v2prof_target)", 1)[0]
    called = set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", held))
    # kernel32's GetThreadContext and a write to a static table: no heap, no CRT,
    # nothing that can wait on a lock (on Windows 9x, the Win16Mutex) the
    # suspended thread may hold
    assert called <= {"if", "GetThreadContext", "v2prof_add"}, called
    # Windows 95/98 refuse CreateThread with lpThreadId NULL (error 87)
    assert re.search(r"CreateThread\(NULL, 0, v2prof_main, NULL, 0, &tid\)", h)
    # winmm is LoadLibrary'd: the Glide gains no import
    assert 'LoadLibraryA("winmm.dll")' in h


def test_v2prof_header_line_is_read_by_icdprof():
    h = _v2prof_h().read_text()
    fmt = re.search(r'wsprintfA\(line, "(# retrogl fxprof v1 [^"]*)"\s*"([^"]*)"', h)
    assert fmt, "the profile's header format string moved"
    line = (fmt.group(1) + fmt.group(2)).replace("\\r\\n", "")
    vals = iter(["512", "40", "3", "7", "689", "28000", "120", "2519", "shutdown", ""])
    line = re.sub(r"%(lu|s)", lambda m: next(vals), line)
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "icdprof", Path(__file__).resolve().parents[2] / "scripts/benchmarks/icdprof.py")
    ip = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ip)
    hdr, rows = ip.parse_profile(line + "\n0040a000 5 00400000 C:\\GAMES\\Q2\\QUAKE2.EXE\n")
    assert hdr == {"samples": 512, "idle": 40, "dropped": 3, "v16": 7, "swaps": 689, "ms": 28000,
                   "skip": 120, "skipped": 2519}
    assert rows == [(0x40A000, 5, 0x400000, "quake2.exe")]


# 2026-12-20: FX_V2_PROF_SKIP. The swap gate keeps out a load that draws
# nothing, not one that swaps: Quake II's CL_PrepRefresh calls SCR_UpdateScreen
# once per model it registers, inline models too. In the W98BUILD VM, demo1
# made 804 swaps for 688 demo frames (results/20261220-085717_vm-prof-whole),
# and kernel32 held 5.1 % of that profile, most of it on the return of the
# VxDCall for VWIN32 0x002A0010 - the Int 21h dispatch file I/O goes through.
# With FX_V2_PROF_SKIP=120 (results/20261220-090137_vm-prof-skip120) 2,519
# gated ticks were skipped and that address fell from 668 samples to 40, while
# the per-frame costs stayed: kernel32's DeviceIoControl return (372) and our
# 16-bit texture download (539).

def test_v2prof_skip_counts_nothing_before_the_skip_swap():
    hdr = _v2prof_h()
    cc = shutil.which("gcc")
    if not cc:
        pytest.skip("gcc absent - FX_V2_PROF_SKIP NOT checked")
    drv = r"""
#include <stdio.h>
#include "%s"
int main(void){
  unsigned long now, sw, same = 0, n = 0, sk = 0, sa = 0, id = 0;
  /* skip 0 is exactly the old gate, at every swap count */
  for (sw = 0; sw < 4; sw++)
    for (now = 980; now < 1130; now += 3) {
      int g = v2prof_gate(now, 1000, 1);
      same += v2prof_tick(now, 1000, 1, sw, 0) == (g ? V2PROF_TICK_SAMPLE : V2PROF_TICK_IDLE);
      n++;
    }
  printf("%%lu %%lu\n", same, n);
  /* a load: a tick just after each of swaps 0..129, skip 120 */
  for (sw = 0; sw < 130; sw++)
    switch (v2prof_tick(5050, 5000, 1, sw, 120)) {
    case V2PROF_TICK_SKIPPED: sk++; break;
    case V2PROF_TICK_SAMPLE:  sa++; break;
    default:                  id++; break;
    }
  printf("%%lu %%lu %%lu\n", sk, sa, id);
  /* outside the gate a tick is idle, before or after the skip point;
     skipped counts only what the gate would have taken */
  printf("%%d %%d %%d %%d %%d %%d\n",
         v2prof_tick(9000, 5000, 1, 10, 120) == V2PROF_TICK_IDLE,
         v2prof_tick(9000, 5000, 1, 500, 120) == V2PROF_TICK_IDLE,
         v2prof_tick(5000, 5000, 0, 0, 120) == V2PROF_TICK_IDLE,
         v2prof_tick(5101, 5000, 1, 119, 120) == V2PROF_TICK_IDLE,
         v2prof_tick(5100, 5000, 1, 119, 120) == V2PROF_TICK_SKIPPED,
         v2prof_tick(5100, 5000, 1, 120, 120) == V2PROF_TICK_SAMPLE);
  printf("%%d\n", V2PROF_TICK_IDLE != V2PROF_TICK_SAMPLE && V2PROF_TICK_IDLE != V2PROF_TICK_SKIPPED
                  && V2PROF_TICK_SAMPLE != V2PROF_TICK_SKIPPED);
  return 0; }
""" % hdr
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / "t.c"
        c.write_text(drv)
        exe = Path(d) / "t"
        r = subprocess.run([cc, "-O1", "-Wall", str(c), "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout.splitlines()
    assert out[0] == "200 200"          # skip 0: the gate's answer, unchanged
    assert out[1] == "120 10 0"         # swaps 0..119 skipped, the demo from 120 sampled
    assert out[2] == "1 1 1 1 1 1"
    assert out[3] == "1"


def test_v2prof_skip_is_read_counted_and_reported():
    h = _v2prof_h().read_text()
    opn = h.split("v2prof_open(void)\n{", 1)[1].split("\n}\n", 1)[0]
    assert re.search(r'GetEnvironmentVariableA\("FX_V2_PROF_SKIP", buf, sizeof buf\)\)\s*'
                     r'v2prof_skip = v2prof_parse_ulong\(buf\);', opn)
    loop = h.split("v2prof_main(LPVOID unused)", 1)[1].split("return 0;", 1)[0]
    before = loop.split("SuspendThread(v2prof_target)", 1)[0]
    # decided BEFORE the target is suspended, from the swap count the render thread writes
    assert "v2prof_tick(GetTickCount(), v2prof_lastswap, v2prof_seen," in before
    assert "v2prof_swaps, v2prof_skip)" in before
    assert "v2prof_t.skipped++" in before and "v2prof_t.idle++" in before
    # the sampler thread reads the count the render thread writes: volatile, like lastswap
    assert re.search(r"static volatile DWORD v2prof_lastswap, v2prof_swaps;", h)
    # the header line and the trace say how many were skipped
    assert "skip=%lu skipped=%lu" in h
    assert "%lu skipped), %lu swaps" in h



# ======================================================================
# 2026-12-21: FX_V2_TGT (fork swlibs/fxmisc/v2tgt.h, aaedcaf) - count the
# game's own timer calls. Every FX_V2_PROF profile of Quake II on .243 put
# 3.0-3.6 % of the frame on the return of the VxDCall inside WINMM's
# timeGetTime; scripts/fleet/win9x/timer9x measured that call at 2008 clocks
# (12 us) on the P166, so the profile implied ~110 calls a frame where Quake
# II's source has a handful. The counting wrappers sit in the import slots of
# the process's non-system modules for one run, and every slot goes back
# before the DLL can unload - a slot left pointing into an unloaded Glide is
# the game's next timeGetTime crashing.
# ======================================================================

def _v2tgt_h():
    if FORK is None:
        pytest.skip(FORK_WHY + " - FX_V2_TGT NOT checked")
    h = FORK / "swlibs/fxmisc/v2tgt.h"               # at the pin: absent is a regression
    assert h.is_file(), h
    return h


def test_v2tgt_helpers_mode_paths_clock_and_percent():
    hdr = _v2tgt_h()
    cc = shutil.which("gcc")
    if not cc:
        pytest.skip("gcc absent - FX_V2_TGT helpers NOT checked")
    drv = r"""
#include <stdio.h>
#include "%s"
int main(void){
  printf("%%d %%d %%d %%d %%d %%d\n", v2tgt_mode_parse("count"), v2tgt_mode_parse("FAST"),
         v2tgt_mode_parse("Count"), v2tgt_mode_parse(""), v2tgt_mode_parse(NULL), v2tgt_mode_parse("1"));
  printf("%%d %%d %%d %%d %%d %%d\n",
         v2tgt_under("C:\\WINDOWS\\SYSTEM\\WINMM.DLL", "C:\\WINDOWS"),
         v2tgt_under("c:\\windows\\system\\winmm.dll", "C:\\WINDOWS\\"),
         v2tgt_under("C:\\WINDOWSX\\a.dll", "C:\\WINDOWS"),
         v2tgt_under("E:\\GAMES\\Quake2Win9x\\quake2.exe", "C:\\WINDOWS"),
         v2tgt_under("C:\\WINDOWS", "C:\\WINDOWS"),
         v2tgt_under("C:/WINDOWS/SYSTEM/x.dll", "C:\\WINDOWS"));
  printf("%%lu %%lu %%lu %%lu\n", v2tgt_monotonic(1000, 1001), v2tgt_monotonic(1000, 999),
         v2tgt_monotonic(0xfffffff0UL, 0x10UL), v2tgt_monotonic(0x10UL, 0xfffffff0UL));
  printf("%%lu %%lu %%lu\n", v2tgt_ms(166192UL * 37UL + 5UL, 166192UL), v2tgt_ms(5, 0), v2tgt_ms(0, 166192UL));
  printf("%%lu %%lu %%lu\n", v2tgt_x100(1336, 585), v2tgt_x100(5, 0), v2tgt_x100(340ULL * 100ULL, 10000ULL));
  return 0; }
""" % hdr
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / "t.c"
        c.write_text(drv)
        exe = Path(d) / "t"
        r = subprocess.run([cc, "-O1", "-Wall", str(c), "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout.splitlines()
    assert out[0] == "1 2 1 0 0 0"          # count / fast, any case; anything else is off
    # under the Windows directory, either slash, any case; a longer name is NOT under it,
    # nor is the directory itself (a module path always names a file)
    assert out[1] == "1 1 0 0 0 1"
    # never backwards - also across the 2^32 ms wrap, which is forwards
    assert out[2] == "1001 1000 16 16"
    assert out[3] == "37 0 0"
    assert out[4] == "228 0 340"            # 1336 calls over 585 frames = 2.28 a frame


def test_v2tgt_is_hooked_at_open_swap_shutdown_and_first_at_detach_in_both_glides():
    _v2tgt_h()
    for tree in (TREE, TREE3):
        if tree is None:
            pytest.skip(FORK_WHY + " - FX_V2_TGT hooks NOT checked")
        src_dir = tree / ("glide/src" if (tree / "glide/src").is_dir() else "glide3/src")
        gsst = (src_dir / "gsst.c").read_text(errors="replace")
        gglide = (src_dir / "gglide.c").read_text(errors="replace")
        gpci = (src_dir / "gpci.c").read_text(errors="replace")
        wi = gsst.index("  _GlideRoot.windowsInit = FXTRUE; /* to avoid race with grSstControl() */\n")
        to = gsst.index("  v2tgt_open();")
        assert wi < to < gsst.index("BAILOUT:", wi), src_dir     # a successful open only
        swap = gglide.split("GR_ENTRY(grBufferSwap", 1)[1][:1000]
        assert "v2tgt_swap();" in swap
        shut = gglide.split("GR_ENTRY(grGlideShutdown", 1)[1][:500]
        assert 'v2tgt_close("shutdown");' in shut
        # detach puts the slots back BEFORE anything else - grGlideShutdown included
        det = gpci.split("case DLL_PROCESS_DETACH:", 1)[1][:700]
        assert det.index('v2tgt_close("detach");') < det.index('v2prof_close("detach");') < \
            det.index("grGlideShutdown();")
        impl = [p.name for p in src_dir.glob("*.c")
                if "#define V2TGT_IMPL" in p.read_text(errors="replace")]
        assert impl == ["gglide.c"], (src_dir, impl)


def test_v2tgt_unpatches_first_never_recurses_and_leaves_system_modules_alone():
    h = _v2tgt_h().read_text()
    close = h.split("v2tgt_close(const char *why)\n{", 1)[1].split("\n}\n", 1)[0]
    body = close.split("v2tgt_state = 2;", 1)[1]
    assert body.lstrip().startswith("v2tgt_unpatch();")   # before the report's first V2TRACE
    # the wrappers reach Windows through GetProcAddress pointers, never through a slot
    for w in ("v2tgt_w_tgt(void)", "v2tgt_w_qpc(LARGE_INTEGER *p)", "v2tgt_w_gtc(void)"):
        wb = h.split(w, 1)[1].split("\n}\n", 1)[0]
        assert "v2tgt_real[" in wb, w
        assert not re.search(r"\b(timeGetTime|QueryPerformanceCounter|GetTickCount)\s*\(", wb), w
    opn = h.split("v2tgt_open(void)\n{", 1)[1].split("\n}\n", 1)[0]
    # Toolhelp32 is looked up, never imported; WINMM is never loaded by us
    assert 'GetProcAddress(k32, "CreateToolhelp32Snapshot")' in opn
    assert "LoadLibrary" not in opn
    assert 'GetModuleHandleA("WINMM.DLL")' in opn
    # system modules and the shared arena are skipped; our own module is the one exception
    assert "v2tgt_under(me.szExePath, windir)" in opn and "v2tgt_under(me.szExePath, sysdir)" in opn
    assert "b >= 0x80000000UL" in opn
    # unset = nothing patched, and a mode it does not know is said, not guessed
    assert opn.index('GetEnvironmentVariableA("FX_V2_TGT"') < opn.index("v2tgt_patch_module(")
    assert "not count or fast - nothing patched" in opn
    # every slot written is recorded with its old value
    pm = h.split("v2tgt_patch_module(unsigned char *base)", 1)[1].split("\n}\n", 1)[0]
    assert pm.index("v2tgt_slot[v2tgt_nslot].old = *slot;") < pm.index("*slot = (DWORD)wrap[fn];")


# ======================================================================
# 2026-12-21: the magenta stripes - a read of the third colour buffer
# changed the buffer allocation under the chip. grLfbReadRegion's
# triple-buffer path writes fbiInit5 (3 colour buffers, 0 aux) straight to
# the chip; upstream did it BEFORE grLfbLock's idle, so the end of the frame
# still queued in the command FIFO (weapon, damage blend, HUD) drew with no
# depth buffer and its depth writes landed in colour memory. On .243 MiniGL
# 1.45/1.48/SiN's (triple-buffered) striped every third frame read through
# FX_V2_SHOT; 3dfx's 3.02.02, photographed through tools/g2shot, drew the
# same frames clean (plan tgt1221). Glide 3's copy never idled at all:
# fifoLfbP, set so the lock accepts the third buffer, also skips the lock's
# idle. Both now finish the frame first.
# ======================================================================

def _read_region(tree, rel):
    s = (tree / rel).read_text(errors="replace")
    return s.split("GR_ENTRY(grLfbReadRegion", 1)[1].split("}/* grLfbReadRegion */", 1)[0]


REALLOC0 = re.compile(r"sst1InitAllocBuffers\(gc->base_ptr,\s*gc->grColBuf,\s*0\);")
RESTORE = re.compile(r"sst1InitAllocBuffers\(gc->base_ptr,\s*gc->grColBuf,\s*gc->grAuxBuf\);")


def test_glide2_read_region_idles_before_the_allocation_changes():
    if TREE is None:
        pytest.skip(FORK_WHY + " - grLfbReadRegion NOT checked")
    b = _read_region(TREE, "glide/src/glfb.c")
    realloc = REALLOC0.search(b)
    assert realloc, "the triple-buffer allocation change is gone"
    branch = b[:realloc.start()].rsplit("if (swapP && (gc->grAuxBuf > 0))", 1)
    assert len(branch) == 2, "the allocation change is no longer guarded by swapP && aux"
    guarded = branch[1]
    # inside the same guarded block, the fence and the idle come first
    assert guarded.lstrip().startswith("{"), "a one-line if - no room for the idle (the old bug)"
    assert guarded.index("P6FENCE;") < guarded.index("grSstIdle();")
    assert realloc.start() < b.index("grLfbLock(GR_LFB_READ_ONLY")
    # the allocation is still put back after the read, after the unlock
    restore = RESTORE.search(b)
    assert restore and restore.start() > b.index("grLfbUnlock(GR_LFB_READ_ONLY, src_buffer);")


def test_glide3_read_region_idles_before_the_allocation_and_the_read():
    if TREE3 is None:
        pytest.skip(FORK_WHY + " - Glide 3 grLfbReadRegion NOT checked")
    b = _read_region(TREE3, "glide3/src/glfb.c")
    realloc = REALLOC0.search(b)
    assert realloc, "the triple-buffer allocation change is gone"
    fifo = b.index("gc->cmdTransportInfo.fifoLfbP = FXTRUE;")
    lock = b.index("grLfbLock(GR_LFB_READ_ONLY")
    head = b[:realloc.start()]
    # unconditional: the read itself needs it, since fifoLfbP skips the lock's idle
    idle = head.rindex("grSstIdle();")
    assert head.rindex("P6FENCE;") < idle
    assert "if (swapP" not in head[head.rindex("P6FENCE;"):idle]
    # the same idle grLfbLock does: grFinish on the GLIDE3_ALPHA API
    assert "grFinish();" in head[head.rindex("P6FENCE;"):idle]
    assert idle < realloc.start() < fifo < lock
    restore = RESTORE.search(b)
    assert restore and restore.start() > b.index("gc->cmdTransportInfo.fifoLfbP = FXFALSE;")


def test_both_opens_trace_the_buffer_count_the_game_asked_for():
    for tree, rel in ((TREE, "glide/src/gsst.c"), (TREE3, "glide3/src/gsst.c")):
        if tree is None:
            pytest.skip(FORK_WHY + " - open trace NOT checked")
        s = (tree / rel).read_text(errors="replace")
        wi = s.index("  _GlideRoot.windowsInit = FXTRUE; /* to avoid race with grSstControl() */\n")
        t = s.index('V2TRACE("grSstWinOpen ok: %dx%d, %d colour buffer(s), %d aux"')
        assert wi < t < s.index("BAILOUT:", wi), rel
        assert "(int)gc->grColBuf, (int)gc->grAuxBuf);" in s[t:t + 300]
