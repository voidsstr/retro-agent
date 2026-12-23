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
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "voodoo-cleanroom" / "voodoo2"
G2 = "c" * 32
B_MD5 = "b" * 32
LOG = b"mglx 0.1.7 1a2b3c4 2026-12-21 personality=332 exe=quake2.exe\r\n"
# a whole step B log: the head, the step line, a summary with no pkt counter - what proves no packet
# (v2run.mglx_packet_proof; the review of 2026-12-23: a log with no step line no longer does)
STEP_B_LOG = (LOG + b"pkt: step B - glide2x.dll has no _fxV2XGetTransport@4 (3dfx's Glide, or a fork "
              b"without the transport)\r\n" + b"summary wglDeleteContext: frames=802 begins=792855\r\n")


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


# v2batch.py's read of the game folder after the last cell (gate.py's "box put back" check)
BOX_FINAL = {"md5": {"glide2x.dll": "cff8df2dc0681bf6608c34b6b32f42da", "glide3x.dll": None,
                     "3dfxgl.dll": "4cfb7da7421ae4f7b919a1b9d30b5128"}, "dlls": ["3DFXGL.DLL", "GLIDE2X.DLL"],
             "match": True, "why": []}


def write_batch(tmp_path, cells, reboot=True, after="3dfxgl", stopped=None, logs=None,
                host="192.168.1.243", port=9898):
    bdir = tmp_path / "batch_20261222-010000_mglx_gate"
    bdir.mkdir()
    rows = []
    for i, (label, timing, res) in enumerate(cells, 1):
        run = tmp_path / ("20261222-01%04d_%s" % (i, label))
        run.mkdir()
        (run / "results.json").write_text(json.dumps(res))
        if "mglx_log" in res:
            (run / "mglx.log").write_bytes((logs or {}).get(label, STEP_B_LOG))
        rows.append({"cell": i, "label": label, "timing": timing, "run": str(run), "fps": res.get("fps")})
    summ = {"name": "mglx_gate", "host": host, "port": port, "stopped": stopped, "reboot": reboot,
            "config_cfg": {"after": None if after is None else {"gl_driver": after}}, "cells": rows,
            "box_final": BOX_FINAL}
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


def judge(gate, bdir, shot_path, **kw):
    return gate.verdict(gate.load_batch(str(bdir)), gate.load_shots([str(shot_path)] if shot_path else []), **kw)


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


@pytest.mark.parametrize("line,also", [(b"!!! STUB glArrayElement", []),
                                       (b"!!! UNSUPPORTED glTexEnvi GL_BLEND", []),
                                       (b"log truncated", ["no packet"])])     # a cut log proves no "no packet"
def test_the_saved_mglx_log_is_read_again(gate, tmp_path, line, also):
    # results.json can say nothing (an older runner); the log beside it still fails the gate
    bdir = write_batch(tmp_path, cells_for(gate), logs={"mglx_3": STEP_B_LOG + line + b"\r\n"})
    assert failed(judge(gate, bdir, shots(tmp_path))) == ["mglx log"] + also


def test_a_missing_or_foreign_mglx_log_fails(gate, tmp_path):
    # neither proves which step the run drew with either: "no packet" fails beside "mglx log"
    bdir = write_batch(tmp_path, cells_for(gate), logs={"mglx_2": b"mglx 0.1.6 0000000 x\r\n"})
    assert failed(judge(gate, bdir, shots(tmp_path))) == ["mglx log", "mglx steps", "no packet"]
    bdir = write_batch(sub(tmp_path, "gone"), cells_for(gate))
    (Path(json.loads((bdir / "summary.json").read_text())["cells"][2]["run"]) / "mglx.log").unlink()
    assert failed(judge(gate, bdir, shots(tmp_path))) == ["mglx log", "no packet"]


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


