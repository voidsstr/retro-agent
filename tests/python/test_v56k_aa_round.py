"""v56k_aa_round.py - one unattended AA round per clean boot on the V5 6000,
and the v56k_shots.py changes it relies on.

The user authorised unattended AA on 2026-12-15 because the round restarts the
box the right way first. These pin that "right way": the configs that may run,
the arming and the refusals, the order (fill before read-back), and that the
screenshots are lossless, from OUR ICD, and never force-kill a Glide game.
"""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
BENCH = REPO / "scripts" / "benchmarks"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, BENCH / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def rnd():
    return _load("v56k_aa_round")


@pytest.fixture(scope="module")
def shots():
    return _load("v56k_shots")


def test_the_configs_that_froze_or_were_never_measured_are_refused(rnd):
    """cfg 1 froze the box as a malformed 4-chip request (2026-09-26); 3 and 4
    were never measured in a clean boot. An unattended round must not be the
    first to try them."""
    for cfg in (1, 3, 4):
        assert rnd.refuse_cfg(cfg), cfg
        assert rnd.refuse_cfg(cfg, allow_suspect=True) is None
    for cfg in (5, 6, 7, 8):
        assert rnd.refuse_cfg(cfg) is None, cfg
    assert rnd.refuse_cfg(2), "a 2-chip setting is not part of a 4-chip AA round"


def test_only_the_aa_configs_arm_sliaa(rnd):
    """cfg 5 is the no-AA reference: arming SliAA for it would leave AA armed
    for nothing."""
    assert rnd.AA_CFGS == {6, 7, 8}
    assert 5 not in rnd.AA_CFGS


def test_8x_passes_the_bench_hazard_gate_and_nothing_else_does(rnd):
    """v56k_bench excludes cfg 8 without --allow-hazards; the round asks for it
    only where it is needed."""
    cell = rnd.DEFAULT_CELLS[1]
    a8 = rnd.bench_argv(cell, 8, "192.168.1.124", "/x")
    a7 = rnd.bench_argv(cell, 7, "192.168.1.124", "/x")
    assert "--allow-hazards" in a8 and "--allow-hazards" not in a7
    assert a7[a7.index("--configs") + 1] == "7"
    assert "FX_GLIDE_SWAPINTERVAL=0" in a7, "timing runs are vsync off, per run only"
    assert "--no-resume" in a7


def test_quake3_cells_are_uncompressed_like_the_published_rows(rnd):
    """Quake III's own default is r_ext_compressed_textures 0, and so were the
    reviews' runs. The box's configs carry 1 (the user's speed choice), so a
    comparison row must pin 0 itself."""
    for cell in rnd.DEFAULT_CELLS:
        if cell[1].startswith("quake3"):
            assert "r_ext_compressed_textures=0" in cell[4], cell[0]
        else:
            assert "--cvar" not in cell[4], f"{cell[0]}: v56k_bench refuses cvars outside id Tech 3"


def test_every_title_gets_a_warm_up_before_its_cells(rnd):
    """A cold first run reads low (RtCW, CS 1.6 measured): the warm-up is
    discarded, so it must come before the title's first real cell."""
    seen = set()
    for name, title, *_ in rnd.DEFAULT_CELLS:
        base = title.split(":")[0]
        if base not in seen:
            assert name.endswith("_warm"), f"{title}'s first cell is {name}"
            seen.add(base)


def test_the_most_memory_hungry_cells_run_last(rnd):
    """1600x1200 under AA needs the most memory per chip; if anything is going
    to fail, it should fail after the rest of the round has its numbers."""
    names = [c[0] for c in rnd.DEFAULT_CELLS]
    big = [i for i, c in enumerate(rnd.DEFAULT_CELLS) if c[2] == "1600x1200"]
    assert big and min(big) > max(i for i, c in enumerate(rnd.DEFAULT_CELLS) if c[2] != "1600x1200")


def test_parse_fps_takes_the_last_result_line(rnd):
    out = "[10:00:00]     -> 33.8 fps   [Mesa]\n[10:01:00]     -> 34.2 fps   [Mesa]  free=1MB\n"
    assert rnd.parse_fps(out) == 34.2
    assert rnd.parse_fps("no result here") is None
    assert rnd.parse_fps(None) is None


def test_preflight_refuses_a_live_aa_record_a_running_game_and_persist_all(rnd):
    """SliAALive 1 at the start of a round is a freeze record (the last AA
    session never ended); running on top of it measures broken hardware."""
    assert rnd.preflight_problems({"SliAALive": 1}, [])
    assert rnd.preflight_problems({"SliPersistAll": "1"}, [])
    assert rnd.preflight_problems({}, ["explorer.exe", "quake3.exe"])
    assert rnd.preflight_problems({"SliAALive": 0, "SliAA": 0}, ["explorer.exe"]) == []


def test_the_round_disarms_in_a_finally_and_reads_everything_back(rnd):
    """A round that stops early (a refusal, a failed cell) must still leave AA
    disarmed and cfg 5 in both Glide keys - each read back, never the OK."""
    src = (BENCH / "v56k_aa_round.py").read_text()
    assert "finally:" in src and "await disarm(" in src
    assert 'set_dword(ip, DIAG, "SliAA", 0)' in src
    assert src.count('"SSTH3_SLI_AA_CONFIGURATION", 5') == 2
    assert "REGDELETE" not in src, "REGDELETE on Diag would erase every Diag switch"


def test_the_round_reboots_through_safe_reboot_and_proves_liveness_with_ping(rnd):
    src = (BENCH / "v56k_aa_round.py").read_text()
    assert "safe-reboot.py" in src
    assert '"PING"' in src
    assert "taskkill /f" not in src


def test_the_round_refuses_a_volatile_results_directory(rnd):
    src = (BENCH / "v56k_aa_round.py").read_text()
    assert "REFUSING a results directory under /tmp" in src


# --- v56k_shots.py, as the round uses it ------------------------------------ #

def test_shots_are_lossless_by_default(shots):
    """A JPEG's block artefacts sit on exactly the edges AA is judged by."""
    assert "screenshotJPEG" not in shots.Q3Shot().bench_cfg()
    assert "screenshotJPEG" not in shots.RTCWShot().shot_cfg()
    assert "screenshotJPEG" in shots.Q3Shot(jpeg=True).bench_cfg()


def test_the_retrogl_lane_photographs_our_icd(shots):
    """The fps rows load game-local retrogl.dll; a shot through another ICD
    says nothing about ours."""
    g = shots.GAMES_RETROGL["quake3"]()
    assert hasattr(g, "stage_icd") and hasattr(g, "verify_driver")
    assert 'r_glDriver "retrogl"' in g.fleetres_cfg(800, 600, 32)
    assert "screenshot" in g.bench_cfg() and "demo four" in g.bench_cfg()
    q2 = shots.GAMES_RETROGL["quake2"]()
    assert hasattr(q2, "stage_icd")
    assert q2.tid == "quake2" and g.tid == "quake3"


def test_shots_never_force_kill_a_glide_game_first(shots):
    """A Glide process killed with TerminateProcess never unmaps the board
    (bench.graceful_kill); WM_CLOSE goes first."""
    src = (BENCH / "v56k_shots.py").read_text()
    cap = src[src.index("async def capture"):src.index("class Q3Shot")]
    assert "taskkill /f" not in cap
    assert "graceful_kill" in cap


def test_shots_skip_an_aa_level_the_kernel_would_refuse(shots):
    """With Diag\\SliAA 0 vcr-kmd refuses the AA request; a 'shot at 4x' taken
    then is not a 4x shot."""
    src = (BENCH / "v56k_shots.py").read_text()
    assert "aa-not-armed" in src
    assert shots.AA_CONFIGS == (1, 3, 4, 6, 7, 8)


def test_the_cleanroom_lanes_name_the_glide_from_its_bytes():
    """The rows said "over AmigaMerlin glide3x" whatever was installed; since
    2026-12-14 system32 holds OUR h5 Glide, so every clean-room row named the
    wrong stack while its md5 column was right. The label now comes from the
    DLL itself (our builds carry RETRO3DFX_ in their extension string)."""
    src = (BENCH / "v56k_bench.py").read_text()
    assert "async def glide_label(" in src and 'b"RETRO3DFX_" in data' in src
    for lane in ("class Quake2Cleanroom", "class Quake3Cleanroom", "class RTCWCleanroom"):
        body = src[src.index(lane):]
        body = body[:body.index("\nclass ", 10)]
        assert "over AmigaMerlin glide3x" not in body, lane
        assert "glide_label(box" in body, lane


