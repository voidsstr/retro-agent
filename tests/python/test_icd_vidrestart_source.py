"""The ICD keeps Glide initialised across a context destroy (fork voidsstr/retro3dfx-gl b3dcce9,
ICD 0.1.31, 2026-07-20; clean-room lane, README 15.2, DEBUGGING-NOTES 2026-07-20).

An id Tech `vid_restart` destroys the GL context and creates it again at the new mode. Stock
MesaFX's fxCloseHardware called grGlideShutdown when the last context went, so the switch ran
grSstWinClose -> grGlideShutdown -> grGlideInit -> grSstWinOpen(new mode), and that wedged the
Voodoo 3 and hung the box. 0.1.31: fxCloseHardware shuts Glide down only when FX_GLIDE_SHUTDOWN
is set (the old behaviour, for A/B), so the switch is grSstWinClose -> grSstWinOpen; fxQueryHardware
runs grGlideInit only while Glide is not initialised. Every grGlideShutdown() in fxapi.c must sit in
fxCloseHardware's FX_GLIDE_SHUTDOWN guard or in the exit handler cleangraphics(): one anywhere else
(fxMesaDestroyContext, say) brings back the pre-0.1.31 shutdown with the last context.

0.1.62 added the process-exit case to the same guard (`glbProcessExiting ||`, CHANGELOG 0.1.62; it
entered the fork's history in a30d353, which committed the source of 0.1.34..0.1.78 in one go). The
exit handler sets glbProcessExiting and shuts Glide down itself when the game deleted its context
first. Its contract is mirrored in tests/native/test_icd_exit_shutdown.c; the pin tests also read it
from the fork (check_vidrestart(exit_case=True)).

Read at the deployed ICD (0.1.100, fork master 0faa1de: .124's system ICD since 2026-12-20,
README 1 and 15.1) and at fork_source_support.PENDING_ICD_PIN_REF (0.1.104, passed its gate, not
deployed) from any fork clone under voodoo-cleanroom/build/ that holds them (git show only);
SKIPS loudly when none does. test_the_check_fails_before_the_fix runs it on b3dcce9's parent, and
the exit-case form on a30d353's parent (492a0d8, the 0.1.33 build).
"""
import functools
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402
from fork_source_support import strip_comments  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
FXAPI = "src/mesa/drivers/glide/fxapi.c"

DEPLOYED = "0faa1ded009f91e42be8eecc34b59b5fd969ff3f"   # ICD 0.1.100, .124's system ICD
PINS = {"0.1.100-deployed": DEPLOYED, "0.1.104-pending": fss.PENDING_ICD_PIN_REF}
FIX = "b3dcce9d00a3e3ccdcb88cbcd97caa4b956fa178"         # 0.1.31
FIX_PARENT = "00d3afbb2c784cc3d0f0188d66ddba5447b94055"
EXIT_FIX = "a30d3535b6164c785d0b1d14a77044e7ccf05526"    # 0.1.34..0.1.78, 0.1.62's exit case among them
EXIT_FIX_PARENT = "492a0d80cce7eb280719718ac816228fe0dfb76b"   # the 0.1.33 build