# ---- three arms: step C, with mglx held to step B beside it (WP8, plans/mglx_gate_c.json) -------------
# B is mglx as built over a glide2x with the transport (step C), T the same mglx.dll with
# MGLX_TRANSPORT=0 (step B). Each mglx run's log says which step it drew with and which switches it read.

SW = (b"switches: log=C:\\V2\\mglx.log log_max=262144 strict=0 transport=%s validate=%s ident=0 "
      b"personality=332(exe) ignore_activate=0 cull=%s guard=0 farclip=1 d=0x00\r\n")
STEP_C = (b"pkt: step C - transport ABI 1, flags 0x0 (vertex continuation off), emitter x87 for the 7- and "
          b"9-word layouts, c for the rest, validator %s\r\n")
SUMMARY_C = b"summary wglDeleteContext: frames=802 begins=792855 pkts=549535 pkt_verts=2821421\r\n"
SUMMARY_B = b"summary wglDeleteContext: frames=802 begins=792855 tris_api=16112 polys_api=71697\r\n"


def log_c(validate=False, cull=b"default"):
    v = b"1" if validate else b"0"
    return (LOG + SW % (b"1", v, cull) + STEP_C % (b"on (MGLX_VALIDATE=1)" if validate else b"off")
            + SUMMARY_C)


def log_t():
    return LOG + SW % (b"0", b"0", b"default") + b"pkt: step B - MGLX_TRANSPORT=0\r\n" + SUMMARY_B


def run_res3(gate, arm, fps, sound=False, env=None):
    res = run_res(gate, "A" if arm == "A" else "B", fps, sound)
    if arm == "T":
        res["env"] = {"MGLX_TRANSPORT": "0"}
    if env:
        res.setdefault("env", {}).update(env)
    return res


def cells3(gate, a=(20.0, 20.1, 19.9, 20.2, 20.0), b=(22.2, 22.0, 22.1, 22.3, 22.0),
           t=(21.0, 21.1, 20.9, 21.2, 21.0), snd=(21.0, 20.0), order="ABTTBAABTTBAABT"):
    """(cells, logs) of a three-arm batch as plans/mglx_gate_c.json writes it"""
    fps = {"A": list(a), "B": list(b), "T": list(t)}
    name = {"A": "q332_%d", "B": "mglx_%d", "T": "mglxb_%d"}
    cells = [("w332", False, run_res3(gate, "A", 19.0)),
             ("v_mglx", False, run_res3(gate, "B", 20.5, env={"MGLX_VALIDATE": "1"}))]
    logs = {"v_mglx": log_c(validate=True)}
    n = {"A": 0, "B": 0, "T": 0}
    for x in order:
        lab = name[x] % (n[x] + 1)
        cells.append((lab, True, run_res3(gate, x, fps[x][n[x] % len(fps[x])])))
        n[x] += 1
        if x != "A":
            logs[lab] = log_c() if x == "B" else log_t()
    cells.append(("snd_mglx", True, run_res3(gate, "B", snd[0], sound=True)))
    logs["snd_mglx"] = log_c()
    cells.append(("snd_q332", True, run_res3(gate, "A", snd[1], sound=True)))
    cells.append(cells_for(gate)[-1])                      # z_restore
    return cells, logs


def judge3(gate, tmp_path, cells_logs, shot=True, name="b3"):
    """a three-arm batch writes packets (arm B is step C): judged as plans/mglx_gate_c.json's
    first run is, in an 86Box VM with step C allowed (gate.py --step-c); the .243 rule and the
    attended record are tests/python/test_v2_gate_stepb.py's"""
    cells, logs = cells_logs
    bdir = write_batch(sub(tmp_path, name), cells, logs=logs, host="127.0.0.1", port=19930)
    return judge(gate, bdir, shots(sub(tmp_path, name + "s")) if shot else None, allow_packets=True)