def test_a_cell_file_must_warm_every_title_first(rnd, tmp_path):
    """A second, shorter AA pass takes its own cell list - and the warm-up rule
    holds for it too: a cold first run reads low."""
    import json as _j
    good = tmp_path / "good.json"
    good.write_text(_j.dumps([["q2_warm", "quake2:retrogl", "1024x768", 16, ["--env", "RETROGL_COLORBITS=16"]],
                              ["q2_1024x16", "quake2:retrogl", "1024x768", 16, ["--env", "RETROGL_COLORBITS=16"]]]))
    cells = rnd.load_cells(good)
    assert cells[1][4] == ["--env", "RETROGL_COLORBITS=16"]
    argv = rnd.bench_argv(cells[1], 7, "h", "/x")
    assert argv[-4:-2] == ["--env", "RETROGL_COLORBITS=16"] or "RETROGL_COLORBITS=16" in argv
    bad = tmp_path / "bad.json"
    bad.write_text(_j.dumps([["q2_1024x16", "quake2:retrogl", "1024x768", 16, []]]))
    with pytest.raises(ValueError):
        rnd.load_cells(bad)


def test_every_rounds_knob_beats_the_benchs_pins_and_is_on_the_row(rnd):
    """The round's cells pass `--cvar r_ext_compressed_textures=0|1` (Quake III)
    and, in the pass-B cell files, `--env RETROGL_COLOR16=1` /
    `--env FX_GLIDE_SWAPPENDINGCOUNT=3`. The bench pins texture compression ("0")
    and r_textureMode per title, and every launch batch states the 3dfx Control
    Panel's environment rows (BENCH_ENV: RETROGL_TEXCOMPRESS and
    FX_GLIDE_SWAPPENDINGCOUNT unset). An explicit knob must still WIN - in the
    launch batch, on the command line and in fleetres.cfg - and be on the row:
    a knob that differs from its pin in the engine tag (the resume key), one
    equal to its pin as the pinned row, both checked against the log's
    `compressed textures:` line; and the round's own FX_GLIDE_SWAPINTERVAL=0 tag
    is the vsync mark v56k_dataset.py reads."""
    bench = sys.modules.get("v56k_bench") or _load("v56k_bench")
    files = sorted((REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1215" /
                    "aa_rounds").glob("cells_*.json"))
    assert files, "the pass-B cell files are gone"
    cells = list(rnd.DEFAULT_CELLS) + [c for f in files for c in rnd.load_cells(f)]
    seen = set()
    for cell in cells:
        name, tid, res, depth, _ = cell
        argv = rnd.bench_argv(cell, 7, "192.168.1.124", "/x")
        extra = dict(argv[i + 1].split("=", 1) for i, a in enumerate(argv) if a == "--env")
        cvars = bench.parse_cvar_args([argv[i + 1] for i, a in enumerate(argv) if a == "--cvar"])
        base, _, api = tid.partition(":")
        t = bench.TITLES[base](api) if api else bench.TITLES[base]()
        if cvars:
            assert getattr(t, "takes_cvars", False), f"{name}: run_one refuses --cvar for {tid}"
            t.cvars = cvars
        env = bench.bench_env(7, extra)
        w, h = (int(x) for x in res.split("x"))
        try:
            bat = t.launch_bat(w, h, depth, env)
        except TypeError:
            bat = t.launch_bat(env)
        lines = bat.split("\r\n")
        for k, v in extra.items():                       # the cell's own value, never the stated one
            assert f"set {k}={v}" in lines and f"set {k}=" not in [ln for ln in lines if ln != f"set {k}={v}"], (name, k)
        for k, v in bench.BENCH_ENV.items():             # the rest stated as the bench's default
            if k not in extra:
                assert f"set {k}={v}" in lines, (name, k)
        tag = bench.knob_tag(extra, {}, cvars, t)
        assert "FX_GLIDE_SWAPINTERVAL=0" in tag, f"{name}: the row would lose v56k_dataset's vsync mark"
        for k, v in extra.items():
            assert f"{k}={v}" in tag, (name, k)
        if "r_ext_compressed_textures" in cvars:
            want = cvars["r_ext_compressed_textures"]
            cmd = lines[-2]
            assert cmd.count("+set r_ext_compressed_textures ") == 1, (name, cmd)
            assert f"+set r_ext_compressed_textures {want} " in cmd, (name, cmd)
            assert f'seta r_ext_compressed_textures "{want}"' in t.fleetres_cfg(w, h, depth), name
            on = want != "0"
            assert ("[cvar r_ext_compressed_textures=1]" in tag) is on, (name, tag)
            assert "r_ext_compressed_textures=0" not in tag, f"{name}: a knob equal to its pin is the pinned row"
            assert t.verify_texcomp(f"compressed textures: {'enabled' if on else 'disabled'}") is None, name
            assert t.verify_texcomp(f"compressed textures: {'disabled' if on else 'enabled'}"), name
            seen.add(want)
        if extra.get("RETROGL_COLOR16") == "1":
            seen.add("color16")
        if extra.get("FX_GLIDE_SWAPPENDINGCOUNT") == "3":
            seen.add("spc3")
    assert seen == {"0", "1", "color16", "spc3"}, seen


def test_the_aa_read_opt_in_reaches_only_the_shots_and_only_when_asked():
    """Our Glide refuses an LFB READ lock in multi-chip AA unless the process
    has RETRO_GLIDE_AA_LFB_READ=1 (such a read froze .124 with READ_EN off).
    The opt-in must be explicit, per invocation, and never in the timed cells."""
    src = (BENCH / "v56k_aa_round.py").read_text()
    assert "--shots-env" in src
    assert "RETRO_GLIDE_AA_LFB_READ" not in src.split("DEFAULT_CELLS = [")[1].split("]\nDEFAULT_SHOTS")[0]
    shots_src = (BENCH / "v56k_shots.py").read_text()
    assert 'env.update(a.env)' in shots_src
    assert 'default=[], metavar="K=V"' in shots_src


def test_a_virtual_round_keeps_the_real_order_and_only_its_cells(tmp_path):
    """A virtual round reports one settings variant on its own (v56k_dataset
    medians every row of a cell). It must keep the REAL round's order - the
    warm-up/cold logic reads what really ran before each cell - carry the
    round's own records unchanged, and say what it is a subset of."""
    import json as _j
    vr = _load("v56k_virtual_round")
    src = tmp_path / "real"
    src.mkdir()
    cells = [{"name": n, "fps": 1.0} for n in ("q3_warm", "q3_640x32", "q3_800x32_tc", "q3_1024x32_tc")]
    (src / "round.json").write_text(_j.dumps({"cfg": 5, "cells": cells, "reboot": "BACK", "shots": {"files": []}}))
    for c in cells:
        (src / c["name"]).mkdir()
    out = tmp_path / "virt"
    chosen = vr.make_virtual(src, out, ["q3_1024x32_tc", "q3_warm", "q3_800x32_tc"], shots=False)
    assert chosen == ["q3_warm", "q3_800x32_tc", "q3_1024x32_tc"], "the real order, not the argument order"
    rj = _j.loads((out / "round.json").read_text())
    assert [c["name"] for c in rj["cells"]] == chosen and rj["cfg"] == 5 and rj["reboot"] == "BACK"
    assert rj["virtual_of"].endswith("real") and rj["shots"] is None
    assert (out / "q3_warm").is_symlink() and not (out / "q3_640x32").exists()
    with pytest.raises(SystemExit):
        vr.make_virtual(src, tmp_path / "bad", ["q3_nope"])


def test_the_q3_repro_tool_never_force_kills_a_glide_game_first():
    """v56k_repro_q3's only close of quake3.exe was `taskkill /f` - the close
    bench.graceful_kill exists to avoid (a Glide process killed with
    TerminateProcess never unmaps the board). WM_CLOSE goes first there too."""
    src = (BENCH / "v56k_repro_q3.py").read_text()
    body = src[src.index("async def main_async"):]
    assert "taskkill /f" not in body
    assert "await graceful_kill(box, t.proc)" in body


