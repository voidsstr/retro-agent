"""push_3dfxctl.py never publishes a panel build by accident, keeps a test build
on the box it is tested on, and checks which panel answered.

Review of panel 2.4.0 (2026-12-16, the panel track's one MAJOR finding): the hw
plan said "deploy with `push_3dfxctl.py 192.168.1.124 --deploy`, do NOT publish
to the share until verified" - and `--deploy` without `--no-share` DID publish:
it copied the exe to `Files\\Utility\\Retro Automation\\3dfx`, the folder agent 1.94.0+
(agent/src/fxpanel.c fxpanel_ensure) copies from at every agent start on every
NT 5.x box with a Banshee/Voodoo3/4/5. And the opposite route failed quietly:
with `--no-share` the box's copy differs from the share's (2.3.0, md5 77d483b4)
in size and write time, so fxpanel_need_copy() put 2.3.0 back at .124's next
agent start - every safe-reboot of an AA round - and the plan's later steps
would have run the old panel.

Since 2.4.1: nothing reaches the share without `--share` (read back through the
host's /mnt mount, md5); `--hold` sets the agent's off switch FxPanel = 0 and
reads it back, `--release` removes the VALUE (`reg delete /v`, never REGDELETE,
which deletes the whole Software\\RetroAgent key); after `--deploy` the script
says loudly when the share holds another build and the box is not held; and
every report's first line is checked against the exe's own version (exit 3).

NO HARDWARE: the connection is a fake (the module's RetroConnection is never
used), the host is TEST-NET-1 (192.0.2.1) and socket creation is blocked.
"""
import asyncio
import hashlib
import importlib.util
import json
import re
import socket
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
CTL = REPO / "scripts" / "3dfx" / "3dfxctl"
SCRIPT = CTL / "push_3dfxctl.py"
HOST = "192.0.2.1"                               # TEST-NET-1: routes nowhere


