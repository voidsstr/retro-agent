"""The ICD 0.1.106 PGO OUT-OF-SAMPLE step on .124 (clean-room lane, 2026-12-24):
voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos.

The step times the in-sample step's PGO+LTO build (B, 0.1.106-pgo124h 5599d4d2) against plain 0.1.106 (A,
8b5f1da7) on cells its training never ran. What these tests pin:
- the plan: the rounds are checks/mkcells_oos.py's, A B A, one game image a piece, no cell a training
  cell played, the arms the same in every file that names them;
- the two bench titles the step adds to scripts/benchmarks/v56k_bench.py (quake2d2: demo2.dm2, with a
  map check; serioussam2_d2: TSE's auto-demo0002) and the leftover-copy refusal for Serious Sam's
  default demo - each both ways, the old titles unchanged;
- DOOM 3's "guid set to" redaction (CRLF kept, read back) - kept although the DOOM 3 cell was dropped by
  the user on 2026-12-28 (before the run), and that drop itself: no d3 round, oossum.py names it dropped;
- the host-side refusals (another job's process, never this step);
- run_step.sh itself, RUN on stub tools: python3, pgrep, ps and md5sum first on PATH, HOME a scratch
  folder - the python3 stub never runs a script, so nothing can reach a box or a real hold;
- oossum.py on the synthetic sets, the helpers' selftests, the recorded dry run.
Nothing here talks to a fleet box: the helpers that could run under ../icd0106/checks/guard.py.
"""
import asyncio
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
EV = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence"
OOS = EV / "perf_1223" / "icd0106pgo_oos"
INSAMPLE = EV / "perf_1223" / "icd0106pgo"
RUN_STEP = OOS / "run_step.sh"
GUARD = EV / "perf_1223" / "icd0106" / "checks" / "guard.py"
STEP = RUN_STEP.read_text()
A_MD5, B_MD5 = "8b5f1da7c7a72098219d5c37441ffd48", "5599d4d24d7e7fbc561f6a105bb03372"
ARM_MD8 = {"A": A_MD5[:8], "B": B_MD5[:8]}


def _load(name, path, extra_path=()):
    for p in extra_path:
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MK = _load("mkcells_oos_t", OOS / "checks" / "mkcells_oos.py")


@pytest.fixture(scope="module")
def vb():
    mod = _load("v56k_bench_oos_t", REPO / "scripts" / "benchmarks" / "v56k_bench.py",
                [REPO / "scripts" / "benchmarks", REPO])
    return mod


def _func(src, name):
    m = re.search(rf"^{name}\(\) \{{.*?^}}", src, re.S | re.M)
    assert m, name
    return m.group(0)


def _bash(script, cwd=None, timeout=60):
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, cwd=cwd, timeout=timeout)


