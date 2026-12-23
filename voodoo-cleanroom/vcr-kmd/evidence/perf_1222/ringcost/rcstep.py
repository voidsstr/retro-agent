#!/usr/bin/env python3
r"""rcstep.py - the chores around the ring-cost step on .124 (clean-room lane, shadow FIFO P0, 2026-12-22).

The step (run_ringcost.sh) runs OUR microbench ringcost.exe (vcr-kmd/tools/ringcost.c) once on .124
after a clean boot: what writing a cached FIFO mirror and copying it out costs the Athlon XP
(shadow-fifo.md sec. 9.2, P0's microbench row). This tool does everything around it, and turns
its output into the costs shadowsim.py takes (--costs):

    rcstep.py clear [--save DIR] [--wait-agent S] [--proc-wait S]
        box: this step's files in C:\RETRO_AGENT\cr (ringcost_<md8>.exe / .jsonl - nothing else is
        ever touched) are deleted and the folder listed to prove them gone. A ringcost still running
        (an interrupted step: EXECW goes on without its caller) is waited for up to --proc-wait s
        (default 120), then ended with taskkill /f - it is our own CPU benchmark, it holds no board,
        no file but its own, and nothing it does can be left half-done - and PROCLIST read again. A
        .jsonl not yet saved is DOWNLOADed into --save first. The agent is waited for (PING) up to
        --wait-agent s (default 300: the put-back may come while the box reboots). Exit 1 when a
        file or a process is left, or the folder cannot be listed.
    rcstep.py stage EXE
        box: UPLOAD EXE as C:\RETRO_AGENT\cr\ringcost_<md8>.exe, then DOWNLOAD it back: its md5 must
        be EXE's. Exit 1 if not.
    rcstep.py run EXE --out DIR [--timeout S] [--expect-cpu V:F:M] [-- ringcost args]
        box: v56k_bench's quiesce (the lane's list of background CPU thieves), then EXECW S (default
        600) the staged exe, its JSON lines to C:\RETRO_AGENT\cr\ringcost_<md8>.jsonl; its stdout
        saved as DIR/run_stdout.txt and the JSON lines DOWNLOADed as DIR/ringcost.jsonl (byte count
        checked against the folder listing). Exit 1 on the EXECW timeout marker, no summary line,
        a file that did not come back whole, or JSON lines `read` refuses.
    rcstep.py read FILE [--expect-cpu V:F:M] [--json OUT]
        offline: the JSON lines checked - a header from ringcost version 1 first, an "end" line
        last that counts every line, nothing torn, no "error" line - then a table: the CPU,
        every ring and destination as allocated, the write cost per ring (cycles a byte, ms per
        700 KB frame, the miss cost over the L1-resident ring), the copy-out's issue cost, RDTSC
        and the site stand-in. --expect-cpu AuthenticAMD:6:8 refuses another CPU (.124 is an Athlon
        XP 2400+, family 6 model 8): numbers from any other machine are not .124's. Exit 1 if not.
    rcstep.py costs FILE --out COSTS.json [--temp warm] [--pfw none] [--insn mov] [--slice 896]
                   [--expect-cpu V:F:M]
        offline: the costs for shadowsim.py --costs: miss_cpb.plain = plain_1m - base_16k,
        miss_cpb.aliased = alias_1m - base_16k (cycles a byte, the same temperature; the base
        without PREFETCHW, so a prefetch's own instructions count against it), copy_mbps = the copy
        into the cached destination (the issue rate - the bus is shadowsim's own model),
        site_cycles = the site stand-in; and sec. 3.5's rule: a plain mirror over 0.3 ms per 700 KB
        moves the aliased mirror into P1. The file says "measured": true only with --expect-cpu (the
        CPU checked): without it the costs are some machine's, and shadowsim.py then calls them
        UNMEASURED and says why.
    rcstep.py selftest
        offline: every subcommand above against a simulated box and synthetic JSON lines.

Every box call goes through v56k_bench's Box (one connection per command, closed after it). Nothing
here starts a game, switches a mode, or touches a driver or the card. One registry value is written,
by the lane's quiesce that `run` calls: its AI_DISABLE sets HKLM\Software\RetroAgent\AIEngine to 0 -
the agent's AI-engine switch, at its default (off) - so no retro-infer.exe runs beside the bench.
"""
import argparse
import asyncio
import contextlib
import hashlib
import io
import json
import math
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
sys.dont_write_bytecode = True               # no __pycache__ beside the evidence

HOST = "192.168.1.124"
CR = r"C:\RETRO_AGENT\cr"
OWNED = re.compile(r"^ringcost_[0-9a-f]{8}\.(exe|jsonl)$", re.I)
TOOL_VERSION = "1"
REF_BYTES = 699926                           # RtCW's bytes a frame (shadow-fifo.md sec. 7.2)
RULE_MS = 0.3                                # sec. 3.5: a plain mirror over this per 700 KB -> aliased into P1
TEMPS = ("warm", "cold", "polluted")
PFWS = ("none", "hook", "block")
RINGS = ("base_16k", "plain_64k", "alias_64k", "plain_1m", "alias_1m")
DSTS = ("cached_16k", "uncached_64k", "wc_64k")


def md5_of(data):
    return hashlib.md5(data).hexdigest()


def box_names(exe_bytes):
    m8 = md5_of(exe_bytes)[:8]
    return f"ringcost_{m8}.exe", f"ringcost_{m8}.jsonl"


def real_box():
    from v56k_bench import Box
    return Box(HOST)


def lane_quiesce():
    from v56k_bench import quiesce
    return quiesce


# --------------------------------------------------------------------------- #
# the JSON lines
# --------------------------------------------------------------------------- #

class Refused(Exception):
    pass


def parse_cpu(spec):
    """'AuthenticAMD:6:8' -> ('AuthenticAMD', 6, 8)"""
    try:
        v, f, m = spec.split(":")
        return v, int(f), int(m)
    except ValueError:
        raise Refused(f"--expect-cpu wants VENDOR:FAMILY:MODEL, not {spec!r}")


