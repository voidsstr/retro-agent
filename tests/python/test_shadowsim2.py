"""shadowsim2.py - the shadow-FIFO model re-calibrated on P1's measured arms (clean-room lane, V5 6000).

`voodoo-cleanroom/vcr-kmd/evidence/perf_1224/shadowsim2/shadowsim2.py` replays P1's modes as built
(fork retro3dfx-094m-shadow 7b4d28e: h5shadowx.h, fifo.c) with P0's machinery
(`perf_1222/shadowsim/shadowsim.py`, loaded as committed) and fits the costs P1 constrains: cb
(cycles a byte through the mirror, on mode 2) and mode 3's per-packet cost (a fence that waits until
the bus has drained to qf bytes, a fixed fence f0, the copy call, or a split of the call and qf).
What is pinned:

* P1's arms are read from `perf_1223/glide094m_shadow/speed.txt` as recorded, and every run from its
  results row in time order; a target set moves only the arm it names (RtCW's mode 3 from its last
  three runs is -5.46 %, all five -6.56 %);
* with the new terms at zero and no wraps, policy p2 IS P0's model_shadow, frame for frame (synthetic
  traces, Glide's sites and P3's);
* mode 2 never trickles and its cap copies the whole backlog (keep 0), where P2 copies down to
  cap - lead; mode 3 drains and fences at every packet end; m3nf (mode 3 without its per-packet
  fence, not built) drains at every packet end and fences only where mode 2 does;
* a fence costs f0, or waits until the bus has drained to qf bytes; cb is charged once a byte;
* a counted wrap is placed at a room check and copies the lap's tail; with wraps off nothing is;
* the sensitivity run's switches change only what they name: a slice fence after every trickle copy
  (sec. 3.3 says P2 takes none), and copies that end on a packet boundary (sec. 5.3);
* calibrate() fits cb on mode 2 as the titles' mean and the mode-3 term on mode 3; the joint split's
  range ends at the smaller title's call alone; a calibration whose solve did not converge (NO ROOT,
  the iteration limit) is NOT within the tolerance, however close its cells;
* the committed decision (results/shadowsim2.json) is what decide() makes of the committed rates, and
  every committed joint calibration converged with its titles' qf agreeing, or says it did not;
* with the archived FIFOSTAT traces (skipped LOUDLY when absent): they match their MD5SUMS; this code
  re-fits the committed central calibration, which reproduces P1's four traced cells within 1 point;
  the committed decision follows from it; P0's own +13.8 % is reproduced with the new terms off.

SHADOWSIM2_PATH, SHADOWSIM_PATH and GENTRACE_PATH override the modules' paths (shadowsim2/mutate2.py
runs these tests against planted faults, with SHADOWSIM2_EVIDENCE pointing its copy at the evidence
folder); FIFOSTAT_TRACES the traces' folder. Nothing here talks to a network or a fleet box.
"""
import importlib.util
import json
import math
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
EV = REPO / "voodoo-cleanroom/vcr-kmd/evidence"
S2 = Path(os.environ.get("SHADOWSIM2_PATH", EV / "perf_1224/shadowsim2/shadowsim2.py"))
GEN = Path(os.environ.get("GENTRACE_PATH", EV / "perf_1222/shadowsim/gentrace.py"))
RESULTS = EV / "perf_1224/shadowsim2/results/shadowsim2.json"
TRACES = Path(os.environ.get("FIFOSTAT_TRACES",
                             Path.home() / ".retro-fleet/v5-evidence/2026-12-23/fifostat-traces"))
L = 940.0
INF = math.inf


def _load(path, name):
    if not path.exists():
        pytest.skip(f"{path} is missing - NOT tested")
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    was, sys.dont_write_bytecode = sys.dont_write_bytecode, True   # no __pycache__ in evidence folders
    try:
        spec.loader.exec_module(m)
    finally:
        sys.dont_write_bytecode = was
    return m


s2 = _load(S2, "shadowsim2_under_test")
ss = s2.load_p0()
gt = _load(GEN, "gentrace_for_shadowsim2")


def trace_of(sc):
    return ss.Trace(sc.finish(), "synthetic")