def test_a_three_arm_batch_that_meets_the_gate_passes(gate, tmp_path):
    v = judge3(gate, tmp_path, cells3(gate))
    assert failed(v) == [] and v["pass"] is True
    assert gate.ORDER3 == "ABTTBAABTTBAABT" and v["order"] == gate.ORDER3
    # the gate is A against B (step C); T is beside it
    assert v["speed"]["median_a"] == 20.0 and v["speed"]["median_b"] == 22.1
    assert v["t_arm"]["median_t"] == 21.0 and abs(v["t_arm"]["ratio_t_a"] - 1.05) < 1e-9
    assert abs(v["t_arm"]["ratio_b_t"] - 22.1 / 21.0) < 1e-9
    out = gate.render(v)
    assert "extra arm T (mglx at MGLX_TRANSPORT=0, step B; not a gate condition): median 21.00" in out
    steps = [c for c in v["checks"] if c["name"] == "mglx steps"][0]["detail"]
    assert "mglx drew step C" in steps and "T drew step B (MGLX_TRANSPORT=0)" in steps
    arms = [c for c in v["checks"] if c["name"] == "arms"][0]["detail"]
    assert arms == "7 332ee07b, 7 mglx, 5 mglx at MGLX_TRANSPORT=0"
    # a two-arm batch reports no T
    assert judge(gate, write_batch(sub(tmp_path, "two"), cells_for(gate)), shots(tmp_path))["t_arm"] is None


def test_the_extra_arm_is_reported_not_judged(gate, tmp_path):
    # step B slower than 332ee07b, and step C under 8 % over step B: the gate is still A against B
    v = judge3(gate, tmp_path, cells3(gate, t=(19.0,) * 5))
    assert failed(v) == [] and v["t_arm"]["ratio_t_a"] < 1
    v = judge3(gate, tmp_path, cells3(gate, b=(21.58,) * 5, t=(19.0,) * 5), name="slow")
    assert failed(v) == ["speed"]


@pytest.mark.parametrize("order", ["ABBAABBAABTTTTT", "ABTTBAABTTBAAB", "ATBBTAATBBTAATB", "ABTABTABTABTABT"])
def test_three_arms_must_interleave_as_the_plan_says(gate, tmp_path, order):
    v = judge3(gate, tmp_path, cells3(gate, order=order))
    assert "interleave" in failed(v)


def test_the_t_arm_is_known_by_its_environment_not_its_label(gate, tmp_path):
    cells, logs = cells3(gate)
    swapped = [("cell%d" % i, t, r) for i, (_, t, r) in enumerate(cells)]
    relogs = {"cell%d" % i: logs[lab] for i, (lab, _, _) in enumerate(cells) if lab in logs}
    assert failed(judge3(gate, tmp_path, (swapped, relogs))) == []
    # a T run without its MGLX_TRANSPORT=0 is a B run: the order breaks, and its log disagrees
    cells, logs = cells3(gate)
    cells[4][2].pop("env")
    v = judge3(gate, tmp_path, (cells, logs), name="noenv")
    assert "interleave" in failed(v) and "mglx steps" in failed(v)


@pytest.mark.parametrize("value,zero", [("0", True), ("00", True), ("0x0", True), ("0X00", True), ("-0", True),
                                        ("1", False), ("0x1", False), ("", False), (" 0", False), ("0 ", False),
                                        ("0x", False), ("zero", False), ("-", False)])
def test_mglx_transport_is_read_as_mglx_reads_it(gate, value, zero):
    # minigl/src/log.c env_int: decimal, or hex after 0x, an optional '-'; anything else keeps the default (on)
    assert gate.env_zero({"MGLX_TRANSPORT": value}, "MGLX_TRANSPORT") is zero
    assert gate.env_zero({"mglx_transport": value}, "MGLX_TRANSPORT") is zero     # Win9x names: any case
    assert gate.env_zero({}, "MGLX_TRANSPORT") is False


