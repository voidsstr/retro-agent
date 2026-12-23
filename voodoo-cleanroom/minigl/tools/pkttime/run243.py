#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""run243.py - pkttime on .243 (TASK B hardware plan (c), 2026-12-23): NOT RUN YET.
Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../../README.md.

    python3 run243.py <pkttime outdir> [--go] [--host 192.168.1.243] [--reps 5] [--wait 150]

pkttime.exe is a plain Win32 CPU program: it reads demo1.pktrec (mglx's step C batches recorded
under Wine by tools/pkttime/wine.sh), runs mglx's own emitter bodies over them into a buffer in
memory through a fake transport, and times each call with RDTSC. No Glide, no Voodoo, no driver,
no packet anywhere near the chip: nothing here is step C on silicon. What it measures on the P54C
is the one number plan 3.3 and the WP8 review (F7) ask for before any more asm - the C body's and
the x87 bodies' clocks on the real CPU - and 'pktcost.py cost' turns it into the decision.

Without --go it prints the steps and contacts nothing. With --go, the .243 rules (each has cost a
trip to the box):
  - a deployhold (scripts/fleet/deployhold.py) for the whole span, released in a finally;
  - one agent connection at a time, closed gracefully (Win98 Winsock dies on an RST), 15 s
    timeouts (>= 8 s: the P166 answers slowly);
  - before anything: WINLIST has no #32770 dialog and no window of the lane's tools or a game,
    and PROCLIST runs no TIMER9X.EXE, PKTTIME.EXE or game - found ones are REPORTED, never
    closed or killed (a TIMER9X.EXE console was open on .243 at 02:45 on 2026-12-23: whoever
    runs this finds out what started it first);
  - UPLOAD the exe, the recording and a COMMAND.COM batch to C:\\PKTTIME, read back by DIRLIST;
  - one LAUNCH of the batch (a line far under 127 characters; the batch ends with CLS so its
    DOS box closes), then the connection is closed and the box is left alone for --wait
    seconds: no contact during the timed run;
  - files come back with DOWNLOAD, never EXEC type/find/more; no EXEC at all;
  - after: WINLIST again (no #32770), the four files DELETEd.
Then: python3 ../pktcost.py pkttime <out>/TIME.TXT --json <out>/tsc243.json and
      python3 ../pktcost.py cost <mix.json> <out>/tsc243.json --twins <p5.json>
"""
import argparse
import asyncio
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
DEPLOYHOLD = os.path.join(ROOT, "scripts", "fleet", "deployhold.py")
BOX_DIR = "C:\\PKTTIME"
FILES = (("pkttime.exe", "PKTTIME.EXE"), ("demo1.pktrec", "DEMO1.PKR"))
REFUSE_PROCS = ("timer9x.exe", "pkttime.exe", "quake2.exe", "hl.exe", "glquake.exe", "quake.exe",
                "hexen2.exe", "glh2.exe")
WINDOW_WORDS = ("TIMER9X", "PKTTIME", "QUAKE", "GLIDE", "HEXEN")
TIMEOUT = 15.0
SECRET = os.environ.get("RETRO_AGENT_SECRET", "retro-agent-secret")   # the fleet convention (v2run.py)


def run_bat(reps):
    """COMMAND.COM dialect, CRLF; CLS last so Win98 closes the DOS box (CLAUDE.md, 'A DOS game's
    window stays open')"""
    lines = ["@echo off", "C:", "cd \\PKTTIME",
             "PKTTIME.EXE check DEMO1.PKR CHECK.TXT",
             "PKTTIME.EXE time DEMO1.PKR TIME.TXT %d" % reps,
             "echo done>DONE.TXT", "cls"]
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def launch_line():
    return "LAUNCH %s\\RUN.BAT" % BOX_DIR


def steps(host, reps, wait):
    return ["deployhold.py hold %s 30 pkttime run243 (released in a finally)" % host,
            "connect %s:9898, timeout %.0f s; PING" % (host, TIMEOUT),
            "WINLIST: stop on a #32770 dialog or a lane tool/game window (report, close nothing)",
            "PROCLIST: stop on any of %s (report, kill nothing)" % ", ".join(REFUSE_PROCS),
            "MKDIR %s; UPLOAD %s, RUN.BAT; DIRLIST: sizes as sent" % (
                BOX_DIR, ", ".join(b for _, b in FILES)),
            "%s (%d characters; check, then time with %d repeats)" % (launch_line(), len(launch_line()), reps),
            "close; leave the box alone %d s (the timed run)" % wait,
            "connect; DOWNLOAD DONE.TXT (up to 4 more waits of 60 s, one DOWNLOAD each), TIME.TXT, CHECK.TXT",
            "WINLIST: no #32770; DELETE the four files; close",
            "pktcost.py pkttime TIME.TXT; pktcost.py cost <mix> <tsc243.json> --twins <p5.json>"]


class Refused(Exception):
    pass


async def session(connect, host, fn):
    conn = await connect(host)
    try:
        return await fn(conn)
    finally:
        await conn.close()


def windows_problem(text):
    """the windows that stop a run: any #32770 dialog, and a window of the lane's tools or a
    game (by title); WINLIST is {"windows": [...]} (agent/src/input.c) or, older, a bare list"""
    try:
        wins = json.loads(text)
    except ValueError:
        return "WINLIST did not parse"
    wins = wins.get("windows", []) if isinstance(wins, dict) else wins
    bad = []
    for w in wins or []:
        cls = str(w.get("class", ""))
        title = str(w.get("title", ""))
        if cls == "#32770" or any(k in title.upper() for k in WINDOW_WORDS):
            bad.append("%s %r (pid %s)" % (cls, title, w.get("pid")))
    return "; ".join(bad) or None


def procs_problem(text):
    """the processes that stop a run, by exact image name (PROCLIST: [{"name", "pid", ...}])"""
    try:
        names = [str(p.get("name", "")).split("\\")[-1].lower() for p in json.loads(text)]
    except (ValueError, AttributeError, TypeError):
        return "PROCLIST did not parse"
    found = sorted({n for n in names if n in REFUSE_PROCS})
    return ", ".join(found) or None


async def run(outdir, host, reps, wait, connect, hold, sleep, log=print):
    blobs = {}
    for local, box in FILES:
        with open(os.path.join(outdir, local), "rb") as f:
            blobs[box] = f.read()
    blobs["RUN.BAT"] = run_bat(reps)
    if len(launch_line()) >= 127:
        raise Refused("the LAUNCH line is %d characters" % len(launch_line()))
    hold("hold", host)
    try:
        async def before(c):
            await c.command_text("PING")
            w = windows_problem(await c.command_text("WINLIST"))
            if w:
                raise Refused("windows open on %s: %s - find out what started them; nothing closed" % (host, w))
            p = procs_problem(await c.command_text("PROCLIST"))
            if p:
                raise Refused("running on %s: %s - nothing killed" % (host, p))
            await c.command_text("MKDIR %s" % BOX_DIR)
            for name, b in blobs.items():
                await c.send_command("UPLOAD %s\\%s" % (BOX_DIR, name), binary_payload=b)
            listing = (await c.command_text("DIRLIST %s" % BOX_DIR)).upper()
            for name, b in blobs.items():
                if name not in listing or str(len(b)) not in listing:
                    raise Refused("%s did not land whole in %s" % (name, BOX_DIR))
            await c.command_text(launch_line())
        await session(connect, host, before)
        log("launched; leaving %s alone for %d s" % (host, wait))
        await sleep(wait)
        got = {}
        for attempt in range(5):
            async def fetch(c):
                try:
                    await c.command_binary("DOWNLOAD %s\\DONE.TXT" % BOX_DIR)
                except Exception:
                    return False
                for name in ("TIME.TXT", "CHECK.TXT"):
                    got[name] = await c.command_binary("DOWNLOAD %s\\%s" % (BOX_DIR, name))
                w = windows_problem(await c.command_text("WINLIST"))
                if w:
                    log("after the run: %s (left as it is)" % w)
                for name in list(blobs) + ["TIME.TXT", "CHECK.TXT", "DONE.TXT"]:
                    await c.command_text("DELETE %s\\%s" % (BOX_DIR, name))
                return True
            if await session(connect, host, fetch):
                break
            log("not done yet; waiting 60 s more")
            await sleep(60)
        else:
            raise Refused("no DONE.TXT after %d s: the files are left on the box" % (wait + 4 * 60))
        for name, b in got.items():
            with open(os.path.join(outdir, "243_" + name.lower()), "wb") as f:
                f.write(b)
        t = got["TIME.TXT"].decode("ascii", "replace")
        ok = "\nEND" in t.replace("\r", "") and "verdict=PASS" in t and " family=5 " in t
        log("TIME.TXT %s: %s" % ("PASS, a P54C" if ok else "NOT a clean P54C report", t.splitlines()[1] if
                                 len(t.splitlines()) > 1 else "?"))
        return ok
    finally:
        hold("release", host)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("outdir", help="tools/pkttime/wine.sh's output: pkttime.exe and demo1.pktrec")
    ap.add_argument("--go", action="store_true", help="contact the box (otherwise: print the steps)")
    ap.add_argument("--host", default="192.168.1.243")
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--wait", type=int, default=150)
    a = ap.parse_args(argv)
    for local, _ in FILES:
        if not os.path.exists(os.path.join(a.outdir, local)):
            print("missing %s in %s" % (local, a.outdir), file=sys.stderr)
            return 2
    if not a.go:
        print("pkttime on %s - the plan (nothing contacted; --go to run it):" % a.host)
        for k, s in enumerate(steps(a.host, a.reps, a.wait), 1):
            print("  %2d. %s" % (k, s))
        return 0
    sys.path.insert(0, ROOT)
    from client.retro_protocol import RetroConnection

    async def connect(host):
        c = RetroConnection(host, 9898)
        await c.connect(SECRET, timeout=TIMEOUT)
        return c

    def hold(what, host):
        cmd = [sys.executable, DEPLOYHOLD, what, host] + (["30", "pkttime run243"] if what == "hold" else [])
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if r.returncode != 0 and what == "hold":
            raise Refused("deployhold refused: %s" % (r.stderr or r.stdout).strip())

    try:
        ok = asyncio.run(run(a.outdir, a.host, a.reps, a.wait, connect, hold, asyncio.sleep))
    except Refused as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
