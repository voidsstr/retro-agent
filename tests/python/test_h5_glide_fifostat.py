"""FIFOSTAT: FX_GLIDE_FIFOSTAT=<file>, a default-off trace of every FIFO write session (clean-room lane).

Fork voidsstr/retro3dfx-glide, branch retro3dfx-094l-fifostat (off retro3dfx-094i 2b5366c), 2026-12-22.
A MEASUREMENT build for the shadow-FIFO design (b) on the V5 6000: for every FIFO write session
(a room check to its GR_CHECK_SIZE) the start and end TSC and the bytes, the MakeRoom waits, the
wraps, and the calls that read the card (grFinish, grSstStatus, grSstIsBusy, the LFB calls,
grGet(GR_PENDING_BUFFERSWAPS), the swap), per frame. The trace's logic and format are
h5fifostat.h (pinned as tests/native/h5fifostat_pin.h, run by tests/native/test_h5_fifostat.c);
the reader and the model are vcr-kmd/evidence/perf_1222/glide094l_fifostat/fifosim.py
(tests/python/test_fifosim.py).

What these tests pin, because each failure would either slow every game down with the trace
OFF or make the trace measure something other than what the model assumes - and neither would
show on the screen:
* the change is ADDITIVE: deleting the lines marked [retro3dfx FIFOSTAT] gives 2b5366c's file
  back byte for byte, for each of the nine edited files; h5fifostat.h and fifostat.c are new;
  nothing else changed;
* the pin is the fork's header, which includes nothing;
* OFF costs one test per session: GR_CHECK_FOR_FENCE tests _grFifoStatOn only INSIDE Glide's
  own fence branch; the release GR_CHECK_SIZE is exactly that one test; the release GR_END
  holds no GR_CHECK_SIZE (so an entry point's exit pays nothing); the test is hinted
  not-taken; a debug (GLIDE_SANITY_SIZE) build keeps 3dfx's macros and the trace refuses it;
* _grFifoStatOn, _grFifoStatGC and the INT_MIN fence limit are written only by fifostat.c's
  open and pause (and gpci.c's own init of the limit, unchanged); the variable is read with
  getenv, never the registry fallback; kernel32 calls Glide did not import are resolved with
  GetProcAddress;
* the hooks sit where the model needs them: MakeRoom counted at its entry and its poll loop
  timed only when it polls; the wrap banked before the write pointer goes back to the start,
  the jump packet included; the swap's frame end after its packet, the end of its throttle's
  reads timed from the swap's entry (the record's t); every
  read of the card timed; the trace written at grSstWinClose and at DLL_PROCESS_DETACH before
  grGlideShutdown, and never again once the window's copy is whole and flushed (a rewrite cut
  short would lose it); the build named in the file exactly as fifosim.py expects (v2);
* when the built DLL is staged in the evidence folder (its md5 in its name) and objdump is
  here: no new import, and with the trace off _grCullMode is instruction for instruction
  094i's, the triangle-list path adds two tests of _grFifoStatOn (one of them in the fence
  branch), and only the trace's own functions write _grFifoStatOn.

The fork is read from git objects (`git show retro3dfx-094l-fifostat:<file>`, or the same branch
under origin/) in a retro3dfx-glide clone, so no checkout is needed; with no such clone or
branch the tests SKIP loudly. H5FS_GLIDE_CLONE / H5FS_GLIDE_REF name another clone and ref, and
H5FS_EVIDENCE another evidence folder (the mutation check, evidence checks/mut_fork.py, uses them).
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
BRANCHES = ("retro3dfx-094l-fifostat", "origin/retro3dfx-094l-fifostat")
BASE = "2b5366c"
SRC = "glide3x/h5/glide3/src"
EDITED = ("Makefile.mingw", "diget.c", "fifo.c", "fxcmd.h", "fxglide.h", "gglide.c", "glfb.c",
          "gpci.c", "gsst.c")
NEW = ("h5fifostat.h", "fifostat.c")
MARK = "[retro3dfx FIFOSTAT]"
PIN = ROOT / "tests" / "native" / "h5fifostat_pin.h"
EV = Path(os.environ.get("H5FS_EVIDENCE") or CR / "vcr-kmd" / "evidence" / "perf_1222" / "glide094l_fifostat")
REF_DLL = CR / "vcr-kmd" / "evidence" / "perf_1221" / "glide094i" / "glide3x_h5_094i_c_877684c2.dll"
C_BUILD = "retro3dfx-094l-fifostat h5 glide3x c-trisetup v2"     # the C build's string: in the file, in fifosim
GIT = shutil.which("git")


def _clone():
    if GIT is None:
        return None, BRANCHES[0]
    if os.environ.get("H5FS_GLIDE_CLONE"):
        return Path(os.environ["H5FS_GLIDE_CLONE"]), os.environ.get("H5FS_GLIDE_REF", BRANCHES[0])
    for p in (CR, MAIN_CR):
        for c in (p / "build" / "retro3dfx-glide",
                  p / "build" / "cand-fifostat" / "build" / "retro3dfx-glide"):
            if not (c / ".git").exists():
                continue
            for ref in BRANCHES:
                ok = subprocess.run([GIT, "-C", str(c), "rev-parse", "--verify", "-q", ref + "^{commit}"],
                                    capture_output=True, text=True)
                if ok.returncode == 0:
                    return c, ref
    return None, BRANCHES[0]


CLONE, BRANCH = _clone()


def show(commit, rel):
    if CLONE is None:
        pytest.skip(f"no retro3dfx-glide clone with branch {BRANCH} - FIFOSTAT NOT checked")
    r = subprocess.run([GIT, "-C", str(CLONE), "show", f"{commit}:{rel}"], capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"git show {commit}:{rel} failed in {CLONE} - NOT checked")
    return r.stdout.decode("latin-1")


def branch(name):
    return show(BRANCH, f"{SRC}/{name}")


def code(s):
    return re.sub(r"/\*.*?\*/", " ", s, flags=re.S)


def squash(s):
    return re.sub(r"\s+", " ", s).strip()


def body(text, start):
    """a C function's text from `start` to its closing brace at column 0"""
    i = text.index(start)
    j = text.index("\n}", i)
    return text[i:j + 2]


