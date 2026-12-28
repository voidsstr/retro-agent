"""The two deploy tools of 2026-12-21, clean-room lane.

* `voodoo-cleanroom/vcr-kmd/evidence/perf_1221/deploy0104/smoke_check.py` decides whether the V5
  deploy of ICD 0.1.104 + h5 Glide 094i is kept or rolled back. A checker that can only say OK is
  this project's recurring failure, so both refusals are pinned: a cell with no number, and a title
  below its floor (the replaced state's lowest A arm less 3 %). CS 1.6 has no floor (its cells climb
  with run order in every round), and that is pinned too, so nobody adds one that fails at random.
* `voodoo-cleanroom/voodoo2/tools/deploy_glide243.py` replaces the Glide beside Quake II on .243
  (Win98). On a single-threaded Win9x agent it must stay inside the agent-internal commands
  (CLAUDE.md: no EXEC of a shell to read a file), refuse while Quake II holds the DLL, refuse when
  the file there is not the one expected, and read back what it wrote.
"""
import importlib.util
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SMOKE = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/deploy0104/smoke_check.py"
CELLS = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/deploy0104/cells_smoke.json"
DEPLOY = REPO / "voodoo-cleanroom/voodoo2/tools/deploy_glide243.py"


def _smoke():
    spec = importlib.util.spec_from_file_location("smoke_check", SMOKE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _log(values):
    """A v56k_aa_round.py log with one line per (label, fps)."""
    lines = []
    for i, (lab, fps) in enumerate(values, 1):
        lines.append(f"[19:00:{i:02d}]   [{i}/{len(values)}] {lab:14s} quake3:retrogl  1024x768x16  {fps} fps")
    return "\n".join(lines) + "\n"


def _passing(cells, m):
    """Every cell at its title's floor + 1 (or 50 where there is no floor)."""
    out = []
    for c in cells:
        t = c[0].rpartition("_")[0]
        out.append((c[0], round(m.FLOOR.get(t, 49.0) + 1.0, 1)))
    return out


def test_floors_are_the_replaced_states_lowest_a_arm_less_three_percent():
    m = _smoke()
    for t, v in m.A_MIN.items():
        assert m.FLOOR[t] == round(v * 0.97, 1)
    assert "cs" not in m.FLOOR            # CS 1.6 climbs with run order: one cell says only that it ran


def test_a_full_round_at_or_above_every_floor_passes():
    m = _smoke()
    cells = json.loads(CELLS.read_text())
    got, bad = m.check(_log(_passing(cells, m)), cells)
    assert not bad and set(got) == {c[0] for c in cells}


def test_a_cell_with_no_number_fails():
    m = _smoke()
    cells = json.loads(CELLS.read_text())
    vals = [v for v in _passing(cells, m) if v[0] != "q2_a1"]
    _, bad = m.check(_log(vals), cells)
    assert any(b.startswith("q2_a1: no fps") for b in bad)


def test_a_title_below_its_floor_fails_and_names_both_numbers():
    m = _smoke()
    cells = json.loads(CELLS.read_text())
    vals = [(lab, (m.FLOOR["q3_16"] - 0.1) if lab == "q3_16_a1" else fps) for lab, fps in _passing(cells, m)]
    _, bad = m.check(_log(vals), cells)
    assert any("q3_16_a1" in b and str(m.FLOOR["q3_16"]) in b for b in bad)


def test_a_warm_up_is_never_held_to_a_floor():
    m = _smoke()
    cells = json.loads(CELLS.read_text())
    vals = [(lab, 1.0 if lab.endswith("_warm") else fps) for lab, fps in _passing(cells, m)]
    _, bad = m.check(_log(vals), cells)
    assert not bad


def test_the_smoke_cells_are_deployed_lanes_only():
    """Nothing staged beside a game: the deploy's round must measure what system32 now holds."""
    cells = json.loads(CELLS.read_text())
    assert cells and all("ours" not in c[1] for c in cells)
    assert {c[0].rpartition("_")[2] for c in cells} == {"warm", "a1"}


def _code(path):
    """Source with comments, the docstring and string literals blanked, for call checks."""
    s = path.read_text()
    s = re.sub(r'"""[\s\S]*?"""', '""', s)
    s = re.sub(r"#[^\n]*", "", s)
    return s


def test_the_243_deploy_tool_uses_only_agent_internal_commands():
    src = DEPLOY.read_text()
    cmds = set(re.findall(r'send_command\(\s*r?f?"([A-Z_]+)', src)) | set(re.findall(r'command_binary\(\s*r?f?"([A-Z_]+)', src))
    assert cmds and cmds <= {"PROCLIST", "DOWNLOAD", "UPLOAD", "DELETE", "DIRLIST"}, cmds
    assert "EXEC" not in _code(DEPLOY) and "LAUNCH" not in _code(DEPLOY)


# ---- behaviour, against a fake .243 (2026-12-28: every applicable Glide 2 title) ----

def _tool():
    spec = importlib.util.spec_from_file_location("deploy_glide243", DEPLOY)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class _Box:
    """The agent commands the tool sends, over a dict of path -> bytes."""
    def __init__(self, files, procs=()):
        self.files = {k.lower(): v for k, v in files.items()}
        self.procs = list(procs)
        self.sent = []
        self.closed = False

    def conn(self, *a, **k):
        box = self

        class C:
            async def connect(self, *a, **k):
                pass

            async def close(self):
                box.closed = True

            async def send_command(self, cmd, binary_payload=None, timeout=None):
                box.sent.append(cmd.split(" ", 1)[0])
                verb, _, arg = cmd.partition(" ")
                if verb == "PROCLIST":
                    return 0, json.dumps([{"name": n, "pid": 1} for n in box.procs]).encode()
                if verb == "DIRLIST":
                    pre = arg.lower().rstrip("\\") + "\\"
                    ents = [{"name": k[len(pre):], "is_dir": False, "size": len(v)}
                            for k, v in box.files.items() if k.startswith(pre) and "\\" not in k[len(pre):]]
                    return 0, json.dumps(ents).encode()
                if verb == "UPLOAD":
                    box.files[arg.lower()] = binary_payload
                    return 0, b"OK"
                if verb == "DELETE":
                    box.files.pop(arg.lower(), None)
                    return 0, b"OK"
                raise AssertionError(cmd)

            async def command_binary(self, cmd, timeout=None):
                box.sent.append(cmd.split(" ", 1)[0])
                return box.files[cmd.partition(" ")[2].lower()]
        return C()


def _run(tool, box, argv, tmp_path, monkeypatch):
    import argparse
    import asyncio
    monkeypatch.setattr(tool, "RetroConnection", box.conn)
    a = argparse.Namespace(dll=None, title=tool.DEFAULT, remove=False, list=False,
                           archive=str(tmp_path / "keep"), host="x", port=1, expect_now=None)
    for k, v in argv.items():
        setattr(a, k, v)
    return asyncio.run(tool.main(a))


def test_the_243_deploy_tool_refuses_while_the_game_runs(tmp_path, monkeypatch):
    tool = _tool()
    dll = tmp_path / "g.dll"
    dll.write_bytes(b"ours")
    for title, (target, images, _) in tool.TITLES.items():
        box = _Box({}, procs=["C:\\X\\" + images[0]])
        assert _run(tool, box, {"dll": str(dll), "title": title}, tmp_path, monkeypatch) == 3, title
        assert "UPLOAD" not in box.sent and box.closed


def test_the_243_deploy_tool_refuses_an_unexpected_file_before_any_write(tmp_path, monkeypatch):
    tool = _tool()
    dll = tmp_path / "g.dll"
    dll.write_bytes(b"ours")
    t = tool.TITLES["SiNGold"][0]
    box = _Box({t: b"someone else's"})
    assert _run(tool, box, {"dll": str(dll), "title": "SiNGold", "expect_now": "absent"},
                tmp_path, monkeypatch) == 2
    assert box.files[t.lower()] == b"someone else's" and "UPLOAD" not in box.sent


def test_the_243_deploy_tool_reads_back_and_keeps_what_it_replaced(tmp_path, monkeypatch):
    tool = _tool()
    dll = tmp_path / "g.dll"
    dll.write_bytes(b"ours")
    t = tool.TITLES[tool.DEFAULT][0]
    old = b"the 12-23 build"
    box = _Box({t: old})
    assert _run(tool, box, {"dll": str(dll), "expect_now": tool.md5(old)[:8]},
                tmp_path, monkeypatch) == 0
    assert box.files[t.lower()] == b"ours"
    kept = list((tmp_path / "keep").iterdir())
    assert [k.read_bytes() for k in kept] == [old] and kept[0].name.endswith(".dll.original")
    assert box.sent.index("UPLOAD") < len(box.sent) - 1 and box.sent[-1] == "DOWNLOAD"
    assert box.closed, "a graceful close (Win98 Winsock)"


def test_a_marker_title_gets_glide2x_kep_and_the_rollback_removes_both(tmp_path, monkeypatch):
    """Unreal Gold's launcher deletes an unmarked game-local GLIDE2X.DLL (stage-win9x.py)."""
    tool = _tool()
    dll = tmp_path / "g.dll"
    dll.write_bytes(b"ours")
    t = tool.TITLES["UnrealGold"][0]
    mk = tool.marker_of(t)
    assert mk.lower().endswith("\\system\\glide2x.kep")
    box = _Box({})
    assert _run(tool, box, {"dll": str(dll), "title": "UnrealGold", "expect_now": "absent"},
                tmp_path, monkeypatch) == 0
    assert box.files[t.lower()] == b"ours" and box.files[mk.lower()].startswith(b"GLIDE2X.DLL here")
    assert _run(tool, box, {"title": "UnrealGold", "remove": True, "expect_now": tool.md5(b"ours")[:8]},
                tmp_path, monkeypatch) == 0
    assert box.files == {}, "the rollback leaves neither the DLL nor the marker"


def test_only_the_two_deleting_launchers_get_a_marker_and_never_system():
    tool = _tool()
    assert {t for t, v in tool.TITLES.items() if v[2]} == {"UnrealGold", "Carmageddon2"}
    for t, (p, _, _) in tool.TITLES.items():
        assert p.upper().startswith("E:\\GAMES\\") and p.lower().endswith("\\glide2x.dll"), t
