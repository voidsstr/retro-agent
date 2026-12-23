"""g2rec: the recording glide2x.dll of mglx's WP1 (voodoo-cleanroom/voodoo2/tools/g2rec; plan
voodoo-cleanroom/docs/v2-minigl-plan.md sections 6.3 and 9.2). It sits where a MiniGL looks for
glide2x.dll, logs every Glide 2 call with its arguments, and forwards it to G2NEXT.DLL (proxy
mode) or answers it itself (fake mode, for the Wine harness).

What must hold, each checked with the right value AND against the wrong value a bug would give:
- the signature table names exactly 3dfx's 163 glide2x exports with their stack pops, and
  gen.py refuses a table that does not (a missing name, a wrong pop, sizes that do not add up);
- both DLLs: no instruction a P54C lacks, no x87 but the stubs' fnstcw (and fake mode's one
  flds), exports = the stock list plus _fxV2XGetTransport@4 (tests/python/test_g2rec_xport.py), imports exactly {G2NEXT.DLL (the 163), KERNEL32, USER32}
  (proxy) or {KERNEL32, USER32} (fake); audit.py refuses a DLL that breaks any of these; two
  builds are byte-identical;
- in a 32-bit PE harness (tests/native/harness/g2rec_pe_x86.c): every export pops its declared
  bytes; the next DLL receives the caller's arguments bit for bit, under the caller's x87
  control word; eax and edx come back unchanged; ebx esi edi ebp survive; the x87 stack is
  untouched (a float answer arrives in st(0)); the image works relocated;
- the log: its header, one line per call with every argument, vertices as hex, the md5 of every
  texel/palette/state/LFB block computed here from the same bytes, what came back (.ret/.out),
  the swap lines, the frame filter, the size cap, the switches, both environment views, the
  control word and thread changes, the raw dump;
- fake mode's canned answers (one Voodoo 2, 4 MB per TMU, an LFB that keeps what is written).

Skips are loud: without mingw or a host gcc -m32 the test says what was NOT checked. Every build
goes to a temporary directory; nothing is written into the tree.
"""
import re
import shutil
import struct
import subprocess
import sys

import pytest

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import recorder_support as R  # noqa: E402

SIGS = R.G2REC / "sigs.txt"
ENV_BLOCK = (b"SST_DUALHEAD=1\0FX_GLIDE_NO_SPLASH=1\0PATH=C:\\WINDOWS\0MGLX_LOG=C:\\M.LOG\0"
             b"GLIDE_X=1\0windir=C:\\WINDOWS\0\0")
LOG = "C:\\LOGS\\G2REC.LOG"


def need_tools():
    miss = R.missing_tools()
    if miss:
        pytest.skip("!!! g2rec NOT built or run: missing %s" % ", ".join(miss))


@pytest.fixture(scope="module")
def model():
    rows, order, md5 = R.gen().build_model("g2rec", str(SIGS), str(R.G2LIST))
    return rows, md5


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    need_tools()
    out = tmp_path_factory.mktemp("g2rec")
    text, rc = R.build("g2rec", out)
    assert rc == 0, text[-4000:]
    return out, text


# ---- the signature table and the generator ------------------------------------------------------
def test_the_table_is_3dfx_glide2x_export_list(model):
    rows, _ = model
    names = R.gen().load_g2_exports(R.G2LIST)
    assert len(names) == 163 and [r.export for r in rows] == names
    for r in rows:
        assert int(r.export.split("@")[1]) == r.pop
        assert sum(8 if a[1] == "d" else 4 for a in r.args) == r.pop, r.export
    by = {r.name: r for r in rows}
    # the calls a MiniGL makes most, with the argument types the log depends on
    assert [a[1] for a in by["grDrawTriangle"].args] == ["v", "v", "v"]
    assert [a[1] for a in by["grTexDownloadMipMapLevelPartial"].args][7:] == ["p", "i", "i"]
    assert by["grBufferSwap"].pop == 4 and "!through" in by["grBufferSwap"].flags
    assert by["guFogTableIndexToW"].ret == "f"
    # one underscore less than the export, as MSVC names the C function
    assert by["_pciFetchRegister"].export == "__pciFetchRegister@16"


def test_gen_refuses_a_table_that_does_not_match(tmp_path):
    G = R.gen()
    good = SIGS.read_text()
    cases = {
        "a missing export": good.replace("_grCullMode@4 state void mode:e\n", ""),
        "a wrong pop": good.replace("_grCullMode@4 state void mode:e", "_grCullMode@8 state void mode:e"),
        "sizes that do not add up": good.replace("_grCullMode@4 state void mode:e",
                                                 "_grCullMode@4 state void mode:e extra:i"),
        "an unknown type": good.replace("_grCullMode@4 state void mode:e", "_grCullMode@4 state void mode:zz"),
        "an unknown class": good.replace("_grCullMode@4 state void", "_grCullMode@4 bogus void"),
        "a vertex list without a count": good.replace("_grDrawPolygonVertexList@8 draw void nverts:c vlist:vn",
                                                      "_grDrawPolygonVertexList@8 draw void nverts:i vlist:vn"),
    }
    assert "_grCullMode@4 state void mode:e\n" in good
    for what, text in cases.items():
        assert text != good, what
        p = tmp_path / "sigs.txt"
        p.write_text(text)
        with pytest.raises(SystemExit):
            G.build_model("g2rec", str(p), str(R.G2LIST))
    p.write_text(good)
    assert len(G.build_model("g2rec", str(p), str(R.G2LIST))[0]) == 163


