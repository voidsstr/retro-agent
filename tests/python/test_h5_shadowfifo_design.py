"""Shadow-FIFO design (b): the facts in 3dfx's code and in our evidence that it rests on (clean-room lane).

voodoo-cleanroom/docs/research/v5-1222/shadow-fifo.md (2026-12-22) designs a cached shadow of the
command FIFO for our h5 Glide on the V5 6000 (fork voidsstr/retro3dfx-glide, on retro3dfx-094i
2b5366c): packets are built in cached memory and copied to the card no faster than the PCI bus
drains them. Nothing is built yet. An adversarial review of the first draft found that it:
  1. drained the window of an LFB lock with "cap = 0". The cap is enforced at the room check,
     BEFORE the packet's stores, so each Glide call's last packet would stay in the mirror while
     the application wrote the LFB (major). The fix is a write-through at the packet end, the
     release GR_CHECK_SIZE() hook;
  2. counted the leads twice in the RtCW gain model and used too few triangles;
  3. missed that _grLfbUnlock writes packets after its entry and then toggles the SLI read
     setting (glfb.c:2164) with no drain;
  4. listed the FIFO writers incompletely;
  5. bounded MakeRoom's deadlock by the cap plus ONE packet, but MakeRoom runs before the cap is
     enforced.

The corrected design holds only while 3dfx's code keeps the shape it was read in, and nothing else
re-checks that shape when the code moves. So this file checks, against 2b5366c itself:
  * the room check runs MakeRoom before its fence branch, and publishes nothing (findings 1, 5);
  * the release GR_CHECK_SIZE() is empty, and GR_END() / GR_RETURN() carry it (finding 1);
  * from all 28 C files PREPROCESSED with Makefile.mingw's release defines: the publishes of
    fifoPtr, counted by the macro at their source line (the inventory of the document's section 2.5,
    finding 4); every packet publish reaches a GR_CHECK_SIZE() before a return, a goto, the next
    room check or the end of its function, after a room check in the same function; the publishes
    that do not are MakeRoom's, the attach's and the open's; exactly two packets are closed only
    through GR_END() (finding 1, the write-through's premise);
  * _grLfbLock / _grLfbUnlock write their own packets with the lock count at 0, a GR_LFB_NOIDLE lock
    has no drain after them, and the unlock's last SLI toggle follows its packets with no drain
    (findings 1, 3); nothing else writes the count but the exported functions' forced-32-bit hack,
    which hands out a malloc'd copy and writes no packet; the OSD reads the count too;
  * every built DA_END is followed by GR_CHECK_SIZE(), and the xtexdl_def.c pads are Mac-only
    (the parts of the review's findings 1 and 4 that the document answers with evidence);
and, against the evidence files, the RtCW arithmetic of the document's section 7.1 (finding 2); and
that the document states the corrected version of each.

Every checker is a plain function of text that returns its problems, so a mutation check can feed
it a planted wrong version. The fork is read from git objects (`git show 2b5366c:<path>`), from this
checkout's voodoo-cleanroom/build clone or the main tree's (H5SF_GLIDE_CLONE names another); the
preprocessed walk also needs i686-w64-mingw32-gcc. Without them the tests SKIP loudly.
"""
import bisect
import collections
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
DOC = CR / "docs" / "research" / "v5-1222" / "shadow-fifo.md"
EVID = CR / "vcr-kmd" / "evidence"
STATS = EVID / "perf_1219" / "rtcw" / "gs_rtcw16q.jsonl"
RTMODES = EVID / "perf_1221" / "rtmodes" / "README.md"
OVERLAP = EVID / "perf_1221" / "overlap" / "README.md"
OVERLAP2 = EVID / "perf_1221" / "overlap2" / "README.md"

BASE = "2b5366c636cfde8fdf0b79e762f4fac5e2127066"   # retro3dfx-094i: the design's base
SRC = "glide3x/h5/glide3/src"
GIT = shutil.which("git")
MINGW = shutil.which("i686-w64-mingw32-gcc")


def _clone():
    if GIT is None:
        return None
    cands = []
    if os.environ.get("H5SF_GLIDE_CLONE"):
        cands.append(Path(os.environ["H5SF_GLIDE_CLONE"]))
    for cr in (CR, fss.MAIN_CR):
        for name in ("retro3dfx-glide", "retro3dfx-glide-094i"):
            cands.append(cr / "build" / name)
    for c in cands:
        if (c / ".git").exists() and fss.has_ref(c, BASE):
            return c
    return None


CLONE = _clone()


def src(name):
    """A file of glide3/src (or a repo path with a slash) at 2b5366c."""
    if CLONE is None:
        pytest.skip(f"no retro3dfx-glide clone holding {BASE[:7]} - the shadow FIFO's source facts are NOT checked")
    return fss.show(CLONE, BASE, name if "/" in name else f"{SRC}/{name}")


def doc():
    assert DOC.is_file(), f"{DOC} is missing: the design this file pins is gone"
    return DOC.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------------------------
# text helpers
# ---------------------------------------------------------------------------------------------

def macro_defs(text, name):
    """[(line, text)] of every `#define name...` with its continuation lines, in order."""
    out, ls = [], text.split("\n")
    pat = re.compile(r"^\s*#\s*define\s+" + re.escape(name) + r"(?![\w])")
    for i, line in enumerate(ls):
        if pat.match(line):
            j, body = i, [line]
            while ls[j].rstrip().endswith("\\") and j + 1 < len(ls):
                j += 1
                body.append(ls[j])
            out.append((i + 1, "\n".join(body)))
    return out


def blank_strings(text):
    """String literals' contents blanked, offsets kept (a hwcTrace message naming grFinish is not a
    call to it)."""
    return re.sub(r'"(?:[^"\\\n]|\\.)*"', lambda m: '"' + " " * (len(m.group(0)) - 2) + '"', text)


def function_span(t, header):
    """(start, end) offsets in `t` of the C function whose definition matches the regex `header`:
    from the header to the matching close brace. A prototype (a `;` before the first `{`) is
    skipped. None if absent."""
    for m in re.finditer(header, t):
        i = t.find("{", m.end())
        if i < 0 or ";" in t[m.end():i]:
            continue
        depth = 0
        for j in range(i, len(t)):
            if t[j] == "{":
                depth += 1
            elif t[j] == "}":
                depth -= 1
                if depth == 0:
                    return m.start(), j + 1
    return None


def function_text(text, header):
    """(line of the header, text of the function) for the C function whose definition matches the
    regex `header`, with comments and string literals blanked; (None, "") if absent."""
    t = blank_strings(fss.strip_comments(text))
    sp = function_span(t, header)
    if sp is None:
        return None, ""
    return t.count("\n", 0, sp[0]) + 1, t[sp[0]:sp[1]]


def block_after(text, pos):
    """The {...} block that starts at the first '{' at or after pos."""
    i = text.find("{", pos)
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return i, j + 1
    return i, len(text)


