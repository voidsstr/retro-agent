"""TLSFAST: GR_DCL_GC reads Glide's thread-local GC straight out of the TEB on NT (clean-room lane).

Fork voidsstr/retro3dfx-glide, branch retro3dfx-094g-tlsfast (off retro3dfx-094g cc72588, the
Glide .124 runs as system32's glide3x.dll, d2c099dc), 2026-12-20.

The mingw getThreadValueFast() (fxglide.h) was TlsGetValue(_GlideRoot.tlsIndex): a kernel32
call on every Glide entry and twice per triangle on the C triangle path, 3.4 % of an RtCW frame
on the V5 6000 (vcr-kmd/evidence/perf_1219/cull). On NT, for an index below 64, the same value
is one load, fs:[_GlideRoot.tlsOffset]; initThreadStorage() decides once whether that load may
be used (h5tlsfast.h h5tls_fast_ok, run by tests/native/test_h5_tlsfast.c).

What these tests pin, because a mistake in any of them reads a wrong GC pointer - a crash or
a draw into another context - and nothing on the screen points back here:
* the change is ADDITIVE: deleting the lines marked [retro3dfx TLSFAST] gives cc72588's
  fxglide.h and gthread.c back byte for byte, h5tlsfast.h is new, and nothing else changed;
* the pin tests/native/h5tlsfast_pin.h is the fork's header, which includes nothing;
* the TEB read is in the gcc branch of getThreadValueFast only, reads fs:[tlsOffset], is
  volatile with a "memory" clobber (ordered as the TlsGetValue call was), and TlsGetValue is
  still what every other case returns;
* the decision is made once, in initThreadStorage, AFTER tlsOffset is computed and with the
  index TlsAlloc returned; freeThreadStorage clears it BEFORE TlsFree; the switch starts 0, so
  nothing before initThreadStorage takes it;
* the header's constants are the ones the offset macro and the TLS64-GUARD use (0xE10, 64),
  and the TLS64-GUARD itself still stands.

The fork is read from git objects (`git show retro3dfx-094g-tlsfast:<file>`, or the same branch
under origin/) in a retro3dfx-glide clone, so no checkout is needed; with no such clone or
branch the tests SKIP loudly.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
BRANCHES = ("retro3dfx-094g-tlsfast", "origin/retro3dfx-094g-tlsfast")
BASE = "cc72588"
SRC = "glide3x/h5/glide3/src"
EDITED = ("fxglide.h", "gthread.c")
NEW = "h5tlsfast.h"
MARK = "[retro3dfx TLSFAST]"
PIN = ROOT / "tests" / "native" / "h5tlsfast_pin.h"
GIT = shutil.which("git")


def _clone():
    if GIT is None:
        return None, BRANCHES[0]
    for p in (CR, MAIN_CR):
        for name in ("retro3dfx-glide", "retro3dfx-glide-tls"):
            c = p / "build" / name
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
        pytest.skip(f"no retro3dfx-glide clone with branch {BRANCH} - TLSFAST NOT checked")
    r = subprocess.run([GIT, "-C", str(CLONE), "show", f"{commit}:{rel}"], capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"git show {commit}:{rel} failed in {CLONE} - NOT checked")
    return r.stdout.decode("latin-1")


def branch(name):
    return show(BRANCH, f"{SRC}/{name}")


def body(text, start):
    """a C function's text from `start` to its closing brace at column 0"""
    i = text.index(start)
    j = text.index("\n}", i)
    return text[i:j + 2]


def code(s):
    return re.sub(r"/\*.*?\*/", " ", s, flags=re.S)


def squash(s):
    return re.sub(r"\s+", " ", s).strip()


def test_tlsfast_is_additive_and_touches_nothing_else():
    for name in EDITED:
        new, old = branch(name), show(BASE, f"{SRC}/{name}")
        assert new != old, f"{name}: TLSFAST changed nothing here"
        kept = "\n".join(l for l in new.split("\n") if MARK not in l)
        assert kept == old, f"{name}: TLSFAST changed a line it does not mark"
    r = subprocess.run([GIT, "-C", str(CLONE), "diff", "--name-only", BASE, BRANCH],
                       capture_output=True, text=True, check=True)
    assert sorted(r.stdout.split()) == sorted(f"{SRC}/{n}" for n in EDITED + (NEW,)), r.stdout
    new_file = branch(NEW)
    assert MARK in new_file


def test_the_pin_is_the_forks_header_and_the_header_includes_nothing():
    header = branch(NEW)
    assert PIN.read_bytes() == header.encode("latin-1"), \
        "tests/native/h5tlsfast_pin.h is not the fork's h5tlsfast.h byte for byte - copy it again"
    assert not re.search(r"^\s*#\s*include", header, re.M), \
        "h5tlsfast.h must stay pure (the host test compiles it with no Glide or Windows headers)"