def test_a_float_answer_is_never_called_through(model, tmp_path):
    G = R.gen()
    rows, _ = model
    by = {r.name: r for r in rows}
    assert G.through("g2rec", by["guFogTableIndexToW"]) is False      # tail: st(0) untouched
    assert G.through("g2rec", by["grLfbLock"]) is True                # an output to log
    assert G.through("g2rec", by["grDrawTriangle"]) is False
    assert "_guFogTableIndexToW@4 misc f i:i !fake\n" in SIGS.read_text()
    bad = SIGS.read_text().replace("_guFogTableIndexToW@4 misc f i:i !fake",
                                   "_guFogTableIndexToW@4 misc f i:i !fake !through")
    p = tmp_path / "sigs.txt"
    p.write_text(bad)
    rows2, _, _ = G.build_model("g2rec", str(p), str(R.G2LIST))
    fog = [r for r in rows2 if r.name == "guFogTableIndexToW"][0]
    with pytest.raises(SystemExit):
        G.through("g2rec", fog)


def test_the_fog_w_table_is_glides_answer():
    # the fake answers what Glide 2 answers: w = 2^(3+e)/(8-m), e = i>>2, m = i&3
    G = R.gen()
    t = G.fogw_table()
    assert len(t) == 64
    assert t[0] == R.f32(1.0) and t[4] == R.f32(2.0)
    assert t[5] == R.f32(16.0 / 7.0)
    assert t[5] != R.f32(2.5)                 # the "mantissa under the exponent" reading
    assert t[5] != R.f32(5.0)                 # not the index itself
    assert t[63] == R.f32(2.0 ** 18 / 5.0) != R.f32(2.0 ** 15 * 1.75)
    assert all(a < b for a, b in zip(t, t[1:]))


# ---- the build and its audit ----------------------------------------------------------------------
def test_both_dlls_pass_the_audit(built):
    out, text = built
    # 3dfx's 163 plus the fork's private transport (g2rec_xport.h: forwarded in proxy mode, a
    # memory FIFO in fake mode), which G2NEXT.DLL is never asked for at load time
    assert re.search(r"glide2x\.dll: 164 exports, imports G2NEXT\.DLL 163, KERNEL32\.dll \d+, "
                     r"USER32\.dll 1, x87 \['fnstcw'\], P54C audit clean", text), text[-2000:]
    assert re.search(r"fake/glide2x\.dll: 164 exports, imports KERNEL32\.dll \d+, USER32\.dll 1, "
                     r"x87 \['flds', 'fnstcw'\], P54C audit clean", text), text[-2000:]
    A = R.audit_mod()
    p = subprocess.run([R.CROSS + "objdump", "-p", str(out / "glide2x.dll")], capture_output=True,
                       text=True, check=True).stdout
    imps = A.pe_imports(p)
    assert set(imps) == {"G2NEXT.DLL", "KERNEL32.dll", "USER32.dll"}
    assert sorted(imps["G2NEXT.DLL"]) == sorted(R.gen().load_g2_exports(R.G2LIST))
    assert imps["USER32.dll"] == ["wsprintfA"]
    exps = [n for _, n in A.pe_exports(p)]
    assert sorted(exps) == sorted(R.gen().load_g2_exports(R.G2LIST) + ["_fxV2XGetTransport@4"])
    pf = subprocess.run([R.CROSS + "objdump", "-p", str(out / "fake" / "glide2x.dll")],
                        capture_output=True, text=True, check=True).stdout
    assert set(A.pe_imports(pf)) == {"KERNEL32.dll", "USER32.dll"}
    assert sorted(n for _, n in A.pe_exports(pf)) == sorted(exps)


def test_two_builds_are_byte_identical(built, tmp_path):
    out, _ = built
    text, rc = R.build("g2rec", tmp_path / "again")
    assert rc == 0, text[-2000:]
    for f in ("glide2x.dll", "fake/glide2x.dll"):
        a, b = (out / f).read_bytes(), (tmp_path / "again" / f).read_bytes()
        assert a == b, f