def _bad_step(gate, kind):
    cells, logs = cells3(gate)
    t, b = "mglxb_1", "mglx_2"
    res = {lab: r for lab, _, r in cells}
    if kind == "t_logs_step_c":
        logs[t] = log_c()
    elif kind == "b_without_transport":
        logs[b] = (LOG + SW % (b"1", b"0", b"default") + b"pkt: step B - glide2x.dll has no "
                   b"_fxV2XGetTransport@4 (3dfx's Glide, or a fork without the transport)\r\n" + SUMMARY_B)
    elif kind == "b_from_before_step_c":
        logs[b] = LOG + SW % (b"1", b"0", b"default") + SUMMARY_B
    elif kind == "b_no_packets":
        logs[b] = LOG + SW % (b"1", b"0", b"default") + STEP_C % b"off" + SUMMARY_B
    elif kind == "t_wrote_packets":
        logs[t] = LOG + SW % (b"0", b"0", b"default") + b"pkt: step B - MGLX_TRANSPORT=0\r\n" + SUMMARY_C
    elif kind == "timed_validate_env":
        res[b]["env"] = {"MGLX_VALIDATE": "1"}
    elif kind == "timed_validate_log":                   # set on the box, not by --env
        logs[b] = log_c(validate=True)
    elif kind == "timed_cull_differs":
        logs[b] = log_c(cull=b"sw")
    elif kind == "two_switches_lines":
        logs[b] = log_c() + SW % (b"1", b"0", b"hw")
    elif kind == "t_with_another_switch":
        res[t]["env"]["MGLX_EMIT"] = "c"
    elif kind == "t_log_says_transport_1":
        logs[t] = LOG + SW % (b"1", b"0", b"default") + b"pkt: step B - MGLX_TRANSPORT=0\r\n" + SUMMARY_B
    elif kind == "mixed_steps":
        logs[b] = log_c() + b"pkt: step B - MGLX_TRANSPORT=0\r\n"
    elif kind == "no_switches_line":
        logs[b] = LOG + STEP_C % b"off" + SUMMARY_C
    elif kind == "all_timed_validate_log":               # MGLX_VALIDATE=1 in the box's own environment
        for lab, timing, r in cells:
            if lab in logs and timing:
                logs[lab] = (log_c(validate=True) if logs[lab].find(b"pkt: step C") > 0 else
                             LOG + SW % (b"0", b"1", b"default") + b"pkt: step B - MGLX_TRANSPORT=0\r\n" + SUMMARY_B)
    elif kind == "all_timed_hdrfirst_log":               # MGLX_HDRFIRST=1 in the box's own environment
        for lab, timing, r in cells:
            if lab in logs and timing:
                logs[lab] = logs[lab].replace(b" farclip=1 d=0x00\r\n", b" farclip=1 d=0x00 hdrfirst=1 "
                                              b"(an emulator's store order: NOT for silicon)\r\n")
    elif kind == "t_step_b_for_another_reason":
        logs[t] = (LOG + SW % (b"0", b"0", b"default") + b"pkt: step B - glide2x.dll has no "
                   b"_fxV2XGetTransport@4 (3dfx's Glide, or a fork without the transport)\r\n" + SUMMARY_B)
    return cells, logs


@pytest.mark.parametrize("kind", ["t_logs_step_c", "b_without_transport", "b_from_before_step_c", "b_no_packets",
                                  "t_wrote_packets", "timed_validate_env", "timed_validate_log",
                                  "timed_cull_differs", "two_switches_lines", "t_with_another_switch",
                                  "t_log_says_transport_1", "mixed_steps", "no_switches_line",
                                  "all_timed_validate_log", "all_timed_hdrfirst_log",
                                  "t_step_b_for_another_reason"])
def test_each_mglx_arm_drew_with_the_step_it_stands_for(gate, tmp_path, kind):
    assert failed(judge3(gate, tmp_path, cells3(gate), name="clean")) == []
    v = judge3(gate, tmp_path, _bad_step(gate, kind), name=kind)
    assert failed(v) == ["mglx steps"], (kind, failed(v))
    # and it says what it found, in the words the operator reads
    detail = [c for c in v["checks"] if c["name"] == "mglx steps"][0]["detail"]
    assert STEP_SAYS[kind] in detail, (kind, detail)


