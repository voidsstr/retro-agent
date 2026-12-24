"""vcr-kmd D3D HAL (clean-room lane): the Counter-Strike: Source D3DFastSetup harnesses, after 0x11
became what a vcrmp.sys reads an ABSENT Diag\\D3DFastSetup as (2026-12-23, VCR_FS_DEFAULT in
include/vcr_ioctl.h; an older vcrmp.sys reads it as 0).

voodoo-cleanroom/vcr-kmd/evidence/perf_1223/css_fs/css_fs_ab.py and census_run.py drive .124. Here
every agent call, subprocess and sleep is replaced, and a connection attempt fails the test, so
nothing leaves the host. What is pinned:

- css_fs_ab.py gives every boot an explicit word, A 0, B 0x11, A2 0. An absent A would run 0x11 on
  a new miniport, which is B's word. Its read-back accepts a REG_DWORD 0: `int(got or -1)` read one
  back as -1 and refused every explicit 0. Against a model miniport that latches an absent value
  as 0 and as 0x11, the chain runs the same three words and ends with the value removed.
- census_run.py installs the tree's vcrmp.sys with the census vcrdd.dll (tools/deploy_box.py does
  both). It checks the installed miniport's md5, reads the word the miniport latched and compares
  the plays with the chain's arm that ran that word, read from the committed summary.json
  (0 -> A and A2, 0x11 -> B). It no longer always uses arm A. Any other word, a foreign miniport
  or an unreadable chain summary stops it before a play.
"""
import asyncio
import hashlib
import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
CSS_FS = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1223" / "css_fs"
CHAIN_SUMMARY = CSS_FS / "summary.json"


def _load(name, path, monkeypatch):
    # no __pycache__ in the evidence folders
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def no_network(monkeypatch):
    async def refuse(*a, **k):
        raise AssertionError("a harness test tried to open a connection")
    monkeypatch.setattr(asyncio, "open_connection", refuse)


@pytest.fixture
def ab(monkeypatch, no_network):
    return _load("css_fs_ab_under_test", CSS_FS / "css_fs_ab.py", monkeypatch)


@pytest.fixture
def census(monkeypatch, no_network):
    m = _load("census_run_under_test", CSS_FS / "census_run.py", monkeypatch)

    def no_look(*a, **k):
        # box_free runs scripts/fleet/boxbusy.py as a SUBPROCESS, which no_network cannot stop: a real
        # look at .124 (on 2026-12-23 these tests made some while the merge was being fixed). A test that
        # gets that far stubs it; test_boxbusy.py drives the busy and no-answer paths
        raise AssertionError("a real boxbusy.py look at .124")
    monkeypatch.setattr(m, "box_free", no_look)
    return m


# ---------------------------------------------------------------- css_fs_ab.py

def test_the_chain_boots_are_explicit_words(ab):
    assert ab.BOOTS == [("A", 0), ("B", 0x11), ("A2", 0)]
    assert all(isinstance(w, int) for _, w in ab.BOOTS)


@pytest.mark.parametrize("read_back, ok", [(0, True), (0x11, False), (None, False)])
def test_the_read_back_of_an_explicit_zero(ab, monkeypatch, read_back, ok):
    async def text(cmd, timeout=60):
        return "OK"

    async def diag_values():
        return {} if read_back is None else {"D3DFastSetup": read_back}
    monkeypatch.setattr(ab.cb, "text", text)
    monkeypatch.setattr(ab, "diag_values", diag_values)
    if ok:
        assert asyncio.run(ab.set_fastsetup(0)) == {"D3DFastSetup": 0}
    else:
        with pytest.raises(RuntimeError, match="reads back"):
            asyncio.run(ab.set_fastsetup(0))


