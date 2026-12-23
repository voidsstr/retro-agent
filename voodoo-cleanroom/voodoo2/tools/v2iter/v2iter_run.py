#!/usr/bin/env python3
"""v2iter_run.py - run V2ITER.EXE on a Win98 box over the retro agent, once per configuration,
and bring every frame and the FPU log back (README.md beside this file). A copy of
../v2dither/v2dith_run.py with V2ITER's image name, frame count and file names.

  python3 v2iter_run.py --host 192.168.1.243 --out <dir> \\
      --run g2_3dfx:2:system: \\
      --run g2_ours:2:<path to glide2x.dll>:

A run is LABEL:API:DLL:ENV[;ENV...]. DLL "system" stages nothing beside the exe, so the SYSTEM
folder's Glide loads; anything else is a local file put beside the exe as glide<API>x.dll for that
run (read back by md5 first) and deleted after it. Every run's batch CLEARS SSTH3_ALPHADITHERMODE
and FX_GLIDE_NO_DITHER_SUB before setting its own, so "unset" means unset in the process
environment (the registry and voodoo2.ini, which both Glides also read, are recorded before and
after in runs_<stamp>.json, never changed).

Win9x rules it keeps (CLAUDE.md): one connection, closed gracefully; agent-internal commands and
LAUNCH only - no EXEC; DOWNLOAD to read a file; the LAUNCH line under 127 characters; a run is
started only with no V2ITER.EXE running and no #32770 dialog up; a faulted program is never killed
(the run stops and says so). The scratch folder is deleted at the end unless --keep.
"""
import argparse
import asyncio
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, ROOT)
from client.retro_protocol import RetroConnection  # noqa: E402

SHELL_9X = r"C:\WINDOWS\COMMAND.COM /E:4096 /C"
IMAGE = "V2ITER.EXE"
SCENES = 21          # v2iter 3: frames 0-14 scene A, 15-20 scene B (points and lines)
CLEARED = ("SSTH3_ALPHADITHERMODE", "FX_GLIDE_NO_DITHER_SUB")
REG_KEYS = (r"Software\3Dfx Interactive\Voodoo2\Glide", r"Software\3Dfx Interactive\Voodoo2")
INI_DIRS = (r"C:\WINDOWS", r"C:\WINDOWS\SYSTEM", r"C:\WINDOWS\COMMAND", "C:\\", r"C:\RETRO_AGENT")


def md5(b):
    return hashlib.md5(b).hexdigest()


def parse_run(text):
    parts = text.split(":", 3)
    if len(parts) != 4:
        raise SystemExit("--run wants LABEL:API:DLL:ENV, got %r" % text)
    label, api, dll, env = parts
    if not label or api not in ("2", "3") or not dll:
        raise SystemExit("--run wants LABEL:API:DLL:ENV, got %r" % text)
    env = [tuple(kv.split("=", 1)) for kv in env.split(";") if kv]
    if dll != "system":
        dll = os.path.abspath(dll)
        if not os.path.isfile(dll):
            raise SystemExit("no such DLL: %s" % dll)
    return {"label": label, "api": int(api), "dll": dll, "env": env}


