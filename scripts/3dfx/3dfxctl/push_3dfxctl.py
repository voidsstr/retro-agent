#!/usr/bin/env python3
r"""
push_3dfxctl.py - put the 3dfx Control Panel on a box, and prove it landed.

    python3 push_3dfxctl.py <ip> --deploy --hold     # TEST a build on that box (see below)
    python3 push_3dfxctl.py <ip> --report            # the panel's /report there + its version
    python3 push_3dfxctl.py <ip> --release           # end the test window (FxPanel removed)
    python3 push_3dfxctl.py <ip> --share             # publish to the FLEET, once verified
    python3 push_3dfxctl.py <ip> --deploy            # install on that box only

NOTHING IS PUBLISHED UNLESS YOU SAY --share (2.4.1). Until then --deploy also
copied the exe to the share's `Files\Utility\Retro Automation\3dfx`, the folder agent
1.94.0+ (agent/src/fxpanel.c fxpanel_ensure) copies from at EVERY agent start on
every NT 5.x box with a Banshee/Voodoo3/4/5 - so testing a build on one box
published it, unverified, to all of them at their next start. --no-share is
still accepted and is now what happens anyway.

THE AGENT PUTS THE SHARE'S COPY BACK. fxpanel_ensure copies whenever the box's
C:\RETRO_AGENT\3dfxctl.exe differs from the share's in size or write time, so a
build deployed here alone lasts until the box's next agent start - any reboot,
every safe-reboot of an AA round - and the steps after it silently run the
share's older panel. For a test window, --hold sets
HKLM\Software\RetroAgent\FxPanel = 0 (REG_DWORD, read back): the agent's off
switch, which leaves the box's copy alone ("off (...)" in FxPanelBoot).
--release removes that VALUE with `reg delete ... /v FxPanel /f` and reads the
key back - never REGDELETE, which deletes the whole Software\RetroAgent KEY
(GamesDir, the boot records, every other switch). After --deploy the script
reads the share's copy through /mnt/retro-share and says loudly when it differs
from the build just deployed and the box is not held.

THE VERSION IS CHECKED, not assumed. The panel's /report starts
"3dfx Control Panel <version> report"; every run that prints a report compares
that line with the version of the exe beside this script (its VERSIONINFO) and
exits 3 when they differ - the panel on the box is not this build (the agent
put the share's back, or nothing was deployed). Run --report before each step
of a test plan.

--deploy, through the box's retro agent:
  1. refuses if a 3dfxctl.exe is running there (it may be holding a paced,
     temporary display mode; close it on the box first - never kill it);
  2. UPLOADs the exe to C:\RETRO_AGENT\stage\, copies it to
     C:\RETRO_AGENT\3dfxctl.exe, and DOWNLOADs it back to compare md5 - the
     post-condition, not the copy's return;
  3. puts our icon beside it as C:\RETRO_AGENT\fxpanel.ico (make_icon.py's
     original artwork - not 3dfx's logo since 2027-01-02 - under a NEW path: XP caches
     icons by path) and makes "3dfx Control Panel" shortcuts wearing it in the
     All Users Start Menu and on the All Users desktop, and checks both exist;
  4. runs `3dfxctl.exe /report` there, prints what the panel sees (the driver
     stack, every setting, every override) - DOWNLOAD, never `type` - and
     checks its first line names this build's version.

--share copies the exe and the icon to the share through the box's Z: and
reads both back through the host's /mnt/retro-share (a different mount from
the one written through) - md5, not a size in a `dir` listing. A publish that
cannot be read back is NOT a publish that worked (2.4.2, the review of 2.4.1:
an unreadable mount printed "copied, NOT verified" and then the PUBLISHED
banner, exit 0): --share refuses before anything is copied when the host's
mount is not readable, unless --unverified is given - and then, or when a
read-back fails part-way, the run ends with a "PUBLISHED - NOT VERIFIED"
banner and exit 4.

Nothing here changes a display mode or a driver setting. --hold/--release
change one agent switch and nothing else.
"""
import argparse
import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_REPO = HERE.parents[2]                      # scripts/3dfx/3dfxctl -> repo root
sys.path.insert(0, str(_REPO))
from client.retro_protocol import RetroConnection  # noqa: E402