def setup(tr, copy_mbps=3746.4):
    rows = [r for r in tr.rows if ss.usable(tr, r) is None]
    P = ss.Params(tr.h["tsc_hz"], 230.0, L, 0, copy_mbps, 0, 0)
    a, c, n, d = ss.fit_intrinsic(tr, rows, P)
    return rows, P, (a, c, d)


def frame_of(frames, f):
    return {x["frame"]: x for x in frames}[f]


def calib(sc):
    """frame 0: sessions that cannot stall, for the intrinsic fit; ends with a swap"""
    sc.clean(40)
    sc.gap(us=50)
    sc.swap(read_cycles=60000)


def big_then_small():
    """frame 1: a 6000-byte packet, a 64-byte one, the swap's 16: the bus idle before each"""
    sc = gt.Scene(first=0, count=2)
    calib(sc)
    sc.gap(us=20)
    sc.session(6000)
    sc.gap(us=1)
    sc.session(64)
    sc.gap(us=20)
    sc.swap(read_cycles=60000)
    return sc


def p1_params(cap):
    return ss.ShadowParams(cap=cap, policy_lead=cap, slice_bytes=0.0, line=64, miss_cpb=0.0, site_cycles=0.0,
                           session_cycles=0.0)


# ---- P1's measured arms -------------------------------------------------------------------------
def test_p1s_arms_are_read_as_recorded():
    sp = s2.read_speed(s2.P1_DIR / "speed.txt")
    assert set(sp) == {"cs", "q2", "q3_16", "q3_32", "rt16"}
    assert sp["rt16"]["m0"] == [102.7, 102.0, 100.2, 102.7, 101.7]
    assert sp["rt16"]["m2"] == [87.7, 87.3, 87.7, 88.1, 87.8]
    assert sp["rt16"]["m3"] == [92.3, 94.7, 96.1, 96.3, 96.5]
    assert sp["q3_16"]["m2"] == [135.7, 135.6, 135.3]
    r, se = s2.meas_rate(sp, "rt16", 2)
    assert r == pytest.approx(-13.88, abs=0.01) and se == pytest.approx(0.41, abs=0.01)
    assert s2.meas_rate(sp, "q3_16", 3)[0] == pytest.approx(-7.40, abs=0.01)
    logs = s2.read_sflogs(s2.P1_DIR / "sflogs")
    assert len(logs["rt16"][2]) == 5 and logs["rt16"][2][0]["d_cap"][0] > 0


# ---- the replay -------------------------------------------------------------------------------
@pytest.mark.parametrize("kind,sites", [("burst", None), ("rtcw", None), ("lock", None), ("rtcw", "sparse"),
                                        ("rtcw", "spread:2")])
def test_p2_with_the_new_terms_off_is_p0s_model_shadow(kind, sites):
    tr = ss.Trace(gt.demo(kind, 4)[1], "synthetic")
    rows, P, intr = setup(tr)
    S = ss.ShadowParams(cap=16384.0, policy_lead=896.0, slice_bytes=896.0, line=64, miss_cpb=0.02,
                        site_cycles=35.0, session_cycles=0.0)
    st = None
    if sites:
        st, _ = ss.placement_sites(tr, rows, P, sites, 0.3)
        assert st
    K = s2.Costs(miss_cpb=0.02, room_cycles=35.0, cb=0.0, f0=0.0, qf=INF, copy_cycles=0.0)
    got = s2.model2(ss, tr, rows, P, intr, S, K, "p2", st)
    want = ss.model_shadow(tr, rows, P, intr, S, st)
    assert len(got) == len(want) > 0
    for g, w in zip(got, want):
        for k in ("frame_b", "removed", "stall_b", "copy_b", "book_b", "trickled", "icd", "drained", "forced",
                  "pending_end", "read_wait", "mr_extra"):
            assert g[k] == pytest.approx(w[k], rel=1e-12, abs=1e-9), (k, g["frame"])