def _guarded(*args, timeout=120):
    """a helper of the step under ../icd0106/checks/guard.py: it fails anything that tries to leave the process"""
    r = subprocess.run([sys.executable, str(GUARD), *map(str, args)], cwd=REPO, capture_output=True, text=True,
                       timeout=timeout, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    return r.returncode, r.stdout + r.stderr


# ------------------------------------------------------------------------------------------------ the plan
def test_the_rounds_are_mkcells_oos_order_a_b_a_with_their_arms():
    rounds = re.search(r'^ROUNDS="([^"]*)"$', STEP, re.M).group(1).split()
    assert rounds == [f"{r}:{MK.ROUNDS[r][0]}" for r in MK.ORDER]
    arms = [r.split(":")[1] for r in rounds]
    assert arms == ["A", "B", "A", "A", "B", "A"]     # main A B A; then ss A B A (d3 dropped 2026-12-28)


def test_doom3_is_dropped_by_the_user_not_planned_and_reported_as_dropped():
    """2026-12-28, before the run: the user abandoned DOOM 3 (and CS:S) on the V5 6000. d3_1024 is in
    mkcells_oos.DROPPED, in no round, no cells/pieces file, no ROUNDS entry; oos_plan.txt names it as
    dropped; --check refuses a stale cells_d3_*/pieces_d3_* file beside the plan"""
    assert "d3_1024" not in MK.ROWS and "d3_1024" in MK.DROPPED
    assert MK.DROPPED["d3_1024"][1:3] == ("2026-12-28", "the user")
    assert not any(r.startswith("d3_") for r in MK.ORDER) and not any(r.startswith("d3_") for r in MK.ROUNDS)
    assert "d3_" not in re.search(r'^ROUNDS="([^"]*)"$', STEP, re.M).group(1)
    assert not list(OOS.glob("cells_d3_*")) and not list(OOS.glob("pieces_d3_*"))
    assert re.search(r"^# DROPPED 2026-12-28 by the user, before the run: d3_1024 ",
                     (OOS / "oos_plan.txt").read_text(), re.M)
    assert "Dropped by the user" in (OOS / "README.md").read_text()


def test_mkcells_check_refuses_a_stale_dropped_round_file(tmp_path):
    for f in OOS.iterdir():
        if f.is_file() and (f.name.startswith(("cells_", "pieces_")) or f.name == "oos_plan.txt"):
            (tmp_path / f.name).write_bytes(f.read_bytes())
    rc, out = _guarded(OOS / "checks" / "mkcells_oos.py", "--check", tmp_path)
    assert rc == 0, out
    (tmp_path / "cells_d3_a1.json").write_text("[]\n")
    rc, out = _guarded(OOS / "checks" / "mkcells_oos.py", "--check", tmp_path)
    assert rc == 1 and "cells_d3_a1.json is not part of the plan" in out, out


def test_every_piece_starts_one_game_image_and_image_of_is_mkcells_image():
    body = _func(STEP, "image_of")
    names = [n for rnd in MK.ORDER for _p, _r, ns in MK.pieces(rnd) for n in ns]
    r = _bash(body + "\nfor c in " + " ".join(names) + "; do image_of $c; done")
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == [MK.IMAGE[MK.key_of(n)] for n in names]
    for rnd in MK.ORDER:
        for pc, _r, ns in MK.pieces(rnd):
            assert {MK.IMAGE[MK.key_of(n)] for n in ns} == {MK.piece_image(rnd, pc)}, (rnd, pc)
    r = _bash(body + "\nimage_of tq2_32_warm")       # a training cell's name is no cell of this step
    assert r.stdout.strip() == "?"


def test_no_cell_plays_what_a_training_cell_played_and_the_files_are_the_plan():
    rc, out = _guarded(OOS / "checks" / "mkcells_oos.py", "--check")
    assert rc == 0, out
    assert "no cell plays what a training cell played" in out
    assert "GUARD: nothing tried to leave the process (rc 0)" in out
    # and the check itself bites: every training cell is refused as a cell of this step
    train = json.loads((INSAMPLE / "cells_train.json").read_text())
    seen = {MK.plays(c[1], c[2], c[3]) for c in train}
    assert all(MK.plays(t, r, d) not in seen for t, r, d, *_x in MK.ROWS.values())
    assert MK.plays("quake2d2:retrogl", "1024x768", 32) != MK.plays("quake2:retrogl", "1024x768", 32)


def test_the_arms_are_the_same_in_every_file_that_names_them():
    for md5, tag in ((A_MD5, "0.1.106"), (B_MD5, "0.1.106-pgo124h")):
        assert md5 in STEP and f"_TAG={tag}" in STEP
    sums = (OOS / "MD5SUMS").read_text().split("\n")
    assert sums[:2] == [f"{A_MD5}  opengl32_retail_v0.1.106-plain_8b5f1da7.dll",
                        f"{B_MD5}  opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll"]
    oossum_src = (OOS / "oossum.py").read_text()
    assert 'P.ARMS = {"A": ("0.1.106", "8b5f1da7"), "B": ("0.1.106-pgo124h", "5599d4d2")}' in oossum_src
    pick = (OOS / "checks" / "icdpick_oos.py").read_text()
    assert '"8b5f1da7", "0.1.106")' in pick and '"5599d4d2", "0.1.106-pgo124h")' in pick
    # the shots: run_step.sh's lines, icdpick_oos.py's SHOTS and oossum.py's arms
    shots = re.findall(r"^  (shot|q2shot) (\S+) ([AB])\b", STEP, re.M)
    picks = re.findall(r'\("((?:q2)?shot):(\w+)", "([AB])"', pick)
    assert [(k, l, a) for k, l, a in shots] == picks and len(shots) == 12
    for k, label, arm in shots:
        assert re.search(rf'"{label}": "{arm}"', oossum_src), label


def test_hold_min_is_a_pieces_worst_case_in_300_to_720():
    body = _func(STEP, "hold_min")
    r = _bash("HOLD_MIN=300 KEEP_MIN=720 CELL_MIN=40\n" + body + "\nfor n in 1 6 10 17 30; do hold_min $n; done")
    assert r.stdout.split() == ["300", "300", "430", "710", "720"]


def test_every_piece_is_one_cell_named_after_it_so_one_look_comes_before_every_cell():
    """review 2026-12-24: main_b's 10-cell Quake II piece ran ~5 min and ss_b's 6-cell piece ~21 min past
    ONE boxbusy.py look. Every piece is now one cell, in every round: pieces_<round>.txt is '<cell> -
    <cell>', one line a cell of cells_<round>.json, in its order (--only <cell> against the whole file,
    whose warm-up rule v56k_aa_round.load_cells checks before --only filters)"""
    total = 0
    for rnd in MK.ORDER:
        cells = [c[0] for c in json.loads((OOS / f"cells_{rnd}.json").read_text())]
        assert (OOS / f"pieces_{rnd}.txt").read_text().splitlines() == [f"{c} - {c}" for c in cells], rnd
        assert MK.pieces(rnd) == [(c, 0, [c]) for c in cells], rnd
        total += len(cells)
    assert total == 58                                   # 44 main, 14 Serious Sam (7 DOOM 3 dropped 2026-12-28)
    # the bench's own rule still holds on the whole file: a title's first cell in a round is its warm-up
    for rnd in MK.ORDER:
        first = {}
        for name, *_x in json.loads((OOS / f"cells_{rnd}.json").read_text()):
            first.setdefault(MK.key_of(name), name)
        assert all(n.endswith("_warm") for n in first.values()), (rnd, first)


def _arm_funcs():
    one = [re.search(rf"^{f}\(\) \{{.*\}}$", STEP, re.M).group(0) for f in ("arm_dll", "arm_md8", "stop")]
    return "\n".join(one + [_func(STEP, "arm_ok")])


def test_arm_dll_and_arm_md8_give_each_arm_its_own_file_and_md5():
    """review 2026-12-24: the A/B mapping was unpinned - `B) echo "$DA"` in arm_dll ran every B round, B
    shot and B system ICD on A's DLL, and every test still passed"""
    head = f"DA=/x/plain.dll DB=/x/pgo.dll A_MD5={A_MD5} B_MD5={B_MD5}\n"
    r = _bash(head + _arm_funcs() + "\nfor a in A B C ''; do echo \"[$(arm_dll $a)|$(arm_md8 $a)]\"; done")
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["[/x/plain.dll|8b5f1da7]", "[/x/pgo.dll|5599d4d2]", "[|]", "[|]"]
    # and the step's own DA/DB are the two arms' files, by the md5 their names carry
    assert re.search(r"^DA=\$PWD/\$E/opengl32_retail_v0\.1\.106-plain_8b5f1da7\.dll$", STEP, re.M)
    assert re.search(r"^DB=\$PWD/\$E/opengl32_retail_v0\.1\.106-pgo124h_5599d4d2\.dll$", STEP, re.M)


def test_arm_ok_passes_the_file_the_step_checked_and_stops_on_any_other(tmp_path):
    da, db = tmp_path / "a.dll", tmp_path / "b.dll"
    da.write_bytes(b"plain 0.1.106")
    db.write_bytes(b"pgo 0.1.106")
    ma, mb = hashlib.md5(da.read_bytes()).hexdigest(), hashlib.md5(db.read_bytes()).hexdigest()
    head = f"ok=1 fail=0 DA={da} DB={db} A_MD5={ma} B_MD5={mb}\n" + _arm_funcs() + "\n"

    def run(tail):
        r = _bash(head + tail + '\necho "[rc=$? ok=$ok fail=$fail]"')
        assert r.returncode == 0, r.stderr
        return r.stdout
    assert run("arm_ok A 'piece main_a1/x'").strip() == "[rc=0 ok=1 fail=0]"
    assert run("arm_ok B 'shot q3b640'").strip() == "[rc=0 ok=1 fail=0]"
    db.write_bytes(b"another build")                     # B's file changed after the start
    out = run("arm_ok B 'shot q3b640'")
    assert (f"!!! before shot q3b640 arm B's DLL b.dll is {hashlib.md5(b'another build').hexdigest()}, not {mb} -"
            " it is not the file the step checked at its start - the rest of the step is skipped") in out
    assert out.strip().endswith("[rc=1 ok=0 fail=1]")
    da.unlink()                                          # A's file gone
    out = run("arm_ok A 'piece main_a2/x'")
    assert "arm A's DLL a.dll is unreadable, not" in out and out.strip().endswith("[rc=1 ok=0 fail=1]")
    out = run("arm_ok C 'piece main_a2/x'")
    assert "!!! before piece main_a2/x arm 'C' is neither A nor B" in out and out.strip().endswith("[rc=1 ok=0 fail=1]")
    # run_step.sh checks the arm right after every look, before it stages or installs anything
    for f, what in (("piece", 'piece $rnd/$pc'), ("sysicd", 'the system ICD for round $rnd'),
                    ("shot", 'shot $label'), ("q2shot", 'q2shot $label')):
        body = _func(STEP, f)
        real = body[body.index("refresh "):]
        assert f'look "{what}" || return 1\n  arm_ok $arm "{what}" || return 1\n' in real, f
        assert body.count("arm_ok $arm") == 2, f      # the dry path checks it too


# ------------------------------------------------------------------------------- another job on the host
HOST_JOB_LINES = {
    "the S6a put-back waiter": "python3 -u voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/putback_after_user.py",
    "the in-sample step": "bash voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/run_step.sh",
    "the S6a step": "bash /x/voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/run_step.sh",
    "a CS:S A/B": "python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/css_fs/css_fs_ab.py --rounds 3",
    "the census": "/usr/bin/python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/css_fs/census_run.py",
    "a bench for .124": "python3 /home/u/scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles quake3",
    "a round for .124": "python3 -u scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5",
}
NOT_HOST_JOBS = {
    "this step": "bash voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos/run_step.sh",
    "this step, by path": "bash /w/voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos/run_step.sh",
    "a bench for another box": "python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.143 --titles quake3",
    "the waiter's own pgrep": "pgrep -f -- ^([^ ]*/)?python[0-9.]*( -[^ ]+)* ([^ ]*/)?[^ ]*putback_after_user\\.py( |$)",
    "an editor on the waiter": "vim voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/putback_after_user.py",
}


def _host_patterns():
    pats = re.findall(r"'(\^\([^']*)'", _func(STEP, "host_jobs"))
    assert len(pats) == 6
    return pats


@pytest.mark.parametrize("what", sorted(HOST_JOB_LINES))
def test_the_preflight_sees_each_other_job_on_the_host(what):
    assert any(re.search(p, HOST_JOB_LINES[what]) for p in _host_patterns()), what


@pytest.mark.parametrize("what", sorted(NOT_HOST_JOBS))
def test_the_preflight_never_takes_this_step_or_a_bystander_for_another_job(what):
    assert not any(re.search(p, NOT_HOST_JOBS[what]) for p in _host_patterns()), what


# ------------------------------------------------------------------------------------ the bench additions
Q2_LOG = INSAMPLE / "round_main_b" / "q2rt" / "q2_32_b2" / "quake2-retrogl_1024x768_32_cfg5.log"


def test_quake2d2_is_the_clean_room_quake2_class_playing_demo2(vb):
    t = vb.TITLES["quake2d2"]("retrogl")
    assert isinstance(t, vb.Quake2Cleanroom)
    assert (t.demo, t.demo_map, t.tid) == ("demo2.dm2", "waste2", "quake2d2:retrogl")
    assert t.name.endswith("(demo2.dm2)")
    cfg = str(t.bench_cfg())
    assert "demomap demo2.dm2" in cfg and "demo1" not in cfg
    a = vb.TITLES["quake2d2"]("allours")
    assert isinstance(a, vb.Quake2AllOurs) and a.tid == "quake2d2:allours"
    for api in (None, "glide", "minigl"):
        with pytest.raises(SystemExit):
            vb.TITLES["quake2d2"](api)
    # the existing title is unchanged: demo1.dm2, no map check
    q = vb.TITLES["quake2"]("retrogl")
    assert (q.demo, q.demo_map, q.tid) == ("demo1.dm2", None, "quake2:retrogl")
    assert "demomap demo1.dm2" in str(q.bench_cfg())
    assert vb.Quake2.demo == "demo1.dm2" and vb.Quake2.demo_map is None


def test_quake2d2_refuses_a_log_that_played_another_map_both_ways(vb):
    """the in-sample step's own Quake II log (demo1.dm2 = base2, 1024x768x32): the old title passes it,
    quake2d2 refuses it; the same log naming waste2 passes quake2d2"""
    raw = Q2_LOG.read_bytes().decode("latin-1")
    assert "Map: base2" in raw
    d2, q = vb.TITLES["quake2d2"]("retrogl"), vb.TITLES["quake2"]("retrogl")
    assert q.verify_mode(raw, 1024, 768, 32) is None
    why = d2.verify_mode(raw, 1024, 768, 32)
    assert why == "asked demo2.dm2 (map waste2), the timedemo played map base2"
    assert d2.verify_mode(raw.replace("Map: base2", "Map: waste2"), 1024, 768, 32) is None
    gone = raw.replace("Map: base2", "Mop: base2")
    assert d2.verify_mode(gone, 1024, 768, 32) == "asked demo2.dm2 (map waste2), and the log names no map it loaded"
    assert q.verify_mode(gone, 1024, 768, 32) is None
    # the mode checks still come first
    assert "1024x768" in (d2.verify_mode(raw.replace("1024 768", "800 600"), 1024, 768, 32) or "")


def test_serioussam2_d2_plays_tses_auto_demo0002_first_and_takes_the_copy_away(vb):
    t = vb.TITLES["serioussam2_d2"]("opengl-speed")
    assert t.demo == "auto-demo0002" and t.root == r"C:\Games\SeriousSamSecondEncounter"
    first = t.DEMO_FIRST
    files = {"auto-demo0001.dem": 100, "auto-demo0002.dem": 2592877}
    calls = []

    class FakeBox:
        async def download(self, path):
            return None

        async def upload(self, path, data):
            calls.append(("upload", path))

        async def exec_(self, cmd, timeout=60):
            calls.append(("exec", cmd))
            if " copy /Y " in cmd and "auto-demo0002.dem" in cmd.lower():
                files[first] = files["auto-demo0002.dem"]
            if " del /f /q " in cmd and first in cmd:
                files.pop(first, None)
            return "ok"

        async def text(self, cmd, timeout=60):
            if cmd.startswith("DELETE "):
                calls.append(("delete", cmd))
                return "OK"
            assert cmd.startswith("DIRLIST ") and cmd.endswith(r"\Demos"), cmd
            return json.dumps([{"name": n, "size": z} for n, z in files.items()])

    asyncio.run(t.prepare(FakeBox(), 1024, 768, 32, {}))
    assert files.get(first) == 2592877, "the copy is made and checked before the launcher is written"
    assert all("SeriousSamSecondEncounter" in c[1] for c in calls if c[0] == "exec" and "copy" in c[1])
    assert asyncio.run(t.cleanup(FakeBox())) and first not in files
    assert "the attract loop played" in t.verify_mode("Started playing demo: Demos\\auto-demo0001.dem\n",
                                                      1024, 768, 32)
    assert t.verify_mode(f"Started playing demo: Demos\\{first}\nStarting display mode: 1024x768x32\n",
                         1024, 768, 32) is None


def test_a_default_demo_run_that_played_a_leftover_copy_is_refused_and_nothing_else_is(vb):
    """a named-demo bench cut off before cleanup() leaves Demos\\auto-0000v56k.dem, which the attract loop
    plays before the title's own first demo: the next default-demo row would time another demo"""
    first = vb.SeriousSam.DEMO_FIRST
    for tid, api in (("serioussam2", "opengl"), ("serioussam", "opengl")):
        plain = vb.TITLES[tid](api)
        assert plain.demo is None
        why = plain.verify_mode(f"Started playing demo: Demos\\{first}\n", 1024, 768, 32)
        assert why and "a named-demo run's copy left in Demos" in why, tid
        assert plain.verify_mode(f"Started playing demo: Demos\\{first.upper()}\n", 1024, 768, 32), tid
        assert plain.verify_mode("Started playing demo: Demos\\auto-demo0001.dem\n", 1024, 768, 32) is None
        assert plain.verify_mode("no demo line at all\n", 1024, 768, 32) is None
    named = vb.TITLES["serioussam_mp1"]("opengl-quality")
    assert named.verify_mode(f"Started playing demo: Demos\\{first}\nStarting display mode: 1024x768x16\n",
                             1024, 768, 16) is None


# ------------------------------------------------------------------------------------ DOOM 3's guid line
def _redact(tmp_path, files, chmod_dir=None):
    for name, data in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(data)
    if chmod_dir:
        (tmp_path / chmod_dir).chmod(0o555)
    try:
        r = _bash("set -u\n" + _func(STEP, "redact") + f"\nredact {tmp_path / 'r'}; echo rc=$?")
    finally:
        if chmod_dir:
            (tmp_path / chmod_dir).chmod(0o755)
    return r, {n: (tmp_path / n).read_bytes() for n in files}


def test_redact_replaces_every_guid_line_keeps_crlf_and_reads_it_back(tmp_path):
    files = {"r/d3/doom3.log": b"a line\r\nguid set to Arxr\\zQ9r\r\nnext\r\n",
             "r/d3.log": b"guid set to ZZr9\n",
             "r/d3/clean.log": b"nothing here\r\n",
             "r/d3/done.log": b"guid set to <redacted>\r\n"}
    r, got = _redact(tmp_path, files)
    assert r.stdout.strip().endswith("rc=0"), r.stdout + r.stderr
    assert got["r/d3/doom3.log"] == b"a line\r\nguid set to <redacted>\r\nnext\r\n"
    assert got["r/d3.log"] == b"guid set to <redacted>\n"
    assert got["r/d3/clean.log"] == files["r/d3/clean.log"] and got["r/d3/done.log"] == files["r/d3/done.log"]
    r2, again = _redact(tmp_path, got)
    assert again == got and r2.stdout.strip().endswith("rc=0")


def test_redact_says_so_when_a_guid_line_is_left(tmp_path):
    """a folder sed cannot write: the read-back finds the line, names the file and fails"""
    r, got = _redact(tmp_path, {"r/ro/doom3.log": b"guid set to KEEPME\r\n"}, chmod_dir="r/ro")
    assert r.stdout.strip().endswith("rc=1")
    assert "a DOOM 3 'guid set to' line is still NOT redacted in:" in r.stdout and "doom3.log" in r.stdout
    assert "KEEPME" not in r.stdout + r.stderr


# --------------------------------------------------------------------------- the summary and the helpers
def _expected(name):
    return int(re.search(rf"^{name} = (\d+)", (OOS / "checks" / "mksyn_oos.py").read_text(), re.M).group(1))


@pytest.mark.parametrize("kind,rc,problems,notes", [
    ("good", 0, 0, 0),
    ("faults", 1, "EXPECTED_FAULT_LINES", "EXPECTED_FAULT_NOTES"),
    ("answers", 0, 0, "EXPECTED_ANSWER_NOTES"),
])
def test_oossum_on_the_synthetic_sets(tmp_path, kind, rc, problems, notes):
    problems = _expected(problems) if isinstance(problems, str) else problems
    notes = _expected(notes) if isinstance(notes, str) else notes
    r0, out0 = _guarded(OOS / "checks" / "mksyn_oos.py", tmp_path / kind, kind)
    assert r0 == 0, out0
    r1, out = _guarded(OOS / "oossum.py", tmp_path / kind, "--glide", "d2c099dc")
    assert r1 == rc, out[-3000:]
    assert len(re.findall(r"^  !!! ", out, re.M)) == problems
    assert len(re.findall(r"^  >>> ", out, re.M)) == notes
    assert re.search(r"^RESULT: " + ("INVALID" if rc else "VALID"), out, re.M)
    assert f"GUARD: nothing tried to leave the process (rc {rc})" in out
    assert "SYNTHETIC0GUID" not in out                      # a guid is reported by its file, never its value
    if kind == "answers":
        assert re.search(r"^  Quake III four 640x480x32 .*B FASTER, confirmed", out, re.M)
        assert re.search(r"^  Serious Sam TSE demo0002 .*faster, NOT confirmed", out, re.M)
        # THE FLOOR (review 2026-12-24): every A run equal, B one unit of the title's resolution above - with
        # no floor A's spread is 0 and one unit is a CONFIRMED gain. Quake II's resolution is the printed
        # avg_fps' 0.1 (DOOM 3's floor case went with its cell, dropped by the user 2026-12-28)
        for name, key in (("Quake II demo1.dm2 1024x768x16", "q2_16"),):
            line = re.search(rf"^  {re.escape(name)} .*$", out, re.M).group(0)
            assert "within A's spread" in line and "confirmed" not in line.lower(), line
            row = re.search(rf"^  {key} +A mean .*$", out, re.M).group(0)
            assert "(range 0.000," in row and "-> within A's spread" in row, row
        assert "resolution 0.100, spread used 0.100" in re.search(r"^  q2_16 .*$", out, re.M).group(0)
    # DOOM 3, dropped by the user before the run: named as dropped in every set, never a problem or a note
    line = re.search(r"^  DOOM 3 demo1 1024x768x32 .*$", out, re.M).group(0)
    assert "DROPPED by the user on 2026-12-28" in line and "not a failure" in line, line
    assert "d3_1024" not in "".join(re.findall(r"^  (?:!!!|>>>) .*$", out, re.M))


@pytest.mark.parametrize("tool,args", [("q2shot.py", ["--selftest"]), ("oosbox.py", ["--selftest"])])
def test_the_helpers_selftests_pass_and_talk_to_nothing(tmp_path, tool, args):
    extra = [tmp_path / "q2"] if tool == "q2shot.py" else []
    rc, out = _guarded(OOS / tool, *args, *extra)
    assert rc == 0 and re.search(r"^SELFTEST ok", out, re.M), out[-2000:]
    assert "GUARD: nothing tried to leave the process (rc 0)" in out


def test_the_icd_pick_replays_every_step_in_the_steps_order():
    rc, out = _guarded(OOS / "checks" / "icdpick_oos.py", "--list")
    assert rc == 0 and re.search(r"^ICD PICK: ok", out, re.M), out[-2000:]
    steps = [ln.split()[0] for ln in out.splitlines() if re.match(r"^\S+ [AB]:? ", ln)]
    pieces = [f"{r}/{pc}" for r in MK.ORDER for pc, _x, _n in MK.pieces(r)]
    pick = _load("icdpick_oos_t", OOS / "checks" / "icdpick_oos.py",
                 [REPO / "scripts" / "benchmarks", OOS / "checks"])
    assert steps == pieces + [s for s, _a, _t in pick.SHOTS]
    assert "NEEDS V56K_ALLOW_ICD_DOWNGRADE" not in out


def test_the_kernel_pair_lines_are_the_ones_oossum_reads():
    ks = _load("kmd_state_t", OOS / "kmd_state.py", [REPO])
    oossum_src = (OOS / "oossum.py").read_text()
    line_re = re.compile(r"^(C:\\\S+): ([0-9a-f]{32}) (\d+) B$", re.I)
    for path in ks.FILES:
        assert line_re.match(ks.line_of(path, b"vcr"))
        assert ks.line_of(path, None) == f"{path}: unreadable"
        assert path.lower() in oossum_src.lower()


def test_local_glides_oos_counts_a_glide_beside_tfe_and_a_folder_it_cannot_list(monkeypatch):
    lg = _load("local_glides_oos_t", OOS / "local_glides_oos.py")
    assert r"C:\Games\SeriousSamFirstEncounter\Bin" in lg.DIRS and r"C:\Games\SeriousSamSecondEncounter\Bin" in lg.DIRS
    for d in (r"C:\Games\Doom3", r"C:\Games\Quake2Complete", r"C:\Games\Quake3-TeamArena",
              r"C:\Games\ReturnToCastleWolfenstein"):
        assert d in lg.DIRS
    listing = {}

    class FakeBox:
        def __init__(self, host):
            assert host == "192.168.1.124"

        async def text(self, cmd):
            d = cmd[len("DIRLIST "):]
            v = listing.get(d, [])
            if isinstance(v, Exception):
                raise v
            return json.dumps([{"name": n} for n in v])
    fake = types.ModuleType("v56k_bench")
    fake.Box = FakeBox
    monkeypatch.setitem(sys.modules, "v56k_bench", fake)
    assert asyncio.run(lg.main()) == 0
    listing[r"C:\Games\SeriousSamFirstEncounter\Bin"] = ["SeriousSam.exe", "GLIDE3X.DLL"]
    assert asyncio.run(lg.main()) == 1
    listing[r"C:\Games\SeriousSamFirstEncounter\Bin"] = ["SeriousSam.exe"]
    listing[r"C:\Games\Doom3"] = OSError("no answer")
    assert asyncio.run(lg.main()) == 1


# --------------------------------------------------------------------------------------- the dry run record
def test_the_recorded_dry_run_is_whole():
    """dryrun.txt is the record of checks/dryrun.sh (it needs the gitignored arm DLLs and writes the step's
    folder, so the suite reads the record rather than running it)"""
    txt = (OOS / "dryrun.txt").read_text()
    assert txt.rstrip().endswith("DRY RUN OK")
    assert "DRY RESULT: every step planned and every check passed; nothing talked to the box, no hold was written" in txt
    for rnd in MK.ORDER:
        for pc, _r, ns in MK.pieces(rnd):
            assert re.search(rf"^DRY round_{rnd}/{pc} plan \(hold \d+ min(, --no-reboot)?\): ok - {len(ns)} bench "
                             rf"run\(s\) = {len(ns)} cell\(s\), nothing left the process$", txt, re.M), (rnd, pc)
            assert re.search(rf"^DRY {rnd}/{pc} ICD choice and downgrade guard: ok, nothing left the process$",
                             txt, re.M), (rnd, pc)
    looks = re.findall(r"^DRY \(not run\): python3 scripts/fleet/boxbusy\.py 192\.168\.1\.124 >> \S+/boxbusy\.txt "
                       r"\(before (.*?): exit 0", txt, re.M)
    want = []
    for rnd in MK.ORDER:
        for i, (pc, _r, _n) in enumerate(MK.pieces(rnd)):
            if MK.sysicd_first(rnd, i, pc):
                want.append(f"the system ICD for round {rnd}")
            want.append(f"piece {rnd}/{pc}")
    pick = (OOS / "checks" / "icdpick_oos.py").read_text()
    for kind, label in re.findall(r'\("((?:q2)?shot):(\w+)", "[AB]"', pick):
        want.append(f"{'shot' if kind == 'shot' else 'q2shot'} {label}")
    assert looks == want
    assert len(re.findall(r"safe-reboots first", txt)) == 1          # one clean boot: the first piece's
    for tool in ("games_gone.py", "boxbusy.py", "q2shot.py", "oosbox.py"):
        assert re.search(rf"^DRY selftest - {re.escape(tool)}: .*: ok, nothing left the process$", txt, re.M), tool
    n_steps = sum(len(MK.pieces(r)) for r in MK.ORDER) + 12          # every piece (= cell) and every picture
    assert n_steps == 70
    for line in (f"DRY: the step's {n_steps} steps are icdpick_oos.py --list's plan in its order",
                 "DRY icdpick_oos.py refuses V56K_ALLOW_ICD_DOWNGRADE=1 where no stage needs it",
                 "DRY icdpick_oos.py refuses arm A's DLL for a B step: ok",
                 "DRY: every piece starts one game image",
                 "DRY: oossum.py reports every planted fault (8 problem lines, 2 answer notes",
                 "DRY: oossum.py on the answers set: 5 answer notes, no problem, one CONFIRMED and one unconfirmed"
                 " gain, the floor case (A's range 0, B one resolution unit above it) within A's spread, DOOM 3"
                 " DROPPED by the user (not a failure, in this set and the good one), RESULT: VALID, exit 0",
                 "DRY redact on a planted DOOM 3 log: ok",
                 "DRY end_hold (the real gatebox.py + deployhold.py, a scratch hold folder): ok",
                 "DRY put_back + end_hold on stub tools: ok - 15 cases",
                 "DRY: every script the step runs parses (ast; bash -n)"):
        assert line in txt, line
    assert not re.search(r"guid set to (?!<redacted>)", txt) and "SYNTHETIC0GUID" not in txt


# --------------------------------------------------------------------- run_step.sh, RUN on stub tools
# python3, for the step under test: it never runs a script. It names the tool it was asked for, writes
# "<name>=<rc>" to $SIM_LOG and exits with the rc the test chose - SIM_<TOOL>=rc,rc,... one per call of
# that tool, the last one repeating. Nothing it does can reach a box.
STUB_PYTHON3 = r'''#!/bin/bash
s=${1:-}
case $s in -c) n=import_check;; *) s=${s##*/}; n=${s%.py};; esac
shift
case $n in
  boxbusy) case " $* " in *" --wait "*) n=boxbusy_wait;; esac;;
  games_gone) m=ALL p=; for a in "$@"; do [ "$p" = --mine ] && m=$a; p=$a; done; n=games_gone:$m;;
  gatebox|deployhold|icdlog)
    a=${1:-}; [ "$a" = --hold-dir ] && { shift 2; a=${1:-}; }
    n=${n}_$a; [ "$n" = gatebox_hold ] && n=$n:${4:-};;
  oosbox) n=oosbox_${1:-};;
  v56k_aa_round)
    o= od= p=; for a in "$@"; do [ "$p" = --only ] && o=$a; [ "$p" = --outdir ] && od=$a; p=$a; done
    case " $* " in *" --no-reboot "*) n=$n:$o;; *) n=$n:$o:REBOOT;; esac;;
  restore_icd)
    case " $* " in *" --local "*) n=restore_icd:0.1.100;;
      *) w= p=; for a in "$@"; do [ "$p" = --want ] && w=$a; p=$a; done; n=restore_icd:$w;; esac;;
  xshot) n=xshot:${2:-};;
  q2shot) od= p=; for a in "$@"; do [ "$p" = --outdir ] && od=$a; p=$a; done; n=q2shot:${od##*/};;
esac
key=${n%%:*}; key=SIM_${key^^}
# every hold refresh (a piece, a shot, the put-back) is after the last DOOM 3 piece redacted its files: one
# left now is a piece that did not (a step killed later would leave it)
if [ -n "${SIM_GATE:-}" ] && [ "${n%%:*}" = gatebox_hold ] \
   && grep -rlaP 'guid set to (?!<redacted>)' "$SIM_GATE"/round_d3_* "$SIM_GATE"/icdlog_d3_*.log > /dev/null 2>&1; then
  echo "UNREDACTED" >> "$SIM_LOG"
fi
i=$(cat "$SIM_DIR/$key.n" 2> /dev/null || echo 0); echo $((i + 1)) > "$SIM_DIR/$key.n"
IFS=, read -ra seq <<< "${!key:-0}"
c=$i; [ $c -lt ${#seq[@]} ] || c=$((${#seq[@]} - 1))
rc=${seq[$c]}
echo "$n=$rc" >> "$SIM_LOG"
# an arm's DLL changed under the step after this call (arm_ok must stop the step before it stages it)
if [ -n "${SIM_SWAP_AT:-}" ] && [ "$n" = "$SIM_SWAP_AT" ]; then
  printf 'ffffffffffffffffffffffffffffffff (swapped after %s)' "$n" > "$SIM_SWAP_FILE"
fi
case $n in
  deployhold_show) echo "192.168.1.124: no hold";;
  boxbusy|boxbusy_wait) if [ "$rc" = 0 ]; then echo "192.168.1.124: IDLE (stub)"; else echo "192.168.1.124: BUSY (stub)"; fi;;
  box_state) echo "${SIM_BOX_STATE_OUT:-state A}";;
  gatebox_alive) echo "alive (stub)";;
  kmd_state) echo "KMD STATE: read (stub)";;
  q2shot:*) [ "$rc" = 0 ] && echo "[00:00:00] 1 capture(s) of 1 attempted -> $od";;
  icdlog_fetch)
    case "${2:-}" in *icdlog_d3_*) [ -n "${SIM_ICDLOG_GUID:-}" ] && printf 'guid set to %s\r\n' "$SIM_ICDLOG_GUID" > "$2";; esac;;
  v56k_aa_round:*d3_1024*)
    if [ -n "${SIM_D3_GUID:-}" ]; then
      mkdir -p "$od/$o"
      printf 'a\r\nguid set to %s\r\nb\r\n' "$SIM_D3_GUID" > "$od/$o/doom3-retrogl_1024x768_32_cfg5.log"
      printf 'guid set to %s\r\n' "$SIM_D3_GUID"
    fi;;
esac
exit "$rc"
'''
STUBS = {
    "python3": STUB_PYTHON3,
    # no other job runs on the host - unless the test says one does
    "pgrep": '#!/bin/bash\n[ -n "${SIM_PGREP_PIDS:-}" ] && { echo "$SIM_PGREP_PIDS"; exit 0; }\nexit 1\n',
    "ps": '#!/bin/bash\necho "4242 Wed Dec 23 21:00:00 2026 python3 -u .../putback_after_user.py (a stub)"\n',
    # arm_in reads 32 hex digits from md5sum: here a stand-in DLL's first 32 bytes ARE its "md5"
    "md5sum": '#!/bin/bash\nhead -c 32\necho\n',
}
STAND_INS = {"DA": A_MD5.encode() + b" [voodoo-cleanroom 0.1.106] (a stand-in: md5sum is a stub here)",
             "DB": B_MD5.encode() + b" [voodoo-cleanroom 0.1.106-pgo124h] (a stand-in)",
             "D100": b"aa5b20e2" + b"0" * 24 + b" (a stand-in)"}
KNOWN = {"import_check", "mkcells_oos", "benchfeat", "deployhold_show", "boxbusy_wait", "boxbusy", "box_state",
         "local_glides_oos", "kmd_state", "gatebox_hold", "gatebox_release", "gatebox_alive", "icdlog_clear",
         "icdlog_fetch", "v56k_aa_round", "restore_icd", "games_gone", "xshot", "q2shot", "framecmp",
         "oosbox_key", "oosbox_ssdemo", "oossum"}


def _step_paths():
    """run_step.sh's own variables, and the files it checks for before it starts (its `for f in ...;
    [ -f ]` list), expanded - read from the script, so the copy below always has what it asks for"""
    v = {}
    for m in re.finditer(r"^([A-Z][A-Z0-9_]*)=([^\s#;]+)", STEP, re.M):
        v.setdefault(m.group(1), m.group(2))

    def expand(w):
        return re.sub(r"\$(\w+)", lambda m: expand(v.get(m.group(1), "")), w).lstrip("/")
    words = re.search(r"^for f in (\$TS .*?); do$", STEP, re.S | re.M).group(1)
    return ({k: expand(v[k]) for k in STAND_INS}, [expand(w) for w in words.replace("\\\n", " ").split()],
            expand(v["IS"]))


@pytest.fixture
def step(tmp_path):
    """run(**SIM_...) -> (exit status, output, the stub tools' calls, {file: bytes} of the DOOM 3 files):
    run_step.sh, byte for byte, in a scratch git tree that has every file it checks for, with python3,
    pgrep, ps and md5sum replaced by stubs at the front of PATH and HOME a scratch folder. Not a dry run:
    the real path, preflight to end_hold. tree/rel/dlls/arch are on the function for the tests to change."""
    tree = tmp_path / "tree"
    rel = RUN_STEP.relative_to(REPO)
    gate = tree / rel.parent
    gate.mkdir(parents=True)
    shutil.copy2(RUN_STEP, tree / rel)
    dlls, files, is_rel = _step_paths()
    for f in files:
        (tree / f).parent.mkdir(parents=True, exist_ok=True)
        (tree / f).touch()
    for p in OOS.glob("pieces_*.txt"):
        shutil.copy2(p, gate / p.name)
    for k, path in dlls.items():
        (tree / path).parent.mkdir(parents=True, exist_ok=True)
        (tree / path).write_bytes(STAND_INS[k])
    (gate / "READY").touch()
    subprocess.run(["git", "init", "-q", str(tree)], check=True)
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name, body in STUBS.items():
        (stubs / name).write_text(body)
        (stubs / name).chmod(0o755)
    (tmp_path / "home").mkdir()
    runs = [0]

    def run(**sim):
        runs[0] += 1
        simdir = tmp_path / f"sim{runs[0]}"
        simdir.mkdir()
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("SIM_", "BOXBUSY_", "GATE_", "PGO_OOS_"))
               and k not in ("DRY_RUN", "BASH_ENV", "ENV")}
        env.update(PATH=f"{stubs}:{env.get('PATH', '/usr/bin:/bin')}", HOME=str(tmp_path / "home"),
                   SIM_DIR=str(simdir), SIM_LOG=str(simdir / "calls.txt"), GATE_RETRY_WAIT="0",
                   GATE_STOP_WAIT="5", PGO_OOS_ARCHIVE=str(tmp_path / "arch"), SIM_GATE=str(gate))
        env.update({k: str(v) for k, v in sim.items()})
        r = subprocess.run(["bash", str(tree / rel)], cwd=tree, env=env, capture_output=True, text=True,
                           timeout=300)
        log = simdir / "calls.txt"
        calls = [c.rsplit("=", 1)[0] for c in log.read_text().split("\n") if c] if log.exists() else []
        out = r.stdout + r.stderr
        d3 = {str(p.relative_to(gate)): p.read_bytes() for p in sorted(gate.rglob("*"))
              if p.is_file() and ("round_d3_" in str(p.relative_to(gate)) or p.name.startswith("icdlog_d3_"))}
        looks = (gate / "boxbusy.txt").read_text() if (gate / "boxbusy.txt").exists() else ""
        # the run's evidence goes, so the next run of the same test is not refused as an earlier run's
        for x in list(gate.glob("round_*")) + [gate / "shots", gate / "shots_q2"]:
            shutil.rmtree(x, ignore_errors=True)
        for x in list(gate.glob("*.txt")) + list(gate.glob("*.log")):
            if not x.name.startswith("pieces_"):
                x.unlink()
        return r.returncode, out, calls, d3, looks
    run.tree, run.gate, run.dlls, run.arch, run.is_rel = tree, gate, dlls, tmp_path / "arch", is_rel
    return run


