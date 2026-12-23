"""voodoo-cleanroom/voodoo2/tools/timer9xclose.py (clean-room lane, Voodoo 2, .243): the
finished TIMER9X.EXE console is closed once, gracefully, and only when it is exactly the
lane's leftover (the review of 2026-12-23, R2 10). Against a fake agent: no hardware.

What is pinned: without --go nothing is contacted; a running TIMER9X.EXE, any dialog up
before, a TIMER9X window with another title, or a foreign dialog after the close each stop it
with nothing touched; the close is WM_CLOSE through WINKEY9X, the "cannot shut down" dialog
titled like the window gets Y, and the window must be gone after; never PROCKILL or EXEC.
"""
import asyncio
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
T9 = ROOT / "voodoo-cleanroom" / "voodoo2" / "tools" / "timer9xclose.py"
spec = importlib.util.spec_from_file_location("timer9xclose", T9)
t9 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t9)

WIN = {"hwnd": "00000190", "title": t9.TITLE, "class": "tty", "visible": True, "pid": -179333,
       "rect": {"left": 3000, "top": 3000, "right": 3160, "bottom": 3024}}
PM = {"hwnd": "00000104", "title": "Program Manager", "class": "Progman", "pid": -100}


class Box:
    """WINKEY9X CLOSE raises Win98's 'cannot shut down' dialog first (ask=True), Y ends both"""
    def __init__(self, procs=(), wins=(WIN, PM), ask=True, sticky=False, files=("WINKEY9X.EXE",)):
        self.cmds, self.procs, self.wins = [], list(procs), [dict(w) for w in wins]
        self.ask, self.sticky, self.files = ask, sticky, set(files)

    async def command_text(self, cmd):
        self.cmds.append(cmd)
        if cmd == "PROCLIST":
            return json.dumps([{"name": n, "pid": 7} for n in ["KERNEL32.DLL"] + self.procs])
        if cmd == "WINLIST":
            fg = next((w for w in self.wins if w["class"] == "#32770"), PM)
            return json.dumps({"windows": self.wins, "foreground": fg})
        if cmd.startswith("DIRLIST"):
            return json.dumps([{"name": n, "is_dir": False} for n in self.files])
        if cmd.startswith("LAUNCH") and cmd.endswith(" CLOSE") and not self.sticky:
            if self.ask:
                self.wins.append({"hwnd": "1", "title": t9.TITLE, "class": "#32770", "pid": -179333})
            else:
                self.wins = [w for w in self.wins if w["class"] != "tty"]
        if (cmd.startswith("LAUNCH") and cmd.endswith(" Y")) or cmd == "UIKEY Y":
            self.wins = [w for w in self.wins if w["title"] != t9.TITLE]
        return "OK"

    async def send_command(self, cmd, binary_payload=None):
        self.cmds.append(cmd)
        return 1, b"timer9x 1.0 - per-call cost of timeGetTime\r\n"


def drive(box):
    async def nosleep(s):
        pass
    try:
        return asyncio.run(t9.close(box, log=lambda *a: None, sleep=nosleep)), None
    except t9.Refused as e:
        return None, str(e)


def verbs(box):
    return [c.split()[0] for c in box.cmds]


def test_the_dry_run_contacts_nothing(capsys):
    assert t9.main([]) == 0
    out = capsys.readouterr().out
    assert "nothing contacted" in out and "deployhold" in out and "CLOSE" in out
    assert len(t9.winkey_line("CLOSE")) < 127 and len(t9.winkey_line("Y")) < 127


def test_the_leftover_is_closed_and_the_dialog_answered_y():
    box = Box()
    rec, err = drive(box)
    assert err is None and rec["result"] == "closed", (err, rec)
    assert rec["timer9x_txt"].startswith("timer9x 1.0")
    assert [s for s in rec["steps"]] == [t9.winkey_line("CLOSE"), "UIKEY Y"]
    assert "PROCKILL" not in verbs(box) and "EXEC" not in verbs(box)
    assert verbs(box)[:3] == ["PING", "PROCLIST", "WINLIST"]
    assert not [w for w in rec["after"] if "TIMER9X" in w["title"].upper()]
    # a console that closes at once needs no Y
    rec, err = drive(Box(ask=False))
    assert err is None and rec["result"] == "closed" and rec["steps"] == [t9.winkey_line("CLOSE")]


def test_nothing_is_closed_unless_it_is_exactly_the_leftover():
    for box, word in ((Box(procs=["C:\\RETRO_AGENT\\TIMER9X.EXE"]), "running"),
                      (Box(wins=(WIN, PM, {"title": "Quake 2", "class": "#32770", "pid": 3})), "dialog is up"),
                      (Box(wins=(dict(WIN, title="C:\\RETRO_~1\\TIMER9X.EXE 500 C:\\X.TXT"), PM)), "not the recorded")):
        rec, err = drive(box)
        assert err and word in err, (word, err)
        assert not [c for c in box.cmds if c.startswith(("LAUNCH", "UIKEY", "PROCKILL", "EXEC"))], box.cmds
    rec, err = drive(Box(wins=(PM,)))
    assert err is None and rec["result"].startswith("nothing to close")


def test_a_window_that_does_not_close_is_reported_still_open():
    rec, err = drive(Box(sticky=True))
    assert err is None and rec["result"].startswith("STILL OPEN")
    assert len(rec["steps"]) == t9.ROUNDS


def test_a_foreign_dialog_after_the_close_is_left_alone():
    box = Box(ask=False)
    real = box.command_text

    async def foreign(cmd):
        r = await real(cmd)
        if cmd.startswith("LAUNCH") and cmd.endswith(" CLOSE"):
            box.wins.append({"title": "Error", "class": "#32770", "pid": 5})
        return r
    box.command_text = foreign
    box.wins = [dict(WIN), PM]
    box.sticky = True
    rec, err = drive(box)
    assert err and "not TIMER9X's" in err
    assert not [c for c in box.cmds if c.startswith("UIKEY") or c.endswith(" Y")]
