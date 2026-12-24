#!/usr/bin/env python3
"""box243.py - read .243 before a job and between its steps; change nothing (Voodoo 2 lane).

    python3 voodoo-cleanroom/voodoo2/tools/box243.py pre   --out DIR [--plan PLAN.json]
    python3 voodoo-cleanroom/voodoo2/tools/box243.py check --out DIR --base DIR/pre_<t>.json --label after_<step>
            [--plan PLAN.json] [--require-boot-proven]

Exit 0 GO, 1 STOP (the JSON's "stop" says why; nothing on the box was touched), 2 the box could
not be read.

WHY. Two rules for a night on .243 with no reboot (workflow v2-mglx-m1-243, 2026-12-23):
- The boot the batches run in must be one in which nothing Glide ran before the first cell, and
  that is PROVEN from the agent's own log, never assumed. `pre` reads C:\\RETRO_AGENT\\agent.log
  and agent.log.1 by DOWNLOAD and judges the lines after the last "boot:   AGENTRUN.BAT starting"
  (AGENTRUN.BAT writes it at every logon, and .243 logs on by itself at every boot).
- A person may come to the box. Before and after every step: a dialog, a game, a window or a
  process the job did not start, the agent or the chat client gone or restarted, or a new
  "console control event" in the agent's log (someone closed or signalled its console) is a STOP.

WHAT IT SENDS. One connection, closed gracefully (Win98 Winsock dies on an RST), a 15 s connect
and 60 s per command: PING, SYSINFO, PROCLIST, WINLIST, GAMESYNC STATUS, DIRLIST and DOWNLOAD.
No EXEC, LAUNCH, UPLOAD, DELETE, PROCKILL, UIKEY or REBOOT: it closes, kills and starts nothing
(tests/python/test_v2_box243.py pins that). The deployhold is read from the host's hold file.

WHAT IT CANNOT SEE.
- The agent's log records what the AGENT was asked to run. A game a person starts from the
  desktop leaves no line there. So `pre` also reads the write time of every file in the Quake II
  folder and its baseq2 (Quake II writes config.cfg at a clean quit, its launcher writes
  fleetres.cfg at every start, the lane writes its own files): a write after the boot began is
  UNPROVEN. A Glide game in ANOTHER folder, or a Quake II that crashed after a start that did not
  go through its launcher, leaves nothing this reads.
- The write times and the boot time are both in the box's own clock (boot = the agent log's write
  time minus SYSINFO's uptime), so a wrong clock or time zone on the box cancels out.

The raw logs go to --evidence (outside the repo: an agent log can hold a command's arguments);
the JSON in --out keeps the verdicts and the lines they rest on, credentials masked.
"""
import argparse
import asyncio
import calendar
import hashlib
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.dirname(HERE)
sys.path.insert(0, V2)
import v2batch  # noqa: E402  (BUSY, BOX_DLLS, box_compare, game_dir_of, SECRET, ROOT)

sys.path.insert(0, v2batch.ROOT)
sys.path.insert(0, os.path.join(v2batch.ROOT, "scripts", "fleet"))
import deployhold  # noqa: E402