def cond_stack(text, lineno):
    """The preprocessor conditionals around line `lineno` (1-based), outermost first, each as
    (line of its #if, the #if line, the line of the branch in force)."""
    stack = []
    for n, line in enumerate(text.split("\n")[:lineno - 1], 1):
        d = line.strip()
        if re.match(r"#\s*if", d):
            stack.append((n, d, d))
        elif re.match(r"#\s*(elif|else)", d) and stack:
            stack[-1] = (stack[-1][0], stack[-1][1], d)
        elif re.match(r"#\s*endif", d) and stack:
            stack.pop()
    return stack


# FIFO writers a drain must not have between itself and the access it protects: the packet macros
# and the functions that write packets (_grEnableSliCtrl: REG_GROUP_*, gsst.c:4072-4138;
# _grSstOrigin: GR_SET)
FIFO_WRITER = re.compile(r"\b(GR_SET_EXPECTED_SIZE|GR_SET|GR_SETF|GR_SET_INDEX|REG_GROUP_BEGIN|"
                         r"_grEnableSliCtrl|_grSstOrigin|_grChipMask)\s*\(")
DRAIN = re.compile(r"\b(grFinish|grFlush)\s*\(")


# ---------------------------------------------------------------------------------------------
# checkers: plain functions of text, returning their problems
# ---------------------------------------------------------------------------------------------

def check_room_check(fxcmd):
    """Findings 1 and 5. The packet-FIFO GR_CHECK_FOR_ROOM (fxcmd.h:299-312) calls MakeRoom when
    fifoRoom is short, THEN the fence branch, and stores nothing itself: the packet's stores come
    after the macro. So a backlog cap enforced in the room check acts before the packet is written
    (the packet is left in the mirror), and MakeRoom sees the backlog before the cap is applied
    (the deadlock bound is cap + 2 x largest packet)."""
    defs = [(n, b) for n, b in macro_defs(fxcmd, "GR_CHECK_FOR_ROOM") if "_grCommandTransportMakeRoom" in b]
    if len(defs) != 1:
        return [f"expected one GR_CHECK_FOR_ROOM that calls MakeRoom, found {len(defs)}"]
    n, body = defs[0]
    probs = []
    mr = body.find("_grCommandTransportMakeRoom(")
    fence = body.find("GR_CHECK_FOR_FENCE(")
    if fence < 0:
        probs.append(f"GR_CHECK_FOR_ROOM (fxcmd.h:{n}) no longer makes the fence check")
    elif fence < mr:
        probs.append(f"GR_CHECK_FOR_ROOM (fxcmd.h:{n}) now runs the fence branch before MakeRoom")
    if not re.search(r"if\s*\(\s*gc->cmdTransportInfo\.fifoRoom\s*<\s*\(FxI32\)\s*writeSize\s*\)", body):
        probs.append("MakeRoom is no longer called only when fifoRoom < writeSize")
    if re.search(r"fifoPtr\s*(\+\+|\+=|-=|=(?!=))|SET_FIFO|\*\s*gc->cmdTransportInfo\.fifoPtr", body):
        probs.append("the room check now writes the FIFO or moves fifoPtr")
    return probs


def check_packet_end_hooks(fxcmd, fxglide):
    """Finding 1. The write-through drains at the packet end: the release GR_CHECK_SIZE() is empty
    today (fxcmd.h:368), so the shadow can define it; GR_END() and GR_RETURN() carry it
    (fxglide.h:3197, :3199-3207), which is the only packet end of two packets (see the walk). The
    debug build pairs every GR_SET_EXPECTED_SIZE with a GR_CHECK_SIZE (fxcmd.h:338-360)."""
    probs = []
    defs = macro_defs(fxcmd, "GR_CHECK_SIZE")
    empty = [n for n, b in defs if re.fullmatch(r"\s*#\s*define\s+GR_CHECK_SIZE\(\)\s*", b)]
    if len(empty) != 1:
        probs.append(f"expected one empty (release) GR_CHECK_SIZE(), found {len(empty)}")
    checked = [n for n, b in defs if "gc->counter = gc->expected_counter = 0" in b]
    if len(checked) != 1:
        probs.append("the debug GR_CHECK_SIZE() no longer resets the size counters")
    exp = [b for n, b in macro_defs(fxcmd, "GR_SET_EXPECTED_SIZE") if "ASSERT(gc->counter == 0)" in b]
    if len(exp) != 1:
        probs.append("the debug GR_SET_EXPECTED_SIZE no longer asserts that the last packet was closed")
    end = macro_defs(fxglide, "GR_END")
    if len(end) != 1 or "GR_CHECK_SIZE()" not in end[0][1]:
        probs.append("GR_END() no longer contains GR_CHECK_SIZE()")
    ret = macro_defs(fxglide, "GR_RETURN")
    if len(ret) != 1:
        probs.append(f"expected one GR_RETURN, found {len(ret)}")
    else:
        b = ret[0][1]
        r = b.find("return val")
        for need in ("GR_CHECK_SIZE()", "GR_END()"):
            i = b.find(need)
            if i < 0 or (r >= 0 and i > r):
                probs.append(f"GR_RETURN no longer reaches {need} before it returns")
    return probs


def check_unlock(glfb):
    """Findings 1 and 3. _grLfbUnlock zeroes lfbLockCount, writes its own packets (colBufferAddr,
    the stride, zaColor/fbzMode, renderMode, _grEnableSliCtrl), restores the count after them, and
    then toggles the SLI read setting: grFinish + hwcSLIReadEnable while another lock is held, or
    hwcSLIReadDisable with NO drain (glfb.c:2164). So a drain at its entry does not cover :2164,
    and the design adds a second drain after the count is restored."""
    probs = []
    at, body = function_text(glfb, r"static\s+FxBool\s+_grLfbUnlock\s*\(")
    if not body:
        return ["_grLfbUnlock not found"]
    zero = re.search(r"lfbLockCount\s*=\s*0\s*;", body)
    writers = [m.start() for m in FIFO_WRITER.finditer(body)]
    restore = re.search(r"lfbLockCount\s*=\s*lockCount\s*-\s*1\s*;", body)
    toggles = [m.start() for m in re.finditer(r"\bhwcSLIReadDisable\s*\(", body)]
    if not zero or not writers or not restore or len(toggles) < 2:
        return ["_grLfbUnlock no longer has the shape zero / packets / restore / toggles"]
    if zero.start() > writers[0]:
        probs.append("_grLfbUnlock writes a packet before it zeroes the lock count")
    if restore.start() < writers[-1]:
        probs.append("_grLfbUnlock writes a packet after it restores the lock count")
    if len(writers) < 5:
        probs.append(f"_grLfbUnlock writes only {len(writers)} FIFO calls")
    last = toggles[-1]
    if last < restore.start():
        probs.append("the unlock's last SLI toggle no longer follows its packets")
    els = body.rfind("else", 0, last)
    branch = body.rfind("lfbLockCount != 0", 0, last)
    if els < 0 or branch < 0 or not (restore.start() < branch < els < last):
        probs.append("the unlock's last SLI toggle is no longer the else-branch of `lfbLockCount != 0`")
    else:
        if DRAIN.search(body, writers[-1], branch):
            probs.append("a drain now sits between the unlock's packets and its SLI toggles")
        if DRAIN.search(body, els, last):
            probs.append("the unlock's hwcSLIReadDisable (glfb.c:2164) is now preceded by a drain")
        if not DRAIN.search(body, branch, els):
            probs.append("the `lfbLockCount != 0` branch no longer finishes before hwcSLIReadEnable")
    return probs