def _drive_chain(m, monkeypatch, tmp_path, absent_default):
    """the whole chain against a model registry and a model miniport that latches the Diag word at
    each safe-reboot, an absent one as `absent_default`"""
    reg = {"LogLevel": 2}
    latched = {"w": absent_default}

    async def call(cmd, timeout=60, payload=None):
        if cmd.startswith("REGREAD"):
            return 0, json.dumps({"values": [{"name": k, "data": v} for k, v in reg.items()]}).encode()
        if cmd.startswith("REGWRITE"):
            p = cmd.split()
            reg[p[3]] = int(p[5], 0)
            return 0, b"OK"
        if "reg delete" in cmd:
            reg.pop("D3DFastSetup", None)
            return 0, b"The operation completed successfully."
        if "vcrctl.exe info" in cmd:
            return 0, json.dumps({"d3d_fastsetup": latched["w"]}).encode()
        if cmd.startswith("DIRLIST"):
            return 0, json.dumps([{"name": "fsab_d2b.dem"}]).encode()
        return 1, b"ring"

    async def text(cmd, timeout=60):
        return (await call(cmd, timeout))[1].decode()

    def sh(args, timeout, out=None):
        if "safe-reboot.py" in " ".join(map(str, args)):
            latched["w"] = reg.get("D3DFastSetup", absent_default)
        if out:
            Path(out).write_text("ok\n")
        return 0, "ok\n"

    async def play(a):
        return {"tag": a.tag, "ok": True, "fps": 4.47 if latched["w"] == 0x11 else 4.25}

    async def nosleep(s):
        return None
    monkeypatch.setattr(m.cb, "call", call)
    monkeypatch.setattr(m.cb, "text", text)
    monkeypatch.setattr(m, "sh", sh)
    monkeypatch.setattr(m.css_td, "play", play)
    monkeypatch.setattr(m.asyncio, "sleep", nosleep)
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    a = types.SimpleNamespace(out=str(tmp_path), demo="fsab_d2b", secs=75, plays=3, settle=1,
                              hold_min=1, wait_queue=False)
    rc = asyncio.run(m.main(a))
    return rc, json.loads((tmp_path / "summary.json").read_text()), reg


@pytest.mark.parametrize("absent_default", [0, 0x11], ids=["older_vcrmp", "vcrmp_from_2026_12_23"])
def test_the_chain_runs_the_same_words_on_either_miniport(ab, monkeypatch, tmp_path, absent_default):
    rc, s, reg = _drive_chain(ab, monkeypatch, tmp_path, absent_default)
    assert rc == 0, s.get("error")
    assert [(b["tag"], b["fastsetup"], b["fps_median"]) for b in s["boots"]] == [
        ("A", 0, 4.25), ("B", 0x11, 4.47), ("A2", 0, 4.25)]
    assert "D3DFastSetup" not in reg            # removed in the finally, read back absent
    assert s["question"] == "D3DFastSetup 0x11 vs 0 on CS:S de_dust2 timedemo, 800x600x32@120"


# ---------------------------------------------------------------- census_run.py

def test_the_committed_chain_summary_gives_the_arms(census):
    arms = census.chain_arms()
    assert arms == {0: {"A": 4.25, "A2": 4.25}, 0x11: {"B": 4.47}}
    assert census.arm_for(0, arms) == {"A": 4.25, "A2": 4.25}
    assert census.arm_for(0x11, arms) == {"B": 4.47}
    for word in (0x13, None, True, "17"):
        assert census.arm_for(word, arms) is None


def _drive_census(m, monkeypatch, tmp_path, latched, installed_mp=None, already=False):
    tree = tmp_path / "tree"
    (tree / "voodoo-cleanroom/vcr-kmd/out").mkdir(parents=True)
    dll, mp = b"census vcrdd.dll", b"tree vcrmp.sys"
    (tree / "voodoo-cleanroom/vcr-kmd/out/vcrdd.dll").write_bytes(dll)
    (tree / "voodoo-cleanroom/vcr-kmd/out/vcrmp.sys").write_bytes(mp)
    box = {m.VCRDD: dll if already else b"deployed vcrdd.dll", m.VCRMP: b"deployed vcrmp.sys"}
    deploys, plays = [], []

    async def call(cmd, timeout=60, payload=None):
        if cmd.startswith("DOWNLOAD "):
            return 1, box.get(cmd[9:], b"ring")
        return 0, b"OK"

    async def text(cmd, timeout=60):
        return (await call(cmd, timeout))[1].decode()

    async def no_diag():
        return {"LogLevel": 2}

    async def demo(name):
        return True

    async def info():
        return {} if latched is None else {"d3d_fastsetup": latched}

    async def play(a):
        plays.append(a.tag)
        return {"ok": True, "fps": 4.4}

    def sh(cmd, timeout, cwd=None):
        if "deploy_box.py" in " ".join(map(str, cmd)):
            deploys.append(cmd)
            box[m.VCRDD], box[m.VCRMP] = dll, (mp if installed_mp is None else installed_mp)
        return 0, "ok\n"
    monkeypatch.setattr(m.cb, "call", call)
    monkeypatch.setattr(m.cb, "text", text)
    monkeypatch.setattr(m.css_fab, "diag_values", no_diag)
    monkeypatch.setattr(m.css_fab, "demo_present", demo)
    monkeypatch.setattr(m.css_fab, "vcrctl_info", info)
    monkeypatch.setattr(m.css_td, "play", play)
    monkeypatch.setattr(m, "sh", sh)
    # census_run asks scripts/fleet/boxbusy.py (a SUBPROCESS, which the in-process no_network guard
    # cannot stop) before its hold and before each thing it starts: always idle here -
    # tests/python/test_boxbusy.py drives the busy and no-answer paths
    monkeypatch.setattr(m, "box_free", lambda *a, **k: 0)
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    a = types.SimpleNamespace(out=str(tmp_path / "out"), tree=str(tree), want="", wait=False, settle=1,
                              hold_min=1, demo="fsab_d2b")
    rc = asyncio.run(m.main(a))
    s = json.loads((tmp_path / "out" / "summary.json").read_text())
    return rc, s, plays, deploys, hashlib.md5(mp).hexdigest()