PRELUDE = ["import_check", "mkcells_oos", "benchfeat"]     # host-only, before the preflight
PREFLIGHT = ["deployhold_show", "boxbusy_wait", "deployhold_show"]
STATE = ["box_state", "local_glides_oos", "kmd_state", "gatebox_hold:300"]
SHOT_LABELS = ["q3a640", "q3b640", "q3a640r", "rta640", "rtb640", "rta640r", "q3a640L", "q3b640L"]
Q2_LABELS = ["q2a", "q2b", "q2ar", "q2aL"]


def _round_calls():
    calls, first = [], True
    for rnd in MK.ORDER:
        arm = MK.ROUNDS[rnd][0]
        for i, (pc, _r, ns) in enumerate(MK.pieces(rnd)):
            if MK.sysicd_first(rnd, i, pc):
                calls += ["gatebox_hold:300", "games_gone:none", "boxbusy", f"restore_icd:{ARM_MD8[arm]}"]
            hm = max(300, min(720, len(ns) * 40 + 30))
            calls += [f"gatebox_hold:{hm}", "boxbusy", "icdlog_clear",
                      "v56k_aa_round:" + ",".join(ns) + (":REBOOT" if first else ""), "icdlog_fetch"]
            first = False
    return calls


def _shot_calls():
    calls = []
    for kind, labels in (("xshot", SHOT_LABELS), ("q2shot", Q2_LABELS)):
        for label in labels:
            calls += ["gatebox_hold:300", "boxbusy", "icdlog_clear", f"{kind}:{label}", "icdlog_fetch",
                      "games_gone:none", "gatebox_alive"]
    return calls


