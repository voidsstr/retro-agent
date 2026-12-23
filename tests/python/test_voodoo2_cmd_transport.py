"""Our Voodoo 2 (cvg) Glide 3 offers COMMAND_TRANSPORT, the extension 3dfx's own
Voodoo 2 OpenGL ICD (3dfxvgl.dll, 3.02.02 kit) draws through.

Fork voidsstr/retro3dfx-glide branch `voodoo2-g3`, glide3x/cvg/glide3/src
(diget.c, fxglide.h, gsst.c), built by voodoo-cleanroom/voodoo2/build-v2.sh.

Found 2026-12-19 in the 86Box Voodoo 2 (W98BUILD): with our Glide 3, 3dfxvgl sent
the FIFO 3-vertex independent-triangle packets where 3dfx's glide3x 3.03.00.0670
carried the ICD's own 4-vertex strips, and Quake II through 3dfxvgl ran 7% slower
(33.1/33.1/33.3 against 36.2/36.0/34.8 fps). The ICD takes its own packet path
only when grGetProcAddress hands it grCommandTransportInfoExt2 (and the hardware
string is Voodoo2); without it, one grDrawTriangle per triangle. With the
extension: 35.8/35.7/34.9 against stock's 36.0/35.7 in the same VM, no CMDFIFO
error in any run.

What the ICD does with the struct (read from 3dfxvgl.dll, which is not in this
repo): writes whole packets at fifoPtr (+0x0c), takes fifoRoom (+0x14) down,
calls MakeRoomExt2(bytes, file, line) as __stdcall when it is short, drops a draw
while **ptrLostContext (+0x28) is non-zero, and calls InfoExt2 again after a batch
of state changes - the point where Glide's lazily-held state must reach the FIFO
ahead of the ICD's packets. So the struct's first eleven fields are an ABI: the
order 3dfx published (the H5 Glide 3 header's "not exposed via the
COMMAND_TRANSPORT extension" line) and these offsets.

Reads the fork at fork_source_support.V2_PIN, from the gitignored clone under
voodoo-cleanroom/build/retro3dfx-glide-v2, and SKIPS loudly when there is none.
"""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

CR = Path(__file__).resolve().parents[2] / "voodoo-cleanroom"
# The fork's source AT fss.V2_PIN: the clone's working tree when its HEAD contains the
# pin, else that commit exported from the clone's object store (fss.v2_fork) - so a
# clone on an older branch tests the pinned source instead of failing on what it lacks.
FORK, FORK_GIT, FORK_WHY = fss.v2_fork(CR.parent)
OUT = CR / "voodoo2/out"
OUT_WHY = fss.v2_out_why(OUT, FORK_GIT)    # DLLs built from a tree older than the pin

ABI = [("triPacketHdr", 0x00), ("cullStripHdr", 0x04), ("paramMask", 0x08),
       ("fifoPtr", 0x0c), ("fifoRead", 0x10), ("fifoRoom", 0x14), ("autoBump", 0x18),
       ("lastBump", 0x1c), ("bumpPos", 0x20), ("bumpSize", 0x24), ("ptrLostContext", 0x28)]


def src(name):
    if FORK is None:
        pytest.skip(FORK_WHY + " - the Voodoo 2 COMMAND_TRANSPORT NOT checked")
    return (FORK / "glide3x/cvg/glide3/src" / name).read_text(errors="replace")


def strip_comments(text):
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def function(text, name):
    """a function definition, plain or through Glide's GR_ENTRY / GR_DIENTRY macro"""
    n = re.escape(name)
    m = re.search(r"(?:\b" + n + r"\s*\([^;{]*\)|GR_(?:DI)?ENTRY\(" + n + r",[^;{]*\))\s*\{", text)
    assert m, name + " not found"
    i, depth = m.end(), 1
    while depth:
        c = text[i]
        depth += (c == "{") - (c == "}")
        i += 1
    return text[m.start():i]


def test_struct_begins_with_the_published_abi_in_order():
    h = strip_comments(src("fxglide.h"))
    m = re.search(r"struct cmdTransportInfo \{(.*?)\n\s*\}", h, re.S)
    assert m, "struct cmdTransportInfo"
    names = []
    for stmt in m.group(1).split(";"):
        stmt = " ".join(ln for ln in stmt.splitlines() if not ln.strip().startswith("#"))
        for declarator in stmt.split(","):      # FxU32 *lastBump, *bumpPos;
            ids = re.findall(r"\w+", declarator)
            if ids:
                names.append(ids[-1])
    assert names[:len(ABI)] == [n for n, _ in ABI], names[:len(ABI)]
    assert names[len(ABI)] == "fifoStart", "Glide's own fields follow the ABI"


def test_the_offsets_are_pinned_at_compile_time_on_the_box_build():
    d = strip_comments(src("diget.c"))
    guard = d.index("#if defined(__i386__) || defined(_M_IX86)")
    block = d[guard:d.index("#endif", guard)]
    assert re.search(r"typedef char fxct_abi_##f\[\(offsetof\(struct cmdTransportInfo, f\) == \(off\)\) \? 1 : -1\]",
                     block.replace("\\\n", " ")), block[:300]
    for name, off in ABI:
        assert re.search(r"FXCT_ABI\(%s,\s*0x%02x\);" % (name, off), block), name


def test_the_extension_is_offered_only_while_switched_on():
    d = strip_comments(src("diget.c"))
    gs = function(d, "grGetString")
    on, off = re.search(r'return _grCmdTransportOn\(\)\s*\?\s*"([^"]+)"\s*:\s*"([^"]+)";', gs).groups()
    # 3dfxvgl searches the raw string for " COMMAND_TRANSPORT " - a space on each side
    assert " COMMAND_TRANSPORT " in on and "COMMAND_TRANSPORT" not in off
    assert on.replace(" COMMAND_TRANSPORT", "") == off
    gpa = function(d, "grGetProcAddress")
    m = re.search(r"if \(_grCmdTransportOn\(\)\) \{(.*?)\n    \}", gpa, re.S)
    assert m, "the guarded lookups"
    assert re.search(r'!strcmp\(procName, "grCommandTransportInfoExt2"\)\)\s*return \(GrProc\)_grCommandTransportInfoExt2;', m.group(1))
    assert re.search(r'!strcmp\(procName, "grCommandTransportMakeRoomExt2"\)\)\s*return \(GrProc\)_grCommandTransportMakeRoomExt2;', m.group(1))
    # nowhere else: not in the always-on table
    assert gpa.count("grCommandTransport") == m.group(1).count("grCommandTransport")
    table = d[d.index("static GrExtensionTuple _extensionTable[]"):]
    table = table[:table.index("};")]
    assert "CommandTransport" not in table


def test_fx_v2_cmd_transport_0_withdraws_it_and_nothing_else_does():
    d = strip_comments(src("diget.c"))
    on = function(d, "_grCmdTransportOn")
    assert 'GETENV("FX_V2_CMD_TRANSPORT")' in on
    assert re.search(r"_grCtMode = !\(e && e\[0\] == '0' && e\[1\] == '\\0'\);", on), on
    assert re.search(r"if \(_grCtMode < 0\)", on), "read once"


def test_info_commits_glides_pending_state_before_handing_out_the_fifo():
    d = strip_comments(src("diget.c"))
    body = function(d, "_grCommandTransportInfoExt2")
    assert re.search(r"static struct cmdTransportInfo \* FX_CALL\s*_grCommandTransportInfoExt2\(void\)",
                     d), "FX_CALL (stdcall on mingw)"
    f = body.find("GR_FLUSH_STATE();")
    e = body.find("_grCmdTransportExposeInit(&gc->cmdTransportInfo);")
    r = body.find("return &gc->cmdTransportInfo;")
    assert 0 <= f < e < r, (f, e, r)
    assert re.search(r"if \(gc->open\)\s*GR_FLUSH_STATE\(\);", body)


def test_make_room_is_stdcall_and_glides_own_wrap_logic():
    d = strip_comments(src("diget.c"))
    assert re.search(r"static void FX_CALL\s*_grCommandTransportMakeRoomExt2\(const FxI32 blockSize, "
                     r"const char \*fName, const int fLine\)", d)
    body = function(d, "_grCommandTransportMakeRoomExt2")
    assert "_FifoMakeRoom(blockSize, fName, fLine);" in body
    fx = (FORK / "swlibs/fxmisc/3dfx.h").read_text(errors="replace")
    mingw = fx[fx.index("#elif defined(__MINGW32__)"):]
    assert re.match(r"#elif defined\(__MINGW32__\)\s*#  define FX_ENTRY extern\s*#  define FX_CALL  __stdcall", mingw)


def test_a_fullscreen_voodoo2_never_reports_a_lost_context():
    d = strip_comments(src("diget.c"))
    assert re.search(r"static FxU32\s+_grCtLostFlag;", d)
    assert re.search(r"static FxU32 \*_grCtLostPtr = &_grCtLostFlag;", d)
    init = function(d, "_grCmdTransportExposeInit")
    for pat in (r"cti->autoBump\s*= FXTRUE;", r"cti->lastBump\s*= cti->fifoStart;",
                r"cti->bumpSize\s*= 0;", r"_grCtLostFlag\s*= 0;",
                r"cti->ptrLostContext = &_grCtLostPtr;"):
        assert re.search(pat, init), pat


def test_the_fifo_setup_fills_the_fields_glide_never_reads():
    g = strip_comments(src("gsst.c"))
    i = g.index("gc->cmdTransportInfo.fifoRead = HW_FIFO_PTR(FXTRUE);")
    j = g.index("_grCmdTransportExposeInit(&gc->cmdTransportInfo);", i)
    assert j - i < 200, "right after the FIFO pointers are set"


def test_the_close_trace_says_whether_the_icd_used_it():
    g = strip_comments(src("gsst.c"))
    close = g[g.index('GR_BEGIN_NOFIFOCHECK("grSstWinClose", 80);'):][:600]
    assert 'COMMAND_TRANSPORT %s: InfoExt2 %lu call(s), MakeRoomExt2 %lu call(s)' in close
    d = strip_comments(src("diget.c"))
    assert "_grCtInfoCalls++;" in function(d, "_grCommandTransportInfoExt2")
    assert "_grCtRoomCalls++;" in function(d, "_grCommandTransportMakeRoomExt2")


def test_the_built_glide3_offers_it():
    dll = OUT / "glide3x_v2.dll"
    if not dll.is_file():
        pytest.skip("voodoo2/out/glide3x_v2.dll absent - built DLL NOT checked (run build-v2.sh)")
    if OUT_WHY:
        pytest.skip(OUT_WHY)
    b = dll.read_bytes()
    for s in (b"grCommandTransportInfoExt2\0", b"grCommandTransportMakeRoomExt2\0",
              b"FOGCOORD COMMAND_TRANSPORT RESOLUTION\0", b"FX_V2_CMD_TRANSPORT\0"):
        assert s in b, s