STEP_SAYS = {
    "t_logs_step_c": "mglxb_1: MGLX_TRANSPORT=0, but its log says pkt: step C",
    "b_without_transport": "mglx_2: the step C arm, but its log says pkt: step B - glide2x.dll has no "
                           "_fxV2XGetTransport@4",
    "b_from_before_step_c": "mglx_2: the step C arm, but its log says no pkt: step line (an mglx from before step C?)",
    "b_no_packets": "mglx_2: step C attached and wrote no packet (pkts=0)",
    "t_wrote_packets": "mglxb_1: MGLX_TRANSPORT=0, but its summary counts pkts=549535",
    "timed_validate_env": "mglx_2: a timing with MGLX_VALIDATE=1 set",
    "timed_validate_log": "mglx_2: a timing with the validator on",
    "timed_cull_differs": "the timed mglx runs read different switches",
    "two_switches_lines": "mglx_2: its log has two different switches lines",
    "t_with_another_switch": "mglxb_1: a timing with MGLX_EMIT=c set",
    "t_log_says_transport_1": "mglxb_1: its log says transport=1",
    "mixed_steps": "mglx_2: drew with both steps",
    "no_switches_line": "mglx_2: its log has no switches line",
    "all_timed_validate_log": "a timing with the validator on",
    "all_timed_hdrfirst_log": "mglx_2: a timing with MGLX_HDRFIRST on (the VM's header-first store order",
    "t_step_b_for_another_reason": "mglxb_1: MGLX_TRANSPORT=0, but its log says pkt: step B - glide2x.dll has no",
}


def test_the_validated_run_is_not_a_timing_and_may_validate(gate, tmp_path):
    cells, logs = cells3(gate)
    assert cells[1][0] == "v_mglx" and cells[1][1] is False and cells[1][2]["env"] == {"MGLX_VALIDATE": "1"}
    assert failed(judge3(gate, tmp_path, (cells, logs))) == []
    # the same run made a timing: the validator slows step C, so it may not be one
    cells[1] = (cells[1][0], True, cells[1][2])
    assert "mglx steps" in failed(judge3(gate, tmp_path, (cells, logs), name="timed"))


def test_one_mglx_build_and_one_glide2x_in_all_three_arms(gate, tmp_path):
    cells, logs = cells3(gate)
    cells[4][2]["gl_dll"]["md5"] = "f" * 32                     # mglxb_1: another mglx.dll
    assert failed(judge3(gate, tmp_path, (cells, logs))) == ["one mglx build"]
    cells, logs = cells3(gate)
    cells[5][2]["glide"]["glide2x.dll"] = "glide2x_v2.dll md5 " + "e" * 32
    assert failed(judge3(gate, tmp_path, (cells, logs), name="g2")) == ["same glide2x"]


def test_the_t_arms_log_is_read_again(gate, tmp_path):
    cells, logs = cells3(gate)
    logs["mglxb_3"] = log_t() + b"!!! STUB glArrayElement\r\n"
    assert failed(judge3(gate, tmp_path, (cells, logs))) == ["mglx log"]


