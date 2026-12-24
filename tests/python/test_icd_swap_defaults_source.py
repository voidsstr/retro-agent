"""The ICD's swap defaults: 0.1.4's environment injection and 0.1.6's swap-interval read (fork
voidsstr/retro3dfx-gl 424bd32 and 06497b2, 2026-07-16; clean-room lane, CHANGELOG 0.1.4 / 0.1.6).

* 0.1.4 (424bd32): fxQueryHardware sets FX_GLIDE_SWAPINTERVAL=0, SST_SWAP_EN_WAIT_ON_VIDSYNC=0
  and FX_GLIDE_SWAPPENDINGCOUNT=2 with _putenv AND SetEnvironmentVariableA before grGlideInit,
  only when the user's environment does not have the variable. Measured INERT over the hybrid:
  retail glide3x snapshots its environment at DLL load. Kept, as the CHANGELOG says, for
  readers that look later.
* 0.1.6 (06497b2): fxMesaCreateContext reads FX_GLIDE_SWAPINTERVAL with our C runtime's getenv,
  default 0, instead of Glide's grGetRegistryOrEnvironmentStringExt, through which a system-wide
  FX_GLIDE_SWAPINTERVAL=1 planted by the 3dfx tools reached the ICD. The value is what
  fxMesaSwapBuffers hands grBufferSwap. Inert over the hybrid too (retail Glide ignores the
  argument); on our own glide3x the default is ours in code. The getenv if/else's two branches
  are the only assignments to swapInterval in fxapi.c (wglSwapIntervalEXT's is in fxwgl.c), so
  any other one there - an override of the default after the if/else, say - is reported too.

Read at the deployed ICD (0.1.100, fork master 0faa1de: .124's system ICD since 2026-12-20,
README 1 and 15.1) and at fork_source_support.PENDING_ICD_PIN_REF (0.1.104, passed its gate,
not deployed), from any fork clone under voodoo-cleanroom/build/ that holds them (git show
only); SKIPS loudly when none does. test_the_checks_fail_before_each_fix runs the same checks
on each fix's parent commit and must find the old code there.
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
INJECT = "424bd32219d6f8d535e245ee89191aeed3a303e1"     # 0.1.4
INJECT_PARENT = "3a4e79058a03e6b78b0c5025ec70e55358252e00"
READ = "06497b21b1ced9295ad8c1d76354ed89704a6395"       # 0.1.6
READ_PARENT = "204555d22f77f511b7ccdc2c5359ed72f49a2b5b"
DEFAULTS = [("FX_GLIDE_SWAPINTERVAL", "0"), ("SST_SWAP_EN_WAIT_ON_VIDSYNC", "0"),
            ("FX_GLIDE_SWAPPENDINGCOUNT", "2")]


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


def _blank_strings(text):
    """String and character literals blanked to spaces (offsets kept): code is counted, text is not."""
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


# An assignment to swapInterval: plain or compound, or an increment/decrement either side.
SWAPINTERVAL_SET = re.compile(r"\bswapInterval\s*(?:<<|>>|[-+*/%&|^])?=(?!=)|\bswapInterval\s*(?:\+\+|--)"
                              r"|(?:\+\+|--)\s*(?:\w+\s*(?:->|\.)\s*)*swapInterval\b")


def check_injection(fxapi):
    """0.1.4's invariant; the problems found, [] when there are none."""
    t = strip_comments(fxapi)
    qh = _after(t, r"\bGLboolean\s+GLAPIENTRY\s+fxQueryHardware\s*\(\s*void\s*\)")
    if qh is None:
        return ["no fxQueryHardware() definition"]
    first = _after(qh, r"if\s*\(\s*!\s*glbGlideInitialized\s*\)")
    if first is None:
        return ["fxQueryHardware() has no `if (!glbGlideInitialized)` first-init block"]
    probs = []
    init = re.search(r"\bgrGlideInit\s*\(\s*\)\s*;", first)
    if init is None:
        probs.append("the first-init block calls no grGlideInit()")
    tab = re.search(r"\bfx_perf_defaults\s*\[\s*\]\s*\[\s*2\s*\]\s*=\s*\{(.*?)\}\s*;", first, re.S)
    if tab is None:
        return probs + ["no fx_perf_defaults table in the first-init block: no swap default is set (pre-0.1.4)"]
    pairs = re.findall(r'\{\s*"(\w+)"\s*,\s*"([^"]*)"\s*\}', tab.group(1))
    if pairs != DEFAULTS:
        probs.append(f"fx_perf_defaults holds {pairs}, want {DEFAULTS}")
    loop = re.search(r"\bfor\s*\(\s*i\s*=\s*0\s*;\s*i\s*<\s*(\d+)\s*;\s*i\s*\+\+\s*\)\s*\{", first)
    if loop is None or int(loop.group(1)) != len(DEFAULTS):
        return probs + ["no loop over every fx_perf_defaults entry"]
    if init is not None and (tab.start() > init.start() or loop.start() > init.start()):
        probs.append("the defaults are set after grGlideInit(): a Glide reading them at init misses them")
    body = _block(first, loop.end() - 1)
    guard = _after(body, r"if\s*\(\s*!\s*getenv\s*\(\s*fx_perf_defaults\s*\[\s*i\s*\]\s*\[\s*0\s*\]\s*\)\s*\)")
    if guard is None:
        return probs + ["a default is set without asking getenv first: the user's own value would be overwritten"]
    name_val = r"fx_perf_defaults\s*\[\s*i\s*\]\s*\[\s*0\s*\]\s*,\s*fx_perf_defaults\s*\[\s*i\s*\]\s*\[\s*1\s*\]"
    if not re.search(r'_snprintf\s*\(\s*buf\s*,\s*sizeof\s*\(\s*buf\s*\)\s*,\s*"%s=%s"\s*,\s*' + name_val + r"\s*\)",
                     guard) or not re.search(r"\b_putenv\s*\(\s*buf\s*\)\s*;", guard):
        probs.append("the default is not put in the C runtime's environment (_putenv NAME=VALUE)")
    if not re.search(r"\bSetEnvironmentVariableA\s*\(\s*" + name_val + r"\s*\)\s*;", guard):
        probs.append("the default is not put in the Win32 environment (SetEnvironmentVariableA)")
    return probs