# no oosbox_key: no DOOM 3 piece runs since DOOM 3 was dropped by the user (2026-12-28)
PUT_BACK_OK = ["gatebox_hold:60", "games_gone:none", "boxbusy", "restore_icd:0.1.100",
               "oosbox_ssdemo", "box_state", "local_glides_oos"]
END_OK = ["kmd_state", "oossum", "gatebox_release"]


def test_run_step_on_stub_tools_an_idle_box_runs_the_whole_step_in_order_and_looks_before_everything(step):
    rc, out, calls, d3, looks = step()
    assert rc == 0, out[-4000:]
    assert {c.split(":")[0] for c in calls} <= KNOWN, sorted({c.split(":")[0] for c in calls} - KNOWN)
    assert calls == (PRELUDE + PREFLIGHT + STATE + _round_calls() + _shot_calls() + ["framecmp"]
                     + PUT_BACK_OK + END_OK)
    # ONE clean boot: only the first piece reboots, and it is a Quake II piece
    assert [c for c in calls if c.endswith(":REBOOT")] == [
        "v56k_aa_round:" + ",".join(MK.pieces("main_a1")[0][2]) + ":REBOOT"]
    # every bench run, system-ICD install and picture: one look right before it (only the ICD log's clear
    # in between)
    starts = [k for k, c in enumerate(calls)
              if c.startswith(("v56k_aa_round:", "xshot:", "q2shot:")) or re.match(r"restore_icd:[0-9a-f]{8}$", c)]
    n_pieces = sum(len(MK.pieces(r)) for r in MK.ORDER)
    assert n_pieces == 58 and len(starts) == n_pieces + 3 + 12
    for k in starts:
        j = k - 1
        while calls[j] == "icdlog_clear":
            j -= 1
        assert calls[j] == "boxbusy", calls[max(0, k - 4):k + 1]
    assert len(re.findall(r"^== before .* \(exit 0\)$", looks, re.M)) == n_pieces + 3 + 12
    # ONE CELL a bench run: no cell runs more than its own look away from it
    runs = [c for c in calls if c.startswith("v56k_aa_round:")]
    assert len(runs) == n_pieces and all("," not in c for c in runs), [c for c in runs if "," in c]
    assert "copied in:" not in out             # the arms were here: nothing taken from the archive