def test_a_two_arm_batch_keeps_its_mglx_runs_on_one_step(gate, tmp_path):
    # the M1 gate over a glide2x without the transport: every mglx run on step B, or every one on C
    cells = cells_for(gate)
    blabs = [lab for lab, _, r in cells if "mglx_log" in r]
    step_b = LOG + SW % (b"1", b"0", b"default") + b"pkt: step B - glide2x.dll has no x\r\n" + SUMMARY_B
    assert failed(judge(gate, write_batch(tmp_path, cells, logs={k: step_b for k in blabs}), shots(tmp_path))) == []
    # all at step C: on .243 that is a packet on silicon, refused; in an 86Box VM with --step-c, fine
    allc = {k: log_c() for k in blabs}
    assert failed(judge(gate, write_batch(sub(tmp_path, "c"), cells, logs=allc), shots(tmp_path))) == ["no packet"]
    assert failed(judge(gate, write_batch(sub(tmp_path, "cvm"), cells, logs=allc, host="127.0.0.1", port=19931),
                        shots(tmp_path), allow_packets=True)) == []
    mixed = {k: step_b for k in blabs}
    mixed[blabs[2]] = log_c()
    v = judge(gate, write_batch(sub(tmp_path, "m"), cells, logs=mixed), shots(tmp_path))
    assert failed(v) == ["mglx steps", "no packet"]
    # every run drew with both steps (a context on each): one step per arm, so none may
    both = {k: log_c() + step_b[len(LOG) + len(SW % (b"1", b"0", b"default")):] for k in blabs}
    assert all(b"pkt: step C" in x and b"pkt: step B" in x for x in both.values())
    v = judge(gate, write_batch(sub(tmp_path, "both"), cells, logs=both), shots(tmp_path))
    assert failed(v) == ["mglx steps", "no packet"] and "drew with both steps" in gate.render(v)


def test_the_gate_reads_what_the_step_c_plan_writes(gate):
    plan = json.loads((V2 / "plans" / "mglx_gate_c.json").read_text())
    cells = plan["cells"]
    assert plan["common"] == ["--game-dir", "E:\\GAMES\\Quake2Win9x"]

    def opt(c, name):
        return [c["args"][i + 1] for i, x in enumerate(c["args"][:-1]) if x == name]

    def arm_of(c):
        if "out/minigl/q2_3dfxgl.dll" in c["args"]:
            return "A"
        if "../minigl/out/mglx.dll" in c["args"]:
            return "T" if "MGLX_TRANSPORT=0" in opt(c, "--env") else "B"
        return None
    assert [c["label"] for c in cells][:2] == ["w332", "v_mglx"] and cells[-1]["label"] == "z_restore"
    assert arm_of(cells[0]) == "A" and cells[0]["timing"] is False
    assert arm_of(cells[1]) == "B" and cells[1]["timing"] is False and opt(cells[1], "--env") == ["MGLX_VALIDATE=1"]
    assert cells[-1]["timing"] is False and opt(cells[-1], "--gl-driver") == ["3dfxgl"]
    timed = [c for c in cells if c.get("timing", True)]
    off = [c for c in timed if "s_initsound=0" in opt(c, "--cvar")]
    assert "".join(arm_of(c) for c in off) == gate.ORDER3
    assert [arm_of(c) for c in timed if c not in off] == ["B", "A"]       # the sound-on pair, mglx first
    pins = [tuple(gate.v2run.pin_spec(p)) for p in opt(cells[0], "--pin")]
    assert pins == list(gate.v2run.MGLX_PINS)
    for c in cells:
        a = arm_of(c)
        assert opt(c, "--dll") == ["results/xport2_1223/out/glide2x_v2.dll"], c["label"]   # one glide2x, every cell
        assert opt(c, "--dll3") == ["keep"]
        if a:
            assert [tuple(gate.v2run.pin_spec(p)) for p in opt(c, "--pin")] == pins, c["label"]
            assert opt(c, "--gl-driver") == (["mgl332"] if a == "A" else ["mglx"])
        env = opt(c, "--env")
        assert env == {"T": ["MGLX_TRANSPORT=0"], "B": ([] if c["label"] != "v_mglx" else ["MGLX_VALIDATE=1"]),
                       "A": [], None: []}[a], c["label"]
    assert sum(1 for c in cells if arm_of(c) == "B") == 1 + 5 + 1
    assert sum(1 for c in cells if arm_of(c) == "T") == 5
    assert sum(1 for c in cells if arm_of(c) == "A") == 1 + 5 + 1
    # the xport build it names: fork voodoo2-g3-xport2 2c02e4c (e2706dd, the Glide deployed on .243,
    # plus the transport), results/xport2_1223/README.md
    assert "91c78e4aef8adf72ede5a15063f5ec2b" in plan["why"] and "NOT RUN YET" in plan["why"]


