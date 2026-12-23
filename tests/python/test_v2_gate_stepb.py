"""The .243 rule for mglx, enforced in the gate tools (TASK B 2026-12-23): NO STEP C ON SILICON
until the 86Box VM has run a clean step C with the user present (docs/v2-minigl-plan.md 6.5).
Every .243 mglx run draws step B, and its own log must PROVE that no packet was written.

* v2run.mglx_packet_proof: proven by a whole log, no "pkt: step C" line, and a step B line with a
  summary whose pkt counters are all 0 (or absent: mglx logs them only when not 0); no step
  line at all proves it only for a build shown to have no emitter (results "mglx_emitter"
  False); a step B line with no summary line proves nothing; a log that lost lines proves
  nothing (the review of 2026-12-23, R1 5 and R2 5).
* gate.py: the "no packet" check; it REFUSES a batch whose mglx logs do not prove it, and so
  with every --other-batch (the shot and load batches), unless --step-c (the attended
  plans/mglx_gate_c.json only) - and on any host but the 86Box VMs --step-c needs the attended
  record in summary.json. verdict() takes allow_packets=False by default (R1 2, R2 6). Every
  batch needs a matching box_final (R2 3).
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
# as emit_pkt.c logs it; the numbers as gglide.c builds them for an RGBA vertex: paramMask 0xF << 10,
# cullStripHdr (8 << 22) | paramMask | 3, vertexBytes (2 + 4) * 4
PROBE = (b"pkt: step B - MGLX_TRANSPORT=2 (probe): transport ABI 1, 44 bytes, flags 0x0, serial 7, "
         b"paramMask 0x00003c00, cullStripHdr 0x02003c03, vertexBytes 24, fifoRoom 65500, fifoPtr 81234560, "
         b"CMDFIFO mode as step C needs; nothing written\r\n")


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
    # no step line: proven only for a build SHOWN to have no emitter (R2 5)
    assert proof(HEAD, emitter=False)[0] is True
    assert proof(HEAD)[0] is False and proof(HEAD, emitter=True)[0] is False
    assert proof(HEAD + STEP_B + b"summary detach: frames=3 begins=9 pkts=0\r\n")[0] is True
    # a log that lost lines proves nothing, whatever else it says (minigl/src/log.c)
    for cut in (b"!!! log truncated at 262144 bytes\r\n", b"!!! log full at 2000 lines\r\n",
                b"(the log was full and started again)\r\n",
                b"summary wglDeleteContext: 12 log line(s) dropped by MGLX_LOG_MAX\r\n"):
        ok, why, info = proof(LOG_B + cut)
        assert ok is False and "not whole" in why and info["incomplete"], cut
    # the zero-packet probe (MGLX_TRANSPORT=2) is a step B attach: proven, and its fields parsed
    assert proof(HEAD + PROBE + SUM_B)[0] is True
    pr = gate.v2run.mglx_probe(HEAD + PROBE + SUM_B)
    assert pr == [{"abi": 1, "size": 44, "flags": 0, "serial": 7, "paramMask": 0x3c00,
                   "cullStripHdr": 0x2003c03, "vertexBytes": 24, "fifoRoom": 65500, "fifoPtr": 0x81234560}]
    assert gate.v2run.mglx_probe(LOG_B) == []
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


BOX_FINAL = {"when": "2026-12-23 02:00:00", "game_dir": "E:\\GAMES\\Quake2Win9x",
             "md5": {"glide2x.dll": "cff8df2dc0681bf6608c34b6b32f42da", "glide3x.dll": None,
                     "3dfxgl.dll": "4cfb7da7421ae4f7b919a1b9d30b5128"},
             "dlls": ["3DFXGL.DLL", "GLIDE2X.DLL"], "match": True, "why": []}


def write_batch(d, cells, log=LOG_B, logs=None, host="192.168.1.243", port=9898, box_final=BOX_FINAL,
                plan=None, attended=None, name="mglx_gate"):
    bdir = d / ("batch_20261223-010000_%s" % name)
    bdir.mkdir(parents=True)
    rows = []
    for i, (label, timing, res) in enumerate(cells, 1):
        run = d / ("20261223-01%04d_%s" % (i, label))
        run.mkdir()
        (run / "results.json").write_text(json.dumps(res))
        if "mglx_log" in res:
            (run / "mglx.log").write_bytes((logs or {}).get(label, log))
        rows.append({"cell": i, "label": label, "timing": timing, "run": str(run), "fps": res.get("fps")})
    summ = {"name": name, "host": host, "port": port, "stopped": None, "reboot": True,
            "config_cfg": {"after": {"gl_driver": "3dfxgl"}}, "cells": rows}
    if box_final is not None:
        summ["box_final"] = box_final
    if attended is not None:
        summ["attended"] = attended
    (bdir / "summary.json").write_text(json.dumps(summ))
    if plan is not None:
        (bdir / "plan.json").write_text(json.dumps(plan))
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
    # from Python the DEFAULT refuses it too: step C is an explicit opt-in (R1 2, R2 6)
    assert "no packet" in failed(judge(gate, bdir, tmp_path))
    assert gate.verdict(gate.load_batch(str(bdir)), gate.load_shots([str(shots(tmp_path))]))["pass"] is False
    # the command line refuses it; --step-c on .243 needs the attended record (R2 1)
    assert gate.main([str(bdir), "--shots", str(shots(tmp_path))]) == 1
    assert "no packet" in capsys.readouterr().out
    assert gate.main([str(bdir), "--shots", str(shots(tmp_path)), "--step-c"]) == 1
    v = judge(gate, bdir, tmp_path, allow_packets=True)
    assert failed(v) == ["step C attended"]
    # an 86Box VM needs no attended record
    vm = write_batch(tmp_path / "vm", cells_for(gate), log=LOG_C, host="127.0.0.1", port=19930)
    assert gate.main([str(vm), "--shots", str(shots(tmp_path)), "--step-c"]) == 0
    # .243 with an operator and a complete record
    rec = stepc_record(gate, tmp_path / "rec")
    att = write_batch(tmp_path / "att", cells_for(gate), log=LOG_C,
                      attended={"operator": "voidsstr", "stepc_record": str(rec)})
    assert gate.main([str(att), "--shots", str(shots(tmp_path)), "--step-c"]) == 0


def stepc_record(gate, d, **bad):
    """a complete attended step C record (gate.stepc_record_problems): a VM step C batch and its
    gate PASS, a .243 inert batch and its PASS, an asm diff SAME; `bad` overrides parts"""
    d.mkdir(parents=True)
    vm = d / "batch_vm_c"
    vm.mkdir()
    (vm / "summary.json").write_text(json.dumps({"host": "127.0.0.1", "port": bad.get("vm_port", 19930),
                                                 "stopped": None}))
    (vm / "plan.json").write_text(json.dumps({"step": bad.get("vm_step", "C")}))
    (d / "vm_gate.json").write_text(json.dumps({"pass": bad.get("vm_pass", True), "batch": "batch_vm_c"}))
    ib = d / "batch_inert"
    ib.mkdir()
    (ib / "summary.json").write_text(json.dumps({"host": "192.168.1.243", "stopped": None}))
    (d / "inert.json").write_text(json.dumps({"pass": bad.get("inert_pass", True)}))
    (d / "asm.json").write_text(json.dumps({"verdict": bad.get("asm", "SAME")}))
    rec = {"vm_batch": str(vm), "vm_gate": str(d / "vm_gate.json"), "inert_batch": str(ib),
           "inert_verdict": str(d / "inert.json"), "asm_diff": str(d / "asm.json")}
    for k in bad.get("drop", ()):
        rec.pop(k)
    (d / "record.json").write_text(json.dumps(rec))
    return d / "record.json"


def test_the_attended_step_c_record_is_checked_part_by_part(gate, tmp_path):
    assert gate.stepc_record_problems(str(stepc_record(gate, tmp_path / "ok")), "192.168.1.243") == []
    for sub, kw, word in (("port", {"vm_port": 9898}, "not an 86Box VM"),
                          ("step", {"vm_step": "B"}, "not a step C plan"),
                          ("vmfail", {"vm_pass": False}, "vm_gate"),
                          ("inert", {"inert_pass": False}, "inert_verdict"),
                          ("asm", {"asm": "DIFFER"}, "asm_diff"),
                          ("drop", {"drop": ("asm_diff",)}, "names no asm_diff")):
        bad = gate.stepc_record_problems(str(stepc_record(gate, tmp_path / sub, **kw)), "192.168.1.243")
        assert bad and word in "; ".join(bad), (sub, bad)
    # the inert batch must be on the host the step C batch runs on
    assert gate.stepc_record_problems(str(stepc_record(gate, tmp_path / "host")), "192.168.1.124")
    assert gate.stepc_record_problems(str(tmp_path / "missing.json"), "192.168.1.243")
    assert gate.attended_problems({"host": "192.168.1.243", "port": 9898})
    assert gate.attended_problems({"host": "127.0.0.1", "port": 19931}) == []


def test_a_batch_without_a_matching_box_final_fails(gate, tmp_path):
    for sub, bf, word in (("none", None, "no box_final"),
                          ("bad", dict(BOX_FINAL, match=False, why=["glide2x.dll is 91c78e4a, not cff8df2d"]),
                           "91c78e4a")):
        v = judge(gate, write_batch(tmp_path / sub, cells_for(gate), box_final=bf), tmp_path)
        assert failed(v) == ["box put back"], (sub, failed(v))
        assert word in [c["detail"] for c in v["checks"] if c["name"] == "box put back"][0]


def test_a_step_b_plan_holds_its_mglx_runs_by_env(gate, tmp_path):
    """plans/mglx_gate.json says "step": "B" and sets MGLX_TRANSPORT=0 on its mglx cells: those
    are arm B (not the three-arm batch's T), their logs read transport=0, and a step C line in a
    step B plan fails both "mglx steps" and "no packet" """
    held = cells_for(gate)
    sw = b"switches: transport=0 validate=0\r\n"
    for _, _, res in held:
        if res.get("gl_driver") == "mglx":
            res["env"] = {"MGLX_TRANSPORT": "0", "FX_V2_CMD_TRANSPORT": "0"}
    log = HEAD + sw + b"pkt: step B - MGLX_TRANSPORT=0\r\n" + SUM_B
    bdir = write_batch(tmp_path / "b", held, log=log, plan={"step": "B"})
    assert failed(judge(gate, bdir, tmp_path)) == []
    held_res = {"mglx": {"expected": "mglx 0.1.8"}, "env": {"MGLX_TRANSPORT": "0"}}
    assert gate.arm(held_res, "B") == "B" and gate.arm(held_res) == "T"
    cdir = write_batch(tmp_path / "c", held, log=HEAD + sw + STEP_C + SUM_C, plan={"step": "B"})
    assert {"mglx steps", "no packet"} <= set(failed(judge(gate, cdir, tmp_path)))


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
def shot_batch(tmp_path, logs, extra=None):
    rows = []
    for k, role in enumerate(("r1", "m1", "r2", "m2")):
        run = tmp_path / ("run_%s" % role)
        run.mkdir()
        res = {"gl_driver": "mglx" if role[0] == "m" else "mgl332"}
        if role[0] == "m":
            res["mglx_log"] = "C:\\V2\\mglx.log"
            res["mglx"] = {"expected": "mglx 0.1.8"}
            (run / "mglx.log").write_bytes(logs.get(role, LOG_B))
        res.update((extra or {}).get(role, {}))
        (run / "results.json").write_text(json.dumps(res))
        rows.append({"cell": k + 1, "label": "%s_140-160" % role, "run": str(run)})
    bdir = tmp_path / "batch"
    bdir.mkdir()
    (bdir / "summary.json").write_text(json.dumps({"cells": rows}))
    return bdir


def test_shotmatch_refuses_a_window_with_packets(shotmatch, tmp_path):
    bdir = shot_batch(tmp_path, {"m2": LOG_C})
    w = shotmatch.batch_windows(str(bdir), str(tmp_path), {})
    assert w[0][1] is None and "PACKETS" in w[0][3] and "M2" in w[0][3]
    w = shotmatch.batch_windows(str(bdir), str(tmp_path), {}, step_c=True)
    assert w[0][1] is not None and w[0][3] is None
    assert shotmatch.unproven_packets(str(tmp_path / "run_r1")) is None        # not an mglx run
    assert shotmatch.unproven_packets(str(tmp_path / "run_m1")) is None        # step B, proven


def test_shotmatch_refuses_a_window_whose_run_is_no_evidence(shotmatch, tmp_path):
    """gate.py's rule for a run that is no evidence, applied per window (R2 5): an unverified line,
    a restore_error, a kill, or an mglx log that names another build or a STUB"""
    for sub, logs, extra, word in (
            ("uv", {}, {"r2": {"unverified": ["!!! config.cfg pins not confirmed"]}}, "pins not confirmed"),
            ("re", {}, {"m1": {"restore_error": "restore not verified: timed out"}}, "restore not verified"),
            ("kill", {}, {"r1": {"killed": True}}, "killed"),
            ("stub", {"m2": LOG_B + b"!!! STUB glPolygonOffset\r\n"}, None, "stub(s) - glPolygonOffset")):
        d = tmp_path / sub
        d.mkdir()
        w = shotmatch.batch_windows(str(shot_batch(d, logs, extra)), str(d), {})
        assert w[0][1] is None and "UNVERIFIED" in w[0][3] and word in w[0][3], (sub, w[0][3])
    d = tmp_path / "clean"
    d.mkdir()
    w = shotmatch.batch_windows(str(shot_batch(d, {})), str(d), {})
    assert w[0][3] is None or "UNVERIFIED" not in w[0][3]


# ---- the plans ------------------------------------------------------------------------------
def plan(name):
    return json.loads((V2 / "plans" / name).read_text())


def opts(args, flag):
    return [args[i + 1] for i, a in enumerate(args) if a == flag]


def dll_of(cell):
    a = cell["args"]
    return a[a.index("--dll") + 1] if "--dll" in a else None


def dll_path(rel):
    return V2 / rel


CFF8 = "cff8df2dc0681bf6608c34b6b32f42da"
XPORT2 = "91c78e4aef8adf72ede5a15063f5ec2b"
BOX = {"glide2x.dll": CFF8, "3dfxgl.dll": "4cfb7da7421ae4f7b919a1b9d30b5128",
       "absent": ["mglx.dll", "mgl332.dll", "mgl148.dll"]}


def test_the_243_mglx_plans_draw_step_b(gate):
    """cff8df2d has no transport, and every mglx cell ALSO holds step B by its own env (R2 1):
    the plan says step B, pins the md5 of every file it stages, and names the box it leaves"""
    import hashlib
    v2r = gate.v2run
    for name in ("mglx_gate.json", "mglx_shot.json", "mglx_m1load.json"):
        p = plan(name)
        assert p.get("step") == "B" and p.get("box_final") == BOX, name
        assert p["md5"]["out/glide2x_v2.dll"] == CFF8, name
        mg = [c for c in p["cells"] if "../minigl/out/mglx.dll" in c["args"]]
        assert mg, name
        assert {dll_of(c) for c in mg} == {"out/glide2x_v2.dll"}, name
        for c in mg:
            env = dict(e.split("=", 1) for e in opts(c["args"], "--env"))
            assert env.get("MGLX_TRANSPORT") == "0" and env.get("FX_V2_CMD_TRANSPORT") == "0", (name, c["label"])
            assert v2r.step_b_by_env(list(env.items())), (name, c["label"])
        assert "No packet" in p["why"] or "NO PACKET" in p["why"], name
        # the glide2x the mglx cells stage: if it is built here, it must export no transport
        f = dll_path("out/glide2x_v2.dll")
        if f.exists():
            data = f.read_bytes()
            assert hashlib.md5(data).hexdigest() == CFF8, "out/glide2x_v2.dll is not cff8df2d"
            assert v2r.transport_exports(data) == [], "out/glide2x_v2.dll exports the transport"


def test_the_probe_plan_is_one_zero_packet_run_over_the_xport2_build(gate):
    """plans/xport2_probe.json (R1 4): mglx over 91c78e4a - the transport there - with
    MGLX_TRANSPORT=2, the probe: the lookup and the checks of step C, nothing written. Not
    held by FX_V2_CMD_TRANSPORT=0 (the probe must SEE the transport); untimed; then z_restore"""
    p = plan("xport2_probe.json")
    assert p.get("step") == "B" and p.get("box_final") == BOX
    assert p["md5"]["results/xport2_1223/out/glide2x_v2.dll"] == XPORT2
    cells = p["cells"]
    assert [c["label"] for c in cells] == ["probe", "z_restore"]
    c = cells[0]
    env = dict(e.split("=", 1) for e in opts(c["args"], "--env"))
    assert env.get("MGLX_TRANSPORT") == "2" and "FX_V2_CMD_TRANSPORT" not in env
    assert dll_of(c) == "results/xport2_1223/out/glide2x_v2.dll" and c.get("timing") is False
    assert "../minigl/out/mglx.dll" in c["args"] and c["args"].count("--pin") == 12
    assert gate.v2run.step_b_by_env(list(env.items()))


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
    # an untimed sound-on warm-up before the first sound-on cell (R2 4)
    labels = [c["label"] for c in fps["cells"]]
    sw = fps["cells"][labels.index("sw_ref")]
    assert labels.index("sw_ref") == labels.index("sref_1") - 1
    assert sw.get("timing") is False and dll_of(sw) == "out/glide2x_v2.dll"
    assert "s_khz=22" in sw["args"] and "s_primary=0" in sw["args"]
    for p in (fps, shot):
        assert p["box_final"] == BOX and p["md5"]["out/glide2x_v2.dll"] == CFF8
        assert p["md5"]["results/xport2_1223/out/glide2x_v2.dll"] == XPORT2
    for snd, cv in ((False, "s_initsound=0"), (True, "s_khz=22")):
        timed = [c for c in fps["cells"][1:-1] if cv in c["args"] and c.get("timing", True)]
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
        if snd:                               # the untimed sound-on warm-up (R2 4)
            cells.append(("sw_ref", False, inert_res(gate, inert, "R", 25.0, True)))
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
    # a noisy R cannot pass a slower X: inside R's spread (2.0) but 1.33 % slow (R2 4)
    noisy = {"R": [30.0, 31.0, 29.0, 30.5, 29.5], "X": [29.6, 29.5, 29.7, 29.6, 29.6]}
    d = tmp_path / "noisy"
    v = inert.verdict(gate.load_batch(str(write_batch(d, inert_cells(gate, inert, off=noisy)))))
    assert [c["name"] for c in v["checks"] if not c["ok"]] == ["speed, sound off"]
    s = v["speed"]["sound off"]
    assert abs(s["diff"]) <= s["spread_r"] and s["rel"] == pytest.approx(29.6 / 30.0 - 1)
    det = [c["detail"] for c in v["checks"] if c["name"] == "speed, sound off"][0]
    assert "OUTSIDE 1 %" in det and "inside it" in det
    # the box not read back, or read back wrong
    assert fails_box(gate, inert, tmp_path, None) == ["box put back"]
    assert fails_box(gate, inert, tmp_path, dict(BOX_FINAL, match=False, why=["mglx.dll left"])) == ["box put back"]


def fails_box(gate, inert, tmp_path, bf):
    d = tmp_path / ("box_%s" % ("none" if bf is None else "bad"))
    v = inert.verdict(gate.load_batch(str(write_batch(d, inert_cells(gate, inert), box_final=bf))))
    return [c["name"] for c in v["checks"] if not c["ok"]]


# ---- tools/probejudge.py: plans/xport2_probe.json (R1 4) --------------------------------------
@pytest.fixture(scope="module")
def probejudge():
    return load("probejudge_stepb", V2 / "tools" / "probejudge.py")


XPORT2_MD5 = "91c78e4aef8adf72ede5a15063f5ec2b"


def probe_cells(gate, probe_log=HEAD + PROBE + SUM_B, env=None, glide=XPORT2_MD5, exports=("_fxV2XGetTransport@4",)):
    res = run_res(gate, "B", 3.0)
    res["glide"] = {"glide2x.dll": "glide2x_v2.dll md5 " + glide}
    res["env"] = env if env is not None else {"MGLX_TRANSPORT": "2"}
    res["step_c_guard"] = {"transport_exports": list(exports), "verdict": "step B: MGLX_TRANSPORT=2"}
    res["mglx_probe"] = gate.v2run.mglx_probe(probe_log)
    z = cells_for(gate)[-1]
    return [("probe", False, res), z], {"probe": probe_log}


def judge_probe(gate, probejudge, d, cells_logs, **kw):
    cells, logs = cells_logs
    bdir = write_batch(d, cells, logs=logs, plan={"step": "B"}, name="xport2_probe", **kw)
    return probejudge.verdict(gate.load_batch(str(bdir)))


def test_probejudge_passes_a_clean_probe(gate, probejudge, tmp_path):
    v = judge_probe(gate, probejudge, tmp_path, probe_cells(gate))
    assert v["pass"], [c for c in v["checks"] if not c["ok"]]
    assert v["probe"][0]["paramMask"] == 0x3c00
    bdir = next(tmp_path.glob("batch_*"))
    assert probejudge.main([str(bdir)]) == 0 and probejudge.main([str(tmp_path / "none")]) == 2


@pytest.mark.parametrize("what,change,check", [
    ("null", dict(probe_log=HEAD + b"pkt: step B - _fxV2XGetTransport@4(1) returned NULL (no open window, "
                                   b"SSTV2_CMDFIFO_NOHOLES or SSTV2_CMDFIFO_DIRECT set, or FX_V2_CMD_TRANSPORT=0)\r\n"
                                   + SUM_B), "the transport's answer"),
    ("abi", dict(probe_log=HEAD + PROBE.replace(b"ABI 1, 44 bytes", b"ABI 2, 48 bytes") + SUM_B),
     "the transport's answer"),
    ("flags", dict(probe_log=HEAD + PROBE.replace(b"flags 0x0,", b"flags 0x1,") + SUM_B), "the transport's answer"),
    ("hdr", dict(probe_log=HEAD + PROBE.replace(b"0x02003c03", b"0x02007c03") + SUM_B), "the transport's answer"),
    ("vb", dict(probe_log=HEAD + PROBE.replace(b"vertexBytes 24", b"vertexBytes 26") + SUM_B),
     "the transport's answer"),
    ("room", dict(probe_log=HEAD + PROBE.replace(b"fifoRoom 65500", b"fifoRoom 0") + SUM_B), "the transport's answer"),
    ("glide", dict(glide=CFF8), "the probe cell"),
    ("noexport", dict(exports=()), "the probe cell"),
    ("held", dict(env={"MGLX_TRANSPORT": "2", "FX_V2_CMD_TRANSPORT": "0"}), "the probe cell"),
    ("notprobe", dict(env={"MGLX_TRANSPORT": "0"}), "the probe cell"),
    ("packet", dict(probe_log=HEAD + PROBE + STEP_C + SUM_C), "no packet"),
    ("cut", dict(probe_log=HEAD + PROBE + SUM_B + b"!!! log truncated at 262144 bytes\r\n"), "no packet"),
])
def test_probejudge_fails_what_the_probe_does_not_show(gate, probejudge, tmp_path, what, change, check):
    v = judge_probe(gate, probejudge, tmp_path, probe_cells(gate, **change))
    assert v["pass"] is False and check in [c["name"] for c in v["checks"] if not c["ok"]], (what, v["checks"])


def test_probejudge_needs_the_box_put_back(gate, probejudge, tmp_path):
    v = judge_probe(gate, probejudge, tmp_path, probe_cells(gate), box_final=None)
    assert [c["name"] for c in v["checks"] if not c["ok"]] == ["box put back"]