HOST, HOSTNAME = "192.168.1.243", "N5R5L9"
LOGDIR = "C:\\RETRO_AGENT"
GAME_DIR = "E:\\GAMES\\Quake2Win9x"
EVIDENCE = os.path.expanduser("~/.retro-fleet/v2-evidence/2026-12-23/box243")
SENDS = ("PING", "SYSINFO", "PROCLIST", "WINLIST", "GAMESYNC STATUS", "DIRLIST", "DOWNLOAD")
BOOT_MARK = "boot:   AGENTRUN.BAT starting"
START_RE = re.compile(r"Retro Remote Agent Version (\S+) starting")
# A command that can start a program: the agent logs the first 80 characters of each between
# quotes, which a command may contain itself (agent/src/main.c) - so read up to the LAST quote
# before " (N bytes)". A click or a key can start a game from the desktop as well as LAUNCH can.
CMD_RE = re.compile(r'CMD: "((?:LAUNCH|EXECW|EXEC|UICLICK|CLICKSHOT|UIKEY)\b.*)"(?:\.\.\.)? \(\d+ bytes\)')
# What is known to run no Glide: only these clear a command. Anything else in this boot - a
# benchmark batch, a click, an EXEC nobody listed here - leaves the boot UNPROVEN, never PROVEN.
CLEARED = [re.compile(p, re.I) for p in (
    r"^LAUNCH C:\\PKTTIME\\RUN\.BAT [0-9a-f]{8}$",     # run243.py (F7 pkttime): KERNEL32 + USER32 only
    r"^LAUNCH C:\\RETRO_AGENT\\WINTEXT9\.EXE$",        # reads a dialog's text (scripts/fleet/win9x)
    r"^LAUNCH C:\\RETRO_AGENT\\retro_chat\.exe$",      # the chat client
)]
# a LAUNCH of Glide, a Glide tool, a Glide game or the lane's batches on .243: DISPROVEN
GLIDE_RE = re.compile(r"QUAKE|\\V2\\|\\BENCH\\|GLRESET|GLIDE|3DFX|HL\.EXE|HEXEN|GLH2|KINGPIN|UNREAL|"
                      r"PLAY |V2PLAY|MGL|HALF-?LIFE", re.I)
END_RE = re.compile(r"(REBOOT|SHUTDOWN): initiating")
CONSOLE_RE = re.compile(r"console control event")
SECRET_RE = re.compile(r"(?i)(/user:\S*|password\S*|NETMAP\s.*|net use\s.*|AUTOMAP\s.*)")
# a game or a lane tool: none may run when a step starts or after it has ended
GAME_PROCS = {"QUAKE2.EXE", "QUAKE.EXE", "GLQUAKE.EXE", "HL.EXE", "HEXEN2.EXE", "GLH2.EXE",
              "KINGPIN.EXE", "TIMER9X.EXE", "PKTTIME.EXE", "GLRESET9.EXE", "WINKEY9X.EXE",
              "WINTEXT9.EXE", "DESKFIX9.EXE"}
# Windows starts these by itself (DirectDraw/DirectSound, the multimedia task, the spooler)
HELPERS = {"DDHELP.EXE", "MMTASK.TSK", "SPOOL32.EXE"}
CONSOLE_HOSTS = {"WINOA386.MOD", "COMMAND.COM", "CONAGENT.EXE"}
# the DOS boxes the job's own batches open (v2run's COMMAND.COM /C C:\V2\RUN.BAT, run243's RUN.BAT)
JOB_WINDOWS = {"COMMAND", "RUN", "FINISHED - COMMAND", "FINISHED - RUN"}
SHELL_WINDOWS = {("Progman", "Program Manager")}
SHELL_TITLES = {"Welcome to Windows 98"}
NOT_A_GAME_WRITE = {"FLEETKEY.CFG"}       # the agent's own QBINDS file (agent/shared/qbinds.h)
AGENT, CHAT = "RETRO_AGENT.EXE", "RETRO_CHAT.EXE"
SLACK_S = 120                             # the boot time is the log's write time (15 s flushes)


def u32(pid):
    return None if pid is None else int(pid) & 0xFFFFFFFF


def base(name):
    return str(name or "").split("\\")[-1].upper()


def mask(line):
    return SECRET_RE.sub("<masked>", str(line))


