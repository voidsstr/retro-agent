"""The h5 Glide 094k gate on .124 after its adversarial review (clean-room lane, 2026-12-22).

`voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094k/` times 094k (the H9 fix) against 094i on
the V5 6000. The review found three things; each is pinned here, and each test also shows the
reviewed version was wrong (the reviewed files are kept in that folder's `checks/*.pre-review.txt`).

1. MAJOR - nothing took the game-local glide3x.dll copies away. The allours / +ours lanes stage
   the round's Glide beside five games' exes, and a game-local glide3x.dll beats system32's at load
   time. v56k_bench removes a cell's copy only when its campaign ends normally: not on its rc 3/4/5
   returns, an exception, or v56k_aa_round's cell timeout (which kills it). The gate's EXIT trap and
   end path only REPORTED (local_glides.py). `unstage_glides.py` now deletes a copy whose md5 is
   one of the two arms and nothing else. It waits for a game that holds one and never stops it, lists
   the folder again (the listing decides, not the command's answer), and renames a copy that stays
   held aside. The gate runs it from its end path and from its EXIT trap. Tested against a simulated
   box, through the real adapter's command strings, and by running run_gate.sh itself in a scratch
   repo with python3 replaced by a recorder: a normal end, a failed round, a gate killed mid-round,
   a refused hold, a copy already there.
2. minor - q2_dynamic.py never read gl_ext_multitexture. In id's ref_gl (gl_rsurf.c) only the
   multitexture path re-uploads every lightmap change as the surface's rectangle (H9's path). The
   single-texture path sends dynamic lights and light styles 1-31 as whole 128-texel rows
   (LM_UploadBlock), and only a switchable style (32 and up) as a rectangle. So the review's
   "H9 impossible" is too strong: it is "rarely". The cvar is read as R_Init sees it (config.cfg,
   not autoexec.cfg), and --console reads what Quake II really did from the cells' logs.
3. minor - the gate's header gave the wrong reason for its A B B A design and called it
   interleaved. The reason it gives now (v56k_aa_round starts every cell with the round's
   environment; a cell's --env reaches only the game's launch batch) is checked against the code.

Nothing here talks to a network: the simulated box is in-process, and the gate runs with every
python3 it starts replaced by a shell recorder.
"""
import ast
import asyncio
import hashlib
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
EV = REPO / "voodoo-cleanroom/vcr-kmd/evidence"
G = EV / "perf_1222/glide094k"
GATE = G / "run_gate.sh"
UNSTAGE = G / "unstage_glides.py"
Q2DYN = G / "q2_dynamic.py"
LOCAL = G / "local_glides.py"
PRE_GATE = G / "checks/run_gate.pre-review.txt"
PRE_Q2DYN = G / "checks/q2_dynamic.pre-review.txt"
README = G / "README.md"
AA_ROUND = REPO / "scripts/benchmarks/v56k_aa_round.py"
BENCH = REPO / "scripts/benchmarks/v56k_bench.py"
I094_LOGS = sorted((EV / "perf_1221/glide094i/round").glob("q2_*/quake2-*.log"))



def _mutated(var):
    """The folder's checks/mutate_review.py runs this file with a mutated copy of one tool named in
    an environment variable; unset (always, in the suite) means the real file."""
    path = os.environ.get(var)
    return Path(path).read_text() if path else None


_GATE_TEXT = _mutated("GLIDE094K_MUT_GATE")
_UNSTAGE_TEXT = _mutated("GLIDE094K_MUT_UNSTAGE")
_Q2DYN_TEXT = _mutated("GLIDE094K_MUT_Q2DYN")


def _module(name, path, text):
    spec = importlib.util.spec_from_loader(name, loader=None)
    m = importlib.util.module_from_spec(spec)
    m.__file__ = str(path)
    exec(compile(text, str(path), "exec"), m.__dict__)
    return m


def _unstage_mod():
    return _module("unstage_glides_t", UNSTAGE, _UNSTAGE_TEXT or UNSTAGE.read_text())


def _q2_mod(pre_review=False):
    if pre_review:
        return _module("q2_dynamic_pre", PRE_Q2DYN, PRE_Q2DYN.read_text())
    return _module("q2_dynamic_t", Q2DYN, _Q2DYN_TEXT or Q2DYN.read_text())


