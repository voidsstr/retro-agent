"""voodoo-cleanroom ICD 0.1.106-quality, I10 (fork retro3dfx-gl, branch retro3dfx-0106-quality,
commit aad56e2 on retro3dfx-0104 372aa8a): the window wglCreateContext subclassed gets its own
procedure back - on IT, at wglDeleteContext and after a failed create - run through the REAL code.

Up to 0.1.105 wglDeleteContext did SetWindowLong(WindowFromDC(hDC), GWL_WNDPROC, hWNDOldProc): the
window the DC belongs to at the delete. A DC the application released, or a window destroyed
before the context, answers NULL or another window - that window was given the game window's
procedure, and the game window kept __wglMonitor, a call into the ICD after the application frees
it - and a failed wglCreateContext left the window subclassed. 0.1.106 remembers the window it
subclassed (hWNDSubclassed) and restores it in rgl_unsubclass, at the delete and on the failed-
create path.

This test extracts VERBATIM from fxwgl.c wglCreateContext, wglDeleteContext, __wglMonitor,
rgl_unsubclass (0.1.106) and the statics they share, builds
tests/native/harness/icd_unsubclass_real.c against a small fake of the Win32 window calls, and runs
eleven scenarios (each in a fresh process) on the new and the old source:
  1 the ordinary lifetime, 5 a create after a failed create, 7 two contexts on two windows: both
    builds right;
  2 a DC that belongs to another window at the delete, 3 a released DC, 4 a failed create, 6 a
    window destroyed first: 0.1.106 right, 0.1.104 wrong - the checks see the defect;
  8 the game's window procedure creates a context on the SAME window while the create's own
    activation pump dispatches to it: both builds right - and it is the scenario that reaches
    wglCreateContext's `hWNDSubclassed != hWnd` guard: without it the nested create takes the
    subclass off a window the ICD still records as subclassed (a mutant below);
  9 the same on ANOTHER window: 0.1.106 right (the guard's rgl_unsubclass gives the first window
    its procedure back - a second mutant below), 0.1.104 wrong (the first window's __wglMonitor
    forwards to the second window's procedure, and the delete gives the first window the second
    one's procedure);
  10 another module's procedure on top of __wglMonitor at the delete: both builds put the game's
    own procedure back and drop the one on top - pinned, not endorsed: it is 0.1.104's behaviour
    unchanged, and leaving __wglMonitor in a chain would be a call into the ICD after the
    application frees it (rgl_unsubclass's comment). Making it chain-safe needs SetWindowSubclass
    or window properties - a new import - and is out of scope;
  11 that module then takes itself off by putting back what it saved (our __wglMonitor) and the
    game creates a context again: both builds right - the `oldProc != __wglMonitor` test (0.1.104's)
    keeps __wglMonitor from becoming its own previous procedure (a third mutant below).
Why 8 and 9 are the only way to the guard (the review of 0.1.106-quality called it reachable by "a
second context on the same window"; it is not): wglCreateContext returns NULL at once while a
context is live (`if (ctx)`, before the guard); ctx is set only at the end of a successful create
and cleared only by wglDeleteContext, right after its rgl_unsubclass; and a failed create calls
rgl_unsubclass too - so outside a create that is still running, hWNDSubclassed is NULL at the guard.
Skips loudly without a fork clone holding both commits, or without a host C compiler.
"""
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
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_unsubclass_real.c"
NEW = "aad56e2d2d354ea50795823618edb1ca2055ce54"     # I10
OLD = "372aa8afc68e3ee27cc508fe9621d772bc94e5c6"     # retro3dfx-0104, ICD 0.1.104
WGL = "src/mesa/drivers/glide/fxwgl.c"
GLOBALS = re.compile(r"(?m)^static (?:fxMesaContext ctx|WNDPROC hWNDOldProc|int curPFD|HDC hDC|HWND hWND|"
                     r"HWND hWNDSubclassed)\b.*;$")
BOTH_RIGHT = (1, 5, 7, 8, 10, 11)
SCENARIOS = range(1, 12)
OLD_WRONG = {
    2: ("a DC moved to another window: the game window gets its procedure back",
        "a DC moved to another window: that window keeps its own procedure"),
    3: ("a released DC: the game window gets its procedure back",
        "a released DC: no SetWindowLong on no window"),
    4: ("a failed create leaves the window as it was",),
    6: ("a window destroyed first: no SetWindowLong on a dead handle",),
    9: ("a create re-entered on a second window: the first window gets its own procedure back",
        "a create re-entered on a second window: the first window's messages reach its own procedure once",
        "a create re-entered on a second window: both windows end with their own procedures"),
}


def _clone():
    if shutil.which("git") is None:
        pytest.skip("no git - the I10 real-wgl test did NOT run")
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if not b.is_dir():
            continue
        for c in sorted(b.iterdir()):
            if (c / ".git").exists() and fss.has_ref(c, NEW) and fss.has_ref(c, OLD):
                return c
    pytest.skip(f"no retro3dfx-gl clone holds {NEW[:8]} (ICD 0.1.106-quality I10) and {OLD[:8]} - the "
                "real-wgl unsubclass test did NOT run")


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the I10 real-wgl test did NOT run")
    return cc


