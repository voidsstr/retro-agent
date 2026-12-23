"""The .243 rule for mglx, enforced in the gate tools (TASK B 2026-12-23): NO STEP C ON SILICON
until the 86Box VM has run a clean step C with the user present (docs/v2-minigl-plan.md 6.5).
Every .243 mglx run draws step B, and its own log must PROVE that no packet was written.

* v2run.mglx_packet_proof: proven by no "pkt: step C" line and a summary whose pkt counters are
  all 0 (or absent: mglx logs them only when not 0), or by no step line at all (an mglx built
  before step C has no emitter); a step B line with no summary line proves nothing.
* gate.py: the "no packet" check; on the command line it REFUSES a batch whose mglx logs do not
  prove it, and so with every --other-batch (the shot and load batches), unless --step-c (the
  attended plans/mglx_gate_c.json only). verdict() called from Python judges it only with
  allow_packets=False.
* tools/shotmatch.py --batch: a window whose mglx run's log does not prove no packet is refused
  (INSUFFICIENT), unless --step-c.
* the extra arm M (Kingpin's MiniGL 1.48, 4cfb7da7): order A B M M B A A B M M B A A B M,
  reported (its median, mglx / 1.48, 332ee07b / 1.48, its sound-on run), never judged; T and M
  in one batch are refused.
* the plans: mglx_gate.json's cells in that order, every mglx cell of the .243 plans over
  out/glide2x_v2.dll (cff8df2d, no transport); plans/xport2_inert*.json (TASK A's xport2 build
  against cff8df2d under MiniGL 1.48, sound off and the launcher's sound) have no mglx cell.

Self-contained on purpose: tests/python/test_v2_gate.py's helpers are not imported (another job
is changing that file).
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
HEAD = b"mglx 0.1.8 1a2b3c4 2026-12-23 personality=332 exe=quake2.exe\r\n"
STEP_B = b"pkt: step B - glide2x.dll has no _fxV2XGetTransport@4 (3dfx's Glide, or a fork without the transport)\r\n"
STEP_C = b"pkt: step C - transport ABI 1, flags 0x0 (vertex continuation off), emitter x87, validator off\r\n"
SUM_B = b"summary wglDeleteContext: frames=802 begins=792855 tris_api=16112 polys_api=71697\r\n"
SUM_C = b"summary wglDeleteContext: frames=802 begins=792855 pkts=549535 pkt_verts=2821421\r\n"
LOG_B = HEAD + STEP_B + SUM_B
LOG_C = HEAD + STEP_C + SUM_C


def load(name, path):
    sys.path.insert(0, str(path.parent))
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:  # pragma: no cover
        pytest.skip("%s does not import here (%s) - NOT checked" % (path.name, e))
    return m


@pytest.fixture(scope="module")
def gate():
    return load("gate_stepb", V2 / "gate.py")


@pytest.fixture(scope="module")
def shotmatch():
    return load("shotmatch_stepb", V2 / "tools" / "shotmatch.py")


# ---- the proof -----------------------------------------------------------------------------
def test_the_packet_proof(gate):
    proof = gate.v2run.mglx_packet_proof
    assert proof(LOG_B)[0] is True
    assert proof(HEAD)[0] is True                                    # before step C: no emitter
    assert proof(HEAD + STEP_B + b"summary detach: frames=3 begins=9 pkts=0\r\n")[0] is True
    ok, why, info = proof(LOG_C)
    assert ok is False and "step C" in why and info["counters"]["pkts"] == 549535
    # a step B line, but counters that say a packet went out (or a refusal that touched the FIFO)
    for summ in (b"summary x: frames=1 pkts=2\r\n", b"summary x: frames=1 pkt_verts=6\r\n",
                 b"summary x: frames=1 pkt_refused=1\r\n", b"summary x: frames=1 pkt_preps=1\r\n"):
        assert proof(HEAD + STEP_B + summ)[0] is False, summ
    assert proof(HEAD + STEP_B)[0] is False                          # no summary: counters unseen
    assert proof(HEAD + STEP_B + STEP_C + SUM_B)[0] is False         # one attach at C is enough
    assert proof(None)[0] is False


# ---- batches -------------------------------------------------------------------------------
def run_res(gate, arm, fps, sound=False):
    md5 = {"A": gate.A_MD5, "M": gate.M_MD5, "B": B_MD5}[arm]
    name = {"A": "mgl332", "M": "mgl148", "B": "mglx"}[arm]
    res = {"gl_driver": name, "demo": "demo1", "mode_ran": "640x480", "frames": 688,
           "seconds": round(688 / fps, 2), "fps": fps,
           "cvars": {"s_khz": "22", "s_primary": "0"} if sound else {"s_initsound": "0"},
           "glide": {"glide2x.dll": "glide2x_v2.dll md5 " + G2},
           "gl_dll": {"name": name + ".dll", "md5": md5, "size": 1},
           "pins": dict(gate.v2run.MGLX_PINS), "config_cfg": {"restored": True, "pins_held": True},
           "dialogs_before": [], "dialogs_after": [], "unverified": []}
    if arm == "B":
        res["mglx_log"] = "C:\\V2\\mglx.log"
        res["mglx"] = {"expected": "mglx 0.1.8", "first_line_ok": True}
    return res


FPS = {"A": [20.0, 20.1, 19.9, 20.2, 20.0], "B": [22.2, 22.0, 22.1, 22.3, 22.0], "M": [20.9, 21.0, 21.1, 20.8, 21.0]}


def cells_for(gate, order="ABBAABBAAB", m_sound=True):
    n = {"A": 0, "B": 0, "M": 0}
    lab = {"A": "q332", "B": "mglx", "M": "m148"}
    cells = [("w332", False, run_res(gate, "A", 19.0))]
    for x in order:
        cells.append(("%s_%d" % (lab[x], n[x] + 1), True, run_res(gate, x, FPS[x][n[x]])))
        n[x] += 1
    cells.append(("snd_mglx", True, run_res(gate, "B", 21.0, sound=True)))
    cells.append(("snd_q332", True, run_res(gate, "A", 20.0, sound=True)))
    if "M" in order and m_sound:
        cells.append(("snd_m148", True, run_res(gate, "M", 20.5, sound=True)))
    cells.append(("z_restore", False, {"gl_driver": "3dfxgl", "gl_dll": None, "fps": 21.0, "frames": 688,
                                       "mode_ran": "640x480", "cvars": {"s_khz": "22", "s_primary": "0"},
                                       "dialogs_after": [], "unverified": []}))
    return cells


def write_batch(d, cells, log=LOG_B, logs=None):
    bdir = d / "batch_20261223-010000_mglx_gate"
    bdir.mkdir(parents=True)
    rows = []
    for i, (label, timing, res) in enumerate(cells, 1):
        run = d / ("20261223-01%04d_%s" % (i, label))
        run.mkdir()
        (run / "results.json").write_text(json.dumps(res))
        if "mglx_log" in res:
            (run / "mglx.log").write_bytes((logs or {}).get(label, log))
        rows.append({"cell": i, "label": label, "timing": timing, "run": str(run), "fps": res.get("fps")})
    summ = {"name": "mglx_gate", "host": "192.168.1.243", "stopped": None, "reboot": True,
            "config_cfg": {"after": {"gl_driver": "3dfxgl"}}, "cells": rows}
    (bdir / "summary.json").write_text(json.dumps(summ))
    (bdir / "batch.log").write_text("batch mglx_gate\n")
    return bdir


def shots(d):
    wins = [{"name": n, "pass": True, "clean_frames": 24, "noisy_frames": 1, "ambiguous_frames": 0,
             "differing_pixels": 0, "covers": c}
            for n, c in (("140-160", ["world", "alias_model", "weapon", "hud", "pic_2d", "console_text"]),
                         ("340-365", ["polyblend", "warp", "alpha_surface", "sky"]),
                         ("540-565", ["sprite_or_beam", "dynamic_light"]))]
    p = d / "shots.json"
    p.write_text(json.dumps({"windows": wins}))
    return p


def failed(v):
    return [c["name"] for c in v["checks"] if not c["ok"]]


def judge(gate, bdir, d, **kw):
    return gate.verdict(gate.load_batch(str(bdir)), gate.load_shots([str(shots(d))]), **kw)


def test_a_step_b_batch_passes_and_says_why(gate, tmp_path):
    bdir = write_batch(tmp_path, cells_for(gate))
    v = judge(gate, bdir, tmp_path, allow_packets=False)
    assert failed(v) == []
    det = [c["detail"] for c in v["checks"] if c["name"] == "no packet"][0]
    assert det.startswith("6 mglx run(s) in 1 batch(es): every log proves no packet")
    assert gate.main([str(bdir), "--shots", str(shots(tmp_path))]) == 0


def test_a_packet_on_silicon_is_refused_unless_step_c(gate, tmp_path, capsys):
    bdir = write_batch(tmp_path, cells_for(gate), log=LOG_C)        # every mglx run at step C
    v = judge(gate, bdir, tmp_path, allow_packets=False)
    assert failed(v) == ["no packet"]
    det = [c["detail"] for c in v["checks"] if c["name"] == "no packet"][0]
    assert "mglx_1" in det and "step C" in det
    # one run at step C among step B ones: refused as well (and the steps disagree)
    mixed = write_batch(tmp_path / "mixed", cells_for(gate), logs={"mglx_3": LOG_C})
    assert failed(judge(gate, mixed, tmp_path, allow_packets=False)) == ["mglx steps", "no packet"]
    # from Python the default keeps the old contract (the check is reported, not failed)
    assert "no packet" not in failed(judge(gate, bdir, tmp_path))
    # the command line refuses it; --step-c (the attended mglx_gate_c plan) lets it through
    assert gate.main([str(bdir), "--shots", str(shots(tmp_path))]) == 1
    assert "no packet" in capsys.readouterr().out
    assert gate.main([str(bdir), "--shots", str(shots(tmp_path)), "--step-c"]) == 0


def test_the_other_batches_must_prove_it_too(gate, tmp_path):
    main_dir, shot_dir = tmp_path / "gate", tmp_path / "shot"
    bdir = write_batch(main_dir, cells_for(gate))
    other = write_batch(shot_dir, [("m1_140-160", False, run_res(gate, "B", 3.0))], log=HEAD + STEP_B)
    assert gate.main([str(bdir), "--shots", str(shots(tmp_path))]) == 0
    assert gate.main([str(bdir), "--shots", str(shots(tmp_path)), "--other-batch", str(other)]) == 1
    v = judge(gate, bdir, tmp_path, allow_packets=False, others=[gate.load_batch(str(other))])
    assert failed(v) == ["no packet"]
    assert "no summary line" in [c["detail"] for c in v["checks"] if c["name"] == "no packet"][0]


def test_the_extra_arm_m_is_reported_not_judged(gate, tmp_path):
    bdir = write_batch(tmp_path, cells_for(gate, gate.ORDER_M))
    v = judge(gate, bdir, tmp_path, allow_packets=False)
    assert failed(v) == []
    m = v["m_arm"]
    assert m["median_m"] == 21.0 and m["m_sound_fps"] == [20.5]
    assert m["ratio_b_m"] == pytest.approx(22.1 / 21.0) and m["ratio_a_m"] == pytest.approx(20.0 / 21.0)
    assert "extra arm M" in gate.render(v)
    assert v["speed"]["b_fps"] == FPS["B"] and v["speed"]["a_fps"] == FPS["A"]   # M is in neither
    # M slower than everything changes no verdict: it is not a gate condition
    slow = cells_for(gate, gate.ORDER_M)
    for _, _, res in slow:
        if res.get("gl_driver") == "mgl148":
            res["fps"] = 5.0
    assert failed(judge(gate, write_batch(tmp_path / "slow", slow), tmp_path, allow_packets=False)) == []
    # the order is the M order, and M is not an A
    assert gate.arm({"gl_dll": {"md5": gate.M_MD5}}) == "M"
    bad = write_batch(tmp_path / "order", cells_for(gate, "ABMBMAABMMBAABM"))
    assert failed(judge(gate, bad, tmp_path)) == ["interleave"]


def test_t_and_m_are_not_both_in_one_batch(gate, tmp_path):
    cells = cells_for(gate, gate.ORDER_M)
    t = run_res(gate, "B", 22.0)
    t["env"] = {"MGLX_TRANSPORT": "0"}
    cells.insert(3, ("mglx_t1", True, t))
    v = judge(gate, write_batch(tmp_path, cells), tmp_path)
    assert "arms" in failed(v)
    assert "one at most" in [c["detail"] for c in v["checks"] if c["name"] == "arms"][0]


# ---- shotmatch --batch ----------------------------------------------------------------------
def test_shotmatch_refuses_a_window_with_packets(shotmatch, tmp_path):
    rows = []
    for k, role in enumerate(("r1", "m1", "r2", "m2")):
        run = tmp_path / ("run_%s" % role)
        run.mkdir()
        res = {"gl_driver": "mglx" if role[0] == "m" else "mgl332"}
        if role[0] == "m":
            res["mglx_log"] = "C:\\V2\\mglx.log"
            (run / "mglx.log").write_bytes(LOG_C if role == "m2" else LOG_B)
        (run / "results.json").write_text(json.dumps(res))
        rows.append({"cell": k + 1, "label": "%s_140-160" % role, "run": str(run)})
    bdir = tmp_path / "batch"
    bdir.mkdir()
    (bdir / "summary.json").write_text(json.dumps({"cells": rows}))
    w = shotmatch.batch_windows(str(bdir), str(tmp_path), {})
    assert w[0][1] is None and "PACKETS" in w[0][3] and "M2" in w[0][3]
    w = shotmatch.batch_windows(str(bdir), str(tmp_path), {}, step_c=True)
    assert w[0][1] is not None and w[0][3] is None
    assert shotmatch.unproven_packets(str(tmp_path / "run_r1")) is None        # not an mglx run
    assert shotmatch.unproven_packets(str(tmp_path / "run_m1")) is None        # step B, proven


# ---- the plans ------------------------------------------------------------------------------
def plan(name):
    return json.loads((V2 / "plans" / name).read_text())


def dll_of(cell):
    a = cell["args"]
    return a[a.index("--dll") + 1] if "--dll" in a else None


def test_the_243_mglx_plans_draw_step_b(gate):
    # cff8df2d has no transport: mglx attaches at step B (its log: "glide2x.dll has no ...")
    for name in ("mglx_gate.json", "mglx_shot.json", "mglx_m1load.json"):
        p = plan(name)
        mg = [c for c in p["cells"] if "../minigl/out/mglx.dll" in c["args"]]
        assert mg, name
        assert {dll_of(c) for c in mg} == {"out/glide2x_v2.dll"}, name
        assert "No packet" in p["why"] or "NO PACKET" in p["why"], name


def test_the_gate_plan_runs_the_m_arm_in_its_order(gate):
    p = plan("mglx_gate.json")
    arms = []
    for c in p["cells"]:
        a = c["args"]
        if not c.get("timing", True) or "s_initsound=0" not in a:
            continue
        arms.append("A" if "out/minigl/q2_3dfxgl.dll" in a else "B" if "../minigl/out/mglx.dll" in a
                    else "M" if "out/minigl/mgl148.dll" in a else "?")
    assert "".join(arms) == gate.ORDER_M
    labels = [c["label"] for c in p["cells"]]
    assert labels[0] == "w332" and labels[-1] == "z_restore" and "snd_m148" in labels
    m = [c for c in p["cells"] if "out/minigl/mgl148.dll" in c["args"]]
    assert len(m) == 6 and all(dll_of(c) == "out/glide2x_v2.dll" and "mgl148" in c["args"] for c in m)
    pins = [c["args"].count("--pin") for c in p["cells"] if c["label"] != "z_restore"]
    assert set(pins) == {12}
    assert "M1 gate" in p["why"] and "never judged" in p["why"]


def test_the_xport2_inert_plans(gate):
    fps, shot = plan("xport2_inert.json"), plan("xport2_inert_shot.json")
    for p in (fps, shot):
        assert not [c for c in p["cells"] if "mglx" in c["args"]], p["name"]   # no mglx, no step C
        assert p["cells"][-1]["label"] == "z_restore"
        for c in p["cells"][:-1]:
            assert c["args"][:4] == ["--gl-driver", "mgl148", "--gl-dll", "out/minigl/mgl148.dll"]
            assert dll_of(c) in ("out/glide2x_v2.dll", "results/xport2_1223/out/glide2x_v2.dll")
            assert c["args"].count("--pin") == 12
        assert "NOT RUN YET" in p["why"] and "91c78e4a" in p["why"] and "cff8df2d" in p["why"]
    w = fps["cells"][0]
    assert w["label"] == "w_ref" and w.get("timing") is False and dll_of(w) == "out/glide2x_v2.dll"
    for snd, cv in ((False, "s_initsound=0"), (True, "s_khz=22")):
        timed = [c for c in fps["cells"][1:-1] if cv in c["args"]]
        order = "".join("X" if "xport2_1223" in dll_of(c) else "R" for c in timed)
        assert order == "RXXRRXXRRX", (snd, order)
        if snd:
            assert all("s_primary=0" in c["args"] for c in timed)
    roles = {c["label"].split("_")[0] for c in shot["cells"][:-1]}
    assert roles == {"r1", "r2", "m1", "m2"}
    for c in shot["cells"][:-1]:
        want = "results/xport2_1223/out/glide2x_v2.dll" if c["label"][0] == "m" else "out/glide2x_v2.dll"
        assert dll_of(c) == want and c.get("timing") is False and "--shots" in c["args"]


# ---- tools/inertjudge.py: the fps half of plans/xport2_inert.json ---------------------------
@pytest.fixture(scope="module")
def inert():
    return load("inertjudge_stepb", V2 / "tools" / "inertjudge.py")


def inert_res(gate, inert, arm, fps, sound=False):
    res = run_res(gate, "M", fps, sound)                  # MiniGL 1.48 staged, no mglx
    res["glide"] = {"glide2x.dll": "glide2x_v2.dll md5 " + (inert.REF_MD5 if arm == "R" else inert.CAND_MD5)}
    return res


def inert_cells(gate, inert, off=None, on=None, order="RXXRRXXRRX"):
    off = off or {"R": [30.20, 30.25, 30.15, 30.22, 30.18], "X": [30.21, 30.19, 30.20, 30.23, 30.17]}
    on = on or {"R": [26.0, 26.1, 25.9, 26.0, 26.05], "X": [26.02, 25.98, 26.0, 26.01, 26.03]}
    cells = [("w_ref", False, inert_res(gate, inert, "R", 29.0))]
    for tag, fps, snd in (("", off, False), ("s", on, True)):
        n = {"R": 0, "X": 0}
        for a in order:
            cells.append(("%s%s_%d" % (tag, "ref" if a == "R" else "x2", n[a] + 1), True,
                          inert_res(gate, inert, a, fps[a][n[a]], snd)))
            n[a] += 1
    # as a real z_restore: 3dfxgl over cff8df2d - R's glide2x md5, no pins, no MiniGL staged
    cells.append(("z_restore", False, {"gl_driver": "3dfxgl", "gl_dll": None, "fps": 21.0, "frames": 688,
                                       "mode_ran": "640x480", "cvars": {"s_khz": "22", "s_primary": "0"},
                                       "glide": {"glide2x.dll": "glide2x_v2.dll md5 " + inert.REF_MD5},
                                       "dialogs_after": [], "unverified": []}))
    return cells


def test_inertjudge_passes_an_inert_build_and_says_why(gate, inert, tmp_path):
    bdir = write_batch(tmp_path, inert_cells(gate, inert))
    v = inert.verdict(gate.load_batch(str(bdir)))
    assert v["pass"], [c for c in v["checks"] if not c["ok"]]
    s = v["speed"]["sound off"]
    assert s["median_r"] == 30.20 and s["median_x"] == 30.20 and s["spread_r"] == pytest.approx(0.10)
    assert v["speed"]["sound on"]["median_x"] == 26.01
    assert inert.main([str(bdir)]) == 0


def test_inertjudge_fails_what_the_plan_forbids(gate, inert, tmp_path):
    def fails(cells, sub):
        d = tmp_path / sub
        v = inert.verdict(gate.load_batch(str(write_batch(d, cells))))
        return [c["name"] for c in v["checks"] if not c["ok"]]
    # X slower than R's spread with sound off: 30.05 against 30.15-30.25
    slow = {"R": [30.20, 30.25, 30.15, 30.22, 30.18], "X": [30.05, 30.04, 30.06, 30.05, 30.03]}
    assert fails(inert_cells(gate, inert, off=slow), "slow") == ["speed, sound off"]
    # the order swapped in one place
    assert fails(inert_cells(gate, inert, order="RXRXRXXRRX"), "order") == ["order, sound off", "order, sound on"]
    # an mglx run in the batch: no step C may hide in an inert check
    cells = inert_cells(gate, inert)
    cells[3][2]["mglx"] = {"expected": "mglx 0.1.8"}
    assert fails(cells, "mglx") == ["one MiniGL, no mglx"]
    # another MiniGL in one run (332ee07b)
    cells = inert_cells(gate, inert)
    cells[4][2]["gl_dll"]["md5"] = gate.A_MD5
    assert fails(cells, "gl") == ["one MiniGL, no mglx"]
    # a glide2x that is neither R nor X
    cells = inert_cells(gate, inert)
    cells[5][2]["glide"] = {"glide2x.dll": "glide2x_v2.dll md5 " + "0" * 32}
    assert "arms" in fails(cells, "other")
    # a dialog left open, and a short timedemo
    cells = inert_cells(gate, inert)
    cells[2][2]["dialogs_after"] = [{"title": "Quake 2"}]
    cells[6][2]["frames"] = 400
    assert fails(cells, "dlg") == ["640x480, 688 frames", "no dialog"]
    bad = write_batch(tmp_path / "cli", inert_cells(gate, inert, off=slow))
    assert inert.main([str(bad)]) == 1
    assert inert.main([str(tmp_path / "missing")]) == 2