def check_lock(glfb):
    """Finding 1 (the lock's row). _grLfbLock zeroes lfbLockCount (glfb.c:1613), writes its own
    packets (lfbMode, the fbzMode group, colBufferAddr, _grSstOrigin), and drains only inside
    `if (idleLockP)` (grFinish, :1879-1899): a GR_LFB_NOIDLE lock returns with its packets written
    and no drain, so the design drains unconditionally before :1879. The count is set after the
    SLI read enable (:1903, :1932)."""
    probs = []
    at, body = function_text(glfb, r"static\s+FxBool\s+_grLfbLock\s*\(")
    if not body:
        return ["_grLfbLock not found"]
    zero = re.search(r"lfbLockCount\s*=\s*0(x00UL)?\s*;", body)
    writers = [m.start() for m in FIFO_WRITER.finditer(body)]
    idle = re.search(r"if\s*\(\s*idleLockP\s*\)", body)
    enable = re.search(r"\bhwcSLIReadEnable\s*\(", body)
    setc = re.search(r"lfbLockCount\s*=\s*lockCount\s*\+\s*1\s*;", body)
    if not (zero and writers and idle and enable and setc):
        return ["_grLfbLock no longer has the shape zero / packets / idle block / enable / count"]
    if zero.start() > writers[0]:
        probs.append("_grLfbLock writes a packet before it zeroes the lock count")
    if writers[-1] > idle.start():
        probs.append("_grLfbLock writes a packet after its idle block")
    b0, b1 = block_after(body, idle.end())
    drains = [m.start() for m in DRAIN.finditer(body, writers[-1], enable.start())]
    if not drains:
        probs.append("_grLfbLock no longer finishes in its idle block")
    if any(not (b0 < d < b1) for d in drains):
        probs.append("_grLfbLock now drains outside `if (idleLockP)`: a NOIDLE lock is drained already")
    if not (enable.start() < setc.start()):
        probs.append("_grLfbLock sets the lock count before its SLI read enable")
    if "idleLockP = ((type & GR_LFB_NOIDLE) == 0)" not in body:
        probs.append("idleLockP no longer means `not GR_LFB_NOIDLE`")
    return probs


LOCK_FUNCS = {"_grLfbLock": r"static\s+FxBool\s+_grLfbLock\s*\(",
              "_grLfbUnlock": r"static\s+FxBool\s+_grLfbUnlock\s*\(",
              "grLfbLock": r"GR_ENTRY\s*\(\s*grLfbLock\s*,",
              "grLfbUnlock": r"GR_ENTRY\s*\(\s*grLfbUnlock\s*,"}


def check_lock_count_writers(glfb):
    """Finding 1 (the lock window). lfbLockCount is written only by _grLfbLock, _grLfbUnlock and the
    forced-32-bit hack of the exported grLfbLock / grLfbUnlock (glfb.c:1976-2035, :2202-2247). The
    hack hands the application a malloc'd copy (`info->lfbPtr = forced_32bpp_lock_buffer`), never
    the LFB, fills it through grLfbReadRegionOrigin (whose _grLfbLock / _grLfbUnlock carry the
    drains), and writes no packet: while it holds the count the write-through is on for nothing.
    Two writes in each wrapper's hack, as the document cites them (:1995, :2029, :2217, :2242)."""
    probs = []
    t = blank_strings(fss.strip_comments(glfb))
    spans = {n: function_span(t, h) for n, h in LOCK_FUNCS.items()}
    for n, sp in spans.items():
        if sp is None:
            probs.append(f"{n} not found in glfb.c")
    if probs:
        return probs
    per = collections.Counter()
    for m in re.finditer(r"lfbLockCount\s*(?:\+\+|--|[-+]?=(?!=))", t):
        owner = [n for n, (a, b) in spans.items() if a <= m.start() < b]
        if not owner:
            probs.append(f"glfb.c:{t.count(chr(10), 0, m.start()) + 1} writes lfbLockCount outside the lock functions")
        else:
            per[owner[0]] += 1
    for n, call in (("grLfbLock", "_grLfbLock("), ("grLfbUnlock", "_grLfbUnlock(")):
        a, b = spans[n]
        body = t[a:b]
        end = body.rfind("return " + call)
        if end < 0:
            probs.append(f"{n} no longer ends by calling {call[:-1]}")
            continue
        hack = body[:end]
        if FIFO_WRITER.search(hack) or DRAIN.search(hack):
            probs.append(f"{n}'s forced-32-bit hack now writes a packet or drains")
        for ptr in re.finditer(r"info->lfbPtr\s*=\s*([^;]*);", hack):
            if ptr.group(1).strip() != "forced_32bpp_lock_buffer":
                probs.append(f"{n}'s hack hands the application {ptr.group(1).strip()!r}, not its malloc'd copy")
        if per[n] != 2:
            probs.append(f"{n}'s hack writes lfbLockCount {per[n]} times, the document cites 2")
    if not re.search(r"forced_32bpp_lock_buffer\s*=\s*malloc\s*\(", t):
        probs.append("the hack's copy is no longer malloc'd")
    defs = []
    for m in re.finditer(r"static\s+FxBool\s+grLfbReadRegionOrigin\s*\([^;{]*\)\s*\{", t):
        # the second definition (glfb.c:2933) is the PowerPC one, in `#if !__POWERPC__`'s #else
        stack = cond_stack(t, t.count("\n", 0, m.start()) + 1)
        if not any("__POWERPC__" in iff and br.startswith("#else") for _, iff, br in stack):
            defs.append(m)
    if len(defs) != 1:
        probs.append(f"{len(defs)} x86 definitions of grLfbReadRegionOrigin, the design read 1")
    for m in defs:
        a, b = block_after(t, m.end() - 1)
        if "_grLfbLock(" not in t[a:b] or "_grLfbUnlock(" not in t[a:b]:
            probs.append(f"grLfbReadRegionOrigin (glfb.c:{t.count(chr(10), 0, m.start()) + 1}) no longer reads "
                         "inside _grLfbLock/_grLfbUnlock")
    return probs