@pytest.mark.parametrize("change,why", [
    ("READY", "READY is missing: the step is not armed"),
    ("DB-md5", "is 5599d4d2ffffffffffffffffffffffff, not 5599d4d24d7e7fbc561f6a105bb03372 - not run"),
    ("DA-tag", "does not name [voodoo-cleanroom 0.1.106] - not run"),
    ("DA-gone", "is missing, and"),
    ("D100", "is not aa5b20e2 - not run"),
])
def test_run_step_on_stub_tools_refuses_before_any_tool_runs(step, change, why):
    if change == "READY":
        (step.gate / "READY").unlink()
    elif change == "DB-md5":
        (step.tree / step.dlls["DB"]).write_bytes(b"5599d4d2" + b"f" * 24 + b" [voodoo-cleanroom 0.1.106-pgo124h]")
    elif change == "DA-tag":
        (step.tree / step.dlls["DA"]).write_bytes(A_MD5.encode() + b" [voodoo-cleanroom 0.1.106-pgo124h]")
    elif change == "DA-gone":
        (step.tree / step.dlls["DA"]).unlink()
    elif change == "D100":
        (step.tree / step.dlls["D100"]).write_bytes(b"26623b36" + b"0" * 24)
    rc, out, calls, d3, looks = step()
    assert rc == 1 and why in out, out[-2000:]
    assert calls == []


