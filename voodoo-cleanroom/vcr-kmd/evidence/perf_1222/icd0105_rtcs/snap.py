#!/usr/bin/env python3
r"""snap.py - one READ-ONLY snapshot of .124 between two rounds of the icd0105_rtcs step (clean-room
lane, V5 6000 on vcr-kmd, written 2026-12-22; the hang and board exits, the CPU sample and the closing
PROCLIST added 2026-12-23 after review). Taken only while no game runs.

    snap.py <outdir> <tag> [--host 192.168.1.124]
    snap.py --plan          prints what a snapshot asks the box and touches nothing (no connection)

Writes into <outdir>, one file per item, in this order:
  proclist.json        PROCLIST         agent/src/process.c handle_proclist: one CreateToolhelp32Snapshot walk.
                                        A game, or vcrctl.exe / glideprobe.exe, running stops it here (exit 3)
  sysinfo.json         SYSINFO          agent/src/sysinfo.c add_memory_info: GlobalMemoryStatus inside the
                                        agent, no child process. This is the "physical memory free" item: a
                                        wmic one-liner would start wmiprvse.exe, which the bench quiesces
                                        before every cell, and the snapshot would then change what it reads
  displaycfg.json      DISPLAYCFG get   agent/src/display.c display_get: EnumDisplaySettings(ENUM_CURRENT_SETTINGS)
  perf.csv, perf.json  EXEC typeperf    XP's own PDH counter reader (no WMI, so no wmiprvse.exe): processor,
                                        privileged, interrupt and DPC time, interrupts/s, the system cache
                                        and the nonpaged pool, 6 samples 1 s apart. perf.json: mean/min/max
                                        of samples 2-6 (a rate counter's first row is no measured interval:
                                        it read 100 % CPU on .124, perf_1215/cpu_account/run1/perf.csv)
  vcrctl_info.txt      vcrctl info      the monitor's EDID serial blanked (tools/silicon_battery.py
                                        blank_edid_serial, or the whole EDID dropped when that cannot load)
  vcrctl_clock.txt     vcrctl clock     no argument = GET
  vcrctl_fifo.txt      vcrctl fifo      no --guard = QUERY; its answer is the board check (board_alarm)
  ring_rtcs_<tag>.txt  vcrctl log       v56k_aa_round.save_ring, the same call every round makes at its end
  proclist_end.json    PROCLIST         again, last: a vcrctl.exe still running after its query is stuck
  snap.json            what was asked, when, and how each item answered
Why each vcrctl query reads and writes nothing on the card: ../icd0105_rtcs/README.md, "The snapshots".
The ring is read after the queries, so the lines between two snapshots' rings hold the later snapshot's
own queries; rtcssum.py labels them.

Exit status (run_gate.sh stops the step on 2, 3, 5 and 6; when several hold, the most severe is returned -
2, then 5, then 3, then 6 - and every one is recorded in snap.json):
  0  every item answered
  1  an item could not be read, or an old vcrctl answered ok:false (UNREADABLE in snap.json): the step
     goes on
  2  the agent did not answer (before, or after the queries) - the box may have frozen
  3  a game or another Glide/Direct3D program, or vcrctl.exe / glideprobe.exe, is running (at the start:
     nothing after PROCLIST is asked - vcrctl's ExtEscape would wait in the kernel behind a program
     holding the display lock), or PROCLIST could not say
  4  <outdir>/snap.json exists already: an earlier snapshot is evidence and is not overwritten
  5  a vcrctl query HUNG (an exception, or no JSON after the agent's 60 s EXEC limit), or vcrctl.exe /
     glideprobe.exe is still running at the closing PROCLIST: it may be stuck in the kernel, where
     TerminateProcess cannot end it. The vcrctl queries after a hang and the ring are NOT ASKED
  6  THE BOARD IS NOT WELL: the FIFO query's answer trips board_alarm (below)
"""
import argparse
import asyncio
import csv
import io
import json
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True                  # nothing lands in scripts/benchmarks or tools
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
VCRCTL = r"C:\vcr\vcrctl.exe"
# besides v56k_aa_round.GLIDE_APPS: DOOM 3 and Max Payne hold the display lock (CLAUDE.md, "SEE WHAT THE
# MONITOR GETS"); GLIDE_APPS has neither
MORE_GAMES = ("doom3.exe", "maxpayne.exe")
# the Glide/vcr-kmd tools: one left running (an earlier step's, or a query stuck in the kernel) stops a
# snapshot, and the step's put-back never touches one (putback.py)
TOOLS = ("vcrctl.exe", "glideprobe.exe")
VCRCTL_QUERIES = (("vcrctl_info.txt", "info"), ("vcrctl_clock.txt", "clock"), ("vcrctl_fifo.txt", "fifo"))
AGENT_ITEMS = (("sysinfo.json", "SYSINFO"), ("displaycfg.json", "DISPLAYCFG get"))
# the agent's EXEC ends a command after 60 s (agent/src/exec.c EXEC_TIMEOUT_MS) and answers with whatever
# it printed, with no marker: a vcrctl answer with no JSON that took this long counts as a hang
EXEC_LIMIT_S = 60
# typeperf's counters, in the order of its CSV columns. Read by POSITION, as perf_1217/d3sky/memwatch.py does:
# a counter whose instance is missing reads -1 in the rows and is left out of the header (retro-3dfx FINDINGS,
# "Measuring memory on an XP box")
PERF_COUNTERS = ((r"\Processor(_Total)\% Processor Time", "cpu_pct"),
                 (r"\Processor(_Total)\% Privileged Time", "privileged_pct"),
                 (r"\Processor(_Total)\% Interrupt Time", "interrupt_pct"),
                 (r"\Processor(_Total)\% DPC Time", "dpc_pct"),
                 (r"\Processor(_Total)\Interrupts/sec", "interrupts_per_s"),
                 (r"\Memory\Cache Bytes", "cache_mb"),
                 (r"\Memory\Pool Nonpaged Bytes", "pool_nonpaged_mb"))