def check_cpu(h, expect_cpu):
    """raises Refused unless the run's header names the CPU --expect-cpu gives"""
    v, f, m = parse_cpu(expect_cpu) if isinstance(expect_cpu, str) else expect_cpu
    c = h.get("cpu", {})
    got = (c.get("vendor"), c.get("family"), c.get("model"))
    if got != (v, f, m):
        raise Refused(f"the CPU is {got[0]} family {got[1]} model {got[2]} ({c.get('brand', '?').strip()}), "
                      f"not {v} family {f} model {m}: these are not that machine's numbers")


def read_jsonl(data, expect_cpu=None):
    """bytes -> {"header", "rings", "dsts", "writes", "copies", "skipped", "rdtsc", "site", "end"};
    raises Refused when the file is not one whole ringcost run."""
    if not data:
        raise Refused("empty file")
    text = data.decode("ascii", errors="replace")
    if not text.endswith("\n"):
        raise Refused("the last line is torn (no newline): the run died while writing")
    lines = text.splitlines()
    recs = []
    for i, ln in enumerate(lines, 1):
        try:
            r = json.loads(ln)
        except ValueError:
            raise Refused(f"line {i} is not JSON")
        if not isinstance(r, dict) or "type" not in r:
            raise Refused(f"line {i} has no type")
        recs.append(r)
    h = recs[0]
    if h.get("type") != "header" or h.get("tool") != "ringcost":
        raise Refused("the first line is not ringcost's header")
    if h.get("version") != TOOL_VERSION:
        raise Refused(f"ringcost version {h.get('version')!r}, this reader knows {TOOL_VERSION!r}")
    out = {"header": h, "rings": {}, "dsts": {}, "writes": [], "copies": [], "skipped": [],
           "rdtsc": None, "site": None, "end": None}
    for i, r in enumerate(recs[1:], 2):
        t = r["type"]
        if out["end"] is not None:
            raise Refused(f"line {i} comes after the end line")
        if t == "header":
            raise Refused(f"a second header at line {i}")
        if t == "error":
            raise Refused(f"the run reported an error: {r.get('what', '?')}")
        if t == "ring":
            out["rings"][r["ring"]] = r
        elif t == "dst":
            out["dsts"][r["dst"]] = r
        elif t == "write":
            out["writes"].append(r)
        elif t == "copy":
            out["copies"].append(r)
        elif t == "skipped":
            out["skipped"].append(r)
        elif t == "rdtsc":
            out["rdtsc"] = r
        elif t == "site":
            out["site"] = r
        elif t == "end":
            out["end"] = r
        else:
            raise Refused(f"line {i}: unknown type {t!r}")
    e = out["end"]
    if e is None:
        raise Refused("no end line: the run did not finish")
    if e.get("ok") is not True or e.get("lines") != len(recs):
        raise Refused(f"the end line says {e.get('lines')} lines, the file has {len(recs)}")
    if not out["writes"]:
        raise Refused("no write measurement at all")
    hz = h.get("tsc_hz")
    if not isinstance(hz, (int, float)) or not 1e8 < hz < 1e10:
        raise Refused(f"the header's tsc_hz {hz!r} is not a clock")
    if expect_cpu:
        check_cpu(h, expect_cpu)
    return out


def write_row(run, ring, temp, pfw):
    for r in run["writes"]:
        if r["ring"] == ring and r["temp"] == temp and r["pfw"] == pfw:
            return r
    return None


def copy_row(run, dst, insn, slice_):
    for r in run["copies"]:
        if r["dst"] == dst and r["insn"] == insn and r["slice"] == slice_:
            return r
    return None


def ms_per_frame(cpb, hz):
    return cpb * REF_BYTES / hz * 1e3


def miss(run, ring, temp, pfw):
    """the ring's cycles a byte over the L1-resident base (same temperature, base without PREFETCHW)"""
    r, b = write_row(run, ring, temp, pfw), write_row(run, "base_16k", temp, "none")
    if r is None or b is None:
        return None
    return r["cpb_med"] - b["cpb_med"]


