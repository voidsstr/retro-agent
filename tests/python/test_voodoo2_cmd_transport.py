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
