#!/usr/bin/env python3
"""v2batch.py - a batch of v2run.py cells on a Win9x Voodoo 2 box, one clean boot.

    python3 voodoo-cleanroom/voodoo2/v2batch.py --host 192.168.1.243 --plan PLAN.json [--reboot]

PLAN.json:

    {"name": "ab1220",
     "common": ["--game-dir", "E:\\\\GAMES\\\\Quake2Win9x", "--cvar", "s_khz=22"],
     "cells": [{"label": "stock2_w", "timing": false, "args": ["--dll", "stock"]},
               {"label": "ours2_a",  "args": ["--dll", "out/glide2x_v2.dll"]}, ...]}

What it adds to running v2run.py by hand, each for a reason this lane has paid for:

- **It waits for GAMESYNC to be idle first, and holds retro-autodeploy off the box for
  the whole batch** (scripts/fleet/deployhold.py, refreshed before every cell). A sync's
  SMB reads and disk writes on a 166 MHz Pentium are not free; a cell measured under one
  is not a timing.
- **`--reboot` starts from one clean boot** (scripts/fleet/safe-reboot.py), then settles.
- **It stops at the first cell that needed a kill.** Every kill of quake2.exe left .243's
  DirectSound degraded until a reboot (fps 25 -> 16.6, then a hang at "Initializing
  DirectSound"), so every later cell in that boot would measure the damage, not the Glide.
  The bench no longer kills (it sets nextserver after demomap - test_q2_bench_nextserver.py);
  a kill now means something new, and the batch says so instead of carrying on.
- **It reads each cell's results.json, not v2run's exit code**, and writes a summary
  (summary.json, summary.md) naming every cell's Glide md5s, fps and notes.
- Paths in "args" that exist relative to this directory are made absolute.
- **It DOWNLOADs the game's baseq2\\config.cfg into the batch folder before the first cell
  and after the last** (config_before.cfg, config_after.cfg; summary.json "config_cfg"):
  Quake II archives the renderer cvars and gl_driver there, nobody had read .243's, and the
  mglx gate needs it naming 3dfxgl again at the end (docs/v2-minigl-plan.md 1.3, 6.5, R21, R25).

The batch's own folder is results/batch_<stamp>_<name>/: plan.json, batch.log, and the
summary; each cell's run folder is the usual results/<stamp>_<label>/, named in the summary.
"""
import argparse
import asyncio
import datetime
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
from client.retro_protocol import RetroConnection  # noqa: E402

SECRET = os.environ.get("RETRO_AGENT_SECRET", "retro-agent-secret")
BUSY = ("sizing", "copying")          # agent/src/gamesync.c state names
GAME_DIR_DEFAULT = r"C:\Games\Quake2Win9x"   # v2run.py --game-dir's default


def log(fh, msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    fh.write(line + "\n")
    fh.flush()


async def agent_json(host, port, cmd, timeout=20.0):
    c = RetroConnection(host, port)
    await c.connect(SECRET, timeout=timeout)
    try:
        return json.loads(await c.command_text(cmd))
    finally:
        await c.close()


async def agent_download(host, port, path, timeout=20.0):
    """the bytes of a file on the box (DOWNLOAD, never EXEC type), or None when it has none"""
    c = RetroConnection(host, port)
    await c.connect(SECRET, timeout=timeout)
    try:
        st, d = await c.send_command("DOWNLOAD " + path)
        return d if st == 1 or (st == 0 and d and not d.startswith(b"ERR")) else None
    finally:
        await c.close()


def game_dir_of(plan):
    """the --game-dir the plan's cells run in: the last one given, as argparse takes it, from the
    common args and then the first cell's"""
    gd = GAME_DIR_DEFAULT
    args = list(plan.get("common", [])) + list((plan.get("cells") or [{}])[0].get("args", []))
    for i, x in enumerate(args[:-1]):
        if x == "--game-dir":
            gd = args[i + 1]
    return gd.rstrip("\\")


def config_record(bdir, name, data):
    """config.cfg as found: saved under bdir/name, summarised (v2run.cfg_info) - None if absent"""
    if data is None:
        return None
    with open(os.path.join(bdir, name), "wb") as f:
        f.write(data)
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import v2run
    return dict(v2run.cfg_info(data), file=name)


async def ping(host, port):
    try:
        c = RetroConnection(host, port)
        await c.connect(SECRET, timeout=10.0)
        try:
            return (await c.command_text("PING")).strip() == "PONG"
        finally:
            await c.close()
    except Exception:  # noqa: BLE001 - not answering is the answer
        return False


def hold(host, minutes, why):
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "fleet", "deployhold.py"),
                    "hold", host, str(minutes), why], check=True, capture_output=True)