@pytest.mark.parametrize("latched, arm", [(0, {"A": 4.25, "A2": 4.25}), (0x11, {"B": 4.47})])
def test_the_census_compares_with_the_arm_that_ran_its_word(census, monkeypatch, tmp_path, latched, arm):
    rc, s, plays, deploys, mp_md5 = _drive_census(census, monkeypatch, tmp_path, latched)
    assert rc == 0, s.get("error")
    assert len(deploys) == 1 and len(plays) == 3
    assert s["d3d_fastsetup"] == latched
    assert s["compare_with"] == {"word": f"0x{latched:x}", "arms": arm}
    assert s["vcrmp_tree"] == s["vcrmp_after"] == mp_md5 != s["vcrmp_before"]
    assert (tmp_path / "out" / f"vcrmp_before_{s['vcrmp_before'][:8]}.sys").exists()


@pytest.mark.parametrize("latched", [0x13, None])
def test_the_census_plays_nothing_for_a_word_no_arm_ran(census, monkeypatch, tmp_path, latched):
    rc, s, plays, deploys, _ = _drive_census(census, monkeypatch, tmp_path, latched)
    assert rc == 1 and plays == []
    assert "no arm of the A/B chain ran" in s["error"]


def test_the_census_stops_on_a_miniport_that_is_not_the_trees(census, monkeypatch, tmp_path):
    rc, s, plays, deploys, mp_md5 = _drive_census(census, monkeypatch, tmp_path, 0x11,
                                                  installed_mp=b"another vcrmp.sys")
    assert rc == 1 and plays == []
    assert "installed vcrmp.sys is" in s["error"] and s["vcrmp_after"] != mp_md5


def test_the_census_already_installed_records_both_drivers(census, monkeypatch, tmp_path):
    rc, s, plays, deploys, _ = _drive_census(census, monkeypatch, tmp_path, 0, already=True)
    assert rc == 0 and deploys == [] and len(plays) == 3
    assert s["vcrdd_after"] == s["vcrdd_before"] and s["vcrmp_after"] == s["vcrmp_before"]


@pytest.mark.parametrize("content", [None, '{"boots": []}', "not json", "[1, 2]"],
                         ids=["missing", "no_boot", "not_json", "a_list"])
def test_the_census_refuses_without_the_chain_before_any_call(census, monkeypatch, tmp_path, content):
    summary = tmp_path / "chain" / "summary.json"
    summary.parent.mkdir()
    if content is not None:
        summary.write_text(content)
    monkeypatch.setattr(census, "CHAIN_SUMMARY", summary)

    async def no_call(*a, **k):
        raise AssertionError("an agent call before the refusal")

    def no_sh(*a, **k):
        raise AssertionError("a subprocess before the refusal")
    monkeypatch.setattr(census.cb, "call", no_call)
    monkeypatch.setattr(census.cb, "text", no_call)
    monkeypatch.setattr(census, "sh", no_sh)
    tree = tmp_path / "tree"
    (tree / "voodoo-cleanroom/vcr-kmd/out").mkdir(parents=True)
    (tree / "voodoo-cleanroom/vcr-kmd/out/vcrdd.dll").write_bytes(b"d")
    (tree / "voodoo-cleanroom/vcr-kmd/out/vcrmp.sys").write_bytes(b"m")
    a = types.SimpleNamespace(out=str(tmp_path / "out"), tree=str(tree), want="", wait=False, settle=1,
                              hold_min=1, demo="fsab_d2b")
    assert asyncio.run(census.main(a)) == 2


def test_the_census_doc_names_the_miniport_and_the_arm(census):
    # the old docstring said the census "changes no register write" and compared with the absent arm
    doc = " ".join(census.__doc__.split())
    assert "deploy_box.py installs the tree's vcrmp.sys too" in doc
    assert "VCR_FS_DEFAULT = 0x11" in doc and "never with arm A by default" in doc
