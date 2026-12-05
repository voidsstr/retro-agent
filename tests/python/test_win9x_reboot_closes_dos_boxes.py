"""A Win9x restart must not stall on an open DOS box (2026-12-05, .243).

safe-reboot.py restarted .243 (Win98 SE) and the box never came back: the
agent kept answering and Windows sat behind a command window that was still
open - Win98 will not shut down past a running DOS VM, and its "terminate it
now?" dialog defaults to No. The fix: win9xclose.py closes every DOS box that
is not the agent's own (WM_CLOSE via WINKEY9X, Y to that dialog) before
REBOOT, refuses when one stays open, and safe-reboot confirms the agent went
away AND came back instead of trusting REBOOT's "OK".

VERIFIED on .243 2026-12-05: a pausing MS-DOS Prompt was left open, safe-reboot
closed it (WM_CLOSE, then Y to the terminate dialog), the agent went down 15 s
after REBOOT and answered again 85 s later - exit 0, nobody at the machine.
"""
import asyncio
import importlib.util
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts", "fleet"))
import win9xclose  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "safe_reboot", os.path.join(REPO, "scripts", "fleet", "safe-reboot.py"))
safe_reboot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(safe_reboot)


def test_win9x_detected_from_greeting():
    assert win9xclose.is_win9x("Win4.10.2222")      # 98 SE
    assert not win9xclose.is_win9x("Win5.1.2600")   # XP
    assert not win9xclose.is_win9x("")


def test_agent_console_is_never_a_target():
    procs = json.dumps([{"name": "RETRO_AGENT.EXE", "pid": 4294000000},
                        {"name": "COMMAND.COM", "pid": 77}])
    mine = win9xclose.agent_pids(procs)
    wins = [{"title": "C:\\WINDOWS\\REGEDIT.EXE /s x", "class": "tty", "pid": 4294000000 - 2**32},
            {"title": "Q2T", "class": "tty", "pid": 77},
            {"title": "Program Manager", "class": "Progman", "pid": 5}]
    assert [w["title"] for w in win9xclose.foreign(wins, mine)] == ["Q2T"]


def test_terminate_dialog_gets_yes_msdos_mode_gets_no():
    assert win9xclose.answer_for("Q2T", {"Q2T"}) == "Y"          # default is No
    assert win9xclose.answer_for("Program Requires MS-DOS Mode", set()) == "N"
    assert win9xclose.answer_for("Something", set()) == "RETURN"


class FakeBox:
    """A Win98 box with one DOS box open; WM_CLOSE raises the terminate
    dialog, Y closes both."""
    def __init__(self, sticky=False):
        self.state = "tty"
        self.sticky = sticky
        self.sent = []

    async def command_text(self, text, timeout=60):
        self.sent.append(text)
        if text == "PROCLIST":
            return json.dumps([{"name": "retro_agent.exe", "pid": 1}])
        if text.startswith("DIRLIST"):
            return json.dumps([{"name": "WINKEY9X.EXE"}])
        if text == "WINLIST":
            w = [{"title": "agent", "class": "tty", "pid": 1}]
            if self.state in ("tty", "dialog"):
                w.append({"title": "Q2T", "class": "tty", "pid": 9})
            if self.state == "dialog":
                w.append({"title": "Q2T", "class": "#32770", "pid": 9})
            return json.dumps({"windows": w, "foreground": {}})
        if text.endswith('"Q2T" CLOSE') and not self.sticky:
            self.state = "dialog"
        if text.endswith('"Q2T" Y'):
            self.state = "none"
        return "OK"


def test_close_dos_boxes_closes_and_answers_yes(monkeypatch):
    async def no_sleep(_):
        return None
    monkeypatch.setattr(win9xclose.asyncio, "sleep", no_sleep)
    box = FakeBox()
    assert asyncio.run(win9xclose.close_dos_boxes(box, log=lambda *_: None)) == []
    assert any(s.endswith('"Q2T" CLOSE') for s in box.sent)
    assert any(s.endswith('"Q2T" Y') for s in box.sent)


def test_close_dos_boxes_reports_what_will_not_close(monkeypatch):
    async def no_sleep(_):
        return None
    monkeypatch.setattr(win9xclose.asyncio, "sleep", no_sleep)
    box = FakeBox(sticky=True)
    assert asyncio.run(win9xclose.close_dos_boxes(box, rounds=3, log=lambda *_: None)) == ["Q2T"]


def test_safe_reboot_closes_before_reboot_and_confirms_the_cycle():
    src = open(os.path.join(REPO, "scripts", "fleet", "safe-reboot.py")).read()
    body = src.split("async def reboot(ip):", 1)[1].split("\nasync def ", 1)[0]
    assert body.index("close_dos_boxes") < body.index("'REBOOT'")
    assert "NOT rebooting" in body
    assert "return await confirm_cycle(a.ip, nine)" in src
    assert "REBOOT DID NOT HAPPEN" in src and "did NOT come back" in src