def release(host):
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "fleet", "deployhold.py"),
                    "release", host], check=False, capture_output=True)


async def wait_sync_idle(fh, host, port, max_s):
    t0 = time.time()
    while True:
        try:
            st = await agent_json(host, port, "GAMESYNC STATUS")
        except Exception as e:  # noqa: BLE001
            log(fh, "GAMESYNC STATUS unreadable (%s) - retrying" % str(e)[:80])
            st = {"state": "unknown"}
        if st.get("state") not in BUSY and st.get("state") != "unknown":
            log(fh, "GAMESYNC %s (titles %s/%s, failed_files %s)" % (
                st.get("state"), st.get("titles_done"), st.get("titles_total"), st.get("failed_files")))
            return st
        if time.time() - t0 > max_s:
            raise RuntimeError("GAMESYNC still %s after %d s - not benchmarking under it"
                               % (st.get("state"), max_s))
        log(fh, "GAMESYNC %s: %s (%s/%s titles) - waiting" % (
            st.get("state"), st.get("current_title"), st.get("titles_done"), st.get("titles_total")))
        await asyncio.sleep(60)


def absolutize(args):
    out = []
    for a in args:
        p = os.path.join(HERE, a)
        out.append(p if not os.path.isabs(a) and os.path.exists(p) else a)
    return out


def newest_run(label, after):
    best = None
    for d in os.listdir(os.path.join(HERE, "results")):
        if not d.endswith("_" + label):
            continue
        p = os.path.join(HERE, "results", d)
        if os.path.getmtime(p) >= after - 2 and (best is None or d > os.path.basename(best)):
            best = p
    return best


