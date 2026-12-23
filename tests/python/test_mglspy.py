"""mglspy: the GL-side shim of mglx's WP1 (voodoo-cleanroom/voodoo2/tools/mglspy; plan
voodoo-cleanroom/docs/v2-minigl-plan.md sections 6.3 and 9.2). The game loads it as its OpenGL
driver; it logs what the GAME asks for - every GL call with its arguments and the data the
call hands over - and forwards the call to the next MiniGL (MGLSPY_NEXT, or MGLNEXT.DLL beside
it). It never logs anything the MiniGL answers: it is the game's side of the boundary only.

What must hold, each checked with the right value AND against the wrong value a bug would give:
- exactly the 368 exports of voodoo-cleanroom/minigl/exports.txt, at their ordinals; the six
  extension names are not exported and come only through mglspy's own wglGetProcAddress, as
  mglspy's own stubs; no instruction a P54C lacks, no x87 but fnstcw; imports KERNEL32 and USER32
  only (the next MiniGL is loaded at the first call, never in DllMain, never imported);
- in a 32-bit PE harness: every export pops the bytes exports.txt says, the next MiniGL gets the
  caller's arguments bit for bit under the caller's control word, eax and edx come back
  unchanged, ebx esi edi ebp survive;
- the log: the header, a line per call, the frame filter (vertex attributes inside
  glBegin/glEnd are draw calls, outside they are state), images hashed by the GL 1.1 unpack rule
  (alignment, row length, skips, GL_BITMAP, packed types), vertex arrays followed (gl*Pointer,
  client state, glInterleavedArrays, glPush/PopClientAttrib) for glArrayElement, glDrawArrays and
  glDrawElements;
- nothing the MiniGL returns reaches the log: no '.ret', no '.out', none of the values the next
  returned, and the swap line carries the entry time only;
- a next MiniGL that is missing, is this DLL, or lacks a name: loud lines, every call still
  returns with the right pop.
"""
import re
import shutil
import struct
import subprocess
import sys

import pytest

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import recorder_support as R  # noqa: E402

SIGS = R.MGLSPY / "glsigs.txt"
LOG = "C:\\LOGS\\SPY.LOG"
ENV_BLOCK = b"SST_DUALHEAD=1\0MESA_GLX_FX=fullscreen\0PATH=C:\\WINDOWS\0\0"
EXTS = ["wglSwapIntervalEXT", "glColorTableEXT", "glSelectTextureSGIS", "glMTexCoord2fSGIS",
        "glMTexCoord2fvSGIS", "gl3DfxSetPaletteEXT"]
GL_RGB, GL_RGBA, GL_UB, GL_FLOAT, GL_US = 0x1907, 0x1908, 0x1401, 0x1406, 0x1403
UNPACK = dict(align=0x0CF5, row=0x0CF2, skiprows=0x0CF3, skippix=0x0CF4)


def need_tools():
    miss = R.missing_tools()
    if miss:
        pytest.skip("!!! mglspy NOT built or run: missing %s" % ", ".join(miss))


@pytest.fixture(scope="module")
def model():
    rows, order, md5 = R.gen().build_model("mglspy", str(SIGS), str(R.GLLIST))
    return rows, order, md5