def stamp_s(text):
    """the agent's DIRLIST "modified" ("YYYY-MM-DD HH:MM:SS", the box's clock) as seconds"""
    try:
        return calendar.timegm(time.strptime(text, "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError):
        return None


def procs_of(proclist):
    j = json.loads(proclist) if isinstance(proclist, (str, bytes)) else proclist
    return j if isinstance(j, list) else j.get("processes", [])


def windows_of(winlist):
    j = json.loads(winlist) if isinstance(winlist, (str, bytes)) else winlist
    if isinstance(j, list):
        return j, {}
    return j.get("windows", []), j.get("foreground", {}) or {}


def pids_named(procs, image):
    return sorted(u32(p["pid"]) for p in procs if base(p.get("name")) == image)


def orphan_vms(procs):
    """DOS VMs (WINOA386.MOD) whose parent is gone: Win98 will not shut down while one runs"""
    alive = {u32(p["pid"]) for p in procs}
    return sorted(u32(p["pid"]) for p in procs
                  if base(p.get("name")) == "WINOA386.MOD" and u32(p.get("parent_pid")) not in alive)


def classify_windows(wins, procs):
    """each WINLIST window, with its kind: dialog, shell, agent (the agent's console, by pid), chat
    (the chat client's console: its pid, its DOS VM's, or its title), screensaver, job (a DOS box
    the job's batches open) or other"""
    agent = set(pids_named(procs, AGENT))
    chat = set(pids_named(procs, CHAT))
    chat_vm = {u32(p["pid"]) for p in procs if base(p.get("name")) == "WINOA386.MOD"
               and u32(p.get("parent_pid")) in chat}
    savers = {u32(p["pid"]) for p in procs if base(p.get("name")).endswith(".SCR")}
    out = []
    for w in wins:
        cls, title, pid = str(w.get("class", "")), str(w.get("title", "")), u32(w.get("pid"))
        if cls == "#32770":
            kind = "dialog"
        elif (cls, title) in SHELL_WINDOWS or title in SHELL_TITLES:
            kind = "shell"
        elif cls == "tty" and pid in agent:
            kind = "agent"
        elif chat and (pid in chat | chat_vm or title.strip().upper() == "RETRO CHAT"):
            kind = "chat"
        elif cls == "WindowsScreenSaverClass" or pid in savers:
            kind = "screensaver"
        elif cls == "tty" and title.strip().upper() in JOB_WINDOWS:
            kind = "job"
        else:
            kind = "other"
        out.append({"kind": kind, "class": cls, "title": mask(title), "pid": pid, "hwnd": w.get("hwnd")})
    return out


def log_lines(log1, log0):
    lines = []
    for blob in (log1, log0):
        if blob:
            lines += blob.decode("latin-1", "replace").splitlines()
    return lines


def boot_proof(log1, log0, version, uptime_s, log_mtime=None, tree=()):
    """did anything Glide run in this boot? PROVEN (every command since this boot's AGENTRUN.BAT line
    that can start a program is one CLEARED names, one boot of the running agent build, nothing in
    the Quake II tree written since the boot began), DISPROVEN (a Glide program was LAUNCHed) or
    UNPROVEN (the log, a command or the tree cannot say).
    tree: (name, modified) of the Quake II folder's files; log_mtime: agent.log's "modified"."""
    lines = log_lines(log1, log0)
    marks = [i for i, x in enumerate(lines) if x.strip().startswith(BOOT_MARK)]
    r = {"verdict": "UNPROVEN", "uptime_s": uptime_s, "agent_version": version}
    if not marks:
        r["why"] = ("no %r line in agent.log.1 + agent.log (%d lines): this boot's start is not in the "
                    "log" % (BOOT_MARK, len(lines)))
        return r
    sec = lines[marks[-1]:]
    starts = [x for x in sec if START_RE.search(x)]
    cmds = [m.group(1) for x in sec for m in [CMD_RE.search(x)] if m]
    glide = [mask(c) for c in cmds if c.upper().startswith("LAUNCH") and GLIDE_RE.search(c)]
    cleared = [mask(c) for c in cmds if any(p.match(c) for p in CLEARED)]
    unclear = [mask(c) for c in cmds if mask(c) not in glide and mask(c) not in cleared]
    now = stamp_s(log_mtime)
    boot = now - uptime_s if now is not None and uptime_s is not None else None
    late = sorted((m, n) for n, m in ((n, stamp_s(t)) for n, t in tree)
                  if m is not None and boot is not None and m > boot + SLACK_S
                  and base(n) not in NOT_A_GAME_WRITE)
    newest = max(((stamp_s(t) or 0, n, t) for n, t in tree), default=None)
    r.update(lines=len(sec), first=mask(sec[0].strip()), agent_starts=[mask(x) for x in starts],
             commands=len(cmds), glide_commands=glide, cleared_commands=cleared, uncleared_commands=unclear,
             console_events=[mask(x) for x in sec if CONSOLE_RE.search(x)],
             ended=[mask(x) for x in sec if END_RE.search(x)],
             boot_began=time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(boot)) if boot is not None else None,
             tree_written_after_boot=["%s %s" % (n, time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(m)))
                                      for m, n in late],
             tree_newest="%s %s" % (newest[1], newest[2]) if newest else None)
    if glide:
        r.update(verdict="DISPROVEN", why="%d Glide LAUNCH(es) in this boot, first: %s" % (len(glide), glide[0]))
    elif unclear:
        r["why"] = ("%d command(s) in this boot that can start a program and are not known to run no Glide - "
                    "judge them by hand, first: %s" % (len(unclear), unclear[0]))
    elif not starts:
        r["why"] = "no agent start line after this boot's AGENTRUN.BAT line"
    elif version and START_RE.search(starts[-1]).group(1) != version:
        r["why"] = "the last agent start in the log is %s, SYSINFO says %s" % (
            START_RE.search(starts[-1]).group(1), version)
    elif r["ended"]:
        r["why"] = "a reboot or shutdown after this boot's AGENTRUN.BAT line: %s" % r["ended"][0]
    elif boot is None:
        r["why"] = "the boot time could not be read (agent.log's write time %r, uptime %r)" % (log_mtime, uptime_s)
    elif late:
        r["why"] = ("the Quake II folder was written after this boot began (%s): %s - a game run from "
                    "the desktop leaves no line in the agent's log" % (r["boot_began"], r["tree_written_after_boot"][0]))
    else:
        r.update(verdict="PROVEN", why="%d line(s) since this boot's AGENTRUN.BAT line; %d command(s) that can "
                                       "start a program, each known to run no Glide; nothing in the Quake II folder "
                                       "written since the boot began (%s; newest %s)" % (
                                           len(sec), len(cmds), r["boot_began"], r["tree_newest"]))
    return r


