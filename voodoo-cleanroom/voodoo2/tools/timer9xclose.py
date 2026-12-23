#!/usr/bin/env python3
"""timer9xclose.py [--host 192.168.1.243] [--go] [--out DIR] - close the finished TIMER9X.EXE
console window on .243, once, gracefully, and record it (the review of 2026-12-23, R2 10).

What it is [V]. scripts/fleet/win9x/timer9x.c is the lane's own timeGetTime cost study
(2026-12-21); its default arguments are 2000 and C:\\RETRO_AGENT\\TIMER9X.TXT. The window
"C:\\RETRO_~1\\TIMER9X.EXE 2000 C:\\RETRO_AGENT\\TIMER9X.TXT" (class tty, iconic at 3000,3000)
is in results/iter1222/measure/state/pre_211959.json's WINLIST with no TIMER9X.EXE in its
PROCLIST: the program had finished and only its console stayed. dither1222/README.md L251
left it alone as another job's. It is the lane's leftover; nothing else uses that title.

What it does with --go (without it: prints the plan, contacts nothing):
  - a deployhold for the span, released in a finally; one connection, 15 s timeouts, closed
    gracefully;
  - REFUSES unless: TIMER9X.EXE is not running (a live study is somebody's measurement); the
    only TIMER9X window is that exact title, class tty; and no #32770 dialog is up;
  - DOWNLOADs C:\\RETRO_AGENT\\TIMER9X.TXT (read only) into the record, as the run's output;
  - WINKEY9X.EXE "<title>" CLOSE (WM_CLOSE, as scripts/fleet/win9xclose.py closes a DOS
    box); if Win98 then asks "Windows cannot shut down this program" - a #32770 titled like
    the window - it answers Y, through WINKEY9X (or UIKEY when that dialog has the focus);
    any other dialog stops it, touching nothing;
  - WINLIST after: the window gone and no #32770; record.json in --out.
Never PROCKILL, never EXEC. Exit 0 closed (or nothing to close), 1 refused or still open.
"""
import argparse
import asyncio
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.dirname(HERE)
ROOT = os.path.abspath(os.path.join(V2, "..", ".."))
DEPLOYHOLD = os.path.join(ROOT, "scripts", "fleet", "deployhold.py")
TITLE = "C:\\RETRO_~1\\TIMER9X.EXE 2000 C:\\RETRO_AGENT\\TIMER9X.TXT"
TITLES = (TITLE, "Finished - " + TITLE)       # Win98 may prefix a finished console's title
OUTPUT = "C:\\RETRO_AGENT\\TIMER9X.TXT"
WINKEY = "C:\\RETRO_AGENT\\WINKEY9X.EXE"
TIMEOUT = 15.0
ROUNDS = 5
SECRET = os.environ.get("RETRO_AGENT_SECRET", "retro-agent-secret")
EVIDENCE = ("results/iter1222/measure/state/pre_211959.json (WINLIST: the window; PROCLIST: no "
            "TIMER9X.EXE)", "results/dither1222/README.md L251", "scripts/fleet/win9x/timer9x.c")


class Refused(Exception):
    pass


def windows(winlist_text):
    j = json.loads(winlist_text)
    return (j.get("windows", []) if isinstance(j, dict) else j), (j.get("foreground") or {} if isinstance(j, dict) else {})


def timer_windows(wins):
    return [w for w in wins if "TIMER9X" in str(w.get("title", "")).upper() and w.get("class") != "#32770"]


def dialogs(wins):
    return [w for w in wins if w.get("class") == "#32770"]


def running(proclist_text, image="TIMER9X.EXE"):
    return [p for p in json.loads(proclist_text) if str(p.get("name", "")).split("\\")[-1].upper() == image]


def winkey_line(key):
    line = 'LAUNCH %s "%s" %s' % (WINKEY, TITLE[:40], key)
    assert len(line) < 127, line
    return line