# =================================================================== 1. unstage_glides.py
I_MD5, K_MD5, OTHER = "877684c2" + "1" * 24, "1a9c053b" + "2" * 24, "d2c099dc" + "3" * 24
ARMS = {I_MD5: "094i 877684c2", K_MD5: "094k 1a9c053b"}
Q2, Q3, D3 = r"C:\Games\Quake2Complete", r"C:\Games\Quake3-TeamArena", r"C:\Games\Doom3"
RT, TSE = r"C:\Games\ReturnToCastleWolfenstein", r"C:\Games\SeriousSamSecondEncounter\Bin"
LANES = (Q2, Q3, RT, TSE, D3)
GAMES = {Q2: "quake2.exe", Q3: "quake3.exe", RT: "wolfmp.exe", TSE: "serioussam.exe", D3: "doom3.exe"}
# which running image holds which folder's glide3x.dll ON THE BOX: the simulated box's own truth, kept
# apart from the tool's map so a wrong map in the tool shows up as a refused delete
HOLDERS = {Q2: ("quake2.exe",), Q3: ("quake3.exe", "ioquake3.x86.exe"), RT: ("wolfmp.exe", "wolfsp.exe"),
           TSE: ("serioussam.exe",), D3: ("doom3.exe", "doom3_v5.exe"), r"C:\Games\CounterStrike16": ("hl.exe",)}


class SimBox:
    """This test's own simulated box (not the tool's selftest box). files {path: md5}; procs
    {image: PROCLIST answers that still show it, None = it never leaves}; a running image holds its
    folder's files (a delete is refused, a rename allowed unless rename_ok is False). del_lies: the
    delete answers nothing and leaves the file - only a listing can tell."""

    def __init__(self, files=None, procs=None, dead=False, unlistable=(), unreadable=(), rename_ok=True,
                 del_lies=False, proclist=True, folders=None):
        self.files = {k.lower(): v for k, v in (files or {}).items()}
        self.procs = dict(procs or {})
        self.dead, self.rename_ok, self.del_lies, self.proclist = dead, rename_ok, del_lies, proclist
        self.unlistable = {d.lower() for d in unlistable}
        self.unreadable = {p.lower() for p in unreadable}
        self.folders = folders
        self.sent = []

    def _held(self, path):
        d = path.lower().rsplit("\\", 1)[0]
        return any(f.lower() == d and any(i in self.procs for i in imgs) for f, imgs in self.folders.items())

    async def alive(self):
        self.sent.append("PING")
        return not self.dead

    async def running(self):
        self.sent.append("PROCLIST")
        if not self.proclist:
            return None
        now = set(self.procs)
        for img, left in list(self.procs.items()):
            if left is not None:
                if left <= 1:
                    del self.procs[img]
                else:
                    self.procs[img] = left - 1
        return now

    async def names(self, d):
        self.sent.append(f"DIRLIST {d}")
        if d.lower() in self.unlistable:
            return None
        return {p.rsplit("\\", 1)[1] for p in self.files if p.rsplit("\\", 1)[0] == d.lower()} | {"readme.txt"}

    async def md5(self, path):
        self.sent.append(f"DOWNLOAD {path}")
        return None if path.lower() in self.unreadable else self.files.get(path.lower())

    async def delete(self, path):
        self.sent.append(f"DEL {path}")
        if path.lower() in self.files and not self.del_lies and not self._held(path):
            del self.files[path.lower()]
            return ""
        return "" if self.del_lies else "Access is denied."

    async def rename(self, path, name):
        self.sent.append(f"REN {path} {name}")
        new = path.lower().rsplit("\\", 1)[0] + "\\" + name.lower()
        if not self.rename_ok or path.lower() not in self.files or new in self.files:
            return "Access is denied."
        self.files[new] = self.files.pop(path.lower())
        return ""


def _unstage(files=None, wait=300.0, arms=ARMS, **kw):
    m = _unstage_mod()
    box = SimBox(files, folders=HOLDERS, **kw)
    clock = [0.0]

    async def sleep(s):
        clock[0] += s

    lines = []
    rc = asyncio.run(m.unstage(box, arms, wait_s=wait, poll_s=10.0, sleep=sleep, clock=lambda: clock[0],
                               say=lines.append))
    return rc, box, lines, clock[0]