def hold_state(ip, hold_dir=None):
    rec, why = deployhold.read(ip, hold_dir)
    return {"held": rec is not None, "by": (rec or {}).get("by"), "why": (rec or {}).get("why"),
            "until": (rec or {}).get("until_text"), "none": why or None}


def common_stops(st, hostname):
    stop = []
    if st.get("ping") != "PONG":
        stop.append("PING answered %r" % st.get("ping"))
    if hostname and str(st.get("hostname", "")).upper() != hostname.upper():
        stop.append("the box answers as %r, not %s: the wrong machine" % (st.get("hostname"), hostname))
    if not st["hold"]["held"]:
        stop.append("no live deployhold on %s (%s): take it (scripts/fleet/deployhold.py hold %s 720 ...) "
                    "and read the box again" % (st["host"], st["hold"]["none"], st["host"]))
    game = sorted({base(p.get("name")) for p in st["procs"]} & GAME_PROCS)
    if game:
        stop.append("running: %s - nothing killed" % ", ".join(game))
    if not pids_named(st["procs"], AGENT):
        stop.append("no %s in PROCLIST" % AGENT)
    for pid in orphan_vms(st["procs"]):
        stop.append("a DOS VM (WINOA386.MOD pid %s) whose parent is gone: Windows will not shut down while it "
                    "runs - nothing killed" % pid)
    gs = st.get("gamesync") or {}
    if gs.get("state") is None or gs.get("state") in v2batch.BUSY:
        stop.append("GAMESYNC is %s" % gs.get("state"))
    for w in st["windows"]:
        if w["kind"] == "dialog":
            stop.append("dialog %r (pid %s) is up - nothing closed" % (w["title"], w["pid"]))
    if st.get("log_unreadable"):
        stop.append("the agent's log could not be read: %s" % st["log_unreadable"])
    return stop