def test_the_shots_allours_stack_stages_our_glide_and_always_takes_it_away():
    """A Glide build's switch (the HSR culler, 2026-12-15) is checked frame for frame
    with the SAME pinned DLL beside the game in both arms: v56k_shots --stack allours.
    The copy must be removed at the end whatever happened, or it silently replaces
    the box's own Glide in normal play."""
    import asyncio
    sh = _load("v56k_shots")
    for g in ("quake3", "quake2"):
        t = sh.GAMES_ALLOURS[g]()
        assert isinstance(t, sh._AllOursShot)
    calls = []

    async def fake_stage(box, root, want):
        calls.append(("stage", root, want))
        sh.bench.STAGED_LOCAL_GLIDE.add(rf"{root}\glide3x.dll")

    async def fake_unstage(box):
        calls.append(("unstage",))
        sh.bench.STAGED_LOCAL_GLIDE.clear()
        return ["x"]

    async def parent_stage(self, box):
        return "0.1.91"
    orig = (sh.bench._stage_local_glide, sh.bench.unstage_local_glide, sh.Q3ShotRetrogl.stage_icd)
    try:
        sh.bench._stage_local_glide, sh.bench.unstage_local_glide = fake_stage, fake_unstage
        sh.Q3ShotRetrogl.stage_icd = parent_stage
        t = sh.GAMES_ALLOURS["quake3"]()
        assert asyncio.run(t.stage_icd(object())) == "0.1.91"
        assert calls[-1] == ("stage", t.root, True)

        async def boom(a):
            raise RuntimeError("capture died")
        orig_amain = sh.amain
        sh.amain = boom
        try:
            with pytest.raises(RuntimeError):
                asyncio.run(sh.amain_cleanup(type("A", (), {"host": "192.0.2.1"})()))
        finally:
            sh.amain = orig_amain
        assert calls[-1] == ("unstage",), "the staged Glide goes even when the capture failed"
    finally:
        sh.bench._stage_local_glide, sh.bench.unstage_local_glide, sh.Q3ShotRetrogl.stage_icd = orig
        sh.bench.STAGED_LOCAL_GLIDE.clear()


# --- our h5 Glide's AA resolve filters (--aaf; review 2026-12-16) ------------ #
# voodoo-cleanroom/docs/research/doom3-v5/impl-quincunx.md. The review found:
# FX_GLIDE_AA_* values set in the glide keys outlived the round (any value,
# "0" included, turns the Glide hooks on) and reached no row; an :allours cell
# never loads the AAF build; and nothing kept a scaler-writing filter - a video
# state never run on a V5 6000, a board that has frozen hard before - from
# running its first rounds unattended.

def test_aaf_takes_only_our_glides_filter_switches(rnd):
    assert rnd.parse_aaf(["FX_GLIDE_AA_FILTER=qx_sharp", "fx_glide_aa_lod_bias=auto"]) == {
        "FX_GLIDE_AA_FILTER": "qx_sharp", "FX_GLIDE_AA_LOD_BIAS": "auto"}
    for bad in (["FX_GLIDE_AA_FILTER="], ["FX_GLIDE_AA_FILTER"], ["SSTH3_SLI_AA_CONFIGURATION=7"],
                ["FX_GLIDE_TRACE=2"], ["FX_GLIDE_AA_FILTER= "]):
        with pytest.raises(ValueError):
            rnd.parse_aaf(bad)
    assert set(rnd.AAF_SWITCHES) <= set(rnd.AAF_NAMES)
    assert set(rnd.AAF_ATTENDED_ONLY) == {"FX_GLIDE_AA_FILTER_PULSE", "FX_GLIDE_AA_FILTER_THOLD"}


def test_a_scaler_writing_filter_runs_attended_until_proven(rnd):
    sharp = {"FX_GLIDE_AA_FILTER": "qx_sharp"}
    assert rnd.aaf_scaler_write(sharp, 7) and rnd.aaf_scaler_write({"FX_GLIDE_AA_FILTER": "QX_Smooth"}, 7)
    assert not rnd.aaf_scaler_write(sharp, 6), "cfg 6: the Glide refuses it, nothing is written"
    assert not rnd.aaf_scaler_write({"FX_GLIDE_AA8_ROOKS": "1"}, 8), "rooks is jitter only"
    why = rnd.aaf_refusal(sharp, 7)
    assert why and "--attended" in why and "frozen" in why
    assert rnd.aaf_refusal(sharp, 7, attended=True) is None
    assert rnd.aaf_refusal(sharp, 7, filter_proven=True) is None
    # the refusal round (F: cfg 6) and the jitter-only / LOD rounds write no scaler
    assert rnd.aaf_refusal(sharp, 6) is None
    assert rnd.aaf_refusal({"FX_GLIDE_AA8_ROOKS": "1"}, 8) is None
    assert rnd.aaf_refusal({"FX_GLIDE_AA_LOD_BIAS": "auto"}, 7) is None
    # nothing without one of the three switches; never with the log off
    assert rnd.aaf_refusal({"FX_GLIDE_AA_FILTER_MODE": "point"}, 7, attended=True)
    assert "glideaa.log" in rnd.aaf_refusal({"FX_GLIDE_AA_FILTER": "qx_sharp",
                                              "FX_GLIDE_AA_LOG": "0"}, 7, attended=True)


def test_pulse_and_thold_only_with_someone_at_the_box_never_in_a_sweep(rnd):
    """the pulse restarts a LIVE feeder's video processor mid-session - the
    vendor sequence pulses a slave only inside the SLI/AA enable"""
    for k, v in (("FX_GLIDE_AA_FILTER_PULSE", "1"), ("FX_GLIDE_AA_FILTER_THOLD", "master")):
        aaf = {"FX_GLIDE_AA_FILTER": "qx_sharp", k: v}
        why = rnd.aaf_refusal(aaf, 7, filter_proven=True)
        assert why and k in why and "--attended" in why and "sweep" in why, k
        assert rnd.aaf_refusal(aaf, 7, attended=True) is None
    assert rnd.aaf_refusal({"FX_GLIDE_AA_FILTER": "qx_sharp", "FX_GLIDE_AA_FILTER_PULSE": "0"}, 7,
                           filter_proven=True) is None, "an explicit off is not a pulse"


def test_the_first_filter_rounds_carry_the_flushed_glide_trace(rnd):
    sharp = {"FX_GLIDE_AA_FILTER": "qx_sharp"}
    env = rnd.aaf_cell_env(sharp, 7)
    assert env[0] == "FX_GLIDE_AA_FILTER=qx_sharp"
    assert "FX_GLIDE_TRACE=2" in env and f"FX_GLIDE_TRACE_FILE={rnd.AAF_TRACE}" in env
    assert "FX_GLIDE_TRACE=2" not in rnd.aaf_cell_env(sharp, 7, filter_proven=True)
    assert "FX_GLIDE_TRACE=2" not in rnd.aaf_cell_env(sharp, 7, no_trace=True)
    assert rnd.aaf_cell_env({"FX_GLIDE_AA8_ROOKS": "1"}, 8) == ["FX_GLIDE_AA8_ROOKS=1"]


def test_aaf_reaches_each_cell_through_its_environment_and_its_row(rnd):
    """the switches ride `--env` (Glide's hwcGetenv reads the process
    environment first), so they end with the game and every row's knob tag
    names them - nothing is written to the box's registry"""
    bench = sys.modules.get("v56k_bench") or _load("v56k_bench")
    env = rnd.aaf_cell_env({"FX_GLIDE_AA_FILTER": "qx_sharp", "FX_GLIDE_AA_LOD_BIAS": "auto"}, 7)
    cell = rnd.AAF_CELLS[2]
    argv = rnd.bench_argv(cell, 7, "192.168.1.124", "/x", env=env)
    extra = dict(argv[i + 1].split("=", 1) for i, a in enumerate(argv) if a == "--env")
    for kv in env:
        k, v = kv.split("=", 1)
        assert extra[k] == v
    t = bench.TITLES["quake3"]("retrogl")
    t.cvars = bench.parse_cvar_args([argv[i + 1] for i, a in enumerate(argv) if a == "--cvar"])
    tag = bench.knob_tag(extra, {}, t.cvars, t)
    assert "FX_GLIDE_AA_FILTER=qx_sharp" in tag and "FX_GLIDE_AA_LOD_BIAS=auto" in tag
    bat = t.launch_bat(1024, 768, 32, bench.bench_env(7, extra)).split("\r\n")
    assert "set FX_GLIDE_AA_FILTER=qx_sharp" in bat
    # an AAF round's default cells are Quake III on our ICD, warm-up first
    assert [c[1] for c in rnd.AAF_CELLS] == ["quake3:retrogl"] * len(rnd.AAF_CELLS)
    assert rnd.AAF_CELLS[0][0].endswith("_warm")
    src = (BENCH / "v56k_aa_round.py").read_text()
    assert "REGWRITE" not in src.split("async def remove_aaf")[1].split("\nasync def ")[0]


def test_preflight_refuses_an_aaf_value_left_in_a_glide_key(rnd):
    left = rnd.aaf_leftovers_from({
        ("HKLM", rnd.GLIDE_SVC_KEY): {"SSTH3_SLI_AA_CONFIGURATION": "5", "FX_GLIDE_AA_FILTER": "qx_sharp"},
        ("HKCU", rnd.GLIDE_SVC_KEY): {"fx_glide_aa_lod_bias": "auto"},
        ("HKCU", "Environment"): {"FX_GLIDE_AA_CLIP": "1"},          # not ours - Glide's own
        ("HKLM", "x"): None})
    assert sorted(n for _, _, n, _ in left) == ["FX_GLIDE_AA_FILTER", "fx_glide_aa_lod_bias"]
    probs = rnd.preflight_problems({}, [], left)
    assert len(probs) == 2
    assert "reg delete \"HKLM\\" + rnd.GLIDE_SVC_KEY + "\" /v FX_GLIDE_AA_FILTER /f" in probs[0]
    assert rnd.preflight_problems({}, [], []) == []
    # every key Glide (hwcGetenv: HKCU, then HKLM, at one path) or a reboot reads
    keys = set(rnd.AAF_KEYS)
    assert ("HKLM", rnd.GLIDE_SVC_KEY) in keys and ("HKCU", rnd.GLIDE_SVC_KEY) in keys
    assert ("HKCU", "Environment") in keys
    assert ("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment") in keys


