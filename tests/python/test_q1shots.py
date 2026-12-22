"""voodoo-cleanroom/voodoo2/q1shots.py (2026-12-21): the picture check for a file staged beside a
Quake-1-engine exe on .243 (another 3dfx MiniGL under GLQuake). Pins the frame comparison - a
pixel differs when a channel is more than 8 apart, and a frame is matched against its neighbours
n-1, n, n+1, because a triple-buffered MiniGL can show a double-buffered one's picture one swap
later (lfb1221) - and the batch the game starts from."""
import importlib.util
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "voodoo-cleanroom" / "voodoo2" / "q1shots.py"


def load():
    spec = importlib.util.spec_from_file_location("q1shots", TOOL)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def img(colour, size=(8, 8), dots=()):
    i = Image.new("RGB", size, colour)
    for xy, c in dots:
        i.putpixel(xy, c)
    return i


def test_a_pixel_differs_only_past_the_threshold_in_any_channel():
    m = load()
    a = img((100, 100, 100))
    assert m.frame_diff(a, img((108, 92, 100))) == 0              # 8 apart: the same pixel
    assert m.frame_diff(a, img((100, 100, 109))) == 64            # 9 apart in blue alone: every pixel
    assert m.frame_diff(a, img((100, 100, 100), dots=[((3, 3), (0, 0, 0))])) == 1


def test_each_frame_is_matched_against_its_neighbours_and_the_closest_kept():
    m = load()
    red, blue = img((200, 0, 0)), img((0, 0, 200))
    a = {10: red, 11: blue}
    b = {10: blue, 11: red, 12: blue}           # B shows A's picture one swap later
    got = m.best_match(a, b)
    assert got[10] == (1, 0) and got[11] == (1, 0)
    s = m.summarize(got, 64)
    assert s["frames"] == 2 and s["max_px"] == 0 and s["offsets"] == {"1": 2}


def test_a_wider_window_finds_a_run_that_is_several_frames_apart():
    """Two runs of the same driver: B drew A's frame n at n+3 (more frames before the demo's
    signon). Window 1 cannot see it; window 3 matches every frame exactly."""
    m = load()
    pics = [img((10 * k, 0, 0)) for k in range(12)]
    a = {n: pics[n] for n in range(3, 8)}
    b = {n + 3: pics[n] for n in range(0, 9)}
    assert all(p > 0 for _k, p in m.best_match(a, b, window=1).values())
    got = m.best_match(a, b, window=3)
    assert got == {n: (3, 0) for n in range(3, 8)}
    assert m.offsets(2) == [0, 1, -1, 2, -2]


def test_a_frame_with_no_neighbour_in_the_other_run_is_left_out_not_scored_zero():
    m = load()
    assert m.best_match({50: img((1, 2, 3))}, {10: img((1, 2, 3))}) == {}
    assert m.summarize({}, 64) == {"frames": 0}


def test_frames_of_different_sizes_are_refused():
    import pytest
    m = load()
    with pytest.raises(ValueError):
        m.frame_diff(img((0, 0, 0), (8, 8)), img((0, 0, 0), (8, 9)))


def test_the_game_line_fits_command_com_with_hexen_iis_switches():
    """COMMAND.COM keeps 127 characters of a batch line; v2run.run_bat refuses a longer one. The
    longest line this tool makes is Hexen II's, with its launcher's switches."""
    sys.path.insert(0, str(ROOT / "voodoo-cleanroom" / "voodoo2"))
    import v2run
    args = "-width 640 -height 480 -bpp 16 -heapsize 32768 -nocdaudio -condebug +timedemo demo1"
    bat = v2run.run_bat(r"E:\GAMES\HexenII", r"VOODOO\GLH2.EXE", args, None, r"C:\V2\S",
                        "60,61,62", [("FX_GLIDE_NO_SPLASH", "1")]).decode("ascii")
    assert "set FX_V2_SHOT=C:\\V2\\S" in bat and "set FX_GLIDE_NO_SPLASH=1" in bat
    assert "\r\nE:\r\ncd \\GAMES\\HexenII\r\nVOODOO\\GLH2.EXE " + args in bat
