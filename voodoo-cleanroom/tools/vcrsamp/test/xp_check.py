#!/usr/bin/env python3
"""xp_check.py - run xp_cases.bat in the XP build VM (XPBUILD, the retro agent
forwarded to 127.0.0.1:19898) and fetch what it wrote, for eval_run.py.

    python3 test/xp_check.py <local out dir> [--port 19898]
    python3 test/eval_run.py <local out dir>/out --target test/vstarget.exe \\
        --exports ntdll.dll=<local out dir>/sys/ntdll.dll --exports kernel32.dll=<...>/kernel32.dll

It touches ONLY C:\\vcrsamp_test in the guest - created here, removed at the end
(and checked gone) - and never starts, stops or reboots the VM. The guest's own
ntdll.dll / kernel32.dll are fetched into <local out dir>/sys for icdprof's
--exports: Microsoft's binaries, for this machine only, never committed.
A vstarget.exe or vcrsamp.exe still running at the end is ended by its PID
(they can only be this script's: nothing else in the guest has those names).
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent
ROOT = TOOL.parents[2]
sys.path.insert(0, str(ROOT))
from client.retro_protocol import RetroConnection   # noqa: E402

REMOTE = r"C:\vcrsamp_test"
SECRET = "retro-agent-secret"          # the fleet's deliberately public convention (CLAUDE.md)


async def text(c, cmd, timeout=60.0):
    st, data = await c.send_command(cmd, timeout=timeout)
    return st, data.decode("ascii", "replace")


async def dirlist(c, path):
    st, out = await text(c, f"DIRLIST {path}")
    if st != 0:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


async def exists(c, parent, name):
    """DIRLIST answers [] - with OK - for a folder that is not there, so a folder
    exists only when its parent's listing names it"""
    return any(str(e.get("name", "")).lower() == name.lower() for e in (await dirlist(c, parent) or []))


async def ours_running(c):
    st, out = await text(c, "PROCLIST")
    procs = json.loads(out) if st == 0 else []
    return [p for p in procs if str(p.get("name", "")).lower() in ("vstarget.exe", "vcrsamp.exe")]


async def main_async(local, port):
    local.mkdir(parents=True, exist_ok=True)
    c = RetroConnection("127.0.0.1", port)
    await c.connect(SECRET, timeout=15.0)
    try:
        st, pong = await text(c, "PING")
        if st != 0 or "PONG" not in pong:
            raise SystemExit(f"the VM's agent did not answer PING: {st} {pong!r}")
        if await exists(c, "C:\\", "vcrsamp_test"):
            print(f"{REMOTE} already there (an earlier run of this script): removing it first")
            await text(c, f'EXEC cmd /c rd /s /q "{REMOTE}"')
        st, out = await text(c, f"MKDIR {REMOTE}")
        assert st == 0, out
        for f in (TOOL / "vcrsamp.exe", HERE / "vstarget.exe"):
            st, data = await c.send_command(f"UPLOAD {REMOTE}\\{f.name}", binary_payload=f.read_bytes())
            assert st == 0, data
        bat = (HERE / "xp_cases.bat").read_text().replace("\r\n", "\n").replace("\n", "\r\n")
        st, data = await c.send_command(f"UPLOAD {REMOTE}\\xp_cases.bat", binary_payload=bat.encode("ascii"))
        assert st == 0, data
        print("running xp_cases.bat in the guest (about 4 minutes) ...", flush=True)
        st, out = await text(c, f"EXECW 900 cmd /c {REMOTE}\\xp_cases.bat", timeout=960.0)
        (local / "execw.txt").write_text(f"status {st}\n{out}")
        listing = await dirlist(c, REMOTE + "\\out") or []
        (local / "out").mkdir(exist_ok=True)
        for e in listing:
            name = e.get("name", "")
            if not name or e.get("is_dir"):
                continue
            data = await c.command_binary(f"DOWNLOAD {REMOTE}\\out\\{name}", timeout=120.0)
            (local / "out" / name).write_bytes(data)
        (local / "sys").mkdir(exist_ok=True)
        for dll in ("ntdll.dll", "kernel32.dll"):
            data = await c.command_binary(f"DOWNLOAD C:\\WINDOWS\\system32\\{dll}", timeout=120.0)
            (local / "sys" / dll).write_bytes(data)
        print(f"fetched {len(listing)} files; ALL.done "
              f"{'present' if (local / 'out' / 'ALL.done').exists() else 'MISSING'}")
    finally:
        left = await ours_running(c)
        for p in left:
            print(f"still running: {p.get('name')} pid {p.get('pid')} - ending it")
            await text(c, f"PROCKILL {p.get('pid')}")
        await asyncio.sleep(2)
        await text(c, f'EXEC cmd /c rd /s /q "{REMOTE}"')
        listed = await exists(c, "C:\\", "vcrsamp_test")
        print(f"{REMOTE} removed: {not listed} (C:\\'s listing names it: {listed}); "
              f"ours still running: {len(await ours_running(c))}")
        await c.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("local")
    ap.add_argument("--port", type=int, default=19898)
    a = ap.parse_args()
    asyncio.run(main_async(Path(a.local), a.port))


if __name__ == "__main__":
    main()