def _archive(step, name_line=None, data=None):
    """the in-sample archive, laid out as ~/.retro-fleet/v5-builds/q2once-1223-full: MD5SUMS lines
    '<md5>  <path from the repo root>', the file at that path"""
    name = Path(step.dlls["DA"]).name
    f = step.arch / step.is_rel / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(STAND_INS["DA"] if data is None else data)
    line = name_line if name_line is not None else f"{A_MD5}  {step.is_rel}/{name}"
    (step.arch / "MD5SUMS").write_text(f"{B_MD5}  {step.is_rel}/{Path(step.dlls['DB']).name}\n{line}\n")
    (step.tree / step.dlls["DA"]).unlink()
    return f


def test_run_step_copies_a_missing_arm_in_from_the_archive_its_md5sums_names(step):
    src = _archive(step)
    rc, out, calls, d3, looks = step(SIM_MKCELLS_OOS=1)        # stop right after the arms are checked
    assert rc == 1 and "not mkcells_oos.py's plan" in out
    assert f"copied in: {src.name} from {step.arch}" in out
    assert (step.tree / step.dlls["DA"]).read_bytes() == src.read_bytes()
    assert not list(step.gate.glob("*.part"))
    assert calls == ["import_check", "mkcells_oos", "mkcells_oos"]


@pytest.mark.parametrize("how", ["another path", "another md5 in the file", "no MD5SUMS line"])
def test_run_step_copies_nothing_the_archive_does_not_vouch_for(step, how):
    name = Path(step.dlls["DA"]).name
    if how == "another path":
        _archive(step, name_line=f"{A_MD5}  {name}")
    elif how == "another md5 in the file":
        _archive(step, data=b"8b5f1da7" + b"0" * 24 + b" [voodoo-cleanroom 0.1.106]")
    else:
        _archive(step, name_line="")
    rc, out, calls, d3, looks = step()
    assert rc == 1 and "holds no copy its MD5SUMS names" in out, out[-2000:]
    assert not (step.tree / step.dlls["DA"]).exists() and calls == []


