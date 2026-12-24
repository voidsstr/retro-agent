"""voodoo-cleanroom/voodoo2/tools/bootproof.py (clean-room lane, Voodoo 2, .243): "one clean boot"
for a batch run without --reboot (the review of 2026-12-23, finding B). No hardware.

gate.py and tools/inertjudge.py passed "one clean boot" only for a v2batch.py --reboot batch, so on
a night with no reboot every verdict failed by construction. The boot .243 is in is clean for ONE
batch - the first that runs Glide in it - and that is now proven from two tools/box243.py reads,
one before the batch (the boot PROVEN Glide-free) and one after it (the same boot, and every Glide
LAUNCH in it the batch's own). What is pinned:
- the real box243.py records (read from a fake agent) carry what bootproof needs, and a batch
  between a PROVEN read and an after read with only its own launches passes, in gate.py and
  inertjudge.py too;
- each way it can be wrong fails it, and says so: a DISPROVEN, UNPROVEN or STOP read, a check
  without --require-boot-proven, another box, a read on the wrong side of the batch or too far from
  it, another boot (its start or its uptime), a Glide launch that is not the batch's, one RUN.BAT
  launch too many or too few, a cell that does not say whether it launched, a log that lost the
  boot's start;
- without the reads, a batch run without --reboot still FAILS "one clean boot", and a --reboot
  batch still passes it.
"""
import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "voodoo-cleanroom" / "voodoo2"
HERE = Path(__file__).resolve().parent


def load(name, path):
    sys.path.insert(0, str(V2))
    sys.path.insert(0, str(V2 / "tools"))
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def bp():
    return load("bootproof_t", V2 / "tools" / "bootproof.py")


@pytest.fixture(scope="module")
def fakes():
    """tests/python/test_v2_box243.py's fake .243 agent and its runner (box243.main)"""
    return load("box243_fakes_t", HERE / "test_v2_box243.py")


RUN = 'CMD: "LAUNCH C:\\WINDOWS\\COMMAND.COM /E:4096 /C C:\\V2\\RUN.BAT" (51 bytes)'
DESK = 'CMD: "LAUNCH E:\\GAMES\\Quake2Win9x\\DESKFIX9.EXE" (40 bytes)'
QUIT = ['CMD: "UIKEY TEXT:quit" (15 bytes)', 'CMD: "UIKEY RETURN" (12 bytes)']   # v2run.quit_game
WINTEXT = 'CMD: "LAUNCH C:\\RETRO_AGENT\\WINTEXT9.EXE" (34 bytes)'               # cleared by box243


def cmd_lines(n_run, n_desk=None, extra=()):
    """what the agent logs for n v2run.py runs: the RUN.BAT launch, the console quit, DESKFIX9"""
    out = []
    for i in range(n_run):
        out.append("[22:%02d:00][MAIN ] [0] %s" % (20 + i % 30, RUN))
        out += ["[22:%02d:10][MAIN ] [0] %s" % (20 + i % 30, q) for q in QUIT]
        if n_desk is None or i < n_desk:
            out.append("[22:%02d:30][MAIN ] [0] %s" % (20 + i % 30, DESK))
    return out + ["[22:59:00][MAIN ] [0] %s" % x for x in extra]


def batch_between(before, after, n=3, launched=True, host="192.168.1.243", port=9898):
    """a batch whose n cells ran between the two reads (as gate.load_batch gives it)"""
    t0, t1 = before["t_end"], after["t"]
    step = (t1 - t0) / (2 * n + 2)
    cells = []
    for i in range(n):
        res = {"launched": True} if launched is True else ({} if launched is None else {"launched": launched})
        cells.append({"row": {"label": "c%d" % i, "start": t0 + step * (2 * i + 1), "end": t0 + step * (2 * i + 2)},
                      "res": res, "mglx_log": None})
    return {"summary": {"host": host, "port": port, "reboot": False,
                        "box_initial": {"game_dir": "E:\\GAMES\\Quake2Win9x"}},
            "plan": {}, "batch_log": "batch x\n", "cells": cells}


@pytest.fixture
def reads(fakes, tmp_path):
    """the real box243.py records either side of a three-cell batch: pre, check
    --require-boot-proven (BEFORE) and check (AFTER, its log with the batch's own launches)"""
    F = fakes
    base = F.pre_json(tmp_path)
    rc, before = F.run(tmp_path, F.Fake(), "check",
                       extra=["--base", str(base), "--require-boot-proven", "--label", "before_mglx_gate"])
    assert rc == 0 and before["stop"] == [], before["stop"]
    after_fake = F.Fake(log0=F.lines(F.THIS_BOOT, cmd_lines(3)), uptime=F.UPTIME + 600,
                        log_mtime="2026-12-23 22:20:00")
    rc, after = F.run(tmp_path, after_fake, "check", extra=["--base", str(base), "--label", "after_mglx_gate"])
    assert rc == 0 and after["stop"] == [], after["stop"]
    after["t"] = before["t_end"] + 600.0          # the batch took ten minutes on the host's clock
    after["t_end"] = after["t"] + 30
    return before, after