def macro(text, name, after=0):
    """the first #define of `name` at or after `after`, continuation lines joined"""
    m = re.compile(r"^#\s*define\s+" + re.escape(name) + r"\b", re.M).search(text, after)
    assert m, name
    end = m.start()
    while True:
        nl = text.index("\n", end)
        if not text[end:nl].rstrip().endswith("\\"):
            return text[m.start():nl]
        end = nl + 1


# ---- additive ---------------------------------------------------------------------------------
def test_fifostat_is_additive_and_touches_nothing_else():
    for name in EDITED:
        new, old = branch(name), show(BASE, f"{SRC}/{name}")
        assert new != old, f"{name}: FIFOSTAT changed nothing here"
        kept = "\n".join(l for l in new.split("\n") if MARK not in l)
        assert kept == old, f"{name}: FIFOSTAT changed a line it does not mark"
    r = subprocess.run([GIT, "-C", str(CLONE), "diff", "--name-only", BASE, BRANCH],
                       capture_output=True, text=True, check=True)
    assert sorted(r.stdout.split()) == sorted(f"{SRC}/{n}" for n in EDITED + NEW), r.stdout
    for name in NEW:
        assert MARK in branch(name)


def test_the_pin_is_the_forks_header_and_the_header_includes_nothing():
    header = branch("h5fifostat.h")
    assert PIN.read_bytes() == header.encode("latin-1"), \
        "tests/native/h5fifostat_pin.h is not the fork's h5fifostat.h byte for byte - copy it again"
    assert not re.search(r"^\s*#\s*include", header, re.M), \
        "h5fifostat.h must stay pure (the host test compiles it with no Glide or Windows headers)"