# =============================================================================================
# Glide 2: fxV2XGetTransport - the private FIFO transport (ABI 1) for mglx's step C
# =============================================================================================
# WP8 of voodoo-cleanroom/docs/v2-minigl-plan.md (section 9.1): our clean-room Voodoo 2 MiniGL
# (mglx, voodoo-cleanroom/minigl) writes its own packet-3 strips, fans and independent triangles
# into the CMDFIFO for Quake II on .243 (P54C 166, Voodoo 2), where Glide 2's per-triangle setup
# writes them today. The fork's half is one export, `_fxV2XGetTransport@4`, which mglx finds with
# GetProcAddress after every grSstWinOpen; mglx's half of the ABI is minigl/src/mgl_transport.h.
#
# Fork voidsstr/retro3dfx-glide branch `voodoo2-g3-xport2` (XPORT_PIN = 2c02e4c, 2026-12-23):
# the deployed pixel-exact Glide 2 - voodoo2-g3-iter e2706dd (fork_source_support.V2_PIN:
# unpacked colour, the dither fix; cff8df2d on .243) - with branch `voodoo2-g3-xport` 26b5243
# merged (174026f: a89b5f1 the transport, 12399ea fork_pktref, 9d82302 the WP8 review's
# CMDFIFO-mode rule), the transport's contract stated for unpacked colour, and the packet oracle
# built in the shipped form, checking the serial. The code it adds to e2706dd, and nothing else
# (test_xport2_adds_only_the_transport_to_the_deployed_glide): glide2x/cvg/glide/src/gsst.c (the
# function and its two helpers), fxglide.h (the serial's declaration), gglide.c (the three serial
# increments), and init/util.c + sst1init.c (the CMDFIFO mode each fbiInit7 write records).
# (voodoo2-g3-xport itself branched from 9b594e6, before the dither fix and unpacked colour.)
#
# What it pins: the four NULL rules (ABI not 1; no window open; FX_V2_CMD_TRANSPORT=0, read once;
# the CMDFIFO not programmed for a header written last - hole counting in a CMDFIFO held in
# memory, spec 11.3.1.2: fbiInit7 bits 8 and 9 set, 10 clear, as the init code recorded what it
# wrote. SSTV2_CMDFIFO_NOHOLES sets bit 10, SSTV2_CMDFIFO_DIRECT clears bit 9 - the stream then
# runs out of the internal FIFOs, spec 5.59 - and the fork's own code, built for the host over a
# fake register block, shows each refused); the 44-byte layout against mglx's own declaration;
# the serial bumped in every function that writes the packet layout, the vertex size or the
# cull/strip header - and in nothing else; makeRoom and forget; the export beside every stock one.
#
# Reads the fork at XPORT_PIN from a gitignored clone under voodoo-cleanroom/build/ (the
# workflow's own v2fork-xport2 or v2fork-xport, else the lane's retro3dfx-glide-v2 or the shared
# retro3dfx-glide store once they have fetched the branch) - its working tree when HEAD contains
# the pin, else the commit exported into voodoo-cleanroom/build/v2fork-<pin> - and SKIPS LOUDLY
# when none has it. The built-DLL checks read V2_OUT, voodoo2/results/xport2_1223/out or
# voodoo2/out, whichever first holds a committed build from a tree that contains the pin, and
# skip loudly otherwise (results/xport1222 was built before the pin: packed colour, fork 26b5243).

import difflib  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import struct  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402

# 2c02e4c (voodoo2-g3-xport2): the transport on the deployed Glide 2 e2706dd. It contains
# 9d82302 (the previous pin): the WP8 review's fix on top of a89b5f1 (the transport) and 12399ea
# (fork_pktref) - fxV2XGetTransport refuses unless the init code recorded the CMDFIFO mode 0x300
XPORT_PIN = "2c02e4c4fc9f6034af98ddc8f0e3249427760eeb"
XPORT_BRANCH = "voodoo2-g3-xport2"
XPORT_CLONES = ("v2fork-xport2", "v2fork-xport", "retro3dfx-glide-v2", "retro3dfx-glide")
XPORT_REVIEW_PIN = "9d8230263aece4719c64da196cd32f555f2fb66c"   # voodoo2-g3-xport's rule
# the C the branch adds to the deployed Glide (fss.V2_PIN), file by file: (lines added, removed).
# util.c's four removed lines are three ISETs of fbiInit7 (one over two lines), rewritten to
# compute the value, write it and record it (sst1InitNoteCmdFifoMode).
XPORT2_CODE = {"glide2x/cvg/glide/src/fxglide.h": (7, 0), "glide2x/cvg/glide/src/gglide.c": (3, 0),
               "glide2x/cvg/glide/src/gsst.c": (132, 0), "glide2x/cvg/init/sst1init.c": (1, 0),
               "glide2x/cvg/init/sst1init.h": (4, 0), "glide2x/cvg/init/util.c": (58, 4)}
G2SRC = "glide2x/cvg/glide/src"
# the ABI 1 field order; offset = 4 * index on Win32 (plan 9.1, mgl_transport.h)
XPORT_FIELDS = ["abi", "size", "fifoPtr", "fifoRoom", "cullStripHdr", "paramMask",
                "vertexBytes", "stateSerial", "flags", "makeRoom", "forget"]
# the Glide 2 builds build-v2.sh makes, and flags bit 0 (V2TC built in) each must report
XPORT_VARIANTS = {"glide2x_v2": 0, "glide2x_v2_c": 0, "glide2x_v2_tc": 1,
                  "glide2x_v2_tcn": 1, "glide2x_v2_tcs": 1}
# the functions that write the packet layout, the vertex size or the cull/strip header
SERIAL_SITES = ("_grUpdateParamIndex", "_grRebuildDataList", "_grUpdateTriPacketHdr")


def _xport_fork():
    tried = []
    for sub in XPORT_CLONES:
        clone = fss.clone_root(sub, "glide2x/cvg", CR.parent)
        if clone is None:
            continue
        if not fss.has_ref(clone, XPORT_PIN):
            tried.append(str(clone))
            continue
        if fss.is_ancestor(clone, XPORT_PIN, "HEAD"):
            return clone, clone, None
        dest = CR / "build" / ("v2fork-" + XPORT_PIN[:12])
        return fss.export_tree(clone, XPORT_PIN, dest, fss.V2_EXPORT_PATHS), clone, None
    if tried:
        return None, None, ("no clone holds the fxV2XGetTransport commit %s (branch %s; looked in %s - "
                            "git -C <clone> fetch origin %s)"
                            % (XPORT_PIN[:7], XPORT_BRANCH, ", ".join(tried), XPORT_BRANCH))
    return None, None, ("no retro3dfx-glide clone under voodoo-cleanroom/build/ (%s) - git clone "
                        "https://github.com/voidsstr/retro3dfx-glide.git voodoo-cleanroom/build/"
                        "v2fork-xport && git -C voodoo-cleanroom/build/v2fork-xport checkout %s"
                        % (", ".join(XPORT_CLONES), XPORT_BRANCH))


XFORK, XFORK_GIT, XFORK_WHY = _xport_fork()


def xtext(rel):
    if XFORK is None:
        pytest.skip(XFORK_WHY + " - fxV2XGetTransport (Glide 2, WP8) NOT checked")
    return (XFORK / rel).read_text(errors="replace")


def xsrc(name):
    """a Glide 2 source, comments blanked (string literals and offsets kept)"""
    return fss.strip_comments(xtext(G2SRC + "/" + name))


def xspan(text, name):
    """(start, end) of the definition of function `name`: plain, or through one of Glide's
    GR_ENTRY / GR_DDFUNC / GR_STATE_ENTRY macros"""
    n = re.escape(name)
    m = re.search(r"(?:\bGR_\w+\(\s*" + n + r"\s*,[^;{]*\)|\b" + n + r"\s*\([^;{]*\))\s*\{", text)
    assert m, name + " not found"
    i, depth = m.end(), 1
    while depth:
        depth += (text[i] == "{") - (text[i] == "}")
        i += 1
    return m.start(), i


def xbody(text, name):
    a, b = xspan(text, name)
    return text[a:b]


def xget():
    return xbody(xsrc("gsst.c"), "fxV2XGetTransport")


def _fields(struct_body):
    """the member names of a C struct body, in order (function pointers by their name)"""
    names = []
    for decl in struct_body.split(";"):
        decl = " ".join(ln for ln in decl.splitlines() if not ln.strip().startswith("#")).strip()
        if not decl:
            continue
        fp = re.search(r"\(\s*(?:\w+\s+)?\*\s*(\w+)\s*\)", decl)
        names.append(fp.group(1) if fp else re.findall(r"\w+", decl)[-1])
    return names


def _fork_struct():
    g = xsrc("gsst.c")
    m = re.search(r"typedef struct \{(.*?)\} FxV2XTransport;", g, re.S)
    assert m, "the fork's FxV2XTransport"
    return m.group(1)


def _mglx_struct():
    h = fss.strip_comments((CR / "minigl/src/mgl_transport.h").read_text())
    m = re.search(r"typedef struct FxV2XTransport \{(.*?)\} FxV2XTransport;", h, re.S)
    assert m, "mglx's FxV2XTransport (minigl/src/mgl_transport.h)"
    return m.group(1)


# ---- the export and its NULL rules ----------------------------------------------------------

def test_xport_is_a_stdcall_export_named_as_mglx_looks_it_up():
    g = xsrc("gsst.c")
    assert re.search(r"GR_ENTRY\(fxV2XGetTransport, const FxV2XTransport\*, \(FxU32 abiWanted\)\)\s*\{", g)
    # GR_ENTRY is FX_EXPORT + FX_CSTYLE, which mingw makes __declspec(dllexport) + __stdcall:
    # one 4-byte argument, so the decorated name is _fxV2XGetTransport@4
    h = xsrc("fxglide.h")
    assert re.search(r"#define GR_ENTRY\(name, type, args\)\s*\\\s*FX_EXPORT type FX_CSTYLE name args", h)
    dll = fss.strip_comments(xtext("swlibs/fxmisc/fxdll.h"))
    mingw = dll[dll.index("#if defined(__MSC__) || defined (__MINGW32__)"):]
    mingw = mingw[:mingw.index("#elif")]
    assert "#define FX_EXPORT __declspec( dllexport )" in mingw
    assert "#define FX_CSTYLE __stdcall" in mingw
    t = fss.strip_comments((CR / "minigl/src/mgl_transport.h").read_text())
    assert re.search(r'#define MGL_TRANSPORT_EXPORT "_fxV2XGetTransport@4"', t)
    assert re.search(r"#define FXV2X_ABI 1\b", t)