def test_mode_2_never_trickles_and_its_cap_copies_the_whole_backlog():
    tr = trace_of(big_then_small())
    rows, P, intr = setup(tr)
    K = s2.Costs(miss_cpb=0.0, room_cycles=0.0)
    m2 = frame_of(s2.model2(ss, tr, rows, P, intr, p1_params(4096.0), K, "m2"), 1)
    assert m2["trickled"] == 0
    assert m2["forced_n"] == 1 and m2["forced"] == pytest.approx(6000.0)      # keep 0: all of it
    # P2 with the same cap trickles one lead and copies down to cap - lead (P0's answer)
    S = ss.ShadowParams(cap=4096.0, policy_lead=L, slice_bytes=L, line=0, miss_cpb=0.0, site_cycles=0.0,
                        session_cycles=0.0)
    p2 = frame_of(s2.model2(ss, tr, rows, P, intr, S, K, "p2"), 1)
    assert p2["trickled"] == pytest.approx(L) and p2["forced"] == pytest.approx(6000 - L - (4096 - L))
    # the POLICY keeps mode 2 from trickling, not only P1's slice of 0: with P2's slice it still does not
    m2s = frame_of(s2.model2(ss, tr, rows, P, intr, S, K, "m2"), 1)
    assert m2s["trickled"] == 0 and m2s["forced"] == pytest.approx(6000.0)


def test_the_slice_fence_switch_fences_after_every_trickle_copy_and_nothing_else():
    """the sensitivity run's 'against sec. 3.3' switch: one more fence per trickle copy, priced; modes
    2 and 3 never trickle, so they do not change"""
    tr = trace_of(big_then_small())
    rows, P, intr = setup(tr)
    S = ss.ShadowParams(cap=16384.0, policy_lead=L, slice_bytes=L, line=0, miss_cpb=0.0, site_cycles=0.0,
                        session_cycles=0.0)
    K = s2.Costs(miss_cpb=0.0, room_cycles=0.0, f0=500.0)
    a = frame_of(s2.model2(ss, tr, rows, P, intr, S, K, "p2"), 1)
    b = frame_of(s2.model2(ss, tr, rows, P, intr, S, K, "p2", slice_fence=True), 1)
    assert a["trickled"] == pytest.approx(L)                       # one trickle copy in this scene
    assert b["fences"] == a["fences"] + 1
    assert b["frame_b"] >= a["frame_b"] + 500.0 - 1e-6
    for mode in ("m2", "m3"):
        x = s2.model2(ss, tr, rows, P, intr, p1_params(16384.0), K, mode)
        y = s2.model2(ss, tr, rows, P, intr, p1_params(16384.0), K, mode, slice_fence=True)
        assert x == y


def test_mode_3_drains_and_fences_at_every_packet_end():
    tr = trace_of(big_then_small())
    rows, P, intr = setup(tr)
    f = frame_of(s2.model2(ss, tr, rows, P, intr, p1_params(16384.0), s2.Costs(miss_cpb=0.0, room_cycles=0.0),
                           "m3"), 1)
    assert f["sessions"] == 3 and f["packet_n"] == 3
    assert f["packet"] == pytest.approx(6000 + 64 + 16)
    assert f["fences"] >= 3 and f["forced_n"] == 0 and f["pending_end"] == 0
    m2 = frame_of(s2.model2(ss, tr, rows, P, intr, p1_params(16384.0), s2.Costs(miss_cpb=0.0, room_cycles=0.0),
                            "m2"), 1)
    assert m2["packet_n"] == 0


def _burst_scene(frames=3, packets=40, size=480):
    """after the calibration frame: back-to-back packets of one size (the bus the limit), then a swap"""
    sc = gt.Scene(first=0, count=frames)
    calib(sc)
    for _ in range(frames - 1):
        sc.gap(us=20)
        sc.burst(packets, size, gap_cycles=40)
        sc.gap(us=20)
        sc.swap(read_cycles=60000)
    return sc


def test_mode_3_without_its_fence_drains_every_packet_and_fences_only_where_mode_2_does():
    """m3nf, the discriminator the design does not have yet: mode 3's copies without its fences"""
    tr = trace_of(_burst_scene())
    rows, P, intr = setup(tr)
    S = p1_params(16384.0)
    K = s2.Costs(miss_cpb=0.0, room_cycles=0.0, qf=0.0)               # a fence waits for the bus to empty
    m2, m3, nf = (frame_of(s2.model2(ss, tr, rows, P, intr, S, K, pol), 1) for pol in ("m2", "m3", "m3nf"))
    assert nf["packet_n"] == m3["packet_n"] == nf["sessions"] == 41
    assert nf["copies"] == m3["copies"] == 41
    assert m3["fences"] == 41 and nf["fences"] == m2["fences"] < m3["fences"]
    assert nf["fence"] < m3["fence"] and nf["frame_b"] < m3["frame_b"]