class Box:
    def __init__(self, c):
        self.c = c

    async def cmd(self, text, **kw):
        return await self.c.send_command(text, **kw)

    async def ok(self, text, **kw):
        st, d = await self.cmd(text, **kw)
        if st == 0xFF:
            raise RuntimeError("%s -> %s" % (text[:70], d[:200]))
        return d

    async def read(self, path):
        st, d = await self.cmd("DOWNLOAD " + path, timeout=180.0)
        if st == 1 or (st == 0 and d and not d.startswith(b"ERR")):
            return d
        return None

    async def listing(self, folder):
        st, d = await self.cmd("DIRLIST " + folder)
        if st == 0xFF:
            return None
        try:
            return json.loads(d)
        except ValueError:
            return None

    async def exists(self, path):
        folder, name = path.rstrip("\\").rsplit("\\", 1)
        lst = await self.listing(folder + "\\" if folder.endswith(":") else folder)
        return bool(lst) and any(e.get("name", "").lower() == name.lower() for e in lst)

    async def put(self, path, data):
        await self.ok("UPLOAD " + path, binary_payload=data, timeout=180.0)
        back = await self.read(path)
        if back is None or md5(back) != md5(data):
            raise RuntimeError("UPLOAD %s did not land" % path)

    async def gone(self, path):
        await self.cmd("DELETE " + path)
        if await self.exists(path):
            raise RuntimeError("could not delete %s" % path)

    async def procs(self):
        st, d = await self.cmd("PROCLIST")
        j = json.loads(d)
        lst = j if isinstance(j, list) else j.get("processes", [])
        return [p["name"].split("\\")[-1].upper() for p in lst]

    async def dialogs(self):
        st, d = await self.cmd("WINLIST")
        if st == 0xFF:
            return ["WINLIST failed"]
        j = json.loads(d)
        wins = j if isinstance(j, list) else j.get("windows", [])
        return [w for w in wins if w.get("class") == "#32770"]


async def box_state(box, extra_files):
    """what both Glides can read besides the environment, and the files that must not change"""
    st = {"when": time.strftime("%Y-%m-%dT%H:%M:%S"), "registry": {}, "voodoo2_ini": {}, "files": {}}
    for key in REG_KEYS:
        s, d = await box.cmd("REGREAD HKLM " + key)
        st["registry"][key] = d.decode("latin-1", "replace") if s != 0xFF else "ERROR " + d.decode("latin-1", "replace")
    for folder in INI_DIRS:
        lst = await box.listing(folder)
        st["voodoo2_ini"][folder] = None if lst is None else \
            [e["name"] for e in lst if e.get("name", "").lower() == "voodoo2.ini"]
    for path in extra_files:
        data = await box.read(path)
        st["files"][path] = None if data is None else {"md5": md5(data), "size": len(data)}
    return st


async def quiet(box):
    """no V2ITER running and no dialog up - or raise"""
    if IMAGE in await box.procs():
        raise RuntimeError("V2ITER.EXE is still running")
    dl = await box.dialogs()
    if dl:
        raise RuntimeError("a dialog is up: %s" % json.dumps(dl)[:300])


def batch(work, api, tag, env):
    lines = ["@echo off", "set FX_GLIDE_NO_SPLASH=1"]
    lines += ["set %s=" % n for n in CLEARED]
    lines += ["set %s=%s" % kv for kv in env]
    lines += [work[:2], "cd " + work[2:], r"%s\V2ITER.EXE %d %s" % (work, api, tag), "cls"]
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