def test_the_step_c_plans_name_the_builds_they_run():
    """The four step C plans name the xport build they upload - results/xport2_1223/out/
    glide2x_v2.dll, 91c78e4a, fork voodoo2-g3-xport2 2c02e4c - and, where they compare with it,
    the lane's out/glide2x_v2.dll as it is (cff8df2d, fork e2706dd), never a build replaced since
    (0b4553a9 and fork 12399ea, the packed-colour xport build; 79b8644c and fork 9b594e6, the
    lane's packed build until 2026-12-22). mglx_shot_c no longer reads colour differences as the
    packed form's RGBA_COMP fault, which neither file compiles in."""
    whys = {n: json.loads((V2 / "plans" / (n + ".json")).read_text())["why"]
            for n in ("xport_inert", "xport_inert_shot", "mglx_shot_c", "mglx_gate_c")}
    for n, why in whys.items():
        assert "results/xport2_1223/out/glide2x_v2.dll" in why and "2c02e4c" in why, n
        assert "91c78e4a" in why and "NOT RUN YET" in why, n
        for gone in ("xport1222", "0b4553a9", "12399ea", "79b8644c", "9b594e6", "245774"):
            assert gone not in why, (n, gone)
    for n in ("xport_inert", "xport_inert_shot", "mglx_gate_c"):
        assert "cff8df2d" in whys[n] and "e2706dd" in whys[n], n
    assert "239630 bytes" in whys["mglx_gate_c"]
    assert "compiled into neither" in whys["mglx_shot_c"]
    assert "read a colour difference there as that fault" not in whys["mglx_shot_c"]


def test_the_log_reader_takes_step_switches_and_packets_from_mglxs_own_lines(gate):
    # the lines as minigl/src/log.c and emit_pkt.c write them (from a Wine step C run, 2026-12-22):
    # the summary splits at 200 characters, so pkts= may sit on its "(more)" line
    log = (LOG + SW % (b"1", b"0", b"default") + STEP_C % b"off"
           + b"summary wglDeleteContext: frames=802 begins=792855 vertices=4887224 flushes=804923 tris_api=16112\r\n"
           + b"summary wglDeleteContext (more): polys_api=71697 pkts=549535 pkt_verts=2821421\r\n"
           + b"summary detach: frames=802 pkts=549535\r\n")
    info, lines = gate.v2run.mglx_log_checks("mglx 0.1.7", log)
    assert lines == [] and info["pkt_steps"] == ["C"] and info["pkts"] == 549535
    assert info["switches"]["transport"] == "1" and info["switches"]["cull"] == "default"
    assert info["switches_differ"] is False
    # step B writes no pkts= item at all: zero, not unknown; no summary line: unknown
    info, _ = gate.v2run.mglx_log_checks("mglx 0.1.7", log_t())
    assert info["pkt_steps"] == ["B"] and info["pkts"] == 0
    info, _ = gate.v2run.mglx_log_checks("mglx 0.1.7", LOG)
    assert info["pkt_steps"] == [] and info["pkts"] is None and info["switches"] is None
    # "!!! pkt: step B - ..." (a refused transport) is a step line, and still a '!!!' line
    info, lines = gate.v2run.mglx_log_checks("mglx 0.1.7", LOG + b"!!! pkt: step B - the transport has a NULL member\r\n")
    assert info["pkt_steps"] == ["B"] and lines and "other '!!!'" in lines[0]