def test_an_aaf_cell_that_cannot_reach_our_glide3x_is_refused(rnd, tmp_path):
    assert rnd.aaf_cell_problem(("ut_800x16", "ut99:glide", "800x600", 16, [])), "Glide 2"
    assert rnd.aaf_cell_problem(("q3", "quake3:retrogl", "800x600", 32, [])) is None
    plain = tmp_path / "glide3x_h5.dll"
    plain.write_bytes(b"MZ... no filter in here ...")
    why = rnd.aaf_cell_problem(("q3a", "quake3:allours", "800x600", 32, []), plain)
    assert why and "V56K_CLEANROOM_GLIDE" in why and ":retrogl" in why
    aaf = tmp_path / "glide3x_h5_aaf.dll"
    aaf.write_bytes(b"MZ\0RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_sharp\0")
    assert rnd.aaf_cell_problem(("q3a", "quake3:allours", "800x600", 32, []), aaf) is None
    assert rnd.aaf_cell_problem(("q3a", "quake3:allours", "800x600", 32, []), tmp_path / "nope.dll")
    # the default cell list has a Glide 2 lane: an AAF round does not run it
    assert any(rnd.aaf_cell_problem(c) for c in rnd.DEFAULT_CELLS)
    assert not any(rnd.aaf_cell_problem(c) for c in rnd.AAF_CELLS)


def test_the_round_finds_the_glide_v56k_bench_stages(rnd):
    bench = sys.modules.get("v56k_bench") or _load("v56k_bench")
    assert rnd.bench_glide_path({"V56K_CLEANROOM_GLIDE": "/a/g.dll"}) == Path("/a/g.dll")
    assert rnd.bench_glide_path({"V56K_CLEANROOM_ICD": "/b/opengl32_retail.dll"}) == Path("/b/glide3x_h5.dll")
    want = bench._cleanroom_icd({}).parent / "glide3x_h5.dll"
    assert rnd.bench_glide_path({}) == want
    src = (BENCH / "v56k_bench.py").read_text()
    assert '"V56K_CLEANROOM_GLIDE", CLEANROOM_ICD.parent / "glide3x_h5.dll"' in src


LOG_OPEN = ("2026-12-16 10:00:00.000 pid=1 open: FX_GLIDE_AA_FILTER=qx_sharp FX_GLIDE_AA_LOD_BIAS=(unset) "
            "FX_GLIDE_AA8_ROOKS=(unset) Diag\\AaFilter=(absent)0 | board 0: 4 chips\r\n")


def test_each_aaf_cell_is_judged_by_its_glideaa_log(rnd):
    sharp = {"FX_GLIDE_AA_FILTER": "qx_sharp"}
    v = rnd.aaf_cell_verdict(None, sharp, 7)
    assert not v["ok"] and "NO C:\\glideaa.log" in v["why"]
    assert not rnd.aaf_cell_verdict("caps: ...\r\n", sharp, 7)["ok"], "no open line"
    active = (LOG_OPEN + "... open: ACTIVE Q4 sharper (4 chips, cfg 7, chip 1 filtered) (5 register writes)\r\n"
              "... close: chip1 feeder -> chip 0 before the restore cfg=... -> still the resolve filter\r\n"
              "... close: chip1 feeder -> chip 0 restored, read back cfg=... -> ok (stock scaler)\r\n")
    v = rnd.aaf_cell_verdict(active, sharp, 7)
    assert v["ok"] and v["active"].startswith("Q4 sharper") and v["close_proof"]
    v = rnd.aaf_cell_verdict(LOG_OPEN + "... open: ACTIVE Q4 sharper (...)\r\n", sharp, 7)
    assert v["ok"] and "NO close-time proof" in v["why"]
    refused = LOG_OPEN + ("... open: Q4 sharper (4 chips, cfg 7, chip 1 filtered) REFUSED - chip0 (master "
                          "(DAC, analog pair)): 2x video mode; nothing written, the stock merge stays\r\n")
    v = rnd.aaf_cell_verdict(refused, sharp, 7)
    assert v["ok"] and v["refused"].startswith("chip0") and "REFUSED" in v["why"]
    v = rnd.aaf_cell_verdict(LOG_OPEN + "... rollback: !!! BOARD STATE CHANGED - an unfiltered chip ...\r\n",
                             sharp, 7)
    assert not v["ok"] and v["board_changed"]
    v = rnd.aaf_cell_verdict(LOG_OPEN + "... jitter: ...\r\n", sharp, 7)
    assert not v["ok"] and "neither ACTIVE nor REFUSED" in v["why"]
    # a LOD-only round asks for no filter: the open line is enough
    assert rnd.aaf_cell_verdict(LOG_OPEN, {"FX_GLIDE_AA_LOD_BIAS": "auto"}, 7)["ok"]


def _fake_registry(rnd, keys, deaf=(), deaf_reads=None, garbled=()):
    """an agent's REGREAD/REGWRITE/EXEC reg delete over a dict; `deaf` names
    values whose reg delete does nothing. A key that is not there answers what
    the agent answers (agent/src/registry.c handle_regread: "Cannot open key:
    error N"). deaf_reads: {(root, path): n} - the next n REGREADs of that key
    fail (the connection drops); garbled: keys whose REGREAD answers an error
    that is not the absent-key one."""
    import json as _j
    calls = []
    deaf_reads = deaf_reads if deaf_reads is not None else {}

    async def text(ip, c, timeout=90):
        calls.append(c)
        if c.startswith("REGWRITE "):
            _, root, path, name, typ, data = c.split(" ", 5)
            keys.setdefault((root, path), {})[name] = data
            return "OK"
        if c.startswith("REGREAD "):
            root, path = c[len("REGREAD "):].split(" ", 1)
            path = path.strip('"')
            if deaf_reads.get((root, path), 0) > 0:
                deaf_reads[(root, path)] -= 1
                raise ConnectionResetError("the agent dropped the connection")
            if (root, path) in garbled:
                return "Invalid registry root"
            if (root, path) not in keys:
                return "Cannot open key: error 2"
            return _j.dumps({"values": [{"name": n, "type": "REG_SZ", "data": d}
                                        for n, d in keys[(root, path)].items()]})
        m = re.match(r'EXEC reg delete "(HKLM|HKCU)\\(.+)" /v (\S+) /f$', c)
        if m:
            root, path, name = m.groups()
            if name not in deaf:
                (keys.get((root, path)) or {}).pop(name, None)
            return "The operation completed successfully."
        return ""
    return text, calls


def test_the_disarm_deletes_every_aaf_value_and_reads_it_back(rnd, monkeypatch):
    import asyncio
    cls = rnd.CLASS_GUID + r"\0000\Settings\Glide"
    keys = {
        ("HKLM", rnd.DIAG): {"SliAA": "1"},
        ("HKLM", rnd.GLIDE_SVC_KEY): {"SSTH3_SLI_AA_CONFIGURATION": "7", "FX_GLIDE_AA_FILTER": "qx_sharp",
                                     "FX_GLIDE_LOD_DITHER": "0"},
        ("HKLM", cls): {"SSTH3_SLI_AA_CONFIGURATION": "7", "FX_GLIDE_AA_LOD_BIAS": "auto"},
        ("HKCU", rnd.GLIDE_SVC_KEY): {"FX_GLIDE_AA8_ROOKS": "0"},
        ("HKCU", "Environment"): {"FX_GLIDE_AA_FILTER_PULSE": "1", "PATH": "x"},
    }
    text, calls = _fake_registry(rnd, keys)
    monkeypatch.setattr(rnd, "text", text)
    rec = {}
    asyncio.run(rnd.disarm("192.0.2.1", cls, rec))
    assert rec["disarm"]["ok"], rec
    assert len(rec["disarm"]["aaf_removed"]) == 4 and rec["disarm"]["aaf_left"] == []
    for vals in keys.values():
        assert not any(n.upper() in rnd.AAF_NAMES for n in vals), keys
    # everything else stays: the cfg key, Glide's own switches, the environment
    assert keys[("HKLM", rnd.GLIDE_SVC_KEY)] == {"SSTH3_SLI_AA_CONFIGURATION": "5", "FX_GLIDE_LOD_DITHER": "0"}
    assert keys[("HKCU", "Environment")] == {"PATH": "x"}
    assert all(not c.startswith("REGDELETE") for c in calls), "a value, never the key"
    # a delete that did not take is a read-back mismatch, said
    keys[("HKLM", rnd.GLIDE_SVC_KEY)]["FX_GLIDE_AA_FILTER"] = "qx_smooth"
    text, calls = _fake_registry(rnd, keys, deaf={"FX_GLIDE_AA_FILTER"})
    monkeypatch.setattr(rnd, "text", text)
    rec = {}
    asyncio.run(rnd.disarm("192.0.2.1", cls, rec))
    assert not rec["disarm"]["ok"]
    assert rec["disarm"]["aaf_left"] == [f"HKLM\\{rnd.GLIDE_SVC_KEY}:FX_GLIDE_AA_FILTER=qx_smooth"]


