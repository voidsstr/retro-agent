"""scripts/dosgames/dos_priority.py - staged DOS titles go into _priority.txt by
popularity rank (user directive 2026-12-15: "order the dos game staging by
popularity"), without moving what is listed and without pushing a title line
past the 8191 bytes the agent reads (agent/src/gamesync.c)."""
import importlib.util
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
_spec = importlib.util.spec_from_file_location(
    "dos_priority", os.path.join(REPO, "scripts", "dosgames", "dos_priority.py"))
dp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dp)

RANKS = {"DOS-A": 1, "DOS-B": 2, "DOS-C": 3, "DOS-D": 69, "DOS-E": 70, "DOS-F": 41}
BASE = ["# notes", "Quake3", "", "# DOS", "DOS-A", "DOS-Hand", "DOS-C", "DOS-F",
        "DOS-Tail", "", "Doom3"]


def test_a_ranked_title_goes_before_the_first_higher_rank():
    out, added = dp.insert_by_rank(BASE, ["DOS-A", "DOS-B", "DOS-C"], RANKS)
    assert added == ["DOS-B"]
    # B (2) lands before C (3); the hand-placed unranked line keeps its place
    assert out[4:8] == ["DOS-A", "DOS-Hand", "DOS-B", "DOS-C"]


def test_past_every_rank_it_goes_after_the_last_ranked_not_after_the_tail():
    out, added = dp.insert_by_rank(BASE, ["DOS-E", "DOS-D"], RANKS)
    assert added == ["DOS-D", "DOS-E"]           # rank order, whatever came first
    i = out.index("DOS-F")
    assert out[i + 1:i + 4] == ["DOS-D", "DOS-E", "DOS-Tail"]


def test_an_unranked_title_goes_to_the_end_of_the_dos_block():
    out, added = dp.insert_by_rank(BASE, ["DOS-New"], RANKS)
    assert added == ["DOS-New"]
    assert out[out.index("DOS-Tail") + 1] == "DOS-New"
    assert out[-1] == "Doom3"                    # never past the DOS block


def test_nothing_listed_moves_and_a_rerun_changes_nothing():
    out, added = dp.insert_by_rank(BASE, ["DOS-B", "DOS-D", "DOS-New"], RANKS)
    assert [l for l in out if l in BASE] == BASE
    again, added2 = dp.insert_by_rank(out, ["DOS-B", "DOS-D", "DOS-New"], RANKS)
    assert added2 == [] and again == out


def test_no_dos_block_is_an_error_not_a_guess():
    with pytest.raises(ValueError):
        dp.insert_by_rank(["Quake3"], ["DOS-A"], RANKS)


def test_a_title_past_the_agents_read_is_reported():
    data = b"A\r\n" + b"#" * (dp.PRIORITY_READ_BYTES - 6) + b"\r\nB\r\nC\r\n"
    assert dp.titles_past_read(data) == ["B", "C"]
    assert dp.titles_past_read(b"A\r\nB\r\n") == []
    # a line CUT by the window is not read either
    cut = b"#" * (dp.PRIORITY_READ_BYTES - 2) + b"\r\nDOS-Long\r\n"
    assert dp.titles_past_read(cut) == ["DOS-Long"]


def test_the_read_window_matches_the_validator_and_the_agent():
    v = open(os.path.join(REPO, "scripts", "validate-staged-library.py")).read()
    assert "PRIORITY_READ_BYTES = %d" % dp.PRIORITY_READ_BYTES in v
    g = open(os.path.join(REPO, "agent", "src", "gamesync.c"), encoding="latin-1").read()
    assert "ReadFile(ph, buf, %d," % dp.PRIORITY_READ_BYTES in g


def test_plan_keeps_crlf_and_writes_nothing_for_a_noop(tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    for t in ("DOS-A", "DOS-C", "DOS-B"):
        (lib / t).mkdir()
        (lib / t / "LAUNCH.TXT").write_text("x")
    (lib / "DOS-Unstaged").mkdir()               # no launch.txt: never listed
    (lib / "_priority.txt").write_bytes(b"# x\r\nDOS-A\r\nDOS-C\r\n")
    q = tmp_path / "q.json"
    q.write_text('[{"rank": 1, "lib": "DOS-A"}, {"rank": 2, "lib": "DOS-B"},'
                 ' {"rank": 3, "lib": "DOS-C"}]')
    before, after, added = dp.plan(str(lib), str(q))
    assert added == ["DOS-B"]
    assert after == b"# x\r\nDOS-A\r\nDOS-B\r\nDOS-C\r\n"
    (lib / "_priority.txt").write_bytes(after)
    before, after, added = dp.plan(str(lib), str(q))
    assert added == [] and after == before