def test_box243_records_say_what_they_are_and_when(reads):
    before, after = reads
    assert (before["what"], before["label"], before["require_boot_proven"]) == ("check", "before_mglx_gate", True)
    assert (after["what"], after["label"], after["require_boot_proven"]) == ("check", "after_mglx_gate", False)
    assert before["t"] <= before["t_end"] and before["base"].endswith("base.json")
    assert before["boot"]["verdict"] == "PROVEN" and after["boot"]["verdict"] == "DISPROVEN"
    assert before["boot"]["boot_began"] == after["boot"]["boot_began"] == "2026-12-23 19:42:00"


def test_the_first_glide_batch_of_a_proven_boot_passes(bp, reads):
    before, after = reads
    v = bp.judge(batch_between(before, after), before, after)
    assert v["ok"] is True, v["problems"]
    assert (v["launched"], v["run_launches"], v["glide_launches"]) == (3, 3, 6)
    assert "boot PROVEN Glide-free by before_mglx_gate" in v["detail"]
    ok, detail = bp.clean_boot(batch_between(before, after), (before, after))
    assert ok and detail.startswith("a proven boot, not a reboot: ")


def test_without_the_reads_a_batch_without_reboot_still_fails_and_a_reboot_still_passes(bp, reads):
    before, after = reads
    b = batch_between(before, after)
    ok, detail = bp.clean_boot(b)
    assert not ok and "no boot proof was given" in detail
    b["summary"]["reboot"] = True
    assert bp.clean_boot(b) == (True, "v2batch.py --reboot")
    b["summary"]["reboot"] = False
    b["batch_log"] = "safe-reboot ...\n"
    assert bp.clean_boot(b) == (True, "batch.log names safe-reboot")


def bad(bp, before, after, batch=None, n=3, **kw):
    v = bp.judge(batch or batch_between(before, after, n=n, **kw), before, after)
    assert v["ok"] is False
    return "; ".join(v["problems"])


def test_each_way_the_proof_is_wrong_fails_it(bp, reads):
    before, after = reads
    B, A = copy.deepcopy(before), copy.deepcopy(after)

    def b(**kw):
        x = copy.deepcopy(B)
        for k, v in kw.items():
            x[k] = v
        return x

    def a(**kw):
        x = copy.deepcopy(A)
        for k, v in kw.items():
            x[k] = v
        return x

    def boot(rec, **kw):
        rec = copy.deepcopy(rec)
        rec["boot"].update(kw)
        return rec

    cases = [
        (boot(B, verdict="DISPROVEN", why="1 Glide LAUNCH(es)"), A, "the boot was DISPROVEN before the batch"),
        (boot(B, verdict="UNPROVEN", why="no line"), A, "the boot was UNPROVEN before the batch"),
        (b(stop=["dialog 'x' (pid 1) is up - nothing closed"]), A, "the read before said STOP: dialog"),
        (b(stop=None), A, "the read before said STOP: no stop list"),
        (b(require_boot_proven=False), A, "a check without --require-boot-proven"),
        (b(what=None), A, "not a box243.py pre or check record"),
        (B, a(what="pre"), "the read after is not a box243.py check record"),
        (B, a(stop=["a new window 'MS-DOS Prompt'"]), "the read after said STOP: a new window"),
        (b(host="192.168.1.124"), A, "the read before is of 192.168.1.124:9898"),
        (B, a(port=9897), "the read after is of 192.168.1.243:9897"),
        (B, a(hostname="DELL2-PC"), "the box answered as 'N5R5L9' before and 'DELL2-PC' after"),
        (b(t=None), A, "a read carries no read time"),
        (B, a(t=None), "a read carries no read time"),
        (boot(B, boot_began="2026-12-23 20:30:00"), A, "not the same boot"),
        (boot(B, boot_began=None), A, "a boot start cannot be read"),
        (B, a(uptime_s=B["uptime_s"] + 30), "the uptime grew 30 s while"),
        (B, a(uptime_s="x"), "an uptime cannot be read"),
        (B, boot(A, glide_commands=None, why="no 'boot:   AGENTRUN.BAT starting' line"),
         "cannot list this boot's Glide launches: no 'boot:"),
    ]
    for before_, after_, want in cases:
        assert want in bad(bp, before_, after_, batch=batch_between(B, A)), want