def folder_stops(st, box_final):
    """the game folder against a plan's box_final (v2batch.box_compare): empty when it matches"""
    if box_final is None:
        return []
    ok, why = v2batch.box_compare(st["game"], box_final)
    return [] if ok else ["the game folder is not as the plan expects: %s" % "; ".join(why)]


def judge_pre(st, box_final=None, hostname=HOSTNAME):
    """the reasons the job may not start (empty: GO)"""
    stop = common_stops(st, hostname)
    for w in st["windows"]:
        if w["kind"] in ("other", "job"):
            stop.append("%s window %r (class %s, pid %s): the job has not started - a person, or a leftover; "
                        "nothing closed" % (w["kind"], w["title"], w["class"], w["pid"]))
    bp = st["boot"]
    if bp["verdict"] != "PROVEN":
        stop.append("boot %s: %s" % (bp["verdict"], bp["why"]))
    if bp.get("console_events"):
        stop.append("the agent's console had a control event in this boot: %s" % bp["console_events"][0])
    return stop + folder_stops(st, box_final)


def judge_check(st, b, hostname=HOSTNAME, box_final=None, need_proven=False):
    """the reasons to stop now, against `b`, the state read before the job (pre): empty = quiet.
    need_proven: the next step is the first Glide one, so nothing Glide may have run yet"""
    stop = common_stops(st, hostname) + folder_stops(st, box_final)
    if need_proven and st["boot"]["verdict"] != "PROVEN":
        stop.append("boot %s: %s" % (st["boot"]["verdict"], st["boot"]["why"]))
    if (st.get("uptime_s") or 0) < (b.get("uptime_s") or 0):
        stop.append("uptime %s s is less than the %s s before: the box restarted" % (st.get("uptime_s"), b.get("uptime_s")))
    for image in (AGENT, CHAT):
        was, now = pids_named(b["procs"], image), pids_named(st["procs"], image)
        if was != now:
            stop.append("%s was pid %s and is %s now - the job never stops or starts it" % (
                image, was or "not running", now or "not running"))
    seen = {(w["class"], w["title"]) for w in b["windows"]}
    for w in st["windows"]:
        if w["kind"] == "other" and (w["class"], w["title"]) not in seen:
            stop.append("a new window %r (class %s, pid %s) - the job did not open it; nothing closed" % (
                w["title"], w["class"], w["pid"]))
    was = {u32(p["pid"]) for p in b["procs"]}
    for p in st["procs"]:
        name = base(p.get("name"))
        if u32(p["pid"]) in was or name in HELPERS or name in GAME_PROCS or name.endswith(".SCR") \
                or name in CONSOLE_HOSTS:
            continue        # games and orphan VMs are stops above; a live DOS box is its window's business
        stop.append("a new process %s (pid %s) - the job did not leave it, and the box is not quiet" % (
            name, u32(p["pid"])))
    new = [x for x in st["console_events_all"] if x not in set(b.get("console_events_all") or [])]
    if new:
        stop.append("a new console control event in the agent's log: %s - someone closed or signalled its "
                    "console" % new[0])
    return stop


def notes_of(st, b=None):
    """what is reported but stops nothing"""
    n = []
    was = {u32(p["pid"]) for p in (b or {}).get("procs", [])} if b else None
    for w in st["windows"]:
        if w["kind"] in ("job", "screensaver"):
            n.append("%s window %r (pid %s) - left open" % (w["kind"], w["title"], w["pid"]))
    if was is not None:
        for p in st["procs"]:
            name = base(p.get("name"))
            if u32(p["pid"]) not in was and (name in HELPERS or name.endswith(".SCR") or name in CONSOLE_HOSTS):
                n.append("new %s (pid %s): Windows' own or a live DOS box's" % (name, u32(p["pid"])))
    return n