def test_the_step_c_shots_and_the_inert_check_are_planned_over_the_xport_glide2x(gate):
    """plans/mglx_shot_c.json: mglx_shot.json's windows over the xport glide2x, where mglx draws step C
    (over out/glide2x_v2.dll it falls back to step B, so mglx_shot.json's verdicts are step B's pixels),
    after a validated step C run; plans/xport_inert.json and xport_inert_shot.json: 6.5's check that the
    xport glide2x is inert under 332ee07b (fps, then pixels), with no mglx run in either"""
    xport, old = "results/xport2_1223/out/glide2x_v2.dll", "out/glide2x_v2.dll"
    role = re.compile(r"^(r1|r2|m1|m2)_(.+)$")

    def opt(c, name):
        return [c["args"][i + 1] for i, x in enumerate(c["args"][:-1]) if x == name]

    def pins_ok(c):
        return [tuple(gate.v2run.pin_spec(p)) for p in opt(c, "--pin")] == list(gate.v2run.MGLX_PINS)
    shot = json.loads((V2 / "plans" / "mglx_shot.json").read_text())
    by_label = {c["label"]: c for c in shot["cells"]}

    shot_c = json.loads((V2 / "plans" / "mglx_shot_c.json").read_text())
    assert shot_c["name"] == "mglx_shot_c" and "NOT RUN YET" in shot_c["why"] and shot_c["common"] == shot["common"]
    v, rest = shot_c["cells"][0], shot_c["cells"][1:]
    assert v["label"] == "v_mglx" and not role.match(v["label"]) and v["timing"] is False
    assert opt(v, "--gl-driver") == ["mglx"] and opt(v, "--dll") == [xport] and opt(v, "--shots") == []
    assert opt(v, "--env") == ["MGLX_VALIDATE=1"] and pins_ok(v)
    assert [c["label"] for c in rest] == [c["label"] for c in shot["cells"]]
    hold = ["--env", "MGLX_TRANSPORT=0", "--env", "FX_V2_CMD_TRANSPORT=0"]     # step B by mglx_shot.json itself

    def unheld(args):
        return args[:-4] if args[-4:] == hold else args
    for c, c0 in zip(rest, shot["cells"]):
        assert opt(c0, "--dll") == [old] and opt(c, "--dll") == [xport], c["label"]
        assert [x if x != xport else old for x in c["args"]] == unheld(c0["args"]) and c.get("timing") == c0.get("timing")
        assert not any(e.startswith("MGLX_") for e in opt(c, "--env")), c["label"]

    inert = json.loads((V2 / "plans" / "xport_inert.json").read_text())
    cells = inert["cells"]
    assert cells[0]["timing"] is False and opt(cells[0], "--dll") == [old]
    assert cells[-1]["label"] == "z_restore" and cells[-1]["timing"] is False
    timed = [c for c in cells if c.get("timing", True)]
    assert "".join({old: "A", xport: "B"}[opt(c, "--dll")[0]] for c in timed) == gate.ORDER
    for c in cells[:-1]:
        assert opt(c, "--gl-driver") == ["mgl332"] and opt(c, "--gl-dll") == ["out/minigl/q2_3dfxgl.dll"]
        assert opt(c, "--cvar") == ["s_initsound=0"] and opt(c, "--env") == [] and pins_ok(c), c["label"]
    assert "NOT RUN YET" in inert["why"] and "xport_inert_shot" in inert["why"]

    ishot = json.loads((V2 / "plans" / "xport_inert_shot.json").read_text())
    assert "NOT RUN YET" in ishot["why"] and ishot["common"] == shot["common"]
    assert [c["label"] for c in ishot["cells"]] == [c["label"] for c in shot["cells"]]
    for c in ishot["cells"]:
        m = role.match(c["label"])
        if not m:
            assert c == by_label[c["label"]]     # z_restore, as mglx_shot.json has it
            continue
        ref = by_label["%s_%s" % ("r1" if m.group(1) in ("r1", "m1") else "r2", m.group(2))]
        want = old if m.group(1)[0] == "r" else xport
        assert opt(c, "--dll") == [want] and opt(c, "--gl-driver") == ["mgl332"], c["label"]
        assert [x if x != xport else old for x in c["args"]] == ref["args"] and c["timing"] is False, c["label"]
