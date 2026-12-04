"""lan_check.py - Quake 1's scripted `quit` must reach Host_Quit_f with the
console up.

NetQuake's Host_Quit_f opens the "really quit? y/n" menu (M_Menu_Quit_f)
unless key_dest is key_console. The timedemo and shot phases send no key, so
key_dest is key_game when their script ends; a bare `quit` left GLQuake at the
menu every time (09-28 on .124; 12-04 for three hours), and the harness's
WM_CLOSE then raised WinQuake's "Confirm Exit" box, which deactivated GLQuake
(desktop mode restored, Glide's context lost) - the close then left Glide's
command FIFO on and the next D3D title drew nothing (G01).

`toggleconsole` is a TOGGLE: it sets key_console from key_game, and would put
the console away if it were already up. So it must appear exactly once, right
before `quit`, after the last screenshot (a console in the frame is not the
demo).
"""
import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PATH = REPO / "scripts" / "benchmarks" / "lan_check.py"


@pytest.fixture(scope="module")
def lc():
    if not PATH.exists():
        pytest.skip(f"{PATH} not present")
    spec = importlib.util.spec_from_file_location("lan_check", PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lan_check"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("cls", ["GLQuake", "GLQuakeVoodoo"])
@pytest.mark.parametrize("phase", ["timedemo", "shot"])
def test_quit_runs_with_the_console_up(lc, cls, phase):
    script = getattr(lc, cls)().script(phase, 0, 0)
    assert script[-2:] == ["toggleconsole", "quit"], script[-4:]
    assert script.count("toggleconsole") == 1, "a second toggle puts the console away again"
    assert script.count("quit") == 1
    last_shot = max(i for i, c in enumerate(script) if c == "screenshot")
    assert last_shot < script.index("toggleconsole"), "the console must not be in the photograph"
    # no key reaches the game in these phases - a key would move key_dest
    assert getattr(lc, cls)().host_keys(phase, 300, 4) == []


def test_the_soak_still_answers_the_quit_menu(lc):
    """The soak sends F10/F9 into the game, so its quit menu is answered by a
    conditional Y instead (a key only into a live game)."""
    keys = lc.GLQuake().host_keys("soak", 300, 4)
    assert keys and keys[-1] == (304, "?Y")