async def read_box(host, port, game_dir, connect=None):
    """one connection: everything the verdicts need, and the raw logs"""
    if connect is None:
        from client.retro_protocol import RetroConnection

        async def connect(h, p):
            c = RetroConnection(h, p)
            await c.connect(v2batch.SECRET, timeout=15.0)
            return c
    c = await connect(host, port)
    sent = []

    async def cmd(text):
        sent.append(text)
        return await asyncio.wait_for(c.send_command(text), 60)

    async def text(t):
        st_, d = await cmd(t)
        if st_ == 0xFF:
            raise RuntimeError("%s -> %r" % (t, d[:120]))
        return d.decode("latin-1", "replace") if isinstance(d, bytes) else d

    async def download(path):
        st_, d = await cmd("DOWNLOAD " + path)
        return d if st_ == 1 or (st_ == 0 and d and not d.startswith(b"ERR")) else None

    async def dirlist(path):
        st_, d = await cmd("DIRLIST " + path)
        return [] if st_ == 0xFF else json.loads(d)

    try:
        # t, t_end: the host's clock at the start and the end of the read (tools/bootproof.py puts a
        # read before a batch's first cell or after its last one by them)
        st = {"when": time.strftime("%Y-%m-%d %H:%M:%S"), "t": time.time(), "host": host, "port": port}
        st["ping"] = (await text("PING")).strip()
        si = json.loads(await text("SYSINFO"))
        st.update(uptime_s=si.get("uptime_seconds"), agent_version=si.get("agent_version"),
                  hostname=si.get("hostname"))
        st["procs"] = procs_of(await text("PROCLIST"))
        wins, fg = windows_of(await text("WINLIST"))
        st["windows"] = classify_windows(wins, st["procs"])
        st["foreground"] = {k: (mask(v) if k == "title" else v) for k, v in fg.items()}
        st["gamesync"] = json.loads(await text("GAMESYNC STATUS"))
        top = [e for e in json.loads(await text("DIRLIST " + game_dir)) if not e.get("is_dir")]
        dlls = sorted(e["name"] for e in top if e["name"].lower().endswith(".dll"))
        md5s = {}
        for n in v2batch.BOX_DLLS:
            hit = [x for x in dlls if x.lower() == n]
            b = await download("%s\\%s" % (game_dir, hit[0])) if hit else None
            md5s[n] = None if not hit else (hashlib.md5(b).hexdigest() if b is not None else "UNREADABLE")
        sub = [e for e in await dirlist(game_dir + "\\baseq2") if not e.get("is_dir")]
        st["game"] = {"game_dir": game_dir, "md5": md5s, "dlls": dlls,
                      "tree": [[e["name"], e.get("modified")] for e in top]
                              + [["baseq2\\" + e["name"], e.get("modified")] for e in sub]}
        logs = {e["name"].lower(): e for e in await dirlist(LOGDIR) if not e.get("is_dir")}
        st["log_mtime"] = (logs.get("agent.log") or {}).get("modified")
        raw = {}
        for n in ("agent.log.1", "agent.log"):
            raw[n] = await download("%s\\%s" % (LOGDIR, n)) if n in logs else None
        if raw["agent.log"] is None:
            st["log_unreadable"] = "agent.log %s" % ("is not in %s" % LOGDIR if "agent.log" not in logs
                                                     else "would not DOWNLOAD")
        st["sent"] = sent
        st["t_end"] = time.time()
        return st, raw
    finally:
        await c.close()