def check_swapinterval_read(fxapi):
    """0.1.6's invariant; the problems found, [] when there are none."""
    t = strip_comments(fxapi)
    cc = _after(t, r"^fxMesaCreateContext\s*\([^;{]*?\)", re.M)
    if cc is None:
        return ["no fxMesaCreateContext() definition"]
    probs = []
    read = re.search(r'if\s*\(\s*\(\s*str\s*=\s*getenv\s*\(\s*"FX_GLIDE_SWAPINTERVAL"\s*\)\s*\)\s*\)\s*\{\s*'
                     r"fxMesa->swapInterval\s*=\s*atoi\s*\(\s*str\s*\)\s*;\s*\}\s*else\s*\{\s*"
                     r"fxMesa->swapInterval\s*=\s*0\s*;\s*\}", cc)
    if not read:
        probs.append("fxMesaCreateContext does not read FX_GLIDE_SWAPINTERVAL with getenv, default 0 (0.1.6)")
    sets = SWAPINTERVAL_SET.findall(_blank_strings(t))
    if read and len(sets) != 2:
        probs.append(f"fxapi.c assigns swapInterval outside the getenv if/else ({len(sets)} assignments, want 2)")
    if re.search(r'grGetRegistryOrEnvironmentStringExt\s*\(\s*"FX_GLIDE_SWAPINTERVAL"\s*\)', t):
        probs.append("FX_GLIDE_SWAPINTERVAL is still read through Glide's "
                     "grGetRegistryOrEnvironmentStringExt (pre-0.1.6)")
    if not re.search(r"\bgrBufferSwap\s*\(\s*fxMesaCurrentCtx->swapInterval\s*\)", t):
        probs.append("no grBufferSwap is handed the context's swapInterval")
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
                    f"{', '.join(refs)} - the ICD swap defaults were NOT checked there")
    return c


@pytest.mark.parametrize("pin", sorted(PINS))
def test_the_swap_defaults_are_set_before_grglideinit(pin):
    ref = PINS[pin]
    c = _need(ref, INJECT)
    assert fss.is_ancestor(c, INJECT, ref), f"0.1.4 ({INJECT[:7]}) is not in {pin} {ref}"
    problems = check_injection(fss.show(c, ref, FXAPI))
    assert problems == [], f"{pin} {ref}: {problems}"


@pytest.mark.parametrize("pin", sorted(PINS))
def test_the_swap_interval_is_read_with_our_c_runtime(pin):
    ref = PINS[pin]
    c = _need(ref, READ)
    assert fss.is_ancestor(c, READ, ref), f"0.1.6 ({READ[:7]}) is not in {pin} {ref}"
    problems = check_swapinterval_read(fss.show(c, ref, FXAPI))
    assert problems == [], f"{pin} {ref}: {problems}"


def test_the_checks_fail_before_each_fix():
    """Each check, run on its fix's parent commit, finds the code the fix replaced."""
    c = _need(INJECT_PARENT, READ_PARENT, INJECT, READ)
    before_inject = check_injection(fss.show(c, INJECT_PARENT, FXAPI))
    assert any("pre-0.1.4" in p for p in before_inject), before_inject
    assert check_injection(fss.show(c, INJECT, FXAPI)) == []
    before_read = check_swapinterval_read(fss.show(c, READ_PARENT, FXAPI))
    assert any("pre-0.1.6" in p for p in before_read), before_read
    assert any("with getenv" in p for p in before_read), before_read
    assert check_swapinterval_read(fss.show(c, READ, FXAPI)) == []