def test_the_round_judges_every_aaf_cell_by_its_own_log_and_stops_on_a_changed_board(rnd):
    """the log is deleted before each cell (so it is that cell's alone) and
    read with DOWNLOAD after it (never EXEC type); no log, or a BOARD STATE
    CHANGED line, stops the round; a filter round with no ACTIVE cell fails"""
    src = (BENCH / "v56k_aa_round.py").read_text()
    body = src[src.index("async def amain"):src.index("\ndef main()")]
    loop = body[body.index("for i, cell in enumerate(cells, 1):"):]
    assert loop.index("await delete_file(a.host, aaf_log)") < loop.index("subprocess.run(argv")
    assert loop.index("subprocess.run(argv") < loop.index("await probe_file(a.host, aaf_log)")
    assert 'if verdict["board_changed"] or (not data and fps is not None):' in loop
    fetch = src[src.index("async def probe_file"):src.index("async def delete_file")]
    assert 'f"DOWNLOAD {path}"' in fetch and "type " not in fetch
    assert 'rec["aaf_never_active"] = True' in body
    assert "for e in list(aaf_env) + list(a.shots_env):" in body
    # the preflight reads the leftovers - and which keys it could not read -
    # before anything is armed, and refuses on either
    assert body.index("aaf_reads = await read_aaf(a.host, class_key)") < \
        body.index('await set_dword(a.host, DIAG, "SliAA", 1)')
    assert "probs = preflight_problems(diag, await procs(a.host), leftovers, unread)" in body
    # a log that could not be READ stops the round, before any verdict is made of it
    unk = loop.index('if state == "unknown":')
    assert loop.index("await probe_file(a.host, aaf_log)") < unk < loop.index("verdict = aaf_cell_verdict(")
    assert "return 8" in loop[unk:loop.index("verdict = aaf_cell_verdict(")]


# --- a read that FAILED is never "nothing there" (review follow-up 2026-12-16) -- #
# The leftover check and the disarm's read-back read every key an AAF value could
# hide in; a failed REGREAD was taken as an empty key, so a key nobody looked into
# passed the preflight and a read-back that never happened reported the values
# "removed and read back". The same for files: a DOWNLOAD that failed read as a
# deleted C:\glideaa.log, and after a cell as "the AAF Glide never ran".

def test_a_registry_read_that_failed_is_never_a_clean_key(rnd, monkeypatch):
    import asyncio
    import json as _j
    # the agent's two answers, and everything that is neither
    assert rnd.aaf_key_read(_j.dumps({"values": [{"name": "FX_GLIDE_AA_FILTER", "data": "qx_sharp"}],
                                      "subkeys": []})) == {"FX_GLIDE_AA_FILTER": "qx_sharp"}
    assert rnd.aaf_key_read('{"root": "HKLM", "values": [], "subkeys": []}') == {}
    assert rnd.aaf_key_read("Cannot open key: error 2") == rnd.AAF_KEY_ABSENT
    assert rnd.aaf_key_read("Cannot open key: error 0") == rnd.AAF_KEY_ABSENT
    for bad in (None, "", "Invalid registry root", "REGREAD requires <root> <path> [value]",
                '{"root": "HKLM"}', "[]", "OK"):
        assert rnd.aaf_key_read(bad) is None, bad
    reads = {("HKLM", "a"): {"FX_GLIDE_AA_FILTER": "qx_sharp", "X": "1"},
             ("HKCU", "b"): rnd.AAF_KEY_ABSENT, ("HKCU", "c"): None, ("HKLM", "d"): {}}
    assert rnd.aaf_leftovers_from(reads) == [("HKLM", "a", "FX_GLIDE_AA_FILTER", "qx_sharp")]
    assert rnd.aaf_unreadable(reads) == [("HKCU", "c")]
    probs = rnd.preflight_problems({}, [], [], [("HKCU", "c")])
    assert len(probs) == 1 and "HKCU\\c could not be read" in probs[0] and "unread" in probs[0]
    assert rnd.preflight_problems({}, [], [], []) == []

    monkeypatch.setattr(rnd, "AAF_RETRY_S", 0)
    cls = rnd.CLASS_GUID + r"\0000\Settings\Glide"
    env = ("HKCU", "Environment")
    base = {("HKLM", rnd.DIAG): {"SliAA": "1"},
            ("HKLM", rnd.GLIDE_SVC_KEY): {"SSTH3_SLI_AA_CONFIGURATION": "7"},
            ("HKLM", cls): {"SSTH3_SLI_AA_CONFIGURATION": "7"},
            env: {"PATH": "x"}}
    # a drop the next try gets past is read; one that never ends is UNREADABLE
    keys = {k: dict(v) for k, v in base.items()}
    text, calls = _fake_registry(rnd, keys, deaf_reads={env: rnd.AAF_READ_TRIES - 1})
    monkeypatch.setattr(rnd, "text", text)
    reads = asyncio.run(rnd.read_aaf("192.0.2.1", cls))
    assert reads[env] == {"PATH": "x"}
    assert reads[("HKCU", r"Software\3Dfx Interactive\Voodoo5\glide")] == rnd.AAF_KEY_ABSENT
    text, calls = _fake_registry(rnd, keys, deaf_reads={env: 99},
                                 garbled={("HKLM", rnd.GLIDE_SVC_KEY)})
    monkeypatch.setattr(rnd, "text", text)
    reads = asyncio.run(rnd.read_aaf("192.0.2.1", cls))
    assert reads[env] is None and reads[("HKLM", rnd.GLIDE_SVC_KEY)] is None
    assert sorted(rnd.aaf_unreadable(reads)) == sorted([env, ("HKLM", rnd.GLIDE_SVC_KEY)])
    assert sum(1 for c in calls if c == "REGREAD HKCU Environment") == rnd.AAF_READ_TRIES

    # the disarm: nothing found, but a key it could not read - NOT ok, and said
    keys = {k: dict(v) for k, v in base.items()}
    text, calls = _fake_registry(rnd, keys, deaf_reads={env: 99})
    monkeypatch.setattr(rnd, "text", text)
    rec = {}
    asyncio.run(rnd.disarm("192.0.2.1", cls, rec))
    assert not rec["disarm"]["ok"], rec
    assert rec["disarm"]["aaf_unreadable"] == ["HKCU\\Environment"]
    # a value deleted, then a read-back that fails: not "removed and read back"
    keys = {k: dict(v) for k, v in base.items()}
    keys[("HKLM", rnd.GLIDE_SVC_KEY)]["FX_GLIDE_AA_FILTER"] = "qx_sharp"
    text, calls = _fake_registry(rnd, keys)

    async def text_then_deaf(ip, c, timeout=90):
        # once the value has been deleted, that key's read-back never answers
        if c.startswith("REGREAD") and rnd.GLIDE_SVC_KEY in c and "HKLM" in c and \
                any(x.startswith("EXEC reg delete") for x in calls):
            raise ConnectionResetError("dropped")
        return await text(ip, c, timeout)
    monkeypatch.setattr(rnd, "text", text_then_deaf)
    rec = {}
    asyncio.run(rnd.disarm("192.0.2.1", cls, rec))
    assert rec["disarm"]["aaf_removed"] == [f"HKLM\\{rnd.GLIDE_SVC_KEY}:FX_GLIDE_AA_FILTER=qx_sharp"]
    assert not rec["disarm"]["ok"] and rec["disarm"]["aaf_unreadable"] == [f"HKLM\\{rnd.GLIDE_SVC_KEY}"]
    # control: every key read, every value gone - ok
    keys = {k: dict(v) for k, v in base.items()}
    keys[("HKLM", rnd.GLIDE_SVC_KEY)]["FX_GLIDE_AA_FILTER"] = "qx_sharp"
    text, calls = _fake_registry(rnd, keys)
    monkeypatch.setattr(rnd, "text", text)
    rec = {}
    asyncio.run(rnd.disarm("192.0.2.1", cls, rec))
    assert rec["disarm"]["ok"] and rec["disarm"]["aaf_unreadable"] == [], rec


