"""mglx WP0: the skeleton and the contracts (voodoo-cleanroom/minigl, the clean-room MIT MiniGL
for the Voodoo 2; plan voodoo-cleanroom/docs/v2-minigl-plan.md sections 2.5, 4.1-4.3, 5.1-5.2,
6.2 and 9.1).

Each check asserts the right value AND that the wrong value a bug would give is refused:

* the clean-room tripwire (plan 2.5) over every file of voodoo-cleanroom/minigl/ but out/ - and,
  in its code files, the fork's GPL C identifiers (WP8 review) - and its own patterns on samples
  that must and must not trip them;
* exports.txt: 3dfx's 368 names at their ordinals (ASCII order, base 1), mingw's stack pops
  (libopengl32.a's decorations without wglSwapMultipleBuffers, plus DllInitialize@12), the
  export tables of the four 3dfx builds (objdump -p only), the 58 milestone-1 names and the six
  wglGetProcAddress names each owned once by a plan 5.1 file under the brief's rules, and the
  same owners in README.md and in src/mgl.h;
* glide2x.def: the Glide 2 imports, decorated as 3dfx's stock glide2x exports them (g2shot's
  list), the same functions src/mgl_glide.h declares;
* the value test: every GR_ constant, the fbzMode and packet-3 bits, the struct layouts and the
  stack pops of src/mgl_glide.h and src/mgl_transport.h against the Glide 2 fork's headers
  (glide.h, glidesys.h, cvgdefs.h), mgl_transport.h's three packet 3 header forms (WP8)
  evaluated against the same forms in the fork's cvgdefs.h fields, and src/mgl.h's GL_
  constants, types and stack pops against mingw's GL/gl.h and GL/glext.h;
* the SKELETON build: no C runtime (the entry point is DllMain), 368 exports at their ordinals,
  OPENGL32.dll, imports only from plan 5.2's lists, audit.py, the version resource carries
  mglx 0.1.N, two builds are byte-identical, .buildnum untouched by `make dll`; and in a 32-bit
  PE harness (tests/native/harness/minigl_pe_x86.c): DllMain, DllInitialize, every stub's
  stack pop, the relocations, the log and its switches;
* the normal build (WP8) in the same harness, playing a Voodoo 2's glide2x.dll and Glide's
  side of the private FIFO transport over a memory FIFO: the DLL's x87 code draws nine batches
  through step C, and every packet is the plan 9.1 header (mgl_transport.h's helpers) over the
  vertices step B hands Glide for the same batch, packed by the rule emit_pkt.c documents; the
  FIFO contract holds at every Glide entry (nothing past *fifoPtr, the room right, forget()
  before a draw); the same words at PC24, with MGLX_VALIDATE=1, MGLX_EMIT=asm and without
  V2TC; when makeRoom makes no room or moves Glide's serial, step C stops there and step B
  draws the rest of the batch (per batch, the triangles of the packets and of step B's draws
  are step B's alone, in order); and step B, draw for draw, when the transport is off,
  absent, NULL or another ABI;
* the contract: one empty module per owner, generated from src/mgl.h and exports.txt alone,
  links into a full DLL (the work packages can be written apart and still link); every
  function src/mgl.h declares (the compiler's own list) has an owner; a partial tree links
  with fallbacks, a package header's functions included; a module that defines a name
  exports.txt still stubs does not link;
* audit.py and gen_exports.py refuse what they exist to refuse.

Skips are loud: without mingw, the fork's build tree, a host gcc -m32 or 3dfx's DLLs, the test
that needs them says what was NOT checked. Every build goes to a temporary directory; nothing
is written into the tree.
"""
import hashlib
import importlib.util
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")   # read-only
MGL = CR / "minigl"
SRC = MGL / "src"
EXPORTS = MGL / "exports.txt"
GLIDE_DEF = MGL / "glide2x.def"
README = MGL / "README.md"
G2SHOT = CR / "voodoo2" / "tools" / "g2shot" / "exports.txt"
HARNESS = ROOT / "tests" / "native" / "harness" / "minigl_pe_x86.c"
FORK_PIN = "v2fork-9b594e61076f"
FORK_GLIDE_H = Path("glide2x/cvg/glide/src/glide.h")
THREEDFX = ("q2_3dfxgl.dll", "mgl226.dll", "mgl145.dll", "mgl148.dll")

CROSS = "i686-w64-mingw32-"
MT = {t: shutil.which(CROSS + t) for t in ("gcc", "objdump", "nm", "dlltool", "windres", "strip",
                                            "objcopy")}
MAKE = shutil.which("make")
CC = shutil.which("gcc")
LD = shutil.which("ld")
# tests/python/test_h5_lfb_dstalign.py's freestanding 32-bit flags
X86_CFLAGS = ["-m32", "-std=gnu11", "-O1", "-Wall", "-ffreestanding", "-fno-builtin", "-fno-pie",
              "-fno-stack-protector", "-fno-asynchronous-unwind-tables",
              "-fno-tree-loop-distribute-patterns", "-mno-sse"]

# plan section 5.1: every file that may own a name
WP0 = ("dll.c", "log.c", "mem.c")
REQUIRED = WP0 + ("wgl.c", "window.c", "state.c", "matrix.c", "ident.c", "combine.c", "vtx.c",
                  "xform.c", "clip.c", "emit_api.c", "tex.c", "texconv.c", "texmem.c", "lfb.c")
OPTIONAL = ("emit_pkt.c", "emit_x87.S")
OWNERS = REQUIRED + OPTIONAL

# plan section 5.2: the imports mglx may have. Written out here, not read from audit.py, so
# that a name added there without the plan's say-so fails this test.
ALLOWED = {
    "KERNEL32.DLL": {"DisableThreadLibraryCalls", "GetEnvironmentVariableA", "GetModuleHandleA",
                     "GetModuleFileNameA", "GetProcAddress", "LoadLibraryA", "CreateFileA",
                     "WriteFile", "SetFilePointer", "FlushFileBuffers", "CloseHandle",
                     "GetProcessHeap", "HeapAlloc", "HeapFree", "GetTickCount", "ExitProcess",
                     "QueryPerformanceCounter", "QueryPerformanceFrequency"},
    "USER32.DLL": {"WindowFromDC", "GetClientRect", "GetWindowLongA", "SetWindowLongA",
                   "CallWindowProcA", "wsprintfA"},
}

# the 58 exported names of milestone 1 and their owners (the brief's table; README.md's too)
M1 = {
    "DllInitialize": "dll.c",
    **{n: "state.c" for n in ("glAlphaFunc", "glBlendFunc", "glCullFace", "glDepthFunc",
                              "glDepthMask", "glDisable", "glEnable", "glGetError",
                              "glPolygonMode", "glScissor", "glShadeModel", "glTexEnvf")},
    **{n: "matrix.c" for n in ("glDepthRange", "glFrustum", "glGetFloatv", "glLoadIdentity",
                               "glLoadMatrixf", "glMatrixMode", "glOrtho", "glPopMatrix",
                               "glPushMatrix", "glRotatef", "glScalef", "glTranslatef",
                               "glViewport")},
    "glGetString": "ident.c",
    **{n: "vtx.c" for n in ("glBegin", "glColor3f", "glColor3fv", "glColor4f", "glColor4fv",
                            "glColor4ubv", "glEnd", "glTexCoord2f", "glVertex2f", "glVertex3f",
                            "glVertex3fv")},
    **{n: "tex.c" for n in ("glBindTexture", "glDeleteTextures", "glTexImage2D",
                            "glTexParameterf", "glTexSubImage2D")},
    **{n: "lfb.c" for n in ("glClear", "glClearColor", "glDrawBuffer", "glFinish",
                            "glReadPixels")},
    **{n: "wgl.c" for n in ("wglChoosePixelFormat", "wglCreateContext", "wglDeleteContext",
                            "wglDescribePixelFormat", "wglGetCurrentContext", "wglGetCurrentDC",
                            "wglGetProcAddress", "wglMakeCurrent", "wglSetPixelFormat",
                            "wglSwapBuffers")},
}
# the six names wglGetProcAddress answers (plan 4.2): owner and stack pop
EXT = {"wglSwapIntervalEXT": ("wgl.c", 4), "glColorTableEXT": ("tex.c", 24),
       "gl3DfxSetPaletteEXT": ("tex.c", 4), "glSelectTextureSGIS": ("vtx.c", 4),
       "glMTexCoord2fSGIS": ("vtx.c", 12), "glMTexCoord2fvSGIS": ("vtx.c", 8)}
# and the names it answers with one of their functions (exports.txt's "#alias" lines):
# the extension GL_EXTENSIONS advertises, the name 3dfx's builds answer and Hexen II asks for
ALIAS = {"3DFX_set_global_palette": "gl3DfxSetPaletteEXT"}
# names it must still answer NULL: in 3dfx's table but not advertised by mglx, a respelling
NOT_EXT = ("gl3DfxNullExt", "3dfx_set_global_palette", "3DFX_set_global_palette ",
           "GL_3DFX_set_global_palette", "glActiveTextureARB", "glColorTableEXT@24", "")

# the wgl exports with their Win32 types (wingdi.h declares six, src/mgl.h's glue four)
WGL_SIGS = {
    "wglChoosePixelFormat": ("int", "HDC hdc, const PIXELFORMATDESCRIPTOR *pfd"),
    "wglCreateContext": ("HGLRC", "HDC hdc"),
    "wglDeleteContext": ("BOOL", "HGLRC hglrc"),
    "wglDescribePixelFormat": ("int", "HDC hdc, int format, UINT bytes, PIXELFORMATDESCRIPTOR *pfd"),
    "wglGetCurrentContext": ("HGLRC", "void"),
    "wglGetCurrentDC": ("HDC", "void"),
    "wglGetProcAddress": ("PROC", "LPCSTR name"),
    "wglMakeCurrent": ("BOOL", "HDC hdc, HGLRC hglrc"),
    "wglSetPixelFormat": ("BOOL", "HDC hdc, int format, const PIXELFORMATDESCRIPTOR *pfd"),
    "wglSwapBuffers": ("BOOL", "HDC hdc"),
}


def _load(modname, path):
    """Import one of the tree's scripts without writing a __pycache__ into the tree."""
    spec = importlib.util.spec_from_file_location(modname, path)
    mod = importlib.util.module_from_spec(spec)
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    return mod


GEN = _load("mglx_gen_exports", MGL / "gen_exports.py")
AUD = _load("mglx_audit", MGL / "audit.py")


# ---- helpers --------------------------------------------------------------------------------

def _env():
    env = dict(os.environ)
    for k in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES"):
        env.pop(k, None)
    env["LC_ALL"] = "C"
    return env


def _run(cmd, cwd=None, check=True, timeout=600):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True,
                       env=_env(), timeout=timeout)
    if check and r.returncode != 0:
        raise AssertionError("%s failed (%d):\n%s\n%s" % (" ".join(str(c) for c in cmd),
                             r.returncode, r.stdout[-6000:], r.stderr[-6000:]))
    return r


def _need_mingw(what):
    missing = [CROSS + t for t, p in MT.items() if p is None] + ([] if MAKE else ["make"])
    if missing:
        pytest.skip("%s absent - %s was NOT checked" % (", ".join(missing), what))


def _md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


def _exports_rows(path=EXPORTS):
    """[(ordinal or None, name, pop, owner)] - this test's own reading of exports.txt."""
    rows = []
    for ln in Path(path).read_text().splitlines():
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        m = re.match(r"^(\d+|-) (\w+)@(\d+) (\S+)$", ln)
        assert m, "exports.txt: a row that is not '<ordinal> <name>@<pop> <owner>': %r" % ln
        rows.append((None if m.group(1) == "-" else int(m.group(1)), m.group(2),
                     int(m.group(3)), m.group(4)))
    return rows


def _glide_def(path=GLIDE_DEF):
    """{name: pop} from glide2x.def, each line 'grX@N == _grX@N'."""
    out = {}
    for ln in Path(path).read_text().splitlines():
        if not ln.startswith((" ", "\t")):
            continue
        m = re.match(r"^\s+(\w+)@(\d+) == _(\w+)@(\d+)$", ln)
        assert m, "glide2x.def: %r is not 'name@N == _name@N'" % ln
        assert m.group(1) == m.group(3) and m.group(2) == m.group(4), ln
        assert m.group(1) not in out, "glide2x.def lists %s twice" % m.group(1)
        out[m.group(1)] = int(m.group(2))
    return out


def _g2shot():
    if not G2SHOT.is_file():
        pytest.skip("%s absent - the stock glide2x export list was NOT checked" % G2SHOT)
    out = {}
    for ln in G2SHOT.read_text().split():
        m = re.match(r"^_(\w+)@(\d+)$", ln)
        if m:
            out[m.group(1)] = int(m.group(2))
    return out


def _fork():
    """The Glide 2 fork's build tree: the pinned one, else the newest v2fork-* with glide.h."""
    cands = []
    for base in (CR / "build", MAIN_CR / "build"):
        if (base / FORK_PIN / FORK_GLIDE_H).is_file():
            return base / FORK_PIN
        cands += [p for p in base.glob("v2fork-*") if (p / FORK_GLIDE_H).is_file()]
    if cands:
        return max(cands, key=lambda p: p.stat().st_mtime)
    pytest.skip("no Glide 2 fork build tree (voodoo-cleanroom/build/%s or another v2fork-*) - "
                "src/mgl_glide.h was NOT compared with the fork's headers" % FORK_PIN)


def _fork_flags(f):
    return ["-D__WIN32__", "-I", f / "glide2x/cvg/glide/src", "-I", f / "glide2x/cvg/incsrc",
            "-I", f / "swlibs/fxmisc"]


def _values(tmp, name, head, exprs, flags):
    """Compile `head` + an array of `exprs` (unsigned ints) with mingw; return their values."""
    body = head + "\nconst unsigned int mgl_v[] __attribute__((section(\".mglv\"), used)) = {\n"
    body += "".join("    (unsigned int)(%s),\n" % e for e in exprs)
    body += "    0x5EC7105Eu,   /* the end: the section may be padded past it */\n};\n"
    c, o, b = tmp / (name + ".c"), tmp / (name + ".o"), tmp / (name + ".bin")
    c.write_text(body)
    r = _run([MT["gcc"], "-std=gnu11", "-O0", "-w", "-c", *flags, c, "-o", o], check=False)
    if r.returncode:
        undeclared = sorted(set(re.findall(r"'(\w+)' undeclared", r.stderr)))
        raise AssertionError("%s does not compile%s:\n%s" % (
            name, (" - not declared there: " + ", ".join(undeclared)) if undeclared else "",
            r.stderr[-5000:]))
    _run([MT["objcopy"], "-O", "binary", "--only-section=.mglv", o, b])
    data = b.read_bytes()
    n = len(exprs)
    # the sentinel, then at most the section's alignment of zero padding
    assert data[4 * n:4 * n + 4] == struct.pack("<I", 0x5EC7105E), (name, len(data), n)
    assert len(data) - 4 * (n + 1) < 64 and not data[4 * (n + 1):].strip(b"\0"), (name, len(data))
    return list(struct.unpack_from("<%dI" % n, data))


def _decorations(tmp, name, head, funcs, flags):
    """{function: stack pop} as the compiler decorates the references a TU makes."""
    body = head + "\nvoid mgl_refs(void **out)\n{\n"
    body += "".join("    out[%d] = (void *)%s;\n" % (i, f) for i, f in enumerate(funcs)) + "}\n"
    c, o = tmp / (name + ".c"), tmp / (name + ".o")
    c.write_text(body)
    _run([MT["gcc"], "-std=gnu11", "-O0", "-w", "-c", *flags, c, "-o", o])
    out = {}
    for ln in _run([MT["nm"], "-u", o]).stdout.split():
        m = re.match(r"^(?:__imp_)?_(\w+)@(\d+)$", ln)
        if m:
            out[m.group(1)] = int(m.group(2))
    return out


def _objdump_p(path):
    return _run([MT["objdump"], "-p", path]).stdout


def _imports(p_text):
    """({DLL upper-case: [names]}, [by-ordinal]) from objdump -p."""
    return AUD.parse_imports(p_text)


# ---- the clean-room tripwire (plan 2.5) ---------------------------------------------------

