#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""run243.py - pkttime on .243 (TASK B hardware plan (c); ran there 2026-12-23: voodoo2/results/mglx1223).
Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../../README.md.

    python3 run243.py <pkttime outdir> [--go] [--host 192.168.1.243] [--reps 5] [--wait 150] [--ux]

pkttime.exe is a plain Win32 CPU program: it reads demo1.pktrec (mglx's step C batches recorded
under Wine by tools/pkttime/wine.sh), runs mglx's own emitter bodies over them into a buffer in
memory through a fake transport, and times each call with RDTSC. No Glide, no Voodoo, no driver,
no packet anywhere near the chip: nothing here is step C on silicon. What it measures on the P54C
is the one number plan 3.3 and the WP8 review (F7) ask for before any more asm - the C body's and
the x87 bodies' clocks on the real CPU - and 'pktcost.py cost' turns it into the decision.

Without --go it prints the steps and contacts nothing. With --go, the .243 rules (each has cost a
trip to the box):
  - a deployhold (scripts/fleet/deployhold.py) for the whole span, REFRESHED before every wait
    and released in a finally (kept when the run never finishes, below); a --wait the hold
    cannot cover is refused before any contact;
  - one agent connection at a time, closed gracefully (Win98 Winsock dies on an RST), 15 s
    timeouts (>= 8 s: the P166 answers slowly);
  - before anything: WINLIST has no #32770 dialog and no window of the lane's tools or a game,
    and PROCLIST runs no TIMER9X.EXE, PKTTIME.EXE or game - found ones are REPORTED, never
    closed or killed. The agent's OWN console is exempt, by pid (PROCLIST RETRO_AGENT.EXE),
    never by title: Win9x retitles it with the last command the agent EXECed in it, and on
    .243 it has read "C:\\RETRO_~1\\TIMER9X.EXE 2000 ..." since the 2026-12-21 timer study
    (found 2026-12-23 in the hardware phase; it is NOT a finished DOS box, and closing it
    would stop the agent);
  - RETRO_CHAT.EXE, the box's own chat client: without --ux it is stopped for the run (it polls
    the agent) and started again afterwards, whatever happened (plan c, as it ran). With --ux it
    is LEFT RUNNING, and the log says so: it is a console program, and on Win98 a PROCKILL of
    one orphans its DOS VM (WINOA386.MOD), after which Windows will not shut down or restart
    until someone is at the box (agent 1.85.4, agent/src/handlers.c; F7 review, 2026-12-23).
    Its polls wait parked in the agent; pkttime keeps the fastest of its repeats;
  - the three outputs and any earlier DEMO1.PKR are DELETEd first, and DIRLIST must show them
    gone before the LAUNCH: a report left from an earlier run cannot be read for this one;
  - UPLOAD the exe, a COMMAND.COM batch, and the 8 MB recording in 1 MB pieces (D0, D1, ...:
    never an 8 MB frame to a 64 MB Win98 box), each read back by DIRLIST at its exact size; the
    batch joins them with COPY /B, and pkttime computes the joined file's MD5 itself;
  - one LAUNCH of the batch with a fresh nonce (a line far under 127 characters; the batch ends
    with CLS so its DOS box closes), then the connection is closed and the box is left alone for
    --wait seconds: no contact during the timed run;
  - files come back with DOWNLOAD, never EXEC type/find/more; no EXEC at all;
  - DONE.TXT must carry the nonce, and TIME.TXT and CHECK.TXT a "run" line with the nonce, the
    recording's size and its MD5 as sent - otherwise the run is not this one, or not this
    recording, and it does not pass;
  - after: WINLIST again (no #32770), every file DELETEd;
  - no DONE.TXT after the last wait: one WINLIST and one PROCLIST go to the log (nothing closed
    or killed), the chat client is NOT started again, and the hold is KEPT for 720 minutes
    (deployhold's longest) instead of released - pkttime may still be running, and no other
    job may touch the box until a person has looked (then: deployhold.py release <host>).
Then: python3 ../pktcost.py pkttime <out>/243_time.txt --json <out>/tsc243.json and
      python3 ../pktcost.py cost <mix.json> <out>/tsc243.json --twins <p5.json>

--ux (plan F7, voodoo2/results/f7_1223/plan_243.md): RUN.BAT runs pkttime's checku and timeu
instead of check and time - the four passes and pass UX, emit_x87u.S's bodies (MGLX_EMIT=asmu),
whose words checku compares with the C body's on the P54C itself. The pkttime.exe must be built
with emit_x87u.S (tools/pkttime/build.sh does when the tree has it): a run passes only when both
reports name their u mode and carry a "pass UX" line. Without --ux nothing changes.
"""
import argparse
import asyncio
import hashlib
import json
import os
import secrets
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
DEPLOYHOLD = os.path.join(ROOT, "scripts", "fleet", "deployhold.py")
BOX_DIR = "C:\\PKTTIME"
EXE = ("pkttime.exe", "PKTTIME.EXE")
REC = ("demo1.pktrec", "DEMO1.PKR")
OUTPUTS = ("DONE.TXT", "TIME.TXT", "CHECK.TXT")
CHUNK = 1 << 20                     # one UPLOAD frame at most (8 MB in one has never been tried there)
MAX_CHUNKS = 30                     # the COPY /B line stays far under COMMAND.COM's 127 characters
REFUSE_PROCS = ("timer9x.exe", "pkttime.exe", "quake2.exe", "hl.exe", "glquake.exe", "quake.exe",
                "hexen2.exe", "glh2.exe")
CHAT = "retro_chat.exe"
CHAT_LAUNCH = "LAUNCH C:\\RETRO_AGENT\\retro_chat.exe"
WINDOW_WORDS = ("TIMER9X", "PKTTIME", "QUAKE", "GLIDE", "HEXEN")
TIMEOUT = 15.0
HOLD_MIN = 30                       # deployhold minutes, refreshed before every wait
KEEP_MIN = 720                      # the hold left on a box whose run never finished (the longest)
MORE_WAITS = 4                      # after --wait, up to this many 60 s waits for DONE.TXT
SECRET = os.environ.get("RETRO_AGENT_SECRET", "retro-agent-secret")   # the fleet convention (v2run.py)


def max_wait():
    """the longest --wait one hold covers, with the later waits and five minutes to spare"""
    return HOLD_MIN * 60 - MORE_WAITS * 60 - 300


def chunk_names(n):
    return ["D%d" % k for k in range((n + CHUNK - 1) // CHUNK or 1)]


def run_bat(reps, nchunks, ux=False):
    """COMMAND.COM dialect, CRLF; %1 is the nonce; CLS last so Win98 closes the DOS box
    (CLAUDE.md, 'A DOS game's window stays open'); ux: pkttime's checku and timeu (pass UX)"""
    u = "u" if ux else ""
    lines = ["@echo off", "C:", "cd \\PKTTIME",
             "copy /b %s %s" % ("+".join(chunk_names(nchunks * CHUNK)), REC[1]),
             "PKTTIME.EXE check%s %s CHECK.TXT 1 %%1" % (u, REC[1]),
             "PKTTIME.EXE time%s %s TIME.TXT %d %%1" % (u, REC[1], reps),
             "echo done %1>DONE.TXT", "cls"]
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def launch_line(nonce="0123abcd"):
    return "LAUNCH %s\\RUN.BAT %s" % (BOX_DIR, nonce)


def steps(host, reps, wait, ux=False):
    return ["refuse a --wait over %d s (a %d-minute hold, %d later waits of 60 s)" % (max_wait(), HOLD_MIN, MORE_WAITS),
            "deployhold.py hold %s %d pkttime run243 (refreshed before every wait, released in a finally - "
            "kept if the run never finishes)" % (host, HOLD_MIN),
            "connect %s:9898, timeout %.0f s; PING" % (host, TIMEOUT),
            "WINLIST: stop on a #32770 dialog or a lane tool/game window (report, close nothing; "
            "the agent's own console is exempt by pid, whatever its title)",
            "PROCLIST: stop on any of %s (report, kill nothing); %s" % (
                ", ".join(REFUSE_PROCS),
                "leave %s running if it runs (a PROCKILL of a console program orphans its DOS VM on "
                "Win98)" % CHAT if ux else "stop %s if it runs" % CHAT),
            "MKDIR %s; DELETE %s and %s; UPLOAD %s, RUN.BAT and the recording in 1 MB pieces D0..Dn; "
            "DIRLIST: every piece at its size, no output left" % (BOX_DIR, ", ".join(OUTPUTS), REC[1], EXE[1]),
            "%s (%d characters, a fresh nonce; copy /b the pieces, %s, then %s with %d repeats)" % (
                launch_line(), len(launch_line()), "checku" if ux else "check", "timeu" if ux else "time",
                reps),
            "close; refresh the hold; leave the box alone %d s (the timed run)" % wait,
            "connect; DOWNLOAD DONE.TXT (up to %d more waits of 60 s, one DOWNLOAD each), TIME.TXT, CHECK.TXT; "
            "no DONE.TXT after the last: log WINLIST and PROCLIST, keep the hold %d minutes, start nothing, "
            "stop" % (MORE_WAITS, KEEP_MIN),
            "DONE.TXT carries the nonce; TIME.TXT and CHECK.TXT: the nonce and the recording's size and MD5" +
            ("; both name their u mode and carry a 'pass UX' line (emit_x87u.S's bodies)" if ux else ""),
            "WINLIST: no #32770; DELETE every file; close" + ("" if ux else "; %s if it was stopped" % CHAT_LAUNCH),
            "pktcost.py pkttime 243_time.txt; pktcost.py cost <mix> <tsc243.json> --twins <p5.json>"]


class Refused(Exception):
    pass


async def session(connect, host, fn):
    conn = await connect(host)
    try:
        return await fn(conn)
    finally:
        await conn.close()


def agent_pids(text):
    """the agent's own pids from a PROCLIST answer, unsigned (WINLIST reports a pid SIGNED on
    Win9x, PROCLIST the same pid unsigned: compare modulo 2**32, as scripts/fleet/win9xclose.py
    does). Empty when PROCLIST does not parse."""
    try:
        return {int(p.get("pid")) & 0xFFFFFFFF for p in json.loads(text)
                if str(p.get("name", "")).split("\\")[-1].lower() == "retro_agent.exe"}
    except (ValueError, AttributeError, TypeError):
        return set()


def windows_problem(text, mine=()):
    """the windows that stop a run: any #32770 dialog, and a window of the lane's tools or a
    game (by title); WINLIST is {"windows": [...]} (agent/src/input.c) or, older, a bare list.

    One exception, by pid and never by title: the agent's OWN console (class tty, owned by a pid
    in `mine`, from agent_pids). On Win9x the agent runs an EXEC's command.com in its own console,
    and WinOldAp retitles that window with the last command it ran - on .243 since 2026-12-21 it
    reads "C:\\RETRO_~1\\TIMER9X.EXE 2000 C:\\RETRO_AGENT\\TIMER9X.TXT" (WINLIST pid -179333 =
    PROCLIST RETRO_AGENT.EXE 4294787963, 2026-12-23). It is not a lane tool's window, and
    closing it would stop the agent. A dialog stops the run whoever owns it."""
    try:
        wins = json.loads(text)
    except ValueError:
        return "WINLIST did not parse"
    wins = wins.get("windows", []) if isinstance(wins, dict) else wins
    bad = []
    for w in wins or []:
        cls = str(w.get("class", ""))
        title = str(w.get("title", ""))
        if cls == "tty" and w.get("pid") is not None and (int(w.get("pid")) & 0xFFFFFFFF) in mine:
            continue
        if cls == "#32770" or any(k in title.upper() for k in WINDOW_WORDS):
            bad.append("%s %r (pid %s)" % (cls, title, w.get("pid")))
    return "; ".join(bad) or None


def window_list(text):
    """every window in a WINLIST answer, as class 'title' (pid), for the log"""
    try:
        wins = json.loads(text)
    except ValueError:
        return "WINLIST did not parse: %r" % (text or "")[:200]
    wins = wins.get("windows", []) if isinstance(wins, dict) else wins
    return "; ".join("%s %r (pid %s)" % (w.get("class", ""), w.get("title", ""), w.get("pid"))
                     for w in wins or [])


def proc_list(text):
    """every process in a PROCLIST answer, as name (pid), for the log"""
    try:
        return ", ".join("%s (%s)" % (str(p.get("name", "")).split("\\")[-1], p.get("pid"))
                         for p in json.loads(text))
    except (ValueError, AttributeError, TypeError):
        return "PROCLIST did not parse: %r" % (text or "")[:200]


def procs_problem(text):
    """the processes that stop a run, by exact image name (PROCLIST: [{"name", "pid", ...}])"""
    try:
        names = [str(p.get("name", "")).split("\\")[-1].lower() for p in json.loads(text)]
    except (ValueError, AttributeError, TypeError):
        return "PROCLIST did not parse"
    found = sorted({n for n in names if n in REFUSE_PROCS})
    return ", ".join(found) or None


def run_line(text):
    """the report's "run" line as a dict, or None"""
    for ln in (text or "").replace("\r", "").split("\n"):
        if ln.startswith("run "):
            return dict(t.split("=", 1) for t in ln.split()[1:] if "=" in t)
    return None


def ux_problems(name, text, mode):
    """--ux: why a report is not pkttime's u mode with pass UX in it; [] when it is"""
    lines = (text or "").replace("\r", "").split("\n")
    bad = []
    if not lines or not lines[0].startswith("pkttime ") or (" mode=%s " % mode) not in lines[0] + " ":
        bad.append("%s is not a pkttime %s report (%r)" % (name, mode, lines[0][:60] if lines else ""))
    if not any(ln.startswith("pass UX ") for ln in lines):
        bad.append("%s has no pass UX line (a pkttime.exe without emit_x87u.S?)" % name)
    return bad


def report_problems(name, text, nonce, rec):
    """why a TIME.TXT / CHECK.TXT is not this run's whole report on this recording; [] when it is"""
    bad = []
    if "\nEND" not in "\n" + (text or "").replace("\r", ""):
        bad.append("%s has no END line" % name)
    if "verdict=PASS" not in (text or ""):
        bad.append("%s has no verdict=PASS" % name)
    r = run_line(text)
    if r is None:
        bad.append("%s has no run line (a pkttime from before the nonce)" % name)
        return bad
    if r.get("nonce") != nonce:
        bad.append("%s says nonce %s, this run's is %s: not this run's report" % (name, r.get("nonce"), nonce))
    if r.get("recording_bytes") != str(len(rec)) or r.get("recording_md5") != hashlib.md5(rec).hexdigest():
        bad.append("%s read a recording of %s bytes, md5 %s - not the %d bytes, md5 %s sent" % (
            name, r.get("recording_bytes"), r.get("recording_md5"), len(rec), hashlib.md5(rec).hexdigest()))
    return bad


def listing(text):
    """{NAME: size} from a DIRLIST"""
    try:
        return {str(e.get("name", "")).upper(): e.get("size") for e in json.loads(text) if not e.get("is_dir")}
    except (ValueError, AttributeError, TypeError):
        raise Refused("DIRLIST %s did not parse" % BOX_DIR)


async def run(outdir, host, reps, wait, connect, hold, sleep, log=print, nonce=None, ux=False):
    nonce = nonce or secrets.token_hex(4)
    with open(os.path.join(outdir, EXE[0]), "rb") as f:
        exe = f.read()
    with open(os.path.join(outdir, REC[0]), "rb") as f:
        rec = f.read()
    names = chunk_names(len(rec))
    if len(names) > MAX_CHUNKS:
        raise Refused("the recording is %d bytes: %d pieces, more than %d" % (len(rec), len(names), MAX_CHUNKS))
    blobs = {EXE[1]: exe}
    for k, n in enumerate(names):
        blobs[n] = rec[k * CHUNK:(k + 1) * CHUNK]
    blobs["RUN.BAT"] = run_bat(reps, len(names), ux)
    if any(len(ln) >= 127 for ln in blobs["RUN.BAT"].decode("ascii").split("\r\n")):
        raise Refused("a RUN.BAT line is 127 characters or more")
    if len(launch_line(nonce)) >= 127:
        raise Refused("the LAUNCH line is %d characters" % len(launch_line(nonce)))
    if wait > max_wait():
        raise Refused("--wait %d s is more than one %d-minute hold covers (%d s at most)" % (wait, HOLD_MIN, max_wait()))
    chat = {"stopped": False, "started": False}
    mine = set()
    gave_up = []
    hold("hold", host)
    try:
        async def before(c):
            await c.command_text("PING")
            wtext = await c.command_text("WINLIST")
            plist = await c.command_text("PROCLIST")
            mine.update(agent_pids(plist))
            w = windows_problem(wtext, mine)
            if w:
                raise Refused("windows open on %s: %s - find out what started them; nothing closed" % (host, w))
            p = procs_problem(plist)
            if p:
                raise Refused("running on %s: %s - nothing killed" % (host, p))
            for pr in json.loads(plist):
                if str(pr.get("name", "")).split("\\")[-1].lower() == CHAT:
                    if ux:
                        log("%s runs (pid %s): left running - a PROCKILL of a console program on Win98 "
                            "orphans its DOS VM, and Windows then will not shut down" % (CHAT, pr.get("pid")))
                        continue
                    await c.command_text("PROCKILL %d" % int(pr["pid"]))
                    chat["stopped"] = True
            if chat["stopped"]:
                log("stopped %s for the run" % CHAT)
            await c.command_text("MKDIR %s" % BOX_DIR)
            for name in OUTPUTS + (REC[1],):
                try:
                    await c.command_text("DELETE %s\\%s" % (BOX_DIR, name))
                except Exception:      # noqa: BLE001 - absent is what we want; DIRLIST decides
                    pass
            for name, b in blobs.items():
                await c.send_command("UPLOAD %s\\%s" % (BOX_DIR, name), binary_payload=b)
            have = listing(await c.command_text("DIRLIST %s" % BOX_DIR))
            for name, b in blobs.items():
                if have.get(name.upper()) != len(b):
                    raise Refused("%s did not land whole in %s (%s bytes there, %d sent)" % (
                        name, BOX_DIR, have.get(name.upper()), len(b)))
            left = [n for n in OUTPUTS + (REC[1],) if n.upper() in have]
            if left:
                raise Refused("%s still in %s after DELETE - an earlier run's output; not launched" % (
                    ", ".join(left), BOX_DIR))
            await c.command_text(launch_line(nonce))
        await session(connect, host, before)
        log("launched (nonce %s); leaving %s alone for %d s" % (nonce, host, wait))
        hold("hold", host)
        await sleep(wait)
        got = {}
        for attempt in range(MORE_WAITS + 1):
            async def fetch(c):
                try:
                    done = await c.command_binary("DOWNLOAD %s\\DONE.TXT" % BOX_DIR)
                except Exception:      # noqa: BLE001 - not there yet
                    return False
                got["DONE.TXT"] = done
                for name in ("TIME.TXT", "CHECK.TXT"):
                    got[name] = await c.command_binary("DOWNLOAD %s\\%s" % (BOX_DIR, name))
                w = windows_problem(await c.command_text("WINLIST"), mine)
                if w:
                    log("after the run: %s (left as it is)" % w)
                for name in list(blobs) + list(OUTPUTS) + [REC[1]]:
                    try:
                        await c.command_text("DELETE %s\\%s" % (BOX_DIR, name))
                    except Exception:      # noqa: BLE001 - reported by the listing below
                        pass
                rest = [n for n in listing(await c.command_text("DIRLIST %s" % BOX_DIR))]
                if rest:
                    log("left in %s: %s" % (BOX_DIR, ", ".join(sorted(rest))))
                return True
            if await session(connect, host, fetch):
                break
            if attempt == MORE_WAITS:
                gave_up.append(True)

                async def look(c):
                    wtext = await c.command_text("WINLIST")
                    ptext = await c.command_text("PROCLIST")
                    log("no DONE.TXT - WINLIST: %s" % (window_list(wtext) or "no windows"))
                    log("no DONE.TXT - PROCLIST: %s" % (proc_list(ptext) or "?"))
                try:
                    await session(connect, host, look)
                except Exception as e:     # noqa: BLE001 - the run has failed already; said, not hidden
                    log("no DONE.TXT, and WINLIST/PROCLIST failed too: %s" % e)
                raise Refused("no DONE.TXT after %d s: the files are left on the box, and so is the hold "
                              "(%d minutes)" % (wait + MORE_WAITS * 60, KEEP_MIN))
            log("not done yet; waiting 60 s more")
            hold("hold", host)
            await sleep(60)
        for name, b in got.items():
            with open(os.path.join(outdir, "243_" + name.lower()), "wb") as f:
                f.write(b)
        bad = []
        if nonce not in got["DONE.TXT"].decode("ascii", "replace").split():
            bad.append("DONE.TXT does not carry this run's nonce %s: %r" % (nonce, got["DONE.TXT"][:40]))
        texts = {n: got[n].decode("ascii", "replace") for n in ("TIME.TXT", "CHECK.TXT")}
        for n, t in texts.items():
            bad += report_problems(n, t, nonce, rec)
            if ux:
                bad += ux_problems(n, t, "timeu" if n == "TIME.TXT" else "checku")
        t = texts["TIME.TXT"]
        if " family=5 " not in t:
            bad.append("TIME.TXT is not from a family 5 CPU (a P54C)")
        for b in bad:
            log("NOT A PASS: %s" % b)
        log("TIME.TXT %s: %s" % ("PASS, a P54C, this run and this recording" if not bad else "NOT a clean P54C report",
                                 t.splitlines()[1] if len(t.splitlines()) > 1 else "?"))
        return not bad
    finally:
        if chat["stopped"] and gave_up:
            log("!!! %s was stopped and is NOT started again: the run never finished, so the box is "
                "left as it is - start it once someone has looked" % CHAT)
        elif chat["stopped"]:
            async def restart(c):
                await c.command_text(CHAT_LAUNCH)
            try:
                await session(connect, host, restart)
                log("%s started again" % CHAT)
            except Exception as e:     # noqa: BLE001 - said loudly; a person restarts it
                log("!!! %s was stopped and could NOT be started again (%s): start it on the box" % (CHAT, e))
        if gave_up:
            hold("keep", host)
            log("!!! the hold on %s is KEPT for %d minutes, not released: pkttime may still be running. "
                "Look at the box, then: deployhold.py release %s" % (host, KEEP_MIN, host))
        else:
            hold("release", host)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("outdir", help="tools/pkttime/wine.sh's output: pkttime.exe and demo1.pktrec")
    ap.add_argument("--go", action="store_true", help="contact the box (otherwise: print the steps)")
    ap.add_argument("--host", default="192.168.1.243")
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--wait", type=int, default=150)
    ap.add_argument("--ux", action="store_true",
                    help="checku and timeu: pass UX too (emit_x87u.S, plan F7); the exe must have it")
    a = ap.parse_args(argv)
    for local, _ in (EXE, REC):
        if not os.path.exists(os.path.join(a.outdir, local)):
            print("missing %s in %s" % (local, a.outdir), file=sys.stderr)
            return 2
    if a.wait > max_wait():
        print("REFUSED: --wait %d s is more than one %d-minute hold covers (%d s at most)"
              % (a.wait, HOLD_MIN, max_wait()), file=sys.stderr)
        return 1
    if not a.go:
        print("pkttime on %s - the plan (nothing contacted; --go to run it):" % a.host)
        for k, s in enumerate(steps(a.host, a.reps, a.wait, a.ux), 1):
            print("  %2d. %s" % (k, s))
        return 0
    sys.path.insert(0, ROOT)
    from client.retro_protocol import RetroConnection

    async def connect(host):
        c = RetroConnection(host, 9898)
        await c.connect(SECRET, timeout=TIMEOUT)
        return c

    def hold(what, host):
        """hold: take or refresh the run's hold; release: drop it; keep: a run that never finished -
        the hold goes to KEEP_MIN minutes and stays (a failure is said, never raised: this runs in
        the finally, after the run has already failed)"""
        if what == "keep":
            cmd = [sys.executable, DEPLOYHOLD, "hold", host, str(KEEP_MIN),
                   "pkttime run243 never finished - look at the box, then release"]
        else:
            cmd = [sys.executable, DEPLOYHOLD, what, host] + ([str(HOLD_MIN), "pkttime run243"]
                                                              if what == "hold" else [])
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if r.returncode != 0 and what == "keep":
            print("!!! the hold on %s could NOT be kept: %s" % (host, (r.stderr or r.stdout).strip()),
                  file=sys.stderr)
        elif r.returncode != 0 and what == "hold":
            raise Refused("deployhold refused: %s" % (r.stderr or r.stdout).strip())

    try:
        ok = asyncio.run(run(a.outdir, a.host, a.reps, a.wait, connect, hold, asyncio.sleep, ux=a.ux))
    except Refused as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