def test_a_packet_bounded_copy_ends_on_a_packet_end():
    """the sensitivity run's sec. 5.3 switch: the trickle rounds DOWN to a packet end, the cap UP"""
    tr = trace_of(_burst_scene())
    rows, P, intr = setup(tr)
    K = s2.Costs(miss_cpb=0.0, room_cycles=35.0)
    S = ss.ShadowParams(cap=2048.0, policy_lead=896.0, slice_bytes=896.0, line=64, miss_cpb=0.0, site_cycles=35.0,
                        session_cycles=0.0)
    free = frame_of(s2.model2(ss, tr, rows, P, intr, S, K, "p2"), 1)
    bound = frame_of(s2.model2(ss, tr, rows, P, intr, S, K, "p2", pkt_bound=True), 1)
    assert free["trickled"] % 480 and free["forced"] % 480                  # the scene ends copies mid-packet
    assert bound["trickled"] > 0 and bound["trickled"] % 480 == 0
    assert bound["forced_n"] > 0 and bound["forced"] % 480 == 0
    # the cap's copy is rounded UP: never less than the cap asks for, so the cap copies less often
    assert bound["forced_n"] < free["forced_n"]
    assert bound["trickled"] + bound["forced"] + bound["drained"] == free["trickled"] + free["forced"] + free["drained"]
    # modes 2 and 3 copy whole packets anyway
    for pol in ("m2", "m3"):
        a = s2.model2(ss, tr, rows, P, intr, p1_params(16384.0), K, pol)
        b = s2.model2(ss, tr, rows, P, intr, p1_params(16384.0), K, pol, pkt_bound=True)
        assert a == b, pol


def test_a_fence_costs_f0_or_waits_for_the_bus_to_drain_to_qf():
    sc = big_then_small()
    tr = trace_of(sc)
    rows, P, intr = setup(tr)
    S = p1_params(16384.0)
    f = frame_of(s2.model2(ss, tr, rows, P, intr, S, s2.Costs(miss_cpb=0.0, room_cycles=0.0, f0=500.0), "m3"), 1)
    assert f["fence"] == pytest.approx(500.0 * (f["fences"] - 2 * f["wrap_n"]))
    # qf 0: each fence waits until the bus is empty - one full lead after the stalled 6000-byte copy,
    # then what is left of the 64- and 16-byte packets when their copies end (the bus idle before each)
    f = frame_of(s2.model2(ss, tr, rows, P, intr, S, s2.Costs(miss_cpb=0.0, room_cycles=0.0, qf=0.0), "m3"), 1)
    left = [ss._push(0.0, n, P)[2] for n in (6000, 64, 16)]
    assert left[0] == pytest.approx(L)
    assert f["fence"] == pytest.approx(sum(left) / P.R, rel=1e-6)
    assert f["fence"] == pytest.approx((L + 64 + 16) / sc.R, rel=0.01)
    # qf at the lead: never a wait
    f = frame_of(s2.model2(ss, tr, rows, P, intr, S, s2.Costs(miss_cpb=0.0, room_cycles=0.0, qf=L), "m3"), 1)
    assert f["fence"] == 0


def test_cb_is_charged_once_a_byte():
    tr = trace_of(big_then_small())
    rows, P, intr = setup(tr)
    S = p1_params(16384.0)
    for pol in ("m2", "m3", "p2"):
        S_ = S if pol != "p2" else s2.shadow_params(ss, s2.Costs(miss_cpb=0.0), 0.0, "p2")
        a = frame_of(s2.model2(ss, tr, rows, P, intr, S_, s2.Costs(miss_cpb=0.0), pol), 1)
        b = frame_of(s2.model2(ss, tr, rows, P, intr, S_, s2.Costs(miss_cpb=0.0, cb=1.5), pol), 1)
        assert b["cbcost"] == pytest.approx(1.5 * (6000 + 64 + 16)), pol
        assert b["frame_b"] > a["frame_b"], pol