LABELS = ("tsuDataList", "curTriSize", "packCol", "intArea", "zArea")
TRIPWIRE = [
    ("the vintage SGL ICD's identifier prefix __glSST", re.compile(r"__glSST", re.I)),
    ("SGI's copyright line", re.compile(
        r"^[^\n]*(?:copyright[^\n]*silicon\s+graphics|silicon\s+graphics[^\n]*copyright)",
        re.I | re.M)),
    ("the UNPUBLISHED PROPRIETARY legend", re.compile(r"unpublished\s+proprietary", re.I)),
    ("the unpublished-rights legend", re.compile(r"unpublished[\s\-]+rights\s+reserved", re.I)),
    ("the 3DFX GLIDE GENERAL PUBLIC LICENSE header", re.compile(
        r"3dfx\s+glide\s+(?:source\s+code\s+)?general\s+public\s+license", re.I)),
    ("3dfx's copyright line", re.compile(
        r"^[^\n]*(?:copyright[^\n]*3dfx\s+interactive|3dfx\s+interactive[^\n]*copyright)",
        re.I | re.M)),
    ("a label of the fork's triangle asm", re.compile(
        r"(?<![A-Za-z0-9_])(?:%s)(?![a-z])" % "|".join(LABELS))),
    ("a label of the fork's triangle asm (any case)", re.compile(
        r"(?<![A-Za-z0-9_])(?:%s)(?![A-Za-z0-9_])" % "|".join(LABELS), re.I)),
]
TRIP_NAME = re.compile(r"^sst_", re.I)       # the SGL ICD's SST_*.c source files

# The fork's GPL C identifiers (its CMDFIFO transport and triangle setup: gc fields, macros,
# functions) - WP8 review, 2026-12-23: the labels above are xdraw2's, and nothing caught a line
# of the fork's C, such as `hdr = gc->cmdTransportInfo.triPacketHdr | SSTCP_PKT3_BDDBDD;`,
# pasted into emit_pkt.c. Read in CODE files only (_is_code): the transport ABI's own field names
# (cullStripHdr, paramMask, fifoPtr, fifoRoom, vertexBytes, stateSerial - mgl_transport.h, plan
# 9.1) are interface facts and stay allowed everywhere, and so do the docs' notes about the fork.
FORK_IDENTS = ("cmdTransportInfo", "tPackPtr", "packetVal", "triPacketHdr", "roomToReadPtr",
               "roomToEnd", "fifoJmpHdr", "v2tc_gc", "V2TC_FORGET", "GR_DCL_GC", "FIFO_ASSERT",
               "P6FENCE", "GDBG_INFO", "_FifoMakeRoom", "TRI_PACKET_BEGIN")
FORK_PREFIXES = ("_grV2X", "SSTCP_PKT3")    # SSTCP_PKT3_BDDBDD, _grV2X<anything>
CODE_SUFFIXES = {".c", ".h", ".S", ".s", ".asm", ".inc", ".py", ".sh", ".def", ".rc", ".mk"}
CODE_TRIPWIRE = [
    ("an identifier of the fork's GPL C", re.compile(
        r"(?<![A-Za-z0-9_])(?:%s)(?![A-Za-z0-9_])" % "|".join(FORK_IDENTS))),
    ("an identifier prefix of the fork's GPL C", re.compile(
        r"(?<![A-Za-z0-9_])(?:%s)" % "|".join(FORK_PREFIXES))),
]
# each CODE_TRIPWIRE pattern on code that must trip it, and code that must not
CODE_TRIP_SAMPLES = [
    (0, "hdr = gc->cmdTransportInfo.triPacketHdr | SSTCP_PKT3_BDDBDD;",
     "hdr = *tp->cullStripHdr | k << 6;"),
    (0, "    FxU32 *tPackPtr = gc->cmdTransportInfo.fifoPtr;", "FxU32 *p = *tp->fifoPtr;"),
    (0, "if (gc->cmdTransportInfo.roomToEnd < need)", "if (*tp->fifoRoom < need)"),
    (0, "packetVal = (k << SSTCP_PKT3_NUMVERTEX_SHIFT);", "int packetValid = 1;"),
    (0, "GR_DCL_GC;", "MglCtx *gc_of_this_context;"),
    (0, "FIFO_ASSERT();", "MGL_FIFO_ROOM_ASSERTED"),
    (0, "P6FENCE;", "a P6 fence, which a P54C never needs"),
    (0, '    GDBG_INFO(80, "%s\\n", FN_NAME);', "mgl_log(\"%s\", what);"),
    (0, "_FifoMakeRoom(bytes, __FILE__, __LINE__);", "tp->makeRoom(bytes);"),
    (0, "TRI_PACKET_BEGIN(gc, k);", "MGL_PKT3_TRI_BEGIN"),
    (0, "roomToReadPtr -= 4;", "roomToReader"),
    (0, "fifoJmpHdr = 0;", "the FIFO's jump packet"),
    (0, "struct v2tc_gc *g;", "v2tc_gcount"),
    (0, "if (flags & V2TC_FORGET)", "FXV2X_FLAG_V2TC"),
    (1, "SSTCP_PKT3_BDDBDD", "MGL_PKT3_BDDBDD"),
    (1, "_grV2XGetTransport(1);", "_fxV2XGetTransport@4"),
]

# each pattern on text that must trip it and text that must not (the tree's own wording)
TRIP_SAMPLES = [
    (0, "void __glSSTSwapBuffers(void);", "__gl_sst and GL_SGIS_multitexture"),
    (1, " * Copyright 1991-1997, Silicon Graphics, Inc.", "Silicon Graphics made the IRIS"),
    (1, "Silicon Graphics, Inc. - Copyright 1993", "SGI's 1991-1997 copyright line"),
    (2, "UNPUBLISHED PROPRIETARY SOURCE CODE",
     "the legend that marks SGI's source as unpublished and proprietary"),
    (3, "UNPUBLISHED -- RIGHTS RESERVED", "rights reserved by nobody"),
    (3, "Unpublished rights reserved",
     "published rights reserved"),
    (4, "the 3DFX GLIDE GENERAL PUBLIC LICENSE (GPL)",
     "3dfx's own Glide public licence, which is not the GNU GPL"),
    (4, "3DFX GLIDE Source Code General Public License", "the GNU General Public License"),
    (5, "COPYRIGHT 3DFX INTERACTIVE, INC. 1999",
     "the Glide licence header and 3dfx's copyright line;"),
    (5, " * Copyright (c) 1995, 3Dfx Interactive, Inc.",
     "GL_VENDOR is 3Dfx Interactive Inc. in every personality"),
    (6, "tsuDataList:", "TSU data, listed"),
    (6, "    mov curTriSize, eax", "the current triangle's size"),
    (6, "packCol0:", "packColor and MGL_PKT3_PACKEDCOLOR"),
    (6, "jmp intArea_neg", "printArea or intAreas"),
    (6, "zArea dd 0", "sizeArea"),
    (7, "INTAREA equ 4", "PACKEDCOLOR"),
]


def _tree_files(root):
    """Every file under root but out/ directories and caches."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if d not in ("out", "__pycache__", ".pytest_cache"))
        for f in sorted(filenames):
            out.append(Path(dirpath) / f)
    return out


def _is_code(p):
    """a file the tree builds or runs (C, headers, asm, scripts, the .def/.rc, a Makefile) -
    CODE_TRIPWIRE reads these and not the prose (README, CHANGELOG, plan notes), where an
    interface fact about the fork may be named"""
    return p.suffix in CODE_SUFFIXES or p.name == "Makefile"


def _tripwire_hits(root):
    hits = []
    for p in _tree_files(root):
        rel = p.relative_to(root)
        if TRIP_NAME.match(p.name):
            hits.append("%s: a file named after the SGL ICD's SST_ prefix" % rel)
        text = p.read_bytes().decode("latin-1")
        for what, rx in TRIPWIRE + (CODE_TRIPWIRE if _is_code(p) else []):
            for m in rx.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                hits.append("%s:%d: %s (%r)" % (rel, line, what, m.group(0).strip()[:60]))
    return hits


def test_the_tripwire_patterns_trip_on_what_they_must_and_only_that():
    for i, bad, good in TRIP_SAMPLES:
        what, rx = TRIPWIRE[i]
        assert rx.search(bad), "%s missed %r" % (what, bad)
        assert not any(r.search(good) for _w, r in TRIPWIRE), \
            "the tripwire fires on harmless text %r" % good
    for name in ("SST_tri.c", "sst_export.c", "Sst_Init.C"):
        assert TRIP_NAME.match(name), name
    for name in ("mgl_sst.c", "sstcp.h", "tsst_.c"):
        assert not TRIP_NAME.match(name), name


def test_the_code_tripwire_trips_on_the_forks_c_and_only_that():
    for i, bad, good in CODE_TRIP_SAMPLES:
        what, rx = CODE_TRIPWIRE[i]
        assert rx.search(bad), "%s missed %r" % (what, bad)
        assert not any(r.search(good) for _w, r in CODE_TRIPWIRE + TRIPWIRE), \
            "the tripwire fires on harmless code %r" % good
    for ident in FORK_IDENTS:
        assert CODE_TRIPWIRE[0][1].search("x = %s;" % ident), ident
        assert not CODE_TRIPWIRE[0][1].search("x = my%s;" % ident), ident
        assert not CODE_TRIPWIRE[0][1].search("x = %sX;" % ident), ident
    for name in ("cullStripHdr", "paramMask", "fifoPtr", "fifoRoom", "vertexBytes",
                 "stateSerial", "makeRoom", "forget"):          # mgl_transport.h's ABI fields
        assert not any(r.search("tp->%s" % name) for _w, r in CODE_TRIPWIRE), name


def test_the_code_tripwire_reads_code_and_leaves_the_docs(tmp_path):
    """the failing input of the WP8 review: the fork's line pasted into a C file trips; the same
    words in a Markdown note do not (the docs may name an interface fact about the fork)"""
    line = "hdr = gc->cmdTransportInfo.triPacketHdr | SSTCP_PKT3_BDDBDD;\n"
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "emit_pkt.c").write_text("/* mglx */\n" + line)
    (tmp_path / "src" / "x.S").write_text("\tcall _FifoMakeRoom\n")
    (tmp_path / "wine").mkdir()
    (tmp_path / "wine" / "run.sh").write_text("echo P6FENCE\n")
    (tmp_path / "Makefile").write_text("CFLAGS += -DNDEBUG # GDBG_INFO\n")
    (tmp_path / "CHANGELOG.md").write_text(line)
    (tmp_path / "README.md").write_text("the fork's cmdTransportInfo holds fifoPtr\n")
    hits = _tripwire_hits(tmp_path)
    assert any(h.startswith("src/emit_pkt.c:2:") and "GPL C" in h for h in hits), hits
    assert any(h.startswith("src/x.S:1:") for h in hits), hits
    assert any(h.startswith("wine/run.sh:1:") for h in hits), hits
    assert any(h.startswith("Makefile:1:") for h in hits), hits
    assert not any(h.startswith(("CHANGELOG.md", "README.md")) for h in hits), hits


def test_the_tripwire_walks_subdirectories_and_skips_only_out(tmp_path):
    (tmp_path / "probe").mkdir()
    (tmp_path / "out").mkdir()
    (tmp_path / "probe" / "case.c").write_text("int x; /* tsuDataList */\n")
    (tmp_path / "out" / "stubs.c").write_text("__glSSTFoo();\n")
    (tmp_path / "SST_tri.c").write_text("int y;\n")
    hits = _tripwire_hits(tmp_path)
    assert any(h.startswith("probe/case.c:1:") for h in hits), hits
    assert any(h.startswith("SST_tri.c:") for h in hits), hits
    assert not any(h.startswith("out/") for h in hits), hits


def test_the_minigl_tree_carries_nothing_the_tripwire_names():
    assert (MGL / "CLEANROOM.md").is_file() and (SRC / "mgl.h").is_file()
    files = _tree_files(MGL)
    assert len(files) >= 15, files
    hits = _tripwire_hits(MGL)
    assert not hits, "clean-room tripwire (plan 2.5):\n" + "\n".join(hits)


# ---- exports.txt ------------------------------------------------------------------------------

def test_exports_txt_is_3dfxs_table_at_3dfxs_ordinals():
    rows = _exports_rows()
    numbered = [r for r in rows if r[0] is not None]
    names = [r[1] for r in rows]
    assert len(names) == len(set(names)), "a name twice in exports.txt"
    assert len(numbered) == 368
    assert sorted(r[0] for r in numbered) == list(range(1, 369))
    by_ascii = sorted(r[1] for r in numbered)
    assert [r[1] for r in sorted(numbered)] == by_ascii, "ordinal = ASCII place + 1"
    # the wrong order a case-insensitive sort would give is a different table
    assert sorted(by_ascii, key=str.lower) != by_ascii
    ords = {r[1]: r[0] for r in numbered}
    assert ords["DllInitialize"] == 1
    assert [ords[n] for n in by_ascii if n.startswith("Glmf")] == list(range(2, 8))
    assert min(o for n, o in ords.items() if n.startswith("gl")) == 8
    assert max(o for n, o in ords.items() if n.startswith("gl")) == 344
    assert sorted(o for n, o in ords.items() if n.startswith("wgl")) == list(range(345, 369))
    assert "wglSwapMultipleBuffers" not in ords      # mingw has it, 3dfx's builds do not
    assert all(r[2] % 4 == 0 for r in rows)
    assert {r[1]: r[2] for r in numbered}["glFrustum"] == 48       # six GLdoubles
    assert {r[1]: r[2] for r in numbered}["glClearDepth"] == 8      # one GLclampd


def test_exports_pops_are_mingws_libopengl32_decorations():
    _need_mingw("exports.txt's stack pops against mingw's libopengl32.a")
    lib = Path(_run([MT["gcc"], "-print-file-name=libopengl32.a"]).stdout.strip())
    if not lib.is_file():
        pytest.skip("mingw's libopengl32.a absent - the stack pops were NOT checked against it")
    mingw = set()
    for ln in _run([MT["nm"], lib]).stdout.splitlines():
        m = re.match(r"^[0-9a-f]+ T _(\w+@\d+)$", ln)
        if m:
            mingw.add(m.group(1))
    assert len(mingw) == 368, len(mingw)
    ours = {"%s@%d" % (n, p) for o, n, p, _w in _exports_rows() if o is not None}
    assert ours == (mingw - {"wglSwapMultipleBuffers@8"}) | {"DllInitialize@12"}
    assert "glBegin@4" in ours and "glBegin@8" not in ours


def test_exports_are_the_four_3dfx_builds_tables():
    _need_mingw("exports.txt against 3dfx's export tables")
    dirs = [CR / "voodoo2" / "out" / "minigl", MAIN_CR / "voodoo2" / "out" / "minigl"]
    dlls = [d / n for n in THREEDFX for d in dirs if (d / n).is_file()]
    found = {p.name for p in dlls}
    if not found:
        pytest.skip("none of 3dfx's MiniGL builds (%s) in voodoo2/out/minigl - exports.txt was "
                    "NOT compared with their export tables" % ", ".join(THREEDFX))
    want = sorted((o, n) for o, n, _p, _w in _exports_rows() if o is not None)
    seen = set()
    for p in dlls:
        if p.name in seen:
            continue
        seen.add(p.name)
        name, base, rows, fwd = AUD.parse_exports(_objdump_p(p))      # objdump -p only
        assert name.upper() == "OPENGL32.DLL" and base == 1 and not fwd, (p, name, base)
        assert sorted(rows) == want, "%s's exports differ from exports.txt" % p.name
    assert seen == found


def _rule_owner(name):
    """The brief's ownership rules, written apart from exports.txt."""
    if name == "DllInitialize":
        return "dll.c"
    if name.startswith("wgl"):
        return "wgl.c"
    if name == "glGetString":
        return "ident.c"
    if re.fullmatch(r"gl(?:Begin|End|Vertex\w+|Color\d\w*|TexCoord\w+|MTexCoord\w+SGIS|"
                    r"SelectTextureSGIS)", name):
        return "vtx.c"
    if name in ("glGetFloatv", "glMatrixMode", "glLoadIdentity", "glLoadMatrixf",
                "glPushMatrix", "glPopMatrix", "glRotatef", "glScalef", "glTranslatef",
                "glFrustum", "glOrtho", "glViewport", "glDepthRange"):
        return "matrix.c"
    if re.fullmatch(r"gl(?:BindTexture|DeleteTextures|TexImage2D|TexSubImage2D|TexParameter\w+|"
                    r"ColorTableEXT|3DfxSetPaletteEXT)", name):
        return "tex.c"
    if name in ("glReadPixels", "glClear", "glClearColor", "glDrawBuffer", "glFinish"):
        return "lfb.c"
    return "state.c"