PERF_SAMPLES = 6
PERF_CMD = ("EXEC cmd /c typeperf " + " ".join(f'"{p}"' for p, _ in PERF_COUNTERS)
            + f" -si 1 -sc {PERF_SAMPLES}")
# vcr_fifo_result, include/vcr_fifoguard.h 106-115
FIFO_RESULT = {0: "NOTHING", 1: "RESET", 2: "OWNED", 3: "SLI", 4: "UNARMED", 5: "RESET_FAILED", 6: "GAVE_UP",
               7: "NO_BUS", 8: "BAD_REQUEST", 9: "NOT_VOODOO"}
FIFO_ALARM = (5, 6, 7, 8, 9)
# worst last: the exit status when several hold
SEVERITY = (0, 1, 6, 3, 5, 2)


def worse(a, b):
    return a if SEVERITY.index(a) >= SEVERITY.index(b) else b


def ring_tag(tag):
    return f"rtcs_{tag}"


def plan_lines(tag="<tag>"):
    out = ["PING (the agent answers)",
           "PROCLIST -> proclist.json (stop here if a game, vcrctl.exe or glideprobe.exe runs)"]
    out += [f"{c} -> {f}" for f, c in AGENT_ITEMS]
    out += [f"{PERF_CMD} -> perf.csv, perf.json"]
    out += [rf"EXEC {VCRCTL} {sub} -> {f}" for f, sub in VCRCTL_QUERIES]
    out += ["(the fifo answer judged by board_alarm: exit 6 when the board is not well)",
            rf"EXEC cmd /c {VCRCTL} log > C:\vcr\ring_{ring_tag(tag)}.txt 2>&1, DOWNLOAD it -> ring_{ring_tag(tag)}.txt",
            "PROCLIST -> proclist_end.json (a vcrctl.exe or glideprobe.exe still running: exit 5)",
            "PING (the agent still answers)"]
    return out


def load_round_module():
    sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
    import v56k_aa_round as ar                 # noqa: E402 - its agent helpers, GLIDE_APPS, save_ring
    return ar


def drop_edid(text):
    return re.sub(r'("edid"\s*:\s*")[0-9a-fA-F]*"', r'\1(dropped)"', text)