def _never_kills(box):
    for s in box.sent:
        assert not re.search(r"kill|PROCKILL|taskkill|tskill", s, re.I), s


def test_the_folders_are_local_glides_nine_and_every_lane_is_there():
    tree = ast.parse(LOCAL.read_text())
    dirs = next(ast.literal_eval(n.value) for n in ast.walk(tree)
                if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "DIRS" for t in n.targets))
    m = _unstage_mod()
    assert {d.lower() for d in m.FOLDERS} == {d.lower() for d in dirs}
    for lane, img in GAMES.items():
        assert img in m.FOLDERS[lane], (lane, img)
    assert "doom3_v5.exe" in m.FOLDERS[D3]          # the bench's DOOM 3 lane runs DOOM3_V5.exe


def test_an_arm_copy_is_deleted_and_the_folder_listed_again():
    rc, box, lines, _ = _unstage({Q2 + r"\glide3x.dll": K_MD5})
    assert rc == 0 and box.files == {}
    i = box.sent.index(f"DEL {Q2}\\glide3x.dll")
    assert f"DIRLIST {Q2}" in box.sent[i + 1:]       # the listing after the delete is what decides
    assert lines[-1].startswith("UNSTAGE: no game-local glide3x.dll")
    _never_kills(box)


def test_both_arms_are_the_gates_in_every_lane():
    files = {d + r"\glide3x.dll": (I_MD5 if n % 2 else K_MD5) for n, d in enumerate(LANES)}
    rc, box, _, _ = _unstage(files)
    assert rc == 0 and box.files == {}


def test_a_copy_that_is_not_the_gates_is_left_exactly_as_it_is():
    rc, box, lines, _ = _unstage({D3 + r"\glide3x.dll": OTHER, Q2 + r"\glide3x.dll": K_MD5})
    assert rc == 1
    assert box.files == {(D3 + r"\glide3x.dll").lower(): OTHER}
    assert not [s for s in box.sent if s.startswith(("DEL ", "REN ")) and D3 in s]
    assert any("NOT one of the gate's" in x for x in lines)


def test_a_running_game_is_waited_for_and_never_stopped():
    rc, box, lines, waited = _unstage({D3 + r"\glide3x.dll": K_MD5}, procs={"doom3.exe": 3})
    assert rc == 0 and box.files == {}
    assert waited >= 20                              # three PROCLIST answers showed it
    assert box.sent.index(f"DEL {D3}\\glide3x.dll") > max(i for i, s in enumerate(box.sent) if s == "PROCLIST")
    assert not [s for s in box.sent if s.startswith("REN ")]
    _never_kills(box)


def test_a_game_in_another_folder_does_not_hold_this_copy():
    rc, box, _, waited = _unstage({Q2 + r"\glide3x.dll": K_MD5}, procs={"hl.exe": None})
    assert rc == 0 and box.files == {} and waited == 0


def test_a_game_that_never_leaves_gets_its_copy_renamed_aside():
    rc, box, lines, waited = _unstage({D3 + r"\glide3x.dll": K_MD5}, procs={"doom3.exe": None}, wait=60)
    assert rc == 3
    assert box.files == {(D3 + r"\glide3x.dll.unstaged-1a9c053b").lower(): K_MD5}
    assert 60 <= waited <= 80
    assert any("renamed to glide3x.dll.unstaged-1a9c053b" in x for x in lines)
    _never_kills(box)


def test_a_held_copy_that_cannot_be_renamed_is_reported_still_there():
    rc, box, lines, _ = _unstage({D3 + r"\glide3x.dll": K_MD5}, procs={"doom3.exe": None}, wait=30,
                                 rename_ok=False)
    assert rc == 1 and box.files == {(D3 + r"\glide3x.dll").lower(): K_MD5}
    assert any("STILL THERE" in x for x in lines)


def test_the_listing_decides_not_the_delete_answer():
    # the delete says nothing and the file stays: the tool must not call it removed
    rc, box, lines, _ = _unstage({Q2 + r"\glide3x.dll": K_MD5}, del_lies=True)
    assert rc != 0
    assert not any(": removed (" in x for x in lines)               # the tool's "gone" line
    assert (Q2 + r"\glide3x.dll").lower() not in box.files      # renamed out of the way instead