def test_a_file_check_that_failed_is_never_a_missing_file(rnd, monkeypatch):
    import asyncio
    replies = {
        "C:\\gone.log": (rnd.RESP_ERROR, b"Cannot open file: error 2"),
        "C:\\nodir\\x.log": (rnd.RESP_ERROR, b"Cannot open file: error 3"),
        "C:\\busy.log": (rnd.RESP_ERROR, b"Cannot open file: error 32"),
        "C:\\big.log": (rnd.RESP_ERROR, b"File too large or error getting size"),
        "C:\\here.log": (rnd.RESP_OK_BINARY, b"open: ACTIVE ..."),
        "C:\\empty.log": (rnd.RESP_OK_BINARY, b""),
    }

    async def cmd(ip, c, timeout=90, payload=None):
        assert c.startswith("DOWNLOAD "), c
        path = c[len("DOWNLOAD "):]
        if path == "C:\\dropped.log":
            raise ConnectionResetError("the agent dropped the connection")
        return replies[path]

    async def text(ip, c, timeout=90):
        assert c.startswith("EXEC cmd /c if exist "), c
        return ""
    monkeypatch.setattr(rnd, "cmd", cmd)
    monkeypatch.setattr(rnd, "text", text)
    monkeypatch.setattr(rnd, "AAF_RETRY_S", 0)
    probe = lambda p: asyncio.run(rnd.probe_file("192.0.2.1", p))   # noqa: E731
    assert probe("C:\\gone.log") == ("absent", None)
    assert probe("C:\\nodir\\x.log") == ("absent", None)
    assert probe("C:\\here.log") == ("present", b"open: ACTIVE ...")
    assert probe("C:\\empty.log") == ("present", b"")
    for p in ("C:\\busy.log", "C:\\big.log", "C:\\dropped.log"):
        state, why = probe(p)
        assert state == "unknown" and why, p
    # a deletion is proven by the agent saying the file is gone - nothing else
    dele = lambda p: asyncio.run(rnd.delete_file("192.0.2.1", p))   # noqa: E731
    assert dele("C:\\gone.log") is True
    for p in ("C:\\here.log", "C:\\busy.log", "C:\\dropped.log", "C:\\big.log"):
        assert dele(p) is False, p
    assert asyncio.run(rnd.fetch_file("192.0.2.1", "C:\\here.log")) == b"open: ACTIVE ..."
    assert asyncio.run(rnd.fetch_file("192.0.2.1", "C:\\dropped.log")) is None
    # an EMPTY log is said as such - it is not "no log"
    v = rnd.aaf_cell_verdict("", {"FX_GLIDE_AA_FILTER": "qx_sharp"}, 7)
    assert not v["ok"] and "EMPTY" in v["why"] and "NO C:" not in v["why"]


# --- our h5 Glide's per-chip AA SAMPLE DUMP (--aa-dump; fork retro3dfx-aafscan) -- #
# voodoo-cleanroom/docs/research/doom3-v5/impl-aafscan.md. A dump round's cells
# are matched-frame Quake III captures whose process environment arms the dump
# (both switches, lock:1 - the engine's own screenshot lock), chip 0 carrying
# the sample the cell names. These pin what keeps it inside the proven read.

def _glide34(s):
    """gpci.c GLIDE_34GETENV: ((signed char) (atof(v) * 16) + 8) & 0x7f"""
    v = int(float(s) * 16.0)                  # C truncates toward zero, as int() does
    return (v + 8) & 0x7f


def test_every_jitter_string_parses_back_to_its_field(rnd):
    for reg in range(128):
        assert _glide34(rnd.dump_reg_string(reg)) == reg, reg
    assert rnd.dump_reg_string(0x10) == "0.5000" and rnd.dump_reg_string(0x00) == "-0.5000"
    assert rnd.dump_reg_string(0x7e) == "-0.6250"
    # the stock row's own strings (h3defs.h) give the same fields
    for c, (x, y) in enumerate(rnd.DUMP_STOCK_REGS):
        sx, sy = (("-0.125", "-0.375"), ("0.125", "0.375"), ("-0.375", "0.125"), ("0.375", "-0.125"))[c]
        assert (_glide34(sx), _glide34(sy)) == (x, y)
    # Q4, lower-left: the design's register columns
    assert rnd.dump_q4_regs("qx_sharp") == ((0x0c, 0x08), (0x10, 0x00), (0x08, 0x0c), (0x04, 0x04))


def test_the_dump_cells(rnd):
    st = rnd.dump_cells(["stock"])
    assert [c["name"] for c in st] == ["stock_k0", "stock_k0_again", "stock_k0_explicit",
                                       "stock_k1", "stock_k2", "stock_k3"]
    assert st[0]["as"] == "own" and st[0]["env"] == {}
    assert st[1]["env"] == {}, "V1: the same cell twice"
    assert st[2]["as"] == "stock:0" and st[2]["env"] == {"FX_GLIDE_AA4_OFFSET_X0": "-0.1250",
                                                         "FX_GLIDE_AA4_OFFSET_Y0": "-0.3750"}, "V2"
    q4 = rnd.dump_cells(["q4"])
    assert len(q4) == 8 and all(c["env"]["FX_GLIDE_AA_CLIP"] == "0" for c in q4)
    assert all("FX_GLIDE_AA_FILTER" not in c["env"] for c in q4), "never with the filter running"
    k1 = [c for c in q4 if c["name"] == "qx_sharp_k1"][0]
    assert k1["as"] == "qx_sharp:1" and (k1["env"]["FX_GLIDE_AA4_OFFSET_X0"], k1["env"]["FX_GLIDE_AA4_OFFSET_Y0"]) \
        == ("0.5000", "-0.5000")
    c6 = rnd.dump_cells(["cfg6"])
    assert [(c["as"], c["env"]["FX_GLIDE_AA4_OFFSET_X0"]) for c in c6] == [("cfg6:0", "-0.2500"),
                                                                           ("cfg6:1", "0.2500")]
    assert rnd.parse_dump_sets("all") == ["stock", "q4", "cfg6", "a1"], "D7 carries the A1 control"
    a1 = rnd.dump_cells(["a1"])
    assert all(c["env"]["SSTH3_OVERLAYMODE"] == "-1" for c in a1)
    for bad in ("", "stock,bogus", "everything"):
        with pytest.raises(ValueError):
            rnd.parse_dump_sets(bad)


def test_both_switches_reach_every_dump_cell_and_nothing_more(rnd):
    cell = rnd.dump_cells(["q4"])[1]
    env = rnd.dump_cell_env(cell, r"C:\aadump\x", 0, traced=True)
    kv = dict(e.split("=", 1) for e in env)
    assert kv["RETRO_GLIDE_AA_LFB_READ"] == "1" and kv["RETRO_GLIDE_AA_DUMP"] == r"C:\aadump\x"
    assert kv["RETRO_GLIDE_AA_DUMP_AT"] == "lock:1" and kv["RETRO_GLIDE_AA_DUMP_MAX"] == "1"
    assert kv["RETRO_GLIDE_AA_DUMP_AS"] == cell["as"] and kv["RETRO_GLIDE_AA_DUMP_TAG"] == cell["name"]
    assert kv["FX_GLIDE_TRACE"] == "2" and kv["RETRO_GLIDE_AA_DUMP_REGS"] == "0"
    # review: an ATTENDED round keeps the envelope - the Glide's ATTENDED goes
    # only where REGS=2 or the lifted envelope needs it
    assert "RETRO_GLIDE_AA_DUMP_ATTENDED" not in kv and "RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF" not in kv
    kv = dict(e.split("=", 1) for e in rnd.dump_cell_env(cell, r"C:\aadump\x", 2, traced=True))
    assert kv["RETRO_GLIDE_AA_DUMP_ATTENDED"] == "1" and "RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF" not in kv
    kv = dict(e.split("=", 1) for e in rnd.dump_cell_env(cell, r"C:\aadump\x", 0, envelope_off=True))
    assert kv["RETRO_GLIDE_AA_DUMP_ATTENDED"] == "1" and kv["RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF"] == "1"
    env = rnd.dump_cell_env(cell, r"C:\aadump\x", 1)
    assert not any(e.startswith(("FX_GLIDE_TRACE", "RETRO_GLIDE_AA_DUMP_ATTENDED")) for e in env)
    assert not any(e.startswith(("FX_GLIDE_SCREENSHOT_KEY", "FX_GLIDE_A0_READ_ABORT", "FX_GLIDE_AA_FILTER="))
                   for e in env)