SECRET = os.environ.get("RETRO_AGENT_SECRET", "retro-agent-secret")
PORT = int(os.environ.get("RETRO_AGENT_PORT", "9898"))
EXE = HERE / "3dfxctl.exe"
ICO = HERE / "fxpanel.ico"                   # our own icon (make_icon.py)
ICO_NAME = "fxpanel.ico"                     # its name on the box and the share
SHARE_DIR = r"Z:\Files\Utility\Retro Automation\3dfx"
# the same folder through the host's read-only CIFS mount (CLAUDE.md: read via
# /mnt, which is a different mount from the one a publish writes through)
SHARE_MNT = Path(os.environ.get("RETRO_SHARE_MNT", "/mnt/retro-share")) / \
    "Files" / "Utility" / "Retro Automation" / "3dfx"
STAGE = r"C:\RETRO_AGENT\stage"
BOXDIR = r"C:\RETRO_AGENT"
TARGET = BOXDIR + r"\3dfxctl.exe"
ICON_TARGET = BOXDIR + "\\" + ICO_NAME
REPORT = BOXDIR + r"\3dfxctl-report.txt"
LNK_NAME = "3dfx Control Panel"
# the agent's off switch for its panel copy (agent/src/fxpanel.c): a REG_DWORD 0
# holds the box's copy; absent, or any other value or type, lets the agent copy
FXPANEL_KEY = r"Software\RetroAgent"
FXPANEL_VALUE = "FxPanel"
HOLD_CMD = f"REGWRITE HKLM {FXPANEL_KEY} {FXPANEL_VALUE} REG_DWORD 0"
RELEASE_CMD = f'EXEC reg delete "HKLM\\{FXPANEL_KEY}" /v {FXPANEL_VALUE} /f'

EXIT_VERSION = 3                             # the box's panel is not this build
EXIT_UNVERIFIED = 4                          # published, but the read-back was impossible
SHARE_RETRY_S = 2                            # a CIFS mount can serve a stale page briefly


def banner(*lines):
    print("!" * 78)
    for ln in lines:
        print("!!! " + ln)
    print("!" * 78)


def exe_version(data):
    """The FileVersion string of the exe's VERSIONINFO (3dfxctl.rc; the panel's
    CTL_VERSION - test_3dfxctl_panel's check_pe holds them equal), or None."""
    key = "FileVersion".encode("utf-16-le") + b"\0\0"
    i = data.find(key)
    if i < 0:
        return None
    j = i + len(key)
    while data[j:j + 2] == b"\0\0":          # the DWORD alignment after the key
        j += 2
    out = []
    while j + 1 < len(data):
        ch = data[j] | (data[j + 1] << 8)
        if ch == 0:
            break
        out.append(chr(ch))
        j += 2
    v = "".join(out)
    return v if v and all(c.isdigit() or c == "." for c in v) else None


def report_version(text):
    """The version a /report's first line names ("3dfx Control Panel 2.4.1 report"), or None."""
    first = (text or "").lstrip("\ufeff").splitlines()[:1]
    if not first:
        return None
    parts = first[0].strip().split()
    if len(parts) == 5 and parts[:3] == ["3dfx", "Control", "Panel"] and parts[4] == "report":
        return parts[3]
    return None


def share_copy(name="3dfxctl.exe", mnt=None):
    """(size, md5) of the share's copy read through the host's mount, or None when
    the mount (or the file) is not there."""
    p = (mnt or SHARE_MNT) / name
    try:
        b = p.read_bytes()
    except OSError:
        return None
    return len(b), hashlib.md5(b).hexdigest()


def share_readable(mnt=None):
    """1 = the host can read the share's publish folder back (its parent, Retro
    Automation - the agents' own update folder, always there on a live share - is a
    directory through the mount). An absent or dead CIFS mount reads as an empty or
    missing directory: not readable."""
    m = mnt or SHARE_MNT
    try:
        return m.parent.is_dir()
    except OSError:
        return False


def check_args(args):
    """The flag combination, or exit with why (nothing is done by default)."""
    if args.share and args.no_share:
        sys.exit("--share and --no-share contradict each other")
    if args.hold and args.release:
        sys.exit("--hold and --release contradict each other")
    if args.report and (args.deploy or args.share):
        sys.exit("--report only reads; --deploy and --share print a report themselves")
    if args.unverified and not args.share:
        sys.exit("--unverified only qualifies --share")
    if not (args.deploy or args.share or args.report or args.hold or args.release):
        sys.exit("nothing to do - say --deploy (this box), --share (the fleet's copy, after "
                 "the build is verified), --report, --hold or --release. Since 2.4.1 nothing "
                 "is published to the share unless --share is given.")


