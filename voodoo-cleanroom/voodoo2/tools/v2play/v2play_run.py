#!/usr/bin/env python3
"""v2play_run.py - run V2PLAY.EXE on a Win98 box over the retro agent, once per Glide, on one
script made by g2rec2play.py, and bring each run's reads back (README.md beside this file).
Built on ../v2iter/v2iter_run.py: the same Box class, staging and Win9x rules.

  python3 v2play_run.py --host 192.168.1.243 --script PLAY.BIN --meta play.json --out <dir> \\
      --run p_3dfx:system: --run p_b2:<glide2x.dll>: [--run LABEL:DLL:ENV[;ENV...]]

DLL "system" stages nothing beside the exe, so the SYSTEM folder's Glide loads. Every run's batch
sets FX_GLIDE_NO_SPLASH=1 and FX_GLIDE_SWAPINTERVAL=0, then the environment the game had at
grSstWinOpen (the meta's 'env', from the log's @env lines; G2REC_* left out), then the run's own.

Win9x rules it keeps (CLAUDE.md): one connection, closed gracefully; agent-internal commands and
LAUNCH only - no EXEC; DOWNLOAD to read a file; the LAUNCH line under 127 characters; a run is
started only with no V2PLAY.EXE running and no #32770 dialog up; a faulted program is never killed
(the run stops and says so). The scratch folder is deleted at the end unless --keep.
"""
import argparse
import asyncio
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "v2iter"))
import v2iter_run as vr  # noqa: E402

IMAGE = "V2PLAY.EXE"
CLEARED = ("SSTH3_ALPHADITHERMODE", "FX_GLIDE_NO_DITHER_SUB", "SSTV2_ALPHADITHERMODE")


def parse_run(text):
    parts = text.split(":", 2)
    if len(parts) != 3 or not parts[0] or not parts[1]:
        raise SystemExit("--run wants LABEL:DLL:ENV, got %r" % text)
    label, dll, env = parts
    env = [tuple(kv.split("=", 1)) for kv in env.split(";") if kv]
    if dll != "system":
        dll = os.path.abspath(dll)
        if not os.path.isfile(dll):
            raise SystemExit("no such DLL: %s" % dll)
    return {"label": label, "dll": dll, "env": env}


def game_env(meta):
    out = []
    for e in meta.get("env", []):
        if e.startswith("get ") or "=" not in e:
            continue
        k, v = e.split("=", 1)
        if k.upper().startswith(("G2REC_", "MGLSPY_")):
            continue
        out.append((k, v))
    return out


def batch(work, tag, genv, env):
    lines = ["@echo off", "set FX_GLIDE_NO_SPLASH=1", "set FX_GLIDE_SWAPINTERVAL=0"]
    lines += ["set %s=" % n for n in CLEARED]
    lines += ["set %s=%s" % kv for kv in genv]
    lines += ["set %s=%s" % kv for kv in env]
    lines += [work[:2], "cd " + work[2:], r"%s\V2PLAY.EXE %s %s\PLAY.BIN" % (work, tag, work), "cls"]
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


async def quiet(box):
    if IMAGE in await box.procs():
        raise RuntimeError("V2PLAY.EXE is still running")
    dl = await box.dialogs()
    if dl:
        raise RuntimeError("a dialog is up: %s" % json.dumps(dl)[:300])