def check_lock_count_readers(files, gosd_c, gosd_h):
    """Finding 1. The first draft said lfbLockCount "gates nothing else". The OSD reads it too: it
    draws nothing while a lock is held (gosd.c:713-716, gosd.h:233). `files` are the h5 files that
    name lfbLockCount."""
    probs = []
    want = {f"{SRC}/glfb.c", f"{SRC}/fxglide.h", f"{SRC}/fxgasm.c", f"{SRC}/gosd.c"}
    if set(files) != want:
        probs.append(f"lfbLockCount is named by {sorted(set(files))}, the design read {sorted(want)}")
    if not re.search(r"gosd_frame\s*\((?:[^;]*?)gc->cmdTransportInfo\.lfbLockCount", gosd_c, re.S):
        probs.append("the OSD no longer passes lfbLockCount to gosd_frame")
    if not re.search(r"if\s*\(\s*lfbLocks\s*\)\s*return\s+GOSD_FRAME_LFB\s*;", gosd_h):
        probs.append("gosd_frame no longer skips its frame while a lock is held")
    return probs


def check_da_end(gdraw):
    """Finding 1's sub-claim that DA_END needs a hook of its own: it does not. Every DA_END is
    followed at once by GR_CHECK_SIZE(); the one at gdraw.c:542 is inside
    `#ifndef FX_GLIDE_H5_CSIM` (:466), which the Makefile defines, so four are built."""
    probs = []
    t = fss.strip_comments(gdraw)
    ends = [m for m in re.finditer(r"\bDA_END\s*;", t)]
    if not ends:
        return ["no DA_END in gdraw.c"]
    built = 0
    for m in ends:
        line = t.count("\n", 0, m.start()) + 1
        nxt = re.match(r"\s*GR_CHECK_SIZE\s*\(\s*\)\s*;", t[m.end():])
        if not nxt:
            probs.append(f"the DA_END at gdraw.c:{line} is not followed by GR_CHECK_SIZE()")
        if any(re.match(r"#\s*ifndef\s+FX_GLIDE_H5_CSIM\b", br) for _, _, br in cond_stack(t, line)):
            continue
        built += 1
    if built != 4:
        probs.append(f"{built} DA_END outside `#ifndef FX_GLIDE_H5_CSIM`, the design counted 4")
    return probs


def check_mac_pads(xtexdl, makefile):
    """Finding 4's xtexdl part. The `*fifoPtr++` alignment pads of xtexdl_def.c (:357, :518) sit
    inside `#if macintosh` (:334, :495): no x86 build compiles them."""
    probs = []
    xtexdl = fss.strip_comments(xtexdl)
    pads = [n for n, line in enumerate(xtexdl.split("\n"), 1) if re.search(r"fifoPtr\s*\+\+", line)]
    if len(pads) != 2:
        probs.append(f"xtexdl_def.c has {len(pads)} fifoPtr++ pads, the design read 2")
    for n in pads:
        st = cond_stack(xtexdl, n)
        if not any(re.match(r"#\s*if\s+macintosh\b", br) for _, _, br in st):
            probs.append(f"the xtexdl_def.c pad at :{n} is no longer inside `#if macintosh`")
    if re.search(r"\bmacintosh\b", makefile):
        probs.append("Makefile.mingw now mentions macintosh")
    return probs


# ---------------------------------------------------------------------------------------------
# the preprocessed walk (finding 4's inventory, finding 1's premise)
# ---------------------------------------------------------------------------------------------

# Makefile.mingw's unconditional CDEFS, its C-setup define and build-stack.sh's OPTFLAGS (GLIDEOPT)
CDEFS = ("-D__WIN32__ -DFX_DLL_ENABLE -DHWC_ACCESS_DDRAW=1 -DHWC_EXT_INIT=1 -DGLIDE_ALT_TAB=1 -DBETA=1 "
         "-DHWC_MINIVDD_HACK=1 -DWIN40COMPAT=1 -DWINXP_ALT_TAB_FIX=1 -DWINXP_SAFER_ALT_TAB_FIX=1 "
         "-DNEED_MSGFILE_ASSIGN -UWINNT -DGLIDE3 -DGLIDE3_ALPHA -DGLIDE_HW_TRI_SETUP=1 -DGLIDE_INIT_HWC "
         "-DGLIDE_PACKED_RGB=0 -DGLIDE_PACKET3_TRI_SETUP=1 -DGLIDE_TRI_CULLING=1 -DUSE_PACKET_FIFO=1 "
         "-DGLIDE_CHECK_CONTEXT -DH3 -DFX_GLIDE_H5_CSIM=1 -DFX_GLIDE_NAPALM=1 -DGLIDE_PLUG -DGLIDE_SPLASH").split()
C_SETUP = "-DGLIDE_USE_C_TRISETUP"
OPT = "-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse".split()
C_FILES = ("fifo distate gstrip distrip diget gsplash g3df gu gpci diglide disst ditex gsfc gbanner gosd "
           "gerror gaa gdraw gglide glfb gsst gtex gtexdl gaaf xtexdl_def gxdraw gthread winsurf").split()
MINIHWC_C = ("hwcio", "gdebug", "minihwc", "hwcaaf", "win_mode")
EXPORT = (SRC, "glide3x/h5/minihwc", "glide3x/h5/incsrc", "swlibs/fxmisc", "swlibs/newpci/pcilib",
          "swlibs/fxmemmap", "swlibs/texus2/lib")


def make_cdefs(makefile):
    """The CDEFS tokens Makefile.mingw sets outside every make conditional, and whether the
    C triangle setup's define is the else-branch of `ifeq ($(USE_X86),1)`."""
    toks, depth = [], 0
    for line in makefile.split("\n"):
        s = line.strip()
        if re.match(r"(ifdef|ifndef|ifeq|ifneq)\b", s):
            depth += 1
        elif s == "endif":
            depth -= 1
        elif depth == 0:
            m = re.match(r"CDEFS\s*\+?=\s*(.*)$", s)
            if m:
                toks += m.group(1).split()
    csetup = re.search(r"ifeq \(\$\(USE_X86\),1\)\nCFLAGS \+= -DGL_X86\nelse\nCFLAGS \+= -DGLIDE_USE_C_TRISETUP\nendif",
                       makefile)
    return toks, bool(csetup)


def make_objects(makefile):
    """The unconditional GLIDE_OBJECTS list and the C build's additions (gxdraw.o, then gthread.o,
    winsurf.o and the minihwc objects), as base names."""
    first = re.search(r"^GLIDE_OBJECTS = \\\n((?:\t[^\n]*\\\n)*\t[^\n]*)\n", makefile, re.M)
    names = re.findall(r"\t(\S+)\.o", first.group(1)) if first else []
    if re.search(r"^else\nGLIDE_OBJECTS \+= \\\n\tgxdraw\.o\nendif", makefile, re.M):
        names.append("gxdraw")
    last = re.search(r"^GLIDE_OBJECTS \+= \\\n\tgthread\.o \\\n((?:\t[^\n]*\\\n)*\t[^\n]*)\n", makefile, re.M)
    if last:
        names.append("gthread")
        names += re.findall(r"\t(\S+)\.o", last.group(1))
    return names