def write(out, label, st, raw, evidence):
    t = time.strftime("%H%M%S")
    os.makedirs(out, exist_ok=True)
    ev, n = os.path.join(evidence, "%s_%s" % (label, t)), 1
    while os.path.exists(ev):
        n += 1
        ev = os.path.join(evidence, "%s_%s_%d" % (label, t, n))
    os.makedirs(ev)
    for n, b in raw.items():
        if b is not None:
            with open(os.path.join(ev, n), "wb") as f:
                f.write(b)
    st["evidence"] = ev
    path, n = os.path.join(out, "%s_%s.json" % (label, t)), 1
    while os.path.exists(path):             # never write over an earlier read
        n += 1
        path = os.path.join(out, "%s_%s_%d.json" % (label, t, n))
    with open(path, "w") as f:
        json.dump(st, f, indent=1)
    return path


def main(argv=None, connect=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("pre", "check"))
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--hostname", default=HOSTNAME, help="the name the box must answer with ('' = any)")
    ap.add_argument("--out", required=True, help="where the state JSON goes (a results/<folder>/state)")
    ap.add_argument("--evidence", default=EVIDENCE, help="where the raw agent logs go (outside the repo)")
    ap.add_argument("--plan", help="judge the game folder against this plan's box_final")
    ap.add_argument("--require-boot-proven", action="store_true",
                    help="check: stop unless nothing Glide ran in this boot (before the first Glide step)")
    ap.add_argument("--base", help="check: the pre JSON to compare with")
    ap.add_argument("--label", help="the file name's first part (default: pre / check)")
    ap.add_argument("--hold-dir", default=None, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.what == "check" and not a.base:
        ap.error("check needs --base (the pre JSON)")
    plan = json.load(open(a.plan)) if a.plan else None
    gd = v2batch.game_dir_of(plan) if plan else GAME_DIR
    try:
        st, raw = asyncio.run(read_box(a.host, a.port, gd, connect))
    except Exception as e:  # noqa: BLE001 - an unreadable box is its own exit code
        print("UNREADABLE: %s: %s" % (type(e).__name__, e), file=sys.stderr)
        return 2
    # what this read was for: tools/bootproof.py takes a batch's boot proof only from a `check
    # --require-boot-proven` (or a `pre`) with no stop
    st.update(what=a.what, label=a.label or a.what, require_boot_proven=bool(a.require_boot_proven),
              base=a.base)
    st["hold"] = hold_state(a.host, a.hold_dir)
    st["boot"] = boot_proof(raw.get("agent.log.1"), raw.get("agent.log"), st.get("agent_version"),
                            st.get("uptime_s"), st.get("log_mtime"), st["game"]["tree"])
    st["console_events_all"] = [mask(x) for x in log_lines(raw.get("agent.log.1"), raw.get("agent.log"))
                                if CONSOLE_RE.search(x)]
    if a.what == "pre":
        st["stop"] = judge_pre(st, (plan or {}).get("box_final"), a.hostname)
        st["notes"] = notes_of(st)
    else:
        b = json.load(open(a.base))
        st["stop"] = judge_check(st, b, a.hostname, (plan or {}).get("box_final"), a.require_boot_proven)
        st["notes"] = notes_of(st, b)
    path = write(a.out, a.label or a.what, st, raw, a.evidence)
    print("%s %s on %s (%s, up %s s): %s" % ("GO" if not st["stop"] else "STOP", a.what, a.host,
                                             st.get("hostname"), st.get("uptime_s"), path))
    print("  %s %s: %s" % ("boot" if a.what == "pre" or a.require_boot_proven
                           else "Glide in this boot (expected after a Glide step):",
                           st["boot"]["verdict"], st["boot"]["why"]))
    print("  hold: %s" % ("%s until %s (%s)" % (st["hold"]["by"], st["hold"]["until"], st["hold"]["why"])
                          if st["hold"]["held"] else st["hold"]["none"]))
    print("  windows: %s" % "; ".join("%s %r" % (w["kind"], w["title"]) for w in st["windows"]))
    for n in st["notes"]:
        print("  note: %s" % n)
    for s in st["stop"]:
        print("  STOP: %s" % s)
    return 1 if st["stop"] else 0


if __name__ == "__main__":
    sys.exit(main())