# ---- the cost with the trace off --------------------------------------------------------------
def test_the_session_start_is_tested_only_inside_glides_own_fence_branch():
    h, old = branch("fxcmd.h"), show(BASE, f"{SRC}/fxcmd.h")
    on = h.index("#if GLIDE_FIFOSTAT /* [retro3dfx FIFOSTAT] a session STARTS here")
    assert h.index("#ifndef GLIDE_FIFOSTAT") < on and "#define GLIDE_FIFOSTAT 1" in h[:on]
    els = h.index("#else /* [retro3dfx FIFOSTAT] */", on)
    end = h.index("#endif /* [retro3dfx FIFOSTAT] */", els)
    traced = squash(code(macro(h[:els], "GR_CHECK_FOR_FENCE", on).replace("\\\n", "\n")))
    assert traced == squash(
        "#define GR_CHECK_FOR_FENCE(__writeSize) do { "
        "const FxU32 locWriteSize = __writeSize >> 2; "
        "const FxI32 fsFenceDist = (FxI32) ((gc->cmdTransportInfo.fifoPtr + locWriteSize) - "
        "gc->cmdTransportInfo.lastFence); "
        "if (fsFenceDist >= _GlideRoot.environment.fenceLimit) { "
        "if (H5FS_ON()) _grFifoStatStart(gc, fsFenceDist, __FILE__, __LINE__); "
        "else { GDBG_INFO(80, \"Fencing at 0%x after 0x%x writes\\n\", gc->cmdTransportInfo.fifoPtr, "
        "gc->cmdTransportInfo.fifoPtr - gc->cmdTransportInfo.lastFence); P6FENCE; "
        "gc->cmdTransportInfo.lastFence = gc->cmdTransportInfo.fifoPtr; } } } while (0)"), traced
    # the alternative is 3dfx's macro, text for text
    assert macro(h[els:end], "GR_CHECK_FOR_FENCE") == macro(old, "GR_CHECK_FOR_FENCE")


def test_the_release_session_end_is_one_hinted_test_and_gr_end_holds_none():
    h, g = branch("fxcmd.h"), branch("fxglide.h")
    old_h, old_g = show(BASE, f"{SRC}/fxcmd.h"), show(BASE, f"{SRC}/fxglide.h")
    # fxcmd.h: GR_CHECK_SIZE in the !GLIDE_SANITY_SIZE (release) half only
    rel = h[h.index("#if GLIDE_SANITY_SIZE"):]
    rel = rel[rel.index("\n#else"):]
    i = rel.index("#if GLIDE_FIFOSTAT /* [retro3dfx FIFOSTAT] a session ENDS here")
    j = rel.index("#endif /* [retro3dfx FIFOSTAT] */", i)
    blk = rel[i:j]
    assert squash(code(macro(blk, "GR_CHECK_SIZE"))) == \
        "# define GR_CHECK_SIZE() do { if (H5FS_ON()) _grFifoStatEnd(gc); } while (0)"
    assert squash(code(macro(blk[blk.index("#else"):], "GR_CHECK_SIZE"))) == "# define GR_CHECK_SIZE()"
    assert len(re.findall(r"_grFifoStatEnd\s*\(", code(h))) == 1
    # the debug half is 3dfx's
    dbg_new = h[h.index("#if GLIDE_SANITY_SIZE"):]
    dbg_old = old_h[old_h.index("#if GLIDE_SANITY_SIZE"):]
    assert dbg_new[:dbg_new.index("\n#else")] == dbg_old[:dbg_old.index("\n#else")]
    # fxglide.h: the release GR_END ends no session; the debug one is 3dfx's
    k = g.index("#if GLIDE_FIFOSTAT && !GLIDE_SANITY_SIZE")
    assert squash(code(macro(g, "GR_END", k))) == "#define GR_END() {GR_TRACE_EXIT(myName);}"
    assert macro(g, "GR_END", g.index("#else", k)) == macro(old_g, "GR_END")
    assert macro(old_g, "GR_END").endswith("{GR_CHECK_SIZE(); GR_TRACE_EXIT(myName);}")
    # the test: hinted not-taken, and the per-context form adds a compare only when on
    assert "#define H5FS_ON() __builtin_expect(_grFifoStatOn != 0, 0)" in g
    assert "#define H5FS_GC(__gc) (H5FS_ON() && (__gc) == _grFifoStatGC)" in g
    # the include and the switch sit after fxcmd.h's, which fxglide.h includes before GR_END
    assert g.index('#include "fxcmd.h"') < g.index("#if GLIDE_FIFOSTAT && !GLIDE_SANITY_SIZE") \
        < g.index('#include "h5fifostat.h"')