async def txt(conn, cmd, t=120):
    return await conn.command_text(cmd, timeout=t)


async def panel_running(conn):
    procs = await txt(conn, "PROCLIST")
    try:
        data = json.loads(procs)
        rows = data.get("processes", data) if isinstance(data, dict) else data
        return [p for p in rows if str(p.get("name", "")).lower() == "3dfxctl.exe"]
    except (ValueError, AttributeError):
        return ["3dfxctl.exe" in procs.lower()] if "3dfxctl.exe" in procs.lower() else []


async def fxpanel_switch(conn):
    """The box's FxPanel: None = absent; else (type, data) as REGREAD gives it. The
    KEY is read and the value picked out (REGREAD takes a key - CLAUDE.md)."""
    j = json.loads(await txt(conn, f"REGREAD HKLM {FXPANEL_KEY}"))
    for v in j.get("values", []):
        if str(v.get("name", "")).lower() == FXPANEL_VALUE.lower():
            return v.get("type"), v.get("data")
    return None


def held(sw):
    """1 = the agent leaves the box's panel alone (FxPanel REG_DWORD 0)."""
    return sw is not None and sw[0] == "REG_DWORD" and str(sw[1]) == "0"


async def hold(conn):
    await txt(conn, HOLD_CMD)
    sw = await fxpanel_switch(conn)
    if not held(sw):
        sys.exit(f"HKLM\\{FXPANEL_KEY}\\{FXPANEL_VALUE} reads back {sw!r}, not REG_DWORD 0 - "
                 f"NOT held: the agent would put the share's panel back at its next start")
    print(f"held: HKLM\\{FXPANEL_KEY}\\{FXPANEL_VALUE} = REG_DWORD 0 (read back) - the agent "
          f"leaves C:\\RETRO_AGENT\\3dfxctl.exe alone until --release")


async def release(conn):
    out = await txt(conn, RELEASE_CMD)
    sw = await fxpanel_switch(conn)
    if sw is not None:
        sys.exit(f"HKLM\\{FXPANEL_KEY}\\{FXPANEL_VALUE} is still there ({sw!r}) after "
                 f"`reg delete`: {out.strip()}")
    print(f"released: HKLM\\{FXPANEL_KEY}\\{FXPANEL_VALUE} removed (read back absent) - at the "
          f"next agent start the box takes the share's panel again")


async def report(conn):
    await conn.send_command(f'EXEC cmd /c del "{REPORT}" 2>nul', timeout=30)
    # unquoted: EXEC runs it under cmd /c, whose quote stripping breaks a
    # line that starts and ends with a quote (neither path has a space)
    await txt(conn, f"EXEC {TARGET} /report {REPORT}", t=60)
    data = await conn.command_binary(f"DOWNLOAD {REPORT}", timeout=60)
    text = data.decode("latin-1", "replace")
    print("---- 3dfxctl /report ----")
    print(text)
    return text


def version_verdict(text, want):
    """None when the report's version is `want`; else what to say."""
    got = report_version(text)
    if want is None:
        return f"the exe beside this script names no version - the box's panel ({got}) was not checked"
    if got == want:
        return None
    return (f"the panel on the box reports {got or 'no version (no /report?)'}, "
            f"not {want} - the build beside this script")