def edid_blanker():
    """(blank, how): silicon_battery.blank_edid_serial, which blanks the 0xFF descriptor (the unit's serial)
    of the 128-byte block vcrctl info prints; an EDID it cannot parse, or a failure to load it, drops the
    whole EDID instead - the serial is never kept"""
    try:
        sys.path.append(str(KMD / "tools"))
        from silicon_battery import blank_edid_serial   # noqa: E402
    except Exception as e:                    # noqa: BLE001 - any failure: drop the EDID instead
        return drop_edid, f"EDID dropped ({type(e).__name__} loading silicon_battery)"

    def blank(text):
        t = blank_edid_serial(text)
        m = re.search(r'"edid"\s*:\s*"([0-9a-fA-F]*)"', t)
        return drop_edid(t) if m and len(m.group(1)) != 256 else t
    return blank, "serial blanked by silicon_battery.blank_edid_serial"


def first_json(text):
    """the first {...} line of a vcrctl answer, parsed, or None"""
    for line in (text or "").splitlines():
        s = line.strip()
        if s.startswith("{"):
            try:
                return json.loads(s)
            except ValueError:
                return None
    return None


def board_alarm(j):
    """why vcrctl fifo's answer (a QUERY: it writes nothing) says the board is not well, or None. ok:false
    answers count too: vcrctl says ok:false (exit 2) for RESET_FAILED and BAD_REQUEST. An answer with no
    "result" (an older vcrctl) is recorded, never judged.
      result 5-9  RESET_FAILED, GAVE_UP, NO_BUS, BAD_REQUEST, NOT_VOODOO (or a result this step does
                  not know)
      fails > 0   a guard reset failed and no check has answered NOTHING since (vcr_fifo_fails_next)
      owners > 0  a live process holds Glide mappings while no game runs (owner_pid)
      busy        CMD0 or CMD1 busy in BOTH status reads: the command stream is stalled (status 0xa1f
                  with the stale FIFO of 2026-09-29, include/vcr_fifoguard.h 10-27)
    Recorded, never an alarm: 1 (a FIFO left on and idle - what a GUARD would reset: data for the
    diagnosis, and what the unmap guard's @1 resets when a Glide close leaves one), 2 OWNED (judged by
    owners), 3 SLI, 4 UNARMED."""
    if not isinstance(j, dict) or "result" not in j:
        return None
    why = []
    try:
        r = int(j.get("result"))
    except (TypeError, ValueError):
        return f"result {j.get('result')!r} is not a number"
    if r in FIFO_ALARM or r not in FIFO_RESULT:
        why.append(f"result {r} {FIFO_RESULT.get(r, '(not a result this step knows)')}")
    try:
        fails, owners = int(j.get("fails") or 0), int(j.get("owners") or 0)
    except (TypeError, ValueError):
        fails = owners = 0
        why.append("fails/owners are not numbers")
    if fails > 0:
        why.append(f"fails {fails}: a FIFO guard reset failed and nothing has answered NOTHING since")
    if owners > 0:
        why.append(f"owners {owners} (pid {j.get('owner_pid')}): a live process holds Glide mappings while "
                   f"no game runs")
    sb, sa = j.get("status_before"), j.get("status_after")

    def cmd_busy(s):
        return isinstance(s, dict) and bool(s.get("cmd0_busy") or s.get("cmd1_busy"))
    if cmd_busy(sb) and cmd_busy(sa):
        why.append(f"the command stream is busy in both status reads ({sb.get('raw')}, {sa.get('raw')})")
    return "; ".join(why) or None


def parse_perf(text):
    """typeperf's CSV -> {"samples", "used", "counters": {key: {"mean", "min", "max", "n"} or None}}, the
    data rows after the first, columns by POSITION; MB for the *_mb counters. None when fewer than two
    data rows came back."""
    rows = []
    for rec in csv.reader(io.StringIO(text or "")):
        if len(rec) < 2 or not rec[0][:2].isdigit():
            continue                              # the header, blank lines, "Exiting, please wait..."
        vals = []
        for raw in rec[1:1 + len(PERF_COUNTERS)]:
            try:
                v = float(raw)
            except ValueError:
                v = -1.0
            vals.append(None if v < 0 else v)
        vals += [None] * (len(PERF_COUNTERS) - len(vals))
        rows.append(vals)
    if len(rows) < 2:
        return None
    use, out = rows[1:], {}
    for i, (_, key) in enumerate(PERF_COUNTERS):
        xs = [r[i] for r in use if r[i] is not None]
        k = 1 / 1048576 if key.endswith("_mb") else 1
        out[key] = ({"mean": round(statistics.mean(xs) * k, 2), "min": round(min(xs) * k, 2),
                     "max": round(max(xs) * k, 2), "n": len(xs)} if xs else None)
    return {"samples": len(rows), "used": len(use), "counters": out}