def plant_markers(fxcmd, fxglide):
    """The two headers with markers the walk can see: __SF_ROOM() at the top of the room check,
    __SF_EXIT() as the release GR_CHECK_SIZE(), and __SF_EXIT_END() where GR_END() / GR_RETURN()
    call it - so a packet closed only through them is told apart."""
    a, n1 = re.subn(r"(#define GR_CHECK_FOR_ROOM\(__n, __p\) \\\n)do \{ \\", r"\1do { __SF_ROOM(); \\", fxcmd)
    a, n2 = re.subn(r"^#  define GR_CHECK_SIZE\(\)[ \t]*$", "#  define GR_CHECK_SIZE() __SF_EXIT()", a, flags=re.M)
    b, n3 = re.subn(r"#define GR_END\(\)(\s*)\{GR_CHECK_SIZE\(\);", r"#define GR_END()\1{__SF_EXIT_END();", fxglide)
    rb = macro_defs(b, "GR_RETURN")
    n4 = 0
    if len(rb) == 1:
        new = rb[0][1].replace("GR_CHECK_SIZE();", "__SF_EXIT_END();")
        n4 = rb[0][1].count("GR_CHECK_SIZE();")
        b = b.replace(rb[0][1], new)
    assert (n1, n2, n3, n4) == (1, 1, 1, 1), f"the markers did not land once each: {(n1, n2, n3, n4)}"
    return a, b


LINEMARK = re.compile(r'^# (\d+) "([^"]*)"[^\n]*$', re.M)
TOKEN = re.compile(r"__SF_ROOM\s*\(\s*\)|__SF_EXIT_END\s*\(\s*\)|__SF_EXIT\s*\(\s*\)"
                   r"|(?:->|\.)\s*fifoPtr\s*(?P<op>\+\+|\+=|-=|=(?!=))|\breturn\b|\bgoto\b|[{}]")
ATTR = re.compile(r"__attribute__\s*\(\(.*?\)\)", re.S)
FIRST_CALL = re.compile(r"([A-Za-z_]\w*)\s*\(")


def walk(text):
    """Every write of fifoPtr in one preprocessed file, in order, each as a dict: file, line,
    func, kind ('publish', or 'store' for a store THROUGH it such as the wrap's `*fifoPtr = jump`),
    room (a room check came earlier in the function), closed ('exit' = a GR_CHECK_SIZE(), 'end' =
    only the one inside GR_END()/GR_RETURN(), None), and for an unclosed one `left` (what came
    first: 'return', 'goto', 'room', 'function end') and `at` (where). The order is the text's,
    not control flow: a branch that publishes and leaves shows up as the return or goto it leaves
    by."""
    marks = [(m.end() + 1, int(m.group(1)), m.group(2)) for m in LINEMARK.finditer(text)]
    starts = [m[0] for m in marks]

    def where(off):
        i = bisect.bisect_right(starts, off) - 1
        st, line, fn = marks[i]
        return os.path.basename(fn), line + text.count("\n", st, off)

    body = LINEMARK.sub(lambda m: " " * len(m.group(0)), text)
    out, depth, func, pending, room = [], 0, None, [], False
    for m in TOKEN.finditer(body):
        t = m.group(0)
        if t == "{":
            if depth == 0:
                st = max(body.rfind(";", 0, m.start()), body.rfind("}", 0, m.start()))
                fm = FIRST_CALL.search(ATTR.sub(" ", body[st + 1:m.start()]))
                func, pending, room = (fm.group(1) if fm else None), [], False
            depth += 1
            continue
        if t == "}":
            depth -= 1
            if depth == 0:
                for p in pending:
                    p["left"], p["at"] = "function end", where(m.start())
                pending, func = [], None
            continue
        if depth == 0:
            continue
        if t.startswith("__SF_ROOM"):
            for p in pending:
                p["left"], p["at"] = "room", where(m.start())
            pending, room = [], True
        elif t.startswith("__SF_EXIT"):
            for p in pending:
                p["closed"] = "end" if t.startswith("__SF_EXIT_END") else "exit"
            pending = []
        elif "fifoPtr" in t:
            j = m.start()
            while j > 0 and (body[j - 1].isalnum() or body[j - 1] in "_ \t\n.->"):
                j -= 1
            deref = j > 0 and body[j - 1] == "*"
            f, line = where(m.start())
            p = {"file": f, "line": line, "func": func, "room": room, "closed": None,
                 "kind": "store" if deref and m.group("op") != "++" else "publish"}
            out.append(p)
            if p["kind"] == "publish":
                pending.append(p)
        else:                                   # return, goto
            for p in pending:
                p["left"], p["at"] = t, where(m.start())
            pending = []
    return out


MACRO = re.compile(r"\b(REG_GROUP_END|GR_SET_INDEX|GR_SETF_INDEX|GR_SETF|GR_SET16|GR_SET_WAX|GR_SET|"
                   r"LINEAR_WRITE_END|TRI_END|DA_END|GR_TEX_FLUSH_PRE|GR_TEX_FLUSH_POST)\b")
GROUP = {"GR_TEX_FLUSH_PRE": "GR_TEX_FLUSH", "GR_TEX_FLUSH_POST": "GR_TEX_FLUSH"}

# The document's section 2.5, as numbers: publishes per macro at its source line in the C build
INVENTORY = {"REG_GROUP_END": 147, "GR_SET": 30, "GR_SET_INDEX": 2, "LINEAR_WRITE_END": 27,
             "TRI_END": 16, "GR_TEX_FLUSH": 6, "DA_END": 4}
# ... and the publishes that are not a packet macro's
DIRECT = {
    ("fifo.c", 867, "_grCommandTransportMakeRoom"),    # windowed flush's reset (windowed only)
    ("fifo.c", 967, "_grCommandTransportMakeRoom"),    # noHW reset (FX_GLIDE_NO_HW only)
    ("fifo.c", 1167, "_grCommandTransportMakeRoom"),   # bump-mode jump stores (autoBump off only)
    ("fifo.c", 1168, "_grCommandTransportMakeRoom"),
    ("fifo.c", 1197, "_grCommandTransportMakeRoom"),   # the wrap: fifoPtr = fifoStart
    ("gsfc.c", 505, "_grSurfaceAttachFifo"),           # windowed attach (windowed only)
    ("gsst.c", 2851, "grSstWinOpenExt"),               # the open
    ("gxdraw.c", 398, "_grDrawTriangleList"),          # TRILIST, the one packet writer outside a macro
}
STORES = {("fifo.c", 1177, "_grCommandTransportMakeRoom")}   # the wrap's jump, stored at *fifoPtr
# Publishes with no GR_CHECK_SIZE() after them, and where they leave
UNCLOSED = {
    ("fifo.c", 867): ("goto", ("fifo.c", 925)),
    ("fifo.c", 967): ("return", ("fifo.c", 969)),
    ("fifo.c", 1167): ("goto", ("fifo.c", 1208)),
    ("fifo.c", 1168): ("goto", ("fifo.c", 1208)),
    ("fifo.c", 1197): ("goto", ("fifo.c", 1208)),
    ("gsfc.c", 505): ("return", ("gsfc.c", 562)),
    ("gsst.c", 2851): ("return", ("gsst.c", 2862)),
}
# Packets closed only by the GR_CHECK_SIZE() inside GR_END() / GR_RETURN()
END_ONLY = {("gaa.c", 526, "grAADrawTriangle"), ("gaa.c", 527, "grAADrawTriangle"),
            ("gsst.c", 3501, "_grSstResetPerfStats")}