def test_reads_on_the_wrong_side_of_the_batch_or_too_far_from_it_fail(bp, reads):
    before, after = reads
    batch = batch_between(before, after)
    first, last = batch["cells"][0]["row"]["start"], batch["cells"][-1]["row"]["end"]
    late = dict(before, t_end=first + 5)
    assert "the read before ended +5 s from the first cell's start" in bad(bp, late, after, batch=batch)
    early = dict(before, t=first - 2000, t_end=first - bp.MAX_GAP_S - 1)
    assert "at most %d s before" % bp.MAX_GAP_S in bad(bp, early, after, batch=batch)
    soon = dict(after, t=last - 5)
    assert "the read after began -5 s from the last cell's end" in bad(bp, before, soon, batch=batch)
    gone = dict(after, t=last + bp.MAX_GAP_S + 1, uptime_s=after["uptime_s"] + 2000)
    assert "at most %d s after" % bp.MAX_GAP_S in bad(bp, before, gone, batch=batch)
    nocell = copy.deepcopy(batch)
    nocell["cells"][1]["row"]["end"] = None
    assert "no cell times" in bad(bp, before, after, batch=nocell)


def test_only_the_batchs_own_glide_launches_may_be_in_the_boot(bp, fakes, reads):
    before, after = reads

    def with_log(cmds):
        x = copy.deepcopy(after)
        x["boot"]["glide_commands"] = cmds
        return x
    run = "LAUNCH C:\\WINDOWS\\COMMAND.COM /E:4096 /C C:\\V2\\RUN.BAT"
    desk = "LAUNCH E:\\GAMES\\Quake2Win9x\\DESKFIX9.EXE"
    own = [run, desk] * 3
    assert bp.judge(batch_between(before, after), before, with_log(own + ["LAUNCH C:\\RETRO_AGENT\\GLRESET9.EXE"]),
                    )["ok"] is True                                     # glreset9x is the job's
    for cmds, want in (
            (own + ['LAUNCH "E:\\GAMES\\Quake2Win9x\\quake2.exe" +set vid_ref gl'], "not the batch's: LAUNCH \"E:"),
            (own + ["LAUNCH C:\\BENCH\\Q2.BAT"], "not the batch's: LAUNCH C:\\BENCH"),
            (own + ["LAUNCH D:\\Q2\\DESKFIX9.EXE"], "not the batch's: LAUNCH D:\\Q2\\DESKFIX9.EXE"),
            (own + [run], "4 RUN.BAT launch(es) in this boot, the batch's cells launched 3"),
            ([run, desk] * 2, "2 RUN.BAT launch(es) in this boot, the batch's cells launched 3")):
        assert want in bad(bp, before, with_log(cmds)), want
    # a cell that does not say whether it launched (a v2run.py from before 2026-12-23)
    assert "cells without results.json \"launched\"" in bad(bp, before, after, launched=None)
    # the other commands that can start a program: only v2run's own
    assert after["boot"]["uncleared_commands"] == ["UIKEY TEXT:quit", "UIKEY RETURN"] * 3

    def unclear(cmds):
        x = copy.deepcopy(after)
        x["boot"]["uncleared_commands"] = cmds
        return x
    assert bp.judge(batch_between(before, after), before, unclear(["UIKEY TILDE", "UIKEY TEXT:quit"]))["ok"]
    for cmds, want in ((["EXECW 60 C:\\BENCH\\Q2.BAT"], "not one v2run.py sends: EXECW 60"),
                       (["UIKEY TEXT:map q2dm1"], "not one v2run.py sends: UIKEY TEXT:map q2dm1"),
                       (["CLICKSHOT 30 700 dbl"], "not one v2run.py sends: CLICKSHOT"),
                       (["UICLICK 40 40"], "1 UICLICK(s) in this boot, and the batch closed 0 fault dialog(s)")):
        assert want in bad(bp, before, unclear(cmds)), cmds
    b3 = batch_between(before, after)
    b3["cells"][1]["res"]["fault_close"] = {"title": "Quake2", "closed_with": "its Close button"}
    assert bp.judge(b3, before, unclear(["UICLICK 200 300", "UICLICK 250 330"]))["ok"]
    assert "3 UICLICK(s)" in "; ".join(bp.judge(b3, before, unclear(["UICLICK 1 1"] * 3))["problems"])
    assert "cannot list this boot's other program-starting commands" in bad(bp, before, unclear(None))
    # a cell that did not launch: then only two RUN.BAT lines may be there
    b2 = batch_between(before, after)
    b2["cells"][2]["res"]["launched"] = False
    assert "3 RUN.BAT launch(es) in this boot, the batch's cells launched 2" in "; ".join(
        bp.judge(b2, before, after)["problems"])


