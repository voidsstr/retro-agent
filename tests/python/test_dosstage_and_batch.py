"""Regression: DOS staging freshness and COMMAND.COM batch hazards.

Every case here is a defect that was found on the fleet's Win98 box
(192.168.1.243) and verified against its disk state on 2026-08-13.

These are true-source tests: they read agent/src/dosstage.c and the shipped
.BAT files rather than a copy, so the invariant cannot drift away from the code
that ships.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DOSSTAGE_C = os.path.join(ROOT, "agent", "src", "dosstage.c")
DG = os.path.join(ROOT, "scripts", "dosgames")


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


# --------------------------------------------------------------- staging ----

def test_staging_does_not_compare_size_alone():
    """A same-size edit must still reach the box.

    The DOS payload is mostly batch scripts, where the ordinary fix preserves
    length exactly: NETUP.BAT's probe io 0x300 -> 0x320, `goto try4` ->
    `goto try5`, PACKETINT 0x62 -> 0x63. With a size-only compare, publishing
    such a fix left every already-staged box on the broken file forever while
    dosstage_run logged "staged 0 file(s)" and wrote the DosStaged marker as if
    it had worked. The agent's own updater carries a .ver sidecar because it
    learned this once already.
    """
    src = _read(DOSSTAGE_C)
    body = src[src.index("static int copy_if_different"):]
    body = body[:body.index("\n}")]
    assert "CompareFileTime" in body, \
        "copy_if_different still decides on size alone"
    # the old unconditional early-out must be gone
    assert not re.search(r"if\s*\(\s*d\s*==\s*s\s*\)\s*return\s*0", body), \
        "the size-equal early-out is still there"


def test_staging_force_actually_restages():
    """DOSSTAGE force used to only bypass the DosStage=0 enable flag.

    An operator looking at a stale file on a box had no way to replace it short
    of deleting it by hand.
    """
    src = _read(DOSSTAGE_C)
    assert "g_stage_force" in src, "force is not threaded into the copy decision"
    body = src[src.index("static int copy_if_different"):]
    body = body[:body.index("\n}")]
    assert "g_stage_force" in body, \
        "copy_if_different ignores force, so DOSSTAGE force cannot re-stage"


def test_staging_reads_size_and_time_in_one_call():
    """FindFirstFileA already returns both; a second call would double the
    per-file cost of a scan that runs over SMB on a Pentium-1."""
    src = _read(DOSSTAGE_C)
    assert "file_stat_of" in src
    body = src[src.index("static int file_stat_of"):]
    body = body[:body.index("\n}")]
    assert body.count("FindFirstFileA") == 1


# ------------------------------------------------------- COMMAND.COM bat ----

def _shipped_bats():
    return [os.path.join(DG, n) for n in sorted(os.listdir(DG))
            if n.upper().endswith(".BAT")]


def test_no_angle_brackets_in_rem_comments():
    """COMMAND.COM parses redirection on EVERY line, `rem` included.

    DOSGAME.BAT's comment about errorlevel 43 was written with angle brackets;
    COMMAND.COM saw the `>`, skipped the `=` (an argument delimiter and an
    illegal FAT character), and created a 0-byte file named `43` -- once per
    pass through the menu loop, in whatever directory it was standing in.
    RUN.BAT cd's into the game's directory and a batch cd persists into its
    caller, which is why the box grew C:\\43, C:\\KEEN\\43, C:\\DUKE\\43 and
    C:\\GAMES\\HERETIC\\43.
    """
    offenders = []
    for path in _shipped_bats():
        for n, line in enumerate(_read(path).splitlines(), 1):
            if re.match(r"^\s*rem\b", line, re.I) and re.search(r"[<>]", line):
                offenders.append("%s:%d: %s" % (os.path.basename(path), n,
                                                line.strip()))
    assert not offenders, (
        "a rem comment contains an angle bracket, which COMMAND.COM will treat "
        "as a redirect and turn into a stray file:\n  " + "\n  ".join(offenders))


def test_agentrun_does_not_rely_on_a_bare_unc_path():
    """On Windows 9x a bare UNC path is unreadable without an authenticated
    session -- FindFirstFile/copy silently find nothing (hardware-confirmed).

    AGENTRUN.BAT depended on MAPSHARE.BAT, a sibling Run-key entry, having
    already created that session; Run-key order is undefined and MAPSHARE
    itself retries for up to ~53s because the network is not up at logon. So on
    a cold boot the whole share half of the updater was skipped silently.
    """
    src = _read(os.path.join(DG, "AGENTRUN.BAT"))
    assert re.search(r"^net use ", src, re.M), \
        "AGENTRUN.BAT does not establish its own authenticated session"
    assert re.search(r"SET AGSHARE=W:", src), \
        "AGENTRUN.BAT never prefers the mapped drive letter over the UNC path"
    assert "share not readable" in src, \
        "a skipped update is still invisible in the log"


def test_batch_files_have_crlf_and_no_long_lines():
    """DOS reads a batch line into a 128-byte buffer and chops the rest."""
    for path in _shipped_bats():
        raw = open(path, "rb").read()
        for n, line in enumerate(raw.split(b"\n"), 1):
            line = line.rstrip(b"\r")
            assert len(line) <= 126, (
                "%s:%d is %d bytes; COMMAND.COM truncates past 126"
                % (os.path.basename(path), n, len(line)))


# ----------------------------------------------------------- MS-DOS mode ----

def test_msdos_mode_has_its_own_startup_file():
    """Windows runs DOSSTART.BAT, not AUTOEXEC.BAT, for "Restart in MS-DOS mode".

    A box can therefore be perfectly configured at the boot prompt and bare in
    MS-DOS mode - which is what .243 was: the file did not exist at all, so
    MS-DOS mode came up with no path to the DOS tools.
    """
    path = os.path.join(DG, "DOSSTART.BAT")
    assert os.path.exists(path), "no DOSSTART.BAT to deploy"
    src = _read(path)
    assert "C:\\DOSGAME" in src, "DOSSTART.BAT does not put the DOS tools on PATH"
    assert re.search(r"^PATH=", src, re.M), "DOSSTART.BAT sets no PATH"


def test_reference_config_sys_sizes_the_environment():
    """Without SHELL=, real-mode DOS gives COMMAND.COM a 256-byte master
    environment; this box needs ~286 and SET fails SILENTLY past the limit,
    so %DGLOG% expands to nothing and mTCP loses MTCPCFG."""
    src = _read(os.path.join(DG, "CONFIG.SYS.dosbox"))
    m = re.search(r"^SHELL=(\S+)\s+(\S+)\s+.*?/E:(\d+)", src, re.M | re.I)
    assert m, "the reference CONFIG.SYS has no SHELL= line with /E:"
    interp, comspec_dir, envsize = m.groups()
    assert int(envsize) >= 512, "environment is still too small (%s)" % envsize
    # A SHELL= naming an interpreter that is not there is an unbootable machine.
    assert interp.upper().endswith("COMMAND.COM"), interp
    assert comspec_dir, "SHELL= needs the COMSPEC directory as its 2nd argument"
    assert "/P" in src.upper(), "SHELL= without /P does not make the shell permanent"
    # EMM386 is a known cause of a hang on the way into MS-DOS mode.
    assert not re.search(r"^DEVICE.*EMM386", src, re.M | re.I)
    assert re.search(r"^DEVICE=.*HIMEM\.SYS", src, re.M | re.I), "no XMS driver"


def test_agentrun_never_compares_against_a_stale_share_ver():
    """2026-09-25, .243: the share held 1.84.3, the box ran 1.84.2, and
    AGENTRUN logged "already on the share's version". A share.ver left from an
    earlier boot survived a copy that failed at logon and matched agent.ver.
    It must be deleted BEFORE the copy, and a failed copy must say so."""
    src = _read(os.path.join(DG, "AGENTRUN.BAT"))
    lines = [l.strip() for l in src.replace("\r\n", "\n").split("\n")]
    d = lines.index(r"if exist %AGDIR%\share.ver del %AGDIR%\share.ver")
    c = next(i for i, l in enumerate(lines)
             if l.startswith('copy "%AGSHARE%\\retro_agent.exe.ver" %AGDIR%\\share.ver'))
    assert d < c, "share.ver must be deleted before it is re-copied"
    assert "could not copy the share's .ver" in src


def test_agentrun_waits_for_the_network_and_uses_the_long_share_name():
    """The Samba share's 8.3 alias for "Retro Automation" is a hash, so the
    old RETRO_~1 test never matched; and at logon the network is often not up
    yet, so one attempt was usually no attempt."""
    src = _read(os.path.join(DG, "AGENTRUN.BAT"))
    assert not re.search(r"^if exist [EW]:\\Utility\\RETRO_~1", src, re.M)
    assert re.search(r'^if exist "W:\\Files\\Utility\\Retro Automation\\retro_agent\.exe\.ver" goto mapped',
                     src, re.M)
    assert re.search(r"^goto mapit", src, re.M), "the share is retried, not tried once"
    assert re.search(r'^if "%AGTRY%"=="x+" goto nomap', src, re.M), "and the retry is bounded"


def test_agentrun_version_compare_does_not_trust_fc_errorlevel():
    """FC never sets ERRORLEVEL on DOS/Win9x, so `fc a b` + `if not errorlevel 1`
    read every boot as "already on the share's version" and .243 was never
    updated at logon (2026-09-25/26). FIND does set it on Win98."""
    src = _read(os.path.join(DG, "AGENTRUN.BAT"))
    lines = [l.strip().lower() for l in src.splitlines() if not l.strip().lower().startswith("rem")]
    i = next(n for n, l in enumerate(lines) if l.startswith("fc "))
    assert "> " in lines[i], "FC output must go to a file FIND can read"
    assert lines[i + 1].startswith('find /i "no differences"')
    assert lines[i + 2] == "if not errorlevel 1 goto uptodate"


def test_agentrun_share_letter_is_not_where_a_cd_can_land():
    """A second hard disk takes D: and pushes the CD-ROM to E:. AGENTRUN used
    to map the share to E:, and 'if exist E:\\...' on an empty CD drive stops
    the Run-key batch at 'Not ready reading drive E - Abort, Retry, Fail?'
    with no agent started (.243, 2026-09-27). It maps W: now."""
    src = _read(os.path.join(DG, "AGENTRUN.BAT"))
    code = [l for l in src.splitlines() if not l.strip().lower().startswith("rem")]
    body = "\n".join(code)
    assert re.search(r"(?im)^net use W: ", body)
    assert not re.search(r"(?i)\bE:\\", body), "no E: path may remain outside comments"
