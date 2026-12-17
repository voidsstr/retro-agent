"""v56k_aa_round.py - one unattended AA round per clean boot on the V5 6000,
and the v56k_shots.py changes it relies on.

The user authorised unattended AA on 2026-12-15 because the round restarts the
box the right way first. These pin that "right way": the configs that may run,
the arming and the refusals, the order (fill before read-back), and that the
screenshots are lossless, from OUR ICD, and never force-kill a Glide game.
"""
import importlib.util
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
                allow_suspect=False)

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