async def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", required=True)
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--reboot", action="store_true", help="one safe-reboot.py boot before the first cell")
    ap.add_argument("--settle", type=int, default=150, help="seconds after the agent is back")
    ap.add_argument("--sync-wait", type=int, default=5400, help="the most to wait for GAMESYNC (s)")
    ap.add_argument("--cell-hold", type=int, default=20, help="minutes the hold is refreshed to, per cell")
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    bdir = os.path.join(HERE, "results", "batch_%s_%s" % (stamp, plan.get("name", "batch")))
    os.makedirs(bdir)
    json.dump(plan, open(os.path.join(bdir, "plan.json"), "w"), indent=1)
    fh = open(os.path.join(bdir, "batch.log"), "w")
    why = "v2batch.py pid %d (%s)" % (os.getpid(), plan.get("name", "batch"))
    cells_out = []
    cfgs = {}
    stopped = None
    try:
        log(fh, "batch %s on %s:%d - %d cell(s)" % (plan.get("name"), a.host, a.port, len(plan["cells"])))
        hold(a.host, a.cell_hold + 30, why)
        await wait_sync_idle(fh, a.host, a.port, a.sync_wait)
        if a.reboot:
            hold(a.host, a.cell_hold + 30, why)
            log(fh, "safe-reboot ...")
            r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "fleet", "safe-reboot.py"),
                                a.host], capture_output=True, text=True)
            fh.write(r.stdout + r.stderr)
            if r.returncode != 0:
                raise RuntimeError("safe-reboot.py exit %d" % r.returncode)
            t0 = time.time()
            while not await ping(a.host, a.port):
                if time.time() - t0 > 600:
                    raise RuntimeError("the agent did not answer on :%d within 10 min" % a.port)
                await asyncio.sleep(15)
            log(fh, "agent back; settling %d s" % a.settle)
            await asyncio.sleep(a.settle)
            await wait_sync_idle(fh, a.host, a.port, a.sync_wait)
        cfg_path = game_dir_of(plan) + "\\baseq2\\config.cfg"
        cfgs["path"] = cfg_path
        try:
            before = await agent_download(a.host, a.port, cfg_path)
        except Exception as e:  # noqa: BLE001 - no cell runs without the box's own config.cfg on record
            raise RuntimeError("%s could not be read before the first cell (%s: %s)"
                               % (cfg_path, type(e).__name__, e))
        cfgs["before"] = config_record(bdir, "config_before.cfg", before)
        log(fh, "config.cfg before the first cell: %s" % (
            "none on the box" if cfgs["before"] is None else "%(size)d bytes, gl_driver %(gl_driver)s" % cfgs["before"]))
        for i, cell in enumerate(plan["cells"], 1):
            hold(a.host, a.cell_hold, why)
            args = [sys.executable, os.path.join(HERE, "v2run.py"), "--host", a.host, "--port", str(a.port),
                    "--label", cell["label"]] + absolutize(plan.get("common", [])) + absolutize(cell.get("args", []))
            t0 = time.time()
            r = subprocess.run(args, capture_output=True, text=True)
            run = newest_run(cell["label"], t0)
            res = {}
            if run and os.path.exists(os.path.join(run, "results.json")):
                res = json.load(open(os.path.join(run, "results.json")))
            row = {"cell": i, "label": cell["label"], "timing": cell.get("timing", True),
                   "run": os.path.relpath(run, HERE) if run else None, "rc": r.returncode,
                   "fps": res.get("fps"), "glide": res.get("glide"), "gl_driver": res.get("gl_driver"),
                   "renderer": res.get("renderer"), "mode_ran": res.get("mode_ran"),
                   "note": res.get("note"), "error": res.get("error") or res.get("restore_error"),
                   "wedged": res.get("wedged"), "prof": bool(res.get("prof")), "shots_got": res.get("shots_got"),
                   "unverified": res.get("unverified") or [],
                   "gl_dll_md5": (res.get("gl_dll") or {}).get("md5"),
                   "mglx": (res.get("mglx") or {}).get("expected"), "pins": res.get("pins"),
                   "dialogs_after": res.get("dialogs_after")}
            cells_out.append(row)
            log(fh, "[%d/%d] %-10s fps %-6s %s%s" % (i, len(plan["cells"]), cell["label"], row["fps"],
                    ", ".join("%s=%s" % (k, v.split(" md5 ")[-1][:8] if " md5 " in v else v)
                              for k, v in (row["glide"] or {}).items()),
                    "" if not (row["note"] or row["error"]) else "  !! %s" % (row["note"] or row["error"])))
            for line in row["unverified"]:
                log(fh, "        %s" % line)
            if r.returncode != 0 and not res:
                fh.write(r.stdout[-3000:] + r.stderr[-3000:])
                stopped = "cell %d (%s): v2run exit %d and no results.json" % (i, cell["label"], r.returncode)
                break
            if res.get("note") and "killed" in res["note"]:
                stopped = ("cell %d (%s) needed a kill: DirectSound may be degraded for every later "
                           "cell in this boot" % (i, cell["label"]))
                break
            if res.get("restore_error"):
                stopped = "cell %d (%s): %s" % (i, cell["label"], res["restore_error"])
                break
    except Exception as e:  # noqa: BLE001
        stopped = "%s: %s" % (type(e).__name__, e)
    finally:
        if "path" in cfgs:
            try:
                cfgs["after"] = config_record(bdir, "config_after.cfg",
                                              await agent_download(a.host, a.port, cfgs["path"]))
                log(fh, "config.cfg after the last cell: %s" % (
                    "none on the box" if cfgs["after"] is None else "%(size)d bytes, gl_driver %(gl_driver)s" % cfgs["after"]))
            except Exception as e:  # noqa: BLE001 - the summary says it could not be read
                cfgs["after"] = {"error": "%s: %s" % (type(e).__name__, e)}
                log(fh, "config.cfg after the last cell could not be read: %s" % cfgs["after"]["error"])
        release(a.host)
        if stopped:
            log(fh, "STOPPED: %s" % stopped)
        summ = {"name": plan.get("name"), "host": a.host, "when": stamp, "stopped": stopped,
                "reboot": bool(a.reboot), "config_cfg": cfgs, "cells": cells_out}
        json.dump(summ, open(os.path.join(bdir, "summary.json"), "w"), indent=1)
        with open(os.path.join(bdir, "summary.md"), "w") as f:
            f.write("| # | cell | driver | Glide | fps | notes |\n|---|---|---|---|---|---|\n")
            for c in cells_out:
                g = ", ".join("%s %s" % (k, v.split(" md5 ")[-1][:8] if " md5 " in v else v)
                              for k, v in (c["glide"] or {}).items())
                notes = "; ".join(x for x in ((None if c["timing"] else "not a timing"),
                                              c["note"], c["error"], *c.get("unverified", [])) if x)
                f.write("| %d | %s | %s | %s | %s | %s |\n" % (c["cell"], c["label"], c["gl_driver"], g,
                                                               c["fps"], notes))
            for k in ("before", "after"):
                v = cfgs.get(k)
                if k in cfgs:
                    f.write("\nconfig.cfg %s: %s\n" % (k, "none" if v is None else v.get("error") or
                                                       "gl_driver %s, md5 %s" % (v.get("gl_driver"), v.get("md5"))))
            if stopped:
                f.write("\n**Stopped:** %s\n" % stopped)
        log(fh, "summary: %s" % os.path.relpath(os.path.join(bdir, "summary.md"), ROOT))
        fh.close()
    return 1 if stopped else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