def running_of(procs, ar):
    """(games, tools) running, from a PROCLIST answer's process list"""
    names = {str(p.get("name", "")).lower() for p in procs}
    games = sorted(names & ({g.lower() for g in ar.GLIDE_APPS} | set(MORE_GAMES)))
    return games, sorted(names & set(TOOLS))


async def snapshot(host, out, tag, ar):
    rec = {"tag": tag, "host": host, "started": datetime.now().isoformat(timespec="seconds"),
           "items": {}, "stopped": None}
    out.mkdir(parents=True, exist_ok=True)

    def save():
        (out / "snap.json").write_text(json.dumps(rec, indent=1) + "\n")

    def item(name, status, **kw):
        rec["items"][name] = {"status": status, "t": round(time.time(), 1), **kw}
        save()

    if not await ar.alive(host, tries=2):
        rec["stopped"] = "the agent did not answer a PING before the snapshot"
        save()
        return 2
    try:
        st, d = await ar.cmd(host, "PROCLIST", 60)
        procs = json.loads(d.decode("latin-1", "replace"))
        games, tools = running_of(procs, ar)
    except Exception as e:                    # noqa: BLE001 - unreadable PROCLIST: nothing else is asked
        item("proclist.json", "UNREADABLE", why=f"{type(e).__name__}: {e}")
        rec["stopped"] = "PROCLIST could not say whether a game runs - nothing else asked"
        save()
        return 3
    (out / "proclist.json").write_bytes(d)
    item("proclist.json", "ok", processes=len(procs))
    if games or tools:
        rec["stopped"] = (f"{', '.join(games + tools)} running - nothing after PROCLIST asked"
                          + (" (a vcrctl or glideprobe left running may be stuck in the kernel)" if tools else ""))
        save()
        return 3
    rc = 0
    for fname, c in AGENT_ITEMS:
        try:
            st, d = await ar.cmd(host, c, 60)
            (out / fname).write_bytes(d)
            ok = st != ar.RESP_ERROR
            if ok:
                json.loads(d.decode("latin-1", "replace"))
            item(fname, "ok" if ok else "UNREADABLE", why="" if ok else d.decode("latin-1", "replace")[:200])
        except Exception as e:                # noqa: BLE001
            item(fname, "UNREADABLE", why=f"{type(e).__name__}: {e}")
            ok = False
        rc = worse(rc, 0 if ok else 1)
    t0 = time.monotonic()
    try:
        t = await ar.text(host, PERF_CMD, 90)
        (out / "perf.csv").write_text(t)
        pf = parse_perf(t)
        if pf:
            (out / "perf.json").write_text(json.dumps(pf, indent=1) + "\n")
            item("perf.csv", "ok", s=round(time.monotonic() - t0, 1), samples=pf["samples"])
        else:
            first = next((x.strip() for x in t.splitlines() if x.strip()), "(no output)")
            item("perf.csv", "UNREADABLE", why=f"fewer than 2 typeperf data rows: {first[:160]}")
            rc = worse(rc, 1)
    except Exception as e:                    # noqa: BLE001 - a CPU sample that failed never stops the step
        item("perf.csv", "UNREADABLE", why=f"{type(e).__name__}: {e}", s=round(time.monotonic() - t0, 1))
        rc = worse(rc, 1)
    blank, how = edid_blanker()
    rec["edid"] = how
    hung = False
    for fname, sub in VCRCTL_QUERIES:
        if hung:
            item(fname, "NOT ASKED", why="an earlier vcrctl query did not answer")
            continue
        t0 = time.monotonic()
        try:
            t = await ar.text(host, rf"EXEC {VCRCTL} {sub}", 90)
        except Exception as e:                # noqa: BLE001 - EXEC timed out: vcrctl may be waiting in the kernel
            item(fname, "UNREADABLE", why=f"{type(e).__name__}: {e}", s=round(time.monotonic() - t0, 1))
            hung = True
            rec["hung"] = f"vcrctl {sub} did not answer ({type(e).__name__})"
            continue
        took = time.monotonic() - t0
        if sub == "info":
            t = blank(t)
        (out / fname).write_text(t)
        j = first_json(t)
        # the fifo query answers ok:false for RESET_FAILED and BAD_REQUEST with its whole JSON: an
        # answer, judged by board_alarm below; any other ok:false is an older vcrctl's "unknown command"
        answered = bool(j) and (j.get("ok") is True or (sub == "fifo" and j.get("cmd") == "fifo" and "result" in j))
        if not j and took >= EXEC_LIMIT_S - 5:
            hung = True                       # the agent's EXEC limit, not an answer: vcrctl may be stuck
            rec["hung"] = f"vcrctl {sub}: no JSON after {took:.0f} s (the agent's EXEC limit)"
        item(fname, "ok" if answered else "UNREADABLE", s=round(took, 1),
             why="" if answered else ("this vcrctl answered ok:false - " + str(j.get("error", ""))[:160] if j
                                      else f"no JSON in the answer after {took:.0f} s"
                                      + (" - the agent's EXEC limit: counted as a hang" if hung else "")))
        rc = worse(rc, 0 if answered else 1)
        if sub == "fifo" and j:
            alarm = board_alarm(j)
            if alarm:
                rec["board_alarm"] = alarm
                rc = worse(rc, 6)
    if hung:
        item(f"ring_{ring_tag(tag)}.txt", "NOT ASKED", why="an earlier vcrctl query did not answer")
        rc = worse(rc, 5)
    else:
        n = await ar.save_ring(host, out, ring_tag(tag))
        item(f"ring_{ring_tag(tag)}.txt", "ok" if n else "UNREADABLE", bytes=n)
        rc = worse(rc, 0 if n else 1)
    try:
        st, d = await ar.cmd(host, "PROCLIST", 60)
        procs = json.loads(d.decode("latin-1", "replace"))
        games, tools = running_of(procs, ar)
        (out / "proclist_end.json").write_bytes(d)
        item("proclist_end.json", "ok", processes=len(procs))
        if tools:
            rec["stuck"] = (f"{', '.join(tools)} still running after the snapshot's queries - it may be stuck "
                            f"in the kernel")
            rc = worse(rc, 5)
        if games:
            rec["stopped"] = f"{', '.join(games)} running at the end of the snapshot"
            rc = worse(rc, 3)
    except Exception as e:                    # noqa: BLE001 - the closing PING decides whether the agent is gone
        item("proclist_end.json", "UNREADABLE", why=f"{type(e).__name__}: {e}")
        rc = worse(rc, 1)
    if not await ar.alive(host, tries=2):
        rec["stopped"] = "the agent stopped answering during the snapshot"
        save()
        return 2
    rec["finished"] = datetime.now().isoformat(timespec="seconds")
    save()
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("outdir", nargs="?")
    ap.add_argument("tag", nargs="?")
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--plan", action="store_true", help="print what a snapshot asks; no connection")
    a = ap.parse_args(argv)
    if a.plan:
        load_round_module()                   # the import alone: no connection is made at import
        blank, how = edid_blanker()
        for line in plan_lines(a.tag or "<tag>"):
            print("SNAP PLAN:", line)
        print(f"SNAP PLAN: EDID serial: {how}")
        return 0
    if not a.outdir or not a.tag or not re.fullmatch(r"[A-Za-z0-9]+", a.tag):
        ap.error("an outdir and a tag of letters and digits are needed (or --plan)")
    out = Path(a.outdir)
    if (out / "snap.json").exists():
        print(f"SNAP: {out}/snap.json is there already - an earlier snapshot is evidence; not overwritten")
        return 4
    ar = load_round_module()
    rc = asyncio.run(snapshot(a.host, out, a.tag, ar))
    rec = json.loads((out / "snap.json").read_text()) if (out / "snap.json").exists() else {}
    bad = [f"{k} {v['status']}" for k, v in rec.get("items", {}).items() if v.get("status") != "ok"]
    said = [rec[k] for k in ("stopped", "hung", "stuck") if rec.get(k)]
    if rec.get("board_alarm"):
        said.append("THE BOARD IS NOT WELL: " + rec["board_alarm"])
    print(f"SNAP {a.tag}: exit {rc}" + "".join(f" - {s}" for s in said) + (f" - {'; '.join(bad)}" if bad else ""))
    return rc


if __name__ == "__main__":
    sys.exit(main())