def summary_text(run):
    h, c = run["header"], run["header"].get("cpu", {})
    hz = h["tsc_hz"]
    o = io.StringIO()
    p = lambda *a: print(*a, file=o)  # noqa: E731
    p(f"CPU: {c.get('brand', '?').strip()} ({c.get('vendor')}, family {c.get('family')} model {c.get('model')} "
      f"stepping {c.get('stepping')}); TSC {hz / 1e6:.2f} MHz against QPC")
    p(f"  MMX {c.get('mmx')}, SSE {c.get('sse')}, SSE2 {c.get('sse2')}, MMXExt {c.get('mmxext')}, 3DNow! {c.get('3dnow')}, "
      f"3DNowExt {c.get('3dnowext')}, PRFCHW bit {c.get('prefetch_bit')} -> PREFETCHW {'yes' if c.get('prefetchw') else 'NO'}, "
      f"FEMMS {'yes' if c.get('femms') else 'no'}")
    p(f"  L1D {c.get('l1d_kb')} KB {c.get('l1d_assoc')}-way {c.get('l1d_line')} B lines; L2 {c.get('l2_kb')} KB "
      f"(assoc code {c.get('l2_assoc_code')}) {c.get('l2_line')} B lines; OS {h.get('os', {}).get('major')}."
      f"{h.get('os', {}).get('minor')} build {h.get('os', {}).get('build')} {h.get('os', {}).get('csd')}")
    fr = h.get("frame", {})
    p(f"frame: {fr.get('bytes')} B in {fr.get('packets')} packets; {h.get('args')}")
    for n in RINGS:
        r = run["rings"].get(n)
        p(f"ring {n:10s} {'ok ' if r and r.get('ok') else 'NO '} {r.get('how') if r else '(not reported)'}"
          + (f" (error {r.get('error')})" if r and not r.get("ok") else ""))
    for n in DSTS:
        d = run["dsts"].get(n)
        if d:
            p(f"dst  {n:12s} {'ok' if d.get('ok') else 'REFUSED (error %s)' % d.get('error')}; protect asked "
              f"{d.get('protect_asked')} got {d.get('protect_got')}; reads {d.get('read_cycles_per_line')} cycles a line "
              f"({d.get('read_vs_cached')}x cached) = {d.get('reads_like')}")
    if run["rdtsc"]:
        p(f"RDTSC: {run['rdtsc']['cycles_med']} cycles")
    p("")
    p("write cost (32-bit mov stores), cycles a byte (median) | ms per 700 KB | miss cycles a byte over base_16k:")
    for temp in TEMPS:
        for pfw in PFWS:
            cells = []
            for n in RINGS:
                r = write_row(run, n, temp, pfw)
                if r is None:
                    continue
                mm = miss(run, n, temp, pfw)
                cells.append(f"{n} {r['cpb_med']:.3f} | {ms_per_frame(r['cpb_med'], hz):.3f}"
                             + ("" if n == "base_16k" and pfw == "none" or mm is None else f" | {mm:+.3f}"))
            if cells:
                p(f"  {temp:8s} pfw {pfw:5s}: " + "; ".join(cells))
    p("")
    p("copy-out issue cost (cycles a byte, MB/s, cycles a slice):")
    for r in run["copies"]:
        p(f"  {r['dst']:12s} {r['insn']:4s} ({r['mmx_end']:5s}) slice {r['slice']:5d}: {r['cpb_med']:.3f} c/B, "
          f"{r['mbps_med']:.0f} MB/s, {r['cycles_per_slice_med']:.0f} cycles a slice")
    for s in run["skipped"]:
        p(f"SKIPPED {s.get('what')}: {s.get('why')}")
    if run["site"]:
        p(f"site stand-in: {run['site']['cycles_med_per_check']} cycles a check ({run['site'].get('note')})")
    pm = miss(run, "plain_1m", "warm", "none")
    if pm is not None:
        ms = ms_per_frame(pm, hz)
        p(f"sec. 3.5's rule: the plain 1 MB mirror costs {ms:.3f} ms per 700 KB warm"
          + (" (below zero: the 1 MB ring ran no slower than the 16 KB one - no miss cost to see)" if ms < 0 else "")
          + " - " + (f"OVER {RULE_MS} ms: the aliased mirror moves into P1" if ms > RULE_MS
                     else f"not over {RULE_MS} ms: the aliased mirror stays a P4 knob"))
    return o.getvalue()


def make_costs(run, temp="warm", pfw="none", insn="mov", slice_=896, src_name="?", src_md5="?", expect_cpu=None):
    """the costs shadowsim.py --costs takes. "measured": true only when expect_cpu was given and the
    run's CPU is that one: numbers from a CPU nobody checked are not a measurement of .124"""
    h = run["header"]
    hz = h["tsc_hz"]
    if temp not in TEMPS or pfw not in PFWS or insn not in ("mov", "movq"):
        raise Refused(f"no such variant: temp {temp}, pfw {pfw}, insn {insn}")
    if expect_cpu:
        check_cpu(h, expect_cpu)
    notes = []
    mcpb = {}
    for kind, ring in (("plain", "plain_1m"), ("aliased", "alias_1m")):
        m = miss(run, ring, temp, pfw)
        if m is None:
            raise Refused(f"no {ring} / base_16k row for temp {temp}, pfw {pfw} (PREFETCHW absent, or the ring "
                          "could not be made: see the ring lines)")
        if m < 0:
            notes.append(f"{ring} measured {m:+.4f} cycles a byte under the base: set to 0")
            m = 0.0
        mcpb[kind] = round(m, 6)
    cr = copy_row(run, "cached_16k", insn, slice_)
    if cr is None:
        raise Refused(f"no copy row cached_16k {insn} slice {slice_}")
    site = run["site"]["cycles_med_per_check"] if run["site"] else None
    c = h.get("cpu", {})
    costs = {
        "measured": bool(expect_cpu),
        "source": (f"ringcost {src_name} (md5 {src_md5[:8]}) on {c.get('brand', '?').strip()} at "
                   f"{hz / 1e6:.2f} MHz: temp {temp}, pfw {pfw}, copy {insn} slice {slice_}"),
        "miss_cpb": mcpb,
        "copy_mbps": round(cr["mbps_med"], 3),
        "variant": {"temp": temp, "pfw": pfw, "insn": insn, "slice": slice_},
        "rule_3_5": {"plain_ms_per_700kb": round(ms_per_frame(mcpb["plain"], hz), 4),
                     "aliased_ms_per_700kb": round(ms_per_frame(mcpb["aliased"], hz), 4),
                     "threshold_ms": RULE_MS,
                     "aliased_into_p1": ms_per_frame(mcpb["plain"], hz) > RULE_MS},
        "tsc_hz": hz,
        "notes": notes,
    }
    if not expect_cpu:
        costs["unmeasured_reason"] = (f"rcstep.py costs ran without --expect-cpu: nothing checked that {c.get('vendor')} "
                                      f"family {c.get('family')} model {c.get('model')} is the machine meant")
    if site is not None:
        costs["site_cycles"] = round(float(site), 3)
        costs["site_cycles_source"] = "ringcost's stand-in (RDTSC + sec. 5.2's arithmetic), not P1's code"
    else:
        notes.append("no site line: shadowsim keeps its own site cost")
    return costs


# --------------------------------------------------------------------------- #
# the box
# --------------------------------------------------------------------------- #

async def listing(b, folder):
    """{lower-case name: DIRLIST entry} for folder, or None when the agent will not list it"""
    st, out = await b.cmd(f"DIRLIST {folder}")
    if st != 0:
        return None
    try:
        return {str(e.get("name") or "").lower(): e for e in json.loads(out or "[]")}
    except (ValueError, AttributeError):
        return None


async def delete_proven(b, folder, name):
    """DELETE folder\\name, then list the folder: True only when it is gone"""
    st, out = await b.cmd(rf"DELETE {folder}\{name}")
    if st != 0:
        print(rf"    DELETE {folder}\{name}: {out.strip()[:160]}")
    names = await listing(b, folder)
    return names is not None and name.lower() not in names