def classify(writes, sources):
    """(Counter of packet-macro publishes, set of the other publishes, set of stores-through)."""
    cnt, direct, stores = collections.Counter(), set(), set()
    for w in writes:
        key = (w["file"], w["line"], w["func"])
        if w["kind"] == "store":
            stores.add(key)
            continue
        line = sources[w["file"]].split("\n")[w["line"] - 1] if w["file"] in sources else ""
        m = MACRO.search(line)
        if m:
            cnt[GROUP.get(m.group(1), m.group(1))] += 1
        else:
            direct.add(key)
    return cnt, direct, stores


def check_walk(writes, sources):
    """Finding 4 (the inventory) and finding 1's premise (every packet publish is closed by a
    GR_CHECK_SIZE(), after a room check in its function; two packets only through GR_END())."""
    probs = []
    cnt, direct, stores = classify(writes, sources)
    if dict(cnt) != INVENTORY:
        probs.append(f"publishes per macro {dict(cnt)}, the design's section 2.5 says {INVENTORY}")
    if direct != DIRECT:
        probs.append(f"publishes outside the packet macros: new {sorted(direct - DIRECT)}, "
                     f"gone {sorted(DIRECT - direct)}")
    if stores != STORES:
        probs.append(f"stores through fifoPtr {sorted(stores)}, the design read {sorted(STORES)}")
    keys = [(w["file"], w["line"], w["func"]) for w in writes]
    dup = [k for k, n in collections.Counter(keys).items() if n > 1]
    if dup:
        probs.append(f"one source line publishes twice: {dup}")
    unclosed = {(w["file"], w["line"]): (w.get("left"), w.get("at")) for w in writes
                if w["kind"] == "publish" and w["closed"] is None}
    if unclosed != UNCLOSED:
        probs.append(f"publishes not closed by GR_CHECK_SIZE(): {sorted(unclosed.items())}, "
                     f"the design allows {sorted(UNCLOSED.items())}")
    end_only = {(w["file"], w["line"], w["func"]) for w in writes if w["closed"] == "end"}
    if end_only != END_ONLY:
        probs.append(f"publishes closed only through GR_END()/GR_RETURN(): {sorted(end_only)}, "
                     f"the design names {sorted(END_ONLY)}")
    packet = [w for w in writes if w["kind"] == "publish"
              and (w["file"], w["line"], w["func"]) not in (DIRECT - {("gxdraw.c", 398, "_grDrawTriangleList")})]
    noroom = sorted((w["file"], w["line"], w["func"]) for w in packet if not w["room"])
    if noroom:
        probs.append(f"packet publishes with no room check before them in their function: {noroom}")
    for f, n in (("xtexdl_def.c", 357), ("xtexdl_def.c", 518), ("gdraw.c", 542)):
        if any(w["file"] == f and w["line"] == n for w in writes):
            probs.append(f"{f}:{n} is compiled after all")
    return probs


@pytest.fixture(scope="module")
def walked(tmp_path_factory):
    """The C build's 28 files at 2b5366c, preprocessed with the markers, walked."""
    if CLONE is None:
        pytest.skip(f"no retro3dfx-glide clone holding {BASE[:7]} - the preprocessed walk is NOT run")
    if MINGW is None:
        pytest.skip("no i686-w64-mingw32-gcc - the preprocessed walk (section 2.5's inventory) is NOT run")
    d = fss.export_tree(CLONE, BASE, tmp_path_factory.mktemp("sf") / BASE[:8], EXPORT)
    s = d / SRC
    sources = {f"{n}.c": (s / f"{n}.c").read_text(encoding="latin-1") for n in C_FILES}
    fxcmd, fxglide = plant_markers((s / "fxcmd.h").read_text(encoding="latin-1"),
                                   (s / "fxglide.h").read_text(encoding="latin-1"))
    (s / "fxcmd.h").write_text(fxcmd, encoding="latin-1")
    (s / "fxglide.h").write_text(fxglide, encoding="latin-1")
    for stub, body in (("fxgasm.h", "/* stub: assembler offsets, not read by the C build's FIFO code */\n"),
                       ("fxinline.h", "/* stub: generated offsets, preprocessing only */\n"),
                       ("fxbldno.h", "#define BUILD_NUMBER 1\n")):
        (s / stub).write_text(body)
    inc = ["-I.", "-I../../incsrc", "-I../../minihwc"] + [f"-I{d / p}" for p in EXPORT[3:]]

    def pp(name):
        r = subprocess.run([MINGW, "-m32", "-E", *CDEFS, C_SETUP, *OPT, *inc, f"{name}.c"],
                           cwd=s, capture_output=True, timeout=300)
        assert r.returncode == 0, f"{name}.c did not preprocess: {r.stderr.decode('latin-1')[-800:]}"
        return walk(r.stdout.decode("latin-1"))

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as ex:
        writes = [w for ws in ex.map(pp, C_FILES) for w in ws]
    return writes, sources


# ---------------------------------------------------------------------------------------------
# the RtCW model (finding 2)
# ---------------------------------------------------------------------------------------------

def _num(pattern, text, what):
    m = re.search(pattern, text, re.S)
    assert m, f"{what} not found in the evidence"
    return [float(g) for g in m.groups()]


def rtcw_inputs(stats, rtmodes, overlap, overlap2):
    """The measured inputs of the document's section 7.1, read from the evidence files."""
    st = json.loads(stats)["steady"]
    frame, = _num(r"mean frame ([\d.]+) ms", rtmodes, "rtmodes' mean frame")
    icd, = _num(r"`retroicd\.dll`[^|]*\|\s*[\d.]+ %\s*\|\s*([\d.]+)\s*\|", rtmodes, "rtmodes' ICD share")
    tri, = _num(r"`glide3x!__grDrawTriangleList`\s*\|\s*\*\*[\d.]+ %\*\*\s*\|\s*\*\*([\d.]+)\*\*", rtmodes,
                "rtmodes' __grDrawTriangleList")
    per, per094i = _num(r"about ([\d.]+) us a\s+triangle \(([\d.]+) us on 094i\)", overlap, "overlap's issue cost")
    bw_lo, bw_hi = _num(r"The bus runs ([\d.]+)-([\d.]+) MB/s", overlap2, "overlap2's bus rate")
    return {"frame": frame, "icd": icd, "tri": tri, "per": per, "per094i": per094i, "bw": (bw_lo, bw_hi),
            "drawn": st["tris_total"]["per_frame"] - st["tris_culled"]["per_frame"],
            "vbytes": st["vertex_bytes"]["per_frame"], "fifo": st["fifo_bytes"]["per_frame"],
            "locks": st["lfb_locks"]["per_frame"]}


