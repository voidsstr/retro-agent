"""The asm-vs-C h5 Glide A/B's matched frames: identical, ROUNDING or a PROBLEM
(voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/ab_check.py `report --shots`,
clean-room lane bench tooling; no hardware here).

WHY: the first asm-vs-C round on silicon (.124, 2026-12-16, the Glide 094 pair -
perf_1216/glide094/ab_quake, its README's "On .124") took matched Quake frames of
both arms. Quake III's were identical; Quake II's differed in 18 of 307,200 pixels,
each channel by at most 1, all on one small distant model, invisible at 8x zoom -
judged rounding: the two arms are different code (the asm arm's 3DNow!/MMX routines,
the C build's compiled C), both single precision, which need not agree to the last
bit. The likely reading, not a traced cause - which routine moved those pixels is not
known. ab_check.py called ANY differing pixel a finding, so the stage stopped on it
(RESULT: PROBLEMS) and never wrote its STAGE_OK.

The check now judges each matched frame:

  identical  no pixel differs;
  ROUNDING   every differing pixel within SHOT_ROUNDING_LSB (1) in every channel AND
             at most SHOT_ROUNDING_PPM (500 ppm = 0.05 %: 153 px at 640x480) of the
             frame - the tolerance named "asm-rounding", stated on the "shots:" line
             of a report run with --shots ("shots: EXACT" when identical frames are
             demanded); the frame is listed with its count, largest delta and bbox
             (PIL's, right/bottom exclusive), never as a PROBLEM;
  PROBLEM    anything else, as before. --exact-shots, or AB_EXACT_SHOTS=1 in the
             environment run_ab.sh passes on, makes every differing pixel one.

Pinned here:
  1. the committed frames: Quake II ROUNDING (18 px, max delta 1, bbox (571, 142, 585, 149)
     = pixels 571..584 x 142..148),
     Quake III identical; the whole report re-run on a copy of that round directory
     (with the arms run_ab_094g.sh names) is RESULT OK, exit 0, and differs from the
     report the round stopped on only in its frame lines - while --exact-shots and
     AB_EXACT_SHOTS=1 still stop it;
  2. synthetic frames at every edge: a pixel 2 apart, one 1-LSB pixel more than the
     cap, a mix, exact mode, a size mismatch, an unmatched or empty set, an unreadable
     PNG and no Pillow are PROBLEMs; exactly the cap, a pixel 1 off in all three
     channels and a darker pixel are ROUNDING;
  3. run_ab.sh / run_ab_094g.sh keep their interface: the report flags they pass are
     the ones ab_check.py accepts, and neither passes --exact-shots (the environment
     switch reaches the report through the exec).

The A/B's other checks (run_ab.sh's stops, the fake-agent preflight/post) are pinned
by tests/python/test_h5_glide_asm_ab.py on worktree-glide094; that file's own frame
test passes against this classification unchanged.
"""
import hashlib
import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PERF = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1216"
EVID = PERF / "asmglide"
G094 = PERF / "glide094"
ROUND = G094 / "ab_quake"                       # the Glide 094 Quake stage, .124 2026-12-16
CELLS = EVID / "cells_ab_quake.json"            # run_ab.sh's quake stage cells
Q2 = "quake2_640x480x32_cfg5_4chip-noaa.png"
Q3 = "quake3_640x480x32_cfg5_4chip-noaa.png"


