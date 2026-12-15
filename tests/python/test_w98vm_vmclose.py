"""scripts/vm/win98/vmclose.py - never GLRESET under a game that still owns the Voodoo.

2026-12-15: close_all() closes DOS boxes and dialogs only, so Thief Gold - a
Win32 Direct3D game that a .pif's 'start /w' was waiting on - was still drawing
on the Voodoo 2 when GLRESET opened Glide on the same board, and 86Box stopped
the whole VM with 'Fatal error: intrCtrl write 3f959a8b'. vmclose now refuses
GLRESET (exit 1, naming the program) while anything outside C:\\WINDOWS and
C:\\RETRO_AGENT is still running.
"""
import asyncio
import importlib.util
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = os.path.join(REPO, "scripts", "vm", "win98")
sys.path.insert(0, D)
spec = importlib.util.spec_from_file_location("vmclose", os.path.join(D, "vmclose.py"))
vc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vc)

# what PROCLIST reports on an idle Win98 guest, as sweep.procs() lower-cases it
SYSTEM = {"kernel32.dll": 1, "c:\\windows\\explorer.exe": 2, "c:\\windows\\system\\ddhelp.exe": 3,
          "c:\\windows\\system\\mmtask.tsk": 4, "c:\\retro_agent\\retro_agent.exe": 5,
          "c:\\retro_agent\\winkey9x.exe": 6}


class _Conn:
    closed = False

    async def close(self):
        self.closed = True


def _run(procs, monkeypatch):
    calls, conn = [], _Conn()

    async def connect(*_a, **_k):
        return conn

    async def ensure_helpers(_c):
        return None

    async def agent_pids(_c):
        vc.sweep.AGENT_PIDS.add(5)

    async def close_all(_c):
        calls.append("close_all")
        return []

    async def proclist(_c):
        return dict(procs)

    async def glreset(_c):
        calls.append("glreset")
        return "OK"

    for name, fn in (("connect", connect), ("ensure_helpers", ensure_helpers),
                     ("agent_pids", agent_pids), ("close_all", close_all),
                     ("procs", proclist), ("glreset", glreset)):
        monkeypatch.setattr(vc.sweep, name, fn)
    monkeypatch.setattr(vc.sweep, "AGENT_PIDS", set())
    rc = asyncio.run(vc.main())
    assert conn.closed, "the agent connection must be closed gracefully on every path (Win98 RST crash)"
    return rc, calls


def test_a_game_still_running_blocks_glreset(monkeypatch, capsys):
    rc, calls = _run(dict(SYSTEM, **{"c:\\games\\thiefgold\\thief.exe": 9}), monkeypatch)
    assert "glreset" not in calls
    assert rc == 1
    out = capsys.readouterr().out
    assert "GLRESET NOT RUN" in out and "thief.exe" in out


def test_with_only_windows_and_the_agent_left_glreset_runs(monkeypatch):
    rc, calls = _run(SYSTEM, monkeypatch)
    assert calls == ["close_all", "glreset", "close_all"]
    assert rc == 0


def test_a_game_on_another_drive_counts_too():
    # .243's GamesDir is E:\GAMES
    assert vc.still_running({"e:\\games\\jediknightdf2\\jk.exe": 1, "kernel32.dll": 2}) == [
        "e:\\games\\jediknightdf2\\jk.exe"]