def _wrapping_scene():
    sc = gt.Scene(first=0, count=4, fifo=1 << 16)
    calib(sc)
    for _ in range(3):
        sc.gap(us=20)
        sc.burst(200, 480, gap_cycles=40)
        sc.gap(us=20)
        sc.swap(read_cycles=60000)
    return sc


def test_a_counted_wrap_is_placed_and_copies_the_laps_tail():
    tr = trace_of(_wrapping_scene())
    rows, P, intr = setup(tr)
    counted = sum(r["wraps"] for r in rows)
    assert counted >= 3
    wraps, info = s2.wrap_sessions(ss, tr, rows)
    assert sum(i["wraps"] for i in info) == counted
    assert sum(i["placed"] for i in info) == counted and all(i.get("mismatched_frames", 0) == 0 for i in info)
    S = p1_params(16384.0)
    K = s2.Costs(miss_cpb=0.0, room_cycles=0.0)
    got = s2.model2(ss, tr, rows, P, intr, S, K, "m2", wraps=wraps)
    for f, r in zip(got, rows):
        assert f["wrap_n"] == r["wraps"], f["frame"]
    assert sum(f["wrapped"] for f in got) > 0
    off = s2.model2(ss, tr, rows, P, intr, S, K, "m2", wraps=None)
    assert sum(f["wrapped"] + f["wrap_n"] for f in off) == 0


def test_the_fit_solves_a_monotone_target_and_says_when_it_cannot():
    x, y, how = s2.solve(lambda v: -2.0 * v, -5.0, 0.0, 8.0)
    assert how == "solved" and x == pytest.approx(2.5, abs=0.002)
    x, y, how = s2.solve(lambda v: -2.0 * v, -50.0, 0.0, 8.0)
    assert how.startswith("NO ROOT") and x == 8.0


def test_the_runs_are_read_in_time_order_and_a_target_set_moves_only_what_it_names():
    runs = s2.read_runs(s2.P1_DIR)
    assert runs["rt16"][3] == [92.3, 94.7, 96.1, 96.3, 96.5]          # they rise: the stamps' order
    assert runs["rt16"][0] == [102.7, 102.0, 100.2, 102.7, 101.7]
    sp = s2.read_speed(s2.P1_DIR / "speed.txt")
    for cell in s2.P1_CELL_TRACE:
        for mo in (0, 2, 3):
            assert sorted(runs[cell][mo]) == sorted(sp[cell][f"m{mo}"]), (cell, mo)
    meas = {s2.P1_CELL_TRACE[c]: {mo: s2.meas_rate(sp, c, mo) for mo in (2, 3)} for c in s2.P1_CELL_TRACE}
    rt_runs = {s2.P1_CELL_TRACE[c]: runs[c] for c in s2.P1_CELL_TRACE}
    last = s2.targets_for("cell:rt:3:last3", meas, rt_runs)
    assert last["rt"][3][0] == pytest.approx(-5.46, abs=0.01) and meas["rt"][3][0] == pytest.approx(-6.56, abs=0.01)
    up = s2.targets_for("cell:rt:3:+", meas)
    assert up["rt"][3][0] == pytest.approx(meas["rt"][3][0] + meas["rt"][3][1])
    for t in (last, up):
        assert t["rt"][2] == meas["rt"][2] and t["q3"] == meas["q3"]
    allup = s2.targets_for("+se", meas)
    assert all(allup[k][mo][0] == pytest.approx(meas[k][mo][0] + meas[k][mo][1]) for k in meas for mo in (2, 3))
    with pytest.raises(ValueError):
        s2.targets_for("cell:rt:3:sideways", meas)


def _two_titles():
    """two synthetic titles: back-to-back packets (the bus the limit) and packets with room between"""
    def scene(kind):
        sc = gt.Scene(first=0, count=6)
        calib(sc)
        for _ in range(5):
            if kind == "bus":
                sc.gap(us=20)
                sc.burst(60, 480, gap_cycles=40)
            else:
                for _k in range(60):
                    sc.session(256)
                    sc.gap(us=1.6)
            sc.gap(us=20)
            sc.swap(read_cycles=60000)
        return sc
    out = {k: s2.Title(ss, k, None, trace=trace_of(scene(kind))) for k, kind in (("rt", "bus"), ("q3", "gappy"))}
    for T in out.values():
        assert T.error is None
    return out