def test_every_milestone_1_name_has_exactly_one_owner_by_the_rules():
    rows = _exports_rows()
    owned = {n: w for o, n, _p, w in rows if o is not None and w != "stub"}
    ext = {n: (w, p) for o, n, p, w in rows if o is None}
    assert set(w for _o, _n, _p, w in rows) <= set(OWNERS) | {"stub"}
    assert owned == M1, sorted(set(owned.items()) ^ set(M1.items()))
    assert len(owned) == 58
    assert ext == EXT, sorted(set(ext.items()) ^ set(EXT.items()))
    for name, owner in list(owned.items()) + [(n, w) for n, (w, _p) in ext.items()]:
        assert _rule_owner(name) == owner, (name, owner)
        assert owner in OWNERS
    # the choice the plan's WP7 row would have made instead
    assert ext["wglSwapIntervalEXT"][0] != "lfb.c"
    counts = {}
    for _n, w in owned.items():
        counts[w] = counts.get(w, 0) + 1
    assert counts == {"dll.c": 1, "wgl.c": 10, "state.c": 12, "matrix.c": 13, "ident.c": 1,
                      "vtx.c": 11, "tex.c": 5, "lfb.c": 5}


def _readme_owners():
    """{name: file} from README.md's 'Who writes what' table (both name columns)."""
    text = README.read_text()
    sect = text.split("## Who writes what", 1)[1].split("\n## ", 1)[0]
    out, files = {}, []
    for ln in sect.splitlines():
        m = re.match(r"^\| `([\w.]+)` \| WP\d+ \| [^|]* \| ([^|]*) \| ([^|]*) \|$", ln)
        if not m:
            continue
        files.append(m.group(1))
        for col in (m.group(2), m.group(3)):
            for n in (x.strip() for x in col.split(",")):
                if n and n != "-":
                    assert n not in out, "README.md gives %s to two files" % n
                    out[n] = m.group(1)
    return out, files


def test_readme_has_the_same_owner_table():
    out, files = _readme_owners()
    assert sorted(files) == sorted(OWNERS), files
    want = dict(M1)
    want.update({n: w for n, (w, _p) in EXT.items()})
    assert out == want, sorted(set(out.items()) ^ set(want.items()))


def test_mgl_h_declares_each_name_under_its_owner():
    text = (SRC / "mgl.h").read_text()
    sect = text.split("The GL entry points mglx implements in milestone 1", 1)[1]
    sect = sect.split("Shared constants", 1)[0]
    group, seen = None, {}
    for ln in sect.splitlines():
        g = re.match(r"^/\* ([\w.]+) \(WP\d+\) \*/$", ln.strip())
        if g:
            group = g.group(1)
            continue
        m = re.match(r"^.*\bMGLAPI (\w+)\(.*\);\s*(?:/\* ([\w.]+) \*/)?", ln)
        if m:
            seen[m.group(1)] = m.group(2) or group
    want = {n: w for n, w in M1.items() if not n.startswith("wgl")}
    want.update({n: w for n, (w, _p) in EXT.items()})
    assert seen == want, sorted(set(seen.items()) ^ set(want.items()))


# ---- glide2x.def --------------------------------------------------------------------------------

def _mgl_glide_protos():
    """{name: param text} of the MGL_GR(...) prototypes in src/mgl_glide.h."""
    text = re.sub(r"/\*.*?\*/", " ", (SRC / "mgl_glide.h").read_text(), flags=re.S)
    return {m.group(1): m.group(2) for m in
            re.finditer(r"MGL_GR\([^)]*\)\s*(g[ru]\w+)\s*\(([^()]*)\)\s*;", text)}


def test_glide2x_def_is_what_mgl_glide_h_declares_and_stock_glide2x_exports():
    d = _glide_def()
    protos = _mgl_glide_protos()
    assert len(d) == 56 and set(d) == set(protos), sorted(set(d) ^ set(protos))
    stock = _g2shot()
    assert len(stock) >= 160
    assert set(d) <= set(stock), sorted(set(d) - set(stock))
    for n, pop in d.items():
        assert stock[n] == pop, (n, pop, stock[n])
    # names 3dfx's builds call and our fork alone could add are not in stock - and not here
    assert "grTexMaxAddress" in d and "grSstWinOpen" in d
    assert {"guFogGenerateExp", "guFogGenerateExp2", "guFogGenerateLinear"} <= set(d)
    assert not any(n.startswith("_") for n in d)


# ---- the value test: mgl_glide.h and mgl_transport.h against the fork ----------------------------

LAYOUT = {
    "GrTmuVertex": ["sow", "tow", "oow"],
    "GrVertex": ["x", "y", "z", "r", "g", "b", "ooz", "a", "oow", "tmuvtx", "tmuvtx[0].sow",
                 "tmuvtx[0].tow", "tmuvtx[0].oow", "tmuvtx[1]", "tmuvtx[1].sow", "tmuvtx[1].tow",
                 "tmuvtx[1].oow"],
    "GrTexInfo": ["smallLod", "largeLod", "aspectRatio", "format", "data"],
    "GrLfbInfo_t": ["size", "lfbPtr", "strideInBytes", "writeMode", "origin"],
    "GrTMUConfig_t": ["tmuRev", "tmuRam"],
    "GrVoodooConfig_t": ["fbRam", "fbiRev", "nTexelfx", "sliDetect", "tmuConfig", "tmuConfig[1]",
                         "tmuConfig[1].tmuRev", "tmuConfig[1].tmuRam"],
    "GrSst96Config_t": ["fbRam", "nTexelfx", "tmuConfig", "tmuConfig.tmuRev", "tmuConfig.tmuRam"],
    "GrAT3DConfig_t": ["rev"],
    "GrHwConfiguration": ["num_sst", "SSTs", "SSTs[0].type", "SSTs[0].sstBoard",
                          "SSTs[0].sstBoard.VoodooConfig.fbRam",
                          "SSTs[0].sstBoard.VoodooConfig.nTexelfx",
                          "SSTs[0].sstBoard.VoodooConfig.sliDetect",
                          "SSTs[0].sstBoard.VoodooConfig.tmuConfig[1].tmuRam",
                          "SSTs[0].sstBoard.Voodoo2Config.fbRam",
                          "SSTs[0].sstBoard.Voodoo2Config.fbiRev",
                          "SSTs[0].sstBoard.Voodoo2Config.tmuConfig[1].tmuRam",
                          "SSTs[0].sstBoard.SST96Config.tmuConfig.tmuRam",
                          "SSTs[0].sstBoard.AT3DConfig.rev", "SSTs[1]", "SSTs[1].type",
                          "SSTs[3].sstBoard.Voodoo2Config.tmuConfig[1].tmuRam"],
    "GrSstPerfStats_t": ["pixelsIn", "chromaFail", "zFuncFail", "aFuncFail", "pixelsOut"],
    "GrState": [],          # opaque: grGlideGetState's block, its size only
}

# ours -> the fork's expression for the same fact
MAPPED = [
    ("MGL_GR_TMUS", "GLIDE_NUM_TMU"),
    ("MGL_GR_MAX_SST", "MAX_NUM_SST"),
    ("MGL_GR_STATE_BYTES", "sizeof(GrState)"),
    ("MGL_FBZ_RECTCLIP", "SST_ENRECTCLIP"),
    ("MGL_FBZ_WBUFFER", "SST_WBUFFER"),
    ("MGL_FBZ_DEPTH_EN", "SST_ENDEPTHBUFFER"),
    ("MGL_FBZ_ZFUNC_SHIFT", "SST_ZFUNC_SHIFT"),
    ("MGL_FBZ_ZFUNC_MASK", "SST_ZFUNC"),
    ("MGL_FBZ_DITHER", "SST_ENDITHER"),
    ("MGL_FBZ_RGB_WMASK", "SST_RGBWRMASK"),
    ("MGL_FBZ_AUX_WMASK", "SST_ZAWRMASK"),
    ("MGL_FBZ_DITHER2X2", "SST_DITHER2x2"),
    ("MGL_FBZ_DRAWBUF_SHIFT", "SST_DRAWBUFFER_SHIFT"),
    ("MGL_FBZ_DRAWBUF_MASK", "SST_DRAWBUFFER"),
    ("MGL_FBZ_DRAWBUF_FRONT", "SST_DRAWBUFFER_FRONT"),
    ("MGL_FBZ_DRAWBUF_BACK", "SST_DRAWBUFFER_BACK"),
    ("MGL_FBZ_ZBIAS", "SST_ENZBIAS"),
    ("MGL_FBZ_YORIGIN", "SST_YORIGIN"),
    ("MGL_FBZ_ALPHA_PLANES", "SST_ENALPHABUFFER"),
    ("MGL_FBZ_DITHER_SUB", "SST_ENDITHERSUBTRACT"),
    ("MGL_FBZ_ZCMP_ZACOLOR", "SST_ZCOMPARE_TO_ZACOLOR"),
    ("MGL_FBZ_DEPTH_FLOAT", "SST_DEPTH_FLOAT_SEL"),
    ("MGL_FCP_RGBAZ_CLAMP", "SST_RGBAZ_CLAMP"),
    ("MGL_PKT3_TYPE", "SSTCP_PKT3"),
    ("MGL_PKT3_CMD_SHIFT", "SSTCP_PKT3_CMD_SHIFT"),
    ("MGL_PKT3_BDDBDD", "SSTCP_PKT3_BDDBDD"),
    ("MGL_PKT3_BDDDDD", "SSTCP_PKT3_BDDDDD"),
    ("MGL_PKT3_DDDDDD", "SSTCP_PKT3_DDDDDD"),
    ("MGL_PKT3_NVERT_SHIFT", "SSTCP_PKT3_NUMVERTEX_SHIFT"),
    ("MGL_PKT3_NVERT_MAX", "SSTCP_PKT3_NUMVERTEX >> SSTCP_PKT3_NUMVERTEX_SHIFT"),
    ("MGL_PKT3_PMASK_SHIFT", "SSTCP_PKT3_PMASK_SHIFT"),
    ("MGL_PKT3_SMODE_SHIFT", "SSTCP_PKT3_SMODE_SHIFT"),
    ("MGL_PKT3_FAN", "(SST_SETUP_FAN >> 16) << SSTCP_PKT3_SMODE_SHIFT"),
    ("MGL_PKT3_CULL", "(SST_SETUP_EN_CULLING >> 16) << SSTCP_PKT3_SMODE_SHIFT"),
    ("MGL_PKT3_CULL_NEG", "(SST_SETUP_CULL_NEGATIVE >> 16) << SSTCP_PKT3_SMODE_SHIFT"),
    ("MGL_PKT3_NOPINGPONG", "(SST_SETUP_DIS_PINGPONG >> 16) << SSTCP_PKT3_SMODE_SHIFT"),
    ("MGL_PKT3_PACKEDCOLOR", "SSTCP_PKT3_PACKEDCOLOR"),
    ("MGL_PKT3_P_RGB", "SST_SETUP_RGB << SSTCP_PKT3_PMASK_SHIFT"),
    ("MGL_PKT3_P_A", "SST_SETUP_A << SSTCP_PKT3_PMASK_SHIFT"),
    ("MGL_PKT3_P_Z", "SST_SETUP_Z << SSTCP_PKT3_PMASK_SHIFT"),
    ("MGL_PKT3_P_WFBI", "SST_SETUP_Wfbi << SSTCP_PKT3_PMASK_SHIFT"),
    ("MGL_PKT3_P_W0", "SST_SETUP_W0 << SSTCP_PKT3_PMASK_SHIFT"),
    ("MGL_PKT3_P_ST0", "SST_SETUP_ST0 << SSTCP_PKT3_PMASK_SHIFT"),
    ("MGL_PKT3_P_W1", "SST_SETUP_W1 << SSTCP_PKT3_PMASK_SHIFT"),
    ("MGL_PKT3_P_ST1", "SST_SETUP_ST1 << SSTCP_PKT3_PMASK_SHIFT"),
]
# macros of ours with no counterpart in the fork's headers, and why
OURS_ONLY = {
    "MGL_TRANSPORT_H": "the include guard",
    "FXV2X_ABI": "the transport ABI is new (plan 9.1); the fork side comes with WP8",
    "FXV2X_FLAG_V2TC": "the same",
    "MGL_TRANSPORT_EXPORT": "the same (a string)",
}


def _defines(path, prefix):
    names = []
    for m in re.finditer(r"^#\s*define\s+(%s\w*)(\(?)" % prefix, Path(path).read_text(), re.M):
        if not m.group(2):
            names.append(m.group(1))
    return names


def _struct_members(path):
    """{typedef name: set(member names)} of the typedef'd structs in a header."""
    text = re.sub(r"/\*.*?\*/", " ", Path(path).read_text(), flags=re.S)
    out = {}
    for m in re.finditer(r"typedef\s+struct\s*\w*\s*\{", text):
        depth, i = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        body = text[m.end():i - 1]
        name = re.match(r"\s*(\w+)\s*;", text[i:]).group(1)
        out[name] = set(re.findall(r"(\w+)\s*(?:\[[^\]]*\])?\s*[;,]", body))
    return out


def test_the_layout_list_names_every_member_of_mgl_glide_h():
    members = _struct_members(SRC / "mgl_glide.h")
    assert set(members) == set(LAYOUT), sorted(set(members) ^ set(LAYOUT))
    for st, names in members.items():
        if st == "GrState":
            assert names == {"pad"}
            continue
        parts = {p for d in LAYOUT[st] for p in re.split(r"[\[\].]+", d) if p and not p.isdigit()}
        assert names <= parts, (st, sorted(names - parts))


def test_mgl_glide_h_and_mgl_transport_h_equal_the_forks_headers(tmp_path):
    _need_mingw("the value test of src/mgl_glide.h")
    fork = _fork()
    gr = _defines(SRC / "mgl_glide.h", "GR_") + ["FXTRUE", "FXFALSE"]
    assert len(gr) >= 200, len(gr)
    exprs_ours, exprs_fork, labels = [], [], []
    for n in gr:
        exprs_ours.append(n), exprs_fork.append(n), labels.append(n)
    for st, fields in LAYOUT.items():
        exprs_ours.append("sizeof(%s)" % st), exprs_fork.append("sizeof(%s)" % st)
        labels.append("sizeof(%s)" % st)
        for f in fields:
            for e in ("__builtin_offsetof(%s, %s)" % (st, f), "sizeof(((%s *)0)->%s)" % (st, f)):
                exprs_ours.append(e), exprs_fork.append(e), labels.append(e)
    for ours, theirs in MAPPED:
        exprs_ours.append(ours), exprs_fork.append(theirs), labels.append(ours)
    head_ours = '#include "mgl_glide.h"\n#include "mgl_transport.h"\n'
    head_fork = "#include <glide.h>\n#include <cvgdefs.h>\n"
    a = _values(tmp_path, "ours", head_ours, exprs_ours, ["-I", SRC])
    b = _values(tmp_path, "fork", head_fork, exprs_fork, _fork_flags(fork))
    diff = ["%s: ours %#x, the fork's %#x" % (l, x, y)
            for l, x, y in zip(labels, a, b) if x != y]
    assert not diff, "src/mgl_glide.h differs from %s:\n%s" % (fork.name, "\n".join(diff))
    v = dict(zip(labels, a))
    # plan 6.2: x, y, z, r, g, b, ooz, a, oow at floats 0-8, then tmuvtx[2] of sow, tow, oow
    for i, f in enumerate(("x", "y", "z", "r", "g", "b", "ooz", "a", "oow")):
        assert v["__builtin_offsetof(GrVertex, %s)" % f] == 4 * i
    assert v["__builtin_offsetof(GrVertex, ooz)"] == 24 and v["__builtin_offsetof(GrVertex, a)"] == 28
    assert v["__builtin_offsetof(GrVertex, tmuvtx[1].oow)"] == 56
    assert v["sizeof(GrVertex)"] == 60 and v["MGL_GR_TMUS"] == 2
    assert v["MGL_GR_STATE_BYTES"] == 312 and v["sizeof(GrHwConfiguration)"] == 148
    # every macro of the shared headers is compared, or listed with its reason
    mapped = {o for o, _t in MAPPED}
    for path, prefixes in ((SRC / "mgl_glide.h", ("MGL_FBZ_", "MGL_FCP_", "MGL_GR_")),
                           (SRC / "mgl_transport.h", ("MGL_PKT3_", "FXV2X_", "MGL_TRANSPORT"))):
        for p in prefixes:
            for n in _defines(path, p):
                if n in ("MGL_GR_TMUS", "MGL_GR_MAX_SST", "MGL_GR_STATE_BYTES") or n in mapped:
                    continue
                assert n in OURS_ONLY, "%s: %s is compared with nothing in the fork" % (path.name, n)