def test_a_renamed_copy_from_an_earlier_run_goes_once_nothing_holds_it():
    aside = D3 + r"\glide3x.dll.unstaged-1a9c053b"
    rc, box, _, _ = _unstage({aside: K_MD5})
    assert rc == 0 and box.files == {}
    rc, box, _, _ = _unstage({aside: K_MD5}, procs={"doom3.exe": None}, wait=20)
    assert rc == 3 and box.files == {aside.lower(): K_MD5}


def test_a_second_held_copy_gets_a_new_aside_name():
    aside = D3 + r"\glide3x.dll.unstaged-1a9c053b"
    rc, box, _, _ = _unstage({D3 + r"\glide3x.dll": K_MD5, aside: K_MD5}, procs={"doom3.exe": None}, wait=20)
    assert rc == 3
    assert box.files == {aside.lower(): K_MD5, (aside + "-2").lower(): K_MD5}


def test_a_dead_agent_is_said_and_nothing_else_is_sent():
    rc, box, lines, _ = _unstage({Q2 + r"\glide3x.dll": K_MD5}, dead=True)
    assert rc == 1 and box.sent == ["PING"]
    assert any("AGENT NOT ANSWERING" in x for x in lines)


def test_a_folder_that_cannot_be_listed_fails_the_run_and_the_rest_is_still_cleaned():
    rc, box, _, _ = _unstage({Q2 + r"\glide3x.dll": K_MD5}, unlistable=[D3])
    assert rc == 1 and box.files == {}


def test_a_copy_that_cannot_be_read_is_not_deleted():
    rc, box, _, _ = _unstage({Q2 + r"\glide3x.dll": K_MD5}, unreadable=[Q2 + r"\glide3x.dll"])
    assert rc == 1 and box.files == {(Q2 + r"\glide3x.dll").lower(): K_MD5}
    assert not [s for s in box.sent if s.startswith("DEL ")]


def test_no_proclist_answer_still_deletes_and_the_listing_still_decides():
    rc, box, _, _ = _unstage({Q2 + r"\glide3x.dll": K_MD5}, proclist=False)
    assert rc == 0 and box.files == {}


class _AgentB:
    """Stands in for v56k_bench.Box under the tool's real adapter: the agent's own answer formats."""

    def __init__(self, listing=None, procs=None, data=b"glide", fail=()):
        self.listing, self.procs, self.data, self.fail = listing or [], procs or [], data, set(fail)
        self.calls = []

    async def cmd(self, c, timeout=None):
        self.calls.append(c)
        return (0, "PONG") if "ping" not in self.fail else (1, "no")

    async def text(self, c, timeout=None):
        self.calls.append(c)
        if c.split()[0].lower() in self.fail:
            raise RuntimeError("agent error")
        if c == "PROCLIST":
            return json.dumps(self.procs)
        return json.dumps(self.listing)

    async def download(self, p):
        self.calls.append(f"DOWNLOAD {p}")
        return self.data

    async def exec_(self, c, timeout=None):
        self.calls.append(c)
        return ""


def test_the_real_adapter_speaks_the_agents_formats_and_deletes_as_v56k_bench_does():
    m = _unstage_mod()
    ab = object.__new__(m.AgentBox)
    ab.b = _AgentB(listing=[{"name": "GLIDE3X.DLL", "is_dir": False, "size": 9, "modified": "x", "hidden": False,
                             "readonly": False}, {"name": "DOOM3.exe", "is_dir": False, "size": 1}],
                   procs=[{"pid": 4, "name": "DOOM3_V5.exe", "threads": 9, "parent_pid": 1}])

    async def go():
        assert await ab.alive() is True
        assert await ab.names(D3) == {"glide3x.dll", "doom3.exe"}
        assert await ab.running() == {"doom3_v5.exe"}
        assert await ab.md5(D3 + r"\glide3x.dll") == hashlib.md5(b"glide").hexdigest()
        await ab.delete(D3 + r"\glide3x.dll")
        await ab.rename(D3 + r"\glide3x.dll", "glide3x.dll.unstaged-1a9c053b")

    asyncio.run(go())
    assert ab.b.calls[-2] == f'cmd /c if exist "{D3}\\glide3x.dll" del /f /q "{D3}\\glide3x.dll"'
    assert ab.b.calls[-1] == f'cmd /c ren "{D3}\\glide3x.dll" "glide3x.dll.unstaged-1a9c053b"'
    # the same delete v56k_bench.unstage_local_glide has used for these files on .124
    assert """'cmd /c if exist "{dest}" del /f /q "{dest}"'""" in BENCH.read_text()
    for c in ab.b.calls:
        assert not re.search(r"kill", c, re.I), c