def test_calibrate_fits_cb_on_mode_2_as_the_titles_mean_and_qf_on_mode_3():
    titles = _two_titles()
    true = {"rt": s2.Costs(miss_cpb=0.02, room_cycles=35.0, copy_cycles=35.0, cb=0.7, qf=200.0),
            "q3": s2.Costs(miss_cpb=0.02, room_cycles=35.0, copy_cycles=35.0, cb=0.4, qf=200.0)}
    meas = {k: {mo: (s2.run(ss, T, true[k], f"m{mo}")["rate_pct"], 0.1) for mo in (2, 3)} for k, T in titles.items()}
    cal = s2.judge(s2.calibrate(ss, titles, meas, s2.Costs(miss_cpb=0.02, room_cycles=35.0, copy_cycles=35.0), "qf"))
    pt = cal["per_title"]
    assert all(x["how"] == "solved" for d in pt.values() for x in d.values()) and cal["problems"] == []
    assert pt["cb"]["rt"]["value"] == pytest.approx(0.7, abs=0.02) and pt["cb"]["q3"]["value"] == pytest.approx(0.4, abs=0.02)
    K = cal["costs"]
    assert K.cb == pytest.approx((pt["cb"]["rt"]["value"] + pt["cb"]["q3"]["value"]) / 2, abs=1e-12)
    assert K.qf == pytest.approx((pt["qf"]["rt"]["value"] + pt["qf"]["q3"]["value"]) / 2, abs=1e-12)
    assert K.qf == pytest.approx(200.0, abs=15.0) and K.f0 == 0 and K.copy_cycles == 35.0
    for key, T in titles.items():                      # each title's cb reproduces its own mode 2
        r = s2.run(ss, T, K.copy(cb=pt["cb"][key]["value"]), "m2")["rate_pct"]
        assert r == pytest.approx(meas[key][2][0], abs=0.05), key
    assert cal["within_tol"] is True


def test_the_joint_splits_range_ends_at_the_smaller_call_alone():
    assert s2.joint_call_bound({"rt": (622.2, -6.5, "solved"), "q3": (614.8, -7.4, "solved")}) == (0.0, 614.8)
    assert s2.joint_call_bound({"rt": (874.0, 0, "solved"), "q3": (579.0, 0, "solved")}) == (0.0, 579.0)


def test_a_joint_split_without_a_root_is_not_within_the_tolerance():
    """finding: a NO ROOT joint was kept as within tolerance because its cells were. Here the two
    titles' qf never agree inside the range, the solve says NO ROOT, and every cell is still within
    one point: the calibration must say it is OUTSIDE, and why"""
    titles = _two_titles()
    true = s2.Costs(miss_cpb=0.02, room_cycles=35.0, cb=0.6, qf=300.0, copy_cycles=200.0)
    meas = {k: {mo: (s2.run(ss, T, true, f"m{mo}")["rate_pct"], 0.1) for mo in (2, 3)} for k, T in titles.items()}
    cal = s2.judge(s2.calibrate(ss, titles, meas, s2.Costs(miss_cpb=0.02, room_cycles=35.0, copy_cycles=35.0),
                                "joint"))
    assert cal["worst_err_pp"] <= s2.TOL_PP                       # the cells alone would pass it
    assert cal["problems"] and all("NO ROOT" in p for p in cal["problems"])
    assert cal["within_tol"] is False and "NO ROOT" in cal["outside_why"]
    assert cal["joint_call_range"][0] == 0.0
    assert cal["joint_call_range"][1] == pytest.approx(min(v["value"] for v in cal["call_alone"].values()))


def test_judge_fails_a_calibration_whose_solve_did_not_converge():
    cells = {"rt m2": {"err_pp": 0.3}, "rt m3": {"err_pp": -0.6}}
    ok = s2.judge({"cells": dict(cells), "problems": []})
    assert ok["within_tol"] is True and ok["worst_err_pp"] == pytest.approx(0.6) and ok["outside_why"] == ""
    it = s2.judge({"cells": dict(cells), "problems": ["qf rt: iterations"]})
    assert it["within_tol"] is False and "iterations" in it["outside_why"]
    far = s2.judge({"cells": {"rt m2": {"err_pp": 1.2}}, "problems": []})
    assert far["within_tol"] is False and "1.20 pp" in far["outside_why"]


