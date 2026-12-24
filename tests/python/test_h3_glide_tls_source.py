"""Our h3 (Voodoo 3) Glide's bring-up fixes of 2026-07-22 (fork voidsstr/retro3dfx-glide a71eb3f;
clean-room lane, README 15.3; the h3 Glide that rendered Quake III on .124's Voodoo 3).

Two crashes blocked grSstWinOpen on the mingw build under our ICD on XP, and a71eb3f fixed both
plus one defensive guard:

1. glide3x/h3/glide3/src/fxglide.h, getThreadValueFast(), the __GNUC__ branch: the inline asm
   read the TLS slot straight out of the TEB through %fs plus a slot offset, and faulted
   (NULL+0x1c) in grGetString's GR_DCL_GC, the first Glide entry to READ the slot. It returns
   TlsGetValue(_GlideRoot.tlsIndex) now.
2. glide3x/h3/minihwc/minihwc.c, hwcShareContextData(), the NT (HWCEXT_CONTEXT_DWORD_NT) branch:
   it stored the driver's dwordOffset with no fallback, unlike the other branches, so a display
   driver that maps no lost-context dword left gc->lostContext NULL and grSstWinOpen crashed at
   `*gc->lostContext = FXFALSE`. A NULL or 0xffffffff answer now falls back to
   &dummyContextDWORD.
3. glide3x/h3/glide3/src/diget.c, grGetString(GR_HARDWARE): gc and gc->bInfo are tested before
   gc->bInfo->pciInfo.deviceID is read.

The h3 tree is the same at both pins read here (git diff 104fa84 cc72588 -- glide3x/h3 is
empty): the h5 release 104fa84 (glide-devel-sezero, README 1) and 094g cc72588 (the build in
.124's system32, vcr-kmd/evidence/perf_1216/glide094/BUILT_FROM). No box has a Voodoo 3 today,
so this guards the source, not a deployed DLL. The fork's code is GPL and is read at test time
(git show only), never copied here; the checks SKIP loudly when no clone under
voodoo-cleanroom/build/ holds the commits. test_the_checks_fail_before_the_fix runs them on
a71eb3f's parent, where all three must find the old code.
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
H3 = "glide3x/h3/"
FXGLIDE, MINIHWC, DIGET = H3 + "glide3/src/fxglide.h", H3 + "minihwc/minihwc.c", H3 + "glide3/src/diget.c"

PINS = {"104fa84-release": "104fa843ea940f6f85a8eb65de2849e0a57ef2f1",
        "094g-system32": "cc72588f044c465415eab924541e126215e2aa75"}
FIX = "a71eb3f87b751842b7701a6afabc496833a0870f"
FIX_PARENT = "a73a1592772c162cc2e9c10bc911c8e1eef79d10"


def _block(text, brace):
    """text[brace:] up to the brace matching text[brace] (a '{'); string literals skipped."""
    depth, k, n = 0, brace, len(text)
    while k < n:
        ch = text[k]
        if ch in "\"'":
            k += 1
            while k < n and text[k] != ch:
                k += 2 if text[k] == "\\" else 1
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[brace:k + 1]
        k += 1
    return None


def _after(text, pattern, flags=0):
    """The braced block that opens at the end of `pattern`'s first match; None without one."""
    m = re.search(pattern + r"\s*\{", text, flags)
    return _block(text, m.end() - 1) if m else None


def check_accessor(fxglide_h):
    """Fix 1; the problems found, [] when there are none."""
    t = strip_comments(fxglide_h)
    heads = list(re.finditer(r"\bstatic\s+__inline\s+unsigned\s+long\s+getThreadValueFast\s*\(\s*void\s*\)\s*\{", t))
    if len(heads) != 1:
        return [f"{len(heads)} gcc definitions of getThreadValueFast(void), want 1"]
    body = _block(t, heads[0].end() - 1)
    probs = []
    if "%%fs" in body or re.search(r"\b__asm\b", body):
        probs.append("the gcc getThreadValueFast reads the TEB with inline asm (%fs) - the raw read "
                     "that faulted in GR_DCL_GC (pre-a71eb3f)")
    if not re.search(r"\breturn\s*\(\s*unsigned\s+long\s*\)\s*TlsGetValue\s*\(\s*_GlideRoot\.tlsIndex\s*\)\s*;", body):
        probs.append("the gcc getThreadValueFast does not return TlsGetValue(_GlideRoot.tlsIndex)")
    return probs


