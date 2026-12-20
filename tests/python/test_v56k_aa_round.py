"""v56k_aa_round.py - one unattended AA round per clean boot on the V5 6000,
and the v56k_shots.py changes it relies on.

The user authorised unattended AA on 2026-12-15 because the round restarts the
box the right way first. These pin that "right way": the configs that may run,
the arming and the refusals, the order (fill before read-back), and that the
screenshots are lossless, from OUR ICD, and never force-kill a Glide game.
"""
import importlib.util
import re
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


@pytest.fixture(autouse=True)
def no_real_holds(rnd, monkeypatch, tmp_path):
    """A round under test holds and releases a box: never in the real ~/.retro-fleet."""
    monkeypatch.setattr(rnd.deployhold, "HOLD_DIR", str(tmp_path / "holds"))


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


def test_preflight_refuses_a_stored_overlay_or_cpu_switch_and_never_deletes_it(rnd):
    """the 094g integration (2026-12-16): the same DLL reads FX_GLIDE_OSD* (the on-screen
    statistics) and, in its asm build, FX_GLIDE_NO_CPU_EXTENSIONS through the hwcGetenv the
    AA filters use - a STORED value reaches every cell of every round on no row. The same
    reads find it; the preflight refuses it whatever its value; it is not an AAF leftover,
    so --remove-aaf-leftovers and the disarm leave it alone."""
    reads = {
        ("HKLM", rnd.GLIDE_SVC_KEY): {"SSTH3_SLI_AA_CONFIGURATION": "5", "FX_GLIDE_OSD": "0"},
        ("HKCU", rnd.GLIDE_SVC_KEY): {"fx_glide_osd_key": "145", "FX_GLIDE_AA_FILTER": "qx_sharp"},
        ("HKCU", "Environment"): {"FX_GLIDE_NO_CPU_EXTENSIONS": "1", "FX_GLIDE_OSDX": "1"},
        ("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"): rnd.AAF_KEY_ABSENT,
        ("HKLM", "x"): None}
    stored = rnd.stored_glide_switches(reads)
    assert sorted(n for _, _, n, _ in stored) == ["FX_GLIDE_NO_CPU_EXTENSIONS", "FX_GLIDE_OSD", "fx_glide_osd_key"]
    assert [n for _, _, n, _ in rnd.aaf_leftovers_from(reads)] == ["FX_GLIDE_AA_FILTER"]
    probs = rnd.preflight_problems({}, [], [], [], stored)
    assert len(probs) == 3 and all("is stored in" in p and "--env" in p and "never the key" in p for p in probs)
    assert "reg delete \"HKLM\\" + rnd.GLIDE_SVC_KEY + "\" /v FX_GLIDE_OSD /f" in " ".join(probs)
    assert rnd.preflight_problems({}, [], [], [], []) == []
    assert set(rnd.GLIDE_SWITCHES_NOT_STORED).isdisjoint(rnd.AAF_NAMES)       # the disarm keeps its own list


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
# hwcaaf.c's line before the writes: the layout and the chips it filters (the close proves each)
LOG_SHARP = ("2026-12-16 10:00:00.000 pid=1 open: Q4 sharper (4 chips, cfg 7, chip 1 filtered) - filtered "
             "chips 0x2, filter bilinear, phase x 40190 y 4012c, step fffff, pulse off, thold left as the "
             "kernel wrote it\r\n")