def test_the_table_is_what_mkglsigs_makes():
    """glsigs.txt is mkglsigs.py's output from mingw-w64's GL/gl.h plus its HAND_ROWS: an edit to
    the table that the script does not make (or the reverse) is drift, and fails here"""
    gl_h = "/usr/share/mingw-w64/include/GL/gl.h"
    if not __import__("os").path.exists(gl_h):
        pytest.skip("!!! glsigs.txt NOT checked against mkglsigs.py: no %s" % gl_h)
    out = subprocess.run([sys.executable, str(R.MGLSPY / "mkglsigs.py"), gl_h],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    table = SIGS.read_text()
    assert out.stdout == table
    # and the check can fail: one changed pop is drift
    assert out.stdout.replace("glBegin@4 ", "glBegin@8 ", 1) != table


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    need_tools()
    out = tmp_path_factory.mktemp("mglspy")
    text, rc = R.build("mglspy", out)
    assert rc == 0, text[-4000:]
    return out, text


# ---- the table and the build -----------------------------------------------------------------------
def test_the_table_is_the_minigl_export_list(model):
    rows, order, _ = model
    ex = R.gen().load_gl_exports(R.GLLIST)
    numbered = [n for o, n in ex if o is not None]
    assert len(ex) == 374 and len(numbered) == 368
    assert [r.export for r in rows if order[r.export] is not None] == \
        [n for o, n in sorted((o, n) for o, n in ex if o is not None)]
    assert sorted(r.name for r in rows if order[r.export] is None) == sorted(EXTS)
    for r in rows:
        assert int(r.export.split("@")[1]) == r.pop
    by = {r.name: r for r in rows}
    assert R.gen().through("mglspy", by["wglSwapBuffers"]) and R.gen().through("mglspy", by["wglGetProcAddress"])
    assert not R.gen().through("mglspy", by["glGetError"])   # an answer is never looked at
    assert by["glTexImage2D"].pop == 36 and by["glBitmap"].pop == 28 and by["glMTexCoord2fSGIS"].pop == 12


def test_the_dll_passes_the_audit(built):
    out, text = built
    assert re.search(r"mglspy\.dll: 368 exports, imports KERNEL32\.dll \d+, USER32\.dll 1, "
                     r"x87 \['fnstcw'\], P54C audit clean", text), text[-2000:]
    dll = (out / "mglspy.dll").read_bytes()
    base, size, exps = R.pe_info(dll)
    assert base == 0x62C00000
    want = {n.split("@")[0]: o for o, n in R.gen().load_gl_exports(R.GLLIST) if o is not None}
    assert {n: o for n, (o, _) in exps.items()} == want
    for e in EXTS:
        assert e not in exps
    A = R.audit_mod()
    p = subprocess.run([R.CROSS + "objdump", "-p", str(out / "mglspy.dll")], capture_output=True,
                       text=True, check=True).stdout
    imps = A.pe_imports(p)
    assert set(imps) == {"KERNEL32.dll", "USER32.dll"}
    assert "LoadLibraryA" in imps["KERNEL32.dll"] and imps["USER32.dll"] == ["wsprintfA"]
    bad, _ = A.audit(str(out / "mglspy.dll"), str(R.GLLIST), ["KERNEL32.dll", "USER32.dll"], None,
                     ("fnstcw",), True)
    assert bad == []


def test_two_builds_are_byte_identical(built, tmp_path):
    out, _ = built
    text, rc = R.build("mglspy", tmp_path / "again")
    assert rc == 0, text[-2000:]
    assert (out / "mglspy.dll").read_bytes() == (tmp_path / "again" / "mglspy.dll").read_bytes()


# ---- scenarios -------------------------------------------------------------------------------------
class Script:
    def __init__(self, rows, pool):
        self.by = {r.name: r for r in rows}
        self.pool = pool
        self.calls = []

    def __call__(self, name, *args, flags=0, cw=R.CW_GAME):
        r = self.by[name]
        self.calls.append(R.call(name, r.pop, list(args), flags=flags, cw=cw))
        return self

    def ext(self, name, *args):
        """wglGetProcAddress(name), then a call through the pointer it returned."""
        self("wglGetProcAddress", self.pool.put(name.encode() + b"\0"))
        return self(name, *args, flags=R.VIA_EAX)


def img_rows(pool, addr, rowbytes, rows, stride):
    return b"".join(pool.read(addr + i * stride, rowbytes) for i in range(rows))


def scenarios(rows, order):
    pool = R.Pool()
    env = ["MGLSPY_LOG=" + LOG]
    exp = {}

    every = Script(rows, pool)
    for k, r in enumerate(rows):
        if order[r.export] is None:
            continue
        every(r.name, *R.default_args(r, pool, k))
    every.ext("glMTexCoord2fSGIS", 0x84C0, R.f32(0.5), R.f32(0.25))
    every.ext("glSelectTextureSGIS", 0x84C1)
    every.ext("wglSwapIntervalEXT", 1)
    every.ext("glMTexCoord2fvSGIS", 0x84C0, pool.put(struct.pack("<2f", 0.75, 0.125)))
    pal = pool.region(1024)
    every.ext("gl3DfxSetPaletteEXT", pal)
    exp["pal"] = ".md5 %s n=1024 palette 256x4" % R.md5(pool.read(pal, 1024))
    ct = pool.region(1024)
    every.ext("glColorTableEXT", 0x0DE1, GL_RGBA, 256, GL_RGBA, GL_UB, ct)
    exp["ct"] = ".md5 %s n=1024 colortable 256x1 fmt=0x1908 type=0x1401 align=4 row=0 skip=0,0" % \
        R.md5(pool.read(ct, 1024))
    every("wglGetProcAddress", pool.put(b"glBindTexture\0"))
    every("glBindTexture", 0x0DE1, 77, flags=R.VIA_EAX)

    # one frame of a game; the frame filter decides which lines reach the log
    def frame(s, tex):
        s("glColor4f", R.f32(1), R.f32(0), R.f32(0), R.f32(1))
        s("glBindTexture", 0x0DE1, 5)
        s("glTexImage2D", 0x0DE1, 0, 4, 2, 2, 0, GL_RGBA, GL_UB, tex)
        s("glBegin", 4)
        s("glColor3f", R.f32(0.5), R.f32(0.5), R.f32(0.5))
        s("glVertex3f", R.f32(1), R.f32(2), R.f32(3))
        s("glEnd")
        s("glGetError")
        s("wglSwapBuffers", 0x1100)
    tex = pool.region(16)
    frames = Script(rows, pool)
    for _ in range(3):
        frame(frames, tex)
    frames("wglDeleteContext", 0x2200)

    # the GL 1.1 unpack rule
    u = Script(rows, pool)
    a1 = pool.region(64)
    u("glTexImage2D", 0x0DE1, 0, 3, 3, 2, 0, GL_RGB, GL_UB, a1)          # align 4: stride 12
    exp["u1"] = ".md5 %s n=18 teximage2d 3x2 fmt=0x1907 type=0x1401 align=4 row=0 skip=0,0" % \
        R.md5(img_rows(pool, a1, 9, 2, 12))
    exp["u1_wrong"] = R.md5(img_rows(pool, a1, 9, 2, 9))
    u("glPixelStorei", UNPACK["align"], 1)
    u("glTexImage2D", 0x0DE1, 0, 3, 3, 2, 0, GL_RGB, GL_UB, a1)          # align 1: stride 9
    exp["u2"] = ".md5 %s n=18 teximage2d 3x2 fmt=0x1907 type=0x1401 align=1 row=0 skip=0,0" % \
        R.md5(img_rows(pool, a1, 9, 2, 9))
    u("glPushClientAttrib", 1)
    u("glPixelStoref", UNPACK["align"], R.f32(4.0))
    u("glPixelStorei", UNPACK["row"], 5)
    u("glPixelStorei", UNPACK["skiprows"], 1)
    u("glPixelStorei", UNPACK["skippix"], 2)
    a2 = pool.region(128)
    u("glTexSubImage2D", 0x0DE1, 0, 1, 1, 2, 2, GL_RGBA, GL_UB, a2)      # stride 20, start 28
    exp["u3"] = ".md5 %s n=16 texsubimage2d 2x2 fmt=0x1908 type=0x1401 align=4 row=5 skip=2,1" % \
        R.md5(img_rows(pool, a2 + 28, 8, 2, 20))
    exp["u3_wrong"] = R.md5(img_rows(pool, a2, 8, 2, 8))
    u("glPopClientAttrib")
    a3 = pool.region(64)
    u("glTexImage2D", 0x0DE1, 0, 3, 3, 2, 0, GL_RGB, GL_UB, a3)          # back to align 1
    exp["u4"] = ".md5 %s n=18 teximage2d 3x2 fmt=0x1907 type=0x1401 align=1 row=0 skip=0,0" % \
        R.md5(img_rows(pool, a3, 9, 2, 9))
    u("glPixelStorei", UNPACK["align"], 4)
    a4 = pool.region(64)
    u("glTexImage2D", 0x0DE1, 0, 4, 3, 2, 0, GL_RGBA, 0x8033, a4)        # packed 4444: 2 bytes
    exp["u5"] = ".md5 %s n=12 teximage2d 3x2 fmt=0x1908 type=0x8033 align=4 row=0 skip=0,0" % \
        R.md5(img_rows(pool, a4, 6, 2, 8))
    a5 = pool.region(64)
    u("glBitmap", 10, 3, R.f32(0), R.f32(0), R.f32(10), R.f32(0), a5)     # 2 bytes a row, stride 4
    exp["u6"] = ".md5 %s n=6 bitmap 10x3 fmt=0x1900 type=0x1a00 align=4 row=0 skip=0,0" % \
        R.md5(img_rows(pool, a5, 2, 3, 4))
    a6 = pool.region(128)
    u("glPolygonStipple", a6)
    exp["u7"] = ".md5 %s n=128 stipple 32x32 fmt=0x1900 type=0x1a00 align=4 row=0 skip=0,0" % \
        R.md5(pool.read(a6, 128))
    u("glTexImage2D", 0x0DE1, 0, 4, 2, 2, 0, 0x7777, GL_UB, a6)
    u("glDrawPixels", 0x7FFF0000, 0x7FFF0000, GL_RGBA, GL_UB, a6)
    u("glTexImage2D", 0x0DE1, 0, 4, 2, 2, 0, GL_RGBA, GL_UB, 0)
    lists = pool.put(struct.pack("<4H", 1, 2, 3, 4))
    u("glCallLists", 4, GL_US, lists)
    exp["u8"] = ".md5 %s n=8 lists" % R.md5(pool.read(lists, 8))
    u("glPushClientAttrib", 1)
    u("glPixelStorei", UNPACK["skiprows"], 0x2000000)                    # 32M rows of 16 bytes
    u("glTexImage2D", 0x0DE1, 0, 4, 4, 4, 0, GL_RGBA, GL_UB, a6)
    u("glPopClientAttrib")
    u("glTexImage2D", 0x0DE1, 0, 4, 4, 4, 0, GL_RGBA, GL_UB, a6)
    exp["u9"] = ".md5 %s n=64 teximage2d 4x4 fmt=0x1908 type=0x1401 align=4 row=0 skip=0,0" % \
        R.md5(pool.read(a6, 64))

    # vertex arrays
    a = Script(rows, pool)
    pv = pool.put(struct.pack("<12f", *[float(i) for i in range(12)]))
    pc = pool.put(bytes(range(16, 32)))
    pt = pool.region(64)
    a("glVertexPointer", 3, GL_FLOAT, 0, pv)
    a("glEnableClientState", 0x8074)
    a("glColorPointer", 4, GL_UB, 0, pc)
    a("glEnableClientState", 0x8076)
    a("glTexCoordPointer", 2, GL_FLOAT, 16, pt)
    a("glEnableClientState", 0x8078)
    a("glArrayElement", 2)
    v2 = struct.unpack("<3I", pool.read(pv + 24, 12))
    t2 = struct.unpack("<2I", pool.read(pt + 32, 8))
    exp["ae"] = ".ae 2 v:[%s] c:[%s] t:[%s]" % (",".join("%08x" % w for w in v2),
                                                ",".join(str(b) for b in pool.read(pc + 8, 4)),
                                                ",".join("%08x" % w for w in t2))

    def arrs(elems, v=(pv, 12, 12), c=(pc, 4, 4), t=(pt, 8, 16)):
        out = []
        for tag, (p, n, st), note in (("v", v, "size=3 type=0x1406 stride=0"),
                                      ("c", c, "size=4 type=0x1401 stride=0"),
                                      ("t", t, "size=2 type=0x1406 stride=16")):
            if p is None:
                continue
            out.append(".arr %s .md5 %s n=%d %s" % (tag, R.md5(b"".join(pool.read(p + e * st, n) for e in elems)),
                                                    n * len(elems), note))
        return out
    a("glDrawArrays", 4, 1, 3)
    exp["da"] = arrs([1, 2, 3])
    idx = pool.put(struct.pack("<3H", 2, 0, 1))
    a("glDrawElements", 4, 3, GL_US, idx)
    exp["de"] = [".md5 %s n=6 indices" % R.md5(pool.read(idx, 6))] + arrs([2, 0, 1])
    a("glPushClientAttrib", 2)
    il = pool.region(64)
    a("glInterleavedArrays", 0x2A27, 0, il)                              # GL_T2F_V3F: stride 20
    a("glDrawArrays", 4, 0, 2)
    exp["il"] = [".arr v .md5 %s n=24 size=3 type=0x1406 stride=20" % R.md5(pool.read(il + 8, 12) + pool.read(il + 28, 12)),
                 ".arr t .md5 %s n=16 size=2 type=0x1406 stride=20" % R.md5(pool.read(il, 8) + pool.read(il + 20, 8))]
    a("glPopClientAttrib")
    a("glDisableClientState", 0x8076)
    a("glDrawArrays", 4, 0, 1)
    exp["pop"] = arrs([0], c=(None, 0, 0))

    short = Script(rows, pool)
    short("wglCreateContext", 0x1100)("glBindTexture", 0x0DE1, 3)("glBitmap", 1, 1, 0, 0, 0, 0, 0)
    short("glClear", 0x4100)("wglSwapBuffers", 0x1100)("wglDeleteContext", 0x2200)

    S = [dict(name="every", env=env, calls=every.calls),
         dict(name="frames", env=env + ["MGLSPY_FRAMES=2"], calls=frames.calls),
         dict(name="frames_all", env=env + ["MGLSPY_FRAMES=2", "MGLSPY_OUTSIDE=all"], calls=frames.calls),
         dict(name="unpack", env=env, calls=u.calls),
         dict(name="arrays", env=env, calls=a.calls),
         dict(name="missing", env=env, calls=short.calls, missing="glBitmap"),
         dict(name="missing_gpa", env=env, missing="glBindTexture",
              calls=Script(rows, pool)("wglGetProcAddress", pool.put(b"glBindTexture\0"))
              ("glBindTexture", 0x0DE1, 9, flags=R.VIA_EAX).calls),
         dict(name="nonext", env=env, calls=short.calls, loadlib=1),
         dict(name="self", env=env, calls=short.calls, loadlib=2),
         dict(name="nextpath", env=env + ["MGLSPY_NEXT=D:\\MINIGL\\3DFXGL.DLL"], calls=short.calls),
         dict(name="nextbare", env=env + ["MGLSPY_NEXT=3DFXV.DLL"], calls=short.calls),
         dict(name="default_log", env=[], calls=short.calls)]
    return S, pool, exp


@pytest.fixture(scope="module")
def harness(built, model, tmp_path_factory):
    out, _ = built
    rows, order, _ = model
    if not shutil.which("gcc") or not shutil.which("ld"):
        pytest.skip("!!! the mglspy PE harness NOT run: no host gcc/ld")
    S, pool, exp = scenarios(rows, order)
    nexts = [(r.name, r.pop, False, order[r.export] is None) for r in rows]
    dll = (out / "mglspy.dll").read_bytes()
    text = R.header(dll, "mglspy.dll", nexts, S, pool, ENV_BLOCK)
    try:
        exe = R.compile_harness(text, tmp_path_factory.mktemp("h_spy"))
    except RuntimeError as e:
        if "-m32" in str(e) or "gnu/stubs-32" in str(e) or "elf_i386" in str(e):
            pytest.skip("!!! the mglspy PE harness NOT run: no 32-bit host toolchain (%s)" % str(e)[:200])
        raise
    return dict(exe=exe, scens={s["name"]: s for s in S}, exp=exp, pool=pool, dll=dll,
                nexts=[n for n, _, _, _ in nexts])


_runs = {}


def run(h, scen):
    if scen not in _runs:
        _runs[scen] = R.run(h["exe"], scen)
    return _runs[scen]


def calls_logged(r):
    return [n for n, _ in R.log_calls(r.lines)]


# ---- the boundary -----------------------------------------------------------------------------------
def test_every_export_pops_its_bytes_and_forwards_bit_for_bit(harness, model):
    rows, order, _ = model
    r = run(harness, "every")
    script = harness["scens"]["every"]["calls"]
    got = r.scripted()
    assert len(got) == len(script)
    base, size, exps = R.pe_info(harness["dll"])
    nx = harness["nexts"]
    pop = {r_.name: r_.pop for r_ in rows}
    for c, s in zip(got, script):
        name = s["name"]
        assert c["name"] == name, c
        assert c["popped"] == pop[name] == 4 * len(s["a"]), c
        assert c["regs"] == "ok" and c["cw"] == R.CW_GAME and c["top"] == (0, 0, 0), c
        assert len(c["nexts"]) == 1, c
        n = c["nexts"][0]
        assert n["name"] == name and n["cw"] == R.CW_GAME and n["top"] == 0
        assert n["args"] == [v & 0xFFFFFFFF for v in s["a"]], name
        i = nx.index(name)
        assert c["edx"] == 0xED000000 | i, name
        if name == "wglGetProcAddress":
            asked = harness["pool"].read(s["a"][0], 32).split(b"\0")[0].decode()
            if asked in nx:
                assert base <= c["eax"] < base + size, (asked, hex(c["eax"]))   # mglspy's own stub
                if asked in exps:
                    assert c["eax"] == base + exps[asked][1]                   # the export itself
            else:
                assert c["eax"] == 0                                          # the next's answer
        else:
            assert c["eax"] == 0xA0000011 | (i << 8), name                    # untouched
    # every extension came through a pointer mglspy handed out, and reached the right function
    via = [c for c, s in zip(got, script) if s["flags"] & R.VIA_EAX]
    assert sorted({c["nexts"][0]["name"] for c in via}) == sorted(EXTS + ["glBindTexture"])
    attach = r.calls[0]
    assert attach["name"] == "DllMain(attach)" and attach["eax"] == 1


def test_the_next_minigl_is_loaded_at_the_first_call_not_in_dllmain(harness):
    r = run(harness, "every")
    kinds = [k for k, _ in r.events]
    assert kinds.index("LOADLIBRARY") > kinds.index("ATTACH")
    assert kinds.index("LOADLIBRARY") < kinds.index("NEXT")
    assert r.other("LOADLIBRARY") == ["LOADLIBRARY C:\\GAMES\\QUAKE2\\MGLNEXT.DLL"]
    assert run(harness, "nextpath").other("LOADLIBRARY") == ["LOADLIBRARY D:\\MINIGL\\3DFXGL.DLL"]
    assert run(harness, "nextbare").other("LOADLIBRARY") == ["LOADLIBRARY C:\\GAMES\\QUAKE2\\3DFXV.DLL"]
    assert "# next D:\\MINIGL\\3DFXGL.DLL loaded" in run(harness, "nextpath").lines
    assert r.fakes["FreeLibrary"] == 0


def test_nothing_the_minigl_returns_is_logged(harness):
    r = run(harness, "every")
    assert not [l for l in r.lines if l.startswith((".ret", ".out"))]
    text = r.log
    answers = {c["eax"] for c in r.scripted() if c["eax"]} | {c["edx"] for c in r.scripted()}
    for v in answers:
        for form in ("%08x" % v, "%d" % v, "%d" % (v - (1 << 32))):
            assert form not in text, (hex(v), form)
    sw = [l for l in r.lines if l.startswith("@swap ")]
    assert len(sw) == 1 and re.match(r"@swap 1 qpc=00000001[0-9a-f]{8} cw=027f calls=\d+$", sw[0]), sw
    assert "qpcx" not in text and "tick=" not in sw[0]


def test_the_log(harness, model):
    rows, order, md5 = model
    r = run(harness, "every")
    L = r.lines
    assert re.match(r"# mglspy 1 session=1 pid=4660 tick=\d+ qpf=0000000000123456$", L[0])
    assert L[1:6] == ["# exe C:\\GAMES\\QUAKE2\\quake2.exe", "# dll C:\\GAMES\\QUAKE2\\mglspy.dll",
                      "# log %s max=268435456 frames=all outside=state dump=0 flush=0" % LOG,
                      "# sigs md5=%s n=374 exports=368" % md5,
                      "# next C:\\GAMES\\QUAKE2\\MGLNEXT.DLL loaded"]
    assert L[6:10] == ["@env at first call", "@env win32 get SST_DUALHEAD=(absent)",
                       "@env win32 SST_DUALHEAD=1", "@env win32 MESA_GLX_FX=fullscreen"]
    assert "@env at wglCreateContext" in L
    script = harness["scens"]["every"]["calls"]
    assert calls_logged(r) == [s["name"] for s in script if s["name"] != "wglSwapBuffers"]
    # arguments as typed: enums as 0x, floats as bits, handles, strings, pointers
    assert "glMTexCoord2fSGIS 0x84c0 f:3f000000 f:3e800000" in L
    assert "glMTexCoord2fvSGIS 0x84c0 [3f400000,3e000000]" in L
    assert "glSelectTextureSGIS 0x84c1" in L and "wglSwapIntervalEXT 1" in L
    assert 'wglGetProcAddress s:"glMTexCoord2fSGIS"' in L
    assert "glBindTexture 0x0de1 77" in L
    assert R.after(L, "gl3DfxSetPaletteEXT", ".md5") == [harness["exp"]["pal"]]
    assert R.after(L, "glColorTableEXT", ".md5") == [harness["exp"]["ct"]]
    unrec = [l for l in L if l.startswith("!!! UNRECORDED wglGetProcAddress ")]
    assert len(unrec) == 1 and 's:"str-' in unrec[0]
    ends = [l for l in L if l.startswith("@end ")]
    assert len(ends) == 2 and ends[0].startswith("@end at=wglDeleteContext ") and ends[1].startswith("@end at=detach ")
    assert "@count glMTexCoord2fSGIS 1" in L and "@count wglGetProcAddress 8" in L
    assert r.writes_bad == 0 and r.handles_open == 0
    assert r.creates == [(4, "log", LOG)]


def test_the_frame_filter_and_vertex_attributes(harness):
    f1 = ["glColor4f", "glBindTexture", "glTexImage2D"]
    f2 = ["glColor4f", "glBindTexture", "glTexImage2D", "glBegin", "glColor3f", "glVertex3f", "glEnd", "glGetError"]
    r = run(harness, "frames")
    assert calls_logged(r) == f1 + f2 + f1 + ["wglDeleteContext"]
    assert calls_logged(r).count("glColor3f") == 1 != 3        # 3: an attribute logged as state
    L = r.lines
    assert [l.split()[1] for l in L if l.startswith("@swap ")] == ["1", "2", "3"]
    assert [l for l in L if l.startswith("@swap 1 ")][0].endswith(" calls=9")
    assert "@window 2" in L and "@window-end 2" in L
    assert len(r.nexts) == 28                                   # every call forwarded either way
    assert calls_logged(run(harness, "frames_all")) == f2 * 3 + ["wglDeleteContext"]
    tex = R.after(L, "glTexImage2D", ".md5")
    assert len(tex) == 1 and tex[0].endswith("n=16 teximage2d 2x2 fmt=0x1908 type=0x1401 align=4 row=0 skip=0,0")


def test_images_are_hashed_by_the_unpack_rule(harness):
    r = run(harness, "unpack")
    e = harness["exp"]
    md5s = [l for l in r.lines if l.startswith(".md5 ")]
    assert md5s[:3] == [e["u1"], e["u2"], e["u3"]]
    assert e["u1_wrong"] not in e["u1"] and e["u3_wrong"] not in e["u3"]   # tight rows, no skips
    assert md5s[3:8] == [e["u4"], e["u5"], e["u6"], e["u7"], ".md5 skipped unknown format or type"]
    assert md5s[8:] == [".md5 skipped image over 64 MB", ".md5 null", e["u8"],
                        ".md5 skipped image spans over 256 MB", e["u9"]]


def test_vertex_arrays_are_followed(harness):
    r = run(harness, "arrays")
    e = harness["exp"]
    L = r.lines
    assert R.after(L, "glArrayElement", ".ae") == [e["ae"]]
    i = L.index("glDrawArrays 0x0004 1 3")
    assert L[i + 1:i + 4] == e["da"]
    i = L.index([l for l in L if l.startswith("glDrawElements ")][0])
    assert L[i + 1:i + 5] == e["de"]
    i = L.index("glDrawArrays 0x0004 0 2")
    assert L[i + 1:i + 3] == e["il"]
    i = L.index("glDrawArrays 0x0004 0 1")
    assert L[i + 1:i + 3] == e["pop"]                         # popped back, colour then disabled


def test_a_next_that_lacks_a_name_or_is_missing(harness):
    r = run(harness, "missing")
    assert "!!! MISSING glBitmap - the next DLL does not export it; the call returns 0" in r.lines
    c = [c for c in r.scripted() if c["name"] == "glBitmap"][0]
    assert c["popped"] == 28 and c["eax"] == 0 and c["regs"] == "ok" and c["nexts"] == []
    assert [n["name"] for n in r.nexts] == ["wglCreateContext", "glBindTexture", "glClear",
                                            "wglSwapBuffers", "wglDeleteContext"]
    r = run(harness, "missing_gpa")                 # the export is missing, the MiniGL hands it out
    c = r.scripted()
    assert c[1]["nexts"] and c[1]["nexts"][0]["name"] == "glBindTexture"
    assert c[1]["nexts"][0]["args"] == [0x0DE1, 9]
    assert not any(l.startswith("!!! MISSING") for l in r.lines)
    for scen, why in (("nonext", "# next C:\\GAMES\\QUAKE2\\MGLNEXT.DLL NOT LOADED error=126"),
                      ("self", "# next C:\\GAMES\\QUAKE2\\MGLNEXT.DLL NOT LOADED (it is this DLL)")):
        r = run(harness, scen)
        assert why in r.lines, scen
        assert any(l.startswith("!!! NEXT ") and "every call returns 0" in l for l in r.lines)
        assert [c["popped"] for c in r.scripted()] == [4, 8, 28, 4, 4, 4]
        assert all(c["eax"] == 0 and c["regs"] == "ok" for c in r.scripted())
        assert r.nexts == []
        assert "!!! MISSING glBindTexture - no next DLL; the call returns 0" in r.lines
    assert run(harness, "self").fakes["FreeLibrary"] == 1


def test_the_default_log_sits_beside_the_dll(harness):
    r = run(harness, "default_log")
    assert r.creates == [(4, "log", "C:\\GAMES\\QUAKE2\\mglspy.log")]


def test_v2run_stages_mglspy_in_front_of_a_minigl(tmp_path):
    """the staging the README gives: --gl-driver mglspy --gl-dll mglspy.dll --stage MGLNEXT.DLL=..."""
    import importlib.util
    for p in (R.ROOT / "voodoo-cleanroom" / "voodoo2", R.ROOT / "scripts" / "benchmarks", R.ROOT):
        sys.path.insert(0, str(p))
    spec = importlib.util.spec_from_file_location("v2run_mglspy", R.ROOT / "voodoo-cleanroom" / "voodoo2" / "v2run.py")
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:
        pytest.skip("!!! v2run.py does not import here (%s) - mglspy staging NOT checked" % e)
    dll = tmp_path / "next.dll"
    dll.write_bytes(b"MZ" + bytes(100))
    assert m.gl_dll_stage("mglspy", str(dll))[0] == "mglspy.dll"
    assert m.extra_stage("MGLNEXT.DLL=%s" % dll)[0] == "MGLNEXT.DLL"
    for driver in ("3dfxgl", "opengl32", "mglspy.dll"):        # the game's own names, or not a stem
        with pytest.raises(ValueError):
            m.gl_dll_stage(driver, str(dll))
    for name in ("3dfxgl.dll", "opengl32.dll", "MGLNEXT.DLL.bak"):
        with pytest.raises(ValueError):
            m.extra_stage("%s=%s" % (name, dll))