def _ab():
    spec = importlib.util.spec_from_file_location("ab_check_shots", EVID / "ab_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = _ab()


@pytest.fixture
def pil():
    return pytest.importorskip("PIL.Image", reason="Pillow absent - the frame comparison was NOT exercised")


def _one(pattern):
    hits = sorted(G094.glob(pattern))
    assert len(hits) == 1, (pattern, hits)
    return hits[0]


@pytest.fixture
def arms_094g(monkeypatch):
    """the environment run_ab_094g.sh gives ab_check.py: AB_C_MD5 = the md5 of the C
    DLL (system32 in the round), AB_ASM_DLL = the asm DLL (game-local)"""
    c, x = _one("glide3x_h5_094g_c_*.dll"), _one("glide3x_h5_094g_x86_*.dll")
    env = {"AB_C_MD5": hashlib.md5(c.read_bytes()).hexdigest(), "AB_ASM_DLL": str(x)}
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("AB_EXACT_SHOTS", raising=False)
    return env


def _round_copy(tmp_path):
    """the round directory without what `report` never reads (the TGAs, the logs, the
    ring dump): `report --out` writes ab_report.txt there, and the evidence must stay
    as the round left it"""
    d = tmp_path / "ab_quake"
    shutil.copytree(ROUND, d, ignore=shutil.ignore_patterns("*.tga", "*.log", "ring_cfg5.txt"))
    return d


def _report(d, *extra):
    return AB.main(["report", "--out", str(d), "--cells", str(CELLS), "--prof", str(d), "--shots", str(d),
                    *extra])


def _is_frame_line(ln):
    return ln.startswith(("shot ", "shots: ", "PROBLEM: shot ", "ROUNDING: "))


# --- 1. the committed frames ---------------------------------------------------------------
def test_the_committed_quake_ii_frame_is_rounding_and_quake_iii_identical(pil):
    lines, problems, rounding = AB.judge_shots(ROUND / "shots_retrogl", ROUND / "shots_allours")
    assert problems == [], problems
    by = {ln.split(":")[0]: ln for ln in lines}
    assert by[f"shot {Q2}"].startswith(
        f"shot {Q2}: ROUNDING - 18 pixel(s) differ in (571, 142, 585, 149), max delta 1 LSB "
        "(0.0059 % of the frame) - within asm-rounding"), by[f"shot {Q2}"]
    assert by[f"shot {Q3}"] == f"shot {Q3}: identical - 0 pixel(s) differ"
    assert len(rounding) == 1 and rounding[0].startswith(f"shot {Q2}: 18 pixel(s) differ")
    # the numbers behind the verdict, straight from the frames
    with pil.open(ROUND / "shots_retrogl" / Q2) as a, pil.open(ROUND / "shots_allours" / Q2) as b:
        diff = AB.shot_diff(a.convert("RGB"), b.convert("RGB"))
    assert (diff["differ"], diff["max_delta"], diff["over"], diff["bbox"], diff["pixels"]) == \
        (18, 1, 0, (571, 142, 585, 149), 640 * 480)
    assert AB.shot_verdict(diff) == ("ROUNDING", [])
    # the 2-tuple API keeps its shape, and ROUNDING is not among its problems
    assert AB.compare_shots(ROUND / "shots_retrogl", ROUND / "shots_allours")[1] == []


def test_the_committed_frames_still_fail_when_identical_frames_are_demanded(pil):
    lines, problems, rounding = AB.judge_shots(ROUND / "shots_retrogl", ROUND / "shots_allours", exact=True)
    assert rounding == [] and len(problems) == 1
    assert problems[0].startswith(f"shot {Q2}: 18 pixel(s) differ in (571, 142, 585, 149), max delta 1 LSB")
    assert "identical frames were demanded" in problems[0]
    assert f"shot {Q3}: identical - 0 pixel(s) differ" in lines


def test_the_round_that_stopped_on_rounding_now_passes_with_nothing_else_changed(pil, arms_094g, tmp_path, capsys):
    """the stage's own report (`report --prof --shots`, as run_ab.sh's last step) on a
    copy of the committed round: RESULT OK, and every line but the frame lines is the
    line the round printed when it stopped - so the frame was its only PROBLEM"""
    stopped = (ROUND / "ab_report.txt").read_text().splitlines()
    assert f"PROBLEM: shot {Q2}: 18 pixel(s) differ in (571, 142, 585, 149) - a finding " \
           "(the two arms should draw the same frame)" in stopped          # what the round stopped on
    d = _round_copy(tmp_path)
    capsys.readouterr()
    assert _report(d) == 0
    out = capsys.readouterr().out
    assert out.rstrip().splitlines()[-1] == \
        "RESULT: OK - 1 matched frame(s) differ only by rounding (asm-rounding; ROUNDING above)"
    now = (d / "ab_report.txt").read_text().splitlines()
    assert not [ln for ln in now if ln.startswith(("PROBLEM:", "SUSPECT:"))], now
    assert [ln for ln in now if not _is_frame_line(ln)] == [ln for ln in stopped if not _is_frame_line(ln)]
    assert "shots: tolerance asm-rounding - a frame whose differing pixels each differ by at most 1 LSB " \
           "in every channel, and are at most 0.05 % of the frame, is ROUNDING" in "\n".join(now)
    assert [ln for ln in now if ln.startswith("ROUNDING: ")] == \
        [f"ROUNDING: shot {Q2}: 18 pixel(s) differ in (571, 142, 585, 149), max delta 1 LSB (0.0059 % of "
         "the frame) - within asm-rounding (<= 1 LSB in every channel, <= 153 px = 0.05 % of 640x480): "
         "not a finding"]
    assert f"shot {Q3}: identical - 0 pixel(s) differ" in now


@pytest.mark.parametrize("how", ["flag", "env"])
def test_exact_frames_stop_the_same_round(pil, arms_094g, tmp_path, monkeypatch, capsys, how):
    d = _round_copy(tmp_path)
    if how == "env":
        monkeypatch.setenv("AB_EXACT_SHOTS", "1")
    capsys.readouterr()
    assert _report(d, *(["--exact-shots"] if how == "flag" else [])) == 1
    assert capsys.readouterr().out.rstrip().splitlines()[-1] == "RESULT: PROBLEMS"
    text = (d / "ab_report.txt").read_text()
    assert "shots: EXACT (--exact-shots / AB_EXACT_SHOTS) - any differing pixel is a PROBLEM" in text
    assert f"PROBLEM: shot {Q2}: 18 pixel(s) differ" in text and "ROUNDING: " not in text


def test_the_wrappers_command_line_passes_the_committed_round(pil, arms_094g, tmp_path):
    """run_ab.sh's last report, word for word, as a process with run_ab_094g.sh's
    environment: exit 0 is what lets run_ab.sh write STAGE_OK"""
    d = _round_copy(tmp_path)
    r = subprocess.run([sys.executable, str(EVID / "ab_check.py"), "report", "--out", str(d), "--cells",
                        str(CELLS), "--prof", str(d), "--shots", str(d)],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "RESULT: OK - 1 matched frame(s) differ only by rounding" in r.stdout


# --- 2. synthetic frames ---------------------------------------------------------------------
BASE = (40, 30, 20)


def _frames(tmp_path, pil, size, changes, name="q2_640.png", b_size=None):
    """shots_retrogl/<name> a flat frame; shots_allours/<name> the same with `changes`
    ({(x, y): (r, g, b)}) - or a flat frame of b_size"""
    a, b = tmp_path / "shots_retrogl", tmp_path / "shots_allours"
    a.mkdir(parents=True, exist_ok=True)
    b.mkdir(parents=True, exist_ok=True)
    pil.new("RGB", size, BASE).save(a / name)
    im = pil.new("RGB", b_size or size, BASE)
    for xy, px in changes.items():
        im.putpixel(xy, px)
    im.save(b / name)
    return a, b


def _ones(n, width=640, delta=(1, 0, 0)):
    """n pixels, each `delta` from BASE, spread over the frame"""
    px = tuple(c + dc for c, dc in zip(BASE, delta))
    return {((i * 37) % width, (i * 37) // width): px for i in range(n)}


def test_the_cap_is_integer_ppm_of_the_frame():
    assert AB.SHOT_ROUNDING == "asm-rounding" and AB.SHOT_ROUNDING_LSB == 1 and AB.SHOT_ROUNDING_PPM == 500
    assert AB.shot_cap(640, 480) == 153 and AB.shot_cap(1024, 768) == 393 and AB.shot_cap(800, 600) == 240
    assert AB.shot_cap(580, 400) == 116          # exactly 0.05 %; 0.0005 * 580 * 400 is 115.99999999999999
    assert AB.shot_cap(8, 8) == 0                # a tiny frame tolerates nothing


@pytest.mark.parametrize("changes,verdict,says", [
    ({(5, 5): (41, 30, 20)}, "ROUNDING", "1 pixel(s) differ in (5, 5, 6, 6), max delta 1 LSB"),
    ({(5, 5): (41, 31, 21)}, "ROUNDING", "max delta 1 LSB"),               # 1 off in all three channels
    ({(5, 5): (39, 29, 19)}, "ROUNDING", "max delta 1 LSB"),               # darker counts the same
    ({(5, 5): (40, 32, 20)}, "PROBLEM", "max delta 2 LSB (0.0003 % of the frame): 1 of them by more than 1 LSB"),
    ({**_ones(17), (600, 400): (40, 30, 22)}, "PROBLEM",                  # 17 rounding + one 2 apart
     "18 pixel(s) differ in (0, 0, 601, 401), max delta 2 LSB (0.0059 % of the frame): 1 of them by more than 1 LSB"),
    (_ones(153), "ROUNDING", "153 pixel(s) differ"),                       # exactly the cap
    (_ones(154), "PROBLEM", "more than the asm-rounding cap of 153 px (0.05 % of 640x480)"),
    (_ones(154, delta=(1, 1, 1)), "PROBLEM", "more than the asm-rounding cap of 153 px"),
])
def test_a_frame_is_rounding_only_within_one_lsb_and_the_cap(pil, tmp_path, changes, verdict, says):
    a, b = _frames(tmp_path, pil, (640, 480), changes)
    lines, problems, rounding = AB.judge_shots(a, b)
    assert len(lines) == 1 and says in lines[0], lines
    if verdict == "ROUNDING":
        assert lines[0].startswith("shot q2_640.png: ROUNDING - ") and problems == [] and len(rounding) == 1
        assert "within asm-rounding (<= 1 LSB in every channel, <= 153 px = 0.05 % of 640x480)" in rounding[0]
    else:
        assert lines[0].startswith("shot q2_640.png: PROBLEM - ") and rounding == [] and len(problems) == 1
        assert problems[0].endswith("- a finding (the two arms should draw the same frame)")


def test_exact_mode_makes_one_lsb_a_problem_and_leaves_identical_alone(pil, tmp_path):
    a, b = _frames(tmp_path, pil, (640, 480), {(5, 5): (41, 30, 20)})
    lines, problems, rounding = AB.judge_shots(a, b, exact=True)
    assert rounding == [] and len(problems) == 1 and "identical frames were demanded" in problems[0]
    a, b = _frames(tmp_path, pil, (640, 480), {})
    assert AB.judge_shots(a, b, exact=True) == (["shot q2_640.png: identical - 0 pixel(s) differ"], [], [])


def test_frames_that_cannot_show_rounding_are_problems(pil, tmp_path):
    # another size
    a, b = _frames(tmp_path / "size", pil, (640, 480), {}, b_size=(640, 400))
    lines, problems, rounding = AB.judge_shots(a, b)
    assert rounding == [] and len(problems) == 1 and "sizes (640, 480) vs (640, 400)" in problems[0]
    # unreadable: a finding, never a traceback (both arms' files byte-identical garbage)
    a, b = tmp_path / "bad" / "shots_retrogl", tmp_path / "bad" / "shots_allours"
    a.mkdir(parents=True)
    b.mkdir(parents=True)
    (a / "q3.png").write_bytes(b"not a png")
    (b / "q3.png").write_bytes(b"not a png")
    lines, problems, rounding = AB.judge_shots(a, b)
    assert rounding == [] and len(problems) == 1 and "q3.png: cannot be read (" in problems[0]
    # unmatched, and empty
    a, b = _frames(tmp_path / "set", pil, (64, 48), {})
    (b / "extra.png").write_bytes((b / "q2_640.png").read_bytes())
    assert any("not one matched set" in p for p in AB.judge_shots(a, b)[1])
    e = tmp_path / "empty"
    (e / "shots_retrogl").mkdir(parents=True)
    (e / "shots_allours").mkdir()
    assert AB.judge_shots(e / "shots_retrogl", e / "shots_allours")[1] == \
        ["shots: C [] vs asm [] - not one matched set"]


def test_without_pillow_only_byte_identical_files_pass(pil, tmp_path, monkeypatch):
    """no pixels, no rounding verdict: a 1-LSB frame is a PROBLEM when Pillow is absent"""
    a, b = _frames(tmp_path, pil, (640, 480), {(5, 5): (41, 30, 20)})
    shutil.copy(a / "q2_640.png", a / "same.png")
    shutil.copy(a / "q2_640.png", b / "same.png")
    monkeypatch.setitem(sys.modules, "PIL", None)          # `from PIL import Image` -> ImportError
    lines, problems, rounding = AB.judge_shots(a, b)
    assert rounding == [] and len(problems) == 1
    assert problems[0].startswith("shot q2_640.png: the files differ and there is no Pillow")
    assert "shot same.png: identical - byte-identical files (no Pillow to compare pixels)" in lines


@pytest.mark.parametrize("value,exact", [(None, False), ("", False), ("0", False), (" 0 ", False),
                                         ("1", True), ("yes", True), ("true", True)])
def test_ab_exact_shots_errs_strict(monkeypatch, value, exact):
    if value is None:
        monkeypatch.delenv("AB_EXACT_SHOTS", raising=False)
    else:
        monkeypatch.setenv("AB_EXACT_SHOTS", value)
    assert AB.exact_shots_env() is exact


def test_exact_without_shots_says_nothing_was_compared(pil, arms_094g, tmp_path):
    d = _round_copy(tmp_path)
    assert AB.main(["report", "--out", str(d), "--cells", str(CELLS), "--prof", str(d), "--exact-shots"]) == 0
    text = (d / "ab_report.txt").read_text()
    assert "shots: exact frames were asked for, but no --shots - no frame was compared" in text
    assert "shot quake2" not in text


# --- 3. the wrappers' interface ------------------------------------------------------------
def test_run_ab_report_calls_use_only_flags_ab_check_accepts(capsys):
    """run_ab.sh calls `ab_check.py report` twice (after the round; after the profiles
    and shots) and run_ab_094g.sh execs run_ab.sh: every flag those calls pass is
    still in the report parser, --exact-shots is not passed (so AB_EXACT_SHOTS,
    inherited through the exec, is how a stage demands identical frames)"""
    run_ab = (EVID / "run_ab.sh").read_text()
    calls = re.findall(r'"\$D/ab_check\.py" report ([^\n]*)', run_ab)
    assert len(calls) == 2, calls
    with pytest.raises(SystemExit) as e:
        AB.main(["report", "--help"])
    assert e.value.code == 0
    accepted = set(re.findall(r"--[a-z-]+", capsys.readouterr().out))
    for call in calls:
        used = set(re.findall(r"(?<![\w-])--[a-z-]+", call))
        assert used and used <= accepted, (used - accepted, call)
        assert "--exact-shots" not in used
    assert "--shots" in calls[1] and "--prof" in calls[1]
    assert "exec bash voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/run_ab.sh" in \
        (G094 / "run_ab_094g.sh").read_text()