def test_xport_is_null_unless_abi_1_open_holes_on_and_switched_on():
    body = xget()
    first_fill = body.index("t.abi")
    rules = [
        r"if \(_grV2XMode < 0\) \{\s*const char\* e = GETENV\(\"FX_V2_CMD_TRANSPORT\"\);\s*"
        r"_grV2XMode = !\(e && e\[0\] == '0' && e\[1\] == '\\0'\);\s*\}",
        r"if \(\(abiWanted != 1\) \|\| !_grV2XMode\) return NULL;",
        r"if \(\(gc == NULL\) \|\| !gc->open\) return NULL;",
        # the WP8 review: the CMDFIFO mode the init code recorded for this gc's board must be
        # exactly bits 8 and 9 (on, held in memory) with 10 (holes off) clear - NOHOLES and
        # DIRECT are both refused, and no later change to the environment can disagree
        r"if \(sst1InitCmdFifoMode\(gc->reg_ptr\) != \(SST_EN_CMDFIFO \| SST_EN_CMDFIFO_OFFSCREEN\)\) "
        r"return NULL;",
    ]
    at = []
    for rx in rules:
        m = re.search(rx, body)
        assert m, rx
        at.append(m.start())
    assert at == sorted(at) and at[-1] < first_fill, \
        "the switch is read first, and every NULL rule comes before the struct is filled"
    # NULL is the only other way out
    assert body.count("return NULL;") == 3 and body.count("return &t;") == 1
    # the CMDFIFO switches are read where the CMDFIFO is programmed, never here (a89b5f1 read
    # SSTV2_CMDFIFO_NOHOLES here and let SSTV2_CMDFIFO_DIRECT through)
    assert "SSTV2_" not in body and body.count("GETENV(") == 1, body
    g = xsrc("gsst.c")
    assert re.search(r"static int _grV2XMode = -1;", g), "read once: -1 = not read yet"
    # the bits, as the init code writes them (cvgdefs.h): the built-DLL test looks for 0x300
    defs = fss.strip_comments(xtext("glide2x/cvg/incsrc/cvgdefs.h"))
    for name, bit in (("SST_EN_CMDFIFO", 8), ("SST_EN_CMDFIFO_OFFSCREEN", 9),
                      ("SST_CMDFIFO_DISABLE_HOLES", 10)):
        assert re.search(r"#define %s\s+BIT\(%d\)\s*$" % (name, bit), defs, re.M), name


def test_xport_reads_the_switches_as_glide_and_its_init_code_do():
    # the same exactly-"0" switch as Glide 3's COMMAND_TRANSPORT (glide3x diget.c)
    g3 = fss.strip_comments(xtext("glide3x/cvg/glide3/src/diget.c"))
    on3 = xbody(g3, "_grCmdTransportOn")
    assert re.search(r"_grCtMode = !\(e && e\[0\] == '0' && e\[1\] == '\\0'\);", on3)
    assert 'GETENV("FX_V2_CMD_TRANSPORT")' in on3
    # DIRECT and NOHOLES, set at all, are read once per sst1InitCmdFifo and become fbiInit7 bits
    # 9 (cleared) and 10 (set) in sst1InitCmdFifoDirect, whose write is what the record holds
    util = fss.strip_comments(xtext("glide2x/cvg/init/util.c"))
    # (_cdef, not xbody: sst1InitCmdFifo calls sst1InitCmdFifoDirect inside an `if (...) {`)
    cf = _cdef(util, "sst1InitCmdFifo")
    assert re.search(r'FxBool directExec = \(GETENV\(\("SSTV2_CMDFIFO_DIRECT"\)\)\) \? FXTRUE : FXFALSE;', cf)
    assert re.search(r'FxBool disableHoles = \(GETENV\(\("SSTV2_CMDFIFO_NOHOLES"\)\)\) \? FXTRUE : FXFALSE;', cf)
    assert len(re.findall(r"sst1InitCmdFifoDirect\([^;]*directExec, disableHoles,", cf)) == 2, \
        "the master and the SLI slave"
    cfd = _cdef(util, "sst1InitCmdFifoDirect")
    assert re.search(r"fbiInit7 \|= SST_EN_CMDFIFO \|\s*\(directExec \? 0 : SST_EN_CMDFIFO_OFFSCREEN\) \|"
                     r"\s*\(disableHoles \? SST_CMDFIFO_DISABLE_HOLES : 0\);\s*"
                     r"ISET\(sst->fbiInit7, fbiInit7\);\s*sst1InitNoteCmdFifoMode\(sstbase, fbiInit7\);", cfd)
    # the record keeps bits 8-10 of what was written, per board (found by its base address, as
    # sst1InitCheckBoard finds it), and answers 0 for a board it never saw
    note = _cdef(util, "sst1InitNoteCmdFifoMode")
    assert re.search(r"sst1InitCmdFifoModes\[n\] = fbiInit7 &\s*\(SST_EN_CMDFIFO \| SST_EN_CMDFIFO_OFFSCREEN "
                     r"\| SST_CMDFIFO_DISABLE_HOLES\);", note)
    assert re.search(r"return \(n >= 0\) \? sst1InitCmdFifoModes\[n\] : 0;", _cdef(util, "sst1InitCmdFifoMode"))
    assert re.search(r"static FxU32 sst1InitCmdFifoModes\[SST1INIT_MAX_BOARDS\];", util)
    board = _cdef(util, "sst1InitCmdFifoBoard")
    assert re.search(r"n < boardsInSystem && n < SST1INIT_MAX_BOARDS", board)
    assert re.search(r"if\(\(FxU32 \*\) sst1BoardInfo\[n\]\.virtAddr\[0\] == sstbase\)", board)
    h1 = fss.strip_comments(xtext("glide2x/cvg/init/sst1init.h"))
    assert "void sst1InitNoteCmdFifoMode(FxU32 *sstbase, FxU32 fbiInit7);" in h1
    assert "FxU32 sst1InitCmdFifoMode(FxU32 *sstbase);" in h1
    # in Glide 2 (no GLIDE_INIT_HAL) GETENV is sst1init.h's sst1InitGetenv, on both of its
    # branches, and fxglide.h includes sst1init.h after its own "#define GETENV getenv"
    s1 = fss.strip_comments(xtext("glide2x/cvg/init/sst1init.h"))
    assert len(re.findall(r"#define GETENV\(A\) sst1InitGetenv\(A\)", s1)) == 2
    h = xsrc("fxglide.h")
    hal = h.index("#if GLIDE_INIT_HAL")
    assert h.index("#define GETENV getenv", hal) < h.index("#include <sst1init.h>", hal)


# Every write of fbiInit7 in the init code, by (file, function): each is followed at once by
# sst1InitNoteCmdFifoMode(<that register block's base>, <the value written>) - except the LFB
# lock's own toggle of bit 9, which the record leaves out on purpose (init/util.c says why).
FBIINIT7_NOTED = {("sst1init.c", "sst1InitRegisters"): 1, ("util.c", "sst1InitCmdFifo"): 2,
                  ("util.c", "sst1InitCmdFifoDirect"): 2}
FBIINIT7_LFB = {("util.c", "sst1InitLfbLockDirect"): 1, ("util.c", "sst1InitLfbUnlockDirect"): 1}


def _c_functions(text):
    """[(name, start, end)] of each top-level brace block of comment-stripped C whose header ends
    in a parameter list (name None otherwise); strings and chars blanked, offsets kept"""
    t = re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\'', lambda m: " " * len(m.group(0)), text)
    out, depth, name, start = [], 0, None, 0
    for i, ch in enumerate(t):
        if ch == "{":
            if depth == 0:
                head = t[max(t.rfind(";", 0, i), t.rfind("}", 0, i)) + 1:i]
                m = re.search(r"(\w+)\s*\([^()]*(?:\([^()]*\)[^()]*)*\)\s*$", head)
                name, start = (m.group(1) if m else None), i
            depth += 1
        elif ch == "}":
            depth -= 1
            assert depth >= 0, "unbalanced braces at %d" % i
            if depth == 0:
                out.append((name, start, i + 1))
    assert depth == 0, "unbalanced braces"
    return out


def _cdef(text, name):
    """the body of the one definition of C function `name` in comment-stripped text"""
    hits = [(a, b) for n, a, b in _c_functions(text) if n == name]
    assert len(hits) == 1, (name, "defined %d times" % len(hits))
    return text[hits[0][0]:hits[0][1]]


def test_xport_every_fbiinit7_write_in_the_init_code_is_recorded():
    noted, lfb = {}, {}
    for p in sorted((XFORK / "glide2x/cvg/init").glob("*.c")) if XFORK else []:
        text = fss.strip_comments(p.read_text(errors="replace"))
        # ISET is the init code's only register write (sst1init.h: sst1InitWrite32, or a plain
        # assignment in the INIT_ACCESS_DIRECT build) - a member assignment would bypass this list
        assert not re.search(r"(?:->|\.)\s*fbiInit7\s*(?:<<|>>|[-+*/|&^])?=(?!=)", text), \
            (p.name, "a write of fbiInit7 that is not an ISET")
        funcs = _c_functions(text)
        for m in re.finditer(r"ISET\((\w+)->fbiInit7,\s*(.*?)\);", text, re.S):
            fn = [n for n, a, b in funcs if a < m.start() < b]
            assert len(fn) == 1 and fn[0], (p.name, m.group(0))
            key = (p.name, fn[0])
            reg, val = m.group(1), " ".join(m.group(2).split())
            nxt = re.match(r"\s*sst1InitNoteCmdFifoMode\(\s*(.*?)\s*,\s*(.*?)\s*\);", text[m.end():], re.S)
            if fn[0] in ("sst1InitLfbLockDirect", "sst1InitLfbUnlockDirect"):
                assert nxt is None, key
                lfb[key] = lfb.get(key, 0) + 1
                continue
            assert nxt, (key, val, "written and not recorded")
            assert nxt.group(1) == ("sstbase" if reg == "sst" else "(FxU32 *) " + reg), (key, nxt.group(1))
            assert " ".join(nxt.group(2).split()) == val, (key, "records the value it wrote", val, nxt.group(2))
            noted[key] = noted.get(key, 0) + 1
    xtext(G2SRC + "/gsst.c")    # skips loudly when there is no fork
    assert noted == FBIINIT7_NOTED, noted
    assert lfb == FBIINIT7_LFB, lfb
    # Glide itself never writes fbiInit7 (fifo.c names it in a table of strings, nothing else)
    for p in sorted((XFORK / G2SRC).glob("*.[ch]")):
        if not p.name.lower().startswith("xdraw2"):
            assert not re.search(r"(?:->|\.)fbiInit7\b", fss.strip_comments(p.read_text(errors="replace"))), p.name