def test_a_batch_run_after_another_glide_batch_in_the_same_boot_fails(bp, fakes, tmp_path):
    """the second batch of the night: its BEFORE read is DISPROVEN, and its AFTER log has the
    first batch's launches too"""
    F = fakes
    base = F.pre_json(tmp_path)
    log = F.lines(F.THIS_BOOT, cmd_lines(20))
    rc, before = F.run(tmp_path, F.Fake(log0=log), "check",
                       extra=["--base", str(base), "--require-boot-proven", "--label", "before_mglx_shot"])
    assert rc == 1 and before["boot"]["verdict"] == "DISPROVEN"
    rc, after = F.run(tmp_path, F.Fake(log0=F.lines(F.THIS_BOOT, cmd_lines(41))), "check",
                      extra=["--base", str(base), "--label", "after_mglx_shot"])
    after["t"] = before["t_end"] + 600.0
    why = bad(bp, before, after, n=21)
    assert "the boot was DISPROVEN before the batch" in why and "the read before said STOP" in why
    assert "41 RUN.BAT launch(es) in this boot, the batch's cells launched 21" in why


def test_a_restart_between_the_reads_is_another_boot(bp, fakes, reads, tmp_path):
    before, after = reads
    later = copy.deepcopy(after)
    later["uptime_s"] = 400                    # it came back up 400 s before the read
    later["boot"]["boot_began"] = "2026-12-23 22:13:20"
    why = bad(bp, before, later)
    assert "not the same boot" in why and "the box restarted" in why


# ---- gate.py and inertjudge.py take it ------------------------------------------------------------

def proven_batch_dir(tmp_path, gmod, cells, before, after):
    """test_v2_gate's synthetic batch, run without --reboot, its cells between the two reads"""
    G = load("gate_tests_t", HERE / "test_v2_gate.py")
    bdir = G.write_batch(tmp_path, cells, reboot=False)
    summ = json.loads((bdir / "summary.json").read_text())
    t0, t1 = before["t_end"], after["t"]
    step = (t1 - t0) / (2 * len(summ["cells"]) + 2)
    for i, row in enumerate(summ["cells"]):
        row["start"], row["end"] = t0 + step * (2 * i + 1), t0 + step * (2 * i + 2)
        res = json.loads((Path(row["run"]) / "results.json").read_text())
        res["launched"] = True
        (Path(row["run"]) / "results.json").write_text(json.dumps(res))
    summ["box_initial"] = {"game_dir": "E:\\GAMES\\Quake2Win9x"}
    (bdir / "summary.json").write_text(json.dumps(summ))
    return G, bdir, len(summ["cells"])


def test_the_gate_passes_one_clean_boot_on_a_proven_boot_and_only_then(bp, fakes, tmp_path):
    F = fakes
    gmod = load("gate_t", V2 / "gate.py")
    G = load("gate_tests_t", HERE / "test_v2_gate.py")
    base = F.pre_json(tmp_path)
    rc, before = F.run(tmp_path, F.Fake(), "check",
                       extra=["--base", str(base), "--require-boot-proven", "--label", "before_mglx_gate"])
    n = len(G.cells_for(gmod))
    rc, after = F.run(tmp_path, F.Fake(log0=F.lines(F.THIS_BOOT, cmd_lines(n)), uptime=F.UPTIME + 3000,
                                       log_mtime="2026-12-23 23:00:00"), "check",
                      extra=["--base", str(base), "--label", "after_mglx_gate"])
    after["t"] = before["t_end"] + 3000.0
    work = tmp_path / "g"
    work.mkdir()
    _, bdir, ncells = proven_batch_dir(work, gmod, G.cells_for(gmod), before, after)
    assert ncells == n
    shots = G.shots(work)
    batch = gmod.load_batch(str(bdir))
    windows = gmod.load_shots([str(shots)])
    v = gmod.verdict(batch, windows, boot=(before, after))
    assert [c["name"] for c in v["checks"] if not c["ok"]] == [] and v["pass"] is True
    detail = [c for c in v["checks"] if c["name"] == "one clean boot"][0]["detail"]
    assert detail.startswith("a proven boot, not a reboot: boot PROVEN Glide-free by before_mglx_gate")
    # the same batch without the reads, or with a read that is not a proof
    assert "one clean boot" in [c["name"] for c in gmod.verdict(batch, windows)["checks"] if not c["ok"]]
    dis = copy.deepcopy(before)
    dis["boot"]["verdict"] = "DISPROVEN"
    v = gmod.verdict(batch, windows, boot=(dis, after))
    assert [c["name"] for c in v["checks"] if not c["ok"]] == ["one clean boot"]
    # the CLI: both files or neither
    bpath, apath = tmp_path / "before.json", tmp_path / "after.json"
    bpath.write_text(json.dumps(before))
    apath.write_text(json.dumps(after))
    assert gmod.main([str(bdir), "--shots", str(shots), "--boot-proof", str(bpath), "--boot-after", str(apath)]) == 0
    assert gmod.main([str(bdir), "--shots", str(shots)]) == 1
    with pytest.raises(SystemExit):
        gmod.main([str(bdir), "--shots", str(shots), "--boot-proof", str(bpath)])
    assert bp.main([str(bdir), "--boot-proof", str(bpath), "--boot-after", str(apath)]) == 0
    assert bp.main([str(bdir), "--boot-proof", str(apath), "--boot-after", str(apath)]) == 1