def check_lost_context(minihwc_c):
    """Fix 2; the problems found, [] when there are none."""
    t = strip_comments(minihwc_c)
    fn = _after(t, r"^hwcShareContextData\s*\(\s*hwcBoardInfo\s*\*\s*bInfo\s*,\s*FxU32\s*\*\s*\*\s*data\s*\)", re.M)
    nt = _after(fn or "", r"if\s*\(\s*bInfo->osNT\s*\)")
    if nt is None:
        return ["no NT branch in hwcShareContextData()"]
    asg = re.search(r"\*\s*data\s*=\s*\(\s*FxU32\s*\*\s*\)\s*ctxRes\.optData\.contextDwordNTRes\.dwordOffset\s*;", nt)
    if asg is None:
        return ["the NT branch does not take the driver's dwordOffset"]
    if not re.search(r"\bif\s*\(\s*\*\s*data\s*==\s*NULL\s*\|\|\s*\*\s*data\s*==\s*\(\s*FxU32\s*\*\s*\)\s*0xffffffff\s*\)"
                     r"\s*\{?\s*\*\s*data\s*=\s*&\s*dummyContextDWORD\s*;", nt[asg.end():]):
        return ["a NULL or 0xffffffff lost-context dword from the NT escape is used as is: "
                "grSstWinOpen writes through it (pre-a71eb3f)"]
    return []


def check_hardware_string(diget_c):
    """Fix 3; the problems found, [] when there are none."""
    t = strip_comments(diget_c)
    fn = _after(t, r"\bGR_DIENTRY\s*\(\s*grGetString\s*,\s*const\s+char\s*\*\s*,\s*\(\s*FxU32\s+pname\s*\)\s*\)")
    m = re.search(r"\bcase\s+GR_HARDWARE\s*:(.*?)(?=\bcase\s+\w+\s*:|\bdefault\s*:)", fn or "", re.S)
    if m is None:
        return ["no GR_HARDWARE case in grGetString()"]
    case = m.group(1)
    reads = [r.start() for r in re.finditer(r"\bgc->bInfo->", case)]
    guard = re.search(r"\bif\s*\(\s*gc\s*&&\s*gc->bInfo\s*&&\s*gc->bInfo->pciInfo\.deviceID\s*==\s*3\s*\)", case)
    if guard is None or any(p < guard.start() for p in reads):
        return ["grGetString(GR_HARDWARE) reads gc->bInfo->pciInfo.deviceID without testing gc and "
                "gc->bInfo first (pre-a71eb3f)"]
    return []


CHECKS = ((FXGLIDE, check_accessor), (MINIHWC, check_lost_context), (DIGET, check_hardware_string))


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
    c = _clone_with(*refs)
    if c is None:
        pytest.skip(f"no retro3dfx-glide clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{', '.join(r[:7] for r in refs)} - the h3 Glide bring-up fixes were NOT checked")
    return c


@pytest.mark.parametrize("pin", sorted(PINS))
@pytest.mark.parametrize("path, check", CHECKS, ids=[p.rsplit("/", 1)[1] for p, _ in CHECKS])
def test_h3_bring_up_fixes_are_in_the_source(pin, path, check):
    ref = PINS[pin]
    c = _need(ref, FIX)
    assert fss.is_ancestor(c, FIX, ref), f"a71eb3f is not in {pin} {ref[:7]}"
    problems = check(fss.show(c, ref, path))
    assert problems == [], f"{pin} {path}: {problems}"


def test_the_checks_fail_before_the_fix():
    """a73a159 (a71eb3f's parent) has the raw %fs read, the unguarded NT dword and the unguarded
    GR_HARDWARE read: each check must find its own; the fix commit must pass all three."""
    c = _need(FIX_PARENT, FIX)
    for path, check in CHECKS:
        before = check(fss.show(c, FIX_PARENT, path))
        assert any("pre-a71eb3f" in p for p in before), (path, before)
        assert check(fss.show(c, FIX, path)) == [], path