def _blank_strings(text):
    """String and character literals blanked to spaces (offsets kept): calls are counted in code only."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        if text[i] in "\"'":
            q, j = text[i], i + 1
            while j < n and text[j] != q:
                j += 2 if text[j] == "\\" else 1
            for k in range(i + 1, min(j, n)):
                if out[k] != "\n":
                    out[k] = " "
            i = j + 1
        else:
            i += 1
    return "".join(out)


def _span(code, pattern, start=0, end=None, flags=0, text=None):
    """(open, close) offsets of the braced block that opens at the end of `pattern`'s first match
    in (text or code)[start:end]; None without one. The braces are matched in `code`, whose
    literals are blanked (offsets kept), so a brace in a string is not counted."""
    m = re.compile(pattern + r"\s*\{", flags).search(text or code, start, len(code) if end is None else end)
    if m is None:
        return None
    depth, k = 0, m.end() - 1
    while k < len(code):
        if code[k] == "{":
            depth += 1
        elif code[k] == "}":
            depth -= 1
            if depth == 0:
                return m.end() - 1, k + 1
        k += 1
    return None


def _spans(code, pattern, flags=0):
    """Every braced block that opens at the end of a match of `pattern` (as _span), in order."""
    out, start = [], 0
    while True:
        s = _span(code, pattern, start, flags=flags)
        if s is None:
            return out
        out.append(s)
        start = s[1]


def _inside(pos, span):
    return span is not None and span[0] < pos < span[1]


EXIT_GUARD = r'if\s*\(\s*glbProcessExiting\s*\|\|\s*getenv\s*\(\s*"FX_GLIDE_SHUTDOWN"\s*\)\s*\)'


def check_vidrestart(fxapi, exit_case=False):
    """0.1.31's invariant; the problems found, [] when there are none. exit_case=True also asks for
    0.1.62's exit case: the guard reads `if (glbProcessExiting || getenv("FX_GLIDE_SHUTDOWN"))`
    and a cleangraphics() sets glbProcessExiting = 1 and calls grGlideShutdown()."""
    t = strip_comments(fxapi)
    code = _blank_strings(t)
    probs = []
    ch = _span(code, r"^fxCloseHardware\s*\(\s*void\s*\)", flags=re.M)
    if ch is None:
        return ["no fxCloseHardware() definition"]
    last = _span(code, r"if\s*\(\s*glbTotNumCtx\s*==\s*0\s*\)", *ch)
    guard = _span(code, r'if\s*\(\s*(?:glbProcessExiting\s*\|\|\s*)?getenv\s*\(\s*"FX_GLIDE_SHUTDOWN"\s*\)\s*\)',
                  *ch, text=t)
    shuts = [m.start() for m in re.compile(r"\bgrGlideShutdown\s*\(\s*\)\s*;").finditer(code, *ch)]
    clears = [m.start() for m in re.compile(r"\bglbGlideInitialized\s*=\s*0\s*;").finditer(code, *ch)]
    if last is None:
        probs.append("fxCloseHardware has no last-context (glbTotNumCtx == 0) branch")
    if not shuts:
        probs.append("fxCloseHardware never calls grGlideShutdown: FX_GLIDE_SHUTDOWN=1 has no effect")
    if guard is None:
        probs.append("no FX_GLIDE_SHUTDOWN guard in fxCloseHardware")
    elif last is not None and not (last[0] < guard[0] and guard[1] <= last[1]):
        probs.append("the FX_GLIDE_SHUTDOWN guard is not inside the last-context branch")
    if any(not _inside(p, guard) for p in shuts):
        probs.append("destroying the last context shuts Glide down outside the FX_GLIDE_SHUTDOWN guard: "
                     "a vid_restart runs grGlideShutdown -> grGlideInit mid-flight (pre-0.1.31)")
    if any(not _inside(p, guard) for p in clears):
        probs.append("glbGlideInitialized is cleared outside the FX_GLIDE_SHUTDOWN guard")
    exits = _spans(code, r"^cleangraphics\s*\(\s*void\s*\)", flags=re.M)
    stray = [code.count("\n", 0, m.start()) + 1
             for m in re.finditer(r"\bgrGlideShutdown\s*\(\s*\)\s*;", code)
             if not _inside(m.start(), guard) and not any(_inside(m.start(), e) for e in exits)]
    if stray:
        probs.append("grGlideShutdown outside cleangraphics and the FX_GLIDE_SHUTDOWN guard (pre-0.1.31 shape): "
                     f"fxapi.c line(s) {', '.join(map(str, stray))}")
    if exit_case:
        if guard is None or _span(code, EXIT_GUARD, *ch, text=t) != guard:
            probs.append('fxCloseHardware\'s guard is not `if (glbProcessExiting || getenv("FX_GLIDE_SHUTDOWN"))`: '
                         "closing the last context at process exit leaves Glide initialised (pre-0.1.62)")
        if not any(re.search(r"\bglbProcessExiting\s*=\s*1\s*;", code[a:b]) for a, b in exits):
            probs.append("no cleangraphics() sets glbProcessExiting = 1: the exit case never fires (pre-0.1.62)")
        if not any(re.search(r"\bgrGlideShutdown\s*\(\s*\)\s*;", code[a:b]) for a, b in exits):
            probs.append("no cleangraphics() calls grGlideShutdown(): a game that deleted its context before "
                         "exiting leaves Glide initialised (pre-0.1.62)")
    qh = _span(code, r"\bGLboolean\s+GLAPIENTRY\s+fxQueryHardware\s*\(\s*void\s*\)")
    first = _span(code, r"if\s*\(\s*!\s*glbGlideInitialized\s*\)", *qh) if qh else None
    inits = [m.start() for m in re.finditer(r"\bgrGlideInit\s*\(\s*\)\s*;", code)]
    if not inits:
        probs.append("fxapi.c calls no grGlideInit()")
    if any(not _inside(p, first) for p in inits):
        probs.append("grGlideInit() runs outside fxQueryHardware's `if (!glbGlideInitialized)` block")
    return probs


def _clones():
    out, seen = [], set()
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if b.is_dir():
            for c in sorted(b.iterdir()):
                if (c / ".git").exists() and c.resolve() not in seen:
                    seen.add(c.resolve())
                    out.append(c)
    return out


@functools.lru_cache(maxsize=None)
def _clone_with(*refs):
    return next((c for c in _clones() if all(fss.has_ref(c, r) for r in refs)), None)


def _need(*refs):
    if not all(refs):
        pytest.skip("fork_source_support.PENDING_ICD_PIN_REF names no pending ICD - nothing to check there")
    c = _clone_with(*refs)
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{', '.join(refs)} - the ICD's vid_restart guard was NOT checked there")
    return c


@pytest.mark.parametrize("pin", sorted(PINS))
def test_a_context_destroy_keeps_glide_initialised(pin):
    ref = PINS[pin]
    c = _need(ref, FIX, EXIT_FIX)
    assert fss.is_ancestor(c, FIX, ref), f"0.1.31 ({FIX[:7]}) is not in {pin} {ref}"
    assert fss.is_ancestor(c, EXIT_FIX, ref), f"0.1.62's exit case ({EXIT_FIX[:7]}) is not in {pin} {ref}"
    problems = check_vidrestart(fss.show(c, ref, FXAPI), exit_case=True)
    assert problems == [], f"{pin} {ref}: {problems}"


def test_the_check_fails_before_the_fix():
    """00d3afb (b3dcce9's parent) shuts Glide down with the last context: the check must say so;
    the fix commit itself must pass. 492a0d8 (a30d353's parent) keeps Glide alive across a context
    destroy but has no exit case: it passes the check and fails the pins' exit-case form, which
    a30d353 passes."""
    c = _need(FIX_PARENT, FIX, EXIT_FIX_PARENT, EXIT_FIX)
    before = check_vidrestart(fss.show(c, FIX_PARENT, FXAPI))
    assert any("pre-0.1.31" in p for p in before), before
    assert any("grGlideShutdown outside cleangraphics" in p for p in before), before
    assert check_vidrestart(fss.show(c, FIX, FXAPI)) == []
    no_exit = fss.show(c, EXIT_FIX_PARENT, FXAPI)
    assert check_vidrestart(no_exit) == []
    before_exit = check_vidrestart(no_exit, exit_case=True)
    assert len([p for p in before_exit if "pre-0.1.62" in p]) == 3, before_exit
    assert check_vidrestart(fss.show(c, EXIT_FIX, FXAPI), exit_case=True) == []