def test_inertjudge_takes_the_same_proof(bp, fakes, tmp_path):
    F = fakes
    S = load("gate_stepb_tests_t", HERE / "test_v2_gate_stepb.py")
    gmod = load("gate_t2", V2 / "gate.py")
    inert = load("inertjudge_t", V2 / "tools" / "inertjudge.py")
    cells = S.inert_cells(gmod, inert)
    base = F.pre_json(tmp_path)
    rc, before = F.run(tmp_path, F.Fake(), "check",
                       extra=["--base", str(base), "--require-boot-proven", "--label", "before_xport2_inert"])
    rc, after = F.run(tmp_path, F.Fake(log0=F.lines(F.THIS_BOOT, cmd_lines(len(cells))), uptime=F.UPTIME + 3000,
                                       log_mtime="2026-12-23 23:00:00"), "check",
                      extra=["--base", str(base), "--label", "after_xport2_inert"])
    after["t"] = before["t_end"] + 3000.0
    d = tmp_path / "i"
    d.mkdir()
    bdir = S.write_batch(d, cells, name="xport2_inert")
    summ = json.loads((bdir / "summary.json").read_text())
    summ["reboot"] = False
    summ["box_initial"] = {"game_dir": "E:\\GAMES\\Quake2Win9x"}     # v2batch's read before the first cell
    t0, t1 = before["t_end"], after["t"]
    step = (t1 - t0) / (2 * len(summ["cells"]) + 2)
    for i, row in enumerate(summ["cells"]):
        row["start"], row["end"] = t0 + step * (2 * i + 1), t0 + step * (2 * i + 2)
        res = json.loads((Path(row["run"]) / "results.json").read_text())
        res["launched"] = True
        (Path(row["run"]) / "results.json").write_text(json.dumps(res))
    (bdir / "summary.json").write_text(json.dumps(summ))
    batch = gmod.load_batch(str(bdir))
    v = inert.verdict(batch, boot=(before, after))
    assert [c["name"] for c in v["checks"] if not c["ok"]] == [], v["checks"]
    v = inert.verdict(batch)
    assert [c["name"] for c in v["checks"] if not c["ok"]] == ["one clean boot"]
    # without box_initial the folder is the plan's --game-dir, as v2batch.game_dir_of takes it; with
    # neither, v2run's default C:\Games\Quake2Win9x - and DESKFIX9 in E:\GAMES is then not the batch's
    del batch["summary"]["box_initial"]
    assert bp.game_dir(batch) == "C:\\Games\\Quake2Win9x"
    v = inert.verdict(batch, boot=(before, after))
    assert "not the batch's: LAUNCH E:\\GAMES\\Quake2Win9x\\DESKFIX9.EXE" in [
        c["detail"] for c in v["checks"] if c["name"] == "one clean boot"][0]
    batch["plan"] = {"common": ["--game-dir", "E:\\GAMES\\Quake2Win9x"]}
    assert bp.game_dir(batch) == "E:\\GAMES\\Quake2Win9x"
    assert inert.verdict(batch, boot=(before, after))["pass"] is True
    # the CLI
    bpath, apath = tmp_path / "before.json", tmp_path / "after.json"
    bpath.write_text(json.dumps(before))
    apath.write_text(json.dumps(after))
    assert inert.main([str(bdir), "--boot-proof", str(bpath), "--boot-after", str(apath)]) == 0
    assert inert.main([str(bdir)]) == 1