# sample cullStripHdr values: the ones the fork's Glide gives (culling off, negative, positive;
# a two-TMU layout; and the PE harness's untextured one), and vertex counts at the edges
HDR_SAMPLES = (0x1200bc03, 0x1180bc03, 0x1080bc03, 0x0202b803, 0x1182bc03, 0x12003c03)


def test_the_packet_3_header_helpers_equal_the_forks_fields(tmp_path):
    """mgl_transport.h's three header forms (plan 9.1), evaluated, against the same forms
    written with the fork's cvgdefs.h fields: start = (hdr | k << NUMVERTEX | BDDDDD | fan)
    ^ (odd ? CULL_NEGATIVE), continue = hdr | fan | k << NUMVERTEX | DDDDDD, independent
    triangles = hdr | DIS_PINGPONG | k << NUMVERTEX | BDDBDD."""
    _need_mingw("the fork side of the packet 3 header forms")
    fork = _fork()
    smode = "((%s >> 16) << SSTCP_PKT3_SMODE_SHIFT)"
    fan_f, neg_f, npp_f = (smode % "SST_SETUP_FAN", smode % "SST_SETUP_CULL_NEGATIVE",
                           smode % "SST_SETUP_DIS_PINGPONG")
    nv = "((%du) << SSTCP_PKT3_NUMVERTEX_SHIFT)"
    ours, theirs, labels = [], [], []
    for h in HDR_SAMPLES:
        for k in (1, 3, 5, 15):
            for fan in (0, 1):
                for odd in (0, 1):
                    ours.append("mgl_pkt3_hdr_start(%#xu, %d, %d, %d)" % (h, k, fan, odd))
                    theirs.append("((%#xu | %s | SSTCP_PKT3_BDDDDD | %s) ^ %s)"
                                  % (h, nv % k, fan_f if fan else "0u", neg_f if odd else "0u"))
                ours.append("mgl_pkt3_hdr_cont(%#xu, %d, %d)" % (h, k, fan))
                theirs.append("(%#xu | %s | %s | SSTCP_PKT3_DDDDDD)"
                              % (h, fan_f if fan else "0u", nv % k))
        for k in (3, 6, 15):
            ours.append("mgl_pkt3_hdr_tris(%#xu, %d)" % (h, k))
            theirs.append("(%#xu | %s | %s | SSTCP_PKT3_BDDBDD)" % (h, npp_f, nv % k))
    labels = ours
    a = _host_values(tmp_path, "hdr_ours", '#include "mgl_transport.h"\n', ours, ["-I", SRC])
    b = _values(tmp_path, "hdr_fork", "#include <glide.h>\n#include <cvgdefs.h>\n", theirs,
                _fork_flags(fork))
    diff = ["%s: ours %#010x, the fork's fields give %#010x" % (l, x, y)
            for l, x, y in zip(labels, a, b) if x != y]
    assert not diff, "\n".join(diff)
    # an odd start FLIPS the cull sign Glide's header carries (0x1180bc03 has it set): the
    # odd and even starts differ in that one bit, and the odd one has it clear
    i = ours.index("mgl_pkt3_hdr_start(0x1180bc03u, 3, 0, 1)")
    neg = b[i] ^ b[i - 1]
    assert neg and not neg & (neg - 1) and 0x1180bc03 & neg, hex(neg)
    assert a[i] ^ a[i - 1] == neg and not a[i] & neg


def test_the_glide_stack_pops_equal_the_forks_and_glide2x_def(tmp_path):
    _need_mingw("the Glide stack pops")
    fork = _fork()
    names = sorted(_mgl_glide_protos())
    ours = _decorations(tmp_path, "gr_ours", '#include "mgl_glide.h"\n', names, ["-I", SRC])
    theirs = _decorations(tmp_path, "gr_fork", "#include <glide.h>\n", names, _fork_flags(fork))
    assert ours == theirs, sorted(set(ours.items()) ^ set(theirs.items()))
    assert ours == _glide_def()
    assert len(ours) == 56


def test_the_libglide2x_import_library_names_stock_glide2xs_exports(tmp_path):
    _need_mingw("the glide2x import library")
    lib = tmp_path / "libglide2x.a"
    _run([MT["dlltool"], "-m", "i386", "-d", GLIDE_DEF, "-l", lib], cwd=tmp_path)
    names = sorted(_mgl_glide_protos())
    src = tmp_path / "use.c"
    src.write_text('#include "mgl_glide.h"\nvoid mgl_refs(void **out)\n{\n' +
                   "".join("    out[%d] = (void *)%s;\n" % (i, n) for i, n in enumerate(names)) +
                   "}\n"
                   "int __stdcall e(void *h, unsigned r, void *x) { (void)h; (void)r; (void)x;"
                   " return 1; }\n")
    dll = tmp_path / "use.dll"
    _run([MT["gcc"], "-std=gnu11", "-O0", "-I", SRC, "-shared", "-nostdlib", "-e", "_e@12",
          src, lib, "-o", dll])
    imps, by_ord = _imports(_objdump_p(dll))
    assert not by_ord
    assert set(imps) == {"GLIDE2X.DLL"}, imps
    stock = {"_%s@%d" % (n, p) for n, p in _g2shot().items()}
    assert set(imps["GLIDE2X.DLL"]) == {"_%s@%d" % (n, p) for n, p in _glide_def().items()}
    assert set(imps["GLIDE2X.DLL"]) <= stock


GL_ONLY_OURS = {"GL_TEXTURE0_SGIS": 0x835E, "GL_TEXTURE1_SGIS": 0x835F}   # Q2's qgl.h values


def test_mgl_h_gl_constants_types_and_pops_equal_mingws_gl_headers(tmp_path):
    _need_mingw("src/mgl.h's GL values against mingw's GL headers")
    text = (SRC / "mgl.h").read_text()
    names = sorted(set(re.findall(r"^#define (GL_\w+)\s", text, re.M)))
    assert len(names) >= 150, len(names)
    types = re.findall(r"^typedef [\w ]+?\s(GL\w+);", text, re.M)
    assert {"GLenum", "GLfloat", "GLdouble", "GLclampd", "GLubyte", "GLsizei"} <= set(types)
    exprs_o, exprs_m, labels = [], [], []
    for n in names:
        exprs_o.append(n), labels.append(n)
        exprs_m.append("0xA5A5A5A5u" if n in GL_ONLY_OURS else n)
    for t in types:
        if t == "GLvoid":
            continue
        for e in ("sizeof(%s)" % t, "((%s)-1 < (%s)0)" % (t, t)):
            exprs_o.append(e), exprs_m.append(e), labels.append(e)
    head_m = "#include <windows.h>\n#include <GL/gl.h>\n#include <GL/glext.h>\n"
    absent = _values(tmp_path, "gl_absent", head_m + "".join(
        "#ifdef %s\n#error %s is in mingw's headers now: compare it\n#endif\n" % (n, n)
        for n in GL_ONLY_OURS), ["0"], [])
    assert absent == [0]
    a = _values(tmp_path, "gl_ours", '#include "mgl.h"\n', exprs_o, ["-I", SRC])
    b = _values(tmp_path, "gl_mingw", head_m, exprs_m, [])
    v = dict(zip(labels, a))
    diff = ["%s: ours %#x, mingw's %#x" % (l, x, y) for l, x, y in zip(labels, a, b)
            if x != y and l not in GL_ONLY_OURS]
    assert not diff, "\n".join(diff)
    for n, val in GL_ONLY_OURS.items():
        assert v[n] == val, "%s is %#x, not Quake II's %#x" % (n, v[n], val)
    # the stack pops: mgl.h's declarations as the compiler decorates them, against mingw's
    # gl.h for the GL 1.1 names and exports.txt for all 64
    rows = {n: p for _o, n, p, _w in _exports_rows()}
    gl_names = sorted(n for n in list(M1) + list(EXT) if not n.startswith("wgl")
                      and n != "DllInitialize") + ["wglSwapIntervalEXT", "DllInitialize"]
    ours = _decorations(tmp_path, "glpop_ours", '#include "mgl.h"\n', gl_names, ["-I", SRC])
    assert ours == {n: rows[n] for n in gl_names}, sorted(
        set(ours.items()) ^ {(n, rows[n]) for n in gl_names})
    gl11 = [n for n in M1 if n.startswith("gl")]
    theirs = _decorations(tmp_path, "glpop_mingw", head_m, gl11, [])
    assert theirs == {n: rows[n] for n in gl11}


# ---- the SKELETON build ---------------------------------------------------------------------------

BUILDNUM = 4321          # a number no real build has: the tests never bump .buildnum


def _make(tree, out, *args):
    return _run([MAKE, "-C", tree, *args, "dll", "OUT=%s" % out, "BUILDNUM=%d" % BUILDNUM])


@pytest.fixture(scope="module")
def skeleton(tmp_path_factory):
    _need_mingw("the SKELETON build")
    d = tmp_path_factory.mktemp("mglx_skeleton")
    before = (MGL / ".buildnum").read_text()
    a, b = d / "a", d / "b"
    log_a = _make(MGL, a, "SKELETON=1")
    stamp = (a / "version.stamp").read_text().split()
    assert stamp[:2] == ["mglx", "0.1.%d" % BUILDNUM], stamp
    ghash, gdate = stamp[2], stamp[3]
    # the second build gets the first one's source stamp: HEAD may move between the two
    _make(MGL, b, "SKELETON=1", "GIT_HASH=" + ghash.rstrip("+"),
          "GIT_DIRTY=" + ("+" if ghash.endswith("+") else ""), "BUILD_DATE=" + gdate)
    assert (b / "version.stamp").read_text().split() == stamp
    after = (MGL / ".buildnum").read_text()
    full = a / "mglx.dll.full"
    syms = {}
    for ln in _run([MT["nm"], full]).stdout.splitlines():
        p = ln.split()
        if len(p) == 3:
            syms.setdefault(p[2], (int(p[0], 16), p[1]))
    return {"dir": d, "a": a, "b": b, "dll": a / "mglx.dll", "full": full, "hash": ghash,
            "date": gdate, "buildnum_before": before, "buildnum_after": after,
            "log": log_a.stdout + log_a.stderr, "p": _objdump_p(a / "mglx.dll"), "syms": syms}


def test_skeleton_build_leaves_the_tree_and_buildnum_alone(skeleton):
    assert skeleton["buildnum_before"] == skeleton["buildnum_after"]
    assert "gen_exports.py: mode skeleton, 367 loud stub(s), 6 extension stub(s)" in skeleton["log"]
    assert "audit.py: ok - 368 exports" in skeleton["log"]
    assert not (MGL / "__pycache__").exists()


def test_skeleton_links_no_c_runtime(skeleton):
    p = skeleton["p"]
    m = re.search(r"^AddressOfEntryPoint\s+([0-9a-fA-F]+)", p, re.M)
    base = int(re.search(r"^ImageBase\s+([0-9a-fA-F]+)", p, re.M).group(1), 16)
    assert base == 0x6C800000
    entry = base + int(m.group(1), 16)
    assert skeleton["syms"]["_DllMain@12"][0] == entry, "the entry point is not DllMain"
    for crt in ("_DllMainCRTStartup@12", "__DllMainCRTStartup@12", "___main", "_atexit",
                "__pei386_runtime_relocator", "___chkstk_ms", "__alloca", "___mingw_CRTStartup"):
        assert crt not in skeleton["syms"], crt
    imps, _ = _imports(p)
    assert not any(n.startswith(("MSVCRT", "MSVCR", "UCRT", "API-MS", "LIBGCC")) for n in imps)
    assert ".tls" not in _run([MT["objdump"], "-h", skeleton["dll"]]).stdout


def test_skeleton_exports_368_names_at_3dfxs_ordinals_as_opengl32(skeleton):
    name, base, rows, fwd = AUD.parse_exports(skeleton["p"])
    assert (name, base, fwd) == ("OPENGL32.dll", 1, [])
    want = sorted((o, n) for o, n, _p, _w in _exports_rows() if o is not None)
    assert sorted(rows) == want and len(rows) == 368
    # each export is the function exports.txt decorates
    rvas = AUD.parse_export_rvas(skeleton["p"])
    pops = {n: p for _o, n, p, _w in _exports_rows()}
    for o, n in rows:
        assert skeleton["syms"]["_%s@%d" % (n, pops[n])][0] == 0x6C800000 + rvas[o], n


def test_skeleton_imports_only_the_plans_list(skeleton):
    imps, by_ord = _imports(skeleton["p"])
    assert not by_ord
    assert set(imps) <= {"KERNEL32.DLL", "USER32.DLL", "GLIDE2X.DLL"}, imps
    for dll, names in imps.items():
        if dll == "GLIDE2X.DLL":
            assert set(names) <= {"_%s@%d" % (n, p) for n, p in _glide_def().items()}
        else:
            assert set(names) <= ALLOWED[dll], (dll, sorted(set(names) - ALLOWED[dll]))
    # the log needs these; without them the skeleton could not have written one
    assert {"CreateFileA", "WriteFile", "DisableThreadLibraryCalls"} <= set(imps["KERNEL32.DLL"])


def test_audit_py_agrees_with_this_test(skeleton):
    assert AUD.ALLOWED == ALLOWED
    for dll, names in AUD.ALLOWED.items():
        assert names <= AUD.WIN95_API[dll], sorted(names - AUD.WIN95_API[dll])
    errors, info = AUD.audit(skeleton["dll"], skeleton["full"], "mglx 0.1.%d" % BUILDNUM,
                             MT["objdump"])
    assert errors == [], errors
    assert info["exports"] == 368 and info["export_name"] == "OPENGL32.dll"
    assert info["product_version"] == "mglx 0.1.%d" % BUILDNUM
    assert not info["g2shot"].startswith("ABSENT")
    assert {"dll.c", "log.c", "mem.c", "stubs.c"} <= set(info["files"])
    # the wrong version is refused
    errors, _ = AUD.audit(skeleton["dll"], skeleton["full"], "mglx 0.1.%d" % (BUILDNUM + 1),
                          MT["objdump"])
    assert len(errors) == 2 and all("version" in e.lower() for e in errors), errors


def test_audit_py_refuses_a_wrong_export_name_and_glide_names_stock_lacks(skeleton, tmp_path):
    data = skeleton["dll"].read_bytes()
    assert data.count(b"OPENGL32.dll\x00") == 1
    bad = tmp_path / "bad.dll"
    bad.write_bytes(data.replace(b"OPENGL32.dll\x00", b"OPENGL33.dll\x00"))
    errors, _ = AUD.audit(bad, skeleton["full"], None, MT["objdump"])
    assert any("OPENGL33.dll" in e for e in errors), errors
    short = tmp_path / "g2.txt"
    short.write_text("\n".join(l for l in G2SHOT.read_text().splitlines()
                               if not l.startswith("_grTexMaxAddress@")) + "\n")
    errors, _ = AUD.audit(skeleton["dll"], skeleton["full"], None, MT["objdump"], g2shot=short)
    assert any("grTexMaxAddress" in e and "stock" in e for e in errors), errors
    errors, info = AUD.audit(skeleton["dll"], skeleton["full"], None, MT["objdump"],
                             g2shot=tmp_path / "none.txt")
    assert errors == [] and info["g2shot"].startswith("ABSENT"), (errors, info["g2shot"])