def _func(src, name):
    """the whole definition of `name` (return type on the line before, or on the same line)"""
    pats = (r"(?m)^(?:static\s+)?[A-Za-z_][\w \t\*]*\n%s\s*\(" % re.escape(name),
            r"(?m)^(?:static\s+)?(?:[A-Za-z_]\w*[ \t]+\**)+%s\s*\(" % re.escape(name))
    for pat in pats:
        for m in re.finditer(pat, src):
            i, depth = m.end(), 1
            while depth:
                depth += {"(": 1, ")": -1}.get(src[i], 0)
                i += 1
            if not src[i:].lstrip().startswith("{"):
                continue
            j = src.index("{", i) + 1
            depth = 1
            while depth:
                depth += {"{": 1, "}": -1}.get(src[j], 0)
                j += 1
            return src[m.start():j]
    raise AssertionError(f"{name}: no definition found")


def _extract(src):
    parts = GLOBALS.findall(src)
    assert {"static fxMesaContext ctx = NULL;", "static WNDPROC hWNDOldProc;", "static HDC hDC;"} <= set(parts)
    names = ["__wglMonitor"] + (["rgl_unsubclass"] if "\nrgl_unsubclass(void)" in src else [])
    names += ["wglCreateContext", "wglDeleteContext"]
    return "\n".join(parts) + "\n\n" + "\n\n".join(_func(src, n) for n in names) + "\n"


def _build(tmp, tag, src, mutate=None):
    d = tmp / tag
    d.mkdir()
    extract = _extract(src)
    if mutate:
        old, new = mutate
        assert extract.count(old) == 1, old
        extract = extract.replace(old, new)
    (d / "unsubclass_extract.inc").write_text(extract)
    exe = d / "h"
    r = subprocess.run([_cc(), "-O0", "-std=gnu99", "-w", "-I", str(d), str(HARNESS), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"{tag}: the harness did not build:\n{r.stderr[-3000:]}"
    return exe


def _scenarios(exe, only=None):
    out = {}
    for s in (only or SCENARIOS):
        r = subprocess.run([str(exe), str(s)], capture_output=True, text=True, timeout=60)
        out[s] = (r.returncode, r.stdout)
    return out


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    c = _clone()
    tmp = tmp_path_factory.mktemp("unsubclass")
    return {tag: _scenarios(_build(tmp, tag, fss.show(c, ref, WGL))) for tag, ref in (("new", NEW), ("old", OLD))}


def test_the_new_source_restores_on_the_remembered_window_only():
    c = _clone()
    new, old = fss.show(c, NEW, WGL), fss.show(c, OLD, WGL)
    delete_new = fss.strip_comments(_func(new, "wglDeleteContext"))
    delete_old = fss.strip_comments(_func(old, "wglDeleteContext"))
    assert "WindowFromDC" in delete_old and "SetWindowLong(WindowFromDC(hDC)" in delete_old
    assert "WindowFromDC" not in delete_new and "SetWindowLong" not in delete_new
    assert delete_new.count("rgl_unsubclass();") == 1
    create_new = fss.strip_comments(_func(new, "wglCreateContext"))
    bail = create_new[create_new.index("if (error) {"):]
    bail = bail[:bail.index("return (NULL);")]
    assert "rgl_unsubclass();" in bail, "the failed-create path gives the window back"
    unsub = fss.strip_comments(_func(new, "rgl_unsubclass"))
    assert "SetWindowLong(hWNDSubclassed, GWL_WNDPROC, (LONG) hWNDOldProc)" in unsub
    assert "hWNDSubclassed = NULL;" in unsub


def test_new_source_passes_every_scenario(runs):
    for s, (rc, out) in runs["new"].items():
        assert rc == 0 and "PASSED: 0 failure(s)" in out, (s, out)


def test_old_source_right_where_the_window_is_found_again(runs):
    for s in BOTH_RIGHT:
        rc, out = runs["old"][s]
        assert rc == 0, (s, out)


def test_old_source_fails_exactly_where_windowfromdc_lies_or_the_create_fails(runs):
    for s, checks in OLD_WRONG.items():
        rc, out = runs["old"][s]
        assert rc == 1, (s, out)
        for chk in checks:
            assert f"FAIL {chk}:" in out, (s, chk, out)
        for ln in out.splitlines():
            if ln.startswith("FAIL "):
                assert any(ln.startswith(f"FAIL {chk}:") for chk in checks), (s, ln)


@pytest.mark.parametrize("mutant,old,new,scenario,check", [
    ("the guard removed: a create always unsubclasses first",
     "if (hWNDSubclassed != hWnd) {", "if (1) {", 8,
     "a create re-entered on the same window: the window still carries __wglMonitor"),
    ("the guard's rgl_unsubclass removed: another window's subclass is left on",
     "      rgl_unsubclass();   /* none is left on", "      /* none is left on", 9,
     "a create re-entered on a second window: the first window gets its own procedure back"),
    ("__wglMonitor taken as the procedure it replaces",
     "if (oldProc != __wglMonitor) {", "if (1) {", 11,
     "__wglMonitor put back by another module: the next create's chain ends at the game's procedure once"),
])
def test_a_mutant_of_the_guard_fails(tmp_path, mutant, old, new, scenario, check):
    c = _clone()
    exe = _build(tmp_path, "mutant", fss.show(c, NEW, WGL), (old, new))
    rc, out = _scenarios(exe, only=(scenario,))[scenario]
    assert rc == 1 and f"FAIL {check}:" in out, (mutant, out)