@pytest.fixture(scope="module")
def push():
    spec = importlib.util.spec_from_file_location("push_3dfxctl", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["push_3dfxctl"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """an internet socket is refused (asyncio's own AF_UNIX self-pipe is not)"""
    real = socket.socket

    class Guard(real):
        def __init__(self, family=-1, type=-1, proto=-1, fileno=None):
            if fileno is None and family in (-1, socket.AF_INET, socket.AF_INET6):
                raise AssertionError("a test reached for the network")
            super().__init__(family, type, proto, fileno)

    def refuse(*a, **k):
        raise AssertionError("a test reached for the network")
    monkeypatch.setattr(socket, "socket", Guard)
    monkeypatch.setattr(socket, "create_connection", refuse)


def _version_of_source():
    m = re.search(r'#define CTL_VERSION\s+"([0-9.]+)"', (CTL / "3dfxctl.c").read_text())
    return m.group(1)


class FakeBox:
    """A box's agent as far as push_3dfxctl.py uses it: files, the FxPanel value,
    the panel's /report, and the share behind Z: (a host directory)."""

    def __init__(self, share_dir, report_version, fx=None, drop_share=False,
                 ignore_regwrite=False, ignore_regdelete=False):
        self.hostname, self.os_version = "FAKEBOX", "5.1"
        self.cmds = []
        self.files = {}
        self.share_dir = share_dir
        self.report_version = report_version
        self.fx = fx                              # None absent, else (type, data)
        self.drop_share = drop_share
        self.ignore_regwrite = ignore_regwrite
        self.ignore_regdelete = ignore_regdelete
        self.closed = False

    async def connect(self, secret, timeout=15):
        return True

    async def close(self):
        self.closed = True

    def _exec(self, cmd):
        m = re.match(r'EXEC cmd /c copy /Y "([^"]+)" "([^"]+)"$', cmd)
        if m:
            src, dst = m.groups()
            if dst.lower().startswith("z:\\"):
                if not self.drop_share:
                    name = dst.rsplit("\\", 1)[1]
                    (self.share_dir / name).write_bytes(self.files[src.lower()])
            else:
                self.files[dst.lower()] = self.files[src.lower()]
            return "        1 file(s) copied."
        if cmd.startswith("EXEC C:\\RETRO_AGENT\\3dfxctl.exe /report "):
            out = cmd.split(" /report ", 1)[1].strip()
            self.files[out.lower()] = (f"3dfx Control Panel {self.report_version} report\r\n"
                                       "lane: ...\r\n").encode("latin-1")
            return ""
        if "if exist Z:\\" in cmd:
            return "ZOK"
        if "LNKOK" in cmd:
            return "LNKOK"
        if cmd.startswith("EXEC reg delete "):
            if not self.ignore_regdelete:
                self.fx = None
            return "The operation completed successfully."
        return ""

    async def command_text(self, cmd, timeout=None):
        self.cmds.append(cmd)
        if cmd == "PROCLIST":
            return json.dumps({"processes": [{"name": "explorer.exe"}]})
        if cmd.startswith("REGREAD "):
            vals = [{"name": "FxPanelBoot", "type": "REG_SZ", "data": "ok: 0 copied"}]
            if self.fx is not None:
                vals.append({"name": "FxPanel", "type": self.fx[0], "data": self.fx[1]})
            return json.dumps({"root": "HKLM", "path": "Software\\RetroAgent",
                               "values": vals, "subkeys": []})
        if cmd.startswith("REGWRITE "):
            parts = cmd.split()
            if not self.ignore_regwrite and len(parts) == 6 and parts[4] == "REG_DWORD":
                self.fx = ("REG_DWORD", int(parts[5], 0))
            return "OK"
        if cmd.startswith("EXEC "):
            return self._exec(cmd)
        raise AssertionError(f"unexpected command {cmd!r}")

    async def command_binary(self, cmd, timeout=None):
        self.cmds.append(cmd)
        assert cmd.startswith("DOWNLOAD "), cmd
        return self.files[cmd[len("DOWNLOAD "):].lower()]

    async def send_command(self, cmd, binary_payload=None, timeout=None):
        self.cmds.append(cmd)
        if cmd.startswith("UPLOAD "):
            self.files[cmd[len("UPLOAD "):].lower()] = binary_payload
            return 0, b"OK"
        if cmd.startswith("EXEC "):
            return 0, self._exec(cmd).encode()
        raise AssertionError(f"unexpected command {cmd!r}")


def run(push, box, argv):
    """amain with `box` as the connection; returns its exit code"""
    def connect(host, port):
        assert host == HOST
        return box
    rc = asyncio.run(push.amain(push.parse([HOST] + argv), connect=connect))
    assert box.closed, "the connection was not closed (Win98 Winsock does not forgive that)"
    return rc


@pytest.fixture
def share(tmp_path, push, monkeypatch):
    d = tmp_path / "share"
    d.mkdir()
    monkeypatch.setattr(push, "SHARE_MNT", d)
    monkeypatch.setattr(push, "SHARE_RETRY_S", 0)
    return d


def _published(box):
    return [c for c in box.cmds if "Retro Automation" in c or "net use Z:" in c]


def test_deploy_alone_never_touches_the_share(push, share, capsys):
    (share / "3dfxctl.exe").write_bytes(b"MZ the share's older panel")
    box = FakeBox(share, _version_of_source())
    assert run(push, box, ["--deploy"]) == 0
    assert _published(box) == [], _published(box)
    assert (share / "3dfxctl.exe").read_bytes() == b"MZ the share's older panel"
    # and it says, loudly, that the agent would put the share's copy back
    out = capsys.readouterr().out
    assert "the share holds ANOTHER 3dfxctl.exe" in out and "--hold" in out
    assert "puts THAT copy back" in out


def test_the_old_no_share_spelling_still_publishes_nothing(push, share):
    box = FakeBox(share, _version_of_source())
    assert run(push, box, ["--deploy", "--no-share"]) == 0
    assert _published(box) == []


def test_a_bare_command_does_nothing_and_says_how_to_publish(push, share):
    with pytest.raises(SystemExit) as e:
        run(push, FakeBox(share, _version_of_source()), [])
    assert "--share" in str(e.value) and "nothing to do" in str(e.value)
    for bad in (["--share", "--no-share"], ["--hold", "--release"], ["--report", "--deploy"]):
        with pytest.raises(SystemExit):
            push.check_args(push.parse([HOST] + bad))


def test_hold_writes_the_agents_off_switch_and_reads_it_back(push, share, capsys):
    box = FakeBox(share, _version_of_source())
    assert run(push, box, ["--deploy", "--hold"]) == 0
    # exactly the five-token REGWRITE (CLAUDE.md: the name is its own argument)
    assert "REGWRITE HKLM Software\\RetroAgent FxPanel REG_DWORD 0" in box.cmds
    assert box.cmds.index("REGWRITE HKLM Software\\RetroAgent FxPanel REG_DWORD 0") < \
        box.cmds.index('EXEC cmd /c copy /Y "C:\\RETRO_AGENT\\stage\\3dfxctl.exe" '
                       '"C:\\RETRO_AGENT\\3dfxctl.exe"'), "held after the copy"
    assert box.fx == ("REG_DWORD", 0)
    out = capsys.readouterr().out
    assert "held:" in out and "the share holds ANOTHER" not in out
    assert _published(box) == []
    # an OK that did not write is caught by the read-back, before anything is deployed
    box = FakeBox(share, _version_of_source(), ignore_regwrite=True)
    with pytest.raises(SystemExit) as e:
        run(push, box, ["--deploy", "--hold"])
    assert "NOT held" in str(e.value)
    assert not any(c.startswith("UPLOAD ") for c in box.cmds)
    # a value of the wrong type does not hold the agent (fxp_reg_dword reads it as 1)
    assert not push.held(("REG_SZ", "0")) and not push.held(None)
    assert not push.held(("REG_DWORD", 1)) and push.held(("REG_DWORD", 0))


def test_release_deletes_the_value_never_the_key(push, share, capsys):
    box = FakeBox(share, _version_of_source(), fx=("REG_DWORD", 0))
    assert run(push, box, ["--release"]) == 0
    assert 'EXEC reg delete "HKLM\\Software\\RetroAgent" /v FxPanel /f' in box.cmds
    assert not any(c.upper().startswith("REGDELETE") for c in box.cmds), \
        "REGDELETE deletes the whole Software\\RetroAgent KEY"
    assert box.fx is None and "released:" in capsys.readouterr().out
    box = FakeBox(share, _version_of_source(), fx=("REG_DWORD", 0), ignore_regdelete=True)
    with pytest.raises(SystemExit) as e:
        run(push, box, ["--release"])
    assert "still there" in str(e.value)
    src = SCRIPT.read_text()
    assert "REGDELETE" not in re.sub(r'r?"""[\s\S]*?"""', "", src).replace("never REGDELETE", "")


def test_share_is_explicit_and_read_back_through_the_mount(push, share, capsys):
    box = FakeBox(share, _version_of_source())
    exe = push.EXE.read_bytes()
    assert run(push, box, ["--share"]) == 0
    assert (share / "3dfxctl.exe").read_bytes() == exe
    assert (share / push.ICO_NAME).read_bytes() == push.ICO.read_bytes()
    out = capsys.readouterr().out
    assert f"md5 {hashlib.md5(exe).hexdigest()}" in out and "PUBLISHED" in out
    # a copy that never landed (gvfs/CIFS dropping a write) is a failure, not "copied"
    (share / "3dfxctl.exe").write_bytes(b"MZ the share's older panel")
    box = FakeBox(share, _version_of_source(), drop_share=True)
    with pytest.raises(SystemExit) as e:
        run(push, box, ["--share"])
    assert "NOT published" in str(e.value)



def test_a_publish_that_cannot_be_read_back_is_never_reported_as_published(push, share, tmp_path,
                                                                           monkeypatch, capsys):
    """Review of panel 2.4.1: when the host could not read /mnt/retro-share, publish()
    printed "copied, NOT verified" - and then the PUBLISHED banner, exit 0. A copy
    through the box's Z: may be dropped or half-written on this NAS, and every NT 5.x
    Voodoo box copies whatever is there at its next agent start. Now --share refuses
    before anything is copied when the mount is not readable, unless --unverified;
    then, or when a read-back fails part-way, the run ends NOT VERIFIED, exit 4."""
    exe = push.EXE.read_bytes()
    gone = tmp_path / "nomount" / "Files" / "Utility" / "Retro Automation" / "3dfx"
    monkeypatch.setattr(push, "SHARE_MNT", gone)
    assert not push.share_readable() and push.share_readable(share)
    box = FakeBox(share, _version_of_source())
    with pytest.raises(SystemExit) as e:
        run(push, box, ["--share"])
    assert "--share refused" in str(e.value) and "--unverified" in str(e.value)
    assert box.cmds == [] and not (share / "3dfxctl.exe").exists(), "copied before refusing"
    # --unverified: published, and said NOT VERIFIED - never the plain banner, never 0
    box = FakeBox(share, _version_of_source())
    assert run(push, box, ["--share", "--unverified"]) == push.EXIT_UNVERIFIED
    assert (share / "3dfxctl.exe").read_bytes() == exe
    out = capsys.readouterr().out
    assert "PUBLISHED - NOT VERIFIED" in out and "!!! PUBLISHED: every" not in out
    # the mount was there at the start and a read-back still failed: the same ending
    monkeypatch.setattr(push, "SHARE_MNT", share)
    monkeypatch.setattr(push, "share_copy", lambda name="3dfxctl.exe", mnt=None: None)
    box = FakeBox(share, _version_of_source())
    assert run(push, box, ["--share"]) == push.EXIT_UNVERIFIED
    assert "PUBLISHED - NOT VERIFIED: 3dfxctl.exe, 3dfxlogo.ico" in capsys.readouterr().out
    # --unverified qualifies --share and nothing else
    with pytest.raises(SystemExit):
        push.check_args(push.parse([HOST, "--deploy", "--unverified"]))

def test_a_panel_of_another_version_on_the_box_exits_3(push, share, capsys):
    want = _version_of_source()
    assert run(push, FakeBox(share, want), ["--report"]) == 0
    assert run(push, FakeBox(share, "2.3.0"), ["--report"]) == push.EXIT_VERSION
    assert f"reports 2.3.0, not {want}" in capsys.readouterr().out
    # a deploy whose report names another build failed its post-condition
    assert run(push, FakeBox(share, "2.3.0"), ["--deploy", "--hold"]) == push.EXIT_VERSION


def test_the_version_checked_is_the_exes_own(push):
    """The committed exe's VERSIONINFO names CTL_VERSION (check_pe holds them equal
    in test_3dfxctl_panel); the report parser reads write_report's first line."""
    assert push.exe_version(push.EXE.read_bytes()) == _version_of_source()
    assert push.exe_version(b"MZ no version block") is None
    assert push.report_version("3dfx Control Panel 2.4.1 report\r\nlane: x") == "2.4.1"
    assert push.report_version("\ufeff3dfx Control Panel 2.3.0 report\n") == "2.3.0"
    assert push.report_version("3dfx Control Panel report") is None
    assert push.report_version("") is None
    src = (CTL / "3dfxctl.c").read_text()
    assert 'fprintf(f, "3dfx Control Panel %s report\\n", CTL_VERSION);' in src
