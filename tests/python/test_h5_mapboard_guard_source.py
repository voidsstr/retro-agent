"""Our h5 (Voodoo 4/5) Glide refuses a board map it cannot use, and grGetString(GR_EXTENSION) tests
gc->bInfo (fork voidsstr/retro3dfx-glide 839143c, 2026-09-24; clean-room lane, README 15.3 and
16.1 H2).

* hwcMapBoard, glide3x/h5/minihwc/minihwc.c: the HWCEXT_GETLINEARADDR escape's return value was
  ignored and its result trusted on resStatus alone, so a failed escape or a miniport answering
  resStatus 1 with every base address 0 handed Glide a ZERO register base. 839143c's message:
  "a fault inside a fullscreen context takes the box down; this was the prime suspect for the
  2026-09-04 V5 6000 freeze". The guard was ported from h3 (fork 2387787, mirrored in
  tests/native/test_glide_linaddr_guard.c) as a working-tree edit on 2026-09-12 and committed in
  839143c: ctxRes is zeroed before the escape, a return <= 0 and a zero baseAddresses[0] both
  become resStatus 0, and resStatus != 1 makes hwcMapBoard return FXFALSE ("HWCEXT_GETLINEARADDR
  Failed") instead of mapping. README 15.3: init verified on the V5 6000.
* grGetString(GR_EXTENSION), glide3x/h5/glide3/src/diget.c: `if (!gc)` became
  `if (!gc || !gc->bInfo)` before gc->bInfo->pciInfo.deviceID is read (h3's a71eb3f guard,
  ported in 839143c with the H1 TLS accessor; H1 itself is test_h5_glide_fixes.py's).

Read at the h5 release 104fa84 (glide-devel-sezero, README 1: md5 0fa2da0a) and at 094g cc72588,
the build in .124's system32 since 2026-12-16 (README 1; test_the_system32_pin_is_the_094g_build
reads its BUILT_FROM). The fork's code is GPL and is read at test time (git show only), never
copied here; the checks SKIP loudly when no clone under voodoo-cleanroom/build/ holds the commits.
test_the_checks_fail_before_the_fix runs them on 839143c's parent.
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
MINIHWC, DIGET = "glide3x/h5/minihwc/minihwc.c", "glide3x/h5/glide3/src/diget.c"
BUILT_FROM = CR / "vcr-kmd/evidence/perf_1216/glide094/BUILT_FROM"

PINS = {"104fa84-release": "104fa843ea940f6f85a8eb65de2849e0a57ef2f1",
        "094g-system32": "cc72588f044c465415eab924541e126215e2aa75"}
FIX = "839143cb84d69800e0a115896f3f13f844daa9cf"
FIX_PARENT = "a71eb3f87b751842b7701a6afabc496833a0870f"   # an h3-only commit: h5 is pre-fix there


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


def check_mapboard(minihwc_c):
    """hwcMapBoard's GETLINEARADDR guard; the problems found, [] when there are none."""
    t = strip_comments(minihwc_c)
    fn = _after(t, r"^hwcMapBoard\s*\(\s*hwcBoardInfo\s*\*\s*bInfo\s*,\s*FxU32\s+bAddrMask\s*\)", re.M)
    if fn is None:
        return ["no hwcMapBoard() definition"]
    req = re.search(r"\bctxReq\.which\s*=\s*HWCEXT_GETLINEARADDR\s*;", fn)
    fail = re.search(r'\bif\s*\(\s*ctxRes\.resStatus\s*!=\s*1\s*\)\s*\{\s*hwc_errncpy\s*\(\s*errorString\s*,\s*'
                     r'"HWCEXT_GETLINEARADDR Failed\\n"\s*\)\s*;\s*return\s+FXFALSE\s*;', fn)
    if req is None or fail is None or fail.start() < req.end():
        return ["hwcMapBoard has no GETLINEARADDR request followed by a resStatus != 1 -> FXFALSE check"]
    seg = fn[req.end():fail.start()]
    esc = list(re.finditer(r"\bExtEscape\s*\(", seg))
    if len(esc) != 1:
        return [f"{len(esc)} ExtEscape calls between the GETLINEARADDR request and its check, want 1"]
    e = esc[0].start()
    probs = []
    mem = re.search(r"\bmemset\s*\(\s*&\s*ctxRes\s*,\s*0\s*,\s*sizeof\s*\(\s*ctxRes\s*\)\s*\)\s*;", seg)
    if mem is None or mem.start() > e:
        probs.append("ctxRes is not zeroed before the escape: a failed escape leaves stale bytes to read")
    lhs = re.search(r"\b(\w+)\s*=\s*$", seg[:e])
    if lhs is None:
        probs.append("the GETLINEARADDR escape's return value is ignored (pre-839143c)")
    else:
        rv = _after(seg[e:], r"\bif\s*\(\s*" + lhs.group(1) + r"\s*<=\s*0\s*\)")
        if rv is None or not re.search(r"\bctxRes\.resStatus\s*=\s*0\s*;", rv):
            probs.append("an escape that returns <= 0 is not turned into resStatus 0")
    zb = _after(seg[e:], r"\bif\s*\(\s*ctxRes\.optData\.linearAddressRes\.baseAddresses\s*\[\s*0\s*\]\s*==\s*0\s*\)")
    if zb is None or not re.search(r"\bctxRes\.resStatus\s*=\s*0\s*;", zb):
        probs.append("resStatus 1 with a zero register base (baseAddresses[0] == 0) is accepted as a "
                     "mapping (pre-839143c)")
    return probs