async def ours_running(b):
    """lower-case names of our exes running, or None when PROCLIST cannot be read"""
    st, out = await b.cmd("PROCLIST")
    if st != 0:
        return None
    try:
        procs = json.loads(out or "[]")
    except ValueError:
        return None
    return sorted({str(p.get("name") or "").lower() for p in procs
                   if OWNED.match(str(p.get("name") or "")) and str(p.get("name")).lower().endswith(".exe")})


async def wait_agent(b, secs, poll=10, sleep=asyncio.sleep):
    t = 0
    while True:
        try:
            st, out = await b.cmd("PING", timeout=20)
            if st == 0 and "PONG" in out:
                return True
        except Exception as e:                       # the box rebooting: refused, reset, timed out
            if t == 0:
                print(f"  the agent does not answer ({type(e).__name__}) - waiting up to {secs} s")
        if t >= secs:
            return False
        await sleep(poll)
        t += poll


async def do_clear(b, save=None, wait_secs=300, proc_wait=120, poll=10, sleep=asyncio.sleep):
    bad = 0
    if not await wait_agent(b, wait_secs, poll, sleep):
        print(f"!!! the agent on {HOST} did not answer in {wait_secs} s - nothing cleared")
        return 1
    run = await ours_running(b)
    if run is None:
        print("!!! PROCLIST cannot be read - a ringcost may still be running")
        bad += 1
    elif run:
        t = 0
        while run and t < proc_wait:
            print(f"  {', '.join(run)} still running (an interrupted step's EXECW) - waiting")
            await sleep(poll)
            t += poll
            run = await ours_running(b)
            if run is None:
                print("!!! PROCLIST cannot be read - a ringcost may still be running")
                bad += 1
                run = []
        for exe in run:
            st, out = await b.cmd(f'EXEC cmd /c taskkill /f /im "{exe}"', timeout=60)
            print(f"  {exe} still running after {proc_wait} s - taskkill /f (our own CPU benchmark: no board, "
                  f"no file but its own): {out.strip()[:120]}")
        if run:
            await sleep(poll)
            run = await ours_running(b)
            if run is None or run:
                print(f"!!! {'PROCLIST cannot be read' if run is None else ', '.join(run) + ' STILL running'}")
                bad += 1
    names = await listing(b, CR)
    if names is None:
        print(f"!!! {CR} cannot be listed")
        return 1
    mine = sorted((e.get("name"), e) for n, e in names.items() if OWNED.match(n))
    if not mine:
        print(rf"  {CR}: none of this step's files")
    for name, e in mine:
        if save and name.lower().endswith(".jsonl"):
            dest = Path(save) / name
            data = await b.download(rf"{CR}\{name}")
            if data is None or len(data) != e.get("size"):
                print(rf"!!! {CR}\{name} did not come back whole ({'unreadable' if data is None else len(data)} of "
                      f"{e.get('size')} bytes) - LEFT on the box")
                bad += 1
                continue
            Path(save).mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            print(rf"  {CR}\{name}: saved as {dest} ({len(data)} bytes)")
        ok = await delete_proven(b, CR, name)
        print(rf"  {CR}\{name}: {'deleted, listed gone' if ok else '!!! STILL THERE after DELETE'}")
        bad += not ok
    return 1 if bad else 0


async def do_stage(b, exe_bytes):
    exe_name, _ = box_names(exe_bytes)
    names = await listing(b, CR)
    if names is None:
        print(f"!!! {CR} cannot be listed - not staged")
        return 1
    await b.upload(rf"{CR}\{exe_name}", exe_bytes)
    back = await b.download(rf"{CR}\{exe_name}")
    if back is None or md5_of(back) != md5_of(exe_bytes):
        print(rf"!!! {CR}\{exe_name} did not read back as {md5_of(exe_bytes)} "
              f"({'unreadable' if back is None else md5_of(back)})")
        return 1
    print(rf"  staged {CR}\{exe_name} ({len(exe_bytes)} bytes, md5 {md5_of(exe_bytes)} read back)")
    return 0


async def do_run(b, exe_bytes, outdir, timeout=600, expect_cpu=None, args=(), quiesce=None):
    exe_name, out_name = box_names(exe_bytes)
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    quiesce = quiesce or lane_quiesce()
    await quiesce(b)
    print("  quiesced (v56k_bench's list)")
    line = rf"{CR}\{exe_name} --out {CR}\{out_name}" + "".join(" " + a for a in args)
    st, out = await b.cmd(f"EXECW {int(timeout)} {line}", timeout=timeout + 60)
    (outdir / "run_stdout.txt").write_text(out)
    print(f"  EXECW {int(timeout)} {line}: {out.strip()[:200]}")
    bad = 0
    if "[EXECW: timed out" in out:
        print(f"!!! ringcost did not finish in {timeout} s (EXECW killed it)")
        bad += 1
    if not re.search(r"^ringcost 1: ", out, re.M):
        print("!!! no ringcost summary line in its output")
        bad += 1
    names = await listing(b, CR)
    e = (names or {}).get(out_name.lower())
    if e is None:
        print(rf"!!! {CR}\{out_name} is not there")
        return 1
    data = await b.download(rf"{CR}\{out_name}")
    if data is None or len(data) != e.get("size"):
        print(rf"!!! {CR}\{out_name} did not come back whole")
        return 1
    dest = outdir / ("ringcost.jsonl" if not bad else "ringcost_partial.jsonl")
    dest.write_bytes(data)
    print(f"  saved {dest} ({len(data)} bytes, md5 {md5_of(data)})")
    try:
        run = read_jsonl(data, expect_cpu)
    except Refused as ex:
        print(f"!!! the JSON lines are refused: {ex}")
        return 1
    print(f"  {len(run['writes'])} write rows, {len(run['copies'])} copy rows, {len(run['skipped'])} skipped, "
          f"{run['end'].get('elapsed_ms')} ms on the box")
    return 1 if bad else 0


# --------------------------------------------------------------------------- #
# selftest: a simulated box, synthetic JSON lines
# --------------------------------------------------------------------------- #

def lower(p):
    return p.lower().rstrip("\\")