# ---- the committed results: the decision and the joint calibrations ------------------------------
@pytest.fixture(scope="module")
def committed():
    if not RESULTS.exists():
        pytest.skip(f"{RESULTS} is missing - the committed decision is NOT tested")
    return json.loads(RESULTS.read_text())


def test_the_committed_decision_is_what_decide_makes_of_the_committed_rates(committed):
    js = committed
    for vid, c in js["calibrations"].items():          # within the tolerance: the cells AND every solve
        j = s2.judge({"cells": c["cells"], "problems": c["problems"]})
        assert j["within_tol"] == c["within_tol"], vid
    rt = js["predictions"]["rt"]
    vs = list(js["calibrations"])
    rates = s2.rt_rates(rt, vs)
    info = {v: {"within_tol": js["calibrations"][v]["within_tol"],
                "copy_cycles": js["calibrations"][v]["costs"]["copy_cycles"],
                "removed": js["calibrations"][v]["costs"]["removed"]} for v in vs}
    got = s2.decide(rates, info)
    got["packet_bounded"] = s2.decide(rates, info, arm="sparse_pkt")
    got = json.loads(json.dumps(got))
    want = {k: v for k, v in js["decision"].items() if k != "central_p0conv_pct"}
    assert got == want
    for d, arm in ((got, "sparse"), (got["packet_bounded"], "sparse_pkt")):
        assert d["robust"] == (not d["against_central_within_tol"])
        wt = set(d["within_tol"])
        assert wt == {v for v in vs if js["calibrations"][v]["within_tol"]}
        assert set(d["below_go_within_tol"]) == {v for v in d["below_go"] if v in wt}
        assert set(d["below_go"]) == {v for v in vs if rates[v][arm] < s2.GO_PCT}
        assert d["range_within_tol_pct"] == [min(rates[v][arm] for v in wt), max(rates[v][arm] for v in wt)]
        assert d["range_pct"] == [min(rates[v][arm] for v in vs), max(rates[v][arm] for v in vs)]


def test_every_committed_joint_calibration_converged_or_says_it_did_not(committed):
    joints = {v: c for v, c in committed["calibrations"].items() if c["costs"]["fitted"] == ["cb", "copy_cycles", "qf"]}
    assert {"A-joint", "B-joint"} <= set(joints)
    for vid, c in joints.items():
        lo, hi = c["joint_call_range"]
        assert lo == 0.0 and hi == pytest.approx(min(x["value"] for x in c["call_alone"].values())), vid
        q = c["per_title"]["qf"]
        if c["problems"]:
            assert c["within_tol"] is False, vid
            continue
        assert all(x["how"] == "solved" for d in c["per_title"].values() for x in d.values()), vid
        assert abs(q["rt"]["value"] - q["q3"]["value"]) < 0.5, vid
        assert lo <= c["costs"]["copy_cycles"] <= hi, vid
    for vid in ("A-joint", "B-joint"):                  # the two the decision rests on solved
        assert joints[vid]["problems"] == [], vid


# ---- the archived traces: the calibration and the decision ----------------------------------------
@pytest.fixture(scope="module")
def real():
    need = [TRACES / s2.TRACES[k] for k in ("rt", "q3")]
    missing = [str(p) for p in need if not p.exists()]
    if missing:
        pytest.skip(f"FIFOSTAT traces absent ({', '.join(missing)}) - the calibration and the decision are NOT "
                    f"tested")
    ver = s2.verify_traces(TRACES)
    assert ver, f"{TRACES} has no MD5SUMS"
    for p in need:
        assert ver.get(p.name) == "OK", (p.name, ver.get(p.name))
    js = json.loads(RESULTS.read_text())
    titles = {k: s2.Title(ss, k, TRACES / s2.TRACES[k]) for k in ("rt", "q3")}
    return titles, js


def _costs(d):
    return s2.Costs(**{k: (INF if d[k] is None else d[k]) for k in s2.Costs.KEYS})