async def publish(conn, data, ico, md5):
    """Copy the exe and the icon to the share and read each back through the host's
    mount (md5). Returns 0, or EXIT_UNVERIFIED when a read-back was impossible - the
    copy may have been dropped or half-written, and the banner says so."""
    unverified = []
    await txt(conn, r'EXEC cmd /c net use Z: \\192.168.1.122\files /persistent:yes 2>nul')
    zc = await txt(conn, r'EXEC cmd /c if exist Z:\ (echo ZOK) else (echo ZDOWN)')
    if "ZOK" not in zc:
        sys.exit("share Z: is down on the box - NOT published (rerun with the NAS online)")
    await txt(conn, f'EXEC cmd /c md "{SHARE_DIR}" 2>nul')
    for local, name, want in ((data, "3dfxctl.exe", md5),
                              (ico, ICO_NAME, hashlib.md5(ico).hexdigest())):
        await txt(conn, f'EXEC cmd /c copy /Y "{STAGE}\\{name}" "{SHARE_DIR}\\{name}"')
        got = None
        for _ in range(3):                   # the CIFS mount may serve a stale page briefly
            got = share_copy(name)
            if got and got[1] == want:
                break
            await asyncio.sleep(SHARE_RETRY_S)
        if got is None:
            unverified.append(name)
            print(f"share {name}: copied, NOT verified - {SHARE_MNT / name} could not be read here")
        elif got[1] != want:
            sys.exit(f"share {name}: reads back md5 {got[1]} ({got[0]} bytes) through "
                     f"{SHARE_MNT}, not {want} - NOT published")
        else:
            print(f"share {name}: md5 {got[1]} ({got[0]} bytes), read back through {SHARE_MNT}")
    if unverified:
        banner(f"PUBLISHED - NOT VERIFIED: {', '.join(unverified)} could not be read back through "
               f"{SHARE_MNT}.",
               "The copy may have been dropped or half-written (this NAS has done both), and every",
               "NT 5.x box with a Banshee/Voodoo3/4/5 (agent 1.94.0+) copies whatever is there at its",
               "next agent start. Read the share's copy back (md5) before trusting it.")
        return EXIT_UNVERIFIED
    banner("PUBLISHED: every NT 5.x box with a Banshee/Voodoo3/4/5 (agent 1.94.0+) copies",
           "this panel at its next agent start (fxpanel_ensure) - unless held (FxPanel=0).")
    return 0