class FakeBox:
    """The agent commands this tool uses, over an in-memory disk. sticky: paths DELETE cannot remove;
    liar: paths DELETE answers OK for and leaves; short: paths DOWNLOAD returns one byte short of;
    unlistable: folders DIRLIST refuses; procs: running exe names; deaf: PROCLIST reads during which
    the process ignores taskkill; down: PINGs that fail before the agent answers; execw: what EXECW
    does - ("ok", jsonl bytes) writes the file and prints the summary, ("timeout", partial) adds the
    marker."""

    def __init__(self, files=(), sticky=(), short=(), unlistable=(), liar=(), procs=(), unkillable=False,
                 exit_after=None, down=0, proclist_fails=False, execw=None, corrupt_upload=False):
        self.disk = {}
        for path, data in files:
            self.put(path, data)
        self.sticky = {lower(s) for s in sticky}
        self.short = {lower(s) for s in short}
        self.unlistable = {lower(s) for s in unlistable}
        self.liar = {lower(s) for s in liar}
        self.procs = list(procs)
        self.unkillable = unkillable
        self.exit_after = exit_after             # PROCLIST reads after which the procs end by themselves
        self.down = down
        self.proclist_fails = proclist_fails
        self.execw = execw
        self.corrupt_upload = corrupt_upload
        self.log = []

    def put(self, path, data):
        d, n = path.rsplit("\\", 1)
        self.disk.setdefault(lower(d), {})[n.lower()] = (n, data)

    def has(self, path):
        d, n = path.rsplit("\\", 1)
        return n.lower() in self.disk.get(lower(d), {})

    async def cmd(self, command, timeout=60.0):
        self.log.append(command)
        verb, _, arg = command.partition(" ")
        if verb == "PING":
            if self.down > 0:
                self.down -= 1
                raise ConnectionRefusedError("fake box rebooting")
            return 0, "PONG"
        if verb == "DIRLIST":
            if lower(arg) in self.unlistable or lower(arg) not in self.disk:
                return 1, "ERR cannot list"
            return 0, json.dumps([{"name": n, "size": len(b)} for n, b in self.disk[lower(arg)].values()])
        if verb == "PROCLIST":
            if self.proclist_fails:
                return 1, "ERR cannot enumerate"
            if self.exit_after is not None:
                if self.exit_after <= 0:
                    self.procs = []
                self.exit_after -= 1
            return 0, json.dumps([{"name": n, "pid": 100 + i} for i, n in enumerate(self.procs)])
        if verb == "DELETE":
            if lower(arg) in self.sticky:
                return 1, "ERR access denied"
            if lower(arg) in self.liar:
                return 0, "OK"
            d, n = arg.rsplit("\\", 1)
            if self.disk.get(lower(d), {}).pop(n.lower(), None) is None:
                return 1, "ERR not found"
            return 0, "OK"
        if verb == "EXEC" and arg.startswith("cmd /c taskkill /f /im "):
            exe = arg.split('"')[1]
            if not self.unkillable:
                self.procs = [p for p in self.procs if p.lower() != exe.lower()]
            return 0, "SUCCESS"
        if verb == "EXEC" and arg.startswith("cmd /c taskkill"):
            return 0, ""                               # quiesce's list: nothing of it runs here
        if verb == "AI_DISABLE":
            return 0, "OK"
        if verb == "EXECW":
            secs, _, line = arg.partition(" ")
            exe, _, rest = line.partition(" ")
            if not self.has(exe):
                return 0, f"'{exe}' is not recognized as an internal or external command"
            out_path = rest.split("--out ", 1)[1].split(" ")[0]
            kind, data = self.execw or ("ok", b"")
            self.put(out_path, data)
            if kind == "timeout":
                return 0, "\n[EXECW: timed out, process tree killed]\n"
            return 0, "ringcost 1: AMD Athlon(tm) XP 2400+, 2004.5 MHz, 75 lines in x (15000 ms)\r\n"
        return 1, "ERR unknown"

    async def exec_(self, cmdline, timeout=90.0):
        st, out = await self.cmd(f"EXEC {cmdline}", timeout)
        return out

    async def upload(self, remote, data):
        self.log.append("UPLOAD " + remote)
        self.put(remote, data[:-1] if self.corrupt_upload else data)

    async def download(self, remote):
        self.log.append("DOWNLOAD " + remote)
        d, n = remote.rsplit("\\", 1)
        e = self.disk.get(lower(d), {}).get(n.lower())
        if e is None:
            return None
        return e[1][:-1] if lower(remote) in self.short else e[1]