def _gcc_get_thread_value_fast(h):
    """the !USE_STANDARD_TLS_FUNC block's gcc getThreadValueFast and the MSVC one after it"""
    blk = h[h.index("#define WNT_TLS_INDEX_TO_OFFSET(i)"):]
    gcc = blk[blk.index("#ifdef __GNUC__"):blk.index("#else  /* __GNUC__ */")]
    msvc = blk[blk.index("#else  /* __GNUC__ */"):]
    msvc = msvc[:msvc.index("#endif")]
    return gcc, msvc


def test_the_teb_read_is_gcc_only_volatile_and_falls_back_to_tlsgetvalue():
    h = branch("fxglide.h")
    gcc, msvc = _gcc_get_thread_value_fast(h)
    assert "extern FxU32 _grTlsFast;" in gcc
    fn = body(gcc, "static __inline unsigned long getThreadValueFast (void)")
    c = squash(code(fn))
    assert ('if (_grTlsFast) { unsigned long v; __asm__ __volatile__ ("movl %%fs:(%1), %0" : "=r" (v) : '
            '"r" (_GlideRoot.tlsOffset) : "memory"); return v; }') in c, c
    assert c.endswith("return (unsigned long) TlsGetValue(_GlideRoot.tlsIndex); }"), c
    # every TLSFAST line of fxglide.h is in that gcc block; the MSVC and the
    # USE_STANDARD_TLS_FUNC versions are 3dfx's
    marked = [l for l in h.split("\n") if MARK in l]
    assert marked and all(l in gcc for l in marked)
    assert MARK not in msvc
    std = h[h.index("#if USE_STANDARD_TLS_FUNC"):h.index("#define W95_TEB_PTR")]
    assert MARK not in std


def test_the_decision_is_made_once_after_the_offset_and_cleared_before_tlsfree():
    g = branch("gthread.c")
    # the switch: a zero-initialised global, so nothing before initThreadStorage takes it
    assert re.search(r"^FxU32 _grTlsFast; /\* \[retro3dfx TLSFAST\] \*/$", g, re.M)
    assert '#include "h5tlsfast.h" /* [retro3dfx TLSFAST] */' in g
    init = body(g, "void\ninitThreadStorage( void )\n{")
    off = init.index("_GlideRoot.tlsOffset = WNT_TLS_INDEX_TO_OFFSET(_GlideRoot.tlsIndex);")
    dec = init.index('_grTlsFast = (FxU32)h5tls_fast_ok(_GlideRoot.tlsIndex, hwcIsOSWin9x(), '
                     'GETENV("FX_GLIDE_TLSFAST"));')
    assert off < dec, "the TEB read needs tlsOffset: decide after it is computed"
    # inside the !USE_STANDARD_TLS_FUNC block that computes tlsOffset, for the gcc build only
    blk = init[init.rindex("#if !USE_STANDARD_TLS_FUNC", 0, dec):]
    assert blk.index("#if defined(__GNUC__)") < blk.index("_grTlsFast =") < blk.index("#endif")
    # set in exactly two places: here, and freeThreadStorage's clear
    assert len(re.findall(r"_grTlsFast\s*=", code(g))) == 2
    free = body(g, "void freeThreadStorage( void )\n{")
    assert free.index("_grTlsFast = 0;") < free.index("TlsFree(_GlideRoot.tlsIndex);")
    for other in ("fxglide.h", "gpci.c", "gglide.c", "gsst.c", "diglide.c"):
        assert not re.search(r"_grTlsFast\s*=", code(branch(other))), other


def test_the_header_constants_are_the_offset_macro_s_and_the_guard_s():
    h, g, t = branch("fxglide.h"), branch("gthread.c"), branch(NEW)
    assert "#define WNT_TEB_TLS_OFFSET              0xE10" in h
    assert "#define WNT_TLS_INDEX_TO_OFFSET(i)      ((i)*sizeof(DWORD)+WNT_TEB_TLS_OFFSET)" in h
    assert "#define H5TLS_NT_SLOTS_OFFSET 0xE10UL" in t
    assert "#define H5TLS_SLOTS_INLINE    64UL" in t
    # the decision: the kill switch, then 9x, then the inline-slot bound - nothing else
    fn = squash(code(body(t, "static __inline int\nh5tls_fast_ok(")))
    assert fn == ("static __inline int h5tls_fast_ok(unsigned long index, int osWin9x, const char *env) "
                  "{ if (env && env[0] == '0' && env[1] == '\\0') return 0; if (osWin9x) return 0; "
                  "return index < H5TLS_SLOTS_INLINE; }"), fn
    # the TLS64-GUARD (gthread.c) stands: a failed TlsAlloc offers no board, and the asm build
    # refuses an index of 64 or more
    init = body(g, "void\ninitThreadStorage( void )\n{")
    assert "TLS_OUT_OF_INDEXES" in init and "_GlideRoot.hwConfig.num_sst = 0;" in init
    assert "the asm triangle setup reads TLS slots 0-63 only" in init