T_BUS = 3.04          # ms: ~700 KB at 230 B/us, the value the document takes (its range is 3.0-3.1)
COST_PLAIN = (0.30, 1.00)     # ms a frame, the document's section 7.2 costs
COST_ALIAS = (0.13, 0.30)
COST_MID = 0.65


def rtcw_model(inp, double_count_leads=False):
    """Section 7.1's arithmetic. Returns the strings the document must carry."""
    pct = lambda net: (inp["frame"] / (inp["frame"] - net) - 1) * 100          # noqa: E731
    sgn = lambda v: f"{round(v):+d}" if round(v) else "0"                       # noqa: E731
    rng = lambda a, b: f"{sgn(a)} to {sgn(b)} %"                                # noqa: E731
    drawn = inp["drawn"]
    p_lo = inp["per094i"] * (inp["vbytes"] / drawn) / 112 * drawn / 1000   # scaled to the real bytes
    p_hi = inp["per"] * drawn / 1000                                        # per triangle, unscaled
    leads = T_BUS - inp["tri"]

    def case(share):
        # covered = P + share + lambda, lambda in [0, leads]; forced = max(0, T_bus - covered);
        # gain = stall - forced, stall = tri - P. The leads count once: the old draft added all of
        # them on top of the ICD share.
        gains, forced = [], []
        for p in (p_lo, p_hi):
            for lam in ((leads, leads) if double_count_leads else (0.0, leads)):
                f = max(0.0, T_BUS - (p + share + lam))
                forced.append(f)
                gains.append((inp["tri"] - p) - f)
        return min(gains), max(gains), min(forced), max(forced)

    full, half = case(inp["icd"]), case(inp["icd"] / 2)
    return {
        "drawn": f"{round(drawn):,}",
        "bytes_per_tri": f"{inp['vbytes'] / drawn:.1f}",
        "packing": f"{p_lo:.2f}-{p_hi:.2f} ms",
        "stall": f"{inp['tri'] - p_hi:.1f}-{inp['tri'] - p_lo:.1f} ms",
        "leads": f"{leads:.2f}",
        "full_forced": f"{full[2]:.0f}-{full[3]:.2f} ms",
        "full_gain": f"{full[0]:.2f}-{full[1]:.2f} ms",
        "half_forced": f"{half[2]:.1f}-{half[3]:.1f} ms",
        "half_gain": f"{half[0]:.2f}-{half[1]:.2f} ms",
        "full_plain": rng(pct(full[0] - COST_PLAIN[1]), pct(full[1] - COST_PLAIN[0])),
        "full_alias": rng(pct(full[0] - COST_ALIAS[1]), pct(full[1] - COST_ALIAS[0])),
        "half_plain": rng(pct(half[0] - COST_PLAIN[1]), pct(half[1] - COST_PLAIN[0])),
        "half_alias": rng(pct(half[0] - COST_ALIAS[1]), pct(half[1] - COST_ALIAS[0])),
        "p2_plain": rng(pct(-COST_PLAIN[0]), pct(-COST_PLAIN[1])),
        "p2_alias": rng(pct(-COST_ALIAS[0]), pct(-COST_ALIAS[1])),
        "full_mid": rng(pct(full[0] - COST_MID), pct(full[1] - COST_MID)),
        "half_mid": rng(pct(half[0] - COST_MID), pct(half[1] - COST_MID)),
        # the planning range: from half coverage to whole coverage, both at mid costs, the whole
        # coverage taken at its low end because it is an upper bound
        "planning": rng(pct(half[0] - COST_MID), pct(full[0] - COST_MID)),
    }


def section(text, title):
    """The text of the markdown section whose heading starts with `title`, up to the next heading
    of the same or a higher level."""
    m = re.search(r"^(#+) " + re.escape(title) + r".*$", text, re.M)
    if not m:
        return ""
    lvl = len(m.group(1))
    e = re.search(r"^#{1,%d} " % lvl, text[m.end():], re.M)
    return text[m.end():m.end() + e.start()] if e else text[m.end():]


def check_doc_model(text, model):
    """Finding 2: the document's section 7.1 and its other RtCW figures are the model's."""
    probs = []
    s71 = section(text, "7.1 The model")
    if not s71:
        return ["the document has no section 7.1"]
    row = lambda key: next((ln for ln in s71.split("\n") if ln.startswith("| ") and key in ln), "")  # noqa: E731
    want = {
        "triangles drawn": [model["drawn"], f"{model['bytes_per_tri']} B"],
        "Glide's own packing": [model["packing"]],
        "**stall**": [model["stall"]],
        "leads already hidden": [f"about {model['leads']} ms"],
        "P2: Glide sites only": [f"**{model['p2_plain']}**", f"**{model['p2_alias']}**"],
        "the whole ICD covered": [model["full_forced"], model["full_gain"], f"**{model['full_plain']}**",
                                  f"**{model['full_alias']}**"],
        "half the ICD covered": [model["half_forced"], model["half_gain"], f"**{model['half_plain']}**",
                                 f"**{model['half_alias']}**"],
    }
    for key, needs in want.items():
        r = row(key)
        if not r:
            probs.append(f"section 7.1 has no row for {key!r}")
        for n in needs:
            if r and n not in r:
                probs.append(f"section 7.1's {key!r} row does not say {n!r}: {r[:160]}")
    for n in (f"about {model['half_mid']}", f"gives {model['full_mid']}",
              f"**The planning range is {model['planning']}**"):
        if n not in flat(s71):
            probs.append(f"section 7.1 does not say {n!r}")
    for where in (section(text, "1. Verdict"), section(text, "7.2 Per title")):
        if f"{model['planning']} (" not in where.replace("**", ""):
            probs.append(f"a summary of the RtCW estimate does not carry the planning range {model['planning']}")
        if model["full_plain"].replace(" %", "") not in where:
            probs.append(f"a summary of the RtCW estimate does not carry the full-coverage range {model['full_plain']}")
    return probs


def flat(text):
    return re.sub(r"\s+", " ", text)