def test_the_central_calibration_reproduces_p1_within_one_point(real):
    titles, js = real
    cal = js["calibrations"]["A"]
    assert cal["within_tol"] is True
    K = _costs(cal["costs"])
    assert K.cb > 0 and math.isfinite(K.qf) and K.f0 == 0          # what P1 constrained, and only that
    sp = s2.read_speed(s2.P1_DIR / "speed.txt")
    for cell, key in s2.P1_CELL_TRACE.items():
        for mode in (2, 3):
            got = s2.run(ss, titles[key], K, f"m{mode}")["rate_pct"]
            meas = s2.meas_rate(sp, cell, mode)[0]
            assert abs(got - meas) <= s2.TOL_PP, (cell, mode, got, meas)
            assert got == pytest.approx(cal["cells"][f"{key} m{mode}"]["pred_pct"], abs=0.01), (cell, mode)


def test_the_code_reproduces_the_committed_central_fit(real):
    """calibrate() itself, from ringcost's costs, on P1's arms: not only the committed costs replayed"""
    titles, js = real
    ring = js["ringcost"]
    K0 = s2.Costs(miss_cpb=ring["miss_cpb"]["aliased"], copy_mbps=ring["copy_mbps"], room_cycles=ring["site_cycles"],
                  copy_cycles=ring["site_cycles"])
    sp = s2.read_speed(s2.P1_DIR / "speed.txt")
    meas = {s2.P1_CELL_TRACE[c]: {mo: s2.meas_rate(sp, c, mo) for mo in (2, 3)} for c in s2.P1_CELL_TRACE}
    cal = s2.judge(s2.calibrate(ss, titles, meas, K0, "qf"))
    K, want = cal["costs"], js["calibrations"]["A"]
    assert K.cb == pytest.approx(want["costs"]["cb"], rel=1e-9) and K.qf == pytest.approx(want["costs"]["qf"], rel=1e-9)
    assert K.cb == pytest.approx(0.583, abs=1e-2) and K.qf == pytest.approx(125.1, abs=1e-1)
    assert all(x["how"] == "solved" for d in cal["per_title"].values() for x in d.values())
    assert cal["problems"] == [] and cal["within_tol"] is True
    for name, e in cal["cells"].items():
        assert abs(e["err_pp"]) <= s2.TOL_PP, name
        assert e["pred_pct"] == pytest.approx(want["cells"][name]["pred_pct"], abs=1e-6), name


def test_p0s_terms_alone_already_predict_most_of_mode_2(real):
    """the '6-11 times' was a comparison with P0's P2 row; P0's own machinery run under P1's
    mode 2 (keep 0) already predicts most of the measured cost"""
    titles, js = real
    K = s2.Costs(miss_cpb=js["ringcost"]["miss_cpb"]["aliased"], room_cycles=js["ringcost"]["site_cycles"])
    r = s2.run(ss, titles["rt"], K, "m2", wraps=False)["rate_pct"]
    assert -13.0 < r < -11.0
    assert r == pytest.approx(js["uncalibrated"]["rt m2 (no wraps)"]["pred_pct"], abs=0.01)


def test_the_committed_decision_follows_from_the_central_calibration(real):
    titles, js = real
    T = titles["rt"]
    K = _costs(js["calibrations"]["A"]["costs"])
    frac, _ = s2.icd_frac(ss, T)
    plc = s2.placements(ss, T, frac)
    r = s2.run(ss, T, K, "p2", plc["sparse"][0])["rate_pct"]
    dec = js["decision"]
    assert r == pytest.approx(dec["central_pct"], abs=0.01)
    assert (dec["decision"] == "GO") == (r >= s2.GO_PCT)        # sec. 7.4 without marks: sparse decides
    rp = s2.run(ss, T, K, "p2", plc["sparse"][0], pkt_bound=True)["rate_pct"]   # sec. 5.3's packet-bounded P2
    assert rp == pytest.approx(dec["packet_bounded"]["central_pct"], abs=0.01)
    assert (dec["packet_bounded"]["decision"] == "GO") == (rp >= s2.GO_PCT)
    # P0's own prediction, with the new terms off and its convention: +13.8 % (perf_1222/shadowsim)
    K0 = s2.Costs(miss_cpb=js["ringcost"]["miss_cpb"]["aliased"], room_cycles=js["ringcost"]["site_cycles"])
    assert s2.run(ss, T, K0, "p2", plc["sparse"][0], wraps=False)["rate_p0conv_pct"] == pytest.approx(13.8, abs=0.05)