def test_the_real_adapter_says_none_when_the_agent_cannot_answer():
    m = _unstage_mod()
    ab = object.__new__(m.AgentBox)
    ab.b = _AgentB(fail=("dirlist", "proclist", "ping"))

    async def go():
        assert await ab.alive() is False
        assert await ab.names(D3) is None
        assert await ab.running() is None

    asyncio.run(go())


def test_main_needs_every_arm_and_builds_the_md5s_from_the_files(monkeypatch, tmp_path):
    m = _unstage_mod()
    made = []

    class NoBox:
        def __init__(self, host):
            made.append(host)
            raise RuntimeError("no box in a test")

    monkeypatch.setattr(m, "AgentBox", NoBox)
    monkeypatch.setattr(sys, "argv", ["unstage_glides.py"])
    with pytest.raises(SystemExit) as e:
        m.main()
    assert e.value.code == 2 and not made              # no --arm: refused before any box is made
    seen = {}

    async def fake_unstage(box, arms, wait_s=300.0, **kw):
        seen.update(arms)
        return 0

    a, b = tmp_path / "a.dll", tmp_path / "b.dll"
    a.write_bytes(b"one")
    b.write_bytes(b"two")
    monkeypatch.setattr(m, "AgentBox", lambda host: made.append(host) or object())
    monkeypatch.setattr(m, "unstage", fake_unstage)
    monkeypatch.setattr(sys, "argv", ["unstage_glides.py", "--arm", str(a), "--arm", str(b), "--host", "192.0.2.1"])
    assert m.main() == 0
    assert set(seen) == {hashlib.md5(b"one").hexdigest(), hashlib.md5(b"two").hexdigest()}
    assert made == ["192.0.2.1"]


def test_the_tools_own_selftest_passes():
    m = _unstage_mod()
    assert m.selftest() == 0


# =================================================================== the gate itself, run for real
SHIM = r'''#!/bin/bash
# stands in for python3: records the command and answers like the tool would, talks to nothing
printf '%s\n' "$*" >> "$SHIM_LOG"
case "$*" in
  *v56k_aa_round.py*)
    for r in $SHIM_FAIL_ROUNDS; do case "$*" in *"/$r "*|*"/$r") exit 1;; esac; done
    for r in $SHIM_SLEEP_ROUNDS; do
      case "$*" in *"/$r "*|*"/$r") echo "SLEEPING $r" >> "$SHIM_LOG"; sleep 60; exit 0;; esac
    done
    exit 0;;
  *"deployhold.py hold"*) exit ${SHIM_HOLD_RC:-0};;
  *local_glides.py*) exit ${SHIM_LOCAL_RC:-0};;
  *"q2_dynamic.py --console"*) echo "Q2 console shim"; exit ${SHIM_CONSOLE_RC:-0};;
  *q2_dynamic.py*) echo "Q2 shim"; exit ${SHIM_Q2_RC:-0};;
esac
exit 0
'''
# the four DLLs the gate md5-checks before anything else: linked into the scratch repo, never copied
LINKS = (
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094k/glide3x_h5_094k_c_1a9c053b.dll",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104/opengl32_retail_v0.1.104.dll",
)
GREL = "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094k"


def _gate_repo(tmp, text, q2_logs=()):
    missing = [rel for rel in LINKS if not (REPO / rel).is_file()]
    if missing:
        pytest.skip(f"SKIPPED LOUDLY: the gate md5-checks {missing} first and this tree does not have it - "
                    f"run_gate.sh's end path and EXIT trap were NOT checked")
    root = (tmp / "repo").resolve()
    g = root / GREL
    g.mkdir(parents=True)
    (g / "run_gate.sh").write_text(text)
    for rel in LINKS:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.symlink_to(REPO / rel)
    for rel in q2_logs:
        p = g / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("...using GL_SGIS_multitexture\n")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    bindir = tmp / "bin"
    bindir.mkdir()
    (bindir / "python3").write_text(SHIM)
    (bindir / "python3").chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DRY_", "SHIM_"))}
    env.update(PATH=f"{bindir}:{os.environ['PATH']}", SHIM_LOG=str(tmp / "calls.log"))
    return root, g, env