# A host build of the fork's own code - gsst.c's fxV2XGetTransport, init/util.c's
# sst1InitCmdFifo and LFB lock, sst1init.c's board lookup - over a fake register block (no
# card). Stubs stand in for the PCI config space, the environment lookup (getenv), the init
# code's debug print and the FIFO wrap.
XMODE_HARNESS = r"""
#include <stdio.h>
#include <stdlib.h>
#include <3dfx.h>
#include <glidesys.h>
#define FX_DLL_DEFINITION
#include <fxdll.h>
#include <glide.h>
#include "fxglide.h"

struct _GlideRoot_s GR_CDECL _GlideRoot;   /* gpci.c's, not linked */
const void *fxV2XGetTransport(FxU32 abiWanted);
FxU32 sst1InitCmdFifoMode(FxU32 *sstbase);
#pragma weak sst1InitCmdFifoMode             /* absent before the record existed (9d82302) */

static SstRegs regs;

static void show(const char *what, const char *env)
{
  const void *t = fxV2XGetTransport(1);
  char rec[16];
  if (sst1InitCmdFifoMode)
    snprintf(rec, sizeof rec, "0x%03x", (unsigned)sst1InitCmdFifoMode((FxU32 *)&regs));
  else
    snprintf(rec, sizeof rec, "absent");
  printf("%s %s: fbiInit7 0x%03x record %s transport %s\n", what, env,
         (unsigned)(regs.fbiInit7 & 0x700), rec,
         t == NULL ? "NULL" : (*(const FxU32 *)t == 1 ? "abi1" : "other"));
}

int main(void)
{
  static const char *const name[4] = { "none", "DIRECT", "NOHOLES", "DIRECT+NOHOLES" };
  FxU32 va, ma, sz;
  int k;
  GrGC *gc = &_GlideRoot.GCs[0];

  sst1BoardInfo[0].virtAddr[0] = (void *)&regs;
  sst1BoardInfo[0].fbiMemSize = 4;
  boardsInSystem = 1;
  _GlideRoot.curGC = gc;
  gc->reg_ptr = (FxU32 *)&regs;
  gc->open = FXTRUE;            /* open throughout: the CMDFIFO rule alone decides */
  for (k = 0; k < 4; k++) {
    FxBool rv;
    unsetenv("SSTV2_CMDFIFO_DIRECT");
    unsetenv("SSTV2_CMDFIFO_NOHOLES");
    if (k & 1) setenv("SSTV2_CMDFIFO_DIRECT", "1", 1);
    if (k & 2) setenv("SSTV2_CMDFIFO_NOHOLES", "1", 1);
    regs.fbiInit7 = 0;
    rv = sst1InitCmdFifo((FxU32 *)&regs, FXTRUE, &va, &ma, &sz, NULL);
    printf("enable %s: %s\n", name[k], rv ? "ok" : "FAILED");
    show("open", name[k]);
    rv = sst1InitLfbLockDirect((FxU32 *)&regs);
    show("locked", name[k]);
    rv = rv && sst1InitLfbUnlockDirect((FxU32 *)&regs);
    show("unlocked", name[k]);
    rv = rv && sst1InitCmdFifo((FxU32 *)&regs, FXFALSE, NULL, NULL, NULL, NULL);
    show("closed", name[k]);
    printf("lock, unlock, disable %s: %s\n", name[k], rv ? "ok" : "FAILED");
  }
  return 0;
}
"""
XMODE_STUBS = r"""
#include <stdlib.h>
#include <3dfx.h>
#include <fxpci.h>
const PciRegister SST1_PCI_INIT_ENABLE = { 0x40, 4, READ_WRITE };
FxBool pciGetConfigData(PciRegister reg, FxU32 dev, FxU32 *data)
{ (void)reg; (void)dev; *data = 0; return FXTRUE; }
FxBool pciSetConfigData(PciRegister reg, FxU32 dev, FxU32 *data)
{ (void)reg; (void)dev; (void)data; return FXTRUE; }
char *sst1InitGetenv(char *name) { return getenv(name); }
int INIT_PRINTF(int ignored) { (void)ignored; return 0; }
void _FifoMakeRoom(FxI32 bytes, const char *file, int line) { (void)bytes; (void)file; (void)line; abort(); }
"""
# fbiInit7 bits 10:8 as the fork wrote them, the mode it recorded, and the transport, for each
# SSTV2_CMDFIFO_* setting: after the enable, under an LFB lock, after the unlock, after the
# disable. Bit 8 = CMDFIFO on, 9 = held in offscreen memory, 10 = hole counting off; 0x300 is the
# one mode handed out. Under DIRECT the unlock sets bit 9 the enable left clear - the chip then
# reads 0x300 - and the record still says 0x100: it is the programmed mode, not a chip read.
XMODE_WANT = {
    "none":           [("open", 0x300, 0x300, "abi1"), ("locked", 0x100, 0x300, "abi1"),
                       ("unlocked", 0x300, 0x300, "abi1"), ("closed", 0x200, 0x200, "NULL")],
    "DIRECT":         [("open", 0x100, 0x100, "NULL"), ("locked", 0x100, 0x100, "NULL"),
                       ("unlocked", 0x300, 0x100, "NULL"), ("closed", 0x200, 0x200, "NULL")],
    "NOHOLES":        [("open", 0x700, 0x700, "NULL"), ("locked", 0x500, 0x700, "NULL"),
                       ("unlocked", 0x700, 0x700, "NULL"), ("closed", 0x600, 0x600, "NULL")],
    "DIRECT+NOHOLES": [("open", 0x500, 0x500, "NULL"), ("locked", 0x500, 0x500, "NULL"),
                       ("unlocked", 0x700, 0x500, "NULL"), ("closed", 0x600, 0x600, "NULL")],
}


def _xmode_want():
    out = []
    for env, steps in XMODE_WANT.items():
        out.append("enable %s: ok" % env)
        out += ["%s %s: fbiInit7 0x%03x record 0x%03x transport %s" % (s, env, f, r, t)
                for s, f, r, t in steps]
        out.append("lock, unlock, disable %s: ok" % env)
    return out