async def close(c, log=print, sleep=asyncio.sleep):
    """the steps on one open connection; returns the record"""
    rec = {"title": TITLE, "evidence": list(EVIDENCE), "steps": [], "when": time.strftime("%Y-%m-%d %H:%M:%S")}
    await c.command_text("PING")
    procs = await c.command_text("PROCLIST")
    if running(procs):
        raise Refused("TIMER9X.EXE is running (pid %s): a live study, not a leftover - nothing closed"
                      % ", ".join(str(p.get("pid")) for p in running(procs)))
    wins, _ = windows(await c.command_text("WINLIST"))
    rec["before"] = [w for w in wins if w.get("class") in ("tty", "#32770")]
    d = dialogs(wins)
    if d:
        raise Refused("a dialog is up before anything was done: %s - nothing closed"
                      % "; ".join("%r (pid %s)" % (x.get("title"), x.get("pid")) for x in d))
    tw = timer_windows(wins)
    if not tw:
        rec["result"] = "nothing to close: no TIMER9X window"
        return rec
    other = [w for w in tw if w.get("title") not in TITLES or w.get("class") != "tty"]
    if other:
        raise Refused("a TIMER9X window that is not the recorded one: %s - nothing closed"
                      % "; ".join("%r class %s" % (w.get("title"), w.get("class")) for w in other))
    try:
        st, data = await c.send_command("DOWNLOAD " + OUTPUT)
        ok = st == 1 or (st == 0 and data and not data.startswith(b"ERR"))
        rec["timer9x_txt"] = data.decode("latin-1", "replace")[:4000] if ok else None
    except Exception as e:  # noqa: BLE001 - the record says so; the close does not need it
        rec["timer9x_txt"] = None
        rec["timer9x_txt_error"] = str(e)
    have = {e["name"].upper() for e in json.loads(await c.command_text("DIRLIST C:\\RETRO_AGENT"))}
    if "WINKEY9X.EXE" not in have:
        sys.path.insert(0, os.path.join(ROOT, "scripts", "fleet"))
        import win9xclose                      # the fleet's own helper and its upload check
        await win9xclose.ensure_winkey(c)
        rec["steps"].append("staged WINKEY9X.EXE (scripts/fleet/win9xclose.py ensure_winkey)")
    for _ in range(ROUNDS):
        wins, fg = windows(await c.command_text("WINLIST"))
        tw = timer_windows(wins)
        d = dialogs(wins)
        if not tw and not d:
            break
        if d:
            mine = [x for x in d if x.get("title") in TITLES]
            if len(mine) != len(d):
                raise Refused("a dialog that is not TIMER9X's: %s - left as it is" % "; ".join(
                    repr(x.get("title")) for x in d if x not in mine))
            if fg.get("class") == "#32770" and fg.get("title") in TITLES:
                step = "UIKEY Y"
            else:
                step = winkey_line("Y")
            log("  dialog %r: Y (terminate the finished program's console)" % mine[0].get("title"))
        else:
            step = winkey_line("CLOSE")
            log("  closing %r" % tw[0].get("title"))
        rec["steps"].append(step)
        await c.command_text(step)
        await sleep(4)
    wins, _ = windows(await c.command_text("WINLIST"))
    rec["after"] = [w for w in wins if w.get("class") in ("tty", "#32770")]
    left = timer_windows(wins) + dialogs(wins)
    rec["result"] = "closed" if not left else "STILL OPEN: %s" % "; ".join(repr(w.get("title")) for w in left)
    return rec


def steps(host):
    return ["deployhold.py hold %s 15 timer9xclose (released in a finally)" % host,
            "connect %s:9898, timeout %.0f s; PING" % (host, TIMEOUT),
            "PROCLIST: refuse if TIMER9X.EXE runs (a live study)",
            "WINLIST: refuse on any #32770, or a TIMER9X window titled other than %r" % TITLE,
            "DOWNLOAD %s into the record (read only)" % OUTPUT,
            "%s; answer Y to the 'Windows cannot shut down this program' dialog titled like it "
            "(%s, or UIKEY Y when it has the focus); any other dialog: stop" % (winkey_line("CLOSE"), winkey_line("Y")),
            "WINLIST: the window gone and no #32770; close; write record.json"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="192.168.1.243")
    ap.add_argument("--go", action="store_true", help="contact the box (otherwise: print the plan)")
    ap.add_argument("--out", default=None, help="folder for record.json (default results/<stamp>_timer9xclose)")
    a = ap.parse_args(argv)
    if not a.go:
        print("timer9xclose on %s - the plan (nothing contacted; --go to run it):" % a.host)
        for k, s in enumerate(steps(a.host), 1):
            print("  %2d. %s" % (k, s))
        return 0
    sys.path.insert(0, ROOT)
    from client.retro_protocol import RetroConnection
    out = a.out or os.path.join(V2, "results", time.strftime("%Y%m%d-%H%M%S") + "_timer9xclose")
    r = subprocess.run([sys.executable, DEPLOYHOLD, "hold", a.host, "15", "timer9xclose"],
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        print("REFUSED: deployhold: %s" % (r.stderr or r.stdout).strip(), file=sys.stderr)
        return 1
    rec = None
    try:
        async def go():
            c = RetroConnection(a.host, 9898)
            await c.connect(SECRET, timeout=TIMEOUT)
            try:
                return await close(c)
            finally:
                await c.close()
        rec = asyncio.run(go())
    except Refused as e:
        rec = {"title": TITLE, "result": "REFUSED: %s" % e}
        print("REFUSED: %s" % e, file=sys.stderr)
    finally:
        subprocess.run([sys.executable, DEPLOYHOLD, "release", a.host], capture_output=True, text=True, timeout=60)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "record.json"), "w") as f:
        json.dump(rec, f, indent=1)
    print("%s (%s)" % (rec.get("result"), os.path.join(out, "record.json")))
    return 0 if rec.get("result") in ("closed", "nothing to close: no TIMER9X window") else 1


if __name__ == "__main__":
    sys.exit(main())