def check_extension_string(diget_c):
    """grGetString(GR_EXTENSION)'s gc->bInfo guard; the problems found, [] when there are none."""
    t = strip_comments(diget_c)
    fn = _after(t, r"\bGR_DIENTRY\s*\(\s*grGetString\s*,\s*const\s+char\s*\*\s*,\s*\(\s*FxU32\s+pname\s*\)\s*\)")
    m = re.search(r"\bcase\s+GR_EXTENSION\s*:(.*?)(?=\bcase\s+\w+\s*:|\bdefault\s*:)", fn or "", re.S)
    if m is None:
        return ["no GR_EXTENSION case in grGetString()"]
    case = m.group(1)
    reads = [r.start() for r in re.finditer(r"\bgc->bInfo->", case)]
    guard = re.search(r"\bif\s*\(\s*!\s*gc\s*\|\|\s*!\s*gc->bInfo\s*\)\s*return\s+rv\s*;", case)
    if not reads:
        return ["grGetString(GR_EXTENSION) no longer reads gc->bInfo - re-read the case"]
    if guard is None or any(p < guard.start() for p in reads):
        return ["grGetString(GR_EXTENSION) reads gc->bInfo->pciInfo without testing gc->bInfo "
                "first (pre-839143c)"]
    return []


CHECKS = ((MINIHWC, check_mapboard), (DIGET, check_extension_string))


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
                    f"{', '.join(r[:7] for r in refs)} - the h5 hwcMapBoard / grGetString guards were "
                    "NOT checked")
    return c


def test_the_system32_pin_is_the_094g_build():
    """The 094g pin is the fork commit the DLL in .124's system32 was built from."""
    forks = [ln.split() for ln in BUILT_FROM.read_text().splitlines() if ln.startswith("fork ")]
    assert forks == [["fork", PINS["094g-system32"], "retro3dfx-094g"]], forks


@pytest.mark.parametrize("pin", sorted(PINS))
@pytest.mark.parametrize("path, check", CHECKS, ids=[p.rsplit("/", 1)[1] for p, _ in CHECKS])
def test_h5_guards_are_in_the_source(pin, path, check):
    ref = PINS[pin]
    c = _need(ref, FIX)
    assert fss.is_ancestor(c, FIX, ref), f"839143c is not in {pin} {ref[:7]}"
    problems = check(fss.show(c, ref, path))
    assert problems == [], f"{pin} {path}: {problems}"


def test_the_checks_fail_before_the_fix():
    """At a71eb3f (839143c's parent) the h5 escape's return is ignored, a zero base is accepted and
    GR_EXTENSION tests only gc: each check must find its own; 839143c must pass both."""
    c = _need(FIX_PARENT, FIX)
    for path, check in CHECKS:
        before = check(fss.show(c, FIX_PARENT, path))
        assert any("pre-839143c" in p for p in before), (path, before)
        assert check(fss.show(c, FIX, path)) == [], path