def check_doc_inventory(text):
    """Finding 4: section 2.5's table carries the walk's counts, row by row."""
    probs = []
    s25 = section(text, "2.5 Every path that writes the FIFO")
    rows = [ln for ln in s25.split("\n") if ln.startswith("| ")]
    want = [("`REG_GROUP_BEGIN`", f"| {INVENTORY['REG_GROUP_END']} |"),
            ("`STORE_FIFO`", f"| {INVENTORY['GR_SET'] + INVENTORY['GR_SET_INDEX']} ({INVENTORY['GR_SET']} "
                             f"`GR_SET`, {INVENTORY['GR_SET_INDEX']} `GR_SET_INDEX`) |"),
            ("`LINEAR_WRITE_BEGIN`", f"| {INVENTORY['LINEAR_WRITE_END']} |"),
            ("`TRI_PACKET_BEGIN`", f"| {INVENTORY['TRI_END']} |"),
            ("`GR_TEX_FLUSH_WRITE`", f"| {INVENTORY['GR_TEX_FLUSH']} |"),
            ("`DA_BEGIN`", f"| {INVENTORY['DA_END']} |"),
            ("TRILIST", "| 1 |")]
    for key, cell in want:
        r = [ln for ln in rows if key in ln.split("|")[1]]
        if len(r) != 1:
            probs.append(f"section 2.5 has {len(r)} rows for {key}")
        elif cell not in r[0]:
            probs.append(f"section 2.5's {key} row does not say {cell!r}")
    return probs


def check_doc_corrections(text):
    """Findings 1, 3, 4 and 5: the document states the corrected version, and not the old one."""
    probs = []
    bad = {
        r"cap\s*=\s*0": "the lock window drained by `cap = 0` (finding 1)",
        r"gates nothing else": "lfbLockCount `gates nothing else` (finding 1)",
        r"cap \+ (?:one |1 x |1 )?(?:largest )?packet <\s*`?fifoSize": "the deadlock bound with one packet (finding 5)",
        r"uncommitted `h5fifostat\.h`|work in progress\. As read": "step-0 described as uncommitted",
    }
    for pat, what in bad.items():
        if re.search(pat, text):
            probs.append(f"the document still says {what}")
    if any(re.search(r"\+12 to \+22 %", ln) for ln in text.split("\n") if ln.startswith("|")):
        probs.append("a table still carries the double-counted +12 to +22 % (finding 2)")
    text = flat(text)
    good = {
        # finding 1
        "while an LFB lock is held, write through": "the write-through rule",
        "release `GR_CHECK_SIZE()` hook": "the write-through's hook",
        "`gosd.c:713-716`": "the OSD as a second reader of lfbLockCount",
        "every packet reaches one before its function returns": "why the hook sees every packet",
        "keeps `GR_CHECK_SIZE()` in": "the merge rule for GR_END() with step-0's trace",
        # finding 3
        "and again after `:2150`, before the toggles": "the unlock's second drain",
        "(`glfb.c:1976-2035`, `:2202-2247`): it hands the application a `malloc`'d copy": "the forced-32-bit lock hack",
        "and the hack's `:1995`, `:2029`, `:2217`, `:2242`": "the hack's writes of the lock count",
        "no FIFO writer may run between the drain and the access": "the drain rule's no-writer clause",
        # finding 4 (the counts: check_doc_inventory)
        "`xtexdl_def.c:357` and `:518`, inside `#if macintosh`": "the Mac-only pads",
        "`DA_END` at `gdraw.c:542`": "the unbuilt DA_END",
        # finding 5
        "`cap + 2 x largest packet < fifoSize - 32`": "the deadlock bound",
        # finding 2's go rule
        "the *sparse* placement": "the sparse placement in the go rule",
        "sparse placement also clears": "the go rule in the verdict",
    }
    for needle, what in good.items():
        if needle not in text:
            probs.append(f"the document no longer states {what} ({needle!r})")
    return probs


# ---------------------------------------------------------------------------------------------
# the tests
# ---------------------------------------------------------------------------------------------

def test_the_room_check_runs_makeroom_before_its_fence_branch_and_writes_nothing():
    assert check_room_check(src("fxcmd.h")) == []


def test_the_packet_end_hook_is_empty_in_release_and_gr_end_and_gr_return_carry_it():
    assert check_packet_end_hooks(src("fxcmd.h"), src("fxglide.h")) == []


def test_the_unlock_writes_packets_after_its_entry_and_its_last_sli_toggle_has_no_drain():
    assert check_unlock(src("glfb.c")) == []


def test_the_lock_writes_its_packets_with_the_count_at_zero_and_a_noidle_lock_is_not_drained():
    assert check_lock(src("glfb.c")) == []


def test_only_the_lock_functions_write_the_lock_count_and_the_forced_32_bit_hack_writes_no_packet():
    assert check_lock_count_writers(src("glfb.c")) == []


def test_the_osd_reads_the_lock_count_too():
    if CLONE is None:
        pytest.skip(f"no retro3dfx-glide clone holding {BASE[:7]} - NOT checked")
    files = fss.files_containing(CLONE, BASE, "lfbLockCount", ["glide3x/h5"])
    assert check_lock_count_readers(files, src("gosd.c"), src("gosd.h")) == []


def test_every_built_da_end_is_closed_by_gr_check_size():
    assert check_da_end(src("gdraw.c")) == []


def test_the_xtexdl_pads_are_mac_only():
    assert check_mac_pads(src("xtexdl_def.c"), src("Makefile.mingw")) == []


def test_the_walk_preprocesses_what_the_makefile_builds():
    mk = src("Makefile.mingw")
    toks, csetup = make_cdefs(mk)
    assert toks == CDEFS, f"Makefile.mingw's unconditional CDEFS changed: {toks}"
    assert csetup, "the C triangle setup's define is no longer the non-x86 branch"
    objs = make_objects(mk)
    assert objs[:len(C_FILES)] == list(C_FILES), f"the C build's objects changed: {objs}"
    assert objs[len(C_FILES):] == ["../../minihwc/" + n for n in MINIHWC_C], objs
    for n in MINIHWC_C:     # minihwc never sees the GC, so it cannot move fifoPtr
        assert "cmdTransportInfo" not in src(f"glide3x/h5/minihwc/{n}.c"), n


def test_every_fifo_write_in_the_c_build_is_in_the_inventory_and_every_packet_is_closed(walked):
    writes, sources = walked
    assert check_walk(writes, sources) == []


def test_the_rtcw_model_in_the_document_is_the_evidence_recomputed():
    inp = rtcw_inputs(STATS.read_text(), RTMODES.read_text(), OVERLAP.read_text(), OVERLAP2.read_text())
    assert inp["locks"] == 0, "RtCW's steady frames take LFB locks now; section 7.4's note is wrong"
    assert 228 <= inp["bw"][0] <= inp["bw"][1] <= 232
    assert 3.0 <= inp["fifo"] / 230 / 1000 <= 3.1, "T_bus left the document's 3.0-3.1 ms"
    model = rtcw_model(inp)
    assert check_doc_model(doc(), model) == []
    assert rtcw_model(inp, double_count_leads=True)["full_plain"] != model["full_plain"]


def test_the_document_states_the_corrected_design():
    assert check_doc_corrections(doc()) == []
    assert check_doc_inventory(doc()) == []