def test_run_step_refuses_while_the_s6a_steps_s4_is_the_system_icd(step):
    rc, out, calls, d3, looks = step(SIM_BOX_STATE=1, SIM_BOX_STATE_OUT="retroicd.dll: 26623b36 !!! want aa5b20e2")
    assert rc == 1, out[-2000:]
    assert "the system ICD is S4 (26623b36), the NV10 S6a step's arm" in out
    assert "is not glide3x d2c099dc + ICD 0.1.100 aa5b20e2 (box_state.py) - not run" in out
    assert calls == PRELUDE + PREFLIGHT + ["box_state"]         # no hold taken, nothing written
    assert not (step.gate / "box_state_before.txt").exists()


def test_run_step_refuses_on_an_earlier_runs_evidence(step):
    (step.gate / "round_main_a1").mkdir()
    rc, out, calls, d3, looks = step()
    assert rc == 1 and "evidence of an earlier run of this step is here" in out
    assert calls == PRELUDE


@pytest.mark.parametrize("sim,why,want", [
    ({"SIM_BOXBUSY_WAIT": 1}, "!!! .124 did not read idle twice in a row within 300 s",
     PRELUDE + ["deployhold_show", "boxbusy_wait"]),
    ({"SIM_PGREP_PIDS": "171213"}, "boxbusy: not asked - the step is refused above already",
     PRELUDE + ["deployhold_show"]),
])
def test_run_step_on_stub_tools_refuses_before_it_holds_or_reads_the_box(step, sim, why, want):
    rc, out, calls, d3, looks = step(**sim)
    assert rc == 1 and why in out and "!!! .124 is not free for this step - not run" in out, out[-3000:]
    assert calls == want and looks == ""


def test_run_step_a_failed_serious_sam_piece_leaves_its_game_to_close_and_checks_the_demo_copy(step):
    """the bench did not end 0, so its Serious Sam may still run: put_back passes --mine serioussam.exe, then
    checks the Serious Sam demo copy - and never the CD key (DOOM 3 was dropped by the user 2026-12-28: no
    DOOM 3 piece runs); the box as found: the hold released, the exit 1"""
    n_before = sum(len(MK.pieces(r)) for r in MK.ORDER[:MK.ORDER.index("ss_b")])
    rc, out, calls, d3, looks = step(SIM_V56K_AA_ROUND=",".join(["0"] * n_before + ["1"]))
    assert rc == 1, out[-3000:]
    runs = [c for c in calls if c.startswith("v56k_aa_round:")]
    assert len(runs) == n_before + 1 and runs[-1] == "v56k_aa_round:tsed2_warm"
    assert "!!! round ss_b did not finish" in out
    assert not any(c.startswith(("xshot", "q2shot", "framecmp")) for c in calls)
    assert calls[-10:] == ["gatebox_hold:60", "games_gone:serioussam.exe", "boxbusy", "restore_icd:0.1.100",
                           "oosbox_ssdemo", "box_state", "local_glides_oos"] + END_OK
    assert "oosbox_key" not in calls and "oosbox.py key" not in out


def test_run_step_stopped_before_serious_sam_checks_neither_key_nor_demo_copy(step):
    """a look that is not idle before ss_a1's system ICD: nothing more starts, and nothing is written in
    put_back either (its look is not idle too: the last value repeats) - the hold KEPT"""
    n_main = sum(len(MK.pieces(r)) for r in MK.ORDER[:MK.ORDER.index("ss_a1")])     # one look a main piece
    rc, out, calls, d3, looks = step(SIM_BOXBUSY=",".join(["0"] * n_main + ["1"]))
    assert rc == 1, out[-3000:]
    assert "!!! before the system ICD for round ss_a1 a person or another job is using .124" in out
    assert not any(c.startswith(("restore_icd", "oosbox", "xshot", "q2shot")) for c in calls), calls
    assert calls[-8:] == ["gatebox_hold:60", "games_gone:none", "boxbusy", "box_state", "local_glides_oos",
                          "kmd_state", "oossum", "gatebox_hold:720"]
    assert "the hold is KEPT for 720 min" in out


def _full_calls():
    """the whole run's calls up to the last picture (the frame comparison and the end path not included)"""
    return PRELUDE + PREFLIGHT + STATE + _round_calls() + _shot_calls()


def _look_before(start, after=None):
    """(the whole run's calls, j, k): j = the index of the look right before `start` - its first call after
    `after` - with only the ICD log's clear between them; k = how many looks come before that one"""
    full = _full_calls()
    j = full.index(start, full.index(after) + 1 if after else 0) - 1
    while full[j] == "icdlog_clear":
        j -= 1
    assert full[j] == "boxbusy", full[max(0, j - 3):j + 3]
    return full, j, full[:j].count("boxbusy")


# put_back when its own look is busy too (the last SIM value repeats): nothing closed, nothing written, the
# hold KEPT
PUT_BACK_BUSY = ["gatebox_hold:60", "games_gone:none", "boxbusy", "box_state", "local_glides_oos"]


@pytest.mark.parametrize("start,label,ran", [
    ("v56k_aa_round:q3_640_b2", "piece main_b/q3_640_b2", False),
    ("v56k_aa_round:tfe_b1", "piece ss_b/tfe_b1", True),
    ("xshot:q3b640", "shot q3b640", True),
    ("q2shot:q2b", "q2shot q2b", True),
], ids=["a main piece", "a Serious Sam piece", "a trishot frame", "a Quake II frame"])
def test_run_step_a_busy_look_before_a_piece_or_picture_stops_the_step_there(step, start, label, ran):
    """review 2026-12-24: no test showed that a busy look before a piece or a picture stops the step -
    `look "piece $rnd/$pc" || true`, `look "shot $label" || true` and `look "q2shot $label" || true` all
    survived. Every look before it idle, this one busy: the step stops right there - no bench, no picture,
    no ICD written after it - put_back's own look is busy too, so it closes and writes nothing, and the
    hold is KEPT for 720 min"""
    full, j, k = _look_before(start)
    rc, out, calls, d3, looks = step(SIM_BOXBUSY=",".join(["0"] * k + ["1"]))
    assert rc == 1, out[-3000:]
    assert calls[:j + 1] == full[:j + 1]
    assert calls[j + 1:] == PUT_BACK_BUSY + ["kmd_state", "oossum", "gatebox_hold:720"], calls[j + 1:]
    assert f"!!! before {label} a person or another job is using .124 (boxbusy.py exit 1, named above)" in out
    assert "the hold is KEPT for 720 min" in out
    recs = re.findall(r"^== before (.*) \d\d:\d\d:\d\d \(exit (\d+)\)$", looks, re.M)
    assert len(recs) == k + 1 and recs[-1] == (label, "1") and all(e == "0" for _w, e in recs[:-1]), recs[-3:]
    # a Serious Sam piece ran before it: said, not run; the CD key never (no DOOM 3 piece: dropped 2026-12-28)
    assert ("!!! oosbox.py ssdemo NOT run: someone else is using .124" in out) == ran
    assert "oosbox.py key" not in out


@pytest.mark.parametrize("swap,at,start,after,label,arm", [
    ("DB", "v56k_aa_round:rt_640_a2", "v56k_aa_round:q2d2_warm", "v56k_aa_round:rt_640_a2",
     "piece main_b/q2d2_warm", "B"),
    ("DA", "v56k_aa_round:rt_640_a4", "restore_icd:8b5f1da7", None, "the system ICD for round ss_a1", "A"),
    ("DB", "xshot:q3a640", "xshot:q3b640", None, "shot q3b640", "B"),
    ("DB", "q2shot:q2a", "q2shot:q2b", None, "q2shot q2b", "B"),
], ids=["B before a main piece", "A before a system ICD", "B before a trishot frame", "B before a Quake II frame"])
def test_run_step_an_arm_dll_that_changed_after_the_start_is_never_staged(step, swap, at, start, after, label, arm):
    """an arm's DLL is replaced after the start (stub: right after `at`): the step md5-checks it again right
    after the next look (arm_ok), stops there and stages nothing; the box was left as found, so put_back
    puts 0.1.100 back and the hold is released - the exit 1"""
    full, j, _k = _look_before(start, after)
    rc, out, calls, d3, looks = step(SIM_SWAP_AT=at, SIM_SWAP_FILE=step.tree / step.dlls[swap])
    assert rc == 1, out[-3000:]
    name, md5 = Path(step.dlls[swap]).name, {"A": A_MD5, "B": B_MD5}[arm]
    assert (f"!!! before {label} arm {arm}'s DLL {name} is ffffffffffffffffffffffffffffffff, not {md5} - it is"
            " not the file the step checked at its start - the rest of the step is skipped") in out
    ran = [w for w, r in (("oosbox_key", "d3_1024_"), ("oosbox_ssdemo", "tsed2_")) if f"v56k_aa_round:{r}" in
           "".join(full[:j])]
    assert calls[:j + 1] == full[:j + 1]
    assert calls[j + 1:] == (["gatebox_hold:60", "games_gone:none", "boxbusy", "restore_icd:0.1.100"] + ran
                             + ["box_state", "local_glides_oos"] + END_OK), calls[j + 1:]