def test_a_debug_build_is_refused():
    f = branch("fifostat.c")
    start = body(f, "static int\nfsgStart(GrGC *gc)\n{")
    i = start.index("#if GLIDE_SANITY_SIZE")
    assert start.index("return 0;", i) < start.index("#endif", i) < start.index("fsgApi();")


# ---- who may switch it on ---------------------------------------------------------------------
def _sources():
    r = subprocess.run([GIT, "-C", str(CLONE), "ls-tree", "--name-only", BRANCH, SRC + "/"],
                       capture_output=True, text=True, check=True)
    return [p.rsplit("/", 1)[1] for p in r.stdout.split() if p.endswith((".c", ".h"))]


def test_only_the_trace_writes_its_switch_the_context_and_the_fence_limit():
    writes = {"_grFifoStatOn": {}, "_grFifoStatGC": {}, "fenceLimit": {}}
    for name in _sources():
        c = code(branch(name))
        for var in writes:
            n = len(re.findall(re.escape(var) + r"\s*=(?!=)", c))
            if n:
                writes[var][name] = n
    assert writes["_grFifoStatOn"] == {"fifostat.c": 2}, writes
    assert writes["_grFifoStatGC"] == {"fifostat.c": 4}, writes     # open, pause, calibration x2
    base_gpci = len(re.findall(r"fenceLimit\s*=(?!=)", code(show(BASE, f"{SRC}/gpci.c"))))
    assert writes["fenceLimit"] == {"fifostat.c": 2, "gpci.c": base_gpci}, writes
    f = code(branch("fifostat.c"))
    opn = body(f, "void\n_grFifoStatOpen(GrGC *gc)\n{")
    assert squash(opn).endswith("fsgFence = _GlideRoot.environment.fenceLimit; "
                                "_GlideRoot.environment.fenceLimit = (FxI32) 0x80000000; "
                                "_grFifoStatGC = gc; _grFifoStatOn = 1; }"), "on is the last thing the open does"
    pause = squash(body(f, "static void\nfsgPause(GrGC *gc, h5fs_u64 now)\n{"))
    assert pause.index("_grFifoStatOn = 0;") < pause.index("_GlideRoot.environment.fenceLimit = fsgFence;")
    # the context check: a windowed context or a second board is never traced
    assert "if (!gc || gc->windowed || !fsgEnabled())" in opn


def test_the_variable_is_the_process_environment_and_new_kernel32_calls_are_resolved():
    f = branch("fifostat.c")
    c = code(f)
    assert 'h5fs_env_path(getenv("FX_GLIDE_FIFOSTAT"), fsgPath, sizeof(fsgPath))' in c
    assert not re.search(r"\bGETENV\s*\(|hwcGetenv\s*\(", c), "the registry fallback must not switch a trace on"
    for fn in ("QueryPerformanceCounter", "QueryPerformanceFrequency", "WriteFile", "SetFilePointer",
               "SetEndOfFile"):
        assert f'GetProcAddress(k32, "{fn}")' in c
        assert not re.search(r"(?<![\w\"])" + fn + r"\s*\(", c), f"{fn} called directly: a new import"


# ---- where the hooks sit ----------------------------------------------------------------------
def test_makeroom_is_counted_at_entry_timed_only_when_it_polls_and_the_wrap_is_banked_first():
    f = branch("fifo.c")
    mr = f[f.index("_grCommandTransportMakeRoom(const FxI32 blockSize"):]
    mr = mr[:mr.index("\n}\n")]
    c = squash(code(mr))
    assert 'GR_BEGIN_NOFIFOCHECK(FN_NAME"()\\n", 400); #if GLIDE_FIFOSTAT _grFifoStatMr++; #endif' in c
    i = c.index("if ((roomToReadPtr < blockSize) && H5FS_GC(gc)) { fsOn = 1; fsPolls0 = gc->stats.fifoStalls; "
                "fsT0 = _grFifoStatTsc(); }")
    loop = c.index("while (roomToReadPtr < blockSize) {", i)
    wait = c.index("if (fsOn) _grFifoStatRoomWait(gc, fsT0, gc->stats.fifoStalls - fsPolls0, "
                   "stuckPolls > 4000000UL);", loop)
    wrap = c.index("if (H5FS_GC(gc)) _grFifoStatWrap(gc, gc->cmdTransportInfo.autoBump ? "
                   "(FxU32) sizeof(FxU32) : 0);", wait)
    assert c.index("gc->cmdTransportInfo.fifoPtr = gc->cmdTransportInfo.fifoStart;", wrap) - wrap < 200