def test_the_dump_round_refusals(rnd):
    ok = dict(attended=True)
    assert rnd.dump_refusal(7, ["stock", "q4", "cfg6", "a1"], {}, **ok) is None
    why = rnd.dump_refusal(7, ["stock"], {})
    assert why and "--attended" in why, "the first dump round is attended"
    assert "--no-trace" in rnd.dump_refusal(7, ["stock"], {}, attended=True, no_trace=True), \
        "the first round at a cfg carries the flushed trace"
    assert rnd.dump_refusal(7, ["stock"], {}, regs=2), "REGS=2 is attended only"
    assert rnd.dump_refusal(7, ["stock"], {}, attended=True, regs=2) is None
    assert rnd.dump_refusal(7, ["stock"], {}, dump_proven=True, envelope_off=True,
                            proven_rows=[_proven_row(7, 2)], host="h", regs=0), "the envelope: attended only"
    assert rnd.dump_refusal(7, ["stock"], {}, attended=True, dump_proven=True)
    assert "filtered feeder" in rnd.dump_refusal(7, ["stock"], {"FX_GLIDE_AA_FILTER": "qx_sharp"}, **ok)
    assert rnd.dump_refusal(7, ["stock"], {"FX_GLIDE_AA_FILTER": "stock"}, **ok) is None
    assert rnd.dump_refusal(7, ["stock"], {"FX_GLIDE_AA_FILTER_PULSE": "1"}, **ok)
    assert rnd.dump_refusal(6, ["plain"], {}, **ok) is None and rnd.dump_refusal(5, ["plain"], {}, **ok) is None
    assert "cfg 7 sessions" in rnd.dump_refusal(6, ["stock"], {}, **ok)
    assert rnd.dump_refusal(3, ["plain"], {}, **ok)


def _proven_row(cfg, regs, host="h", **kw):
    row = {"host": host, "cfg": cfg, "regs": regs, "attended": True, "traced": True, "clean": True,
           "finished": "2026-12-17T10:00:00", "outdir": "x"}
    row.update(kw)
    return row


def test_dump_proven_is_recorded_per_cfg_and_regs_level(rnd, tmp_path, monkeypatch):
    """review: --dump-proven was one global flag - the first dump at cfg 6
    (2-way SLI plus AA, READ_EN on every chip) ran untraced because cfg 7 had
    run clean. Now only a clean attended (traced) round OF THAT CFG, on that
    box, at that --dump-regs level or higher, proves it"""
    rows = [_proven_row(7, 0)]
    proven = dict(dump_proven=True, host="h", proven_rows=rows)
    assert rnd.dump_refusal(7, ["stock"], {}, regs=0, **proven) is None
    why = rnd.dump_refusal(6, ["plain"], {}, regs=0, **proven)
    assert why and "cfg 6" in why and "--attended" in why, "cfg 7 proves nothing about cfg 6"
    assert rnd.dump_refusal(7, ["stock"], {}, regs=1, **proven), "REGS 0 proves nothing about REGS 1"
    assert rnd.dump_refusal(7, ["stock"], {}, regs=0, dump_proven=True, host="other", proven_rows=rows)
    assert rnd.dump_refusal(7, ["stock"], {}, regs=0, dump_proven=True, host="h",
                            proven_rows=[_proven_row(7, 1)]) is None, "a higher level proves the lower"
    for bad in (dict(clean=False), dict(traced=False), dict(attended=False)):
        assert rnd.dump_refusal(7, ["stock"], {}, regs=0, dump_proven=True, host="h",
                                proven_rows=[_proven_row(7, 0, **bad)]), bad
    # the ledger: absent = nothing proven; unreadable = refused, never "nothing"
    led = tmp_path / "aadump_proven.json"
    assert rnd.load_dump_proven(led) == []
    assert rnd.record_dump_proven(_proven_row(6, 0), led) and rnd.load_dump_proven(led)[-1]["cfg"] == 6
    assert rnd.record_dump_proven(_proven_row(7, 1), led) and len(rnd.load_dump_proven(led)) == 2
    led.write_text("{not json")
    with pytest.raises(ValueError):
        rnd.load_dump_proven(led)
    assert rnd.DUMP_PROVEN.name == "aadump_proven.json" and "evidence" in rnd.DUMP_PROVEN.parts


def test_the_dump_preflight_reads_the_kill_switch_and_the_slave_register_gate(rnd):
    """--dump-regs defaults to 0; 1 reads the slaves' video registers, never
    read on .124 before Round B: refused unless the box's vcr-kmd
    Diag\\AaDumpSlaveRegs is 1 (the Glide refuses it too)"""
    base = {"SliAA": "0", "SliAALive": "0"}
    assert rnd.dump_diag_problems(base, 0) == []
    probs = rnd.dump_diag_problems(base, 1)
    assert len(probs) == 1 and "AaDumpSlaveRegs" in probs[0] and "REGWRITE" in probs[0] and "Round B" in probs[0]
    assert rnd.dump_diag_problems(dict(base, AaDumpSlaveRegs="0x1"), 1) == []
    assert rnd.dump_diag_problems(dict(base, AaDumpSlaveRegs="0x0"), 2)
    assert any("kill switch" in p for p in rnd.dump_diag_problems(dict(base, AaDump="0x0"), 0))
    assert rnd.dump_diag_problems({}, 0), "a Diag that could not be read is never clean"
    src = (BENCH / "v56k_aa_round.py").read_text()
    assert 'ap.add_argument("--dump-regs", type=int, default=0, choices=(0, 1, 2),' in src
    am = src[src.index("async def amain"):src.index("\ndef main()")]
    assert am.index("probs += dump_diag_problems(diag, a.dump_regs)") < am.index("if probs:")


def test_a_clean_attended_round_is_what_writes_the_ledger(rnd):
    src = (BENCH / "v56k_aa_round.py").read_text()
    am = src[src.index("async def amain"):src.index("\ndef main()")]
    i_fin = am.index("await disarm(a.host, class_key, rec, dump=bool(dump_sets))")
    i_rec = am.index("ok = record_dump_proven(row)")
    assert i_fin < i_rec < am.index("run_scanout(outdir, rec)")
    block = am[am.index("if dump_sets and a.attended:"):i_rec]
    for need in ('all(c.get("ok") for c in rec["dump"]["cells"])', "traced = not a.no_trace",
                 '(rec.get("disarm") or {}).get("ok") is True if (cfg in AA_CFGS or rec.get("arm")) else True',
                 "clean = cells_ok and traced and disarmed and not rec.get(\"stopped\")", "if clean:"):
        assert need in block, need