def synth_jsonl(cpu=("AuthenticAMD", 6, 8), hz=2004.55e6, base=0.30, plain=1.50, alias=0.33,
                pfw=True, copy_mbps=6000.0, site=41.0, end=True, torn=False, error=False, extra=None):
    """A ringcost run in the documented format with known numbers: base_16k at `base` cycles a byte
    in every temperature, plain_1m and alias_1m at `plain` / `alias` (warm), cold +0.1 more,
    polluted +0.2 more on every ring (base included), PREFETCHW variants 0.05 cheaper on the 1 MB
    rings (when pfw)."""
    L = []
    h = {"type": "header", "tool": "ringcost", "version": "1", "exe_build": "synthetic",
         "cpu": {"vendor": cpu[0], "brand": "AMD Athlon(tm) XP 2400+", "family": cpu[1], "model": cpu[2],
                 "stepping": 1, "tsc": 1, "mmx": 1, "sse": 1, "sse2": 0, "max_ext": "0x80000008",
                 "mmxext": 1, "3dnow": 1 if pfw else 0, "3dnowext": 1 if pfw else 0,
                 "prefetch_bit": 0, "prefetchw": 1 if pfw else 0, "femms": 1 if pfw else 0, "l1d_kb": 64, "l1d_assoc": 2,
                 "l1d_line": 64, "l2_kb": 256, "l2_assoc_code": 8, "l2_line": 64},
         "tsc_hz": hz, "os": {"major": 5, "minor": 1, "build": 2600, "csd": "Service Pack 3"},
         "args": {"reps": 9}, "frame": {"bytes": 699924, "packets": 1523, "largest": 8192}}
    L.append(h)
    for n in RINGS:
        L.append({"type": "ring", "ring": n, "ok": True, "how": "synthetic", "error": 0})
    for n in DSTS:
        L.append({"type": "dst", "dst": n, "ok": n != "wc_64k", "error": 0 if n != "wc_64k" else 87,
                  "protect_asked": "0x4", "protect_got": "0x4", "read_cycles_per_line": 3.0,
                  "read_vs_cached": 1.0, "reads_like": "cached" if n == "cached_16k" else "uncached"})
    L.append({"type": "rdtsc", "reps": 9, "cycles_med": 11})
    if error:
        L.append({"type": "error", "what": "a required allocation failed"})
    want = {"base_16k": base, "plain_64k": base + 0.01, "alias_64k": base + 0.01, "plain_1m": plain, "alias_1m": alias}
    for n in RINGS:
        for ti, temp in enumerate(TEMPS):
            for pv in (PFWS if pfw else ("none",)):
                cpb = want[n] + (0.1 if temp == "cold" and n != "base_16k" else 0) + (0.2 if temp == "polluted" else 0)
                if pv != "none" and n.endswith("1m"):
                    cpb -= 0.05
                L.append({"type": "write", "ring": n, "temp": temp, "pfw": pv, "cpb_med": round(cpb, 4),
                          "ms_med": cpb * 699924 / hz * 1e3, "reps": 9})
    for d in ("cached_16k", "uncached_64k"):
        for insn in ("mov", "movq"):
            for sl in (64, 896, 4096):
                mb = copy_mbps * (1.5 if insn == "movq" else 1.0) / (1 if d == "cached_16k" else 20)
                L.append({"type": "copy", "dst": d, "insn": insn, "mmx_end": "femms" if insn == "movq" else "none",
                          "slice": sl, "cpb_med": hz / (mb * 1e6), "mbps_med": mb, "cycles_per_slice_med": sl * hz / (mb * 1e6)})
    L.append({"type": "skipped", "what": "copy to wc_64k", "why": "VirtualAlloc with protect 0x404 failed, error 87"})
    L.append({"type": "site", "checks": 2000, "reps": 9, "cycles_med_per_check": site, "note": "stand-in"})
    for x in extra or ():
        L.append(x)
    if end:
        L.append({"type": "end", "ok": True, "lines": len(L) + 1, "elapsed_ms": 15000})
    text = "".join(json.dumps(x) + "\n" for x in L)
    if torn:
        text = text[:-7]
    return text.encode()