def test_the_audit_refuses_what_it_exists_to_refuse(built, tmp_path):
    need_tools()
    A = R.audit_mod()
    out, _ = built
    src = tmp_path / "bad.c"
    src.write_text("__declspec(dllimport) int __stdcall GetDeviceCaps(void *, int);\n"
                   "__declspec(dllexport) int __stdcall pick(int a, int b) { return a < b ? a : b; }\n"
                   "__declspec(dllexport) float __stdcall half(float x) { return x * 0.5f; }\n"
                   "__declspec(dllexport) int __stdcall caps(void *dc) { return GetDeviceCaps(dc, 8); }\n"
                   "int __stdcall DllMain(void *h, unsigned r, void *p) { return 1; }\n")
    dll = tmp_path / "bad.dll"
    r = subprocess.run([R.CROSS + "gcc", "-O2", "-march=pentiumpro", "-shared", "-nostdlib", "-o", str(dll),
                        str(src), "-Wl,-e,_DllMain@12", "-lgdi32"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    p = subprocess.run([R.CROSS + "objdump", "-p", str(dll)], capture_output=True, text=True, check=True).stdout
    names = sorted(n for _, n in A.pe_exports(p))
    assert len(names) == 3, names
    lst = tmp_path / "list.txt"
    lst.write_text("\n".join(names) + "\n")
    bad, _ = A.audit(str(dll), str(lst), ["KERNEL32.dll", "USER32.dll"], None, ("fnstcw",))
    joined = "\n".join(bad)
    assert "instructions a P54C lacks" in joined and "cmov" in joined
    assert "x87 instructions outside" in joined and "fmul" in joined
    assert "imports from DLLs outside" in joined and "GDI32.dll" in joined
    assert "exports differ" not in joined
    lst.write_text("\n".join(names[:2]) + "\n")
    bad, _ = A.audit(str(dll), str(lst), ["KERNEL32.dll", "USER32.dll", "GDI32.dll"], None,
                     ("fnstcw", "flds", "fmuls", "fstps", "fmul"))
    joined = "\n".join(bad)
    assert "exports differ" in joined and "imports from DLLs outside" not in joined
    # the real proxy is clean against its own list, and fails against another DLL's imports
    good, _ = A.audit(str(out / "glide2x.dll"), str(R.G2LIST),
                      ["G2NEXT.DLL", "KERNEL32.dll", "USER32.dll"], "G2NEXT.DLL", ("fnstcw",),
                      extra=("_fxV2XGetTransport@4",))
    assert good == []
    # the transport is the one name past 3dfx's list, and the audit says so when it is not named
    plain, _ = A.audit(str(out / "glide2x.dll"), str(R.G2LIST),
                       ["G2NEXT.DLL", "KERNEL32.dll", "USER32.dll"], "G2NEXT.DLL", ("fnstcw",))
    assert any("exports differ" in b and "_fxV2XGetTransport@4" in b for b in plain), plain
    worse, _ = A.audit(str(out / "glide2x.dll"), str(R.G2LIST), ["KERNEL32.dll", "USER32.dll"],
                       None, ("fnstcw",))
    assert any("G2NEXT.DLL" in b for b in worse)


# ---- the scenarios ------------------------------------------------------------------------------
def overrides(pool, fake):
    """Arguments for the functions whose logged data is sized by their own arguments, and the
    expected continuation lines, computed here from the pool's bytes."""
    o, exp = {}, {}

    def md5_of(*parts):
        return R.md5(b"".join(parts))

    d = pool.region(32)
    o["grTexDownloadMipMapLevel"] = [0, 0x1000, 5, 5, 2, 0, 3, d]
    exp["grTexDownloadMipMapLevel"] = ".md5 %s n=32 lod=5 8x4x1 rows=0-3" % md5_of(pool.read(d, 32))
    d = pool.region(160)
    o["grTexDownloadMipMapLevelPartial"] = [0, 0x2000, 4, 4, 3, 0xD, 3, d, 2, 5]
    exp["grTexDownloadMipMapLevelPartial"] = ".md5 %s n=128 lod=4 16x16x2 rows=2-5" % md5_of(pool.read(d, 128))
    d = pool.region(42)
    ti = pool.put(struct.pack("<5I", 8, 6, 3, 0xA, d))
    o["grTexDownloadMipMap"] = [0, 0x3000, 3, ti]
    exp["grTexDownloadMipMap"] = ".md5 %s n=42 mip lods=6-8 aspect=3 fmt=10" % md5_of(pool.read(d, 42))
    d = pool.region(1024)
    o["grTexDownloadTable"] = [0, 2, d]
    exp["grTexDownloadTable"] = ".md5 %s n=1024 pal 0-255" % md5_of(pool.read(d, 1024))
    d = pool.region(1024)
    o["grTexDownloadTablePartial"] = [0, 2, d, 4, 9]
    exp["grTexDownloadTablePartial"] = ".md5 %s n=24 pal 4-9" % md5_of(pool.read(d + 16, 24))
    d = pool.region(64)
    o["grFogTable"] = [d]
    exp["grFogTable"] = ".hex %s n=64 fog" % pool.read(d, 64).hex()
    d = pool.region(312)
    o["grGlideSetState"] = [d]
    exp["grGlideSetState"] = ".md5 %s n=312 state" % md5_of(pool.read(d, 312))
    d = pool.region(128)
    o["grLfbWriteRegion"] = [1, 0, 0, 0, 5, 3, (-40) & 0xffffffff, d + 80]   # bottom-up rows
    exp["grLfbWriteRegion"] = ".md5 %s n=30 lfbw 5x3x2" % md5_of(
        pool.read(d + 80, 10), pool.read(d + 40, 10), pool.read(d, 10))
    d = pool.region(64)
    o["guFbWriteRegion"] = [0, 0, 4, 2, d, 16]
    exp["guFbWriteRegion"] = ".md5 %s n=16 fbw" % md5_of(pool.read(d, 8), pool.read(d + 16, 8))
    d = pool.region(64)
    o["grLfbReadRegion"] = [1, 0, 0, 3, 2, 12, d]
    exp["grLfbReadRegion"] = ".md5 %s n=12 lfbr" % (
        R.md5(bytes(12)) if fake else md5_of(pool.read(d, 6), pool.read(d + 12, 6)))
    d = pool.region(64)
    o["guFbReadRegion"] = [0, 0, 2, 2, d, 8]
    exp["guFbReadRegion"] = ".md5 %s n=8 fbr" % md5_of(pool.read(d, 4), pool.read(d + 8, 4))
    hw = pool.put(bytes(148) if fake else struct.pack("<37I", 1, 3, 4, 2, 2, 0, 1, 4, 1, 4, *([0] * 27)))
    o["grSstQueryHardware"] = [hw]
    exp["grSstQueryHardware"] = ".out num_sst=1 sst0:type=3,fbRam=4,fbiRev=2,nTexelfx=2,sli=0,tmu0=1/4,tmu1=1/4"
    v = pool.put(b"Glide Version 2.53\0".ljust(96, b"\0"))
    o["grGlideGetVersion"] = [v]
    exp["grGlideGetVersion"] = '.out s:"%s"' % ("g2rec fake glide2x (no Voodoo)" if fake else "Glide Version 2.53")
    st = pool.put(struct.pack("<5I", 10, 20, 30, 40, 50))
    o["grSstPerfStats"] = [st]
    exp["grSstPerfStats"] = (".out pixelsIn=0 chromaFail=0 zFuncFail=0 aFuncFail=0 pixelsOut=0" if fake else
                             ".out pixelsIn=10 chromaFail=20 zFuncFail=30 aFuncFail=40 pixelsOut=50")
    o["grTriStats"] = [pool.put(struct.pack("<I", 7)), pool.put(struct.pack("<I", 9))]
    exp["grTriStats"] = ".out processed=%d drawn=%d" % ((0, 0) if fake else (7, 9))
    d = pool.region(64)
    o["guFogGenerateExp"] = [d, R.f32(0.5)]
    exp["guFogGenerateExp"] = ".hex %s n=64 fog" % (bytes(64) if fake else pool.read(d, 64)).hex()
    d = pool.region(312)
    o["grGlideGetState"] = [d]
    exp["grGlideGetState"] = ".md5 %s n=312 state" % (R.md5(bytes(312)) if fake else R.md5(pool.read(d, 312)))
    info = pool.put(struct.pack("<5I", 20, 0, 0, 0, 0))
    o["grLfbLock"] = [1, 1, 0, 0, 0, info]
    o["grLfbUnlock"] = [1, 1]
    o["guFogTableIndexToW"] = [5]
    o["grTexCalcMemRequired"] = [8, 6, 3, 0xA]
    o["grTexTextureMemRequired"] = [3, ti]
    o["guEndianSwapWords"] = [0x12345678]
    o["guEndianSwapBytes"] = [0x1234]
    o["grBufferSwap"] = [1]
    o["grSstWinOpen"] = [0x1100, 7, 0, 0, 0, 2, 1]
    return o, exp


def every_calls(rows, pool, fake):
    o, exp = overrides(pool, fake)
    calls = []
    for k, r in enumerate(rows):
        a = o.get(r.name) or R.default_args(r, pool, k)
        flags = (R.FRET if r.ret == "f" else 0) | (R.FILL_LFB if fake and r.name == "grLfbLock" else 0)
        calls.append(R.call(r.export, r.pop, a, flags=flags))
    return calls, exp


def frame_calls(by, pool, frames=3, cw=R.CW_GAME):
    vs = [pool.put(R.vertex_bytes(k)) for k in range(3)]
    d = pool.region(32)
    info = pool.put(struct.pack("<5I", 20, 0, 0, 0, 0))
    calls = []
    for f in range(frames):
        calls += [R.call(by["grColorCombine"].export, 20, [1, 2, 3, 4, 0], cw=cw),
                  R.call(by["grTexDownloadMipMapLevel"].export, 32, [0, 0, 5, 5, 2, 0, 3, d], cw=cw),
                  R.call(by["grDrawTriangle"].export, 12, vs, cw=cw),
                  R.call(by["grLfbLock"].export, 24, [0, 1, 0, 0, 0, info], cw=cw),
                  R.call(by["grBufferNumPending"].export, 0, [], cw=cw),
                  R.call(by["grBufferSwap"].export, 4, [1], cw=cw)]
    calls.append(R.call(by["grGlideShutdown"].export, 0, [], cw=cw))
    return calls


def scenarios(rows, fake):
    by = {r.name: r for r in rows}
    pool = R.Pool()
    env = ["G2REC_LOG=" + LOG]
    every, exp = every_calls(rows, pool, fake)
    short = [R.call(by["grGlideInit"].export, 0, []),
             R.call(by["grCullMode"].export, 4, [2]),
             R.call(by["grDrawTriangle"].export, 12, [pool.put(R.vertex_bytes(k)) for k in range(3)]),
             R.call(by["grBufferSwap"].export, 4, [0]),
             R.call(by["grGlideShutdown"].export, 0, [])]
    d1, d2 = pool.region(32), pool.region(1024)
    dump = [R.call(by["grTexDownloadMipMapLevel"].export, 32, [0, 0, 5, 5, 2, 0, 3, d1]),
            R.call(by["grTexDownloadTable"].export, 12, [0, 2, d2]),
            R.call(by["grGlideShutdown"].export, 0, [])]
    cw = [R.call(by["grColorCombine"].export, 20, [1, 2, 3, 4, 0], cw=0x027F),
          R.call(by["grAlphaCombine"].export, 20, [1, 2, 3, 4, 0], cw=0x007F),
          R.call(by["grCullMode"].export, 4, [1], cw=0x007F),
          R.call(by["grDepthMask"].export, 4, [1], cw=0x027F, tid=0x99),
          R.call(by["grGlideShutdown"].export, 0, [], cw=0x027F, tid=0x99)]
    S = [dict(name="every", env=env, calls=every),
         dict(name="reloc", env=env, calls=every, reloc=1),
         dict(name="frames", env=env + ["G2REC_FRAMES=2-2"], calls=frame_calls(by, pool)),
         dict(name="outside_none", env=env + ["G2REC_FRAMES=2", "G2REC_OUTSIDE=none"], calls=frame_calls(by, pool)),
         dict(name="outside_all", env=env + ["G2REC_FRAMES=2", "G2REC_OUTSIDE=all"], calls=frame_calls(by, pool)),
         dict(name="badframes", env=env + ["G2REC_FRAMES=2-x"], calls=frame_calls(by, pool)),
         dict(name="badswitch", env=env + ["G2REC_MAX=12x", "G2REC_OUTSIDE=some"], calls=short),
         dict(name="cap", env=env + ["G2REC_MAX=4096"], calls=every),
         dict(name="off", env=["G2REC_LOG=off"], calls=short),
         dict(name="openfail", env=env, calls=short, create_fails=3),      # the path and beside the DLL
         dict(name="openfall", env=env, calls=short, create_fails=1),      # the path only
         dict(name="default_fail", env=[], calls=short, create_fails=1),   # no path given: no second try
         dict(name="dumpfail", env=env + ["G2REC_DUMP=1"], calls=dump, create_fails=2),
         dict(name="full", env=env, calls=short, prefill=300 << 20),
         dict(name="append", env=env, calls=short, prefill=1000),
         dict(name="fresh", env=env + ["G2REC_FRESH=1"], calls=short, prefill=1000),
         dict(name="session", env=env + ["G2REC_SESSION=4", "G2REC_FRESH=1"], calls=short, prefill=1000),
         dict(name="crt", env=env + ["SST_DUALHEAD=1"], calls=short, crt=1),
         dict(name="dump", env=env + ["G2REC_DUMP=1"], calls=dump),
         dict(name="cwthread", env=env, calls=cw),
         dict(name="default_log", env=[], calls=short)]
    return S, pool, exp


@pytest.fixture(scope="module")
def harness(built, model, tmp_path_factory):
    out, _ = built
    rows, _ = model
    if not shutil.which("gcc") or not shutil.which("ld"):
        pytest.skip("!!! the g2rec PE harness NOT run: no host gcc/ld")
    res = {}
    for mode, dll in (("proxy", out / "glide2x.dll"), ("fake", out / "fake" / "glide2x.dll")):
        S, pool, exp = scenarios(rows, mode == "fake")
        nexts = [] if mode == "fake" else [(r.export, r.pop, r.ret == "f") for r in rows]
        text = R.header(dll.read_bytes(), "glide2x.dll", nexts, S, pool, ENV_BLOCK)
        try:
            exe = R.compile_harness(text, tmp_path_factory.mktemp("h_" + mode))
        except RuntimeError as e:
            if "-m32" in str(e) or "gnu/stubs-32" in str(e) or "elf_i386" in str(e):
                pytest.skip("!!! the g2rec PE harness NOT run: no 32-bit host toolchain (%s)" % str(e)[:200])
            raise
        res[mode] = (exe, {s["name"]: s for s in S}, exp, pool)
    return res


_runs = {}


def run(harness, mode, scen):
    key = (mode, scen)
    if key not in _runs:
        _runs[key] = R.run(harness[mode][0], scen)
    return _runs[key]


def test_every_export_pops_its_bytes_and_keeps_the_callers_registers(harness, model):
    rows, _ = model
    for mode in ("proxy", "fake"):
        r = run(harness, mode, "every")
        calls = r.scripted()
        assert [c["name"] for c in calls] == [x.export for x in rows]
        for c, row in zip(calls, rows):
            assert c["popped"] == row.pop, (mode, c)
            if row.pop:
                assert c["popped"] != 0, c              # a cdecl-style stub would pop nothing
            assert c["regs"] == "ok", (mode, c)
            assert c["cw"] == R.CW_GAME, (mode, c)      # the recorder never changes the caller's cw
            if row.ret == "f":
                assert c["top"] == (0, 7, 0), (mode, c)   # one value pushed, and popped by us
            else:
                assert c["top"] == (0, 0, 0), (mode, c)
        attach = r.calls[0]
        assert attach["name"] == "DllMain(attach)" and attach["eax"] == 1 and attach["popped"] == 12
        assert any(e.startswith("ATTACH dtlc_is_hinst=1 create=0") for e in r.other("ATTACH"))


def test_proxy_forwards_every_argument_bit_for_bit(harness, model):
    rows, _ = model
    r = run(harness, "proxy", "every")
    script = harness["proxy"][1]["every"]["calls"]
    for i, (c, s, row) in enumerate(zip(r.scripted(), script, rows)):
        assert len(c["nexts"]) == 1, c
        n = c["nexts"][0]
        assert n["name"] == row.export
        assert n["args"] == [v & 0xffffffff for v in s["a"]], row.export
        assert n["cw"] == R.CW_GAME and n["cw"] != 0x037F         # the caller's, not the default
        assert n["top"] == 0
        assert c["eax"] == (0xA0000011 | (i << 8)), row.export   # what the next returned
        assert c["edx"] == (0xED000000 | i), row.export
        if row.ret == "f":
            assert c["fret"] == 0x40490FDB
    assert len({c["edx"] for c in r.scripted()}) == len(rows)


def test_proxy_works_relocated(harness, model):
    rows, _ = model
    r = run(harness, "proxy", "reloc")
    loaded = r.other("LOADED")[0]
    assert "relocated=1" in loaded and "base=62a00000" not in loaded
    calls = r.scripted()
    assert len(calls) == len(rows)
    assert all(c["regs"] == "ok" for c in calls)
    assert [c["popped"] for c in calls] == [x.pop for x in rows]
    every = run(harness, "proxy", "every")
    assert [c["nexts"][0]["args"] for c in calls] == [c["nexts"][0]["args"] for c in every.scripted()]
    assert [(c["eax"], c["edx"]) for c in calls] == [(c["eax"], c["edx"]) for c in every.scripted()]
    assert r.lines == every.lines        # the same log, line for line, wherever the image sits


def test_the_proxy_log(harness, model):
    rows, sigs_md5 = model
    r = run(harness, "proxy", "every")
    exp = harness["proxy"][2]
    L = r.lines
    assert re.match(r"# g2rec 1 session=1 pid=4660 tick=\d+ qpf=0000000000123456$", L[0])
    assert L[1] == "# exe C:\\GAMES\\QUAKE2\\quake2.exe"
    assert L[2] == "# dll C:\\GAMES\\QUAKE2\\glide2x.dll"
    assert L[3] == "# log %s max=268435456 frames=all outside=state dump=0 flush=0" % LOG
    assert L[4] == "# sigs md5=%s n=163 mode=proxy" % sigs_md5
    assert L[5] == "# next C:\\GAMES\\QUAKE2\\G2NEXT.DLL"
    assert L[6] == "@window 1"
    assert L[7] == "@cw 027f frame=1 at=ConvertAndDownloadRle"
    # one line per call, in order, undecorated; the swap has its own '@swap' line instead
    names = [n for n, _ in R.log_calls(L)]
    assert names == [x.name for x in rows if x.name != "grBufferSwap"]
    assert "grDrawTriangle@12" not in names and "_grDrawTriangle@12" not in names
    for name, line in exp.items():
        got = R.after(L, name, line.split(" ", 1)[0])
        assert got == [line], (name, got, line)
    # what came back: every through call with an answer has a .ret, a tail call never does
    G = R.gen()
    pos = [x.name for x in rows].index
    for row in rows:
        if row.name == "grBufferSwap":
            continue
        cont = R.after(L, row.name, ".ret")
        if G.through("g2rec", row) and row.ret not in ("void", "f"):
            assert len(cont) == 1, row.name
        else:
            assert cont == [], row.name
    eax = 0xA0000011 | (pos("grBufferNumPending") << 8)
    assert R.after(L, "grBufferNumPending", ".ret") == [".ret %d" % (eax - (1 << 32))]   # i: signed
    assert R.after(L, "grBufferNumPending", ".ret") != [".ret %d" % eax]
    eax = 0xA0000011 | (pos("grSstQueryHardware") << 8)
    assert R.after(L, "grSstQueryHardware", ".ret") == [".ret %d" % eax]                 # b: unsigned
    eax = 0xA0000011 | (pos("grSstStatus") << 8)
    assert R.after(L, "grSstStatus", ".ret") == [".ret 0x%08x" % eax]                    # x: hex
    # vertices as the 15 floats' bits
    tri = [i for i, l in enumerate(L) if l.startswith("grDrawTriangle ")][0]
    assert L[tri] == "grDrawTriangle v v v"
    for j in range(3):
        v = struct.unpack("<15I", R.vertex_bytes(pos("grDrawTriangle") + j))
        assert L[tri + 1 + j] == ".v " + " ".join("%08x" % w for w in v)
    # the swap line, the shutdown summary
    sw = [l for l in L if l.startswith("@swap ")]
    assert len(sw) == 1
    m = re.match(r"@swap 1 interval=1 tick=\d+ qpc=00000001([0-9a-f]{8}) qpcx=00000001([0-9a-f]{8}) "
                 r"cw=027f calls=(\d+)$", sw[0])
    assert m and int(m.group(2), 16) > int(m.group(1), 16), sw
    assert int(m.group(3)) == pos("grBufferSwap") + 1
    end = [l for l in L if l.startswith("@end ")]
    assert len(end) == 2
    assert end[0].startswith("@end at=grGlideShutdown frame=2 calls=%d " % (pos("grGlideShutdown") + 1))
    assert end[-1].startswith("@end at=detach frame=2 calls=163 ")
    counts = [l for l in L if l.startswith("@count ")]
    assert "@count grDrawTriangle 1" in counts
    assert r.writes_bad == 0 and r.handles_open == 0
    assert r.creates == [(4, "log", LOG)]                 # OPEN_ALWAYS: a run appends


def test_the_fake_answers(harness, model):
    rows, sigs_md5 = model
    r = run(harness, "fake", "every")
    exp = harness["fake"][2]
    L = r.lines
    assert L[4] == "# sigs md5=%s n=163 mode=fake" % sigs_md5
    assert not r.nexts
    for name, line in exp.items():
        assert R.after(L, name, line.split(" ", 1)[0]) == [line], name
    by = {c["name"]: c for c in r.scripted()}
    E = lambda n: next(x.export for x in rows if x.name == n)
    assert by[E("grSstQueryHardware")]["eax"] == 1
    assert by[E("grSstWinOpen")]["eax"] == 1
    assert by[E("grSstScreenWidth")]["eax"] == 640 and by[E("grSstScreenHeight")]["eax"] == 480
    assert by[E("grTexMaxAddress")]["eax"] == 0x400000 - 8
    assert by[E("grTexMinAddress")]["eax"] == 0
    assert by[E("guTexMemQueryAvail")]["eax"] == 0x400000
    assert by[E("grBufferNumPending")]["eax"] == 0
    # 4x4 + 2x2 + 1x1 at 16 bits, each level rounded up to 8 bytes
    assert by[E("grTexCalcMemRequired")]["eax"] == 32 + 8 + 8
    assert by[E("grTexTextureMemRequired")]["eax"] == 32 + 8 + 8
    assert by[E("guFogTableIndexToW")]["fret"] == R.f32(16.0 / 7.0) != R.f32(2.5)
    assert by[E("guEndianSwapWords")]["eax"] == 0x56781234
    assert by[E("guEndianSwapBytes")]["eax"] & 0xFFFF == 0x3412
    assert by[E("guTexAllocateMemory")]["eax"] == 0xFFFFFFFF
    # the LFB keeps what the caller wrote: grLfbUnlock hashes it
    lock = R.after(L, "grLfbLock", ".out")[0]
    m = re.match(r"\.out ptr=p:([0-9a-f]{8}) stride=2048 mode=0 origin=0$", lock)
    assert m and int(m.group(1), 16) != 0, lock
    img = b"".join(b"".join(struct.pack("<H", (x + 7 * y) & 0xFFFF) for x in range(640)) for y in range(480))
    assert R.after(L, "grLfbUnlock", ".md5") == [".md5 %s n=614400 lfb written" % R.md5(img)]
    assert R.after(L, "grLfbUnlock", ".md5") != [".md5 %s n=614400 lfb written" % R.md5(bytes(614400))]
    assert r.fakes["VirtualAlloc"] == 1


def test_the_frame_window(harness):
    def calls_in(r):
        return [n for n, _ in R.log_calls(r.lines)]
    r = run(harness, "proxy", "frames")
    L = r.lines
    names = calls_in(r)
    f1 = ["grColorCombine", "grTexDownloadMipMapLevel"]
    f2 = ["grColorCombine", "grTexDownloadMipMapLevel", "grDrawTriangle", "grLfbLock", "grBufferNumPending"]
    assert names == f1 + f2 + f1 + ["grGlideShutdown"]
    assert names.count("grDrawTriangle") == 1 != 3           # 3 without the filter
    assert "@window 2" in L and "@window-end 2" in L and "@window 1" not in L
    i = L.index("@window 2")
    assert L[i - 1].startswith("@swap 1 ") and L[i + 1] == "grColorCombine 1 2 3 4 0"
    assert L[L.index("@window-end 2") - 1].startswith("@swap 2 ")
    assert [l.split()[1] for l in L if l.startswith("@swap ")] == ["1", "2", "3"]
    assert "@count grDrawTriangle 3" in L                     # counted whether logged or not
    # the next sees every call either way
    assert len(r.nexts) == 19
    r = run(harness, "proxy", "outside_none")
    assert calls_in(r) == f2 + ["grGlideShutdown"]
    r = run(harness, "proxy", "outside_all")
    assert calls_in(r) == f2 * 3 + ["grGlideShutdown"]
    r = run(harness, "proxy", "badframes")
    assert "!!! G2REC_FRAMES is not a frame list (a-b,c,...; 16 ranges at most) - NO frame window is logged" in r.lines
    assert calls_in(r) == f1 * 3 + ["grGlideShutdown"]       # never "all frames" by mistake
    assert not any(l.startswith("@window") for l in r.lines)
    assert "# log %s max=268435456 frames=2-x outside=state dump=0 flush=0" % LOG in r.lines


def test_the_switches(harness):
    r = run(harness, "proxy", "badswitch")
    assert "!!! G2REC_MAX is not a byte count of 4096 or more - the default cap applies" in r.lines
    assert "!!! G2REC_OUTSIDE is not none, state or all - state applies" in r.lines
    assert "# log %s max=268435456 frames=all outside=state dump=0 flush=0" % LOG in r.lines
    for scen in ("off", "openfail", "default_fail", "full"):
        r = run(harness, "proxy", scen)
        assert r.log == "" and r.fakes["WriteFile"] == 0, scen
        assert [c["popped"] for c in r.scripted()] == [0, 4, 12, 4, 0]
        assert len(r.nexts) == 5                               # forwarding never depends on the log
        assert r.handles_open == 0
    assert run(harness, "proxy", "off").creates == []
    # a path that cannot be opened: the log goes beside the DLL and says so - never no log and
    # no word (an unopened path used to mean exactly that)
    assert [c[2] for c in run(harness, "proxy", "openfail").creates] == [LOG, "C:\\GAMES\\QUAKE2\\g2rec.log"]
    assert len(run(harness, "proxy", "default_fail").creates) == 1
    r = run(harness, "proxy", "openfall")
    assert [c[2] for c in r.creates] == [LOG, "C:\\GAMES\\QUAKE2\\g2rec.log"]
    assert "!!! G2REC_LOG %s could not be opened (error 3) - this log is beside the DLL instead" % LOG in r.lines
    assert "# log C:\\GAMES\\QUAKE2\\g2rec.log max=268435456 frames=all outside=state dump=0 flush=0" in r.lines
    assert [c["popped"] for c in r.scripted()] == [0, 4, 12, 4, 0] and len(r.nexts) == 5
    assert "!!!" not in run(harness, "proxy", "every").log
    # a dump file that cannot be opened: said once, and no .md5 line claims a dump offset
    r = run(harness, "proxy", "dumpfail")
    assert "!!! G2REC_DUMP %s.bin could not be opened (error 3) - NO raw dump: no .md5 line carries dump=" % LOG in r.lines
    assert r.bin == b"" and not any(" dump=" in l for l in r.lines if l.startswith(".md5"))
    assert any(l.startswith(".md5 ") for l in r.lines)
    r = run(harness, "proxy", "append")
    assert r.creates[0][0] == 4 and r.file_len == 1000 + len(r.log)
    r = run(harness, "proxy", "fresh")
    assert r.creates[0][0] == 2 and r.file_len == len(r.log)
    r = run(harness, "proxy", "default_log")
    assert r.creates == [(4, "log", "C:\\GAMES\\QUAKE2\\g2rec.log")]


def test_the_size_cap(harness):
    r = run(harness, "proxy", "cap")
    every = run(harness, "proxy", "every")
    assert len(every.log) > 20000
    assert r.file_len <= 4096 < len(every.log)
    caps = [l for l in r.lines if l.startswith("@cap ")]
    assert len(caps) == 1 and re.match(r"@cap bytes=\d+ frame=1$", caps[0])
    after_cap = r.lines[r.lines.index(caps[0]) + 1:]
    assert all(l.startswith(("@end", "@cwseen", "@count")) for l in after_cap)
    assert r.writes_bad == 0


def test_the_session_counter(harness):
    r = run(harness, "proxy", "session")
    assert r.lines[0].startswith("# g2rec 1 session=5 ")
    assert "SETENV G2REC_SESSION=5" in r.other("SETENV")
    # FRESH truncates only the first load of a process: session 5 appends
    assert r.creates[0][0] == 4
    r1 = run(harness, "proxy", "fresh")
    assert r1.lines[0].startswith("# g2rec 1 session=1 ") and "SETENV G2REC_SESSION=1" in r1.other("SETENV")


def test_both_environment_views(harness):
    r = run(harness, "proxy", "crt")
    L = r.lines
    i = L.index("@env at grGlideInit")
    env = []
    for l in L[i + 1:]:
        if not l.startswith("@env "):
            break
        env.append(l)
    assert env == ["@env win32 get SST_DUALHEAD=1",
                   "@env win32 SST_DUALHEAD=1",
                   "@env win32 FX_GLIDE_NO_SPLASH=1",
                   "@env win32 MGLX_LOG=C:\\M.LOG",
                   "@env win32 GLIDE_X=1",
                   "@env crt msvcrt.dll loaded",
                   "@env crt:msvcrt.dll getenv SST_DUALHEAD=0",
                   "@env crt:msvcrt.dll SST_DUALHEAD=0",
                   "@env crt:msvcrt.dll FX_GLIDE_SWAPINTERVAL=1"]
    assert not any("PATH=" in l or "COMSPEC" in l or "windir" in l for l in env)
    r = run(harness, "proxy", "every")
    i = r.lines.index("@env at grGlideInit")
    assert r.lines[i + 1] == "@env win32 get SST_DUALHEAD=(absent)"
    assert not any(l.startswith("@env crt") for l in r.lines)       # no runtime loaded
    assert "@env at grSstWinOpen" in r.lines


def test_the_raw_dump(harness):
    r = run(harness, "proxy", "dump")
    _, scens, _, pool = harness["proxy"]
    calls = scens["dump"]["calls"]
    d1, d2 = calls[0]["a"][7], calls[1]["a"][2]
    b1, b2 = pool.read(d1, 32), pool.read(d2, 1024)
    m = [l for l in r.lines if l.startswith(".md5 ")]
    assert m == [".md5 %s n=32 lod=5 8x4x1 rows=0-3 dump=0" % R.md5(b1),
                 ".md5 %s n=1024 pal 0-255 dump=32" % R.md5(b2)]
    assert r.bin == b1 + b2
    assert [c[:2] for c in r.creates] == [(4, "log"), (4, "bin")]
    assert r.creates[1][2] == LOG + ".bin"
    assert r.handles_open == 0


def test_control_word_and_thread_changes(harness):
    r = run(harness, "proxy", "cwthread")
    L = [l for l in r.lines if not l.startswith(("#", "@env", "@window"))]
    assert L[:8] == ["@cw 027f frame=1 at=grColorCombine", "grColorCombine 1 2 3 4 0",
                     "@cw 007f frame=1 at=grAlphaCombine", "grAlphaCombine 1 2 3 4 0",
                     "grCullMode 1",
                     "@thread 153 frame=1 at=grDepthMask",
                     "@cw 027f frame=1 at=grDepthMask", "grDepthMask 1"]
    assert "@cwseen 027f 3" in r.lines and "@cwseen 007f 2" in r.lines
    # the next DLL runs under the control word each caller had
    assert [n["cw"] for n in r.nexts] == [0x027F, 0x007F, 0x007F, 0x027F, 0x027F]
    assert [c["cw"] for c in r.scripted()] == [0x027F, 0x007F, 0x007F, 0x027F, 0x027F]


def test_v2run_stages_the_next_glide(tmp_path):
    sys.path.insert(0, str(R.ROOT / "voodoo-cleanroom" / "voodoo2"))
    sys.path.insert(0, str(R.ROOT / "scripts" / "benchmarks"))
    sys.path.insert(0, str(R.ROOT))
    import importlib.util
    spec = importlib.util.spec_from_file_location("v2run_g2rec", R.ROOT / "voodoo-cleanroom" / "voodoo2" / "v2run.py")
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:
        pytest.skip("!!! v2run.py does not import here (%s) - G2NEXT.DLL staging NOT checked" % e)
    dll = tmp_path / "stock.dll"
    dll.write_bytes(b"MZ" + bytes(100))
    assert m.extra_stage("G2NEXT.DLL=%s" % dll)[0] == "G2NEXT.DLL"
    with pytest.raises(ValueError):
        m.extra_stage("glide2x.dll=%s" % dll)            # never the name g2rec itself takes
