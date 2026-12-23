"""gate.py: the mglx M1 gate's verdict from one v2batch.py batch (docs/v2-minigl-plan.md 1.3; WP10,
voodoo-cleanroom/voodoo2/gate.py).

The gate is the one place a Voodoo 2 MiniGL result becomes a claim - "mglx is 8 % faster than Quake
II's own 332ee07b with the same frames" - so each of its conditions is checked here both ways: a
batch that meets them all PASSES, and the same batch with one condition broken FAILS and names it.
The batches are synthetic folders in the layout v2batch.py and v2run.py write (summary.json, each
cell's results.json and mglx.log); no box is involved.
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "voodoo-cleanroom" / "voodoo2"
G2 = "c" * 32
B_MD5 = "b" * 32
LOG = b"mglx 0.1.7 1a2b3c4 2026-12-21 personality=332 exe=quake2.exe\r\n"


@pytest.fixture(scope="module")
def gate():
    sys.path.insert(0, str(V2))
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("gate", V2 / "gate.py")
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:  # pragma: no cover
        pytest.skip(f"gate.py does not import here ({e}) - NOT checked")
    return m


def run_res(gate, arm, fps, sound=False):
    pins = dict(gate.v2run.MGLX_PINS)
    res = {"gl_driver": "mgl332" if arm == "A" else "mglx", "demo": "demo1", "mode_ran": "640x480",
           "frames": 688, "seconds": round(688 / fps, 2), "fps": fps,
           "cvars": {"s_khz": "22", "s_primary": "0"} if sound else {"s_initsound": "0"},
           "glide": {"glide2x.dll": "glide2x_v2.dll md5 " + G2},
           "gl_dll": {"name": ("mgl332" if arm == "A" else "mglx") + ".dll",
                      "md5": gate.A_MD5 if arm == "A" else B_MD5, "size": 1},
           "pins": pins, "config_cfg": {"restored": True, "pins_held": True},
           "dialogs_before": [], "dialogs_after": [], "unverified": []}
    if arm == "B":
        res["mglx_log"] = "C:\\V2\\mglx.log"
        res["mglx"] = {"expected": "mglx 0.1.7", "first_line_ok": True}
    return res


def cells_for(gate, a=(20.0, 20.1, 19.9, 20.2, 20.0), b=(22.2, 22.0, 22.1, 22.3, 22.0), snd=(21.0, 20.0),
              order="ABBAABBAAB"):
    a, b = list(a), list(b)
    cells = [("w332", False, run_res(gate, "A", 19.0))]
    na = nb = 0
    for x in order:
        if x == "A":
            cells.append(("q332_%d" % (na + 1), True, run_res(gate, "A", a[na])))
            na += 1
        else:
            cells.append(("mglx_%d" % (nb + 1), True, run_res(gate, "B", b[nb])))
            nb += 1
    cells.append(("snd_mglx", True, run_res(gate, "B", snd[0], sound=True)))
    cells.append(("snd_q332", True, run_res(gate, "A", snd[1], sound=True)))
    cells.append(("z_restore", False, {"gl_driver": "3dfxgl", "gl_dll": None, "fps": 21.0, "frames": 688,
                                       "mode_ran": "640x480", "cvars": {"s_khz": "22", "s_primary": "0"},
                                       "dialogs_after": [], "unverified": []}))
    return cells


def write_batch(tmp_path, cells, reboot=True, after="3dfxgl", stopped=None, logs=None):
    bdir = tmp_path / "batch_20261222-010000_mglx_gate"
    bdir.mkdir()
    rows = []
    for i, (label, timing, res) in enumerate(cells, 1):
        run = tmp_path / ("20261222-01%04d_%s" % (i, label))
        run.mkdir()
        (run / "results.json").write_text(json.dumps(res))
        if "mglx_log" in res:
            (run / "mglx.log").write_bytes((logs or {}).get(label, LOG))
        rows.append({"cell": i, "label": label, "timing": timing, "run": str(run), "fps": res.get("fps")})
    summ = {"name": "mglx_gate", "host": "192.168.1.243", "stopped": stopped, "reboot": reboot,
            "config_cfg": {"after": None if after is None else {"gl_driver": after}}, "cells": rows}
    (bdir / "summary.json").write_text(json.dumps(summ))
    (bdir / "batch.log").write_text("batch mglx_gate\n")
    return bdir


def shots(tmp_path, **change):
    wins = [{"name": n, "pass": True, "clean_frames": 24, "noisy_frames": 1, "ambiguous_frames": 0,
             "differing_pixels": 0, "covers": c}
            for n, c in (("140-160", ["world", "alias_model", "weapon", "hud", "pic_2d", "console_text"]),
                         ("340-365", ["polyblend", "warp", "alpha_surface", "sky"]),
                         ("540-565", ["sprite_or_beam", "dynamic_light"]),
                         ("245-276", ["world", "hud"]), ("340-365@800x600", ["world", "weapon"]))]
    for k, v in change.items():
        wins[1][k] = v
    p = tmp_path / "shots.json"
    p.write_text(json.dumps({"windows": wins}))
    return p


def sub(tmp_path, name):
    """a fresh folder for a second batch in one test"""
    d = tmp_path / name
    d.mkdir()
    return d


def judge(gate, bdir, shot_path):
    return gate.verdict(gate.load_batch(str(bdir)), gate.load_shots([str(shot_path)] if shot_path else []))


def failed(v):
    return [c["name"] for c in v["checks"] if not c["ok"]]


def test_a_batch_that_meets_the_gate_passes(gate, tmp_path):
    v = judge(gate, write_batch(tmp_path, cells_for(gate)), shots(tmp_path))
    assert failed(v) == [] and v["pass"] is True
    assert v["order"] == "ABBAABBAAB"
    assert v["speed"]["median_a"] == 20.0 and v["speed"]["median_b"] == 22.1
    assert abs(v["speed"]["ratio"] - 1.105) < 1e-9
    assert v["ga"]["stop"] is False


def test_the_exit_code_says_the_verdict(gate, tmp_path, capsys):
    bdir = write_batch(tmp_path, cells_for(gate))
    assert gate.main([str(bdir), "--shots", str(shots(tmp_path))]) == 0
    assert "VERDICT: PASS" in capsys.readouterr().out
    assert gate.main([str(bdir)]) == 1          # no pixel verdict: not proven
    assert "VERDICT: FAIL (pixels)" in capsys.readouterr().out
    assert gate.main([str(tmp_path / "no-such-batch")]) == 2


@pytest.mark.parametrize("b,ok", [((21.58,) * 5, False),      # 1.079 x: below the 8 %
                                  ((21.62,) * 5, True)])      # 1.081 x
def test_the_median_must_be_8_percent_up(gate, tmp_path, b, ok):
    v = judge(gate, write_batch(tmp_path, cells_for(gate, a=(20.0,) * 5, b=b)), shots(tmp_path))
    assert ("speed" not in failed(v)) is ok and v["pass"] is ok


def test_every_mglx_run_must_beat_every_332ee07b_run(gate, tmp_path):
    # medians 1.15 x, but one mglx run (21.5) is under one 332ee07b run (22.0)
    v = judge(gate, write_batch(tmp_path, cells_for(gate, a=(20.0, 20.0, 20.0, 20.0, 22.0),
                                                    b=(23.0, 23.0, 23.0, 23.0, 21.5))), shots(tmp_path))
    assert failed(v) == ["speed"] and v["speed"]["ratio"] > 1.08
    assert v["speed"]["min_b"] == 21.5 and v["speed"]["max_a"] == 22.0


@pytest.mark.parametrize("order", ["ABABABABAB", "AAAAABBBBB", "ABBAABBAA"])
def test_the_runs_must_interleave_abba(gate, tmp_path, order):
    cells = cells_for(gate, a=(20.0,) * 6, b=(22.0,) * 6, order=order)
    v = judge(gate, write_batch(tmp_path, cells), shots(tmp_path))
    assert "interleave" in failed(v)


def test_the_arms_are_known_by_what_ran_not_by_their_labels(gate, tmp_path):
    cells = cells_for(gate)
    swapped = [("cell%d" % i, t, r) for i, (_, t, r) in enumerate(cells)]
    assert failed(judge(gate, write_batch(tmp_path, swapped), shots(tmp_path))) == []
    # an "mglx" label over 332ee07b's bytes is an A run, and the order then breaks
    cells = cells_for(gate)
    cells[2] = (cells[2][0], True, run_res(gate, "A", 22.2))
    assert "interleave" in failed(judge(gate, write_batch(sub(tmp_path, "x"), cells), shots(tmp_path)))


def test_a_run_staged_with_neither_minigl_is_refused(gate, tmp_path):
    cells = cells_for(gate)
    cells[3][2]["gl_dll"]["md5"] = "d3d7c67f" + "0" * 24
    cells[3][2].pop("mglx_log")
    cells[3][2].pop("mglx")
    assert "arms" in failed(judge(gate, write_batch(tmp_path, cells), shots(tmp_path)))


def test_the_warmup_comes_first_and_is_not_a_timing(gate, tmp_path):
    cells = cells_for(gate)[1:]
    v = judge(gate, write_batch(tmp_path, cells), shots(tmp_path))
    assert "warm-up" in failed(v)


def test_both_arms_run_over_the_same_glide2x(gate, tmp_path):
    cells = cells_for(gate)
    cells[4][2]["glide"]["glide2x.dll"] = "glide2x_v2.dll md5 " + "e" * 32
    assert failed(judge(gate, write_batch(tmp_path, cells), shots(tmp_path))) == ["same glide2x"]


def test_a_kept_glide2x_is_not_the_same_glide2x(gate, tmp_path):
    cells = cells_for(gate)
    for _, _, r in cells:
        if r.get("gl_dll"):
            r["glide"] = {}
    assert "same glide2x" in failed(judge(gate, write_batch(tmp_path, cells), shots(tmp_path)))


@pytest.mark.parametrize("key,value,check", [
    ("frames", 687, "688 frames"),
    ("mode_ran", "800x600", "640x480"),
    ("unverified", ["!!! GL_RENDERER is 'x', not 3dfxgl's"], "no !!!"),
    ("restore_error", "the original game-local glide2x.dll was NOT put back", "game folder put back"),
    ("note", "quake2.exe had to be killed: DirectSound may be degraded until a reboot", "game folder put back"),
    ("dialogs_after", [{"hwnd": "1", "title": "QUAKE2 caused an invalid page fault", "pid": 7}], "no dialog"),
    ("dialogs_after", None, "no dialog"),
    ("pins", {"gl_finish": "0"}, "pins"),
    ("config_cfg", {"restored": True, "pins_held": False}, "pins"),
    ("config_cfg", {"restored": False, "pins_held": True}, "game folder put back"),
])
def test_one_bad_run_fails_the_gate(gate, tmp_path, key, value, check):
    clean = judge(gate, write_batch(tmp_path, cells_for(gate)), shots(tmp_path))
    cells = cells_for(gate)
    cells[6][2][key] = value
    v = judge(gate, write_batch(sub(tmp_path, "bad"), cells), shots(tmp_path))
    assert clean["pass"] is True and check in failed(v) and v["pass"] is False


@pytest.mark.parametrize("line", [b"!!! STUB glArrayElement", b"!!! UNSUPPORTED glTexEnvi GL_BLEND",
                                  b"log truncated"])
def test_the_saved_mglx_log_is_read_again(gate, tmp_path, line):
    # results.json can say nothing (an older runner); the log beside it still fails the gate
    bdir = write_batch(tmp_path, cells_for(gate), logs={"mglx_3": LOG + line + b"\r\n"})
    assert failed(judge(gate, bdir, shots(tmp_path))) == ["mglx log"]


def test_a_missing_or_foreign_mglx_log_fails(gate, tmp_path):
    bdir = write_batch(tmp_path, cells_for(gate), logs={"mglx_2": b"mglx 0.1.6 0000000 x\r\n"})
    assert failed(judge(gate, bdir, shots(tmp_path))) == ["mglx log"]
    bdir = write_batch(sub(tmp_path, "gone"), cells_for(gate))
    (Path(json.loads((bdir / "summary.json").read_text())["cells"][2]["run"]) / "mglx.log").unlink()
    assert failed(judge(gate, bdir, shots(tmp_path))) == ["mglx log"]


def test_two_mglx_builds_in_one_batch_fail(gate, tmp_path):
    cells = cells_for(gate)
    cells[3][2]["gl_dll"]["md5"] = "f" * 32
    assert "one mglx build" in failed(judge(gate, write_batch(tmp_path, cells), shots(tmp_path)))


@pytest.mark.parametrize("snd,ok", [((20.1, 20.0), True), ((19.9, 20.0), False)])
def test_mglx_is_not_slower_with_sound_on(gate, tmp_path, snd, ok):
    v = judge(gate, write_batch(tmp_path, cells_for(gate, snd=snd)), shots(tmp_path))
    assert ("sound on" not in failed(v)) is ok


def test_the_batch_must_have_run_whole_on_a_clean_boot_and_restored(gate, tmp_path):
    assert "one clean boot" in failed(judge(gate, write_batch(tmp_path, cells_for(gate), reboot=False),
                                            shots(tmp_path)))
    for name, kw, check in (("s", {"stopped": "cell 5 (q332_2): v2run exit 1"}, "batch ran whole"),
                            ("c", {"after": "mglx"}, "config.cfg names 3dfxgl"),
                            ("n", {"after": None}, "config.cfg names 3dfxgl")):
        bdir = write_batch(sub(tmp_path, name), cells_for(gate), **kw)
        assert check in failed(judge(gate, bdir, shots(tmp_path))), name


def test_a_reboot_named_in_the_batch_log_counts(gate, tmp_path):
    bdir = write_batch(tmp_path, cells_for(gate), reboot=None)
    (bdir / "batch.log").write_text("batch mglx_gate\nsafe-reboot ...\n")
    assert failed(judge(gate, bdir, shots(tmp_path))) == []


@pytest.mark.parametrize("change", [{"differing_pixels": 1}, {"clean_frames": 19}, {"ambiguous_frames": 1},
                                    {"pass": False}, {"covers": ["polyblend", "warp", "alpha_surface"]}])
def test_the_pixel_gate(gate, tmp_path, change):
    bdir = write_batch(tmp_path, cells_for(gate))
    assert failed(judge(gate, bdir, shots(tmp_path))) == []
    v = judge(gate, bdir, shots(tmp_path, **change))
    assert failed(v) == ["pixels"]
    if "covers" in change:
        assert v["pixels"]["missing"] == ["sky"]


def test_no_pixel_verdict_is_not_a_pass(gate, tmp_path):
    v = judge(gate, write_batch(tmp_path, cells_for(gate)), None)
    assert failed(v) == ["pixels"] and "not proven" in v["pixels"]["why"]


def test_ga_says_stop_below_095(gate, tmp_path):
    v = judge(gate, write_batch(tmp_path, cells_for(gate, a=(20.0,) * 5, b=(18.9,) * 5, snd=(18.9, 20.0))),
              shots(tmp_path))
    assert v["ga"]["stop"] is True and abs(v["ga"]["ratio"] - 0.945) < 1e-9 and v["pass"] is False
    assert "STOP" in gate.render(v)
    ok = judge(gate, write_batch(sub(tmp_path, "x"), cells_for(gate, a=(20.0,) * 5, b=(19.1,) * 5)),
               shots(tmp_path))
    assert ok["ga"]["stop"] is False


def test_the_gate_reads_what_the_mglx_plan_writes(gate):
    # the plan the gate is for: arms, order and pins as gate.py expects them
    plan = json.loads((V2 / "plans" / "mglx_gate.json").read_text())
    labels = [c["label"] for c in plan["cells"]]
    assert labels[0] == "w332" and labels[-1] == "z_restore"
    assert gate.ORDER == "ABBAABBAAB" and gate.RATIO == 1.08 and gate.MIN_CLEAN == 20
    assert set(gate.COVERAGE) == {"world", "alias_model", "weapon", "hud", "pic_2d", "polyblend", "warp",
                                  "alpha_surface", "sky", "sprite_or_beam", "dynamic_light", "console_text"}
    a = [c for c in plan["cells"] if "out/minigl/q2_3dfxgl.dll" in c["args"]]
    b = [c for c in plan["cells"] if "../minigl/out/mglx.dll" in c["args"]]
    assert len(a) == 1 + 5 + 1 and len(b) == 5 + 1