def _calls(tmp):
    p = tmp / "calls.log"
    return p.read_text().splitlines() if p.exists() else []


def _run_gate(tmp, text=None, kill_in=None, q2_logs=(), **shim):
    """Run the gate with python3 recorded; kill_in=<round>: SIGTERM the whole gate once that round's
    v56k_aa_round is running. Returns (rc, output, recorded calls, abs paths of the two arms)."""
    tmp = tmp.resolve()
    root, g, env = _gate_repo(tmp, text if text is not None else (_GATE_TEXT or GATE.read_text()), q2_logs)
    env.update({f"SHIM_{k.upper()}": str(v) for k, v in shim.items()})
    if kill_in:
        env["SHIM_SLEEP_ROUNDS"] = kill_in
    p = subprocess.Popen(["bash", str(g / "run_gate.sh")], cwd=str(root), env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        if kill_in:
            end = time.time() + 30
            while not any(c == f"SLEEPING {kill_in}" for c in _calls(tmp)):
                assert p.poll() is None and time.time() < end, "the gate never reached " + kill_in
                time.sleep(0.05)
            os.killpg(p.pid, signal.SIGTERM)
        out, _ = p.communicate(timeout=60)
    finally:
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    gi = str(root / "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll")
    gk = str(root / GREL / "glide3x_h5_094k_c_1a9c053b.dll")
    return p.returncode, out, _calls(tmp), (gi, gk)


def _idx(calls, pat, start=0):
    for i in range(start, len(calls)):
        if re.search(pat, calls[i]):
            return i
    return -1


def _unstage_call(arms):
    return re.escape(f"{GREL}/unstage_glides.py --arm {arms[0]} --arm {arms[1]}")


def test_the_end_path_takes_both_arms_away_before_the_icd_and_the_last_check(tmp_path):
    rc, out, calls, arms = _run_gate(tmp_path, fail_rounds="round_b")
    assert rc == 0, out
    assert "!!! a round failed" in out
    u = _idx(calls, _unstage_call(arms))
    assert u > _idx(calls, r"ab_summary\.py") > _idx(calls, r"v56k_aa_round\.py .*round_b") >= 0
    r = _idx(calls, r"restore_icd\.py --icd \S+opengl32_retail_v0\.1\.100\.dll --want aa5b20e2 --local", u)
    lg = _idx(calls, r"local_glides\.py$", r)
    assert r > u and lg > r
    assert _idx(calls, r"box_state\.py --glide d2c099dc --icd aa5b20e2", lg) > lg
    assert calls[-1] == "scripts/fleet/deployhold.py release 192.168.1.124"
    assert sum(bool(re.search(r"unstage_glides\.py", c)) for c in calls) == 1   # the trap does not repeat it


def test_a_gate_killed_mid_round_puts_the_box_back_from_its_exit_trap(tmp_path):
    rc, out, calls, arms = _run_gate(tmp_path, kill_in="round_b")
    k = calls.index("SLEEPING round_b")
    after = calls[k + 1:]
    assert rc != 0
    u = _idx(after, _unstage_call(arms))
    r = _idx(after, r"restore_icd\.py .* --local")
    assert 0 <= u < r, after
    assert after[-1] == "scripts/fleet/deployhold.py release 192.168.1.124"
    assert _idx(after, r"ab_summary\.py|local_glides\.py|v56k_aa_round\.py|v56k_shots\.py") == -1
    assert "putting the box back" in out


def test_a_full_run_reads_quake_iis_path_from_the_rounds_logs_before_the_frames(tmp_path):
    rc, out, calls, arms = _run_gate(tmp_path, q2_logs=["round_b/q2_k1/quake2-allours_1024x768_32_cfg5.log",
                                                       "round_a1/q3_16_i1/quake3-allours_1024x768_16_cfg5.log"])
    assert rc == 0, out
    c = _idx(calls, r"q2_dynamic\.py --console")
    assert c > _idx(calls, r"v56k_aa_round\.py .*round_a2")
    assert c < _idx(calls, r"v56k_shots\.py")
    assert calls[c].endswith(f"{GREL}/round_b/q2_k1/quake2-allours_1024x768_32_cfg5.log")
    assert calls[c].count(".log") == 1 and "quake3-" not in calls[c]                         # Quake II's only
    assert _idx(calls, _unstage_call(arms)) > _idx(calls, r"q2diff\.py")


def test_the_lightmap_path_banners_are_said_and_do_not_stop_the_gate(tmp_path):
    for n, (shim, want) in enumerate((({"q2_rc": 1}, "CANNOT show H9"), ({"q2_rc": 3}, "SINGLE-TEXTURE path"),
                                      ({"console_rc": 3}, "SINGLE-TEXTURE path"),
                                      ({"console_rc": 2}, "could not tell Quake II's lightmap path"))):
        t = tmp_path / str(n)
        t.mkdir()
        rc, out, calls, arms = _run_gate(t, **shim)
        assert rc == 0 and want in out, (shim, out)
        assert _idx(calls, r"v56k_shots\.py") > 0 and _idx(calls, _unstage_call(arms)) > 0


def test_a_refused_hold_or_a_copy_already_there_touches_nothing(tmp_path):
    for n, shim in enumerate(({"hold_rc": 1}, {"local_rc": 1})):
        t = tmp_path / str(n)
        t.mkdir()
        rc, out, calls, _ = _run_gate(t, **shim)
        assert rc == 1, out
        assert _idx(calls, r"unstage_glides|restore_icd|deployhold\.py release|v56k_aa_round") == -1, calls


def test_the_reviewed_gate_never_took_a_copy_away(tmp_path):
    """The review's finding, shown on the reviewed file: neither its end path nor its EXIT trap
    removed a game-local Glide - both only restored the ICD and reported."""
    text = PRE_GATE.read_text()
    a = tmp_path / "a"
    a.mkdir()
    rc, out, calls, _ = _run_gate(a, text=text, fail_rounds="round_b")
    assert _idx(calls, r"unstage_glides|del .*glide3x") == -1
    b = tmp_path / "b"
    b.mkdir()
    rc, out, calls, _ = _run_gate(b, text=text, kill_in="round_b")
    assert _idx(calls, r"unstage_glides|del .*glide3x") == -1


# =================================================================== 2. q2_dynamic.py
def _q2(files, pre_review=False):
    m = _q2_mod(pre_review)
    got = m.walk(lambda n: files.get(n))
    return m, got


def test_gl_ext_multitexture_is_read_with_the_engines_default():
    m, (eff, src, notes, init) = _q2({})
    assert m.DEFAULTS["gl_ext_multitexture"] == "1"          # gl_rmain.c R_Register
    assert m.verdict(eff, init)[0] == "reachable"


def test_multitexture_off_in_config_cfg_is_the_single_texture_path_and_the_reviewed_tool_missed_it():
    files = {"config.cfg": 'set gl_ext_multitexture "0"\n'}
    m, (eff, src, notes, init) = _q2(files)
    state, why, _ = m.verdict(eff, init)
    assert state == "single" and any("whole 128-texel rows" in w for w in why)
    old, (oeff, _, _) = _q2(files, pre_review=True)
    assert old.verdict(oeff)[0] is True                     # the reviewed q2_dynamic said "reachable"


def test_the_renderer_decides_before_autoexec_cfg():
    m, (eff, _, _, init) = _q2({"config.cfg": "set gl_ext_multitexture 1\n", "autoexec.cfg": "gl_ext_multitexture 0\n"})
    state, _, rem = m.verdict(eff, init)
    assert state == "reachable" and any("no effect until a vid_restart" in r for r in rem)
    m, (eff, _, _, init) = _q2({"config.cfg": "set gl_ext_multitexture 0\n", "autoexec.cfg": "set gl_ext_multitexture 1\n"})
    assert m.verdict(eff, init)[0] == "single"
    m, (eff, _, _, init) = _q2({"config.cfg": "exec mt.cfg\n", "mt.cfg": "gl_ext_multitexture 0\n"})
    assert m.verdict(eff, init)[0] == "single"


def test_no_dynamic_lightmaps_outranks_the_path():
    m, (eff, _, _, init) = _q2({"config.cfg": "set gl_ext_multitexture 0\nset gl_dynamic 0\n"})
    assert m.verdict(eff, init)[0] == "not"


def test_report_exit_codes(capsys):
    for files, want in (({}, 0), ({"config.cfg": "set gl_ext_multitexture 0\n"}, 3),
                        ({"autoexec.cfg": "gl_dynamic 0\n"}, 1)):
        m, (eff, src, notes, init) = _q2(files)
        assert m.report(eff, src, notes, init) == want, files
    assert "SINGLE-TEXTURE" in capsys.readouterr().out


def test_console_reads_what_quake_ii_did(tmp_path, capsys):
    m = _q2_mod()
    mt, ign, nf = "...using GL_SGIS_multitexture\n", "...ignoring GL_SGIS_multitexture\n", \
        "...GL_SGIS_multitexture not found\n"
    assert m.console_state("GL_EXTENSIONS: GL_ARB_multitexture GL_SGIS_multitexture\n") is None
    assert m.console_state(ign + mt) == "multitexture"            # the last R_Init (a vid_restart) wins
    assert m.console_state(mt + ign).startswith("single texture")

    def logs(*texts):
        ps = []
        for n, t in enumerate(texts):
            p = tmp_path / f"{len(list(tmp_path.iterdir()))}_{n}.log"
            p.write_text(t)
            ps.append(str(p))
        return ps

    assert m.console(logs(mt, "no console here\n" + mt)) == 0
    assert m.console(logs(mt, ign)) == 3
    assert m.console(logs(nf)) == 3
    assert m.console(logs("nothing\n")) == 2
    assert m.console([]) == 2
    assert m.console([str(tmp_path / "missing.log")]) == 2


def test_console_on_the_094i_gates_own_quake_ii_logs():
    m = _q2_mod()
    assert len(I094_LOGS) == 5, I094_LOGS
    assert m.console([str(p) for p in I094_LOGS]) == 0


def test_q2_dynamics_own_selftest_passes():
    assert _q2_mod().selftest() == 0


# =================================================================== 3. the design's stated reason
def _header(text):
    return "\n".join(line for line in text.splitlines() if line.startswith("#"))


def test_the_gates_stated_reason_for_its_block_design_is_true():
    # v56k_aa_round starts every cell's v56k_bench with the round's environment...
    tree = ast.parse(AA_ROUND.read_text())
    runs = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "run"
            and getattr(getattr(n.func, "value", None), "id", "") == "subprocess"]
    assert runs and not [n.lineno for n in runs if any(k.arg == "env" for k in n.keywords)]
    # ...a cell's --env K=V lands on v56k_bench's command line, which hands it to the game's launch batch...
    spec = importlib.util.spec_from_file_location("v56k_aa_round_t", AA_ROUND)
    sys.path.insert(0, str(AA_ROUND.parent))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    argv = mod.bench_argv(("q2_k1", "quake2:allours", "1024x768", 32, ["--env", "V56K_CLEANROOM_GLIDE=x"]),
                          5, "192.0.2.1", "/tmp/o")
    assert argv[argv.index("--env", argv.index("--depths")) + 1] == "FX_GLIDE_SWAPINTERVAL=0"
    assert "V56K_CLEANROOM_GLIDE=x" in argv
    bench = BENCH.read_text()
    assert 'help="extra environment for the game\'s launch .bat' in bench
    # ...and the Glide a v56k_bench process stages comes from its own environment
    assert re.search(r'CLEANROOM_GLIDE_H5 = Path\(os\.environ\.get\(\s*"V56K_CLEANROOM_GLIDE"', bench)
    # so the gate says that, and calls the timings a block design
    h = _header(_GATE_TEXT or GATE.read_text())
    assert "no env=" in h and "BLOCK design" in h
    assert "reads V56K_CLEANROOM_GLIDE once per process" not in h
    old = _header(PRE_GATE.read_text())
    assert "reads V56K_CLEANROOM_GLIDE once per process" in old and "BLOCK" not in old


def test_the_readme_says_the_same():
    r = README.read_text()
    assert "no `env=`" in r and "block design" in r.lower()
    assert "`v56k_bench` reads `V56K_CLEANROOM_GLIDE` once per process" not in r
    assert "interleaved, on `.124`" not in r