def test_run_step_someone_elses_game_is_never_closed_and_nothing_is_written(step):
    """games_gone.py exit 4 at the first system-ICD install: the step stops; put_back's own games_gone.py
    says 4 again, so nothing is closed, the ICD is not put back, key and demo copy are not touched"""
    rc, out, calls, d3, looks = step(SIM_GAMES_GONE=4)
    assert rc == 1, out[-3000:]
    assert "games_gone.py rc 4" in out and ".124 IS IN USE BY SOMEONE ELSE" in out
    assert not any(c.startswith(("restore_icd", "oosbox")) for c in calls), calls
    assert calls[-7:] == ["gatebox_hold:60", "games_gone:none", "box_state", "local_glides_oos", "kmd_state",
                          "oossum", "gatebox_hold:720"]
    assert "oosbox.py key NOT run" not in out                  # no DOOM 3 piece ran: nothing to say


def test_run_step_someone_elses_game_after_serious_sam_ran_leaves_the_demo_copy_unchecked_and_says_so(step):
    """a Serious Sam piece fails, and at the put-back games_gone.py exits 4 (a game the step did not start):
    nothing is closed, the ICD is not put back, and the demo-copy check does not run - it says so; the hold
    KEPT (the CD key check is not mentioned: no DOOM 3 piece ran, DOOM 3 was dropped 2026-12-28)"""
    n_before = sum(len(MK.pieces(r)) for r in MK.ORDER[:MK.ORDER.index("ss_b")])
    # games_gone.py: 0 before ss_a1's and ss_b's system ICD, then 4 at the put-back
    rc, out, calls, d3, looks = step(SIM_V56K_AA_ROUND=",".join(["0"] * n_before + ["1"]), SIM_GAMES_GONE="0,0,4")
    assert rc == 1, out[-3000:]
    assert calls[-7:] == ["gatebox_hold:60", "games_gone:serioussam.exe", "box_state", "local_glides_oos",
                          "kmd_state", "oossum", "gatebox_hold:720"]
    assert not any(c.startswith(("oosbox", "restore_icd:0.1.100")) for c in calls), calls
    assert "!!! oosbox.py ssdemo NOT run: someone else is using .124" in out
    assert "oosbox.py key" not in out
    assert "the hold is KEPT for 720 min" in out


def test_run_step_never_runs_the_dropped_doom3_cell_on_the_real_path(step):
    """DOOM 3 was dropped by the user (2026-12-28): the whole step on stub tools starts no DOOM 3 cell and
    leaves no DOOM 3 file (the stub would write a guid line into one); the redaction stays tested above"""
    guid = "Zr\\9qrR"
    rc, out, calls, d3, looks = step(SIM_D3_GUID=guid, SIM_ICDLOG_GUID="Qr7")
    assert rc == 0, out[-3000:]
    assert not any("d3_1024" in c or "doom3" in c for c in calls), [c for c in calls if "d3" in c]
    assert d3 == {}, sorted(d3)
    assert guid not in out and "Qr7" not in out and "UNREDACTED" not in calls


# --------------------------------------------------------------------------------------- the step's text
def test_a_real_run_needs_ready_and_the_dry_run_does_not():
    m = re.search(r'^if \[ "\$DRY" != 1 \] && \[ ! -f \$E/READY \]; then$', STEP, re.M)
    assert m and m.start() < STEP.index("arm_in \"$DA\"")


def test_the_put_back_and_the_end_path_keep_their_order():
    pb = _func(STEP, "put_back")
    order = ["$GB hold --by", "$GG --host $HOST --mine $(mine)", "run_step python3 $BB $HOST",
             "$RESTORE --icd $D100 --want $ICDW --local", "$OB $what", "$TG/box_state.py", "$LG"]
    pos = [pb.index(s) for s in order]
    assert pos == sorted(pos)
    end = STEP[STEP.rindex("quiet_signals\necho \"== put back"):]
    order = ["put_back || fail=1", "$KS > $E/kmd_after.txt", "CLEANED=1", "redact_all", "keep_rings",
             "$E/oossum.py $E --glide $SYSG"]
    pos = [end.index(s) for s in order]
    assert pos == sorted(pos)
    oe = _func(STEP, "on_exit")
    assert oe.index("stop_child") < oe.index("put_back") < oe.index("redact_all") < oe.index("end_hold")


# ------------------------------------------------------------------------------- the folder as committed
# a DOOM 3 guid as a game log prints it: never the redaction mark, never the pattern or a format in code
REAL_GUID = re.compile(rb"guid set to (?!<redacted>)[A-Za-z0-9+/=]{6,}")


def _committable():
    """this step's files as git would commit them: tracked, or untracked and not .gitignored"""
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z", "."], cwd=OOS,
                         capture_output=True, check=True).stdout
    return [f.decode() for f in out.split(b"\0") if f]


def test_the_steps_folder_holds_no_unredacted_doom3_guid():
    """review 2026-12-24: hundreds of tracked files elsewhere in the tree carry DOOM 3's 'guid set to' line
    unredacted (not this step's to change - reported, with the command that redacts them). This step's
    own files hold none; after a run the same holds for its DOOM 3 logs (run_step.sh redacts them,
    oossum.py fails the result on one left)"""
    files = _committable()
    assert "run_step.sh" in files and "checks/mksyn_oos.py" in files
    assert [f for f in files if REAL_GUID.search((OOS / f).read_bytes())] == []
    assert REAL_GUID.search(b"x\r\nguid set to Zr9qrR8xAbC\r\n")          # the pattern sees one (synthetic)
    assert not REAL_GUID.search(b"guid set to <redacted>\r\n") and not REAL_GUID.search(b"'guid set to (?!<redacted>)'")


ARM_FILES = ["opengl32_retail_v0.1.106-plain_8b5f1da7.dll", "opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll"]


def _own_files():
    """the step's own files, as written before any run (a run's evidence is not pinned)"""
    return ({".gitignore", "README.md", "run_step.sh", "dryrun.txt", "oos_plan.txt"}
            | {p.name for p in OOS.glob("*.py")} | {p.name for p in OOS.glob("cells_*.json")}
            | {p.name for p in OOS.glob("pieces_*.txt")}
            | {f"checks/{p.name}" for p in (OOS / "checks").iterdir() if p.is_file()})


def test_md5sums_lists_the_arms_first_then_every_text_file_of_the_step():
    """review 2026-12-24: MD5SUMS listed the two DLLs only. It lists them first (each name carries its
    md5), then every text file of the step, so `md5sum -c MD5SUMS` checks the whole folder - the DLLs
    only where they are present (never committed)"""
    lines = [x for x in (OOS / "MD5SUMS").read_text().splitlines() if x.strip() and not x.startswith("#")]
    names = [x.split(None, 1)[1].strip().lstrip("*") for x in lines]
    assert names[:2] == ARM_FILES and len(names) == len(set(names))
    # before a run: exactly the step's own files; after it, MD5SUMS also pins the committed evidence
    assert _own_files() <= set(names[2:]), sorted(_own_files() - set(names[2:]))
    assert set(names) - set(ARM_FILES) <= set(_committable())             # every text file it pins is committable
    for line in lines:
        md5, name = line.split(None, 1)
        p = OOS / name.strip().lstrip("*")
        if p.suffix == ".dll":
            assert md5[:8] in p.name, p.name
            if not p.exists():
                continue                                                  # untracked: not in a plain clone
        assert hashlib.md5(p.read_bytes()).hexdigest() == md5, f"{p.name}: changed since MD5SUMS was written"