def test_the_swap_ends_the_frame_after_its_packet_and_its_read_end_is_timed_from_its_entry():
    # The swap record's t is the swap's entry (fsT0), and fifosim clamps its modelled bus at t + a:
    # a must therefore be the cycles from the ENTRY to the return of the throttle's last read of the
    # card (_grBufferNumPending always reads it). Timed from the loop's start instead (914cb72's
    # fsP0), the clamp fell before the chip-mask write the real read waited for (review, 094l).
    g = code(branch("gglide.c"))
    sw = g[g.index("GR_ENTRY(grBufferSwap, void, (FxU32 swapInterval))"):]
    sw = squash(sw[:sw.index("} /* grBufferSwap */") if "} /* grBufferSwap */" in sw else sw.index("\n}\n")])
    t0 = sw.index("const h5fs_u64 fsT0 = H5FS_GC(gc) ? _grFifoStatEvBegin() : 0;")
    loop = sw.index("while(_grBufferNumPending() > _GlideRoot.environment.swapPendingCount)", t0)
    assert "_grFifoStatTsc()" not in sw[t0:loop], "a clock read before the throttle: its a is not from the entry"
    read = sw.index("if (fsT0) fsRead = _grFifoStatTsc() - fsT0;", loop)
    grind = sw.rindex("if (!gc->cmdTransportInfo.autoBump) GR_BUMP_N_GRIND;")
    end = sw.index("if (fsT0) _grFifoStatSwapEnd(gc, fsT0, fsRead); }", grind)
    assert read < grind < end and sw.index("GR_END();", end) > end
    assert sw.count("_grFifoStatSwapEnd(") == 1
    # ... and that is what the record carries as its a
    f = squash(code(branch("fifostat.c")))
    assert "_grFifoStatSwapEnd(GrGC *gc, h5fs_u64 t0, h5fs_u64 readEnd)" in f
    assert "h5fs_ev_end(s, H5FS_T_SWAP, t0, now, h5fs_sat32(readEnd));" in f


def test_every_read_of_the_card_is_timed():
    s, l, d = code(branch("gsst.c")), code(branch("glfb.c")), code(branch("diget.c"))
    for text, fn, ty in ((s, "_grSstStatus(void)", "H5FS_T_STATUS"),
                         (s, "GR_ENTRY(grFlush, void, (void))", "H5FS_T_FLUSH"),
                         (s, "GR_ENTRY(grFinish, void, (void))", "H5FS_T_FINISH"),
                         (s, "_grSstIsBusy(void)", "H5FS_T_ISBUSY"),
                         (l, "GR_ENTRY(grLfbLock, FxBool,", "H5FS_T_LFBLOCK"),
                         (l, "GR_ENTRY(grLfbUnlock, FxBool,", "H5FS_T_LFBUNLOCK"),
                         (l, "GR_ENTRY(grLfbWriteRegion, FxBool,", "H5FS_T_LFBWRITE"),
                         (l, "GR_ENTRY(grLfbReadRegion, FxBool,", "H5FS_T_LFBREAD")):
        b = text[text.index(fn):]
        b = b[:b.index("\n}")]
        assert f"_grFifoStatEvEnd({ty}," in b, (fn, ty)
        assert "_grFifoStatEvBegin()" in b, fn
    pend = d[d.index("case GR_PENDING_BUFFERSWAPS:"):]
    pend = pend[:pend.index("break;")]
    assert pend.index("_grFifoStatEvBegin()") < pend.index("*params = _grBufferNumPending();") \
        < pend.index("_grFifoStatEvEnd(H5FS_T_PENDING, fsT0, (FxU32) *params);")
    # grLfbLock's record says whether the lock waited for idle: the type with GR_LFB_NOIDLE kept
    lock = l[l.index("GR_ENTRY(grLfbLock, FxBool,"):]
    assert "((FxU32) _type & 0xFFu)" in lock[:lock.index("\n}")]