async def amain(args, connect=RetroConnection):
    check_args(args)
    if not EXE.exists():
        sys.exit(f"missing {EXE} - run `make` first")
    data = EXE.read_bytes()
    md5 = hashlib.md5(data).hexdigest()
    want = exe_version(data)
    if args.share and not args.unverified and not share_readable():
        sys.exit(f"--share refused: the host cannot read the share back through {SHARE_MNT.parent} "
                 f"(mount absent or dead), so the publish could not be verified. Mount it, or say "
                 f"--unverified to publish anyway (the run then ends NOT VERIFIED, exit "
                 f"{EXIT_UNVERIFIED}). Nothing was copied.")
    conn = connect(args.host, PORT)
    await conn.connect(SECRET, timeout=15)
    print(f"connected: {conn.hostname} {conn.os_version}  (3dfxctl.exe {want or '?'}, "
          f"{len(data)} bytes, md5 {md5})")
    rc = 0
    try:
        if args.hold:
            await hold(conn)
        if args.report:
            v = version_verdict(await report(conn), want)
            if v:
                banner(v)
                rc = EXIT_VERSION
        if args.deploy or args.share:
            await txt(conn, f'EXEC cmd /c md "{STAGE}" 2>nul')
            status, resp = await conn.send_command(f"UPLOAD {STAGE}\\3dfxctl.exe",
                                                   binary_payload=data, timeout=120)
            if status == 0xFF:
                sys.exit("UPLOAD failed: " + resp.decode("ascii", "replace"))
            ico = ICO.read_bytes()
            status, resp = await conn.send_command(f"UPLOAD {STAGE}\\{ICO_NAME}",
                                                   binary_payload=ico, timeout=60)
            if status == 0xFF:
                sys.exit("UPLOAD of the icon failed: " + resp.decode("ascii", "replace"))
            print("uploaded to stage.")

        if args.deploy:
            running = await panel_running(conn)
            if running:
                sys.exit("a 3dfxctl.exe is running on the box - close the panel there first "
                         "(it may hold a paced, temporary display mode; do not kill it)")
            await txt(conn, f'EXEC cmd /c copy /Y "{STAGE}\\3dfxctl.exe" "{TARGET}"')
            back = await conn.command_binary(f"DOWNLOAD {TARGET}", timeout=120)
            got = hashlib.md5(back).hexdigest()
            if got != md5:
                sys.exit(f"{TARGET} on the box has md5 {got}, not {md5} - NOT deployed")
            print(f"deployed: {TARGET} md5 {got} (read back)")
            await txt(conn, f'EXEC cmd /c copy /Y "{STAGE}\\{ICO_NAME}" "{ICON_TARGET}"')
            back = await conn.command_binary(f"DOWNLOAD {ICON_TARGET}", timeout=60)
            if back != ico:
                sys.exit(f"{ICON_TARGET} on the box does not match {ICO.name} - NOT deployed")
            print(f"deployed: {ICON_TARGET} (read back)")
            # the shortcuts: a VBS uploaded as a FILE - an echo'd one-liner breaks on '&'
            vbs = ('Set s = CreateObject("WScript.Shell")\r\n'
                   'For Each f In Array("AllUsersPrograms", "AllUsersDesktop")\r\n'
                   f'  Set l = s.CreateShortcut(s.SpecialFolders(f) & "\\{LNK_NAME}.lnk")\r\n'
                   f'  l.TargetPath = "{TARGET}"\r\n'
                   f'  l.WorkingDirectory = "{BOXDIR}"\r\n'
                   f'  l.IconLocation = "{ICON_TARGET},0"\r\n'
                   '  l.Description = "3dfx Control Panel - vsync, SLI/AA, gamma, 2D, refresh, clock"\r\n'
                   '  l.Save\r\n'
                   'Next\r\n')
            await conn.send_command(f"UPLOAD {STAGE}\\mk3dfxlnk.vbs",
                                    binary_payload=vbs.encode("latin-1"), timeout=30)
            await txt(conn, f'EXEC cmd /c cscript //nologo "{STAGE}\\mk3dfxlnk.vbs" & '
                            f'del "{STAGE}\\mk3dfxlnk.vbs"')
            for where in (r"%ALLUSERSPROFILE%\Start Menu\Programs", r"%ALLUSERSPROFILE%\Desktop"):
                chk = await txt(conn, f'EXEC cmd /c if exist "{where}\\{LNK_NAME}.lnk" '
                                      f'(echo LNKOK) else (echo LNKMISS)')
                print(f"shortcut {where}: {'present' if 'LNKOK' in chk else 'MISSING'}")
            v = version_verdict(await report(conn), want)
            if v:
                banner(v, "NOT deployed as asked.")
                rc = EXIT_VERSION
            if not args.share:
                sw = await fxpanel_switch(conn)
                sc = share_copy()
                if held(sw):
                    print(f"FxPanel = 0 on the box: the agent leaves this build in place "
                          f"(--release ends that)")
                elif sc is None:
                    banner(f"the share's copy could not be read ({SHARE_MNT}) and FxPanel is "
                           f"{'absent' if sw is None else sw}:",
                           "if the share holds another build, the agent puts it back at this "
                           "box's next agent start.",
                           "For a test window: --hold (and --release afterwards).")
                elif sc[1] != md5:
                    banner(f"the share holds ANOTHER 3dfxctl.exe ({sc[0]} bytes, md5 {sc[1]}) "
                           f"and FxPanel is {'absent' if sw is None else sw}:",
                           "agent 1.94.0+ puts THAT copy back over this build at the box's "
                           "next agent start (any reboot).",
                           "For a test window: push_3dfxctl.py <ip> --hold, and --release "
                           "afterwards;",
                           "publish with --share only once the build is verified.")
                else:
                    print("the share already holds this build (md5 matches)")
        if args.share:
            prc = await publish(conn, data, ICO.read_bytes(), md5)
            rc = rc or prc
        if args.release:
            await release(conn)
    finally:
        await conn.close()
    return rc


def parse(argv=None):
    ap = argparse.ArgumentParser(description="Put the 3dfx Control Panel on a box (never "
                                 "the share unless --share), and prove it landed.")
    ap.add_argument("host", help="the box's IP (the agent must answer)")
    ap.add_argument("--deploy", action="store_true", help="install on that box (never the share)")
    ap.add_argument("--share", action="store_true",
                    help="publish to the share - every applicable box takes it at its next "
                         "agent start; only once the build is verified")
    ap.add_argument("--unverified", action="store_true",
                    help="with --share: publish even though the host cannot read the share back "
                         "(the run ends NOT VERIFIED, exit 4)")
    ap.add_argument("--no-share", action="store_true",
                    help="accepted for old command lines: nothing is published without --share")
    ap.add_argument("--hold", action="store_true",
                    help="set FxPanel=0 on the box (read back): the agent stops putting the "
                         "share's panel back - a test window")
    ap.add_argument("--release", action="store_true",
                    help="remove FxPanel from the box (reg delete /v, read back)")
    ap.add_argument("--report", action="store_true",
                    help="only run the panel's /report there and check its version")
    return ap.parse_args(argv)


if __name__ == "__main__":
    sys.exit(asyncio.run(amain(parse())))