async def one_run(box, work, run, tag, out, timeout):
    rec = {"label": run["label"], "api": run["api"], "env": dict(run["env"]), "tag": tag}
    name = "glide%dx.dll" % run["api"]
    for n in ("glide2x.dll", "glide3x.dll"):
        await box.gone(work + "\\" + n)
    if run["dll"] == "system":
        rec["dll"] = "system"
    else:
        data = open(run["dll"], "rb").read()
        await box.put(work + "\\" + name, data)
        rec["dll"] = {"file": run["dll"], "md5": md5(data), "size": len(data), "staged_as": work + "\\" + name}
    for n in [tag + ".LOG"] + ["%s%02d.RAW" % (tag, i) for i in range(SCENES)]:
        await box.cmd("DELETE " + work + "\\" + n)
    bat = batch(work, run["api"], tag, run["env"])
    await box.put(work + "\\RUN.BAT", bat)
    rec["batch"] = bat.decode("ascii")
    await quiet(box)
    line = "LAUNCH %s %s\\RUN.BAT" % (SHELL_9X, work)
    if len(line) - len("LAUNCH ") > 126:
        raise RuntimeError("LAUNCH line too long for Win9x")
    t0 = time.time()
    await box.ok(line)
    log = b""
    while time.time() - t0 < timeout:
        await asyncio.sleep(3.0)
        log = await box.read(work + "\\" + tag + ".LOG") or b""
        if b"\r\ndone" in log or b"FAIL:" in log:
            break
    rec["seconds"] = round(time.time() - t0, 1)
    for _ in range(15):
        if IMAGE not in await box.procs():
            break
        await asyncio.sleep(2.0)
    rec["exited"] = IMAGE not in await box.procs()
    rec["dialogs_after"] = await box.dialogs()
    rec["log"] = log.decode("latin-1", "replace")
    os.makedirs(os.path.join(out, "raw", run["label"]), exist_ok=True)
    with open(os.path.join(out, "raw", run["label"], tag + ".LOG"), "wb") as f:
        f.write(log)
    if not rec["exited"] or rec["dialogs_after"] or b"\r\ndone" not in log:
        rec["error"] = "the run did not end cleanly - left alone for a person or a later step"
        return rec
    rec["frames"] = []
    for i in range(SCENES):
        p = "%s\\%s%02d.RAW" % (work, tag, i)
        data = await box.read(p)
        if data is None:
            rec["frames"].append(None)
            continue
        with open(os.path.join(out, "raw", run["label"], "frame%02d.raw" % i), "wb") as f:
            f.write(data)
        rec["frames"].append({"frame": i, "md5": md5(data), "size": len(data)})
        await box.cmd("DELETE " + p)
    if run["dll"] != "system":
        await box.gone(work + "\\" + name)
    return rec


async def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="192.168.1.243")
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--work", default=r"E:\V2ITER")
    ap.add_argument("--exe", default=os.path.join(HERE, "out", "V2ITER.EXE"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--run", action="append", default=[], type=parse_run)
    ap.add_argument("--watch", action="append", default=[],
                    help="a file on the box whose md5 is recorded before and after (must not change)")
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--keep", action="store_true", help="leave the scratch folder on the box")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    exe = open(a.exe, "rb").read()
    c = RetroConnection(a.host, a.port)
    await c.connect("retro-agent-secret", timeout=15.0)
    box = Box(c)
    res = {"host": a.host, "work": a.work, "exe": {"md5": md5(exe), "size": len(exe)}, "runs": []}
    try:
        res["before"] = await box_state(box, a.watch)
        await quiet(box)
        await box.cmd("MKDIR " + a.work)
        await box.put(a.work + "\\V2ITER.EXE", exe)
        for i, run in enumerate(a.run):
            tag = "R%02d" % i
            print("run %s (%s) ..." % (run["label"], tag), flush=True)
            rec = await one_run(box, a.work, run, tag, a.out, a.timeout)
            res["runs"].append(rec)
            print("  %s s, exited=%s, frames=%s%s" % (
                rec.get("seconds"), rec.get("exited"),
                sum(1 for f in rec.get("frames") or [] if f), "  ERROR: " + rec["error"] if "error" in rec else ""),
                flush=True)
            if "error" in rec:
                break
            await asyncio.sleep(5.0)          # the monitor: one mode switch at a time, paced
    finally:
        try:
            for n in ("glide2x.dll", "glide3x.dll"):
                await box.cmd("DELETE " + a.work + "\\" + n)
            clean = not any("error" in r for r in res["runs"])
            if not a.keep and clean:
                await box.cmd("DELETE " + a.work)
                res["work_removed"] = not await box.exists(a.work)
            res["after"] = await box_state(box, a.watch)
        finally:
            await c.close()
            with open(os.path.join(a.out, "runs_%s.json" % time.strftime("%Y%m%d-%H%M%S")), "w") as f:
                json.dump(res, f, indent=1)
    print(json.dumps({"work_removed": res.get("work_removed"),
                      "errors": [r["label"] for r in res["runs"] if "error" in r]}))


if __name__ == "__main__":
    asyncio.run(main())