def _version_resource(data):
    """(the fixed file version (MS, LS), {key: value}) of a PE's RT_VERSION."""
    i = data.find(struct.pack("<I", 0xFEEF04BD))
    assert i > 0, "no VS_FIXEDFILEINFO"
    ms, ls = struct.unpack_from("<II", data, i + 8)
    strings = [m.decode("utf-16-le") for m in re.findall(rb"(?:[\x20-\x7e]\x00){2,}", data)]
    kv = {}
    for k in ("FileDescription", "FileVersion", "InternalName", "LegalCopyright",
              "OriginalFilename", "ProductName", "ProductVersion"):
        assert k in strings, k
        kv[k] = strings[strings.index(k) + 1]
    return (ms, ls), kv


def test_skeleton_rt_version_carries_mglx_0_1_n(skeleton):
    data = skeleton["dll"].read_bytes()
    (ms, ls), kv = _version_resource(data)
    assert (ms, ls) == ((0 << 16) | 1, BUILDNUM << 16)
    assert kv == {"FileDescription": "mglx - open MiniGL for the Voodoo 2 (Glide 2)",
                  "FileVersion": "0.1.%d.0" % BUILDNUM, "InternalName": "mglx",
                  "LegalCopyright": "MIT License - see LICENSE in the retro-agent repository",
                  "OriginalFilename": "mglx.dll", "ProductName": "mglx",
                  "ProductVersion": "mglx 0.1.%d" % BUILDNUM}
    # the log's first line starts with the same string, in .rdata
    assert data.count(b"mglx 0.1.%d\x00" % BUILDNUM) == 1
    assert b"mglx 0.1.%d\x00" % (BUILDNUM + 1) not in data


def test_two_skeleton_builds_are_byte_identical(skeleton):
    a, b = skeleton["a"], skeleton["b"]
    assert _md5(a / "mglx.dll") == _md5(b / "mglx.dll")
    assert _md5(a / "mglx.dll.full") == _md5(b / "mglx.dll.full")
    # and the build is not trivially constant: the source stamp is in it
    assert skeleton["hash"].rstrip("+").encode() in (a / "mglx.dll").read_bytes()


def test_the_x87_and_cpu_audits_find_what_a_p54c_lacks():
    head = "6c801000 <_f@4>:\n"
    bad = [("0f 4c c1", "cmovl  %ecx,%eax"), ("df f1", "fcomip %st(1),%st"),
           ("0f 6f c1", "movq   %mm1,%mm0"), ("66 0f 1f 44 00 00", "nopw   0x0(%eax,%eax,1)"),
           ("0f 0b", "ud2"), ("0f 57 c0", "xorps  %xmm0,%xmm0"), ("db e9", "fucomi %st(1),%st")]
    good = [("8b 45 08", "mov    0x8(%ebp),%eax"), ("d9 c9", "fxch   %st(1)"),
            ("da e9", "fucompp"), ("d8 d9", "fcomp  %st(1)"), ("df e0", "fnstsw %ax"),
            ("9e", "sahf"), ("f3 a5", "rep movsl %ds:(%esi),%es:(%edi)"), ("90", "nop"),
            ("0f 31", "rdtsc"), ("0f c8", "bswap  %eax"), ("dd 1c 24", "fstpl  (%esp)")]

    def disasm(insns):
        return head + "".join("%8x:\t%s \t%s\n" % (0x6c801000 + i, b, t)
                              for i, (b, t) in enumerate(insns))

    found = AUD.cpu_findings(AUD.parse_disasm(disasm(bad)))
    assert len(found) == len(bad), found
    assert AUD.cpu_findings(AUD.parse_disasm(disasm(good))) == []
    # the x87 control word: a load inside a loop in a hot file
    loop = ("6c802000 <_hot@0>:\n"
            "6c802000:\td9 7d fe             \tfnstcw -0x2(%ebp)\n"
            "6c802003:\td9 6d fc             \tfldcw  -0x4(%ebp)\n"
            "6c802006:\td9 6d fc             \tfldcw  -0x4(%ebp)\n"
            "6c802009:\t75 f8                \tjne    6c802003 <_hot@0+0x3>\n"
            "6c80200b:\td9 6d fe             \tfldcw  -0x2(%ebp)\n"
            "6c80200e:\tc3                   \tret\n")
    once = loop.replace("75 f8                \tjne    6c802003", "75 00                \tjne    6c80200b")
    funcs = AUD.parse_disasm(loop)
    assert any("inside the loop" in f for f in AUD.x87_findings(funcs, {"_hot@0": "vtx.c"}))
    assert AUD.x87_findings(funcs, {"_hot@0": "tex.c"}) == []          # not a hot file
    assert AUD.x87_findings(AUD.parse_disasm(once), {"_hot@0": "vtx.c"}) != []   # 3 loads
    pair = once.replace("6c802006:\td9 6d fc             \tfldcw  -0x4(%ebp)\n", "")
    assert AUD.x87_findings(AUD.parse_disasm(pair), {"_hot@0": "xform.c"}) == []


def test_every_allowed_win32_name_runs_on_windows_98_here():
    """audit.py's WIN95_API: each name is imported by a binary that runs on Windows 98 in this
    fleet (3dfx's MiniGL builds on .243, the retro agent and its Win9x tools)."""
    _need_mingw("the Windows 95 API witnesses")
    witnesses = [r / "agent" / n for r in (ROOT, MAIN_CR.parent)
                 for n in ("retro_agent.exe", "tools/retro_chat.exe", "tools/dxcore.exe",
                           "tools/cdfind9.exe")]
    witnesses += [d / n for n in THREEDFX
                  for d in (CR / "voodoo2" / "out" / "minigl", MAIN_CR / "voodoo2" / "out" / "minigl")]
    seen = {"KERNEL32.DLL": set(), "USER32.DLL": set()}
    used = []
    for w in witnesses:
        if not w.is_file():
            continue
        used.append(w.name)
        imps, _ = _imports(_objdump_p(w))
        for dll in seen:
            seen[dll] |= set(imps.get(dll, []))
    missing = {dll: sorted(AUD.WIN95_API[dll] - seen[dll]) for dll in seen}
    missing = {k: v for k, v in missing.items() if v}
    if missing and not any(n in used for n in THREEDFX):
        pytest.skip("3dfx's MiniGL builds absent; with %s, these were NOT witnessed: %s"
                    % (", ".join(used) or "no witness", missing))
    assert not missing, "WIN95_API names no Windows 98 binary here imports: %s" % missing


# ---- the PE harness: DllMain, DllInitialize, the stubs and the log on the host --------------------

SCENARIOS = ("all", "reloc", "strict", "off", "cap", "append", "restart", "badswitch", "openfail",
             "procexit")


def _pe_harness(dll, d, what):
    """The PE harness built around one DLL in directory d (made here): mglx_dll.h holds the
    DLL's bytes, the export call table and glide2x.def's functions (MGL_GLIDE_DEF)."""
    if CC is None or LD is None:
        pytest.skip("host gcc / ld absent - %s were NOT run" % what)
    d.mkdir()
    rows = sorted((o, n, p) for o, n, p, _w in _exports_rows() if o is not None)
    img = Path(dll).read_bytes()
    h = ["static const unsigned char dll_img[] = {"]
    h += [",".join("0x%02x" % x for x in img[i:i + 16]) + "," for i in range(0, len(img), 16)]
    h += ["};", "static const unsigned int dll_len = %d;" % len(img),
          "static const struct { const char *name; unsigned int pop; } calls[] = {"]
    h += ['    { "%s", %d },' % (n, p) for _o, n, p in rows]
    h += ["};", "static const unsigned int ncalls = %d;" % len(rows)]
    h += ["#define MGL_GLIDE_DEF(X) \\"]
    h += ["    X(%s, %d) \\" % (n, p) for n, p in sorted(_glide_def().items())]
    h += ["    /* end */"]
    (d / "mglx_dll.h").write_text("\n".join(h) + "\n")
    obj, exe = d / "pe.o", d / "minigl_pe_x86"
    r = _run([CC, *X86_CFLAGS, "-I", d, "-I", SRC, "-c", HARNESS, "-o", obj], check=False)
    if r.returncode and ("-m32" in r.stderr or "bits/" in r.stderr or "elf_i386" in r.stderr):
        pytest.skip("no 32-bit host build - %s were NOT run: %s" % (what, r.stderr[-400:]))
    assert r.returncode == 0, r.stderr
    r = _run([LD, "-m", "elf_i386", "-static", "-nostdlib", "-e", "_start", "-o", exe, obj],
             check=False)
    if r.returncode and "elf_i386" in r.stderr:
        pytest.skip("ld cannot link elf_i386 - %s were NOT run: %s" % (what, r.stderr[-400:]))
    assert r.returncode == 0, r.stderr
    return exe, rows


def _pe_run(exe, scenarios):
    out = {}
    for sc in scenarios:
        p = subprocess.run([str(exe), sc], capture_output=True, timeout=120)
        out[sc] = _parse_report(p.stdout.decode("latin-1"), p.returncode)
        assert "HARNESS-FAIL" not in out[sc]["raw"], out[sc]["raw"][-2000:]
    return out


@pytest.fixture(scope="module")
def pe_runs(skeleton):
    exe, rows = _pe_harness(skeleton["dll"], skeleton["dir"] / "pe",
                            "DllMain, DllInitialize and the stubs")
    return {"runs": _pe_run(exe, SCENARIOS), "rows": rows}


def _parse_report(text, rc):
    rep = {"raw": text, "rc": rc, "calls": [], "fake": {}, "create": [], "log": None}
    log, in_log = [], False
    for ln in text.split("\n"):
        if ln == "LOG-BEGIN":
            in_log, log = True, []
            continue
        if ln == "LOG-END":
            in_log, rep["log"] = False, log
            continue
        if in_log:
            log.append(ln)
            continue
        m = re.match(r"^CALL (.+) popped=(\d+) eax=0x([0-9a-f]{8})$", ln)
        if m:
            rep["calls"].append((m.group(1), int(m.group(2)), int(m.group(3), 16)))
        m = re.match(r"^LOADED base=0x([0-9a-f]+) preferred=0x([0-9a-f]+) relocated=(\d) "
                     r"imports=(\d+)$", ln)
        if m:
            rep["base"], rep["preferred"] = int(m.group(1), 16), int(m.group(2), 16)
            rep["relocated"], rep["imports"] = int(m.group(3)), int(m.group(4))
        m = re.match(r"^ATTACH-CALLS (\d+) DisableThreadLibraryCalls-arg-is-hinst=(\d)$", ln)
        if m:
            rep["attach_calls"], rep["dtlc_hinst"] = int(m.group(1)), int(m.group(2))
        m = re.match(r"^FAKE (\w+) (\d+)$", ln)
        if m:
            rep["fake"][m.group(1)] = int(m.group(2))
        m = re.match(r"^CREATE (\d+) (.*)$", ln)
        if m:
            rep["create"].append((int(m.group(1)), m.group(2)))
        for key in ("WRITES-BAD", "HANDLES-OPEN", "FILE-LEN"):
            if ln.startswith(key + " "):
                rep[key] = int(ln.split()[1])
        m = re.match(r"^END (\w+) (\d+)$", ln)
        if m:
            rep["end"] = (m.group(1), int(m.group(2)))
        # a normal build's scenes (WP8): the batches and draws in order, then the FIFO stream
        m = re.match(r"^BATCH (\d+) (\d+) (\d+)$", ln)
        if m:
            rep.setdefault("events", []).append(("batch",) + tuple(int(x) for x in m.groups()))
        m = re.match(r"^BATCH-END (\d+)$", ln)
        if m:
            rep.setdefault("events", []).append(("end", int(m.group(1))))
        m = re.match(r"^DRAW (tri|poly \d+|line|point)((?: [0-9a-f]{8})+)$", ln)
        if m:
            words = [int(w, 16) for w in m.group(2).split()]
            rep.setdefault("events", []).append(
                ("draw", m.group(1).split()[0], [words[i:i + 15] for i in range(0, len(words), 15)]))
        m = re.match(r"^XPORT ([0-9a-f]{8}) ([0-9a-f]{8}) (\d+)$", ln)
        if m:
            rep["xport"] = (int(m.group(1), 16), int(m.group(2), 16), int(m.group(3)))
        if ln.startswith(("XSTATS ", "FPU ")):
            rep.setdefault("xstats", {}).update(
                {k: int(v) for k, v in (t.split("=") for t in ln.split()[1:])})
        m = re.match(r"^GLBADPOP (\d+)$", ln)
        if m:
            rep["glbadpop"] = int(m.group(1))
        m = re.match(r"^GLIDE (\w+) (\d+)$", ln)
        if m:
            rep.setdefault("glide", {})[m.group(1)] = int(m.group(2))
        m = re.match(r"^(GMH|GPA) (.*)$", ln)
        if m:
            rep.setdefault(m.group(1).lower(), []).append(m.group(2))
        m = re.match(r"^STREAM (\d+)$", ln)
        if m:
            rep["stream_n"], rep["stream"] = int(m.group(1)), []
        if ln.startswith("W "):
            rep["stream"] += [int(w, 16) for w in ln.split()[1:]]
    # the log came through WriteFile one CRLF-ended line at a time
    if rep["log"] is not None:
        joined = "\n".join(rep["log"])
        rep["log_bytes"] = len(joined) + (1 if joined else 0)
        assert all(l.endswith("\r") for l in rep["log"]), rep["log"][:3]
        rep["log"] = [l[:-1] for l in rep["log"]]
    return rep


def _first_line(skeleton):
    return "mglx 0.1.%d %s %s personality=332 exe=quake2.exe" % (BUILDNUM, skeleton["hash"],
                                                                  skeleton["date"])


def test_dllmain_and_dllinitialize_work_and_every_stub_pops_its_bytes(skeleton, pe_runs):
    rep = pe_runs["runs"]["all"]
    imps, _ = _imports(skeleton["p"])
    assert rep["imports"] == sum(len(v) for v in imps.values())
    calls = rep["calls"]
    assert calls[0] == ("DllMain(attach)", 12, 1)
    assert rep["attach_calls"] == 1 and rep["dtlc_hinst"] == 1   # DisableThreadLibraryCalls only
    assert calls[1] == ("DllInitialize", 12, 1)
    assert calls[-1] == ("DllMain(detach)", 12, 1)
    pops = {n: p for _o, n, p in pe_runs["rows"]}
    stubs = calls[2:-1]
    assert len(stubs) == 367 + 3
    wrong = [(n, got, pops[n]) for n, got, _eax in stubs if got != pops[n]]
    assert not wrong, wrong
    assert {n for n, _p, _e in stubs} == set(pops) - {"DllInitialize"}
    assert rep["end"] == ("return", 0) and rep["rc"] == 0


def test_the_skeleton_log_says_what_ran(skeleton, pe_runs):
    rep = pe_runs["runs"]["all"]
    log = rep["log"]
    assert log[0] == _first_line(skeleton)
    assert log[1] == r"dll C:\GAMES\QUAKE2\mglx.dll, log C:\GAMES\QUAKE2\mglx.log, log_max 262144"
    assert log.count("!!! SKELETON build: every GL and wgl export is a loud stub") == 1
    assert log.count("DllInitialize(%08X, 1, 00000000) called: nothing to do" % rep["base"]) == 1
    summary = [i for i, l in enumerate(log) if l.startswith("summary detach:")]
    assert len(summary) == 1 and log[summary[0]] == "summary detach: stubs=370"
    first, last = log[:summary[0]], log[summary[0] + 1:]
    names = sorted(set(n for _o, n, _p in pe_runs["rows"]) - {"DllInitialize"})
    for n in names:
        assert first.count("!!! STUB %s" % n) == 1, n          # the first call only
        want = {"glBegin": 2, "glVertex3f": 3}.get(n, 1)
        assert last.count("!!! STUB %s: %d call(s)" % (n, want)) == 1, n
    assert rep["fake"]["CreateFileA"] == 1 and rep["create"] == [(4, r"C:\GAMES\QUAKE2\mglx.log")]
    assert rep["fake"]["CloseHandle"] == 1 and rep["HANDLES-OPEN"] == 0
    assert rep["WRITES-BAD"] == 0 and rep["FILE-LEN"] == rep["log_bytes"]
    for f in ("ExitProcess", "LoadLibraryA", "GetProcAddress", "HeapAlloc", "USER32"):
        assert rep["fake"][f] == 0, f