def selftest():
    fails = []

    def expect(what, got, want):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {what}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            fails.append(what)

    def run(coro):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = asyncio.run(coro)
        return rc, buf.getvalue()

    async def nosleep(_):
        return None

    exe = b"MZ" + bytes(range(256)) * 40
    exe_name, out_name = box_names(exe)
    good = synth_jsonl()
    hz = 2004.55e6
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # ---- read ----
        r = read_jsonl(good, "AuthenticAMD:6:8")
        expect("read: a whole run is accepted on .124's CPU", (len(r["writes"]), len(r["copies"])), (5 * 3 * 3, 12))
        for what, data, frag in (
                ("a torn last line", synth_jsonl(torn=True), "torn"),
                ("no end line", synth_jsonl(end=False), "no end"),
                ("an error line", synth_jsonl(error=True), "error"),
                ("a second header", synth_jsonl(extra=[{"type": "header", "tool": "ringcost", "version": "1"}]), "second header"),
                ("an unknown line type", synth_jsonl(extra=[{"type": "mystery"}]), "unknown type"),
                ("an empty file", b"", "empty"),
                ("another tool's file", b'{"type": "header", "tool": "glidelab", "version": "1"}\n', "header"),
                ("another version", good.replace(b'"version": "1"', b'"version": "2"', 1), "version")):
            try:
                read_jsonl(data)
                expect(f"read: {what} is refused", "accepted", "refused")
            except Refused as e:
                expect(f"read: {what} is refused", frag in str(e), True)
        bad_end = good.replace(b'"lines": ', b'"lines": 1', 1)
        try:
            read_jsonl(bad_end)
            expect("read: an end line with the wrong count is refused", "accepted", "refused")
        except Refused:
            expect("read: an end line with the wrong count is refused", True, True)
        try:
            read_jsonl(synth_jsonl(cpu=("GenuineIntel", 6, 198)), "AuthenticAMD:6:8")
            expect("read: another CPU is refused under --expect-cpu", "accepted", "refused")
        except Refused as e:
            expect("read: another CPU is refused under --expect-cpu", "not that machine" in str(e), True)
        expect("read: another CPU is read without --expect-cpu",
               read_jsonl(synth_jsonl(cpu=("GenuineIntel", 6, 198)))["header"]["cpu"]["vendor"], "GenuineIntel")
        txt = summary_text(r)
        expect("read: the table states sec. 3.5's rule on the plain mirror",
               "OVER 0.3 ms: the aliased mirror moves into P1" in txt, True)
        # ---- costs ----
        c = make_costs(r, expect_cpu="AuthenticAMD:6:8")
        expect("costs: plain = plain_1m - base_16k, warm, no prefetch", c["miss_cpb"]["plain"], round(1.50 - 0.30, 6))
        expect("costs: aliased = alias_1m - base_16k", c["miss_cpb"]["aliased"], round(0.33 - 0.30, 6))
        expect("costs: copy = the cached destination's mov rate at slice 896", c["copy_mbps"], 6000.0)
        expect("costs: the site stand-in", c["site_cycles"], 41.0)
        expect("costs: measured (the CPU checked)", c["measured"], True)
        cu = make_costs(r)
        expect("costs: NOT measured without --expect-cpu, and says why",
               (cu["measured"], "--expect-cpu" in cu.get("unmeasured_reason", "")), (False, True))
        try:
            make_costs(read_jsonl(synth_jsonl(cpu=("GenuineIntel", 6, 198))), expect_cpu="AuthenticAMD:6:8")
            expect("costs: another CPU is refused under --expect-cpu", "made", "refused")
        except Refused as e:
            expect("costs: another CPU is refused under --expect-cpu", "not that machine" in str(e), True)
        expect("costs: sec. 3.5's rule from the plain miss",
               (c["rule_3_5"]["aliased_into_p1"], round(c["rule_3_5"]["plain_ms_per_700kb"], 4)),
               (True, round(1.2 * REF_BYTES / hz * 1e3, 4)))
        c2 = make_costs(r, temp="cold", pfw="hook", insn="movq")
        expect("costs: cold, PREFETCHW hook, movq",
               (c2["miss_cpb"]["plain"], c2["copy_mbps"]), (round(1.50 + 0.1 - 0.05 - 0.30, 6), 9000.0))
        c3 = make_costs(r, temp="polluted")
        expect("costs: polluted subtracts the polluted base", c3["miss_cpb"]["plain"], round(1.50 - 0.30, 6))
        neg = read_jsonl(synth_jsonl(alias=0.25))
        c4 = make_costs(neg)
        expect("costs: a ring under the base is 0, with a note",
               (c4["miss_cpb"]["aliased"], any("set to 0" in n for n in c4["notes"])), (0.0, True))
        try:
            make_costs(read_jsonl(synth_jsonl(pfw=False)), pfw="hook")
            expect("costs: a PREFETCHW variant on a CPU without it is refused", "made", "refused")
        except Refused:
            expect("costs: a PREFETCHW variant on a CPU without it is refused", True, True)
        small = read_jsonl(synth_jsonl(plain=0.40))
        expect("costs: a cheap plain mirror keeps the aliased one a P4 knob",
               (make_costs(small)["rule_3_5"]["aliased_into_p1"], "not over 0.3 ms" in summary_text(small)), (False, True))
        # shadowsim takes the costs file as it is
        sys.path.insert(0, str(HERE.parent / "shadowsim"))
        try:
            import shadowsim
            p = td / "costs.json"
            p.write_text(json.dumps(c))
            lc = shadowsim.load_costs(str(p))
            expect("costs: shadowsim.load_costs takes the file", (lc["miss_cpb"], lc["copy_mbps"]),
                   (c["miss_cpb"], c["copy_mbps"]))
        except ImportError:
            expect("costs: shadowsim.py is beside this step", "missing", "present")

        # ---- clear ----
        jl = rf"{CR}\{out_name}"
        b = FakeBox(files=[(rf"{CR}\{exe_name}", exe), (jl, good), (rf"{CR}\fifostat_rt_fs.bin", b"x"),
                           (rf"{CR}\RINGCOST.TXT", b"y")])
        rc, out = run(do_clear(b, td / "save", sleep=nosleep))
        expect("clear: both of this step's files deleted and listed gone",
               (rc, b.has(rf"{CR}\{exe_name}"), b.has(jl)), (0, False, False))
        expect("clear: another step's trace and a name outside the pattern are left",
               (b.has(rf"{CR}\fifostat_rt_fs.bin"), b.has(rf"{CR}\RINGCOST.TXT")), (True, True))
        expect("clear: the .jsonl is saved before it is deleted", (td / "save" / out_name).read_bytes(), good)
        b = FakeBox(files=[(jl, good)], sticky=[jl])
        expect("clear: a file DELETE cannot remove fails", run(do_clear(b, None, sleep=nosleep))[0], 1)
        b = FakeBox(files=[(jl, good)], liar=[jl])
        rc, out = run(do_clear(b, None, sleep=nosleep))
        expect("clear: a DELETE that answers OK and leaves the file fails", (rc, "STILL THERE" in out), (1, True))
        b = FakeBox(files=[(jl, good)], short=[jl])
        rc, out = run(do_clear(b, td / "s2", sleep=nosleep))
        expect("clear: a .jsonl that does not come back whole is LEFT", (rc, b.has(jl), "LEFT" in out), (1, True, True))
        b = FakeBox(files=[(jl, good)], unlistable=[CR])
        expect("clear: an unlistable folder fails", run(do_clear(b, None, sleep=nosleep))[0], 1)
        b = FakeBox(files=[(rf"{CR}\{exe_name}", exe)], procs=[exe_name, "retro_agent.exe"], exit_after=2)
        rc, out = run(do_clear(b, None, sleep=nosleep))
        expect("clear: a running ringcost that ends by itself is waited for, never killed",
               (rc, any("taskkill" in x for x in b.log), b.has(rf"{CR}\{exe_name}")), (0, False, False))
        b = FakeBox(files=[(rf"{CR}\{exe_name}", exe)], procs=[exe_name, "retro_agent.exe"])
        rc, out = run(do_clear(b, None, proc_wait=30, sleep=nosleep))
        killed = [x for x in b.log if "taskkill" in x]
        expect("clear: a ringcost still running after the wait is ended with taskkill /f, by its own name only",
               (rc, killed, b.procs), (0, [f'EXEC cmd /c taskkill /f /im "{exe_name}"'], ["retro_agent.exe"]))
        b = FakeBox(files=[(rf"{CR}\{exe_name}", exe)], procs=[exe_name], unkillable=True)
        rc, out = run(do_clear(b, None, proc_wait=20, sleep=nosleep))
        expect("clear: a ringcost that survives taskkill fails", (rc, "STILL running" in out), (1, True))
        b = FakeBox(files=[(jl, good)], proclist_fails=True)
        expect("clear: an unreadable PROCLIST fails", run(do_clear(b, None, sleep=nosleep))[0], 1)
        b = FakeBox(files=[(jl, good)], down=3)
        rc, out = run(do_clear(b, None, wait_secs=300, sleep=nosleep))
        expect("clear: an agent back after a reboot is waited for", (rc, b.has(jl)), (0, False))
        b = FakeBox(files=[(jl, good)], down=1000)
        rc, out = run(do_clear(b, None, wait_secs=60, sleep=nosleep))
        expect("clear: an agent that never answers fails, nothing deleted", (rc, b.has(jl)), (1, True))
        # ---- stage ----
        b = FakeBox(files=[(rf"{CR}\x.txt", b"")])
        rc, out = run(do_stage(b, exe))
        expect("stage: uploaded and read back", (rc, b.has(rf"{CR}\{exe_name}")), (0, True))
        b = FakeBox(files=[(rf"{CR}\x.txt", b"")], corrupt_upload=True)
        expect("stage: a copy that does not read back fails", run(do_stage(b, exe))[0], 1)
        b = FakeBox(files=[(rf"{CR}\x.txt", b"")], unlistable=[CR])
        expect("stage: no folder, not staged", (run(do_stage(b, exe))[0], b.has(rf"{CR}\{exe_name}")), (1, False))
        # ---- run ----
        import v56k_bench
        b = FakeBox(files=[(rf"{CR}\{exe_name}", exe)], execw=("ok", good))
        rc, out = run(do_run(b, exe, td / "r1", expect_cpu="AuthenticAMD:6:8", quiesce=v56k_bench.quiesce))
        expect("run: quiesced with the lane's list, ran, fetched, read",
               (rc, (td / "r1" / "ringcost.jsonl").read_bytes() == good, "AI_DISABLE" in b.log,
                any("wmiprvse.exe" in x for x in b.log)), (0, True, True, True))
        ex = [x for x in b.log if x.startswith("EXECW")]
        expect("run: one EXECW of the staged exe writing to this step's own name",
               ex, [rf"EXECW 600 {CR}\{exe_name} --out {CR}\{out_name}"])
        b = FakeBox(files=[(rf"{CR}\{exe_name}", exe)], execw=("timeout", good[:300]))
        rc, out = run(do_run(b, exe, td / "r2", quiesce=v56k_bench.quiesce))
        expect("run: an EXECW timeout fails, the partial file kept aside",
               (rc, (td / "r2" / "ringcost_partial.jsonl").exists(), (td / "r2" / "ringcost.jsonl").exists()),
               (1, True, False))
        b = FakeBox(files=[(rf"{CR}\{exe_name}", exe)], execw=("ok", synth_jsonl(end=False)))
        expect("run: a file with no end line fails", run(do_run(b, exe, td / "r3", quiesce=v56k_bench.quiesce))[0], 1)
        b = FakeBox(files=[(rf"{CR}\{exe_name}", exe)], execw=("ok", good), short=[jl])
        expect("run: a file that does not come back whole fails",
               run(do_run(b, exe, td / "r4", quiesce=v56k_bench.quiesce))[0], 1)
        b = FakeBox(files=[(rf"{CR}\{exe_name}", exe)], execw=("ok", synth_jsonl(cpu=("GenuineIntel", 6, 198))))
        rc, out = run(do_run(b, exe, td / "r5", expect_cpu="AuthenticAMD:6:8", quiesce=v56k_bench.quiesce))
        expect("run: another CPU's numbers are refused", (rc, "not that machine" in out), (1, True))
        b = FakeBox(files=[(rf"{CR}\x.txt", b"")], execw=("ok", good))
        expect("run: an exe that is not staged fails", run(do_run(b, exe, td / "r6", quiesce=v56k_bench.quiesce))[0], 1)
    print(f"SELFTEST: {'all ok' if not fails else str(len(fails)) + ' FAILED'}")
    return 1 if fails else 0


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("clear")
    p.add_argument("--save")
    p.add_argument("--wait-agent", type=int, default=300)
    p.add_argument("--proc-wait", type=int, default=120)
    p = sub.add_parser("stage")
    p.add_argument("exe")
    p = sub.add_parser("run")
    p.add_argument("exe")
    p.add_argument("--out", required=True)
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--expect-cpu")
    p.add_argument("args", nargs="*")
    p = sub.add_parser("read")
    p.add_argument("file")
    p.add_argument("--expect-cpu")
    p.add_argument("--json")
    p = sub.add_parser("costs")
    p.add_argument("file")
    p.add_argument("--out", required=True)
    p.add_argument("--temp", default="warm", choices=TEMPS)
    p.add_argument("--pfw", default="none", choices=PFWS)
    p.add_argument("--insn", default="mov", choices=("mov", "movq"))
    p.add_argument("--slice", type=int, default=896)
    p.add_argument("--expect-cpu")
    sub.add_parser("selftest")
    a = ap.parse_args(argv)
    if a.cmd == "selftest":
        return selftest()
    if a.cmd in ("read", "costs"):
        data = Path(a.file).read_bytes()
        try:
            run = read_jsonl(data, a.expect_cpu)
            if a.cmd == "read":
                print(summary_text(run), end="")
                if a.json:
                    Path(a.json).write_text(json.dumps(run, indent=1))
                return 0
            c = make_costs(run, a.temp, a.pfw, a.insn, a.slice, Path(a.file).name, md5_of(data), a.expect_cpu)
        except Refused as e:
            print(f"!!! {a.file}: REFUSED - {e}")
            return 1
        Path(a.out).write_text(json.dumps(c, indent=1) + "\n")
        print(("MEASURED " if c["measured"] else f"NOT MEASURED ({c['unmeasured_reason']}) ") +
              f"costs ({c['source']}): miss_cpb plain {c['miss_cpb']['plain']}, aliased {c['miss_cpb']['aliased']}; "
              f"copy {c['copy_mbps']} MB/s; site {c.get('site_cycles')}; plain mirror "
              f"{c['rule_3_5']['plain_ms_per_700kb']} ms per 700 KB -> "
              f"{'aliased mirror INTO P1' if c['rule_3_5']['aliased_into_p1'] else 'aliased mirror stays a P4 knob'}"
              + (f"; notes: {'; '.join(c['notes'])}" if c["notes"] else "") + f" -> {a.out}")
        return 0
    b = real_box()
    if a.cmd == "clear":
        return asyncio.run(do_clear(b, a.save, a.wait_agent, a.proc_wait))
    exe = Path(a.exe).read_bytes()
    if a.cmd == "stage":
        return asyncio.run(do_stage(b, exe))
    if a.cmd == "run":
        return asyncio.run(do_run(b, exe, a.out, a.timeout, a.expect_cpu, a.args))
    return 2


if __name__ == "__main__":
    sys.exit(main())
