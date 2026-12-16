"""Our h5 Glide's on-screen statistics overlay, FX_GLIDE_OSD (fork
voidsstr/retro3dfx-glide, branch retro3dfx-osd, from 104fa84; clean-room lane).

The decisions live in glide3x/h5/glide3/src/gosd.h (and the capability table
in gcaps.h) and are proven by tests/native/test_h5_glide_osd.c, which renders
the overlay's rectangles into a buffer. This file pins the rest - the DLL glue
gosd.c and the five files the branch touches:

  (a) tests/native/gosd_pin.h / gcaps_pin.h are byte-identical to the fork's
      gosd.h / gcaps.h, so the native test checks the code the DLL compiles;
  (b) OFF IS THE OLD CODE: every line the branch adds to an existing 104fa84
      source carries the marker `[retro3dfx OSD]`; deleting the marked lines
      gives 104fa84's file back byte for byte; every marked statement is a
      hook guarded by a global that FX_GLIDE_OSD unset leaves 0
      (`if (_grOsdMode) _grOsd...(...);`, `GR_OSD_TRI(gc);`) - except
      `_grOsdEnv();`, the one environment read at Glide's init;
  (c) every hook is where it must be: the swap hook after the game's last
      draw (after 3dfx's own logo plug) and before the swap-pending wait and
      the swap command; the triangle count BEFORE TRISETUP (so the C setup
      keeps its tail call) and only in the C triangle setup (the asm setup
      counts every triangle already); the open at the end of a successful
      grSstWinOpenExt; the close at the top of grSstWinClose;
  (d) the switches are read through GETENV (hwcGetenv: environment, HKCU,
      HKLM glide key - the Control Panel's Glide-row store), the log path with
      the process environment only;
  (e) the overlay never touches the LFB, never writes the game's software state
      (gc->state) and never calls a Glide state entry point: it queues its own
      register writes and triangles, and puts back every register it set, from
      Glide's own shadow of it;
  (f) anti-aliasing refuses the session before anything is drawn; the hotkey
      reads BOTH GetAsyncKeyState bits (a press and release between two swaps
      - the agent's UIKEY - sets only the low one) and the session open primes
      it, so a press from before the session is not one;
  (g) nothing new is imported: QueryPerformanceCounter/Frequency and WriteFile
      come through GetProcAddress;
  (h) the capability markers are ONE NUL-led blob in gcaps.h (no marker
      literal anywhere in the h5 sources starts without its own NUL), are
      referenced (logged) by gosd.c so they stay in the image, and match what
      gosd.c's parsers read; and in every BUILT DLL that carries them, each is
      a whole NUL-delimited C string that the 3dfx Control Panel's own scanner
      (ctl_logic.h ctl_caps_collect) collects - 7889f81's builds failed this:
      the linker put FX_GLIDE_OSD=0 right after a pointer table;
  (i) the docs name the switches, and the hardware plan judges the panel from
      the engine's own screenshot, not from a GDI capture.

Reads the fork clone under voodoo-cleanroom/build/ (gitignored; the main
tree's when a worktree has none) and SKIPS loudly when no clone carries gosd.h
or git cannot show 104fa84.

ON THE INTEGRATION (branch retro3dfx-094g, 2026-12-16: this branch merged with
the AA filters and the asm track - tests/python/h5_glide_integration.py) the
same rules hold with one reference changed: deleting the OSD's marked lines AND
the AA filters' gives back the asm track's tip b11235b (104fa84 + TLS64-GUARD +
PARTIALROW-4BIT + CPU-PATH + LFB-DSTALIGN, none of it marked line by line), the
Makefile gains
every track's objects, and gcaps.h is the build's ONE table: its header, the
overlay's group in order, then the other tracks' groups (checked with their own
parsers by test_h5_glide_094g.py / native/test_h5_glide_094g.c).
"""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h5_glide_integration as INTEG  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CRS = (ROOT / "voodoo-cleanroom", Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom"))
SRC = "glide3x/h5/glide3/src"
BASE = "104fa84"
MARK = "[retro3dfx OSD]"
PINS = {"gosd.h": ROOT / "tests/native/gosd_pin.h", "gcaps.h": ROOT / "tests/native/gcaps_pin.h"}
CC = shutil.which("gcc") or shutil.which("cc")

CLONE = next((p / "build/retro3dfx-glide" for p in CRS
              if (p / "build/retro3dfx-glide" / SRC / "gosd.h").is_file()), None)

EDITED = ["fxglide.h", "gdraw.c", "gglide.c", "gpci.c", "gsst.c"]

# every hook: (file, the exact code before the marker, the function it must sit in)
HOOKS = [
    ("gglide.c", "if (_grOsdMode) _grOsdSwap();", "grBufferSwap"),
    ("gdraw.c", "GR_OSD_TRI(gc);", "grDrawTriangle"),
    ("gsst.c", "if (_grOsdMode) _grOsdOpen(gc);", "grSstWinOpenExt"),
    ("gsst.c", "if (_grOsdMode) _grOsdClose(gc);", "grSstWinClose"),
    ("gpci.c", "_grOsdEnv();", "_GlideInitEnvironment"),
]
DECLS = [
    re.compile(r"/\* FX_GLIDE_OSD: .*\*/"),
    re.compile(r"extern FxU32 _grOsd(Mode|TriCount);"),
    re.compile(r"void _grOsd(Env|Swap)\(void\);"),
    re.compile(r"void _grOsd(Open|Close)\(GrGC \*gc\);"),
    re.compile(r"#if GLIDE_USE_C_TRISETUP"),
    re.compile(r"#define GR_OSD_TRI\(__gc\) do \{ if \(_grOsdTriCount\) \(__gc\)->stats\.trisProcessed\+\+; "
               r"\} while \(0\)"),
    re.compile(r"#else"),
    re.compile(r"#define GR_OSD_TRI\(__gc\)"),
    re.compile(r"#endif"),
]
FUNC_RE = re.compile(r"^(?:GR_\w*ENTRY\((\w+)|static \w+\s+(_gr\w+)\s*\(|(_gr\w+)\s*\(|"
                     r"(_GlideInitEnvironment)\(|DllMain\(|(\w+)\(GrGC)")


def need_clone():
    if CLONE is None:
        pytest.skip("no retro3dfx-glide clone carrying gosd.h (fork branch retro3dfx-osd) - "
                    "the FX_GLIDE_OSD hooks were NOT checked")


def integration():
    """the clone is the 094g integration (every Glide track merged), not this branch"""
    return INTEG.is_integration(CLONE)


def reference():
    """the commit the marked lines are taken off against: 104fa84 on this branch,
    the asm track's tip on the integration (its changes are not marked line by line)"""
    return INTEG.UNMARKED_TIP if integration() else BASE


def base(rel):
    ref = reference()
    r = subprocess.run(["git", "-C", str(CLONE), "show", f"{ref}:{rel}"], capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"git cannot show {ref}:{rel} in {CLONE} - the off path was NOT checked")
    return r.stdout.decode("latin-1")


def unmarked(text):
    """the file without the OSD's marked lines (and, on the integration, the AA filters')"""
    lines = [l for l in text.split("\n") if MARK not in l]
    kept = "\n".join(lines)
    return INTEG.strip_track_lines(kept) if integration() else kept


def now(rel):
    return (CLONE / rel).read_text(encoding="latin-1")


def code_only(text):
    """the C text without its comments"""
    return re.sub(r"/\*.*?\*/", " ", text, flags=re.S)


def enclosing(lines, i):
    """the function a line sits in: the nearest definition above it"""
    for j in range(i, -1, -1):
        m = FUNC_RE.match(lines[j])
        if m:
            name = next((g for g in m.groups() if g), None)
            if name is None and lines[j].startswith("DllMain("):
                name = "DllMain"
            return name
    return None


def marked_code(line):
    """a marked line's code: everything before its marker comment"""
    return re.sub(r"\s*/\*\s*\[retro3dfx OSD\].*$", "", line).rstrip()


# ---- (a) the pins ----------------------------------------------------------------
@pytest.mark.parametrize("name", sorted(PINS))
def test_the_pin_exists(name):
    assert PINS[name].is_file(), f"{PINS[name]} is missing"


@pytest.mark.parametrize("name", sorted(PINS))
def test_pinned_header_is_the_source(name):
    need_clone()
    assert PINS[name].read_bytes() == (CLONE / SRC / name).read_bytes(), (
        f"{PINS[name].name} differs from the fork's {name} - copy it over")


# ---- (b) off is 104fa84 -----------------------------------------------------------
@pytest.mark.parametrize("name", EDITED)
def test_off_is_104fa84_line_for_line(name):
    need_clone()
    rel = f"{SRC}/{name}"
    new, old = now(rel), base(rel)
    lines = new.split("\n")
    assert unmarked(new) == old, f"{name}: outside the marked lines it is not {reference()}'s file"
    marked = [l for l in lines if MARK in l]
    assert marked, f"{name}: no marked line - the hook is missing"
    for l in marked:
        code = marked_code(l)
        if name == "fxglide.h":
            assert any(p.fullmatch(code) for p in DECLS), f"{name}: not a declaration: {l!r}"
        else:
            assert code.strip() in {h[1] for h in HOOKS if h[0] == name}, (
                f"{name}: a marked line that is not one of the hooks: {l!r}")


def test_the_makefile_adds_one_object():
    need_clone()
    rel = f"{SRC}/Makefile.mingw"
    old, new = base(rel).split("\n"), now(rel).split("\n")
    added = [l for l in new if l not in old]
    # on the integration every track adds its own; gosd.o is this branch's one
    want = INTEG.all_track_objects() if integration() else ["\tgosd.o \\"]
    assert added == want, added
    assert "\tgosd.o \\" in added
    assert [l for l in new if l not in want] == old


def test_nothing_else_in_the_tree_changed():
    """the branch is the overlay: gosd.[ch], gcaps.h and the marked hooks"""
    need_clone()
    r = subprocess.run(["git", "-C", str(CLONE), "diff", "--name-only", BASE, "--", "glide3x", "swlibs"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("git diff failed - the change set was NOT checked")
    changed = set(r.stdout.split())
    r2 = subprocess.run(["git", "-C", str(CLONE), "ls-files", "--others", "--exclude-standard",
                         "--", f"{SRC}/gosd.c", f"{SRC}/gosd.h", f"{SRC}/gcaps.h"],
                        capture_output=True, text=True)
    changed |= set(r2.stdout.split())
    allowed = {f"{SRC}/{n}" for n in EDITED + ["Makefile.mingw", "gosd.c", "gosd.h", "gcaps.h"]}
    if integration():                   # and every other track's files, nothing else
        allowed |= INTEG.all_track_files()
    assert changed <= allowed, sorted(changed - allowed)
    assert {f"{SRC}/gosd.c", f"{SRC}/gosd.h", f"{SRC}/gcaps.h"} <= changed | {
        f for f in allowed if (CLONE / f).is_file()}


# ---- (c) the hooks -----------------------------------------------------------------
@pytest.mark.parametrize("hook", HOOKS, ids=[f"{h[0]}:{h[2]}" for h in HOOKS])
def test_every_hook_is_where_it_must_be(hook):
    need_clone()
    name, call, where = hook
    lines = now(f"{SRC}/{name}").split("\n")
    hits = [i for i, l in enumerate(lines) if MARK in l and marked_code(l).strip() == call]
    assert len(hits) == 1, f"{name}: {call!r} found {len(hits)}x, want 1"
    assert enclosing(lines, hits[0]) == where, f"{name}: {call!r} sits in {enclosing(lines, hits[0])}"


def test_the_swap_hook_comes_after_the_last_draw_and_before_the_swap():
    need_clone()
    text = now(f"{SRC}/gglide.c")
    body = text[text.index("GR_ENTRY(grBufferSwap, void, (FxU32 swapInterval))"):
                text.index("} /* grBufferSwap */")]
    hook = body.index("if (_grOsdMode) _grOsdSwap();")
    # every chip is selected, the logo plug is drawn, then the overlay
    assert body.index("_grChipMask( SST_CHIP_MASK_ALL_CHIPS );") < hook
    assert body.index("_grShamelessPlug();") < hook
    # windowed Glide has already returned
    assert body.index("_grFlipWindowSurface();") < hook
    # before the swap-pending wait, the buffer rotation and the swap command
    assert hook < body.index("while(_grBufferNumPending()")
    assert hook < body.index("REG_GROUP_SET(hw, swapbufferCMD, swapInterval);")
    assert hook < body.index("*bufPtrs[i] = curBufIndex;")


def test_the_triangle_count_precedes_trisetup_in_the_c_path_only():
    need_clone()
    lines = now(f"{SRC}/gdraw.c").split("\n")
    i = next(k for k, l in enumerate(lines) if MARK in l)
    assert lines[i + 1].strip() == "TRISETUP(a, b, c);", "counted before the setup (tail call kept)"
    # inside the GLIDE_USE_C_TRISETUP || GLIDE_DEBUG branch of grDrawTriangle
    above = "\n".join(lines[:i])
    assert above.rindex("#if GLIDE_USE_C_TRISETUP || GLIDE_DEBUG") > above.rindex("GR_ENTRY(grDrawTriangle")
    # the macro counts only with the C setup: the asm setup counts already (xdraw2.asm STATS)
    h = now(f"{SRC}/fxglide.h")
    m = re.search(r"#if GLIDE_USE_C_TRISETUP[^\n]*\n#define GR_OSD_TRI\(__gc\) ([^\n]*)\n#else[^\n]*\n"
                  r"#define GR_OSD_TRI\(__gc\)( /\*[^\n]*)?\n#endif", h)
    assert m, "GR_OSD_TRI: counts with the C triangle setup, nothing otherwise"
    # one statement, braced: an unbraced `if` in a macro takes the next `else`
    assert re.fullmatch(r"do \{ if \(_grOsdTriCount\) \(__gc\)->stats\.trisProcessed\+\+; \} while \(0\)"
                        r"( /\*.*\*/)?", m.group(1)), m.group(1)
    assert "%define STATS 1" in now(f"{SRC}/xdraw2.asm"), "the asm setup no longer counts triangles"


def test_open_hook_is_on_the_success_path_and_close_hook_first():
    need_clone()
    text = now(f"{SRC}/gsst.c")
    open_body = text[text.index("GR_EXT_ENTRY(grSstWinOpenExt"):text.index("} /* grSstWinOpenExt */")]
    hook = open_body.index("if (_grOsdMode) _grOsdOpen(gc);")
    assert open_body.index('hwcTrace("winopen: done", 0, 0);') < hook
    assert open_body.index("retVal = (GrContext_t)gc;") < hook
    assert open_body.index("GR_END();", hook) - hook < 80, "right before the open's GR_END"
    close_body = text[text.index("GR_ENTRY(grSstWinClose"):text.index("} /* grSstWinClose */")]
    hook = close_body.index("if (_grOsdMode) _grOsdClose(gc);")
    assert close_body.index("setThreadValue((unsigned long)gc);") < hook
    assert hook < close_body.index("if (gc->windowed)"), "before the windowed close returns"


# ---- (d) the switches ----------------------------------------------------------------
def test_switches_are_read_through_the_glide_key_and_once():
    need_clone()
    glue = code_only(now(f"{SRC}/gosd.c"))
    for var in ("FX_GLIDE_OSD", "FX_GLIDE_OSD_KEY", "FX_GLIDE_OSD_POS"):
        assert f'GETENV("{var}")' in glue, var
        assert f'getenv("{var}")' not in glue, f"{var}: plain getenv would skip the Glide key"
    assert 'getenv("RETRO_GLIDE_MAPLOG")' in glue
    # read in _grOsdEnv only
    env = glue[glue.index("_grOsdEnv(void)"):]
    env = env[:env.index("\n}\n")]
    assert env.count("GETENV(") == 3
    assert glue.count("GETENV(") == 3
    # the hooks' globals are set in exactly the places that decide them
    assert re.findall(r"_grOsdMode\s*=\s*([^;]+);", glue) == ["(FxU32) osdEnv.mode"]
    assert sorted(re.findall(r"_grOsdTriCount\s*=\s*([^;]+);", glue)) == sorted(
        ["0", "0", "(osdEnv.mode == GOSD_FULL)"])


def test_switches_and_decisions_are_logged():
    need_clone()
    glue = code_only(now(f"{SRC}/gosd.c"))
    for word in ("FX_GLIDE_OSD=", "FX_GLIDE_OSD_KEY=", "FX_GLIDE_OSD_POS=", "not 0/off/fps/1/full/2",
                 "not a virtual-key code", "not tl/tr/bl/br", "glide3x h5 OSD session:",
                 "glide3x h5 OSD totals (", "glide3x h5 caps:"):
        assert word in glue, word
    # every channel: the debugger, the opt-in Glide log, the step trace
    log = glue[glue.index("osdLog(osdStr *s)"):]
    log = log[:log.index("\n}\n")]
    for call in ("OutputDebugStringA(", "hwcTrace(", "CreateFileA(", "osdWrite("):
        assert call in log, call
    # GDBG at init, as Glide logs every switch
    assert re.search(r'GDBG_INFO\(80,\s*"\s+osd:', glue)
    # the totals name every skip reason and the FIFO cost
    tot = glue[glue.index("osdTotals(const char *why)"):]
    tot = tot[:tot.index("\n}\n")]
    for word in ("gosd_frame_name(i)", "GOSD_RECT_BYTES", "regBytesQueued", "toggles", "rebuilds"):
        assert word in tot, word


# ---- (e) what the overlay touches ---------------------------------------------------------
def test_the_overlay_never_touches_the_lfb_or_the_games_state():
    need_clone()
    glue = code_only(now(f"{SRC}/gosd.c"))
    for word in ("grLfbLock", "_grLfbLock", "grLfbUnlock", "lfbPtr", "lfb_ptr", "rawLfb",
                 "grLfbWriteRegion", "_grLfbWriteRegion", "grLfbReadRegion", "lfbBuffers"):
        assert not re.search(r"\b%s\b" % word, glue), word
    # gc->state is read, never written
    assert not re.search(r"gc->state\.[\w.\[\]]+\s*(=[^=]|\+\+|--|\+=|-=|\|=|&=)", glue)
    assert not re.search(r"(\+\+|--)\s*gc->state", glue)
    # no Glide entry point that would change or re-send the game's state
    for fn in ("grColorCombine", "grAlphaCombine", "grAlphaBlendFunction", "grDepthMask",
               "grDepthBufferMode", "grDepthBufferFunction", "grClipWindow", "grConstantColorValue",
               "grSstOrigin", "grCoordinateSpace", "grVertexLayout", "grGlideSetState",
               "grGlideGetState", "grDrawVertexArray", "grDrawTriangle", "grFogMode", "grCullMode",
               "grChromakeyMode", "grStencilFunc", "_grValidateState", "_grChipMask", "grFinish",
               "grRenderBuffer", "grColorMask"):
        assert not re.search(r"\b%s\w*\s*\(" % fn, glue), fn


def test_every_register_set_is_restored_from_its_shadow():
    need_clone()
    glue = code_only(now(f"{SRC}/gosd.c"))
    draw = glue[glue.index("osdDraw(GrGC *gc, SstRegs *hw)"):]
    draw = draw[:draw.index("\n}\n")]
    # the values put back are the game's shadows, captured before anything is written
    for reg, var in (("fbzColorPath", "fcp0"), ("alphaMode", "am0"), ("fbzMode", "fbz0"),
                     ("clipLeftRight", "clr0"), ("clipBottomTop", "cbt0"), ("color0", "col0"),
                     ("color1", "col1"), ("fogMode", "fog0"), ("clipLeftRight1", "clr1_0"),
                     ("clipBottomTop1", "cbt1_0"), ("stencilMode", "stencil0"),
                     ("combineMode", "combine0")):
        assert re.search(r"const FxU32 %s = (napalm \? )?gc->state\.shadow\.%s\b" % (var, reg), draw), reg
    calls = re.findall(r"\b(osd(?:Main|Clip1|Extra|Color|Nop|Fans))\(", draw)
    assert calls == ["osdNop", "osdMain", "osdClip1", "osdExtra",           # set
                     "osdColor", "osdFans", "osdColor", "osdFans",          # the panel, the text
                     "osdColor", "osdExtra", "osdClip1", "osdNop", "osdMain"], calls  # restore
    assert "osdMain(gc, hw, fcp0, am0, fbz0, clr0, cbt0);" in draw
    assert "osdColor(gc, hw, col0, col1);" in draw
    assert "osdClip1(gc, hw, clr1_0, cbt1_0);" in draw
    assert "osdExtra(gc, hw, doFog, fog0, doStencil, stencil0, doCombine, combine0);" in draw
    # the texture transition takes Glide's nopCMD both ways, under the same test
    assert draw.count("if (gosd_tex_on(fcp0))") == 2
    # the guard-band pair only when Glide itself writes it
    assert draw.count("if (gbc)") == 2
    assert "_GlideRoot.environment.guardbandclipping" in draw
    # the Napalm-only registers only on a Napalm
    assert "doStencil = napalm && gosd_stencilmode(stencil0, &stencil);" in draw
    assert "doCombine = napalm && gosd_combinemode(combine0, &combine);" in draw
    # the overlay's triangles are booked as Glide's own (grGet(GR_STATS_TRIANGLES_OUT)
    # = fbiTrianglesOut - othertrisDrawn), as gaa.c / gdraw.c book theirs
    assert "gc->stats.othertrisDrawn += 2 * (FxU32) osd.nrects;" in draw
    assert draw.index("osdFans(gc, osdRects + 1") < draw.index("othertrisDrawn")


def test_the_register_writes_are_glides_own_packets():
    need_clone()
    glue = code_only(now(f"{SRC}/gosd.c"))
    # as _grValidateState / _grFlushCommonStateRegs write them
    for pkt in ("REG_GROUP_BEGIN(BROADCAST_ID, fbzColorPath, 5, 0x6D);",
                "REG_GROUP_BEGIN(BROADCAST_ID, c0, 2, 0x03);",
                "REG_GROUP_BEGIN(BROADCAST_ID, clipLeftRight1, 2, 0x03);",
                "REG_GROUP_BEGIN(eChipFBI, fogMode, 1, 0x01);",
                "REG_GROUP_BEGIN(BROADCAST_ID, stencilMode, 1, 0x01);",
                "REG_GROUP_BEGIN(eChipFBI, combineMode, 1, 0x01);",
                "GR_SET(BROADCAST_ID, hw, nopCMD, 0);",
                "TRI_PACKET_BEGIN(kSetupFan, 0x00UL, 4, 2 * sizeof(float), SSTCP_PKT3_BDDDDD);"):
        assert pkt in glue, pkt
    main = glue[glue.index("osdMain(GrGC *gc"):]
    main = main[:main.index("\n}\n")]
    order = re.findall(r"REG_GROUP_SET\(hw, (\w+),", main)
    assert order == ["fbzColorPath", "alphaMode", "fbzMode", "clipLeftRight", "clipBottomTop"]
    # 0x6D = registers 0, 2, 3, 5, 6 after fbzColorPath in h3regs.h
    regs = now("glide3x/h5/incsrc/h3regs.h")
    seq = re.findall(r"FxU32 (fbzColorPath|fogMode|alphaMode|fbzMode|lfbMode|clipLeftRight|"
                     r"clipBottomTop);", regs)
    assert seq[:7] == ["fbzColorPath", "fogMode", "alphaMode", "fbzMode", "lfbMode",
                       "clipLeftRight", "clipBottomTop"]
    # the fans: 4 vertices of x,y each, the batch reserved as Glide reserves it
    fans = glue[glue.index("osdFans(GrGC *gc"):]
    fans = fans[:fans.index("\n}\n")]
    assert "GR_SET_EXPECTED_SIZE(k * 4 * 2 * sizeof(float), k);" in fans
    assert fans.count("TRI_SETF(") == 8
    assert "GR_CHECK_SIZE();" in fans
    # the bits gosd.h draws with are pinned to h3defs.h at compile time
    for pin in ("gosd_pin_fbz", "gosd_pin_fcp", "gosd_pin_other"):
        assert re.search(r"typedef char %s\[" % pin, glue), pin


# ---- (f) anti-aliasing and the frame gate ------------------------------------------------
def test_anti_aliasing_refuses_before_anything_is_drawn():
    need_clone()
    glue = code_only(now(f"{SRC}/gosd.c"))
    op = glue[glue.index("_grOsdOpen(GrGC *gc)"):]
    op = op[:op.index("\n}\n")]
    assert "why = gosd_session(gc->grPixelSample, gc->windowed);" in op
    assert op.index("if (why == GOSD_SESSION_DRAW) {") < op.index("osd.gc = gc;")
    sw = glue[glue.index("_grOsdSwap(void)"):]
    sw = sw[:sw.index("\n}\n")]
    assert "if (osd.gc == NULL || gc != osd.gc) {" in sw
    assert sw.index("gc != osd.gc") < sw.index("osdDraw(gc, hw);")
    # the frame gate: hidden, front buffer, texture buffer, an LFB lock, masked colour
    for word in ("osd.visible", "gc->curBuffer == gc->backBuffer", "gc->textureBuffer.on",
                 "gc->cmdTransportInfo.lfbLockCount", "gc->state.shadow.renderMode"):
        assert word in sw, word
    assert "why == GOSD_FRAME_DRAW && osd.nrects > 1" in sw


def test_the_hotkey_reads_both_bits_and_is_primed_at_the_open():
    need_clone()
    glue = code_only(now(f"{SRC}/gosd.c"))
    sw = glue[glue.index("_grOsdSwap(void)"):]
    sw = sw[:sw.index("\n}\n")]
    # the whole GetAsyncKeyState value reaches gosd_key_poll (gosd.h): the high
    # bit alone never sees a press and release between two swaps
    assert "const unsigned ks = (unsigned short) GetAsyncKeyState((int) osdEnv.key);" in sw
    assert "if (gosd_key_poll(&osd.keyDown, ks)) {" in sw
    assert not re.search(r"GetAsyncKeyState\([^;]*\)\s*&", glue), "a GetAsyncKeyState bit masked off in gosd.c"
    assert "gosd_key_edge" not in glue + code_only(now(f"{SRC}/gosd.h")), "7889f81's high-bit-only edge is back"
    assert glue.count("GetAsyncKeyState(") == 2, "one read per swap, one at the open"
    # the open primes it, in the drawn branch, after the session state is reset
    op = glue[glue.index("_grOsdOpen(GrGC *gc)"):]
    op = op[:op.index("\n}\n")]
    prime = op.index("gosd_key_prime(&osd.keyDown, (unsigned short) GetAsyncKeyState((int) osdEnv.key));")
    assert op.index("memset(&osd, 0, sizeof(osd));") < op.index("if (why == GOSD_SESSION_DRAW) {") < prime
    assert re.search(r"if \(osdEnv\.key\)\s*gosd_key_prime\(", op), "primed only when a key is set"


# The frame gate over Glide's own buffer bookkeeping (094g final review, 2026-12-16). tbext
# (grRenderBuffer(GR_BUFFER_TEXTUREBUFFER_EXT), grTextureBuffer) sets gc->curBuffer =
# 0xffffffff, so _grOsdSwap's toBackBuffer argument (curBuffer == backBuffer) is 0 there, and
# 60f2a0e's gosd_frame tested "not the back buffer" BEFORE "a texture buffer": a frame ending in a
# texture render was counted "front" in every double/triple-buffered session ("texbuf" never
# appeared). And its `|| gc->state.num_buffers < 2` forced toBackBuffer on in a single-buffered
# session, where it decides nothing but the 0xffffffff states: a swap right after leaving tbext
# with no draw since (colBufferAddr still the texture's, its stride restored) was a DRAWN frame -
# the panel's rectangles into texture memory. The model below replays initGC (non-DRI),
# grRenderBuffer, the draw-time _grRenderBuffer, grTextureBuffer and grBufferSwap's index
# rotation, and evaluates THE gosd_frame CALL OF gosd.c's _grOsdSwap, extracted verbatim, against
# the gosd.h of the same tree.
GATE_MODEL = r'''
#include <stdio.h>
#include <string.h>
#include "gosd.h"
#define IS_NAPALM(id) ((id) >= 4u)
enum { BACK = 0, FRONT = 1, TEXBUF = 6 };
typedef unsigned u32;
static struct { int visible; } osd = { 1 };
static struct {
  u32 curBuffer, frontBuffer, backBuffer;
  struct { u32 num_buffers; struct { u32 renderMode; } shadow; } state;
  struct { int on; } textureBuffer;
  struct { u32 lfbLockCount; } cmdTransportInfo;
  struct { struct { u32 deviceID; } pciInfo; } *bInfo;
} G, *gc = &G;
static struct { struct { u32 deviceID; } pciInfo; } board = { { 9 } };
static int prevValid, fbzInvalid, want;
static void initGC(u32 n)
{
  memset(&G, 0, sizeof G);
  G.bInfo = (void *) &board;
  G.state.num_buffers = n;
  G.state.shadow.renderMode = GOSD_RM_RGB_WMASK;
  G.curBuffer = 0;                                         /* gsst.c, !DRI_BUILD */
  G.frontBuffer = n > 1 ? 1 : 0;
  G.backBuffer = n > 2 ? 2 : G.curBuffer;
  prevValid = 0; fbzInvalid = 1; want = BACK;
}
static void renderBufferState(int b)                         /* gglide.c _grRenderBuffer */
{
  if (b != TEXBUF) G.curBuffer = b == FRONT ? G.frontBuffer : G.backBuffer;
}
static void grRenderBuffer(int b)                            /* distate.c */
{
  fbzInvalid = 1; want = b;
  if (b == TEXBUF) { prevValid = 1; G.textureBuffer.on = 1; G.curBuffer = 0xffffffffu; }
  else if (G.textureBuffer.on) {
    G.textureBuffer.on = 0;
    if (prevValid) { G.curBuffer = 0xffffffffu; prevValid = 0; }
  }
}
static void grTextureBuffer(void)                            /* gtex.c */
{
  G.curBuffer = 0xffffffffu;
  if (G.textureBuffer.on && prevValid) fbzInvalid = 1; else prevValid = 0;
}
static void draw(void) { if (fbzInvalid) { renderBufferState(want); fbzInvalid = 0; } }
static const char *swap(void)                                /* gglide.c grBufferSwap */
{
  int why;
  u32 *p[3], i, c;
  why = __GATE__;
  p[0] = &G.curBuffer; p[1] = &G.frontBuffer; p[2] = &G.backBuffer;
  for (i = 0; i < 3; i++) { c = *p[i] + 1; if (c == G.state.num_buffers) c = 0; *p[i] = c; }
  return gosd_frame_name(why);
}
int main(void)
{
  u32 n;
  int k;
  for (n = 1; n <= 3; n++) {
    initGC(n); grRenderBuffer(BACK); draw();
    printf("n=%u normal -> %s\n", n, swap());
    if (n > 1) { grRenderBuffer(FRONT); draw(); printf("n=%u front -> %s\n", n, swap());
                 grRenderBuffer(BACK); draw(); swap(); }
    grTextureBuffer(); grRenderBuffer(TEXBUF); draw();
    printf("n=%u tbext-on -> %s\n", n, swap());
    for (k = 0; k < 3; k++) { draw(); printf("n=%u tbext-still-%d -> %s\n", n, k, swap()); }
    grRenderBuffer(BACK);
    printf("n=%u tbext-left-no-draw -> %s\n", n, swap());
    draw();
    printf("n=%u back-again -> %s\n", n, swap());
    grTextureBuffer(); grRenderBuffer(TEXBUF); draw(); grRenderBuffer(BACK); draw();
    printf("n=%u tbext-then-back-drawn -> %s\n", n, swap());
  }
  return 0;
}
'''
GATE_WANT = {f"n={n} normal": "drawn" for n in (1, 2, 3)}
GATE_WANT.update({f"n={n} front": "front" for n in (2, 3)})
GATE_WANT.update({f"n={n} tbext-on": "texbuf" for n in (1, 2, 3)})
GATE_WANT.update({f"n={n} tbext-still-{k}": "texbuf" for n in (1, 2, 3) for k in range(3)})
GATE_WANT.update({f"n={n} back-again": "drawn" for n in (1, 2, 3)})
GATE_WANT.update({f"n={n} tbext-then-back-drawn": "drawn" for n in (1, 2, 3)})
OSD_TIP_BEFORE_GATE_FIX = "60f2a0e"


def _gate_run(gosd_c, gosd_h, tmp):
    """the model over one tree's gosd.c gate call and gosd.h -> {scenario: frame reason}"""
    sw = code_only(gosd_c)
    sw = sw[sw.index("_grOsdSwap(void)"):]
    sw = sw[:sw.index("\n}\n")]
    m = re.search(r"\bwhy\s*=\s*(gosd_frame\(.*?\));", sw, re.S)
    assert m, "no `why = gosd_frame(...)` in _grOsdSwap"
    (tmp / "gosd.h").write_text(gosd_h, encoding="latin-1")
    (tmp / "gate.c").write_text(GATE_MODEL.replace("__GATE__", " ".join(m.group(1).split())))
    exe = tmp / "gate"
    r = subprocess.run([CC, "-std=gnu11", "-O0", "-Wall", "-Wno-unused-function", "-I", str(tmp),
                        str(tmp / "gate.c"), "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout
    return dict(l.split(" -> ") for l in out.strip().splitlines())


def test_the_frame_gate_over_glides_buffer_bookkeeping(tmp_path):
    """a frame ending in a texture render reads "texbuf" with 1, 2 or 3 buffers; a swap right
    after leaving tbext with no draw since is never drawn (single-buffered included); normal,
    front-buffer and back-again frames read what they are - and 60f2a0e's gate fails both"""
    need_clone()
    if CC is None:
        pytest.skip("no host C compiler - the frame gate model was NOT run")
    got = _gate_run(now(f"{SRC}/gosd.c"), now(f"{SRC}/gosd.h"), tmp_path)
    for k, want in GATE_WANT.items():
        assert got.get(k) == want, (k, got.get(k), got)
    for n in (1, 2, 3):
        assert got[f"n={n} tbext-left-no-draw"] != "drawn", (n, got)
    # the gate before the fix, on the same model: the check bites
    old_c = subprocess.run(["git", "-C", str(CLONE), "show", f"{OSD_TIP_BEFORE_GATE_FIX}:{SRC}/gosd.c"],
                           capture_output=True)
    old_h = subprocess.run(["git", "-C", str(CLONE), "show", f"{OSD_TIP_BEFORE_GATE_FIX}:{SRC}/gosd.h"],
                           capture_output=True)
    if old_c.returncode or old_h.returncode:
        pytest.skip(f"git cannot show {OSD_TIP_BEFORE_GATE_FIX} - the old gate was NOT run")
    (tmp_path / "old").mkdir()
    old = _gate_run(old_c.stdout.decode("latin-1"), old_h.stdout.decode("latin-1"), tmp_path / "old")
    assert old["n=2 tbext-on"] == old["n=3 tbext-on"] == "front", old
    assert old["n=1 tbext-left-no-draw"] == "drawn", old         # the panel into texture memory


def test_the_gate_passes_only_the_back_buffer_comparison():
    """toBackBuffer is curBuffer == backBuffer alone: `|| gc->state.num_buffers < 2` decided
    nothing but the tbext states of a single-buffered session (initGC: front = back = cur = 0)"""
    need_clone()
    sw = code_only(now(f"{SRC}/gosd.c"))
    sw = sw[sw.index("_grOsdSwap(void)"):]
    sw = sw[:sw.index("\n}\n")]
    call = " ".join(re.search(r"\bwhy\s*=\s*(gosd_frame\(.*?\));", sw, re.S).group(1).split())
    assert "gc->curBuffer == gc->backBuffer," in call and "num_buffers" not in call, call
    h = code_only(now(f"{SRC}/gosd.h"))
    fr = h[h.index("gosd_frame(int visible"):]
    fr = fr[:fr.index("\n}\n")]
    assert fr.index("if (textureBufferOn)") < fr.index("if (!toBackBuffer)"), "tbext is checked first"


# ---- (g) imports ------------------------------------------------------------------------
def test_the_glue_imports_nothing_new():
    need_clone()
    glue = code_only(now(f"{SRC}/gosd.c"))
    for fn in ("QueryPerformanceCounter", "QueryPerformanceFrequency", "WriteFile"):
        assert f'GetProcAddress(k32, "{fn}")' in glue, fn
        assert not re.search(r"(?<![\w\"])%s\s*\(" % fn, glue), f"{fn} called directly"
    # the Win32 calls it makes are all imported by the 104fa84 DLL already
    bare = re.sub(r'"(?:\\.|[^"\\])*"', '""', glue)        # string literals emptied
    win32 = set(re.findall(r"\b([A-Z][A-Za-z]+[AW]?)\s*\(", bare))
    known = {"GetModuleHandleA", "GetProcAddress", "GetTickCount", "OutputDebugStringA",
             "CreateFileA", "CloseHandle", "GetAsyncKeyState",
             # macros and types, not calls
             "GR_BEGIN_NOFIFOCHECK", "GR_END", "GR_SET_EXPECTED_SIZE", "GR_SET", "GR_CHECK_SIZE",
             "REG_GROUP_BEGIN", "REG_GROUP_SET", "REG_GROUP_END", "TRI_PACKET_BEGIN", "TRI_SETF",
             "GETENV", "GDBG_INFO", "IS_NAPALM", "BOOL", "WINAPI", "FxU32"}
    assert win32 <= known, sorted(win32 - known)
    for fn in ("sprintf", "printf", "fprintf", "fopen", "_snprintf", "malloc", "calloc", "free"):
        assert not re.search(r"(?<![\w.])%s\s*\(" % fn, glue + code_only(now(f"{SRC}/gosd.h"))), fn


# ---- (h) the capability markers ------------------------------------------------------------
OSD_MARKERS = [
    "RETRO3DFX_CAPS 1",
    "RETRO3DFX_CAP:FX_GLIDE_OSD=0", "RETRO3DFX_CAP:FX_GLIDE_OSD=fps", "RETRO3DFX_CAP:FX_GLIDE_OSD=full",
    "RETRO3DFX_DEFAULT:FX_GLIDE_OSD=0", "RETRO3DFX_CAP:FX_GLIDE_OSD_KEY=*",
    "RETRO3DFX_DEFAULT:FX_GLIDE_OSD_KEY=0", "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tl",
    "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tr", "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=bl",
    "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=br", "RETRO3DFX_DEFAULT:FX_GLIDE_OSD_POS=tl",
]


def caps_blob(text):
    """gcaps.h's blob: (the declaration up to '=', the literals, the markers). The
    DEFINITION - `static const char r3dfx_caps_blob[]` on this branch, `const char
    r3dfx_caps_blob[]` under GCAPS_DEFINE on the integration - never the extern"""
    m = re.search(r"^(?:static )?const char r3dfx_caps_blob\[\]\s*\n(?:#ifdef __GNUC__|\s*=)", text, re.M)
    assert m, "gcaps.h has no definition of r3dfx_caps_blob"
    start = m.start()
    end = text.index(";", start)
    decl = text[start:text.index("=", start)]
    body = code_only(text[start:end])
    literals = re.findall(r'"((?:\\.|[^"\\])*)"', body)
    return decl, literals, [l[2:] for l in literals if l.startswith("\\0") and len(l) > 2]


def test_capability_markers_are_one_nul_led_blob_in_gcaps_only():
    need_clone()
    caps = now(f"{SRC}/gcaps.h")
    decl, literals, markers = caps_blob(caps)
    assert "__attribute__((used))" in decl, "the blob is kept even if nothing referenced it"
    # every literal of the blob is "\0<marker>", the last one a bare "\0": the
    # array starts with a NUL, puts one between every two markers and ends in two
    assert literals[-1] == "\\0", literals[-1]
    assert all(l.startswith("\\0") and l.count("\\") == 1 for l in literals[:-1]), literals
    if integration():
        # the build's ONE table: one header, first; the overlay's group right after it,
        # in order; then only the other tracks' groups (their parsers: test_h5_glide_094g)
        assert markers.count("RETRO3DFX_CAPS 1") == 1 and markers[0] == "RETRO3DFX_CAPS 1", markers
        assert markers[:len(OSD_MARKERS)] == OSD_MARKERS, markers
        assert not [m for m in markers[len(OSD_MARKERS):] if "FX_GLIDE_OSD" in m], markers
    else:
        assert markers == OSD_MARKERS, markers
    for m in markers[1:]:
        assert re.fullmatch(r"RETRO3DFX_(CAP|DEFAULT):[A-Z0-9_]+=[A-Za-z0-9_.:*+-]+", m), m
    # NO literal in the h5 sources starts with a marker prefix without its own NUL
    # before it (gcaps.h included): such a literal's leading byte is the linker's
    # choice. And the OSD's markers live in gcaps.h alone. (Comments may name them.)
    for path in sorted((CLONE / "glide3x/h5").rglob("*")):
        if path.suffix.lower() not in (".c", ".h"):
            continue
        text = code_only(path.read_text(encoding="latin-1"))
        assert not re.search(r'"RETRO3DFX_(CAPS|CAP:|DEFAULT:)', text), f"{path.name}: a marker without its NUL"
        if path.name != "gcaps.h":
            assert not re.search(r"RETRO3DFX_(CAP|DEFAULT):FX_GLIDE_OSD", text), f"{path.name} carries an OSD marker"
    glue = code_only(now(f"{SRC}/gosd.c"))
    assert '#include "gcaps.h"' in now(f"{SRC}/gosd.c")
    assert "r3dfx_caps_blob + 1" in glue, "the blob is walked and logged (kept in the image)"
    if integration():
        # defined once: gosd.c is the translation unit that defines GCAPS_DEFINE
        assert re.search(r'#define GCAPS_DEFINE\s*\n#include "gcaps.h"', glue), "gosd.c defines the table"
        assert re.search(r"^extern const char r3dfx_caps_blob\[\];", caps, re.M), "everyone else: extern"
    assert "r3dfx_caps[" not in glue, "7889f81's array of separate literals is back"
    # the GR_EXTENSION string never carries one
    assert "RETRO3DFX_CAP" not in now(f"{SRC}/diget.c")


def test_capability_markers_cover_every_value_the_parsers_read():
    need_clone()
    caps = now(f"{SRC}/gcaps.h")
    hdr = code_only(now(f"{SRC}/gosd.h"))
    got = set(re.findall(r'"\\0RETRO3DFX_CAP:(FX_GLIDE_OSD(?:_KEY|_POS)?)=([^"]+)"', caps))
    defaults = dict(re.findall(r'"\\0RETRO3DFX_DEFAULT:(FX_GLIDE_OSD(?:_KEY|_POS)?)=([^"]+)"', caps))
    # the words gosd_parse_mode / gosd_parse_pos accept
    mode = hdr[hdr.index("gosd_parse_mode(const char *s, int *known)"):]
    mode = mode[:mode.index("\n}\n")]
    pos = hdr[hdr.index("gosd_parse_pos(const char *s, int *known)"):]
    pos = pos[:pos.index("\n}\n")]
    words = set(re.findall(r'gosd_word\(s, "(\w+)"\)', mode))
    assert words == {"0", "off", "fps", "1", "full", "2"}
    assert {v for k, v in got if k == "FX_GLIDE_OSD"} == {"0", "fps", "full"}
    assert {v for k, v in got if k == "FX_GLIDE_OSD_POS"} == set(re.findall(r'gosd_word\(s, "(\w+)"\)', pos))
    assert ("FX_GLIDE_OSD_KEY", "*") in got
    assert defaults == {"FX_GLIDE_OSD": "0", "FX_GLIDE_OSD_KEY": "0", "FX_GLIDE_OSD_POS": "tl"}


# ---- (h) the built DLLs, through the panel's own scanner ---------------------------------------
# A C program around scripts/3dfx/3dfxctl/ctl_logic.h ctl_caps_collect - the
# checkout's true source. That scanner knows the RETROGL_ prefixes; renaming
# every "RETRO3DFX_" to "RETROGL_" (two bytes shorter) keeps every byte around a
# marker (the byte before it, its characters, the NUL after it), so its verdict
# on the renamed marker is its verdict on the original under the RETRO3DFX_
# prefixes (its 96-character limit moves by two; these are under 40).
SCAN_C = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ctl_logic.h"
int main(int argc, char **argv)
{
    static char list[CTL_CAPS_MAX];
    FILE *f = fopen(argv[1], "rb");
    long n;
    char *img, *ren;
    const char *p;
    size_t i = 0, o = 0;
    int got;
    if (!f) return 2;
    fseek(f, 0, SEEK_END); n = ftell(f); fseek(f, 0, SEEK_SET);
    img = malloc((size_t) n); ren = malloc((size_t) n);
    if (!img || !ren || fread(img, 1, (size_t) n, f) != (size_t) n) return 3;
    fclose(f);
    while (i < (size_t) n) {
        if ((size_t) n - i >= 10 && memcmp(img + i, "RETRO3DFX_", 10) == 0) {
            memcpy(ren + o, "RETROGL_", 8); o += 8; i += 10;
        } else {
            ren[o++] = img[i++];
        }
    }
    got = ctl_caps_collect(ren, (unsigned long) o, list, sizeof list);
    printf("collected %d\n", got);
    for (p = list; *p; p += strlen(p) + 1)
        printf("%s\n", p);
    return 0;
}
'''


def osd_dlls():
    """every built Glide DLL here that carries the OSD's markers"""
    cands = sorted((ROOT / "voodoo-cleanroom/out").glob("glide3x*.dll"))
    if CLONE is not None:
        cands.append(CLONE / "glide3x/h5/lib/glide3x.dll")
    return [p for p in cands if p.is_file() and b"RETRO3DFX_CAP:FX_GLIDE_OSD" in p.read_bytes()]


def whole_string_markers(img):
    """(whole, broken): every marker-prefixed string of the image, by whether it is a
    whole C string - a NUL (or the image start) before it, [A-Za-z0-9_.:=*+- ] up to
    96 characters, a NUL after it: the rule of every 3dfx Control Panel scanner"""
    whole, broken = [], []
    for m in re.finditer(rb"RETRO3DFX_(?:CAPS|CAP:|DEFAULT:)", img):
        i = m.start()
        j = img.find(b"\0", i)
        text = img[i:j if j >= 0 else len(img)]
        ok = (i == 0 or img[i - 1] == 0) and j >= 0 and re.fullmatch(rb"[A-Za-z0-9_.:=*+\- ]{1,96}", text)
        (whole if ok else broken).append((i, text.decode("latin-1", "replace"), img[max(0, i - 8):i].hex()))
    return whole, broken


def test_the_built_dlls_declare_every_marker_as_a_whole_string():
    dlls = osd_dlls()
    if not dlls:
        pytest.skip("no built Glide DLL with the OSD markers under voodoo-cleanroom/out or the fork clone's "
                    "lib - the built-artifact markers were NOT checked")
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the panel's scanner was NOT run over the built DLLs")
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "scan.c"
        src.write_text(SCAN_C)
        exe = Path(d) / "scan"
        r = subprocess.run([cc, "-std=c11", "-O1", "-Wall", f"-I{ROOT / 'scripts/3dfx/3dfxctl'}", str(src),
                            "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        for dll in dlls:
            img = dll.read_bytes()
            whole, broken = whole_string_markers(img)
            assert not broken, (f"{dll}: marker(s) that are not whole NUL-delimited strings "
                                f"(offset, text, the 8 bytes before): {broken}")
            r = subprocess.run([str(exe), str(dll)], capture_output=True, text=True)
            assert r.returncode == 0, r.stderr
            got = {l.replace("RETROGL_", "RETRO3DFX_", 1) for l in r.stdout.splitlines()[1:]}
            missing = [m for m in OSD_MARKERS if m not in got]
            assert not missing, f"{dll}: the panel's scanner does not collect {missing}"
            assert len(whole) >= len(OSD_MARKERS), (dll, len(whole))


# ---- (i) docs ---------------------------------------------------------------------------------
def test_docs_name_the_switches():
    note = ROOT / "voodoo-cleanroom/docs/research/doom3-v5/impl-glideosd.md"
    assert note.is_file(), "the design note is missing"
    text = note.read_text(encoding="utf-8")
    for word in ("FX_GLIDE_OSD", "FX_GLIDE_OSD_KEY", "FX_GLIDE_OSD_POS", "retro3dfx-osd",
                 "anti-aliasing", "RETRO_GLIDE_MAPLOG", "test_h5_glide_osd"):
        assert word in text, word
    # the hardware plan judges the panel from the ENGINE's screenshot (v56k_shots.py's
    # rule for a Glide exclusive-fullscreen surface), never from a GDI capture
    plan = text[text.index("## 9."):text.index("## 10.")]
    assert "v56k_shots.py" in plan, "the plan does not take the engine's screenshot"
    for line in plan.splitlines():
        if "SCREENSHOT 0" in line:
            assert "not evidence" in line or "never" in line, f"the plan judges from a GDI capture: {line!r}"
    # the hotkey's low bit, so UIKEY can drive step 6
    assert "pressed since" in text
    readme = (ROOT / "voodoo-cleanroom/README.md").read_text(encoding="utf-8")
    row = next((l for l in readme.splitlines() if l.startswith("| `FX_GLIDE_OSD`")), None)
    assert row, "voodoo-cleanroom/README.md has no FX_GLIDE_OSD row in the Glide switch table"
    for word in ("retro3dfx-osd", "fps", "full", "FX_GLIDE_OSD_KEY", "FX_GLIDE_OSD_POS", "AA"):
        assert word in row, word