def test_the_skeleton_runs_relocated(skeleton, pe_runs):
    rep = pe_runs["runs"]["reloc"]
    assert rep["relocated"] == 1 and rep["base"] != rep["preferred"] == 0x6C800000
    pops = {n: p for _o, n, p in pe_runs["rows"]}
    assert [c for c in rep["calls"][2:-1] if c[1] != pops[c[0]]] == []
    assert len(rep["calls"]) == 2 + 367 + 1
    assert rep["log"][0] == _first_line(skeleton)
    assert "DllInitialize(%08X, 1, 00000000) called: nothing to do" % rep["base"] in rep["log"]
    assert rep["end"] == ("return", 0)


def test_mglx_strict_ends_the_process_at_the_first_stub(pe_runs):
    rep = pe_runs["runs"]["strict"]
    assert rep["end"] == ("ExitProcess", 3) and rep["rc"] == 3
    assert rep["fake"]["ExitProcess"] == 1
    assert [c[0] for c in rep["calls"]] == ["DllMain(attach)", "DllInitialize"]   # no return
    log = rep["log"]
    assert log.index("!!! STUB glBegin") < log.index(
        "!!! MGLX_STRICT=1: ending the process with exit code 3")
    assert "summary MGLX_STRICT: stubs=1" in log and log[-1] == "!!! STUB glBegin: 1 call(s)"


def test_mglx_log_off_writes_nothing_and_the_stubs_still_work(pe_runs):
    rep = pe_runs["runs"]["off"]
    assert rep["fake"]["CreateFileA"] == 0 and rep["fake"]["WriteFile"] == 0
    assert rep["log"] == [] and rep["FILE-LEN"] == 0
    assert ("glBegin", 4) == rep["calls"][2][:2] and rep["end"] == ("return", 0)


def test_the_log_cap_keeps_the_file_under_it_and_says_so(pe_runs):
    rep = pe_runs["runs"]["cap"]
    assert rep["log"][1].endswith("log_max 4096")
    assert rep["FILE-LEN"] <= 4096 and rep["WRITES-BAD"] == 0
    assert rep["log"][-1].startswith("!!! log full at ") and "(MGLX_LOG_MAX 4096)" in rep["log"][-1]
    pops = {n: p for _o, n, p in pe_runs["rows"]}
    assert [c for c in rep["calls"][2:-1] if c[1] != pops[c[0]]] == []


def test_a_load_appends_and_a_full_log_starts_again(skeleton, pe_runs):
    rep = pe_runs["runs"]["append"]
    assert rep["create"] == [(4, r"C:\GAMES\QUAKE2\mglx.log")]          # OPEN_ALWAYS
    assert rep["FILE-LEN"] == 1000 + rep["log_bytes"]
    assert not any("started again" in l for l in rep["log"])
    rep = pe_runs["runs"]["restart"]
    assert rep["log"][0] == _first_line(skeleton)
    assert "the log was full (261000 bytes): started again" in rep["log"]
    assert [c[0] for c in rep["create"]] == [4, 2]                      # then CREATE_ALWAYS
    assert rep["FILE-LEN"] == rep["log_bytes"] and rep["HANDLES-OPEN"] == 0


def test_a_bad_switch_is_reported_and_the_default_kept(pe_runs):
    rep = pe_runs["runs"]["badswitch"]
    assert rep["log"][1].endswith("log_max 262144")
    assert "!!! UNSUPPORTED MGLX_LOG_MAX 0x0000" in rep["log"]
    assert "summary detach: stubs=1 unsupported=1" in rep["log"]


def test_a_log_that_cannot_open_is_tried_once_and_nothing_breaks(pe_runs):
    rep = pe_runs["runs"]["openfail"]
    assert rep["fake"]["CreateFileA"] == 1 and rep["fake"]["WriteFile"] == 0
    assert rep["calls"][2][:2] == ("glBegin", 4) and rep["end"] == ("return", 0)


def test_process_exit_logs_the_summary_and_closes_the_log(pe_runs):
    rep = pe_runs["runs"]["procexit"]
    assert rep["calls"][-1] == ("DllMain(process exit)", 12, 1)
    assert "summary process exit: stubs=1" in rep["log"] and rep["HANDLES-OPEN"] == 0
    assert rep["end"] == ("return", 0)


# ---- the normal build in the PE harness: step C and step B (WP8, plan section 9.1) -------------
#
# The harness plays glide2x.dll: one Voodoo 2, a 640x480 window, and Glide's side of the
# transport over a 128-dword memory FIFO (minigl_pe_x86.c). A context draws nine batches
# (independent triangles, strips, fans, quads, a polygon, a quad strip, a strip and a fan long
# enough for continuation packets, and three triangles of which the last has a vertex outside
# the view) through the DLL's own exports, as built for the P54C: its x87 code runs.

GLIDE_SCENARIOS = ("stepc", "stepc24", "stepcv", "stepcasm", "stepcnov2tc", "stepcroom",
                   "stepcserial", "stepb", "stepbnoexp", "stepbnull", "stepbabi")
GL_PRIMS = {4: "GL_TRIANGLES", 5: "GL_TRIANGLE_STRIP", 6: "GL_TRIANGLE_FAN", 7: "GL_QUADS",
            8: "GL_QUAD_STRIP", 9: "GL_POLYGON"}
STEP_C_LINE = ("pkt: step C - transport ABI 1, flags 0x%x (vertex continuation %s), emitter %s, "
               "validator %s")
# the emitter a build with emit_x87.S names, unless MGLX_EMIT=c (src/emit_pkt.c)
EMIT_X87 = "x87 for the 7- and 9-word layouts, c for the rest"


@pytest.fixture(scope="module")
def normal(tmp_path_factory):
    _need_mingw("the normal build")
    d = tmp_path_factory.mktemp("mglx_normal")
    before = (MGL / ".buildnum").read_text()
    r = _make(MGL, d / "out")
    return {"dir": d, "dll": d / "out" / "mglx.dll", "out": d / "out", "log": r.stdout + r.stderr,
            "buildnum": (before, (MGL / ".buildnum").read_text())}


@pytest.fixture(scope="module")
def pe_glide(normal):
    exe, _rows = _pe_harness(normal["dll"], normal["dir"] / "pe",
                             "the normal build's step C and step B scenes")
    return _pe_run(exe, GLIDE_SCENARIOS)


def _host_values(tmp, name, head, exprs, flags=()):
    """Compile head + a program printing each expression (unsigned) with the host gcc and run
    it: for values a constant initializer cannot hold (the static inline header helpers)."""
    if CC is None:
        pytest.skip("host gcc absent - %s was NOT checked" % name)
    c, exe = tmp / (name + ".c"), tmp / name
    c.write_text(head + "\n#include <stdio.h>\nint main(void)\n{\n" +
                 "".join('    printf("%%u\\n", (unsigned)(%s));\n' % e for e in exprs) +
                 "    return 0;\n}\n")
    _run([CC, "-std=gnu11", "-O0", "-Wall", "-Werror", *flags, c, "-o", exe])
    out = _run([str(exe)]).stdout.split()
    assert len(out) == len(exprs), (name, len(out), len(exprs))
    return [int(x) for x in out]


def _f32(u):
    return struct.unpack("<f", struct.pack("<I", u))[0]


def _bits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def _pk_c256(u):
    """R, G and A of the packed colour from a float's bits (emit_pkt.c's rule, written again
    here from its comment): <= 0 -> 0, >= 255.0f -> 255, else the integer part of the value
    rounded to 1/256 (2^15 + f in single precision)."""
    if u == 0 or u >= 0x80000000:
        return 0
    if u >= 0x437F0000:
        return 255
    return (_bits(_f32(u) + 32768.0) >> 8) & 0xFF


def _pk_c1(u):
    """B: the value rounded to the nearest integer, ties to even (2^23 + f)."""
    if u == 0 or u >= 0x80000000:
        return 0
    if u >= 0x437F0000:
        return 255
    return _bits(_f32(u) + 8388608.0) & 0xFF


def _pk_vertex(g):
    """The harness's layout (X Y ARGB Z Wb) of one GrVertex (15 dwords: x y z r g b ooz a oow
    and the two TMUs' sow tow oow) as step B handed it to Glide."""
    argb = _pk_c256(g[7]) << 24 | _pk_c256(g[3]) << 16 | _pk_c256(g[4]) << 8 | _pk_c1(g[5])
    return (g[0], g[1], argb, g[6], g[8])


def _batches(rep):
    """[(prim, n, (at, end), [draws])]: the stream slice each batch committed, its draws."""
    out, cur = [], None
    for ev in rep.get("events", []):
        if ev[0] == "batch":
            assert cur is None, ev
            cur = [ev[1], ev[2], ev[3], []]
        elif ev[0] == "draw":
            assert cur is not None, "a draw outside a batch: %r" % (ev[:2],)
            cur[3].append(ev[1:])
        else:
            out.append((cur[0], cur[1], (cur[2], ev[1]), cur[3]))
            cur = None
    assert cur is None
    return out


def _first_seen(draws):
    seen = []
    for _kind, verts in draws:
        for v in verts:
            if tuple(v) not in seen:
                seen.append(tuple(v))
    return seen