def test_the_trace_starts_after_the_open_and_is_written_at_close_and_detach():
    s, p = code(branch("gsst.c")), code(branch("gpci.c"))
    opn = s[s.index("GR_EXT_ENTRY(grSstWinOpenExt"):]
    opn = squash(opn[:opn.index("GR_ENTRY(grSstWinClose")])
    assert opn.index("_grFifoStatClose(gc, 1);") < opn.index("trSyncInOpen = 1;")
    assert "if (_grOsdMode) _grOsdOpen(gc); #if GLIDE_FIFOSTAT _grFifoStatOpen(gc); #endif GR_END(); }" in opn
    cl = s[s.index("GR_ENTRY(grSstWinClose, FxBool, (GrContext_t context))"):]
    cl = squash(cl[:cl.index("\n}")])
    assert cl.index("if (!gc) return FXFALSE;") < cl.index("_grFifoStatClose(gc, 0);") \
        < cl.index("setThreadValue((unsigned long)gc);")
    det = squash(p[p.index("case DLL_PROCESS_DETACH:"):])
    assert det.index("#if GLIDE_FIFOSTAT _grFifoStatDetach(lpReserved != NULL); #endif grGlideShutdown();") \
        < det.index("break;")


def test_the_build_is_named_as_the_reader_expects():
    # v2: the swap record's a is timed from the swap's entry (a23e3d1); a v1 trace (914cb72) means
    # something else there, and the reader requires the C build's string exactly
    f = branch("fifostat.c")
    m = re.search(r'#define FSG_BUILD\s+"([^"]+)" FSG_TRISETUP "([^"]+)"', f)
    assert m and m.group(1) == "retro3dfx-094l-fifostat h5 glide3x " and m.group(2) == " v2"
    assert '#define FSG_TRISETUP "c-trisetup"' in f and '#define FSG_TRISETUP "asm-trisetup"' in f
    c_build = m.group(1) + "c-trisetup" + m.group(2)
    assert c_build == C_BUILD
    sim = EV / "fifosim.py"
    if not sim.exists():
        pytest.skip(f"{sim} missing - the reader's build string NOT compared")
    text = sim.read_text()
    pref = re.search(r'^BUILD_PREFIX = "([^"]+)"', text, re.M)
    assert pref and m.group(1).startswith(pref.group(1))
    exact = re.search(r'^BUILD_C = BUILD_PREFIX \+ "([^"]+)"', text, re.M)
    assert exact and pref.group(1) + exact.group(1) == c_build, "fifosim's BUILD_C is not the C build's string"


def test_the_window_copy_is_never_rewritten_once_it_is_whole():
    # 914cb72 rewrote the whole file from offset 0 at grSstWinClose and at DLL_PROCESS_DETACH after
    # the window's copy: a rewrite cut short (the game killed while it flushes) left a header naming
    # a longer file than exists, and the complete window copy was gone (review, 094l). Now the copy
    # counts as saved only once its end is set and it is flushed, and a saved copy is never rewritten.
    f = code(branch("fifostat.c"))
    c = squash(f)
    assert "static int fsgWindowSaved;" in c
    assert len(re.findall(r"\bfsgWindowSaved\s*=[^=]", f)) == 1, "one writer of the saved flag"
    w = squash(body(f, "fsgWriteFile(FxU32 why, int partial, h5fs_u64 now, h5fs_u64 pos, int processExit)\n{"))
    ser = w.index("!h5fs_serialize(&fsgLive, &fsgMeta, partial, now, pos, fsgPut, (void *) fsgFile)")
    eof = w.index("if (fsgEof && !fsgEof(fsgFile)) {", ser)
    flush = w.index("if (!FlushFileBuffers(fsgFile)) {", eof)
    saved = w.index("if (why == H5FS_H_AT_WINDOW && fsgLive.window_done) fsgWindowSaved = 1;", flush)
    for a, b in ((eof, flush), (flush, saved)):
        assert "return; }" in w[a:b], "a failed end-of-file or flush must return before the copy counts as saved"
    assert "FlushFileBuffers(fsgFile);" not in w, "the flush's result is ignored"
    assert c.count("fsgWriteFile(H5FS_H_AT_") == 3
    assert "if (!reopen && !fsgWindowSaved) fsgWriteFile(H5FS_H_AT_CLOSE, 1, fsgPauseT, fsgPausePos, 0);" in c
    assert ("if (!fsgWindowSaved && (fsgDirty || fsgMeta.writes == 0)) "
            "fsgWriteFile(H5FS_H_AT_DETACH, 1, fsgPauseT, fsgPausePos, processExit);") in c
    swap_end = squash(body(f, "_grFifoStatSwapEnd(GrGC *gc, h5fs_u64 t0, h5fs_u64 readEnd)\n{"))
    assert "if (h5fs_frame_end(s, now, pos)) { fsgWriteFile(H5FS_H_AT_WINDOW, 0, now, pos, 0);" in swap_end