def test_each_aaf_cell_is_judged_by_its_glideaa_log(rnd):
    sharp = {"FX_GLIDE_AA_FILTER": "qx_sharp"}
    v = rnd.aaf_cell_verdict(None, sharp, 7)
    assert not v["ok"] and "NO C:\\glideaa.log" in v["why"]
    assert not rnd.aaf_cell_verdict("caps: ...\r\n", sharp, 7)["ok"], "no open line"
    active = (LOG_OPEN + LOG_SHARP +
              "... open: ACTIVE Q4 sharper (4 chips, cfg 7, chip 1 filtered) (5 register writes)\r\n"
              "... close: chip1 feeder -> chip 0 before the restore cfg=... -> still the resolve filter\r\n"
              "... close: chip1 feeder -> chip 0 restored, read back cfg=... -> ok (stock scaler)\r\n")
    v = rnd.aaf_cell_verdict(active, sharp, 7)
    assert v["ok"] and v["active"].startswith("Q4 sharper") and v["close_proof"] and v["failures"] == []
    v = rnd.aaf_cell_verdict(LOG_OPEN + LOG_SHARP + "... open: ACTIVE Q4 sharper (...)\r\n", sharp, 7)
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
    read with DOWNLOAD after it (never EXEC type); no log, a BOARD STATE
    CHANGED line or any register failure the Glide logged stops the round; a
    failed AAF cell, or a filter round with no ACTIVE cell, fails it. The cell
    loop and --aaf-shots judge through the SAME two helpers, so their rules
    cannot drift (094g final review, 2026-12-16)."""
    src = (BENCH / "v56k_aa_round.py").read_text()
    body = src[src.index("async def amain"):src.index("\ndef main()")]
    loop = body[body.index("for i, cell in enumerate(cells, 1):"):]
    assert loop.index("await aaf_before_launch(a.host, aaf_log, traced, name)") < loop.index("subprocess.run(argv")
    assert loop.index("subprocess.run(argv") < loop.index("await aaf_judge_launch(a.host, aaf_log, traced, outdir, name,")
    pre = src[src.index("async def aaf_before_launch"):src.index("async def aaf_judge_launch")]
    assert "await delete_file(ip, aaf_log)" in pre and "return f\"{aaf_log} could not be deleted before {tag}" in pre
    judge = src[src.index("async def aaf_judge_launch"):src.index("async def glide_class_key")]
    assert judge.index("await probe_file(ip, aaf_log)") < judge.index('if state == "unknown":') \
        < judge.index("aaf_cell_verdict(")
    assert "aaf_stops_round(verdict, bool(data), ran)" in judge
    stops = src[src.index("def aaf_stops_round"):src.index("# ----", src.index("def aaf_stops_round"))]
    assert 'verdict["board_changed"] or verdict["failures"] or (not logged and ran)' in stops
    fetch = src[src.index("async def probe_file"):src.index("async def delete_file")]
    assert 'f"DOWNLOAD {path}"' in fetch and "type " not in fetch
    assert 'rec["aaf_never_active"] = True' in body
    assert 'rec["aaf_cells_failed"] = failed' in body and "failed = aaf_failed_launches(rec)" in body
    # the shots' environment: the --aaf switches first, then shots_env_plan's (--shots-env and the
    # cells' carried Glide-key switches; the merge with panel 2.4.2's shots, test_the_merged_...)
    assert "shots_env = shots_round_env(aaf_env, plan_env)" in body
    assert body.index("shots_env = shots_round_env(aaf_env, plan_env)") < body.index("reboot(a.host)")
    shots = body[body.index("elif not a.no_shots and aaf:"):]
    assert "shots_argv(a, cfg, shot_dir, shots_env, games=g, res=res_)" in shots
    assert shots.index("await aaf_before_launch(a.host, aaf_log, traced, tag)") < \
        shots.index("subprocess.run(argv") < shots.index("await aaf_judge_launch(a.host, aaf_log, traced, outdir, tag,")
    # the preflight reads the leftovers - and which keys it could not read -
    # before anything is armed, and refuses on either
    assert body.index("aaf_reads = await read_aaf(a.host, class_key)") < \
        body.index('await set_dword(a.host, DIAG, "SliAA", 1)')
    # (the 094g integration adds the stored overlay/CPU switches the same reads find - `stored`)
    assert "probs = preflight_problems(diag, await procs(a.host), leftovers, unread, stored)" in body
    assert body.index("stored = stored_glide_switches(aaf_reads)") < body.index("probs = preflight_problems(")
    # a log that could not be READ stops the round, before any verdict is made of it
    unk = judge.index('if state == "unknown":')
    assert "return (" in judge[unk:judge.index("aaf_cell_verdict(")] and "why)" in judge[unk:judge.index("aaf_cell_verdict(")]
    assert "if stop:" in loop and "return 8" in loop[loop.index("if stop:"):loop.index("d = await read_diag")]


# --- the Glide's own failure lines, and the close of EVERY filtered chip (094g final review) ---- #
# The verdict treated only "BOARD STATE CHANGED" as a write failure. A read-back MISMATCH that the
# rollback re-read clean (no banner; the open says "NOT active"), a close-time restore the chip did
# not take, a chip that no longer held the filter at the close and a failed resume all passed or
# merely failed the cell - and the round went on (the next cell is a new process repeating the same
# writes) and exited 0 when any other cell went ACTIVE. close_proof was a whole-log substring test:
# in qx_smooth chip 1's "ok (stock scaler)" covered chip 3's failed restore. The logs below are
# the Quincunx track's own round B/C cells, measured on .124, edited with the DLL's own strings.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import aaf_q4_logs as Q4  # noqa: E402

SHARP = {"FX_GLIDE_AA_FILTER": "qx_sharp"}
SMOOTH = {"FX_GLIDE_AA_FILTER": "qx_smooth"}


def test_the_real_q4_logs_pass_and_name_every_filtered_chip(rnd):
    for text, aaf, chips in ((Q4.Q4_SHARP_800x32, SHARP, {1}), (Q4.Q4_SMOOTH_800x32, SMOOTH, {1, 3})):
        v = rnd.aaf_cell_verdict(text, aaf, 7)
        assert v["ok"] and v["close_proof"] and v["failures"] == [] and not v["board_changed"], v
        assert rnd.aaf_close_proof(text) == (chips, chips, chips)
        assert not rnd.aaf_stops_round(v, True, True)
        assert not any(rnd.AAF_FAIL_RE.search(ln) for ln in text.split("\r\n")), "no false failure"


@pytest.mark.parametrize("case,text,aaf,first", [
    ("smooth: chip 3's close restore did not read back",
     lambda: Q4.with_close_restore_mismatch(Q4.Q4_SMOOTH_800x32, 3), SMOOTH,
     "close: chip3 feeder -> chip 2 restored, read back"),
    ("smooth: chip 3 no longer held the filter at the close",
     lambda: Q4.with_close_not_the_filter(Q4.Q4_SMOOTH_800x32, 3), SMOOTH,
     "close: chip3 feeder -> chip 2 before the restore"),
    ("sharp: chip 1's close restore did not read back",
     lambda: Q4.with_close_restore_mismatch(Q4.Q4_SHARP_800x32, 1), SHARP,
     "close: chip1 feeder -> chip 0 restored, read back"),
    ("sharp: a resume failed", lambda: Q4.with_resume_failed(Q4.Q4_SHARP_800x32), SHARP, "resume: FAILED"),
    ("sharp: the open's write leaked, the rollback read clean (no banner)",
     lambda: Q4.with_rollback_at_the_open(Q4.Q4_SHARP_800x32), SHARP, "open: chip3 feeder -> chip 2 point"),
    ("smooth: the open rolled back (no banner)",
     lambda: Q4.with_rollback_at_the_open(Q4.Q4_SMOOTH_800x32), SMOOTH, "open: read-back MISMATCH"),
])
def test_a_register_failure_the_glide_logged_fails_the_cell_and_stops_the_round(rnd, case, text, aaf, first):
    log = text()
    v = rnd.aaf_cell_verdict(log, aaf, 7)
    assert not v["ok"] and not v["board_changed"], (case, v)
    assert v["failures"] and v["failures"][0].startswith(first), (case, v["failures"])
    assert "register failure" in v["why"] and "did not close Glide" not in v["why"], (case, v["why"])
    assert rnd.aaf_stops_round(v, True, True) and rnd.aaf_stops_round(v, True, False), case
    if "rolled back" in case or "rollback" in case:
        assert any(" NOT active - rolled back to the stock merge" in f for f in v["failures"]), v["failures"]


def test_the_close_must_prove_every_filtered_chip(rnd):
    """chip 1's close lines alone do not prove a qx_smooth cell (chips 1 and 3): the cell fails
    (not a register failure - the round goes on and fails at its end); with no close line at all
    (the game never closed Glide) the cell keeps its note, as before"""
    cut = Q4.drop_lines(Q4.Q4_SMOOTH_800x32, r"close: chip3 ")
    v = rnd.aaf_cell_verdict(cut, SMOOTH, 7)
    assert not v["ok"] and not v["close_proof"] and v["failures"] == [], v
    assert "close-time proof INCOMPLETE" in v["why"] and "[1, 3]" in v["why"] and "[1]" in v["why"], v["why"]
    assert not rnd.aaf_stops_round(v, True, True)
    v = rnd.aaf_cell_verdict(Q4.drop_lines(Q4.Q4_SHARP_800x32, r" close: "), SHARP, 7)
    assert v["ok"] and not v["close_proof"] and "NO close-time proof" in v["why"], v
    # a restore that says "ok (stock scaler)" outside the close (a rollback's) proves nothing
    roll = Q4.with_rollback_at_the_open(Q4.Q4_SHARP_800x32)
    assert "rollback: chip1" in roll and rnd.aaf_close_proof(roll)[2] == set()


def test_every_failure_line_the_glide_can_write_is_caught(rnd):
    """the failure strings in the fork's own h5aafilter.h / hwcaaf.c (the integration clone when
    there is one) each match AAF_FAIL_RE; the success strings do not"""
    clone = next((c for c in (REPO / "voodoo-cleanroom/build/retro3dfx-glide",
                              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide"))
                  if (c / "glide3x/h5/minihwc/h5aafilter.h").is_file()), None)
    if clone is None:
        pytest.skip("no retro3dfx-glide clone carries h5aafilter.h - the DLL's strings were NOT read")
    src = ((clone / "glide3x/h5/minihwc/h5aafilter.h").read_text(encoding="latin-1") +
           (clone / "glide3x/h5/minihwc/hwcaaf.c").read_text(encoding="latin-1"))
    for s in ("MISMATCH - the chip did not take the restore", "read-back MISMATCH - rolling every filtered",
              "CHANGED - a write reached a chip it was not for", "NOT what the open wrote",
              "resume: FAILED - the filter stays off", "the filtered chips were NOT restored",
              '"open: %s NOT active - %s"', 'good ? "ok" : "MISMATCH"'):
        assert s in src, f"the DLL no longer writes {s!r} - re-read AAF_FAIL_RE against it"
    for line in ("open: chip1 feeder -> chip 0 BILINEAR wrote ... | read back ... -> MISMATCH",
                 "close: chip3 feeder -> chip 2 restored, read back ... -> MISMATCH - the chip did not take "
                 "the restore", "open: read-back MISMATCH - rolling every filtered chip back",
                 "open: chip2 analog pair (DAC) point (not written) read back ... -> CHANGED - a write reached "
                 "a chip it was not for", "close: chip1 feeder -> chip 0 before the restore ... -> NOT what the "
                 "open wrote", "resume: FAILED - the filter stays off for the rest of this open",
                 "open: Q4 sharper (4 chips, cfg 7, chip 1 filtered) NOT active - rolled back to the stock merge",
                 "close: the board never went idle - the filtered chips were NOT restored. The kernel's next"):
        assert rnd.AAF_FAIL_RE.search(line), line
    for line in ("open: chip1 feeder -> chip 0 BILINEAR wrote ... | read back ... -> ok",
                 "close: chip1 feeder -> chip 0 restored, read back ... -> ok (stock scaler)",
                 "close: chip1 feeder -> chip 0 before the restore ... -> still the resolve filter",
                 "open: chip0 master (DAC, analog pair) point (not written) read back ... -> unchanged",
                 "resume: REFUSED - a chip changed; nothing written, the filter stays off for the rest",
                 "open: ACTIVE Q4 smoother (4 chips, cfg 7, chips 1 and 3 filtered) (10 register writes)"):
        assert not rnd.AAF_FAIL_RE.search(line), line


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


# --------------------------------------------------------------------------- #
# Panel 2.4.2 (review of panel 2.4.1, the MAJOR finding): the round's shots must
# picture what its cells measured. Every v56k_bench / v56k_shots launch BLANKS the
# panel's gated Glide-key names (v56k_bench.GLIDE_KEY_PINS), and the shots took only
# --shots-env - never a cell's --env. A Quincunx round armed as the plan said (the
# cells' extra args ["--env", "FX_GLIDE_AA_FILTER=qx_sharp"]) measured the filter in
# its cells - C:\glideaa.log "open: ACTIVE" - and photographed STOCK 4x: shots equal
# to round A, read as "Quincunx changes nothing visible".
# --------------------------------------------------------------------------- #

QX = ["--env", "FX_GLIDE_AA_FILTER=qx_sharp"]


def _qcells(*extras):
    names = ["q3_warm", "q3_640x32", "q3_1024x32", "q3_1280x32"]
    return [(names[i], "quake3:retrogl", "1024x768", 32, ["--cvar", "r_ext_compressed_textures=0"] + list(x))
            for i, x in enumerate(extras)]


def test_a_cells_glide_key_switch_reaches_the_rounds_shots(rnd, tmp_path):
    from types import SimpleNamespace
    bench = sys.modules.get("v56k_bench") or _load("v56k_bench")
    assert rnd.GLIDE_KEY_PINS is bench.GLIDE_KEY_PINS or rnd.GLIDE_KEY_PINS == bench.GLIDE_KEY_PINS
    cells = _qcells(QX, QX, QX)
    env, carried, problems, unc = rnd.shots_env_plan(cells, [])
    assert env == carried == {"FX_GLIDE_AA_FILTER": "qx_sharp"} and not problems and not unc
    a = SimpleNamespace(host="192.0.2.1", shots_games=None, shots_res=None)
    argv = rnd.shots_argv(a, 7, tmp_path / "shots", env)
    i = argv.index("--env")
    assert argv[i + 1] == "FX_GLIDE_AA_FILTER=qx_sharp", argv
    assert argv[argv.index("--configs") + 1] == "7" and "--no-reboot" in argv
    # ...and v56k_shots puts it in the capture's launch over the pin (env.update(a.env))
    sh = _load("v56k_shots")
    launch = sh.bench.bench_env(7)
    assert launch["FX_GLIDE_AA_FILTER"] == " ", "the pin is gone - re-read the shots' launch"
    launch.update(dict(e.split("=", 1) for e in argv[i + 1:i + 2]))
    assert launch["FX_GLIDE_AA_FILTER"] == "qx_sharp"
    # --shots-env still reaches the shots, and is the operator's word over a carried value
    env, carried, problems, _ = rnd.shots_env_plan(cells, ["FX_GLIDE_AA_FILTER=qx_smooth",
                                                           "RETRO_GLIDE_AA_LFB_READ=1"])
    assert env == {"FX_GLIDE_AA_FILTER": "qx_smooth", "RETRO_GLIDE_AA_LFB_READ": "1"} and not carried
    argv = rnd.shots_argv(a, 7, tmp_path / "shots", env)
    assert [argv[k + 1] for k, x in enumerate(argv) if x == "--env"] == \
        ["FX_GLIDE_AA_FILTER=qx_smooth", "RETRO_GLIDE_AA_LFB_READ=1"]
    # every name the bench pins is carried, the OSD's too
    for name in bench.GLIDE_KEY_PINS:
        env, carried, problems, _ = rnd.shots_env_plan(_qcells(["--env", f"{name}=1"]) * 2, [])
        assert carried == {name: "1"} and not problems, name


def test_cells_that_disagree_on_a_glide_key_switch_stop_the_round_before_its_reboot(rnd, tmp_path):
    from types import SimpleNamespace
    # the warm-up without the filter, the cells with it: two pictures, one set of shots
    cells = _qcells([], QX, QX)
    env, carried, problems, _ = rnd.shots_env_plan(cells, [])
    assert len(problems) == 1 and "FX_GLIDE_AA_FILTER" in problems[0] and not carried
    assert "q3_warm" in problems[0] and "q3_640x32" in problems[0] and "--shots-env" in problems[0]
    # two values
    _, _, problems, _ = rnd.shots_env_plan(_qcells(QX, ["--env", "FX_GLIDE_AA_FILTER=qx_smooth"]), [])
    assert problems
    # --shots-env decides (a blank asks for the stock path)
    for say in ("FX_GLIDE_AA_FILTER=qx_sharp", "FX_GLIDE_AA_FILTER= "):
        env, carried, problems, _ = rnd.shots_env_plan(cells, [say])
        assert not problems and env["FX_GLIDE_AA_FILTER"] == say.split("=", 1)[1], say
    # a blank in a cell is the stock path - it agrees with a cell that does not name it
    env, carried, problems, _ = rnd.shots_env_plan(_qcells([], ["--env", "FX_GLIDE_AA_FILTER= "]), [])
    assert not problems and not carried and "FX_GLIDE_AA_FILTER" not in env
    # the round refuses BEFORE anything touches the box (no reboot, no connection):
    # dry run and real run alike, and says why in round.json
    import asyncio
    import json as _j
    cf = tmp_path / "cells.json"
    cf.write_text(_j.dumps([list(c) for c in cells]))
    base = dict(host="192.0.2.1", cfg=7, cells_file=str(cf), only=[], shots_env=[], no_shots=False,
                shots_games=None, shots_res=None, no_reboot=False, settle=0, cell_timeout=1,
                allow_suspect=False,
                # the --aaf options amain reads (off), as argparse sets them - the 094g round tool
                attended=False, filter_proven=False, no_trace=False, remove_aaf_leftovers=False)

    def boom(*a, **k):
        raise AssertionError("the round reached for the box")
    orig = (rnd.reboot, rnd.alive, rnd.cmd)
    rnd.reboot, rnd.alive, rnd.cmd = boom, boom, boom
    try:
        for dry in (True, False):
            out = tmp_path / f"r{int(dry)}"
            rc = asyncio.run(rnd.amain(SimpleNamespace(**base, outdir=str(out), dry_run=dry)))
            assert rc == 8, (dry, rc)
        rec = _j.loads((tmp_path / "r0" / "round.json").read_text())
        assert rec["stopped"].startswith("shots: the cells disagree on FX_GLIDE_AA_FILTER")
        # --no-shots: nothing to disagree about; the dry run plans it
        rc = asyncio.run(rnd.amain(SimpleNamespace(**{**base, "no_shots": True}, outdir=str(tmp_path / "r2"),
                                                   dry_run=True)))
        assert rc == 0
        rc = asyncio.run(rnd.amain(SimpleNamespace(**{**base, "shots_env": ["FX_GLIDE_AA_FILTER=qx_sharp"]},
                                                   outdir=str(tmp_path / "r3"), dry_run=True)))
        assert rc == 0
    finally:
        rnd.reboot, rnd.alive, rnd.cmd = orig


def test_the_rounds_existing_cell_files_still_plan_their_shots(rnd):
    """The pass-B files A/B RETROGL_COLOR16 and FX_GLIDE_SWAPPENDINGCOUNT across their
    cells: those never reached the shots and still do not (said in the log) - only the
    gated Glide-key names are carried or refused."""
    files = sorted((REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1215" /
                    "aa_rounds").glob("cells_*.json"))
    assert files
    seen = set()
    for f in files:
        env, carried, problems, unc = rnd.shots_env_plan(rnd.load_cells(f), [])
        assert not problems and not carried and env == {}, f.name
        seen |= set(unc)
    assert {"RETROGL_COLOR16", "FX_GLIDE_SWAPPENDINGCOUNT"} <= seen
    env, carried, problems, unc = rnd.shots_env_plan(rnd.DEFAULT_CELLS, [])
    assert env == {} and not carried and not problems and not unc


def test_a_not_applied_line_from_a_cell_or_the_shots_reaches_round_json(rnd):
    text = ("[12:00:01]   Glide settings in force ...\n"
            "[12:00:01]   !!! NOT APPLIED: FX_GLIDE_AA_FILTER is set (HKLM\\x=qx_sharp), but every "
            "launch blanks it (GLIDE_KEY_PINS) - these runs get the build's DEFAULT path.\r\n"
            "[12:00:02] !!! NOT CHECKED: no key Glide reads could be read\n"
            "[12:00:03]   !!! NOT APPLIED: FX_GLIDE_AA_FILTER is set (HKLM\\x=qx_sharp), but every "
            "launch blanks it (GLIDE_KEY_PINS) - these runs get the build's DEFAULT path.\n")
    got = rnd.not_applied(text)
    assert len(got) == 2 and got[0].startswith("!!! NOT APPLIED: FX_GLIDE_AA_FILTER")
    assert got[1] == "!!! NOT CHECKED: no key Glide reads could be read"
    assert rnd.not_applied("-> 123.4 fps") == [] and rnd.not_applied(None) == []
    src = (BENCH / "v56k_aa_round.py").read_text()
    body = src[src.index("async def amain"):]
    assert 'row["not_applied"] = na' in body and 'rec["shots"]["not_applied"] = na' in body
    assert "argv = shot_cmd" in body and "for e in a.shots_env:" not in body, \
        "the shots argv is built somewhere other than shots_argv() again"


def test_the_shots_and_the_repro_say_a_blanked_glide_key_value(shots):
    """The review: v56k_shots and v56k_repro_q3 build their launch from bench.bench_env()
    and took the blanks silently - v56k_bench's campaign was the only one to say
    "!!! NOT APPLIED". Both now say it (and NOT CHECKED when nothing could be read)."""
    import asyncio
    import json as _j
    hk = shots.bench.GLIDE_REG_PATH

    class Box:
        def __init__(self, vals, fail=False):
            self.vals, self.fail = vals, fail

        async def text(self, q):
            if self.fail:
                raise RuntimeError("no agent")
            root, path = q.split(" ", 2)[1:]
            path = path.strip('"')
            v = self.vals.get(f"{root}\\{path}")
            if v is None:
                raise RuntimeError("no such key")
            return _j.dumps({"values": [{"name": n, "type": "REG_SZ", "data": d} for n, d in v.items()]})

    env_m = "HKLM\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Environment"
    box = Box({f"HKLM\\{hk}": {"FX_GLIDE_AA_FILTER": "qx_sharp"}, env_m: {"Path": "C:\\x"},
               f"HKCU\\{hk}": {"FX_GLIDE_OSD": "fps"}})
    launch = shots.bench.bench_env("<per config>", {})
    got = asyncio.run(shots.glide_key_not_applied("192.0.2.1", launch, box=box))
    assert len(got) == 2 and all(x.startswith("!!! NOT APPLIED: ") for x in got), got
    assert "FX_GLIDE_AA_FILTER is set (HKLM\\" in got[0] and "FX_GLIDE_OSD is set (HKCU\\" in got[1]
    # armed by --env: not reported for that name
    launch2 = shots.bench.bench_env("<per config>", {"FX_GLIDE_AA_FILTER": "qx_sharp"})
    got = asyncio.run(shots.glide_key_not_applied("192.0.2.1", launch2, box=box))
    assert len(got) == 1 and "FX_GLIDE_OSD" in got[0]
    # nothing readable: NOT CHECKED, never silence
    for b in (Box({}, fail=True), Box({})):
        got = asyncio.run(shots.glide_key_not_applied("192.0.2.1", launch, box=b))
        assert len(got) == 1 and got[0].startswith("!!! NOT CHECKED: "), got
    # amain says it right after the launch environment, before the first capture
    src = (BENCH / "v56k_shots.py").read_text()
    body = src[src.index("async def amain"):]
    i = body.index('launch = bench.bench_env("<per config>", a.env)')
    j = body.index("for line in await glide_key_not_applied(a.host, launch):")
    assert i < j < body.index("for n, cfg in enumerate(a.configs, 1):")
    # v56k_repro_q3: read before the ring is armed, said before the launch
    rq = (BENCH / "v56k_repro_q3.py").read_text()
    body = rq[rq.index("async def main_async"):]
    assert body.index("gs = await collect_glide_settings(box)") < body.index("await v56k_diag.ring_start(")
    k = body.index("env = bench_env(cfg)")
    assert k < body.index("glide_key_values_blanked(gs, env)") < body.index("await t.prepare(box, w, h, a.depth, env)")
    assert "glide_settings_unread(gs)" in body and "!!! NOT APPLIED: {name} is set" in body


# --------------------------------------------------------------------------- #
# The 094g round tool merged with panel 2.4.2's shots (worktree-glide094 brought up
# to date with master, 2026-12-17). An --aaf round's switches reach every cell through
# bench_argv(env=...), never a cell's own --env, so shots_env_plan cannot see them:
# they lead the shots' environment and the plan's values (--shots-env, the cells'
# carried Glide-key switches) follow and win a name both give. A round that takes NO
# shots (an --aaf round without --aaf-shots) has no picture for its cells to disagree
# about, so it refuses nothing for them; with --aaf-shots it refuses as any round does.
# --------------------------------------------------------------------------- #

def test_the_merged_shots_env_leads_with_the_aaf_switches_and_the_plan_wins_a_name(rnd, tmp_path):
    from types import SimpleNamespace
    aaf_env = rnd.aaf_cell_env({"FX_GLIDE_AA_FILTER": "qx_sharp"}, 7)       # + the flushed trace
    assert "FX_GLIDE_TRACE=2" in aaf_env
    env = rnd.shots_round_env(aaf_env, {})
    assert env == {"FX_GLIDE_AA_FILTER": "qx_sharp", "FX_GLIDE_TRACE": "2",
                   "FX_GLIDE_TRACE_FILE": rnd.AAF_TRACE}, env
    # the operator's word (--shots-env, through the plan) wins the name both give
    plan, carried, problems, _ = rnd.shots_env_plan(_qcells([], []), ["FX_GLIDE_AA_FILTER= "])
    assert not problems and not carried
    env = rnd.shots_round_env(aaf_env, plan)
    assert env["FX_GLIDE_AA_FILTER"] == " " and env["FX_GLIDE_TRACE"] == "2"
    # ...and so does a switch every cell's own --env carries (it follows the --aaf switches
    # on each cell's command line too)
    plan, carried, problems, _ = rnd.shots_env_plan(_qcells(["--env", "FX_GLIDE_AA_FILTER=qx_smooth"]), [])
    assert carried == {"FX_GLIDE_AA_FILTER": "qx_smooth"} and not problems
    assert rnd.shots_round_env(aaf_env, plan)["FX_GLIDE_AA_FILTER"] == "qx_smooth"
    bench = sys.modules.get("v56k_bench") or _load("v56k_bench")
    cell = rnd.bench_argv(_qcells(["--env", "FX_GLIDE_AA_FILTER=qx_smooth"])[0], 7, "192.0.2.1", tmp_path,
                          env=aaf_env)
    assert [cell[k + 1] for k, x in enumerate(cell) if x == "--env" and
            cell[k + 1].startswith("FX_GLIDE_AA_FILTER=")][-1] == "FX_GLIDE_AA_FILTER=qx_smooth"
    assert bench.bench_env(7, {"FX_GLIDE_AA_FILTER": "qx_smooth"})["FX_GLIDE_AA_FILTER"] == "qx_smooth"
    # one --env per name, the --aaf-shots launch's one game and one resolution
    a = SimpleNamespace(host="192.0.2.1", shots_games=None, shots_res=None)
    argv = rnd.shots_argv(a, 7, tmp_path / "shots", env, games="quake3", res="640x480")
    envs = [argv[k + 1] for k, x in enumerate(argv) if x == "--env"]
    assert len(envs) == len({e.split("=", 1)[0] for e in envs}) and "FX_GLIDE_AA_FILTER= " in envs
    assert argv[argv.index("--games") + 1] == "quake3" and argv[argv.index("--res") + 1] == "640x480"
    # without an --aaf round the shots get exactly the plan's
    assert rnd.shots_round_env([], {"K": "v"}) == {"K": "v"}


def test_an_aaf_round_refuses_disagreeing_cells_only_when_it_takes_shots(rnd, tmp_path):
    import asyncio
    import json as _j
    from types import SimpleNamespace
    cells = _qcells([], ["--env", "FX_GLIDE_OSD=fps"], ["--env", "FX_GLIDE_OSD=fps"])
    cf = tmp_path / "cells.json"
    cf.write_text(_j.dumps([list(c) for c in cells]))
    base = dict(host="192.0.2.1", cfg=7, cells_file=str(cf), only=[], shots_env=[], no_shots=False,
                shots_games=None, shots_res=None, no_reboot=False, settle=0, cell_timeout=1,
                allow_suspect=False, attended=True, filter_proven=False, no_trace=False,
                remove_aaf_leftovers=False, aaf_map={"FX_GLIDE_AA_FILTER": "qx_sharp"})

    def boom(*a, **k):
        raise AssertionError("the round reached for the box")
    orig = (rnd.reboot, rnd.alive, rnd.cmd)
    rnd.reboot, rnd.alive, rnd.cmd = boom, boom, boom
    try:
        # no --aaf-shots: the round takes no shots, so the dry run plans it (exit 0, not 8)
        rc = asyncio.run(rnd.amain(SimpleNamespace(**base, aaf_shots=False, outdir=str(tmp_path / "a"),
                                                   dry_run=True)))
        assert rc == 0, rc
        # --aaf-shots: the captures would picture one of two cell states - refused before the reboot
        rc = asyncio.run(rnd.amain(SimpleNamespace(**base, aaf_shots=True, outdir=str(tmp_path / "b"),
                                                   dry_run=False)))
        assert rc == 8, rc
        rec = _j.loads((tmp_path / "b" / "round.json").read_text())
        assert rec["stopped"].startswith("shots: the cells disagree on FX_GLIDE_OSD"), rec["stopped"]
        assert rec["aaf"] == {"FX_GLIDE_AA_FILTER": "qx_sharp"} and rec["cells"] == []
    finally:
        rnd.reboot, rnd.alive, rnd.cmd = orig


# --- the round keeps retro-autodeploy off its box (2026-12-19) -----------------------------
# autodeploy answered three new library titles with a GAMESYNC on .124 at 20:45, inside a DOOM 3
# round whose own reboot had just brought the box back; two cells ran during it, unsaid.

def _hold_round_args(tmp_path, **kw):
    from types import SimpleNamespace
    import json as _j
    cf = tmp_path / "cells.json"
    cf.write_text(_j.dumps([["q3_warm", "quake3:retrogl", "1024x768", 32, []]]))
    base = dict(host="192.0.2.7", cfg=5, cells_file=str(cf), only=[], shots_env=[], no_shots=True,
                shots_games=None, shots_res=None, no_reboot=False, settle=0, cell_timeout=60,
                allow_suspect=False, attended=False, filter_proven=False, no_trace=False,
                remove_aaf_leftovers=False, dry_run=False, outdir=str(tmp_path / "round"))
    base.update(kw)
    return SimpleNamespace(**base)


def test_the_round_holds_its_box_from_before_the_reboot_and_releases_it_however_it_ends(rnd, tmp_path, monkeypatch):
    import asyncio
    import json as _j
    monkeypatch.setattr(rnd.deployhold, "HOLD_DIR", str(tmp_path / "holds"))
    seen = {}

    def reboot(ip):
        seen["hold"] = rnd.deployhold.read(ip)[0]
        return False, "refused for the test"
    monkeypatch.setattr(rnd, "reboot", reboot)
    rc = asyncio.run(rnd.amain(_hold_round_args(tmp_path)))
    assert rc == 2                                        # safe-reboot refused: the round stopped there
    assert seen["hold"] and seen["hold"]["by"] == rnd.HOLDER       # held BEFORE the reboot
    assert rnd.deployhold.read("192.0.2.7") == (None, "no hold")   # and released on that early exit
    rec = _j.loads((tmp_path / "round" / "round.json").read_text())
    assert rec["autodeploy_hold"].startswith("held until ")
    # a dry run neither holds nor releases
    monkeypatch.setattr(rnd, "reboot", lambda ip: (_ for _ in ()).throw(AssertionError("dry run rebooted")))
    assert asyncio.run(rnd.amain(_hold_round_args(tmp_path, dry_run=True, outdir=str(tmp_path / "dry")))) == 0
    assert rnd.deployhold.read("192.0.2.7") == (None, "no hold")


def test_another_jobs_hold_is_kept_and_never_released_by_the_round(rnd, tmp_path, monkeypatch):
    import asyncio
    import json as _j
    monkeypatch.setattr(rnd.deployhold, "HOLD_DIR", str(tmp_path / "holds"))
    rnd.deployhold.hold("192.0.2.7", 60, by="an operator", why="installing a driver")
    monkeypatch.setattr(rnd, "reboot", lambda ip: (False, "refused for the test"))
    assert asyncio.run(rnd.amain(_hold_round_args(tmp_path))) == 2
    held = rnd.deployhold.read("192.0.2.7")[0]
    assert held and held["by"] == "an operator"            # neither overwritten nor released
    rec = _j.loads((tmp_path / "round" / "round.json").read_text())
    assert rec["autodeploy_hold"].startswith("held by an operator until ")


def test_a_hold_that_cannot_be_written_is_said_and_the_round_goes_on(rnd, tmp_path, monkeypatch):
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("x")                                 # a FILE where the hold directory goes
    monkeypatch.setattr(rnd.deployhold, "HOLD_DIR", str(blocker / "holds"))
    rec = {}
    assert rnd.hold_box(_hold_round_args(tmp_path), rec, 30) is False
    assert rec["autodeploy_hold"].startswith("NOT HELD: ")


def test_a_running_gamesync_is_waited_for_and_one_that_never_ends_stops_the_round(rnd, monkeypatch):
    import asyncio
    seq = [{"state": "copying", "current_title": "Crysis"}, {"state": "sizing"},
           {"state": "done", "elapsed_s": 700, "files_written": 8}]

    async def state(ip):
        return dict(seq.pop(0)) if len(seq) > 1 else dict(seq[0])
    monkeypatch.setattr(rnd, "gamesync_state", state)
    got = asyncio.run(rnd.gamesync_wait("192.0.2.7", 60, poll=0))
    assert got["state"] == "done" and got["files_written"] == 8
    seq[:] = [{"state": "copying", "current_title": "Crysis"}]
    got = asyncio.run(rnd.gamesync_wait("192.0.2.7", 0, poll=0))
    assert got["state"] == "copying"                        # still busy after the wait: the caller stops
    src = (REPO / "scripts" / "benchmarks" / "v56k_aa_round.py").read_text()
    body = src[src.index("async def _amain"):src.index("\ndef main()")]
    assert body.index("hold_box(a, rec, HOLD_FIRST_MIN)") < body.index("ok, out = reboot(a.host)")
    assert body.index("await gamesync_wait(") < body.index("class_key = await glide_class_key(a.host)")
    assert "return 11" in body
    # refreshed before every cell and every shots launch
    cell = body[body.index("for i, cell in enumerate(cells, 1):"):]
    assert cell.index("hold_box(a, rec, max(HOLD_FIRST_MIN, a.cell_timeout / 60.0 + 15))") < \
        cell.index("r = subprocess.run(argv, capture_output=True, text=True, timeout=a.cell_timeout, cwd=str(REPO))")
    assert body.count("hold_box(a, rec, max(HOLD_FIRST_MIN") == 3