def _xmode_run(tree, out, env=None):
    """build the harness against the fork tree at `tree` in `out`, run it with only `env` (by
    default an empty environment), and return its stdout lines. GLIDE_PACKED_RGB=0: the colour
    form Makefile.mingw ships since 3184842 (fss.V2_PIN e2706dd and every build after it)."""
    src, cvg, sw = tree / G2SRC, tree / "glide2x/cvg", tree / "swlibs"
    defs = ["-DGLIDE_HW_TRI_SETUP=1", "-DGLIDE_PACKED_RGB=0", "-DGLIDE_TRI_CULLING=1",
            "-DGLIDE_DEFAULT_GAMMA=1.3f", "-DGLIDE_LIB=1", "-DGLIDE_BLIT_CLEAR=1",
            "-DGLIDE_CHIP_BROADCAST=1", "-DCVG", "-DGLIDE_USE_C_TRISETUP=1", "-DUSE_PACKET_FIFO=1",
            "-DGLIDE_PACKET3_TRI_SETUP=1", "-DGLIDE_SPLASH", "-DNDEBUG"]
    inc = ["-I%s" % d for d in (src, cvg / "incsrc", cvg / "init", sw / "fxmisc",
                                sw / "newpci/pcilib", sw / "fxmemmap")]
    # the fork's files as pktref builds them on the host (-fpermissive: 1990s C); sections, so
    # the link needs only what the five functions under test reach
    host = ["-fpermissive", "-fno-pie", "-ffunction-sections", "-fdata-sections", "-O2"]
    (out / "harness.c").write_text(XMODE_HARNESS)
    (out / "stubs.c").write_text(XMODE_STUBS)
    objs = []
    for c, warn in ((src / "gsst.c", "-w"), (cvg / "init/util.c", "-w"),
                    (cvg / "init/sst1init.c", "-w"), (out / "harness.c", "-Wall"),
                    (out / "stubs.c", "-Wall")):
        o = out / (c.stem + ".o")
        r = subprocess.run(["gcc"] + host + [warn] + defs + inc + ["-c", "-o", str(o), str(c)],
                           capture_output=True, text=True, timeout=300)
        assert r.returncode == 0, (c.name, r.stderr[-3000:])
        objs.append(str(o))
    exe = out / "xmode"
    r = subprocess.run(["gcc", "-no-pie", "-Wl,--gc-sections", "-o", str(exe)] + objs,
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
    r = subprocess.run([str(exe)], env=dict(env or {}), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    return r.stdout.splitlines()


def test_xport_refused_unless_the_fork_programmed_hole_counting_in_memory(tmp_path):
    """The WP8 review's finding, run: a89b5f1..12399ea refused NOHOLES and handed the transport
    out under SSTV2_CMDFIFO_DIRECT, where sst1InitCmdFifoDirect leaves fbiInit7's offscreen bit
    clear ("open DIRECT: fbiInit7 0x100 record absent transport abi1"). Now the fork's own code
    hands it out only for the mode it programmed with hole counting in memory."""
    xtext(G2SRC + "/gsst.c")    # skips loudly when there is no fork
    if shutil.which("gcc") is None:
        pytest.skip("no host gcc - the fork's CMDFIFO modes NOT run against its transport")
    got, want = _xmode_run(XFORK, tmp_path), _xmode_want()
    assert got == want, "\n".join(difflib.unified_diff(want, got, "want", "fork", lineterm=""))


def test_xport_switched_off_changes_no_cmdfifo_write_and_hands_out_nothing(tmp_path):
    """FX_V2_CMD_TRANSPORT=0, the switch every .243 run without the transport uses: the same
    fork code, run with only that variable set, programs fbiInit7 and records the mode exactly
    as it does without the switch - in all four SSTV2_CMDFIFO_* settings, through the enable, an
    LFB lock, the unlock and the disable - and every transport it is asked for is NULL. So the
    switch reaches the transport and nothing else the init code does."""
    xtext(G2SRC + "/gsst.c")    # skips loudly when there is no fork
    if shutil.which("gcc") is None:
        pytest.skip("no host gcc - FX_V2_CMD_TRANSPORT=0 NOT run against the fork's transport")
    got = _xmode_run(XFORK, tmp_path, {"FX_V2_CMD_TRANSPORT": "0"})
    want = [ln.replace("transport abi1", "transport NULL") for ln in _xmode_want()]
    assert sum("transport abi1" in ln for ln in _xmode_want()) == 3    # what the switch removes
    assert got == want, "\n".join(difflib.unified_diff(want, got, "want", "fork", lineterm=""))


def test_xport_hands_out_the_current_gcs_fields_and_two_stdcall_helpers():
    body = xget()
    want = {"abi": "1", "size": "sizeof(t)",
            "fifoPtr": "&gc->cmdTransportInfo.fifoPtr",
            "fifoRoom": "&gc->cmdTransportInfo.fifoRoom",
            "cullStripHdr": "&gc->cmdTransportInfo.cullStripHdr",
            "paramMask": "&gc->cmdTransportInfo.paramMask",
            "vertexBytes": "&_GlideRoot.curVertexSize",
            "stateSerial": "&_grV2XSerial",
            "makeRoom": "_grV2XMakeRoom", "forget": "_grV2XForget"}
    for f, v in want.items():
        assert re.search(r"\bt\.%s\s*= %s;" % (f, re.escape(v)), body), (f, v)
    assert re.search(r"#if GLIDE_TRI_CONT\s*t\.flags\s*= 1;\s*#else\s*t\.flags\s*= 0;\s*#endif", body)
    assert re.search(r"\{\s*static FxV2XTransport t;", body), "one struct, refilled at each call"
    g = xsrc("gsst.c")
    mr = xbody(g, "_grV2XMakeRoom")
    assert re.search(r"static void FX_CALL\s*_grV2XMakeRoom\(FxI32 bytes\)\s*\{", g)
    assert re.search(r"if \(gc->cmdTransportInfo\.fifoRoom < bytes\)\s*_FifoMakeRoom\(bytes, __FILE__, __LINE__\);", mr)
    assert re.search(r"static void FX_CALL\s*_grV2XForget\(void\)\s*\{", g)
    assert re.fullmatch(r"_grV2XForget\(void\)\s*\{\s*V2TC_FORGET\(\);\s*\}", xbody(g, "_grV2XForget"))
    # V2TC_FORGET drops the vertex continuation where it is built in, and is nothing elsewhere
    h = xsrc("fxglide.h")
    assert re.search(r"#if GLIDE_TRI_CONT.*?#define V2TC_FORGET\(\) \(v2tc_gc = 0\)\s*#else\s*"
                     r"#define V2TC_FORGET\(\) \(\(void\)0\)\s*#endif", h, re.S)


def test_xport_pointers_live_from_open_to_close():
    g = xsrc("gsst.c")
    opn, close = xbody(g, "grSstWinOpen"), xbody(g, "grSstWinClose")
    assert "gc->open = FXTRUE;" in opn
    # no way out of the open fails once the context reads open: every BAILOUT jump is earlier
    assert opn.rindex("goto BAILOUT;") < opn.index("gc->open = FXTRUE;")
    # and the close marks it shut as its last act, after the FIFO and the video are gone
    assert re.search(r"gc->open = FXFALSE;\s*GR_END\(\);\s*(?:#undef FN_NAME\s*)?\}$", close), close[-200:]
    # the transport asks exactly that flag, of the gc that is current
    assert "GR_DCL_GC;" in xget() and "#define GR_DCL_GC GrGC *gc = _GlideRoot.curGC" in xsrc("fxglide.h")


# ---- the 44-byte layout against mglx's declaration -----------------------------------------

def test_xport_layout_is_mglxs_field_for_field():
    fork, mglx = _fields(_fork_struct()), _fields(_mglx_struct())
    assert fork == XPORT_FIELDS, fork
    assert mglx == XPORT_FIELDS, mglx
    g = xsrc("gsst.c")
    guard = g.index("#if defined(__i386__) || defined(_M_IX86)", g.index("} FxV2XTransport;"))
    block = g[guard:g.index("#endif", guard)].replace("\\\n", " ")
    assert re.search(r"typedef char fxv2x_abi_##f\[\(offsetof\(FxV2XTransport, f\) == \(off\)\) \? 1 : -1\]", block)
    pins = {n: int(o) for n, o in re.findall(r"FXV2X_ABI_AT\((\w+), (\d+)\);", block)}
    assert pins == {n: 4 * i for i, n in enumerate(XPORT_FIELDS)}, pins
    assert "typedef char fxv2x_abi_size[(sizeof(FxV2XTransport) == 44) ? 1 : -1];" in block


def test_xport_layout_compiles_to_mglxs_offsets_and_types_on_win32():
    cc = shutil.which("i686-w64-mingw32-gcc")
    if not cc:
        pytest.skip("i686-w64-mingw32-gcc absent - the compiled FxV2XTransport layouts NOT compared")
    checks = "\n".join(
        '_Static_assert(offsetof(ForkV2X, {0}) == offsetof(FxV2XTransport, {0}), "{0}: offset");\n'
        '_Static_assert(offsetof(ForkV2X, {0}) == {1}, "{0}: ABI offset");\n'
        '_Static_assert(__builtin_types_compatible_p(__typeof__(((ForkV2X *)0)->{0}), '
        '__typeof__(((FxV2XTransport *)0)->{0})), "{0}: type");'.format(n, 4 * i)
        for i, n in enumerate(XPORT_FIELDS))
    prog = ("#include <stddef.h>\n#include \"mgl_transport.h\"\n"
            "/* the fork's struct as gsst.c declares it, with mglx's 32-bit types (the fork's\n"
            "   unsigned long and long on Win32: the same size, alignment and convention) */\n"
            "#define FX_CALL __attribute__((__stdcall__))\n"
            "typedef struct {%s} ForkV2X;\n%s\n"
            "_Static_assert(sizeof(ForkV2X) == 44 && sizeof(FxV2XTransport) == 44, \"44 bytes\");\n"
            % (_fork_struct(), checks))
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / "layout.c"
        c.write_text(prog)
        r = subprocess.run([cc, "-std=gnu11", "-c", "-o", str(Path(d) / "layout.o"),
                            "-I", str(CR / "minigl/src"), str(c)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


# ---- the serial: every writer of the layout bumps it, nothing else touches it ---------------

WRITE = r"\s*(?:<<|>>|[-+*/|&^])?=(?!=)"
LAYOUT_WRITES = (r"cmdTransportInfo\.(?:paramMask|cullStripHdr|triPacketHdr)" + WRITE,
                 r"\bcurVertexSize" + WRITE,
                 r"\bstate\.paramIndex" + WRITE,
                 r"\w*DataList\[[^\]]*\](?:\.\w+)?" + WRITE)


def test_xport_serial_is_bumped_in_each_layout_function():
    gg = xsrc("gglide.c")
    for fn in SERIAL_SITES:
        assert xbody(gg, fn).count("_grV2XSerial++;") == 1, fn
    g = xsrc("gsst.c")
    assert re.search(r"^FxU32 _grV2XSerial;", g, re.M), "defined once, in gsst.c"
    assert re.search(r"^extern FxU32 _grV2XSerial;", xsrc("fxglide.h"), re.M)


def test_xport_serial_has_no_other_writer_and_the_layout_no_other_writer():
    gg = xsrc("gglide.c")
    spans = {fn: xspan(gg, fn) for fn in SERIAL_SITES}
    srcdir = XFORK / G2SRC
    files = sorted(p for p in srcdir.glob("*.[ch]") if not p.name.lower().startswith("xdraw2"))
    assert any(p.name == "gglide.c" for p in files)
    outside, serial = [], {}
    for p in files:
        text = fss.strip_comments(p.read_text(errors="replace"))
        uses = [m.start() for m in re.finditer(r"\b_grV2XSerial\b", text)]
        if uses:
            serial[p.name] = len(uses)
        for rx in LAYOUT_WRITES:
            for m in re.finditer(rx, text):
                if p.name == "gglide.c" and any(a <= m.start() < b for a, b in spans.values()):
                    continue
                outside.append("%s:%d %s" % (p.name, text.count("\n", 0, m.start()) + 1, m.group(0)))
    # every write of the packet layout, the vertex size or the cull/strip header sits in a
    # function that bumps the serial - a new writer must bump it too, or mglx keeps a stale header
    assert outside == [], outside
    # the serial: 3 increments in gglide.c; in gsst.c its definition and the struct's pointer;
    # its extern in fxglide.h - nothing ever resets it
    assert serial == {"gglide.c": 3, "gsst.c": 2, "fxglide.h": 1}, serial
    # the one whole-state copy (grGlideSetState) ends in _grUpdateParamIndex, so it bumps too
    gs = xbody(gg, "grGlideSetState")
    assert gs.index("gc->state = *state;") < gs.index("_grUpdateParamIndex();")
    others = [p.name for p in files
              if re.search(r"\bstate\s*=\s*\*", fss.strip_comments(p.read_text(errors="replace")))]
    assert others == ["gglide.c"], others


# ---- voodoo2-g3-xport2: the transport on the Glide 2 deployed on .243 -----------------------

def _fork_git(*args):
    rc, out = fss._git(XFORK_GIT, *args)
    assert rc == 0, ("git", args, XFORK_GIT)
    return out.decode("latin-1")


def test_xport2_adds_only_the_transport_to_the_deployed_glide():
    """The branch is the deployed pixel-exact Glide 2 (fss.V2_PIN e2706dd, cff8df2d on .243) and
    the transport, nothing else: it descends from e2706dd and from voodoo2-g3-xport's CMDFIFO rule
    (9d82302), its C, header and init changes against e2706dd are exactly XPORT2_CODE, gglide.c's
    three lines are the serial increments and sst1init.c's one the record of the mode
    sst1InitRegisters writes. Outside glide2x/cvg/glide/src and init it adds only the packet
    oracle (pktref/) and .gitignore lines - no Makefile, no asm, no Glide 3 change, so every
    build switch is e2706dd's."""
    if XFORK_GIT is None:
        pytest.skip(XFORK_WHY + " - the branch's diff against the deployed Glide NOT checked")
    for ref in (fss.V2_PIN, XPORT_REVIEW_PIN):
        if not fss.has_ref(XFORK_GIT, ref):
            pytest.skip("%s lacks %s (git -C <clone> fetch origin) - the branch's diff against "
                        "the deployed Glide NOT checked" % (XFORK_GIT, ref[:7]))
    assert fss.is_ancestor(XFORK_GIT, fss.V2_PIN, XPORT_PIN), "built on the deployed Glide"
    assert fss.is_ancestor(XFORK_GIT, XPORT_REVIEW_PIN, XPORT_PIN), "carries the CMDFIFO rule"
    names = _fork_git("diff", "--name-only", fss.V2_PIN, XPORT_PIN).split()
    assert [n for n in names if not n.startswith(PKTREF + "/")] == [".gitignore"] + sorted(XPORT2_CODE)
    assert any(n.startswith(PKTREF + "/") for n in names)
    got = {}
    for ln in _fork_git("diff", "--numstat", fss.V2_PIN, XPORT_PIN, "--", "glide2x", "glide3x",
                        "swlibs").splitlines():
        a, d, path = ln.split("\t")
        if not path.startswith(PKTREF + "/"):
            got[path] = (int(a), int(d))
    assert got == XPORT2_CODE, got

    def added(path):
        return [ln[1:].strip() for ln in _fork_git("diff", "-U0", fss.V2_PIN, XPORT_PIN, "--",
                                                    path).splitlines()
                if ln.startswith("+") and not ln.startswith("+++")]
    assert [a.split(";")[0] for a in added(G2SRC + "/gglide.c")] == ["_grV2XSerial++"] * 3
    assert [a.split(";")[0] for a in added("glide2x/cvg/init/sst1init.c")] == \
        ["sst1InitNoteCmdFifoMode(sstbase, SST_FBIINIT7_DEFAULT)"]


# Everything that packs a colour into one word: the macros, their constants, and the two
# rounding biases in _GlideRoot.pool (fxglide.h; the asm reads the biases through fxgasm.h).
PACKED_NAMES = re.compile(r"\b(?:RGBA_COMP(?:_CLAMP)?|kPack(?:Bias|Shift|Mask)[ARGB]|fBias(?:Hi|Lo))\b")
PACKED_FILES = {"fxglide.h": 16, "gaa.c": 31, "gdraw.c": 28, "gxdraw.c": 8, "gpci.c": 2,
                "fxgasm.c": 2}   # logical lines naming them at XPORT_PIN, comments blanked; no other
GENERATED = ("fxgasm.h", "fxinline.h")   # written by a build (gitignored): not sources


def _colour_form_of_lines(text):
    """For each logical line of C `text` (comments blanked, backslash continuations joined):
    (first line number, the line, +1 / -1 / 0) - +1 when the #if nesting compiles the line only
    with GLIDE_PACKED_RGB non-zero, -1 only with it zero, 0 when the colour form does not
    decide. Only '#if GLIDE_PACKED_RGB' and '#if !GLIDE_PACKED_RGB' decide (and their #elif /
    #else branches, the other way); any other condition - 'GLIDE_PACKED_RGB ||
    GLIDE_UNPACKED_PROCS' included - leaves the form open."""
    phys = text.split("\n")
    out, stack, i = [], [], 0
    while i < len(phys):
        start, line = i + 1, phys[i]
        while line.endswith("\\") and i + 1 < len(phys):
            i += 1
            line = line[:-1] + " " + phys[i]
        i += 1
        d = re.match(r"\s*#\s*(if|ifdef|ifndef|elif|else|endif)\b(.*)", line)
        if d:
            kw, cond = d.group(1), d.group(2).strip()
            if kw in ("if", "ifdef", "ifndef"):
                first = 0
                if kw == "if" and re.fullmatch(r"\(?\s*GLIDE_PACKED_RGB\s*\)?", cond):
                    first = 1
                elif kw == "if" and re.fullmatch(r"!\s*\(?\s*GLIDE_PACKED_RGB\s*\)?", cond):
                    first = -1
                stack.append([first, first])
            elif kw in ("elif", "else"):
                assert stack, (start, line)
                stack[-1][1] = -stack[-1][0]
            else:
                assert stack, (start, line)
                stack.pop()
            continue
        forms = {f for _, f in stack if f}
        assert len(forms) < 2, (start, line, "nested contradictory colour forms")
        out.append((start, line, forms.pop() if forms else 0))
    assert not stack, "unbalanced #if"
    return out


def test_xport2_shipped_colour_form_compiles_no_packed_colour_code():
    """In the shipped configuration (GLIDE_PACKED_RGB=0, Makefile.mingw since 3184842) nothing
    that packs a colour is compiled: every line that names RGBA_COMP, RGBA_COMP_CLAMP, a kPack*
    constant or the pool's fBiasHi / fBiasLo - their definitions included - is inside an
    '#if GLIDE_PACKED_RGB' branch. So the RGBA_COMP sequencing fault (fork_pktref README: the
    shipped packed form sent 0xffffff00 for 0xffff8000) cannot reach a 2c02e4c DLL. The same
    was shown on the build: every C compile of all six DLLs with '#pragma GCC poison' of these
    names succeeded and gave byte-identical DLLs (results/xport2_1223/README.md)."""
    xtext(G2SRC + "/gglide.c")    # skips loudly when there is no fork
    names = sorted(p.name for p in (XFORK / G2SRC).glob("*.[ch]") if p.name not in GENERATED)
    assert "gglide.c" in names and "fxglide.h" in names
    counts = {}
    for name in names:
        lines = _colour_form_of_lines(fss.strip_comments(xtext(G2SRC + "/" + name)))
        uses = [(n, f) for n, ln, f in lines if PACKED_NAMES.search(ln)]
        if uses:
            counts[name] = len(uses)
        assert [n for n, f in uses if f != 1] == [], (name, "named outside #if GLIDE_PACKED_RGB")
    assert counts == PACKED_FILES, counts
    # ...and the Makefile the DLLs are built with sets that form, once and unconditionally
    mk = [ln for ln in xtext(G2SRC + "/Makefile.mingw").splitlines() if not ln.lstrip().startswith("#")]
    sets = [ln for ln in mk if "GLIDE_PACKED_RGB" in ln]
    assert len(sets) == 1 and re.match(r"CDEFS \+= .*-DGLIDE_PACKED_RGB=0 ", sets[0]), sets


# ---- the built DLLs --------------------------------------------------------------------------

def _xport_out():
    # V2_OUT (build-v2.sh's own override) alone when it is set - never a silent fallback
    cands = ([Path(os.environ["V2_OUT"])] if os.environ.get("V2_OUT") else
             [CR / "voodoo2/results/xport2_1223/out", CR / "voodoo2/out"])
    why = []
    for out in cands:
        b = out / "BUILD.txt"
        if not (out / "glide2x_v2.dll").is_file() or not b.is_file():
            why.append("%s: no glide2x_v2.dll + BUILD.txt" % out)
            continue
        m = re.search(r"^tree: .* @ ([0-9a-f]{7,40}) \(([^)]*)\)(.*)$", b.read_text(errors="replace"), re.M)
        if m is None or "+uncommitted" in m.group(3):
            why.append("%s: %s" % (out, "names no fork commit" if m is None else "built from an uncommitted tree"))
            continue
        if XFORK_GIT is None or not fss.has_ref(XFORK_GIT, m.group(1)) \
                or not fss.is_ancestor(XFORK_GIT, XPORT_PIN, m.group(1)):
            why.append("%s: built from %s, not a tree containing %s" % (out, m.group(1), XPORT_PIN[:7]))
            continue
        return out
    pytest.skip("no Glide 2 build containing fxV2XGetTransport - the built DLLs NOT checked (%s); "
                "build with GLIDE_V2_TREE=<clone at %s> V2_OUT=<dir> voodoo-cleanroom/voodoo2/build-v2.sh"
                % ("; ".join(why), XPORT_BRANCH))


def _tool(name):
    t = shutil.which("i686-w64-mingw32-" + name)
    if not t:
        pytest.skip("i686-w64-mingw32-%s absent - the built DLLs NOT read" % name)
    return t


def _variants(out):
    got = [v for v in XPORT_VARIANTS if (out / (v + ".dll")).is_file()]
    assert "glide2x_v2" in got
    return got


def _exports(dll):
    od = subprocess.run([_tool("objdump"), "-p", str(dll)], capture_output=True, text=True).stdout
    names = []
    for ln in od[od.index("[Ordinal/Name Pointer] Table"):].splitlines()[1:]:
        m = re.match(r"\s*\[\s*\d+\]\s+\+base\[\s*\d+\]\s+[0-9a-f]+\s+(\S+)\s*$", ln)
        if m:
            names.append(m.group(1))
        elif names and not ln.strip():
            break
    return names


def test_xport_built_dlls_export_it_beside_every_stock_export():
    out = _xport_out()
    stock = [ln.strip() for ln in (CR / "voodoo2/tools/g2shot/exports.txt").read_text().splitlines()
             if ln.strip() and not ln.startswith("#")]
    assert len(stock) == 163
    for v in _variants(out):
        names = set(_exports(out / (v + ".dll")))
        assert "_fxV2XGetTransport@4" in names, v
        # 3dfx's 3.02.02 also exports its PCI library (pci*/pio*); the fork's build never has
        # (9b594e6 lacks the same 31). Every Glide export must be there.
        missing = [n for n in stock if n not in names]
        assert all(re.match(r"_{1,2}p(?:ci|io)[A-Z]\w*@\d+$", n) for n in missing), (v, missing)
        assert len(missing) <= 31, (v, missing)
        b = (out / (v + ".dll")).read_bytes()
        # the getter's switch; the two CMDFIFO switches init/util.c reads and records the mode of
        assert b"FX_V2_CMD_TRANSPORT\0" in b and b"SSTV2_CMDFIFO_NOHOLES\0" in b, v
        assert b"SSTV2_CMDFIFO_DIRECT\0" in b, v


def _disasm(full):
    dis = subprocess.run([_tool("objdump"), "-d", str(full)], capture_output=True, text=True).stdout
    fns, cur = {}, None
    for ln in dis.splitlines():
        m = re.match(r"^([0-9a-f]+) <(.+)>:$", ln)
        if m:
            cur = m.group(2)
            fns[cur] = []
        elif cur and ln.count("\t") >= 2:
            fns[cur].append(re.sub(r"\s+", " ", ln.split("\t", 2)[2]).strip())
    return fns


def _disasm_at(full, fn):
    """[(address, instruction)] of one function, the instruction as _disasm gives it"""
    dis = subprocess.run([_tool("objdump"), "-d", str(full)], capture_output=True, text=True).stdout
    out, on = [], False
    for ln in dis.splitlines():
        m = re.match(r"^([0-9a-f]+) <(.+)>:$", ln)
        if m:
            on = m.group(2) == fn
        elif on and ln.count("\t") >= 2:
            out.append((int(ln.split(":", 1)[0], 16), re.sub(r"\s+", " ", ln.split("\t", 2)[2]).strip()))
    assert out, (full, fn, "not in the image")
    return out


def _jump_target(insn):
    m = re.match(r"j\w+ ([0-9a-f]+) <", insn)
    assert m, insn
    return int(m.group(1), 16)


def _check_built_cmdfifo_rule(full, v):
    """the built getter refuses unless sst1InitCmdFifoMode answers 0x300 - the jump taken
    otherwise is the one `abiWanted != 1` takes, into an exit that returns NULL - and the record
    keeps fbiInit7 bits 8-10 (0x700) of what sst1InitRegisters and the CMDFIFO code wrote"""
    get = _disasm_at(full, "_fxV2XGetTransport@4")
    ins = [i for _a, i in get]
    calls = [k for k, i in enumerate(ins) if re.match(r"call [0-9a-f]+ <_sst1InitCmdFifoMode>$", i)]
    assert len(calls) == 1, (v, "one sst1InitCmdFifoMode call in the getter", calls)
    k = calls[0]
    assert ins[k + 1] == "cmp $0x300,%eax" and ins[k + 2].startswith("jne "), (v, ins[k:k + 3])
    abi = [n for n, i in enumerate(ins) if re.match(r"cmpl \$0x1,0x[0-9a-f]+\(%esp\)$", i)]
    assert len(abi) == 1 and ins[abi[0] + 1].startswith("jne "), (v, "abiWanted != 1", abi)
    null = _jump_target(ins[k + 2])
    assert null == _jump_target(ins[abi[0] + 1]), (v, "the mode rule and the ABI rule exit alike")
    tail = [i for a, i in get if a >= null]
    end = next(n for n, i in enumerate(tail) if i.startswith("ret"))
    xor = [n for n, i in enumerate(tail[:end]) if i == "xor %eax,%eax"]
    assert xor and tail[end] == "ret $0x4", (v, tail[:end + 1])
    assert not any(re.search(r",%eax$|,%ax$|,%al$", i) for i in tail[xor[-1] + 1:end]), (v, tail[:end + 1])
    note = [i for _a, i in _disasm_at(full, "_sst1InitNoteCmdFifoMode")]
    assert any(re.match(r"and \$0x700,%e\w\w$", i) for i in note), (v, "bits 8-10 kept", note)
    regs = [i for _a, i in _disasm_at(full, "_sst1InitRegisters@4")]
    assert sum(bool(re.match(r"call [0-9a-f]+ <_sst1InitNoteCmdFifoMode>$", i)) for i in regs) == 1, \
        (v, "sst1InitRegisters records its reset value")


def _symbols(full):
    nm = subprocess.run([_tool("nm"), str(full)], capture_output=True, text=True).stdout
    return {s: int(a, 16) for a, _t, s in (ln.split(None, 2) for ln in nm.splitlines()
                                            if len(ln.split()) == 3)}


def _pe_cstr(full, va):
    """the NUL-terminated string at virtual address va of a PE32 image"""
    b = Path(full).read_bytes()
    pe = struct.unpack_from("<I", b, 0x3c)[0]
    nsec, optsize = struct.unpack_from("<H", b, pe + 6)[0], struct.unpack_from("<H", b, pe + 20)[0]
    base = struct.unpack_from("<I", b, pe + 24 + 28)[0]
    sec = pe + 24 + optsize
    for k in range(nsec):
        vsize, vaddr, rawsize, rawptr = struct.unpack_from("<IIII", b, sec + 40 * k + 8)
        if vaddr <= va - base < vaddr + max(vsize, rawsize):
            off = rawptr + (va - base - vaddr)
            return b[off:b.index(b"\0", off)].decode("latin-1")
    raise AssertionError("va %#x in no section" % va)


def _hexes(line):
    return [int(x, 16) for x in re.findall(r"0x([0-9a-f]+)", line)]


def test_xport_built_function_reads_its_switch_checks_the_cmdfifo_mode_and_fills_the_abi():
    out = _xport_out()
    for v in _variants(out):
        full = out / (v + ".dll.full")
        assert full.is_file(), full
        fns, syms = _disasm(full), _symbols(full)
        get = fns["_fxV2XGetTransport@4"]
        rets = [i for i in get if i.startswith("ret")]
        assert rets and all(r == "ret $0x4" for r in rets), (v, rets)          # stdcall, 4 bytes
        # one environment read, its own switch: the CMDFIFO switches are read where the CMDFIFO
        # is programmed (a89b5f1..12399ea read SSTV2_CMDFIFO_NOHOLES here too)
        calls = [k for k, i in enumerate(get) if i.endswith("<_sst1InitGetenv@4>")]
        assert len(calls) == 1, (v, "one sst1InitGetenv read")
        names = set()
        for k in calls:
            arg = [m for m in (re.match(r"movl \$0x([0-9a-f]+),\(%esp\)$", i) for i in get[max(0, k - 4):k])
                   if m]
            assert arg, (v, get[max(0, k - 4):k])
            names.add(_pe_cstr(full, int(arg[-1].group(1), 16)))
        assert names == {"FX_V2_CMD_TRANSPORT"}, (v, names)
        _check_built_cmdfifo_rule(full, v)
        t = [int(m.group(1), 16) for m in (re.match(r"mov \$0x([0-9a-f]+),%eax$", i) for i in get) if m]
        assert len(t) == 1, (v, "returns one static struct")
        t = t[0]
        imm = {}
        for i in get:
            m = re.match(r"movl \$0x([0-9a-f]+),0x([0-9a-f]+)$", i)
            if m and 0 <= int(m.group(2), 16) - t < 44:
                imm[int(m.group(2), 16) - t] = int(m.group(1), 16)
        assert imm.get(0x00) == 1 and imm.get(0x04) == 44, (v, imm)
        assert imm.get(0x20) == XPORT_VARIANTS[v], (v, "flags", imm.get(0x20))
        assert imm.get(0x1c) == syms["__grV2XSerial"], (v, "stateSerial")
        assert imm.get(0x24) == syms["__grV2XMakeRoom@4"], (v, "makeRoom")
        assert imm.get(0x28) == syms["__grV2XForget@0"], (v, "forget")
        assert 0x18 in imm, (v, "vertexBytes")
        regs = {o for o in (0x08, 0x0c, 0x10, 0x14)
                if any(re.match(r"mov %e[a-d]x|mov %e[sd]i|mov %ebp", i) and ("0x%x" % (t + o)) in i
                       for i in get)}
        assert regs == {0x08, 0x0c, 0x10, 0x14}, (v, "the four gc field pointers", regs)


def test_xport_built_helpers_and_serial_sites():
    out = _xport_out()
    for v in _variants(out):
        full = out / (v + ".dll.full")
        fns, syms = _disasm(full), _symbols(full)
        mr = fns["__grV2XMakeRoom@4"]
        assert [i for i in mr if i.startswith("ret")] and all(i == "ret $0x4" for i in mr if i.startswith("ret"))
        assert sum(i.endswith("<__FifoMakeRoom@12>") for i in mr) == 1, (v, mr)
        fg = [i for i in fns["__grV2XForget@0"] if not i.startswith(("lea ", "nop", "xchg"))]
        if XPORT_VARIANTS[v]:
            assert fg[:2] == ["movl $0x0,0x%x" % syms["_v2tc_gc"], "ret"], (v, fg[:3])
        else:
            assert fg[0] == "ret", (v, fg[:3])
        ser = "0x%x" % syms["__grV2XSerial"]
        refs = {fn: [i for i in body if ser in i] for fn, body in fns.items()}
        refs = {fn: r for fn, r in refs.items() if r and fn != "_fxV2XGetTransport@4"}
        need = {"__grUpdateParamIndex@0", "__grRebuildDataList@0",
                "__grUpdateTriPacketHdr" if "__grUpdateTriPacketHdr" in fns else "_grCullMode@4"}
        allowed = {"__grUpdateParamIndex@0", "__grRebuildDataList@0", "__grUpdateTriPacketHdr",
                   "_grCullMode@4"}
        assert need <= set(refs) <= allowed, (v, sorted(refs))
        for fn, r in refs.items():
            assert any(re.match(r"(?:mov %e\w\w,|incl |addl \$0x1,)" + ser + "$", i) for i in r), (v, fn, r)


def test_xport_built_dlls_pass_the_p54c_audit():
    out = _xport_out()
    for v in _variants(out):
        audit = (out / (v + ".dll.audit")).read_text().split("\n")
        assert all(re.search(r"<(_check_feature|_mark_section_writable|__GetPEImageBase)>", ln)
                   for ln in audit if ln.strip()), (v, audit)


# --- fork_pktref: the fork's host packet oracle (glide2x/cvg/glide/pktref, GPL, fork side) ---
# It links the fork's own gglide.c, gxdraw.c and gdraw.c, FIFO in memory; mglx's agents run it
# as a black box (input/output in its README). Pinned like the transport above. Since 2c02e4c it
# builds the shipped colour form (GLIDE_PACKED_RGB=0) by default and checks examples/*.out; the
# packed form 12399ea recorded is kept as examples/*.packed.out, checked when build.sh's one
# colour define is set to 1. Every layout line ends with serial=+N, and the oracle exits 3 when
# the layout changed and the transport's state serial did not.

PKTREF_PIN = "bd0cd78728e2d8a01acef63f46b37ec024f234ce"   # 2c02e4c + setstate (grGlideSetState)
PKTREF = "glide2x/cvg/glide/pktref"
PKTREF_EXAMPLES = ("colour", "cull", "params", "serial", "setstate", "split")


def _pktref_tree():
    """(tree, why) - a tree holding fork_pktref at PKTREF_PIN or later"""
    if XFORK_GIT is None:
        return None, XFORK_WHY
    if not fss.has_ref(XFORK_GIT, PKTREF_PIN):
        return None, ("%s lacks the fork_pktref commit %s (git -C <clone> fetch origin %s)"
                      % (XFORK_GIT, PKTREF_PIN[:7], XPORT_BRANCH))
    if fss.is_ancestor(XFORK_GIT, PKTREF_PIN, "HEAD"):
        return XFORK_GIT, None
    dest = CR / "build" / ("v2fork-" + PKTREF_PIN[:12])
    return fss.export_tree(XFORK_GIT, PKTREF_PIN, dest, fss.V2_EXPORT_PATHS), None


def _pktref_or_skip(what):
    tree, why = _pktref_tree()
    if tree is None:
        pytest.skip(why + " - fork_pktref (the fork's packet oracle): " + what + " NOT checked")
    return tree


def _pktref_shadow(tree, root, packed=False, drop=None):
    """A tree at `root` that build.sh takes for the fork's: links to `tree`'s files, and two
    optional changes made in copies - the fork's own files are never written: build.sh's one
    colour define set to GLIDE_PACKED_RGB=1 (`packed`), and gglide.c without its one line that
    contains `drop`. Returns the shadow's build.sh."""
    g = root / "glide2x/cvg/glide"
    (g / "src").mkdir(parents=True)
    (g / "pktref").mkdir()
    for f in (tree / G2SRC).iterdir():
        (g / "src" / f.name).symlink_to(f)
    for sub in ("incsrc", "init"):
        (root / "glide2x/cvg" / sub).symlink_to(tree / "glide2x/cvg" / sub)
    (root / "swlibs").symlink_to(tree / "swlibs")
    for f in ("fork_pktref.c", "examples"):
        (g / "pktref" / f).symlink_to(tree / PKTREF / f)
    b = (tree / PKTREF / "build.sh").read_text()
    if packed:
        assert b.count("-DGLIDE_PACKED_RGB=0") == 1
        b = b.replace("-DGLIDE_PACKED_RGB=0", "-DGLIDE_PACKED_RGB=1")
    (g / "pktref/build.sh").write_text(b)
    if drop is not None:
        lines = (tree / G2SRC / "gglide.c").read_bytes().split(b"\n")
        hit = [k for k, ln in enumerate(lines) if drop.encode() in ln]
        assert len(hit) == 1, (drop, hit)
        del lines[hit[0]]
        (g / "src/gglide.c").unlink()
        (g / "src/gglide.c").write_bytes(b"\n".join(lines))
    return g / "pktref/build.sh"


def _pktref_check(build_sh, out):
    if shutil.which("gcc") is None:
        pytest.skip("no host gcc - fork_pktref (the fork's packet oracle) NOT built, NOT checked")
    r = subprocess.run(["sh", str(build_sh), "check", str(out)], capture_output=True, text=True,
                       timeout=600)
    return r.returncode, r.stdout.splitlines(), r.stdout + r.stderr


def test_pktref_oracle_builds_and_reproduces_its_recorded_examples(tmp_path):
    """build.sh check: both host builds, every examples/*.txt against its recorded output - by
    default in the shipped colour form, the one define in build.sh's DEFS"""
    tree = _pktref_or_skip("built, recorded examples")
    examples = sorted(p.stem for p in (tree / PKTREF / "examples").glob("*.txt"))
    assert tuple(examples) == PKTREF_EXAMPLES, examples
    b = (tree / PKTREF / "build.sh").read_text()
    assert b.count("GLIDE_PACKED_RGB=") == 1 and "-DGLIDE_PACKED_RGB=0 " in b
    rc, lines, text = _pktref_check(tree / PKTREF / "build.sh", tmp_path)
    assert rc == 0, text[-3000:]
    assert "colour: unpacked (examples/*.out, examples/*.seq.out)" in lines, text[-1000:]
    assert ("check: %d match, 0 differ" % (2 * len(examples))) in lines, text[-1000:]


def test_pktref_packed_form_still_reproduces_its_records(tmp_path):
    """build.sh with its colour define at 1 builds the packed form (fork 9b594e6 and earlier,
    and 12399ea's recordings) and checks examples/*.packed.out and *.packed.seq.out: the
    recorded packed packets are what the merged tree still computes in that form."""
    tree = _pktref_or_skip("the packed form")
    rc, lines, text = _pktref_check(_pktref_shadow(tree, tmp_path / "t", packed=True), tmp_path / "o")
    assert rc == 0, text[-3000:]
    assert "colour: packed (examples/*.packed.out, examples/*.packed.seq.out)" in lines, text[-1000:]
    assert ("check: %d match, 0 differ" % (2 * len(PKTREF_EXAMPLES))) in lines, text[-1000:]


def _words(path):
    return [ln[5:] for ln in path.read_text().split("\n") if ln.startswith("word ")]


def _layouts(path):
    return [dict(kv.split("=", 1) for kv in ln.split()[1:])
            for ln in path.read_text().split("\n") if ln.startswith("layout ")]


def test_pktref_records_the_shipped_unpacked_colour_and_keeps_the_packed_record():
    """(255, 128, 0, 255), shipped form: R, G, B and A are four words, each the application's
    float - 0x437f0000 0x43000000 0x00000000 0x437f0000 - after the vertex's x and y; the
    parameter mask has no packed-colour bit (28) and a vertex is 8 words. Nothing packs, so the
    sequenced build's output is the shipped one's, byte for byte. The packed record stays: its
    unsequenced RGBA_COMP gave the shipped packed code G and B out of R's sum - 0xffffff00; each
    component from its own sum is A<<24|R<<16|G<<8|B = 0xffff8000. A fork that changes either
    fails the build-and-check tests above until the outputs are recorded again, and then this."""
    tree = _pktref_or_skip("the recorded colours")
    ex = tree / PKTREF / "examples"
    assert "v 10 10 r=255 g=128 b=0 a=255 ooz=1000 oow=1" in (ex / "colour.txt").read_text()
    assert (ex / "colour.out").read_bytes() == (ex / "colour.seq.out").read_bytes()
    w = _words(ex / "colour.out")
    v0 = ["0x41200000", "0x41200000", "0x437f0000", "0x43000000", "0x00000000", "0x437f0000"]
    hits = [k for k in range(len(w)) if w[k:k + len(v0)] == v0]
    assert len(hits) == 2 and all(w[k - 1].startswith("0x02") for k in hits), hits  # after each header
    assert "0xffffff00" not in w and "0xffff8000" not in w
    (lay,) = _layouts(ex / "colour.out")
    assert int(lay["paramMask"], 16) == 0x3c00 and not int(lay["cullStripHdr"], 16) & 1 << 28
    assert lay["vertexBytes"] == "32"                          # x, y, R, G, B, A, 1/z, 1/w
    packed, pseq = _words(ex / "colour.packed.out"), _words(ex / "colour.packed.seq.out")
    assert packed.count("0xffffff00") == 2 and "0xffff8000" not in packed
    assert pseq.count("0xffff8000") == 2 and "0xffffff00" not in pseq
    (play,) = _layouts(ex / "colour.packed.out")
    assert int(play["paramMask"], 16) == 0x10003c00 and play["vertexBytes"] == "20"
    readme = (tree / PKTREF / "README.md").read_text()
    assert "0x437f0000, 0x43000000, 0x00000000, 0x437f0000" in readme
    assert "0xffffff00" in readme and "0xffff8000" in readme


def test_pktref_serial_moves_with_every_layout_change():
    """examples/serial.txt: every state directive moves the transport's state serial by 2
    (_grRebuildDataList, then _grUpdateTriPacketHdr), every grCullMode by 1, in both colour forms;
    a grCullMode layout equals the full rebuild's at the same cull mode. A client that re-reads
    the headers when the serial moved therefore always sees Glide's."""
    tree = _pktref_or_skip("the state serial")
    ex = tree / PKTREF / "examples"
    dirs = [ln.split()[0] for ln in (ex / "serial.txt").read_text().split("\n")
            if ln.split() and ln.split()[0] in ("state", "cull")]
    assert dirs.count("cull") >= 3 and dirs.count("state") >= 3, dirs
    for out in ("serial.out", "serial.seq.out", "serial.packed.out", "serial.packed.seq.out"):
        lays = _layouts(ex / out)
        assert [x["serial"] for x in lays] == ["+2" if d == "state" else "+1" for d in dirs], out
    lays = _layouts(ex / "serial.out")
    same = lambda a, b: {k: v for k, v in a.items() if k != "serial"} == \
        {k: v for k, v in b.items() if k != "serial"}
    assert dirs[:3] == ["state", "cull", "state"] and same(lays[1], lays[2])  # cull=negative twice
    for name in PKTREF_EXAMPLES:     # every layout line of every recording says how far it moved
        for out in (name + ".out", name + ".packed.out"):
            assert all(re.fullmatch(r"\+[123]", x.get("serial", "")) for x in _layouts(ex / out)), out


def test_pktref_setstate_runs_update_param_index_and_moves_the_serial_by_three():
    """examples/setstate.txt (review 2026-12-23, R1 7): grGlideSetState recomputes the parameter set
    in _grUpdateParamIndex - the path grHints(STWHINT) and _grValidateState take - and every
    setstate line moves the serial by 3 (_grUpdateParamIndex, _grRebuildDataList,
    _grUpdateTriPacketHdr), the same state twice included; the hint adds W0 to the same state."""
    tree = _pktref_or_skip("the setstate route")
    ex = tree / PKTREF / "examples"
    dirs = [ln.split()[0] for ln in (ex / "setstate.txt").read_text().split("\n")
            if ln.split() and ln.split()[0] in ("setstate", "cull", "state")]
    assert dirs.count("setstate") >= 5 and "state" not in dirs, dirs
    for out in ("setstate.out", "setstate.seq.out", "setstate.packed.out", "setstate.packed.seq.out"):
        lays = _layouts(ex / out)
        assert [x["serial"] for x in lays] == ["+3" if d == "setstate" else "+1" for d in dirs], out
    lays = _layouts(ex / "setstate.out")
    assert [x["paramIndex"] for x in lays[:5]] == ["0x05", "0x05", "0x0b", "0x2b", "0x3b"]
    assert lays[0] == lays[1]                              # the same state again: only the serial
    assert int(lays[4]["vertexBytes"]) == int(lays[3]["vertexBytes"]) + 4   # hints=2: + W0
    assert (ex / "setstate.out").read_text().count("setstate words=") == dirs.count("setstate")


def test_pktref_records_catch_update_param_index_without_its_bump(tmp_path):
    """A copy of gglide.c without _grUpdateParamIndex's increment: the exit-3 check cannot see it
    (the next two bumps move the serial before any field changes), the setstate recordings can"""
    tree = _pktref_or_skip("the _grUpdateParamIndex bump")
    sh = _pktref_shadow(tree, tmp_path / "t", drop="the parameter set may differ")
    rc, lines, text = _pktref_check(sh, tmp_path / "o")
    assert rc == 1, text[-3000:]
    assert ("check: %d match, 2 differ" % (2 * len(PKTREF_EXAMPLES) - 2)) in lines, text[-1000:]
    assert [ln for ln in lines if ln.startswith("DIFFERS")] == [
        "DIFFERS: fork_pktref < setstate.txt vs setstate.out",
        "DIFFERS: fork_pktref_seq < setstate.txt vs setstate.seq.out"], text[-1000:]


def test_pktref_catches_a_layout_change_without_a_serial_bump(tmp_path):
    """The oracle's own check, run: gglide.c without _grUpdateTriPacketHdr's increment (a copy;
    the fork is not written) - the first grCullMode then changes cullStripHdr and leaves the
    serial where it was, and fork_pktref stops there with exit 3 and says so."""
    tree = _pktref_or_skip("the serial check")
    sh = _pktref_shadow(tree, tmp_path / "t", drop="paramMask and the headers rewritten")
    if shutil.which("gcc") is None:
        pytest.skip("no host gcc - fork_pktref's serial check NOT run")
    r = subprocess.run(["sh", str(sh), "native", str(tmp_path / "o")], capture_output=True,
                       text=True, timeout=600)
    assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    with open(tree / PKTREF / "examples/serial.txt") as f:
        r = subprocess.run([str(tmp_path / "o/fork_pktref")], stdin=f, capture_output=True,
                           text=True, timeout=60)
    assert r.returncode == 3, (r.returncode, r.stdout[-1000:], r.stderr[-1000:])
    assert "!!! cullStripHdr changed 0x02003c03 -> 0x01803c03 and the state serial did not move" \
        in r.stderr, r.stderr[-1000:]