def _packet_plan(prim, n):
    """[(form, k, fan, odd)]: the packets step C sends for a batch of n vertices that are all
    sendable, unculled (plan 9.1; emit_pkt.c's top comment): independent triangles in whole
    triangles of at most 15 vertices, a quad as one fan packet, a strip or fan as a start
    of at most 15 vertices and continuations of at most 15 new ones."""
    if prim == 4:
        plan, left = [], n - n % 3
        while left:
            k = min(15, left)
            plan.append(("tris", k, 0, 0))
            left -= k
        return plan
    if prim == 7:
        return [("start", 4, 1, 0)] * (n // 4)
    fan = int(prim in (6, 9))
    plan, left = [("start", min(15, n), fan, 0)], n - min(15, n)
    while left:
        plan.append(("cont", min(15, left), fan, 0))
        left -= min(15, left)
    return plan


def _header_values(tmp, hdr, plans):
    """{(form, k, fan, odd): header} from src/mgl_transport.h's own helpers."""
    keys = sorted({p for plan in plans for p in plan})
    exprs = []
    for form, k, fan, odd in keys:
        if form == "tris":
            exprs.append("mgl_pkt3_hdr_tris(%#xu, %d)" % (hdr, k))
        elif form == "start":
            exprs.append("mgl_pkt3_hdr_start(%#xu, %d, %d, %d)" % (hdr, k, fan, odd))
        else:
            exprs.append("mgl_pkt3_hdr_cont(%#xu, %d, %d)" % (hdr, k, fan))
    vals = _host_values(tmp, "pe_headers", '#include "mgl_transport.h"\n', exprs, ["-I", SRC])
    return dict(zip(keys, vals))


def test_the_normal_build_has_step_c_and_finds_the_transport_by_name(normal):
    log = normal["log"]
    # every module built - step C's asm bodies (emit_x87.S) included: no fallback, nothing
    # "not built"
    assert re.search(r"^gen_exports\.py: mode normal, 310 loud stub\(s\), 0 extension stub\(s\), "
                     r"0 fallback\(s\)$", log, re.M), log[-3000:]
    assert "audit.py: ok - 368 exports" in log
    assert normal["buildnum"][0] == normal["buildnum"][1]
    stubs = (normal["out"] / "stubs.c").read_text()
    assert "emit_pkt.c not built" not in stubs and "emit_x87.S not built" not in stubs
    for n in ("mgl_pkt_x87_7", "mgl_pkt_x87_9"):     # the asm bodies are emit_x87.S's own
        assert 'mgl_stub("%s' % n not in stubs, n
    defined = _run([MT["nm"], "--defined-only", normal["out"] / "obj" / "emit_x87.S.o"]).stdout
    assert re.findall(r" T (_mgl_pkt_x87_\d)$", defined, re.M) == ["_mgl_pkt_x87_7",
                                                                   "_mgl_pkt_x87_9"], defined
    # and emit_pkt.c was compiled to call them (MGL_EMIT_X87=1, the Makefile's stamp)
    assert (normal["out"] / "emitx87.stamp").read_text().strip() == "1"
    imps, by_ord = _imports(_objdump_p(normal["dll"]))
    assert not by_ord
    assert not [n for names in imps.values() for n in names if "V2X" in n.upper()], imps
    assert set(imps["GLIDE2X.DLL"]) <= {"_%s@%d" % (n, p) for n, p in _glide_def().items()}
    assert {"GetModuleHandleA", "GetProcAddress"} <= set(imps["KERNEL32.DLL"])
    assert b"_fxV2XGetTransport@4\0" in normal["dll"].read_bytes()


def test_step_c_in_the_built_dll_sends_what_step_b_draws(pe_glide, tmp_path):
    c, b = pe_glide["stepc"], pe_glide["stepb"]
    for rep in (c, b):
        assert rep["end"] == ("return", 0) and rep["rc"] == 0
        assert [x[0] for x in rep["calls"]] == ["DllMain(attach)", "DllInitialize",
                                                "wglCreateContext", "wglMakeCurrent",
                                                "wglMakeCurrent", "wglDeleteContext",
                                                "DllMain(detach)"]
        assert all(x[2] for x in rep["calls"]), rep["calls"]
    pm, hdr, vb = c["xport"]
    assert vb == 20       # X Y ARGB Z Wb
    bc, bb = _batches(c), _batches(b)
    assert [x[:2] for x in bc] == [x[:2] for x in bb] == [
        (4, 6), (5, 5), (6, 6), (7, 8), (9, 5), (5, 20), (6, 18), (8, 6), (4, 9)]
    plans = [_packet_plan(p, n) for p, n, _s, _d in bc[:-1]] + [[("tris", 6, 0, 0)]]
    hv = _header_values(tmp_path, hdr, plans)
    stream = c["stream"]
    assert len(stream) == c["stream_n"] == bc[-1][2][1]
    at = 0
    for i, ((prim, n, (s0, s1), cdraws), (_p, _n, (z0, z1), bdraws)) in enumerate(zip(bc, bb)):
        what = "batch %d (%s, %d vertices)" % (i, GL_PRIMS[prim], n)
        assert (s0, z0, z1) == (at, 0, 0), what
        verts = [_pk_vertex(g) for g in _first_seen(bdraws)]
        if i == len(bc) - 1:
            # three triangles, the third with a vertex outside the view: step C sends the
            # first two, step B (after forget) clips the third exactly as it does alone
            assert [k for k, _v in bdraws] == ["tri", "tri", "poly"], what
            want = [hv[("tris", 6, 0, 0)]] + [w for v in verts[:6] for w in v]
            assert cdraws == bdraws[2:], what
        else:
            assert len(verts) == n, what          # every vertex once, in GL's order
            # each packet carries the batch's next k vertices (no culling here, so a fan
            # never starts again and resends vertex 0)
            want, pos = [], 0
            for form, k, fan, odd in plans[i]:
                want += [hv[(form, k, fan, odd)]] + [w for v in verts[pos:pos + k] for w in v]
                pos += k
            assert pos == n and cdraws == [], what
        assert stream[s0:s1] == want, "%s: the packets differ from step B's vertices" % what
        at = s1
    # the counts the log keeps: 12 packets of 80 vertices; step B 29 triangles, 6 polygons
    sc = [l for l in c["log"] if l.startswith("summary detach:")]
    sb = [l for l in b["log"] if l.startswith("summary detach:")]
    assert sc and "pkts=12 pkt_verts=80" in sc[0] and "polys_api=1" in sc[0], sc
    assert sb and "tris_api=29 polys_api=6" in sb[0] and "pkts=" not in sb[0], sb


def test_the_asm_bodies_absolute_addresses_are_base_relocations(normal):
    """emit_x87.S's bodies keep absolute addresses of their own code (the vertex routine and the
    return point they jump through): each must be a base relocation of the DLL, or a DLL that
    Windows loads away from 0x6C800000 jumps to where the code used to be"""
    out = normal["out"]
    obj = out / "obj" / "emit_x87.S.o"
    recs, sec = {}, None
    for l in _run([MT["objdump"], "-r", obj]).stdout.splitlines():
        m = re.match(r"^RELOCATION RECORDS FOR \[(.+)\]:$", l)
        if m:
            sec = m.group(1)
        elif sec and re.match(r"^[0-9a-f]{8}\s", l):
            recs.setdefault(sec, []).append((int(l.split()[0], 16), l.split()[1]))
    # code only, and only absolute 32-bit addresses (dir32): anything else changes this check
    assert set(recs) == {".text"} and {t for _, t in recs[".text"]} == {"dir32"}, recs
    offs = [o for o, _ in recs[".text"]]
    assert len(offs) >= 8, offs                         # F_VTX and F_RET's targets, both layouts
    # the object's .text starts with _mgl_pkt_x87_7: where the link put it is where it starts
    assert re.search(r"^0+ T _mgl_pkt_x87_7$", _run([MT["nm"], obj]).stdout, re.M)
    at = int(re.search(r"^([0-9a-f]{8}) T _mgl_pkt_x87_7$",
                       _run([MT["nm"], out / "mglx.dll.full"]).stdout, re.M).group(1), 16)
    p = _objdump_p(normal["dll"])
    base = int(re.search(r"^ImageBase\s+([0-9a-f]+)$", p, re.M).group(1), 16)
    fixups = {int(m.group(1), 16) for m in re.finditer(r"\[([0-9a-f]+)\] HIGHLOW", p)}
    assert fixups, "the DLL has no base relocations"
    missing = ["%#x" % (at - base + o) for o in offs if at - base + o not in fixups]
    assert not missing, "emit_x87.S addresses with no base relocation: %s" % missing


def test_step_c_in_the_built_dll_keeps_the_fifo_contract(pe_glide):
    c = pe_glide["stepc"]
    x = c["xstats"]
    # 12 packets through a 512-byte FIFO: makeRoom wrapped it, and every Glide entry found
    # nothing written past *fifoPtr and *fifoRoom matching it
    assert x["wraps"] >= 2 and x["makerooms"] == x["wraps"], x
    assert x["open_at_call"] == 0 and x["room_drift"] == 0, x
    # V2TC: forget() once after each batch that wrote packets, before step B's draws
    assert x["forgets"] == 9 and x["draw_unforgotten"] == 0, x
    assert x["gets"] == 1 and c["gmh"] == ["glide2x.dll"] and c["gpa"] == ["_fxV2XGetTransport@4"]
    assert x["cw_changed"] == 0 and x["stack_dirty"] == 0 and c["glbadpop"] == 0, x
    assert c["glide"].get("grDrawTriangle", 0) == 0 and c["glide"]["grDrawPolygonVertexList"] == 1
    assert c["log"].count(STEP_C_LINE % (1, "live: forget() after mglx's packets", EMIT_X87,
                                         "off")) == 1
    assert not [l for l in c["log"] if l.startswith("!!!")], [l for l in c["log"] if "!!!" in l]
    assert "vtx: step B (polygon lists), MGLX_CULL sw, far plane clipped, step C attached" in c["log"]


def test_step_c_writes_the_same_words_at_pc24_validated_asm_asked_and_without_v2tc(pe_glide):
    # the harness's layout is X Y ARGB Z Wb: five words, which emit_x87.S's bodies do not
    # handle, so the C body writes every packet here whatever MGLX_EMIT says (the asm bodies
    # against the C body: tests/python/test_minigl_x87_emit.py)
    c = pe_glide["stepc"]
    for sc, flags, cont, emitter, validator in (
            ("stepc24", 1, "live: forget() after mglx's packets", EMIT_X87, "off"),
            ("stepcv", 1, "live: forget() after mglx's packets", EMIT_X87,
             "on (MGLX_VALIDATE=1)"),
            ("stepcasm", 1, "live: forget() after mglx's packets", EMIT_X87, "off"),
            ("stepcnov2tc", 0, "off", EMIT_X87, "off")):
        rep = pe_glide[sc]
        assert rep["end"] == ("return", 0), sc
        assert rep["stream"] == c["stream"], sc
        assert rep["events"] == c["events"], sc
        x = rep["xstats"]
        assert x["open_at_call"] == 0 and x["room_drift"] == 0 and x["draw_unforgotten"] == 0
        assert x["cw_changed"] == 0 and x["stack_dirty"] == 0 and rep["glbadpop"] == 0, sc
        assert x["forgets"] == (9 if flags else 0), (sc, x)
        assert rep["log"].count(STEP_C_LINE % (flags, cont, emitter, validator)) == 1, sc
        assert not [l for l in rep["log"] if l.startswith("!!!")], sc


def _pkt_fields(tmp):
    """The packet 3 header fields, from src/mgl_transport.h (compiled, not copied)."""
    names = ("MGL_PKT3_TYPE", "MGL_PKT3_CMD_SHIFT", "MGL_PKT3_BDDBDD", "MGL_PKT3_BDDDDD",
             "MGL_PKT3_DDDDDD", "MGL_PKT3_NVERT_SHIFT", "MGL_PKT3_FAN")
    vals = _host_values(tmp, "pkt_fields", '#include "mgl_transport.h"\n', names, ["-I", SRC])
    return {n[len("MGL_PKT3_"):]: v for n, v in zip(names, vals)}


def _pkt_tris(words, n_words, f):
    """The triangles a run of packet 3s draws, each as its vertex set (no culling here, so
    the winding does not decide anything): independent triangles three by three, a strip's
    or fan's start, and its continuations carrying the last two vertices (a strip) or vertex
    0 and the last one (a fan) across packets."""
    tris, i, a, b, c0, fan = [], 0, None, None, None, None
    while i < len(words):
        h = words[i]
        assert h & 7 == f["TYPE"], "word %d: %#010x is not a packet 3 header" % (i, h)
        k, cmd = (h >> f["NVERT_SHIFT"]) & 15, h & (7 << f["CMD_SHIFT"])
        vs = [tuple(words[i + 1 + j * n_words:i + 1 + (j + 1) * n_words]) for j in range(k)]
        assert k and len(vs[-1]) == n_words, "word %d: a packet cut short" % i
        i += 1 + k * n_words
        if cmd == f["BDDBDD"]:
            assert k % 3 == 0
            tris += [vs[j:j + 3] for j in range(0, k, 3)]
            fan = None
        elif cmd == f["BDDDDD"]:
            assert k >= 3
            fan = bool(h & f["FAN"])
            if fan:
                c0, b = vs[0], vs[-1]
                tris += [[c0, vs[j], vs[j + 1]] for j in range(1, k - 1)]
            else:
                a, b = vs[-2], vs[-1]
                tris += [vs[j:j + 3] for j in range(k - 2)]
        else:
            assert cmd == f["DDDDDD"] and fan is not None, "a continuation with nothing begun"
            assert bool(h & f["FAN"]) == fan
            for v in vs:
                if fan:
                    tris.append([c0, b, v])
                    b = v
                else:
                    tris.append([a, b, v])
                    a, b = b, v
    return [tuple(sorted(t)) for t in tris]


def _draw_tris(draws):
    """The triangles step B's grDraw* calls drew (a polygon list is a fan), as vertex sets."""
    out = []
    for kind, verts in draws:
        pv = [_pk_vertex(g) for g in verts]
        assert kind in ("tri", "poly"), kind
        out += [tuple(sorted((pv[0], pv[j], pv[j + 1]))) for j in range(1, len(pv) - 1)]
    return out


def test_what_step_c_sends_and_step_b_draws_is_what_step_b_alone_draws(pe_glide, tmp_path):
    """Every scenario with the transport: per batch, the triangles of step C's packets, then
    those step B drew for the rest, are step B's alone, in order. stepcroom (the first
    makeRoom that has to wrap makes no room) and stepcserial (it wraps and moves Glide's
    serial) must each hand step B the rest of that batch, write nothing after the serial
    moved until Glide ran again, and come back to step C at the next batch."""
    f = _pkt_fields(tmp_path)
    want = [_draw_tris(d) for _p, _n, _s, d in _batches(pe_glide["stepb"])]
    mixed = {}
    for sc in ("stepc", "stepc24", "stepcv", "stepcasm", "stepcnov2tc", "stepcroom",
               "stepcserial"):
        rep = pe_glide[sc]
        assert rep["end"] == ("return", 0), sc
        vb = rep["xport"][2]
        bc = _batches(rep)
        assert len(bc) == len(want)
        mixed[sc] = []
        for i, ((_p, _n, (s0, s1), draws), w) in enumerate(zip(bc, want)):
            got_c, got_b = _pkt_tris(rep["stream"][s0:s1], vb // 4, f), _draw_tris(draws)
            assert got_c + got_b == w, "%s, batch %d: %d triangles from packets, %d from step B" \
                % (sc, i, len(got_c), len(got_b))
            assert got_c, "%s, batch %d: step C sent nothing" % (sc, i)
            if got_b:
                mixed[sc].append(i)
        x = rep["xstats"]
        assert x["open_at_call"] == 0 and x["room_drift"] == 0 and x["draw_unforgotten"] == 0
        assert x["after_serial"] == 0, (sc, x)
    # the outcode batch always mixes; room and serial each add the batch they hit (the quads)
    assert mixed["stepc"] == [8] and mixed["stepcroom"] == [3, 8] \
        and mixed["stepcserial"] == [3, 8], mixed
    room, ser = pe_glide["stepcroom"], pe_glide["stepcserial"]
    assert room["xstats"]["refused"] == 1 and room["xstats"]["bumped"] == 0
    assert ser["xstats"]["bumped"] == 1 and ser["xstats"]["refused"] == 0
    lines = [l for l in room["log"] if l.startswith("!!! pkt: makeRoom(")]
    m = re.fullmatch(r"!!! pkt: makeRoom\((\d+)\) left (\d+) bytes - step B for the rest of "
                     r"that batch", lines[0]) if len(lines) == 1 else None
    assert m and int(m.group(2)) < int(m.group(1)) == 4 * (1 + 4 * 5), lines
    assert ser["log"].count("!!! pkt: Glide's state serial moved in makeRoom - step B for the "
                            "rest of that batch") == 1
    for rep in (room, ser):
        assert rep["xstats"]["forgets"] == 9
        assert len(rep["stream"]) < len(pe_glide["stepc"]["stream"])
        assert len([l for l in rep["log"] if l.startswith("!!!")]) == 1


def test_step_b_draws_alone_when_the_transport_is_off_absent_null_or_another_abi(pe_glide):
    b = pe_glide["stepb"]
    assert b["stream"] == [] and b["xstats"]["gets"] == 0 and b.get("gmh", []) == []
    assert b["glide"]["grDrawTriangle"] == 29 and b["glide"]["grDrawPolygonVertexList"] == 6
    assert "pkt: step B - MGLX_TRANSPORT=0" in b["log"]
    for sc, line, gets in (
            ("stepbnoexp", "pkt: step B - glide2x.dll has no _fxV2XGetTransport@4 (3dfx's "
                           "Glide, or a fork without the transport)", 0),
            ("stepbnull", "pkt: step B - _fxV2XGetTransport@4(1) returned NULL (no open window, "
                          "SSTV2_CMDFIFO_NOHOLES or SSTV2_CMDFIFO_DIRECT set, or "
                          "FX_V2_CMD_TRANSPORT=0)", 1),
            ("stepbabi", "!!! pkt: step B - the transport is ABI 2, 44 bytes; mglx wants ABI 1, "
                         "44 bytes", 1)):
        rep = pe_glide[sc]
        assert rep["end"] == ("return", 0), sc
        assert line in rep["log"], (sc, [l for l in rep["log"] if "pkt" in l])
        assert rep["stream"] == [] and rep["xstats"]["gets"] == gets, sc
        assert rep["events"] == b["events"], sc       # every draw step B's, bit for bit
        assert rep["xstats"]["forgets"] == 0 and rep["glbadpop"] == 0, sc


# ---- the contract: modules written apart link ----------------------------------------------------

def _package_headers(src):
    return sorted(p for p in Path(src).glob("mgl_*.h")
                  if p.name not in ("mgl_glide.h", "mgl_transport.h"))


def _internal(src):
    """{owner: [(ret, name, params)]} from src/mgl.h and the package headers, and
    {owner: set(package headers that declare its functions)}."""
    _gl, internal = GEN.read_header(Path(src) / "mgl.h")
    headers = {}
    for h in _package_headers(src):
        _g, more = GEN.read_header(h, required=False)
        for owner, funcs in more.items():
            internal.setdefault(owner, []).extend(funcs)
            headers.setdefault(owner, set()).add(h.name)
    return internal, headers


def _module(owner, src, rows, extra=""):
    """An empty implementation of one owner's side of the contract."""
    gl, _i = GEN.read_header(Path(src) / "mgl.h")
    internal, headers = _internal(src)
    glue = owner in ("wgl.c", "window.c")
    out = ["/* generated by tests/python/test_minigl_build.py: %s, empty */" % owner]
    if glue:
        out.append("#define MGL_WIN32_GLUE")
    out.append('#include "mgl.h"')
    out += ['#include "%s"' % h for h in sorted(headers.get(owner, ()))]

    def define(ret, name, params, api):
        voids = "".join(" (void)%s;" % p for p in GEN.param_names(params))
        tail = "" if ret.strip() == "void" else " return 0;"
        out.append("%s %s %s(%s) {%s%s }" % (ret, api, name, params, voids, tail))

    for _o, name, _p, w in rows:
        if w != owner:
            continue
        if name.startswith("wgl") and name in WGL_SIGS:
            ret, params = WGL_SIGS[name]
            if name == "wglGetProcAddress":
                out.append("PROC WINAPI wglGetProcAddress(LPCSTR name) "
                           "{ return (PROC)mgl_ext_lookup(name); }")
            else:
                define(ret, name, params, "WINAPI")
        else:
            ret, params = gl[name]
            define(ret, name, params, "MGLAPI")
    for ret, name, params in internal.get(owner, []):
        define(ret, name, params, "")
    return "\n".join(out).replace("  ", " ") + "\n" + extra


def _contract_tree(tmp, owners, package_headers=None):
    """A copy of the tree with WP0's sources, the shared headers and empty modules."""
    root = tmp / "voodoo-cleanroom"
    tree = root / "minigl"
    (tree / "src").mkdir(parents=True)
    for f in ("Makefile", "VERSION", ".buildnum", "exports.txt", "gen_exports.py", "glide2x.def",
              "audit.py", "mglx.rc"):
        shutil.copy2(MGL / f, tree / f)
    for f in WP0 + ("mgl.h", "mgl_glide.h", "mgl_transport.h"):
        shutil.copy2(SRC / f, tree / "src" / f)
    for h in _package_headers(SRC):
        shutil.copy2(h, tree / "src" / h.name)
    for name, text in (package_headers or {}).items():
        (tree / "src" / name).write_text(text)
    g2 = root / "voodoo2" / "tools" / "g2shot"
    g2.mkdir(parents=True)
    shutil.copy2(G2SHOT, g2 / "exports.txt")
    rows = _exports_rows(tree / "exports.txt")
    for owner in owners:
        (tree / "src" / owner).write_text(_module(owner, tree / "src", rows))
    return tree


def _make_tree(tree, out, *args, check=True):
    cmd = [MAKE, "-C", tree, *args, "dll", "OUT=%s" % out, "BUILDNUM=7", "GIT_HASH=contract",
           "GIT_DIRTY=", "BUILD_DATE=2026-12-21"]
    return _run(cmd, check=check)


def _aux_functions(tmp, src, glue=False):
    """[(header, line, name, is_static)] of every function a TU including mgl.h (and the
    package headers) declares, as gcc -aux-info lists them."""
    c, aux = tmp / ("aux%d.c" % glue), tmp / ("aux%d.txt" % glue)
    c.write_text(("#define MGL_WIN32_GLUE\n" if glue else "") + '#include "mgl.h"\n' +
                 "".join('#include "%s"\n' % h.name for h in _package_headers(src)))
    _run([MT["gcc"], "-std=gnu11", "-c", "-I", src, "-aux-info", aux, c, "-o", tmp / "aux.o"])
    out = []
    for ln in aux.read_text().splitlines():
        m = re.match(r"^/\* (.+?):(\d+):\w+ \*/ (.*?)\b(\w+) \(", ln)
        if m and Path(m.group(1)).parent.resolve() == Path(src).resolve():
            out.append((Path(m.group(1)).name, int(m.group(2)), m.group(4),
                        m.group(3).lstrip().startswith("static")))
    return out


def test_every_function_mgl_h_declares_has_an_owner(tmp_path):
    _need_mingw("the compiler's list of src/mgl.h's declarations")
    internal, _h = _internal(SRC)
    owner_of = {n: o for o, fs in internal.items() for _r, n, _p in fs}
    rows = {n: w for _o, n, _p, w in _exports_rows()}
    decls = _aux_functions(tmp_path, SRC)
    names = {n for h, _l, n, st in decls if h != "mgl_glide.h" and h != "mgl_transport.h"}
    orphans = []
    for h, line, n, static in decls:
        if h in ("mgl_glide.h", "mgl_transport.h") or static:
            continue
        if n in rows or n in owner_of or n in ("memcpy", "memset", "memmove", "memcmp"):
            continue
        orphans.append("%s:%d %s" % (h, line, n))
    assert not orphans, "declared in no @owner block and exported by no row: %s" % orphans
    # and the parse found nothing the compiler does not see
    assert set(owner_of) <= names, sorted(set(owner_of) - names)
    # each declaration sits inside its own owner's block
    text = (SRC / "mgl.h").read_text()
    marks = [(text.count("\n", 0, m.start()) + 1, m.group(1))
             for m in GEN.OWNER_RE.finditer(text)]
    end = text.count("\n", 0, GEN.END_RE.search(text).start()) + 1
    for h, line, n, _s in decls:
        if h != "mgl.h" or n not in owner_of:
            continue
        blk = [o for (l0, o), (l1, _x) in zip(marks, marks[1:] + [(end, None)]) if l0 <= line < l1]
        assert blk == [owner_of[n]], (n, line, blk, owner_of[n])
    # the glue's wgl prototypes are the types the generated modules use
    glue = {n for h, _l, n, _s in _aux_functions(tmp_path, SRC, glue=True) if h == "mgl.h"}
    assert {"wglChoosePixelFormat", "wglSetPixelFormat", "wglDescribePixelFormat",
            "wglSwapBuffers"} <= glue


def test_one_empty_module_per_owner_links_into_the_full_dll(tmp_path):
    _need_mingw("the contract link")
    owners = [o for o in REQUIRED if o not in WP0]
    tree = _contract_tree(tmp_path, owners)
    # a module that references every function and variable mgl.h declares, so that a
    # declaration nobody defines fails the link
    internal, _h = _internal(tree / "src")
    funcs = [n for fs in internal.values() for _r, n, _p in fs]
    text = (tree / "src" / "mgl.h").read_text()
    text = re.sub(r"#ifndef _WIN32\n.*?#endif\n", "", text, flags=re.S)
    variables = re.findall(r"^extern\s[^;(]*?\b(mgl_\w+)\s*(?:\[\])?\s*;", text, re.M)
    assert {"mgl_live", "mgl_cur", "mgl_hinst", "mgl_sw", "mgl_stats", "mgl_proc",
            "mgl_version", "mgl_build_mode"} <= set(variables), variables
    # the package headers too (src/mgl_tex.h, WP6): their @owner functions are in funcs
    (tree / "src" / "zz_refs.c").write_text(
        '#include "mgl.h"\n' +
        "".join('#include "%s"\n' % h.name for h in _package_headers(tree / "src")) +
        "void *mgl_contract_refs[] = {\n" +
        "".join("    (void *)%s,\n" % n for n in funcs) +
        "".join("    (void *)&%s,\n" % n for n in variables) + "};\n")
    out = tmp_path / "out"
    r = _make_tree(tree, out)
    log = r.stdout + r.stderr
    # emit_pkt.c's four functions in src/mgl.h, and emit_x87.S's two asm bodies in
    # src/mgl_pkt.h (WP8: called only from emit_pkt.c, and only when emit_x87.S is built)
    internal, _h = _internal(tree / "src")
    quiet = sorted(n for _r, n, _p in internal.get("emit_pkt.c", []))
    loud = sorted(n for _r, n, _p in internal.get("emit_x87.S", []))
    assert quiet == ["mgl_emit_pkt", "mgl_pkt_attach", "mgl_pkt_detach", "mgl_pkt_sync"], quiet
    assert loud == ["mgl_pkt_x87_7", "mgl_pkt_x87_9"], loud
    assert ("gen_exports.py: mode normal, 310 loud stub(s), 0 extension stub(s), 6 fallback(s), "
            "not built: emit_pkt.c emit_x87.S") in log, log[-3000:]
    assert "audit.py: ok - 368 exports" in log
    stubs = (out / "stubs.c").read_text()
    assert 'const char mgl_build_mode[] = "build: emit_pkt.c not built - step C off";' in stubs
    for n in quiet:                                    # emit_pkt.c's fallbacks are quiet
        assert 'mgl_stub("%s' % n not in stubs, n
    for n in loud:     # a call to an asm body that was not built is a fault: loud
        assert 'mgl_stub("%s (emit_x87.S not built)")' % n in stubs, n
    assert len(re.findall(r'mgl_stub\("mgl_', stubs)) == len(loud)
    # every milestone-1 name is its owner's, not a stub
    pops = {n: p for _o, n, p, _w in _exports_rows()}
    for name, owner in list(M1.items()) + [(n, w) for n, (w, _p) in EXT.items()]:
        if owner == "dll.c":
            continue
        sym = "_%s@%d" % (name, pops[name])
        defined = _run([MT["nm"], "--defined-only", out / "obj" / (owner + ".o")]).stdout
        assert re.search(r" T %s$" % re.escape(sym), defined, re.M), (owner, sym)
        assert 'mgl_stub("%s")' % name not in stubs, name
    imps, _ = _imports(_objdump_p(out / "mglx.dll"))
    assert set(imps) <= {"KERNEL32.DLL", "USER32.DLL", "GLIDE2X.DLL"}


def test_a_partial_tree_links_with_fallbacks_and_its_package_header(tmp_path):
    _need_mingw("a PARTIAL build")
    pkg = ('#ifndef MGL_TEX_H\n#define MGL_TEX_H\n#include "mgl.h"\n'
           "/* @owner texconv.c (WP6) */\nint mgl_texconv_selftest(int x);\n"
           "/* @owner texmem.c (WP6) */\nint mgl_texmem_selftest(int x);\n"
           "/* @end */\n#endif\n")
    tree = _contract_tree(tmp_path, ["ident.c", "texconv.c"], {"mgl_tex.h": pkg})
    assert "mgl_texconv_selftest" in (tree / "src" / "texconv.c").read_text()
    out = tmp_path / "out"
    log = _make_tree(tree, out, "PARTIAL=1")
    stubs = (out / "stubs.c").read_text()
    assert '#include "mgl_tex.h"' in stubs
    assert 'mgl_stub("mgl_texmem_selftest (texmem.c not built)")' in stubs
    assert "mgl_texconv_selftest" not in stubs
    assert 'mgl_stub("glGetString")' not in stubs and 'mgl_stub("glBegin")' in stubs
    m = re.search(r'const char mgl_build_mode\[\] = "([^"]*)";', stubs)
    assert m.group(1).startswith("!!! PARTIAL build: not built: wgl.c, window.c, state.c")
    assert "ident.c" not in m.group(1) and "texconv.c" not in m.group(1)
    assert "audit.py: ok" in log.stdout
    # the same tree in normal mode is refused, naming what is missing
    r = _make_tree(tree, tmp_path / "out2", check=False)
    assert r.returncode != 0 and "not built: wgl.c, window.c" in r.stderr, r.stderr[-2000:]


def test_a_module_that_defines_a_stubbed_name_does_not_link(tmp_path):
    _need_mingw("the duplicate-definition rule")
    tree = _contract_tree(tmp_path, ["ident.c"])
    with open(tree / "src" / "ident.c", "a") as f:
        f.write("void MGLAPI glAccum(GLenum op, GLfloat value) { (void)op; (void)value; }\n")
    r = _make_tree(tree, tmp_path / "out", "PARTIAL=1", check=False)
    assert r.returncode != 0
    assert re.search(r"multiple definition of `_?glAccum@8'", r.stderr), r.stderr[-2000:]
    assert not (tmp_path / "out" / "mglx.dll").exists()


# ---- gen_exports.py ---------------------------------------------------------------------------------

def test_gen_exports_skeleton_output(tmp_path):
    r = GEN.generate("skeleton", ["dll.c", "log.c", "mem.c"], tmp_path)
    internal, _h = _internal(SRC)
    want_fallbacks = sum(len(fs) for o, fs in internal.items() if o not in WP0 and o in OWNERS)
    assert (r["stubs"], r["ext_stubs"], r["fallbacks"]) == (367, 6, want_fallbacks)
    assert r["build_mode"] == "!!! SKELETON build: every GL and wgl export is a loud stub"
    deftext = (tmp_path / "mglx.def").read_text().splitlines()
    assert deftext[1:3] == ['LIBRARY "OPENGL32.dll"', "EXPORTS"]
    want = ["    %s = %s@%d @%d" % (n, n, p, o)
            for o, n, p, _w in sorted(r for r in _exports_rows() if r[0] is not None)]
    assert deftext[3:] == want
    stubs = (tmp_path / "stubs.c").read_text()
    for n in EXT:
        assert '{ "%s", (MglFn)%s },' % (n, n) in stubs
    assert r["aliases"] == list(ALIAS.items())
    for n, f in ALIAS.items():
        assert '{ "%s", (MglFn)%s },' % (n, f) in stubs
    assert stubs.count("mgl_stub(\"gl") + stubs.count("mgl_stub(\"wgl") + \
        stubs.count("mgl_stub(\"Glmf") == 367 + 6
    assert 'mgl_stub("DllInitialize")' not in stubs           # dll.c's, always built
    # a second run with nothing changed rewrites nothing
    m1 = (tmp_path / "stubs.c").stat().st_mtime_ns
    GEN.generate("skeleton", ["dll.c", "log.c", "mem.c"], tmp_path)
    assert (tmp_path / "stubs.c").stat().st_mtime_ns == m1


def test_the_generated_table_answers_the_advertised_palette_extension(tmp_path):
    """mgl_ext_lookup as gen_exports.py writes it, compiled on the host with one distinct
    function per "-" row: each of the six names gives its own function, the extension name
    3DFX_set_global_palette gives gl3DfxSetPaletteEXT's (NULL there is Hexen II's Sys_Error;
    the table before the alias gave NULL), and a name mglx does not advertise gives NULL"""
    if CC is None:
        pytest.skip("no host gcc - the generated table was NOT run")
    GEN.generate("skeleton", ["dll.c", "log.c", "mem.c"], tmp_path)
    stubs = (tmp_path / "stubs.c").read_text()
    m = re.search(r"^MglFn mgl_ext_lookup\(const char \*name\)\n\{\n.*?^\}\n", stubs, re.M | re.S)
    assert m, "no mgl_ext_lookup in the generated stubs.c"
    names = list(EXT) + list(ALIAS) + list(NOT_EXT)
    c = ["#include <stdio.h>", "#include <string.h>", "typedef void (*MglFn)(void);",
         "static int mgl_strcmp(const char *a, const char *b) { return strcmp(a, b); }",
         "static volatile int hit;"]
    c += ["void %s(void) { hit = %d; }" % (n, i) for i, n in enumerate(EXT)]
    c += [m.group(0), "int main(void)", "{",
          "    static const char *const n[] = { %s };" % ", ".join('"%s"' % x for x in names),
          "    unsigned i;",
          "    for (i = 0; i < sizeof n / sizeof n[0]; i++)",
          '        printf("%p\\n", (void *)mgl_ext_lookup(n[i]));',
          '    printf("%p\\n", (void *)mgl_ext_lookup(0));',
          "    return 0;", "}"]
    (tmp_path / "lookup.c").write_text("\n".join(c) + "\n")
    _run([CC, "-std=gnu11", "-O0", "-Wall", "-Werror", tmp_path / "lookup.c", "-o",
          tmp_path / "lookup"])
    out = _run([tmp_path / "lookup"]).stdout.split()
    got = dict(zip(names, out))
    null = out[-1]
    assert len(out) == len(names) + 1 and null in ("(nil)", "0", "0x0"), out
    ext = [got[n] for n in EXT]
    assert null not in ext and len(set(ext)) == len(ext), got        # six functions
    for n, f in ALIAS.items():
        assert got[n] != null, "%s answers NULL (Hexen II stops with a Sys_Error)" % n
        assert got[n] == got[f], "%s is not %s" % (n, f)
    for n in NOT_EXT:
        assert got[n] == null, "%r is not advertised, yet answered" % n


def _gen_error(tmp_path, exports_text=None, header_text=None, extra_headers=None, mode="skeleton",
               built=("dll.c", "log.c", "mem.c")):
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    (src / "mgl.h").write_text(header_text or (SRC / "mgl.h").read_text())
    for name, text in (extra_headers or {}).items():
        (src / name).write_text(text)
    ex = tmp_path / "exports.txt"
    ex.write_text(exports_text or EXPORTS.read_text())
    with pytest.raises(GEN.GenError) as e:
        GEN.generate(mode, list(built), tmp_path / "out", ex, src / "mgl.h")
    return str(e.value)


def test_gen_exports_refuses_a_broken_table_or_contract(tmp_path):
    good = EXPORTS.read_text()
    assert "twice: glBegin" in _gen_error(tmp_path, good + "- glBegin@4 vtx.c\n")
    swapped = good.replace("12 glBegin@4 vtx.c", "XX").replace("13 glBindTexture@8 tex.c",
                                                               "12 glBindTexture@8 tex.c")
    swapped = swapped.replace("XX", "13 glBegin@4 vtx.c")
    assert "ordinal" in _gen_error(tmp_path, swapped).lower()
    assert _gen_error(tmp_path, good.replace("12 glBegin@4 vtx.c", "12 glBegin@4 gdi.c"))
    assert _gen_error(tmp_path, good + "- glFooEXT@4 tex.c\n")             # a seventh extension
    # the "#alias" lines: a "-" row's function, a new name, exactly ALIAS_COUNT of them
    line = "#alias 3DFX_set_global_palette gl3DfxSetPaletteEXT\n"
    assert line in good
    assert "not a \"-\" row" in _gen_error(tmp_path, good.replace(
        line, "#alias 3DFX_set_global_palette glBegin\n"))
    assert "not a \"-\" row" in _gen_error(tmp_path, good.replace(
        line, "#alias 3DFX_set_global_palette glFooEXT\n"))
    assert "also a row's name" in _gen_error(tmp_path, good.replace(
        line, "#alias glColorTableEXT gl3DfxSetPaletteEXT\n"))
    assert "given twice" in _gen_error(tmp_path, good + line)
    assert "2 alias line(s), not 1" in _gen_error(tmp_path, good +
                                                  "#alias gl3DfxNullExt gl3DfxSetPaletteEXT\n")
    assert "0 alias line(s), not 1" in _gen_error(tmp_path, good.replace(line, ""))
    assert "not an alias line" in _gen_error(tmp_path, good.replace(
        line, "#alias 3DFX_set_global_palette\n"))
    assert "not an alias line" in _gen_error(tmp_path, good.replace(
        line, "#alias 3DFX_set_global_palette gl3DfxSetPaletteEXT extra\n"))
    hdr = (SRC / "mgl.h").read_text()
    bad = hdr.replace("void MGLAPI glBegin(GLenum mode);", "void MGLAPI glBegin(GLenum mode, GLenum x);")
    assert bad != hdr and "glBegin" in _gen_error(tmp_path, header_text=bad)
    assert "not built: wgl.c" in _gen_error(tmp_path, mode="normal")
    dup = ('#include "mgl.h"\n/* @owner texconv.c (WP6) */\nvoid mgl_log_flush(void);\n'
           "/* @end */\n")
    assert "already declares" in _gen_error(tmp_path, extra_headers={"mgl_tex.h": dup})
    stray = '#include "mgl.h"\n/* @owner gdi.c (WP6) */\nint mgl_x(int a);\n/* @end */\n'
    assert "plan section 5.1" in _gen_error(tmp_path, extra_headers={"mgl_tex.h": stray})