def test_the_round_refuses_dump_proven_without_its_row_and_prints_the_cells(tmp_path):
    """the command line: --dump-proven with no ledger row is refused before
    anything runs; a dry run prints REGS=0, the trace and no ATTENDED"""
    tool = BENCH / "v56k_aa_round.py"
    r = subprocess.run([sys.executable, str(tool), "--host", "192.0.2.77", "--cfg", "6", "--aa-dump", "plain",
                        "--dump-proven", "--outdir", str(tmp_path / "o"), "--dry-run"],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 2 and "no clean attended dump round" in r.stderr, r.stderr
    r = subprocess.run([sys.executable, str(tool), "--host", "192.0.2.77", "--cfg", "7", "--aa-dump",
                        "stock,q4,cfg6,a1", "--attended", "--outdir", str(tmp_path / "o"), "--dry-run"],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    cells = [l for l in r.stdout.splitlines() if l.strip().startswith("dump ")]
    assert len(cells) == 20
    assert all("RETRO_GLIDE_AA_DUMP_REGS=0" in l and "FX_GLIDE_TRACE=2" in l and "ATTENDED" not in l for l in cells)
    r = subprocess.run([sys.executable, str(tool), "--host", "192.0.2.77", "--cfg", "7", "--aa-dump", "stock",
                        "--attended", "--dump-res", "1280x960", "--outdir", str(tmp_path / "o"), "--dry-run"],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 2 and "--dump-envelope-off" in r.stderr


def test_the_dump_rounds_leftovers(rnd):
    reads = {
        ("HKLM", rnd.GLIDE_SVC_KEY): {"SSTH3_SLI_AA_CONFIGURATION": "7", "FX_GLIDE_AA4_OFFSET_X0": "0.5",
                                     "SSTH3_OVERLAYMODE": "2", "FX_GLIDE_LOD_DITHER": "0"},
        ("HKCU", "Environment"): {"RETRO_GLIDE_AA_DUMP": r"C:\aadump", "RETRO_GLIDE_AA_LFB_READ": "1"},
        ("HKCU", rnd.GLIDE_SVC_KEY): {"FX_GLIDE_SCREENSHOT_KEY": "123", "FX_GLIDE_AA_CLIP": "0"},
        ("HKLM", "x"): None,
    }
    names = sorted(n for _, _, n, _ in rnd.dump_leftovers_from(reads))
    assert names == ["FX_GLIDE_AA4_OFFSET_X0", "FX_GLIDE_AA_CLIP", "FX_GLIDE_SCREENSHOT_KEY",
                     "RETRO_GLIDE_AA_DUMP", "RETRO_GLIDE_AA_LFB_READ"], names
    # the control panel's SSTH3_OVERLAYMODE is recorded, never refused or deleted;
    # Glide's own FX_GLIDE_AA_CLIP is refused but never deleted by the disarm
    assert not rnd.DUMP_LEFTOVER_RE.match("SSTH3_OVERLAYMODE")
    assert rnd.DUMP_LEFTOVER_RE.match("FX_GLIDE_AA_CLIP") and not rnd.DUMP_DELETABLE_RE.match("FX_GLIDE_AA_CLIP")
    assert rnd.DUMP_DELETABLE_RE.match("RETRO_GLIDE_AA_LFB_READ")
    assert rnd.DUMP_DELETABLE_RE.match("fx_glide_aa8_offset_y7")


def test_the_dump_disarm_deletes_its_names_and_keeps_the_users(rnd, monkeypatch):
    import asyncio
    cls = rnd.CLASS_GUID + r"\0000\Settings\Glide"
    keys = {
        ("HKLM", rnd.DIAG): {"SliAA": "1"},
        ("HKLM", rnd.GLIDE_SVC_KEY): {"SSTH3_SLI_AA_CONFIGURATION": "7", "SSTH3_OVERLAYMODE": "2",
                                     "FX_GLIDE_AA4_OFFSET_Y0": "-0.5"},
        ("HKLM", cls): {"SSTH3_SLI_AA_CONFIGURATION": "7"},
        ("HKCU", "Environment"): {"RETRO_GLIDE_AA_DUMP": r"C:\aadump", "FX_GLIDE_AA_CLIP": "0", "PATH": "x"},
    }
    text, calls = _fake_registry(rnd, keys)
    monkeypatch.setattr(rnd, "text", text)
    rec = {}
    asyncio.run(rnd.disarm("192.0.2.1", cls, rec, dump=True))
    assert rec["disarm"]["ok"], rec
    assert sorted(x.split(":")[1].split("=")[0] for x in rec["disarm"]["dump_removed"]) == \
        ["FX_GLIDE_AA4_OFFSET_Y0", "RETRO_GLIDE_AA_DUMP"]
    assert keys[("HKLM", rnd.GLIDE_SVC_KEY)] == {"SSTH3_SLI_AA_CONFIGURATION": "5", "SSTH3_OVERLAYMODE": "2"}
    assert keys[("HKCU", "Environment")] == {"FX_GLIDE_AA_CLIP": "0", "PATH": "x"}
    assert all(not c.startswith("REGDELETE") for c in calls), "a value, never the key"
    # without dump=True the AAF disarm is what it was
    keys[("HKCU", "Environment")]["RETRO_GLIDE_AA_DUMP"] = "x"
    rec = {}
    asyncio.run(rnd.disarm("192.0.2.1", cls, rec))
    assert "dump_removed" not in rec["disarm"] and keys[("HKCU", "Environment")]["RETRO_GLIDE_AA_DUMP"] == "x"


def test_a_dump_cells_log_verdict(rnd):
    ok = ("2026-12-17 10:00:00.000 pid=9 dump: open: RETRO_GLIDE_AA_DUMP=C:\\aadump\\x ...\n"
          "2026-12-17 10:00:00.001 pid=9 dump: ARMED - inside the application's READ lock(s) lock:1 ...\n"
          "2026-12-17 10:00:09.001 pid=9 dump: step: dump: LFB copy - rows bottom-up (0 0)\n"
          "2026-12-17 10:00:09.500 pid=9 dump: frame 412 DONE (lock:1, 1 of 1 dump(s) this process)\n")
    v = rnd.dump_log_verdict(ok)
    assert v["ok"] and v["armed"] and v["done"]
    v = rnd.dump_log_verdict(ok.replace("ARMED - inside", "REFUSED - RETRO_GLIDE_AA_LFB_READ is not exactly 1 x"))
    assert not v["ok"] and "REFUSED" in v["why"]
    v = rnd.dump_log_verdict(ok + "2026 pid=9 dump: frame 412 - NO chip file: RETRO_GLIDE_AA_DUMP_AS=stock:2 ...\n")
    assert not v["ok"] and "NO chip file" in v["why"]
    v = rnd.dump_log_verdict(ok.replace("frame 412 DONE", "frame 412 INCOMPLETE - see above"))
    assert not v["ok"]
    assert not rnd.dump_log_verdict(None)["ok"]
    assert "never reached" in rnd.dump_log_verdict("2026 pid=1 open: FX_GLIDE_AA_FILTER=...\n")["why"]


def test_every_downloaded_file_is_checked(rnd, tmp_path):
    import json as _j
    import zlib
    raw = bytes(range(256)) * 3                        # 16x12 x 32 bpp = 768 bytes
    for kind in ("chip0", "glide_readback"):
        (tmp_path / f"f7_{kind}.raw").write_bytes(raw)
        (tmp_path / f"f7_{kind}.json").write_text(_j.dumps({
            "format": "retro-aadump 1", "kind": kind, "frame": 7, "width": 16, "height": 12, "bpp": 32,
            "raw": f"f7_{kind}.raw", "crc32": "0x%08x" % (zlib.crc32(raw) & 0xffffffff)}))
    (tmp_path / "f7_regs.json").write_text(_j.dumps({"format": "retro-aadump 1", "kind": "regs", "frame": 7}))
    probs, kinds = rnd.verify_dump_files(tmp_path)
    assert probs == [] and kinds == {"chip0": 7, "glide_readback": 7, "regs": 7}
    bad = bytearray(raw)
    bad[5] ^= 1
    (tmp_path / "f7_chip0.raw").write_bytes(bytes(bad))
    probs, _ = rnd.verify_dump_files(tmp_path)
    assert len(probs) == 1 and "crc32" in probs[0]
    (tmp_path / "f7_chip0.raw").unlink()
    (tmp_path / "f7_regs.json").unlink()
    probs, _ = rnd.verify_dump_files(tmp_path)
    assert any("missing" in p for p in probs) and any("regs" in p for p in probs)


def test_the_dump_runner_order(rnd):
    """the cell's log deleted before it, the remote directory made empty and
    proven so, the capture, the agent alive, every file DOWNLOADed (never EXEC
    type) and checked, the remote copy removed and proven gone - and the first
    cell that is not clean stops the round"""
    src = (BENCH / "v56k_aa_round.py").read_text()
    body = src[src.index("async def run_dump_cells"):src.index("\ndef run_scanout")]
    i_del = body.index("await delete_file(a.host, AAF_LOG)")
    i_dir = body.index("await fresh_remote_dir(a.host, remote)")
    i_run = body.index("subprocess.run(argv")
    i_alive = body.index("await alive(a.host)")
    i_log = body.index("await probe_file(a.host, AAF_LOG)")
    i_dl = body.index('f"DOWNLOAD {remote}')
    i_ver = body.index("verify_dump_files(local)")
    i_rm = body.index("rd /s /q")
    assert i_del < i_dir < i_run < i_alive < i_log < i_dl < i_ver < i_rm
    assert "type " not in body.replace("is_dir", "")
    assert 'if not probs:\n            await text(a.host, f\'EXEC cmd /c rd /s /q "{remote}"\'' in body, \
        "the remote copy goes only once every file checked out"
    assert body.count("return 8") >= 4 and "return 6" in body
    assert 'argv += ["--cvar", c]' in body and rnd.DUMP_CVARS == ("r_ignorehwgamma=1",)
    am = src[src.index("async def amain"):src.index("\ndef main()")]
    assert am.index("rc = await run_dump_cells(") < am.index("elif not a.no_shots:")
    assert "await disarm(a.host, class_key, rec, dump=bool(dump_sets))" in am
    assert "REGWRITE" not in src[src.index("async def remove_dump_names"):src.index("async def disarm")]


def test_the_shot_tool_passes_a_cvar_to_quake3(shots, monkeypatch):
    bench = sys.modules.get("v56k_bench") or _load("v56k_bench")
    t = shots.Q3ShotRetrogl()
    t.cvars = bench.parse_cvar_args(["r_ignorehwgamma=1"])
    bat = t.launch_bat(1024, 768, 32, {"RETRO_GLIDE_AA_DUMP": r"C:\aadump\x"})
    assert "+set r_ignorehwgamma 1" in bat and r"set RETRO_GLIDE_AA_DUMP=C:\aadump\x" in bat
    src = (BENCH / "v56k_shots.py").read_text()
    assert 'ap.add_argument("--cvar"' in src and "a.cvar = bench.parse_cvar_args(a.cvar)" in src
    assert 'if not getattr(g, "takes_cvars", False):' in src