# ---- the built DLL ----------------------------------------------------------------------------
OBJDUMP = shutil.which("i686-w64-mingw32-objdump")


def _staged_dll():
    dlls = sorted(EV.glob("glide3x_h5_094l_fifostat_c_*.dll"))
    if not dlls or not REF_DLL.exists() or OBJDUMP is None:
        pytest.skip("no staged 094l C DLL, no 094i reference or no mingw objdump - the BUILT DLL is NOT checked")
    assert len(dlls) == 1, dlls
    d = dlls[0]
    tag = d.stem.rsplit("_", 1)[1]
    assert hashlib.md5(d.read_bytes()).hexdigest().startswith(tag), f"{d.name}: md5 does not match its name"
    return d


def test_the_built_dll_imports_nothing_new_and_off_adds_only_the_designed_tests():
    d = _staged_dll()

    def imports(p):
        # objdump -p: "\tDLL Name: X", then "\t<vma>  <ordinal or <none>>  <hint>  <name>" per import
        out = subprocess.run([OBJDUMP, "-p", str(p)], capture_output=True, text=True, check=True).stdout
        names, dll = set(), None
        for line in out.splitlines():
            m = re.match(r"\s*DLL Name: (\S+)", line)
            if m:
                dll = m.group(1).lower()
                continue
            m = re.match(r"\s+[0-9a-f]+\s+(?:<none>|\d+)\s+[0-9a-f]+\s+(\S+)$", line)
            if dll and m:
                names.add((dll, m.group(1)))
        return names
    mine, ref = imports(d), imports(REF_DLL)
    # 094i C imports 105 names from 6 DLLs: an empty or short parse would compare nothing (the first
    # version of this test parsed none - its regex expected a number where objdump prints <none>)
    assert len(ref) >= 100 and len({x for x, _ in ref}) == 6, sorted(ref)[:5]
    assert mine == ref, (sorted(mine - ref), sorted(ref - mine))
    # the build the reader requires, NUL-terminated in the image (a v1 build times the swap otherwise)
    assert (C_BUILD + "\0").encode() in d.read_bytes(), f"{d.name} is not {C_BUILD!r}"
    r = subprocess.run([sys.executable, str(EV / "checks" / "offcost.py"), str(REF_DLL), str(d),
                        "--show", "_grCullMode@4", "--show", "__grDrawTriangleList@16"],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr
    out = r.stdout
    w = re.search(r"writes of ON \(only fifostat\.c may write it\): (.*)", out)
    writers = dict(x.rsplit(" ", 1) for x in w.group(1).split(", "))
    assert set(writers) == {"__grFifoStatOpen", "_fsgPause.isra.0"} or \
        all(("FifoStat" in k or k.startswith("_fsg")) for k in writers), writers
    assert "=== _grCullMode@4: 33 -> 33 instructions, ON tests 0" in out
    tri = re.search(r"=== __grDrawTriangleList@16: (\d+) -> (\d+) instructions, ON tests (\d+)", out)
    assert tri and tri.group(3) == "2", out[-2000:]
