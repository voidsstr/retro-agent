#!/usr/bin/env python3
r"""snap.py - one READ-ONLY snapshot of .124 between two rounds of the icd0105_rtcs step (clean-room
lane, V5 6000 on vcr-kmd, written 2026-12-22). Taken only while no game runs.

    snap.py <outdir> <tag> [--host 192.168.1.124]
    snap.py --plan          prints what a snapshot asks the box and touches nothing (no connection)

Writes into <outdir>, one file per item, in this order:
  proclist.json        PROCLIST         agent/src/process.c handle_proclist: one CreateToolhelp32Snapshot walk
  sysinfo.json         SYSINFO          agent/src/sysinfo.c add_memory_info: GlobalMemoryStatus inside the
                                        agent, no child process. This is the "physical memory free" item: a
                                        wmic one-liner would start wmiprvse.exe, which the bench quiesces
                                        before every cell, and the snapshot would then change what it reads
  displaycfg.json      DISPLAYCFG get   agent/src/display.c display_get: EnumDisplaySettings(ENUM_CURRENT_SETTINGS)
  vcrctl_info.txt      vcrctl info      the monitor's EDID serial blanked (tools/silicon_battery.py
                                        blank_edid_serial, or the whole EDID dropped when that cannot load)
  vcrctl_clock.txt     vcrctl clock     no argument = GET
  vcrctl_fifo.txt      vcrctl fifo      no --guard = QUERY
  ring_rtcs_<tag>.txt  vcrctl log       v56k_aa_round.save_ring, the same call every round makes at its end
  snap.json            what was asked, when, and how each item answered
Why each vcrctl query reads and writes nothing on the card: ../icd0105_rtcs/README.md, "The snapshots".
The ring is read LAST, so the lines between two snapshots' rings hold the later snapshot's own queries;
rtcssum.py labels them.

Exit status:
  0  every item answered
  1  an item could not be read (recorded as UNREADABLE in snap.json; the step goes on)
  1  ... also when a vcrctl query hung (no answer, or none with JSON after the agent's 60 s EXEC limit):
     the vcrctl queries after it and the ring are then NOT ASKED
  2  the agent did not answer (before, or after the queries) - the box may have frozen: the step stops
  3  a game or another Glide/Direct3D program is running, or PROCLIST could not say: nothing after PROCLIST
     was asked (vcrctl's ExtEscape would wait in the kernel behind a program holding the display lock)
  4  <outdir>/snap.json exists already: an earlier snapshot is evidence and is not overwritten
"""
import argparse
import asyncio
import json
import re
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
VCRCTL_QUERIES = (("vcrctl_info.txt", "info"), ("vcrctl_clock.txt", "clock"), ("vcrctl_fifo.txt", "fifo"))
AGENT_ITEMS = (("sysinfo.json", "SYSINFO"), ("displaycfg.json", "DISPLAYCFG get"))
# the agent's EXEC ends a command after 60 s (agent/src/exec.c EXEC_TIMEOUT_MS) and answers with whatever
# it printed, with no marker: a vcrctl answer with no JSON that took this long counts as a hang
EXEC_LIMIT_S = 60


def ring_tag(tag):
    return f"rtcs_{tag}"


def plan_lines(tag="<tag>"):
    out = ["PING (the agent answers)", "PROCLIST -> proclist.json (stop here if a game runs)"]
    out += [f"{c} -> {f}" for f, c in AGENT_ITEMS]
    out += [rf"EXEC {VCRCTL} {sub} -> {f}" for f, sub in VCRCTL_QUERIES]
    out += [rf"EXEC cmd /c {VCRCTL} log > C:\vcr\ring_{ring_tag(tag)}.txt 2>&1, DOWNLOAD it -> ring_{ring_tag(tag)}.txt",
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
        names = {str(p.get("name", "")).lower() for p in procs}
    except Exception as e:                    # noqa: BLE001 - unreadable PROCLIST: nothing else is asked
        item("proclist.json", "UNREADABLE", why=f"{type(e).__name__}: {e}")
        rec["stopped"] = "PROCLIST could not say whether a game runs - nothing else asked"
        save()
        return 3
    (out / "proclist.json").write_bytes(d)
    item("proclist.json", "ok", processes=len(procs))
    running = sorted(names & ({g.lower() for g in ar.GLIDE_APPS} | set(MORE_GAMES)))
    if running:
        rec["stopped"] = f"a game is running ({', '.join(running)}) - nothing after PROCLIST asked"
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
        rc = rc or (0 if ok else 1)
    blank, how = edid_blanker()
    rec["edid"] = how
    hung = False
    for fname, sub in VCRCTL_QUERIES:
        if hung:
            item(fname, "NOT ASKED", why="an earlier vcrctl query did not answer")
            rc = rc or 1
            continue
        t0 = time.monotonic()
        try:
            t = await ar.text(host, rf"EXEC {VCRCTL} {sub}", 90)
        except Exception as e:                # noqa: BLE001 - EXEC timed out: vcrctl may be waiting in the kernel
            item(fname, "UNREADABLE", why=f"{type(e).__name__}: {e}", s=round(time.monotonic() - t0, 1))
            hung, rc = True, rc or 1
            continue
        took = time.monotonic() - t0
        if sub == "info":
            t = blank(t)
        (out / fname).write_text(t)
        j = first_json(t)
        ok = bool(j) and j.get("ok") is True
        if not j and took >= EXEC_LIMIT_S - 5:
            hung = True                       # the agent's EXEC limit, not an answer: vcrctl may be stuck
        item(fname, "ok" if ok else "UNREADABLE", s=round(took, 1),
             why="" if ok else ("this vcrctl answered ok:false - " + str(j.get("error", ""))[:160] if j
                                else f"no JSON in the answer after {took:.0f} s"
                                + (" - the agent's EXEC limit: counted as a hang" if hung else "")))
        rc = rc or (0 if ok else 1)
    if hung:
        item(f"ring_{ring_tag(tag)}.txt", "NOT ASKED", why="an earlier vcrctl query did not answer")
        rc = rc or 1
    else:
        n = await ar.save_ring(host, out, ring_tag(tag))
        item(f"ring_{ring_tag(tag)}.txt", "ok" if n else "UNREADABLE", bytes=n)
        rc = rc or (0 if n else 1)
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
    print(f"SNAP {a.tag}: exit {rc}" + (f" - {rec['stopped']}" if rec.get("stopped") else "")
          + (f" - {'; '.join(bad)}" if bad else ""))
    return rc


if __name__ == "__main__":
    sys.exit(main())
