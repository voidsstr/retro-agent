#!/usr/bin/env python3
r"""ue1prof_vmcheck.py - run perf_1221/ue1prof/ue1prof.py's box steps (upload, launch, collect,
cleanup) against the XP build VM instead of .124, with vstarget.exe standing in for the game.

    python3 test/ue1prof_vmcheck.py <local out dir> [--port 19898]

A "round" is two vstarget.exe runs in a row, as a warm-up cell and the profiled cell are: vcrsamp
(--nth 2) must skip the first and sample the second. Everything on the guest stays in
C:\vcrsamp_test, which is created here and removed (and checked gone) at the end; the VM is never
started, stopped or rebooted. The share is not touched (ue1prof.LIBRARY points nowhere).
"""
import argparse
import asyncio
import importlib.util
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent
REPO = TOOL.parents[2]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection, RetroProtocolError   # noqa: E402

REMOTE = r"C:\vcrsamp_test"
SECRET = "retro-agent-secret"          # the fleet's deliberately public convention (CLAUDE.md)


class VMBox:
    """v56k_bench.Box's four calls, against the VM's forwarded agent"""
    def __init__(self, port):
        self.port = port

    async def _conn(self):
        c = RetroConnection("127.0.0.1", self.port)
        await c.connect(SECRET, timeout=20.0)
        return c

    async def cmd(self, command, timeout=60.0):
        c = await self._conn()
        try:
            st, d = await c.send_command(command, timeout=timeout)
            return st, d.decode("ascii", errors="replace")
        finally:
            await c.close()

    async def text(self, command, timeout=60.0):
        st, out = await self.cmd(command, timeout)
        if st != 0:
            raise RetroProtocolError(out.strip())
        return out

    async def upload(self, remote, data):
        c = await self._conn()
        try:
            st, d = await c.send_command(f"UPLOAD {remote}", binary_payload=data)
            if st != 0:
                raise RetroProtocolError(d.decode("ascii", errors="replace"))
        finally:
            await c.close()

    async def download(self, remote):
        c = await self._conn()
        try:
            return await c.command_binary(f"DOWNLOAD {remote}", timeout=120.0)
        except RetroProtocolError:
            return None
        finally:
            await c.close()


def load_ue1prof():
    p = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/ue1prof/ue1prof.py"
    spec = importlib.util.spec_from_file_location("ue1prof_under_test", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


async def ours(b):
    return [p for p in json.loads(await b.text("PROCLIST"))
            if str(p.get("name", "")).lower() in ("vstarget.exe", "vcrsamp.exe")]


async def wait_gone(b, pid, secs):
    for _ in range(secs):
        if not [p for p in await ours(b) if p.get("pid") == pid]:
            return True
        await asyncio.sleep(1)
    return False


async def start_target(b, args):
    """LAUNCH vstarget.exe; -> its pid (LAUNCH answers with cmd.exe's)"""
    before = {p.get("pid") for p in await ours(b)}
    await b.text(f"LAUNCH {REMOTE}\\vstarget.exe {args}")
    for _ in range(20):
        await asyncio.sleep(0.5)
        new = [p for p in await ours(b) if p.get("pid") not in before
               and str(p.get("name", "")).lower() == "vstarget.exe"]
        if new:
            return new[0].get("pid")
    raise SystemExit("vstarget.exe did not start")


async def main_async(out, port):
    out.mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(out)               # ue1prof's module copies: here, and deleted
    u = load_ue1prof()
    b = VMBox(port)
    u.box = lambda: b
    u.HOST, u.VCR = f"127.0.0.1:{port}", REMOTE
    u.EXE_REMOTE = REMOTE + r"\vcrsamp.exe"
    u.HERE = out
    u.LIBRARY = out / "no-library-here"
    u.TITLES = {"vt": {"exe": "vstarget.exe", "delay": 2, "secs": 4, "window": "vstarget spin"}}
    u.WAIT_S = 120
    results = {}
    if (await b.text("PING")).strip() != "PONG":
        raise SystemExit("the VM's agent did not answer PING")
    if await ours(b):
        raise SystemExit(f"vstarget/vcrsamp already running in the guest: {await ours(b)}")
    try:
        top = json.loads(await b.text("DIRLIST C:\\") or "[]")
        if any(str(e.get("name", "")).lower() == "vcrsamp_test" for e in top):
            await b.cmd(f'EXEC cmd /c rd /s /q "{REMOTE}"')
        await b.text(f"MKDIR {REMOTE}")
        await b.upload(REMOTE + r"\vstarget.exe", (HERE / "vstarget.exe").read_bytes())
        results["upload"] = await u.do_upload()
        results["launch"] = await u.do_launch("vt")
        pid1 = await start_target(b, "6 spin")            # the round's warm-up cell
        await wait_gone(b, pid1, 40)
        await asyncio.sleep(2)
        pid2 = await start_target(b, "12 spin")           # the profiled cell
        await wait_gone(b, pid2, 40)
        results["collect"] = await u.do_collect("vt")
        prof = (out / "prof_vt.txt").read_text(errors="replace") if (out / "prof_vt.txt").exists() else ""
        hdr = dict(kv.split("=", 1) for kv in prof.splitlines()[0].split() if "=" in kv) if prof else {}
        info = next((ln for ln in prof.splitlines() if ln.startswith("# vcrsamp v1 ")), "")
        results["sampled_pid"] = hdr.get("pid")
        results["pids"] = [pid1, pid2]
        results["nth_ok"] = hdr.get("pid") == str(pid2) and "instance=2" in info
        results["files"] = sorted(p.name for p in out.iterdir() if p.is_file())
        results["cleanup"] = await u.do_cleanup()
        left = [n for n in json.loads(await b.text(f"DIRLIST {REMOTE}") or "[]")
                if str(n.get("name", "")).lower() == "vcrsamp.exe"
                or str(n.get("name", "")).lower().startswith("ue1prof_")]
        results["left_after_cleanup"] = [n.get("name") for n in left]
    finally:
        for p in await ours(b):
            print(f"still running: {p.get('name')} pid {p.get('pid')} - ending it")
            await b.cmd(f"PROCKILL {p.get('pid')}")
        await asyncio.sleep(2)
        await b.cmd(f'EXEC cmd /c rd /s /q "{REMOTE}"')
        top = json.loads(await b.text("DIRLIST C:\\") or "[]")
        results["removed"] = not any(str(e.get("name", "")).lower() == "vcrsamp_test" for e in top)
        print(json.dumps(results, indent=1, default=str))
    ok = (results.get("upload") == 0 and results.get("launch") == 0 and results.get("collect") == 0
          and results.get("nth_ok") and results.get("cleanup") == 0
          and not results.get("left_after_cleanup") and results.get("removed"))
    print("UE1PROF VM CHECK:", "ok" if ok else "FAILED")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--port", type=int, default=19898)
    a = ap.parse_args()
    return asyncio.run(main_async(Path(a.out), a.port))


if __name__ == "__main__":
    sys.exit(main())