async def one_run(box, work, run, tag, genv, out, timeout):
    rec = {"label": run["label"], "env": dict(run["env"]), "tag": tag}
    await box.gone(work + "\\glide2x.dll")
    if run["dll"] == "system":
        rec["dll"] = "system"
    else:
        data = open(run["dll"], "rb").read()
        await box.put(work + "\\glide2x.dll", data)
        rec["dll"] = {"file": run["dll"], "md5": vr.md5(data), "size": len(data),
                      "staged_as": work + "\\glide2x.dll"}
    for n in (tag + ".LOG", tag + ".RD"):
        await box.cmd("DELETE " + work + "\\" + n)
    bat = batch(work, tag, genv, run["env"])
    await box.put(work + "\\RUN.BAT", bat)
    rec["batch"] = bat.decode("ascii")
    await quiet(box)
    line = "LAUNCH %s %s\\RUN.BAT" % (vr.SHELL_9X, work)
    if len(line) - len("LAUNCH ") > 126:
        raise RuntimeError("LAUNCH line too long for Win9x")
    t0 = time.time()
    await box.ok(line)
    log = b""
    while time.time() - t0 < timeout:
        await asyncio.sleep(4.0)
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
    rd = await box.read(work + "\\" + tag + ".RD")
    if rd is None:
        rec["error"] = "no .RD came back"
        return rec
    with open(os.path.join(out, "raw", run["label"], "reads.rd"), "wb") as f:
        f.write(rd)
    rec["reads"] = {"md5": vr.md5(rd), "size": len(rd)}
    await box.cmd("DELETE " + work + "\\" + tag + ".RD")
    if run["dll"] != "system":
        await box.gone(work + "\\glide2x.dll")
    return rec


async def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="192.168.1.243")
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--work", default=r"E:\V2PLAY")
    ap.add_argument("--exe", default=os.path.join(HERE, "out", "V2PLAY.EXE"))
    ap.add_argument("--script", required=True)
    ap.add_argument("--meta", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--run", action="append", default=[], type=parse_run)
    ap.add_argument("--watch", action="append", default=[])
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    exe = open(a.exe, "rb").read()
    script = open(a.script, "rb").read()
    meta = json.load(open(a.meta))
    genv = game_env(meta)
    c = vr.RetroConnection(a.host, a.port)
    await c.connect("retro-agent-secret", timeout=15.0)
    box = vr.Box(c)
    res = {"host": a.host, "work": a.work, "exe": {"md5": vr.md5(exe), "size": len(exe)},
           "script": {"file": os.path.abspath(a.script), "md5": vr.md5(script), "size": len(script)},
           "game_env": genv, "runs": []}
    try:
        res["before"] = await vr.box_state(box, a.watch)
        await quiet(box)
        await box.cmd("MKDIR " + a.work)
        await box.put(a.work + "\\V2PLAY.EXE", exe)
        await box.put(a.work + "\\PLAY.BIN", script)
        for i, run in enumerate(a.run):
            tag = "P%02d" % i
            print("run %s (%s) ..." % (run["label"], tag), flush=True)
            rec = await one_run(box, a.work, run, tag, genv, a.out, a.timeout)
            res["runs"].append(rec)
            print("  %s s, exited=%s%s" % (rec.get("seconds"), rec.get("exited"),
                                           "  ERROR: " + rec["error"] if "error" in rec else ""), flush=True)
            if "error" in rec:
                break
            await asyncio.sleep(5.0)
    finally:
        try:
            await box.cmd("DELETE " + a.work + "\\glide2x.dll")
            clean = not any("error" in r for r in res["runs"])
            if not a.keep and clean:
                for n in ("V2PLAY.EXE", "PLAY.BIN", "RUN.BAT"):
                    await box.cmd("DELETE " + a.work + "\\" + n)
                for i in range(len(a.run)):
                    await box.cmd("DELETE " + a.work + "\\P%02d.LOG" % i)
                await box.cmd("DELETE " + a.work)
                res["work_removed"] = not await box.exists(a.work)
            res["after"] = await vr.box_state(box, a.watch)
        finally:
            await c.close()
            with open(os.path.join(a.out, "runs_%s.json" % time.strftime("%Y%m%d-%H%M%S")), "w") as f:
                json.dump(res, f, indent=1)
    print(json.dumps({"work_removed": res.get("work_removed"),
                      "errors": [r["label"] for r in res["runs"] if "error" in r]}))


if __name__ == "__main__":
    asyncio.run(main())
