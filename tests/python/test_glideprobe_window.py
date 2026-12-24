"""glideprobe opens Glide on a window of its own (voodoo-cleanroom/tools/glideprobe.c, commit
830183ed, 2026-09-12; clean-room lane tool, README 11.3).

The first glideprobe (e7276131) passed hWnd=0 to grSstWinOpen. Glide then creates and owns a
window itself and waits on messages a console program with no message pump never delivers, so
the probe reported "grSstWinOpen never returned" for EVERY SSTH3_SLI_AA_CONFIGURATION from 0 to
7 on the Voodoo 5 6000, cfg 0 and 5 included, which Quake III ran at 150 fps on that box. The
fix: make_window() creates a WS_POPUP window at the target size, the probe pumps messages around
every Glide call, passes that HWND, and destroys the window at the end. --nowindow keeps the
hWnd=0 call so the hang can be demonstrated rather than asserted.

check_window() reads the source in this repository; test_the_check_fails_on_the_hwnd0_probe runs
the same check on e7276131's glideprobe.c (git show, this repository's object store) and must
find the bug there.
"""
import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fork_source_support import strip_comments  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
REL = "voodoo-cleanroom/tools/glideprobe.c"
FIX = "830183ed"          # glideprobe: pass a real HWND - hWnd=0 hangs, and it looked like a card fault
PRE_FIX = FIX + "^"       # e7276131, the hWnd=0 probe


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


def _function(text, head):
    m = re.search(head + r"\s*\{", text)
    return _block(text, m.end() - 1) if m else None


def check_window(source):
    """The problems that make glideprobe hand Glide no window of its own; [] when there are none."""
    t = strip_comments(source)
    probs = []
    mw = _function(t, r"\bstatic\s+HWND\s+make_window\s*\(\s*int\s+w\s*,\s*int\s+h\s*\)")
    if mw is None:
        probs.append("no make_window(): the probe creates no window for Glide")
    else:
        if not re.search(r"\bRegisterClassA\s*\(", mw):
            probs.append("make_window() registers no window class")
        if not re.search(r"\bCreateWindowExA\s*\([^;]*WS_POPUP\s*\|\s*WS_VISIBLE", mw):
            probs.append("make_window() does not create a visible WS_POPUP window")
        if not re.search(r"\bpump\s*\(\s*\)\s*;", mw):
            probs.append("make_window() does not pump the new window's messages")
    if not re.search(r"\bstatic\s+void\s+pump\s*\(\s*void\s*\)\s*\{[^}]*PeekMessageA[^}]*DispatchMessageA", t):
        probs.append("no pump() draining the queue with PeekMessageA/DispatchMessageA")
    main = _function(t, r"\bint\s+main\s*\(\s*int\s+argc\s*,\s*char\s*\*\*\s*argv\s*\)")
    if main is None:
        return probs + ["no main()"]
    if re.search(r"\bp_open\s*\(\s*0\s*,", main):
        probs.append("grSstWinOpen is called with hWnd=0 - the call that hangs (pre-830183ed)")
    opens = list(re.finditer(r"\bp_open\s*\(", main))
    if len(opens) != 1:
        probs.append(f"{len(opens)} grSstWinOpen calls in main(), want exactly 1")
        return probs
    op = opens[0]
    if not re.match(r"\bp_open\s*\(\s*\(\s*FxU32\s*\)\s*\(\s*uintptr_t\s*\)\s*hwnd\s*,", main[op.start():]):
        probs.append("grSstWinOpen's first argument is not the probe's hwnd")
    nw = re.search(r"if\s*\(\s*!\s*nowindow\s*\)\s*\{", main)
    blk = _block(main, nw.end() - 1) if nw else None
    if blk is None or not re.search(r"\bhwnd\s*=\s*make_window\s*\(", blk):
        probs.append("main() does not create the window unless --nowindow is given")
    elif nw.start() > op.start():
        probs.append("the window is created after grSstWinOpen")
    if not re.search(r'"--nowindow"\s*\)\s*\)\s*nowindow\s*=\s*1\s*;', main):
        probs.append("--nowindow (the deliberate hWnd=0 demonstration) is not an explicit opt-in")
    stmt_start = max(main.rfind(c, 0, op.start()) for c in ";{}") + 1
    before = main[:stmt_start].rstrip()
    if not re.search(r"\bpump\s*\(\s*\)\s*;$", before):
        probs.append("no pump() immediately before grSstWinOpen")
    stmt_end = main.find(";", op.start())
    if not re.match(r"\s*pump\s*\(\s*\)\s*;", main[stmt_end + 1:]):
        probs.append("no pump() immediately after grSstWinOpen")
    loop = re.search(r"\bfor\s*\([^)]*\)\s*\{[^}]*\bp_swap\s*\([^)]*\)\s*;([^}]*)\}", main)
    if loop is None or not re.search(r"\bpump\s*\(\s*\)\s*;", loop.group(1)):
        probs.append("the frame loop does not pump after each grBufferSwap")
    dw = re.search(r"if\s*\(\s*hwnd\s*\)\s*\{\s*DestroyWindow\s*\(\s*hwnd\s*\)\s*;", main)
    if dw is None:
        probs.append("the window is never destroyed")
    elif dw.start() < op.start():
        probs.append("the window is destroyed before grSstWinOpen")
    return probs


def _git_show(ref):
    r = subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:{REL}"], capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"this checkout's git cannot show {ref}:{REL} ({r.stderr.decode()[-200:]!r}) - "
                    "the hWnd=0 probe was NOT checked")
    return r.stdout.decode("latin-1")


def test_glideprobe_hands_glide_its_own_window():
    problems = check_window((ROOT / REL).read_text(encoding="latin-1"))
    assert problems == [], problems


def test_the_check_fails_on_the_hwnd0_probe():
    """e7276131's glideprobe.c (830183ed's parent) is the probe that hung: the check must say so."""
    problems = check_window(_git_show(PRE_FIX))
    assert any("hWnd=0" in p for p in problems), problems
    assert any("make_window" in p for p in problems), problems
