#!/usr/bin/env python3
r"""cswbox.py - every read and every change the cswarm step makes on .124 itself (clean-room lane,
2026-12-23). Grown from a COPY of ../icd0106/pagereads.py (its rules kept: one connection per
command through v56k_bench.Box, closed gracefully; a read that fails writes its row with a note and
never stops the step). REPORTED ONLY: nothing here decides anything.

The step (run_cswarm.sh) calls it around every cell and at four other points:

  around --step S --when before|after   one READ SET, the same order before and after a cell (each
      read on its own): SYSINFO, cpu, mem, procs, files, mem2, ctr. The CPU loop runs right after
      SYSINFO, before this set's own wmic reads start the WMI provider (the bench's quiesce kills
      wmiprvse.exe before every cell, so an AFTER set finds none running); its counter read at=start is
      therefore the first number after the cell that no WMI start has touched. ctr ends the set.
    SYSINFO  the agent's GlobalMemoryStatus (avail_mb, load) and uptime_seconds - agent-internal
    cpu      EXEC of the staged cpuloop.exe (cpuloop.c, v2): the loop line (cpu.csv) and the system
             counters read just before and just after the loop (ctr.csv, read cpu0 / cpu1)
    mem/mem2 ONE EXEC of `wmic path Win32_PerfRawData_PerfOS_Memory get <MEM_COUNTERS> /value`:
             the brief's eleven raw counters (AvailableBytes, CacheBytes, CacheBytesPeak,
             PoolNonpagedBytes, PoolPagedBytes, CommittedBytes, PageReadsPersec, PagesInputPersec,
             PageWritesPersec, PagesOutputPersec, PageFaultsPersec) and five more from the same object
             at no extra cost (SystemCacheResidentBytes: the file cache inside CacheBytes;
             PoolNonpagedAllocs and PoolPagedAllocs: allocation counts, the leak signal;
             TransitionFaultsPersec and CacheFaultsPersec: soft faults from standby and cache faults,
             against PageReadsPersec's hard ones). If the answer has no AvailableBytes, the eleven
             alone are asked once, then PageReadsPersec alone (pagereads.py's fallback); the row says so.
    procs    ONE EXEC of `wmic process get Name,ProcessId,WorkingSetSize,PageFaults,PrivatePageCount,
             KernelModeTime,UserModeTime /value`: before AND after every cell, so the CPU time each
             process took across a cell is a difference of two reads.
    files    agent-internal, read-only: DIRLIST of the Counter-Strike root, cstrike, platform\config
             and config; DOWNLOAD (md5) of cstrike\config.cfg, voice_ban.dt, custom.hpk and
             platform\config\ServerBrowser.vdf when the listing shows them at 1 MB or less (a larger or
             unlisted one is recorded by size and not fetched; config.cfg is fetched whenever its folder
             could not be listed); in an AFTER set also every file of those folders whose size or time
             changed since the BEFORE set (up to 8, 1 MB each; the bench's own files - qconsole.log,
             V56KBENCH.BAT, the demo, listenserver.cfg - are listed, not fetched); REGREAD HKCU
             Software\Valve\Half-Life\Settings. config.cfg is kept here (reads/cfg/) each time its md5
             differs from the last kept copy. Nothing is written on the box.
    ctr      EXEC of `cswarm_cpuloop.exe ctr`: the system counters once more, no loop, no WMI (ctr.csv,
             read ctr). The cell's own interval is THIS read of the BEFORE set to the at=start read of the
             AFTER set: nothing of either set's wmic reads is inside it.
  stage --cpuloop EXE --memtrim EXE   MKDIR C:\RETRO_AGENT\cr when it is absent (stage.json says so
             BEFORE the MKDIR is sent, so a stage cut off there still lets unstage remove the folder),
             UPLOAD the two tools as cswarm_cpuloop.exe / cswarm_memtrim.exe, DOWNLOAD each back: md5 must
             match (exit 1 if not). reads/stage.json records what was there before; a cancel (SIGINT)
             writes it too, then ends the stage.
  trim       PROCLIST and WINLIST first: a game image running, owning a window or in the foreground,
             or either list unreadable -> REFUSED, nothing run (exit 3). Else a mem read, ctr (t0), EXEC of
             the staged memtrim.exe trim (memtrim.c: EmptyWorkingSet on every process but the agent,
             csrss.exe, System, Idle and itself; it refuses by itself too when a game runs), ctr (t1), a mem
             read. t0 -> t1 holds the trim and nothing of WMI.
  calib --label L   what each read costs, measured with ctr reads (which start no WMI) between them:
             k0 ctr, k1 ctr, c1 mem, k2 ctr, wmiprvse killed (v56k_bench.quiesce's own `taskkill /f /im
             "wmiprvse.exe"`, the one thing that starts every AFTER set's WMI cold), k3 ctr, c2 mem (starts
             WMI), k4 ctr, c3 mem (WMI running), k5 ctr, procs, k6 ctr, cpu, k7 ctr, files, k8 ctr.
             k1 - k0 is a ctr read's own cost; every later difference is one read plus one ctr read.
  unstage    DELETE the two tools (and cswarm_tse.gstats, the TSE cell's FX_GLIDE_STATS name, if
             anything made it - nothing in the stack reads it), DIRLIST shows them gone; C:\RETRO_AGENT\cr
             removed with a plain `rd` (never /s) only when stage made it (or sent the MKDIR into a folder
             it had listed absent) and it is empty. Exit 1 if anything is left.
  --selftest no network: every parser, every read set's order and rows, the trim refusals, stage
             (also cut off by a cancel) and unstage, the calibration order, the size bound on fetched
             files, and that every command the helper can send is on ALLOWED.

Every command goes through AgentBox, which refuses anything not on ALLOWED (exact strings, plus a
read-only DOWNLOAD of a file under the Counter-Strike folder) - so no REGWRITE, REGDELETE, PROCKILL,
REBOOT or write outside C:\RETRO_AGENT\cr can come from here at all.

Two things to keep in mind when reading the numbers:
  * The bench's quiesce kills wmiprvse.exe before every cell. So each AFTER set's first mem read starts
    WMI again, and a delta taken from wmic reads around a cell (after.mem - before.mem2) carries that
    start's page reads and faults. The ctr reads do not: cswsum.py takes the cell's deltas from them
    (before.ctr -> after.cpu0) and reports the wmic ones beside them, and every set's own cost
    (ctr - cpu1: everything after the CPU loop) shows what a cold WMI start costs, set by set.
  * The raw counters are totals since boot (PageReadsPersec / page_reads count read operations,
    PagesInputPersec / pages_in the pages they brought), or instant values (AvailableBytes, CacheBytes,
    the pools; avail_pages and the *_res and *_pages fields).

  cswbox.py around --out <dir> --step <name> --when before|after [--host 192.168.1.124]
  cswbox.py stage --out <dir> --cpuloop <exe> --memtrim <exe> [--host ...]
  cswbox.py trim|unstage --out <dir> [--host ...];  cswbox.py calib --out <dir> --label <label>
  cswbox.py --selftest
"""
import argparse
import asyncio
import csv
import hashlib
import json
import re
import sys
import time
from pathlib import Path

HOST = "192.168.1.124"
HERE = Path(__file__).resolve().parent
RA = r"C:\RETRO_AGENT"
CR = r"C:\RETRO_AGENT\cr"
TOOLS = {"cpuloop": rf"{CR}\cswarm_cpuloop.exe", "memtrim": rf"{CR}\cswarm_memtrim.exe"}
GSTATS = rf"{CR}\cswarm_tse.gstats"     # cells_tse.json's FX_GLIDE_STATS value (the bench's 60 s close)
CS = r"C:\Games\CounterStrike16"
DIRS = (CS, rf"{CS}\cstrike", rf"{CS}\platform\config", rf"{CS}\config")
FIXED_FILES = (rf"{CS}\cstrike\config.cfg", rf"{CS}\cstrike\voice_ban.dt", rf"{CS}\cstrike\custom.hpk",
               rf"{CS}\platform\config\ServerBrowser.vdf")
CONFIG = FIXED_FILES[0]
# the bench's own files (written, deleted or replayed by every cell: v56k_bench CS16): listed, never fetched
BENCH_OWN = {"qconsole.log", "v56kbench.bat", "cs16_bench.dem", "listenserver.cfg"}
DYN_MAX, DYN_BYTES = 8, 1 << 20
REG_KEY = r"Software\Valve\Half-Life\Settings"
CORE = ("AvailableBytes", "CacheBytes", "CacheBytesPeak", "PoolNonpagedBytes", "PoolPagedBytes", "CommittedBytes",
        "PageReadsPersec", "PagesInputPersec", "PageWritesPersec", "PagesOutputPersec", "PageFaultsPersec")
EXTRA = ("SystemCacheResidentBytes", "PoolNonpagedAllocs", "PoolPagedAllocs", "TransitionFaultsPersec",
         "CacheFaultsPersec")
MEM_COUNTERS = CORE + EXTRA
MEM_READ = "wmic path Win32_PerfRawData_PerfOS_Memory get " + ",".join(MEM_COUNTERS) + " /value"
MEM_READ_CORE = "wmic path Win32_PerfRawData_PerfOS_Memory get " + ",".join(CORE) + " /value"
MEM_READ_ONE = "wmic path Win32_PerfRawData_PerfOS_Memory get PageReadsPersec"   # pagereads.py's fallback
PROC_FIELDS = ("Name", "ProcessId", "WorkingSetSize", "PageFaults", "PrivatePageCount", "KernelModeTime",
               "UserModeTime")
PROC_READ = "wmic process get " + ",".join(PROC_FIELDS) + " /value"
KILL_WMI = 'cmd /c taskkill /f /im "wmiprvse.exe"'      # v56k_bench.quiesce, word for word (calib only)
CPU_RUN = TOOLS["cpuloop"]
CTR_RUN = TOOLS["cpuloop"] + " ctr"                     # one read of the system counters, no loop, no WMI
CPULOOP_VERSION = "v2"                                  # cpuloop.c's CPULOOP_VERSION
TRIM_RUN = TOOLS["memtrim"] + " trim"
RD_CR = f'cmd /c rd "{CR}"'                             # never /s: fails on a folder that is not empty
# games_gone.py's GAMES (lower case)
GAMES = ("doom3.exe", "quake3.exe", "quake2.exe", "ioquake3.x86.exe", "hl.exe", "unrealtournament.exe",
         "wolfmp.exe", "wolfsp.exe", "doom3_v5.exe", "serioussam.exe")

ALLOWED = ({"PING", "SYSINFO", "PROCLIST", "WINLIST", f"REGREAD HKCU {REG_KEY}", f"MKDIR {CR}",
            f"DIRLIST {RA}", f"DIRLIST {CR}"}
           | {f"EXEC {c}" for c in (MEM_READ, MEM_READ_CORE, MEM_READ_ONE, PROC_READ, KILL_WMI, CPU_RUN,
                                    CTR_RUN, TRIM_RUN, RD_CR)}
           | {f"DIRLIST {d}" for d in DIRS}
           | {f"UPLOAD {p}" for p in TOOLS.values()}
           | {f"DOWNLOAD {p}" for p in TOOLS.values()}
           | {f"DELETE {p}" for p in (*TOOLS.values(), GSTATS)})
CS_FILE = re.compile(r"DOWNLOAD C:\\Games\\CounterStrike16\\[^\\/:*?\"<>|]+(?:\\[^\\/:*?\"<>|]+)*")


def allowed(command):
    """Is this exact command one the step may send? Exact strings, plus a read-only DOWNLOAD of a
    file under the Counter-Strike folder (no '..', no wildcards)."""
    if command in ALLOWED:
        return True
    return bool(CS_FILE.fullmatch(command)) and ".." not in command


def utc():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def squash(s, n=120):
    return " ".join((s or "").replace("\x00", "").split())[:n]


# ---------------------------------------------------------------- parsers (pure)
def parse_values(out):
    """{Name: 'value'} from a wmic /value answer of ONE instance (NULs removed)."""
    text = (out or "").replace("\x00", "")
    vals = {}
    for m in re.finditer(r"(?m)^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*?)\s*$", text):
        vals.setdefault(m.group(1), m.group(2))
    return vals


def parse_mem(out, names=MEM_COUNTERS):
    """{counter: int or None} for `names`, or None when the answer has no usable AvailableBytes
    (an error, an empty answer). The single-counter table answer (`get PageReadsPersec`) is read too,
    as pagereads.py did: then only PageReadsPersec is set."""
    if not out:
        return None
    raw = parse_values(out)
    vals = {}
    for n in names:
        v = raw.get(n)
        vals[n] = int(v) if v is not None and re.fullmatch(r"\d+", v) else None
    if vals.get("AvailableBytes") is not None:
        return vals
    m = re.search(r"PageReadsPersec\s*[\r\n]+\s*(\d+)\s*(?:[\r\n]|$)", out.replace("\x00", ""))
    if m and "=" not in out.replace("\x00", ""):
        return {n: (int(m.group(1)) if n == "PageReadsPersec" else None) for n in names}
    return None


def parse_procs(out):
    """[{field: value}] from `wmic process get ... /value`: a new record starts where a name repeats.
    Numbers become int, blanks None; records with no Name are dropped."""
    text = (out or "").replace("\x00", "")
    recs, cur = [], {}
    for m in re.finditer(r"(?m)^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*?)\s*$", text):
        k, v = m.group(1), m.group(2)
        if k not in PROC_FIELDS:
            continue
        if k in cur:
            recs.append(cur)
            cur = {}
        cur[k] = v
    if cur:
        recs.append(cur)
    out_ = []
    for r in recs:
        if not r.get("Name"):
            continue
        d = {}
        for k in PROC_FIELDS:
            v = r.get(k)
            if k == "Name":
                d[k] = v
            else:
                d[k] = int(v) if v is not None and re.fullmatch(r"\d+", v) else None
        out_.append(d)
    return out_


def parse_cpu(out):
    """{key: value} from cpuloop.exe's loop line ("cpuloop v2 k=v ..."), or None."""
    for line in (out or "").replace("\x00", "").splitlines():
        line = line.strip()
        if line.startswith("cpuloop v"):
            d = {"version": line.split()[1]}
            for tok in line.split()[2:]:
                k, sep, v = tok.partition("=")
                if sep:
                    d[k] = v
            return d if "n_wall_us" in d and "c_wall_us" in d else None
    return None


def parse_ctr(out):
    """{at: {key: value}} from cpuloop.exe's counter lines ("ctr v2 at=start|end|only k=v ...")."""
    got = {}
    for line in (out or "").replace("\x00", "").splitlines():
        line = line.strip()
        if line.startswith("ctr v"):
            d = {"version": line.split()[1]}
            for tok in line.split()[2:]:
                k, sep, v = tok.partition("=")
                if sep:
                    d[k] = v
            if d.get("at") and "qpc" in d:
                got[d["at"]] = d
    return got


def parse_trim(out):
    """(summary dict from the last 'memtrim v1 ...' line or None, per-process lines)."""
    summ, lines = None, []
    for line in (out or "").replace("\x00", "").splitlines():
        s = line.strip()
        if s.startswith("memtrim v"):
            summ = {"version": s.split()[1]}
            for tok in s.split()[2:]:
                k, sep, v = tok.partition("=")
                if sep:
                    summ[k] = v
        elif s.startswith("pid="):
            lines.append(s)
    return summ, lines


def parse_dirlist(text):
    """{lower name: (name, is_dir, size, modified)} from DIRLIST's JSON array."""
    data = json.loads(text)
    if isinstance(data, dict):
        data = data.get("entries", data.get("files", []))
    return {(e.get("name") or "").lower(): (e.get("name") or "", bool(e.get("is_dir")), int(e.get("size") or 0),
                                             e.get("modified") or "")
            for e in data if e.get("name") not in (None, ".", "..")}


# A registry value whose NAME says it holds a secret is never recorded. Half-Life's Settings key holds the
# game's CD key as `Key`; the 2026-12-23 run wrote it into every read set (and into reg_md5, which with the
# other values known is brute-forceable for a 13-digit key) before this filter existed. The value is replaced
# BEFORE anything is hashed or written, so neither the JSON, files.csv nor reg_md5 can carry it.
SECRET_REG_VALUE = re.compile(r"(?i)^(?:cd[ _-]?key|valve[ _-]?key|key|serial|password)$|token")
REDACTED = "REDACTED"


def redact_reg(values):
    """The same dict with every secret-named value (SECRET_REG_VALUE) replaced; empty values stay empty."""
    return {k: (REDACTED if v not in ("", "None") and SECRET_REG_VALUE.search(k or "") else v)
            for k, v in values.items()}


def parse_reg(text):
    """{name: str(data)} from REGREAD's JSON for a key, secret-named values redacted (redact_reg)."""
    data = json.loads(text)
    return redact_reg({v.get("name"): str(v.get("data")) for v in data.get("values", [])})


def proclist_names(text):
    data = json.loads(text)
    data = data.get("processes", data) if isinstance(data, dict) else data
    return {int(p.get("pid", -1)): (p.get("name") or "") for p in data}


def trim_refusal(proclist_text, winlist_text):
    """Why the trim must not run, or None. Unreadable lists refuse too: no proof that no game runs."""
    try:
        names = proclist_names(proclist_text)
    except Exception as e:                              # noqa: BLE001
        return f"PROCLIST unreadable ({type(e).__name__}) - no proof that no game runs"
    try:
        wl = json.loads(winlist_text)
    except Exception as e:                              # noqa: BLE001
        return f"WINLIST unreadable ({type(e).__name__}) - no proof that no game owns a window"
    if not names:
        return "PROCLIST listed no process - no proof that no game runs"
    games = sorted({n for n in names.values() if n.lower() in GAMES})
    if games:
        return "a game runs: " + ", ".join(games)
    for w in wl.get("windows", []):
        n = names.get(int(w.get("pid", -1)), "")
        if n.lower() in GAMES:
            return f"a game owns a window: {n} ({w.get('title', '')[:40]})"
    fg = wl.get("foreground") or {}
    n = names.get(int(fg.get("pid", -1) or -1), "")
    if n.lower() in GAMES:
        return f"a game has the foreground: {n}"
    return None


# ---------------------------------------------------------------- rows
MEM_FIELDS = ("utc", "step", "when", "read", "host_s") + MEM_COUNTERS + ("query", "note")
SYS_FIELDS = ("utc", "step", "when", "host_s", "avail_mb", "load_pct", "uptime_s", "note")
PROC_COLS = ("utc", "step", "when", "pid", "name", "ws", "pf", "private", "kernel_100ns", "user_100ns", "note")
CPU_KEYS = ("iters", "qpf", "gst", "sppi", "crit", "pclass_was",
            "n_wall_us", "n_tsc", "n_cpu_us", "n_idle_us", "n_kern_us", "n_user_us", "n_dpc_us", "n_intr_us", "n_intr_n",
            "n_mhz", "c_wall_us", "c_tsc", "c_cpu_us", "c_idle_us", "c_kern_us", "c_user_us", "c_dpc_us", "c_intr_us",
            "c_intr_n", "c_mhz", "chk", "same")
CPU_FIELDS = ("utc", "step", "when", "host_s") + CPU_KEYS + ("note",)
# cpuloop.c's counter line, in its order (cpuloop.c MODE 2)
CTR_KEYS = ("qpf", "qpc", "tick_ms", "sppi", "ncpu", "cpu_idle", "cpu_kern", "cpu_user", "cpu_dpc", "cpu_intr",
            "intr_count", "gst_idle", "gst_kern", "gst_user", "spi", "spi_len", "spi_status", "avail_pages",
            "commit_pages", "commit_limit", "faults", "cow_faults", "trans_faults", "cache_trans", "dz_faults",
            "pages_in", "page_reads", "cache_reads", "cache_ios", "dirty_pages_out", "dirty_writes", "mapped_pages_out",
            "mapped_writes", "ppool_pages", "nppool_pages", "ppool_allocs", "ppool_frees", "nppool_allocs",
            "nppool_frees", "free_ptes", "syscache_res", "ppool_res", "drv_res", "code_res", "cc_copy_wait",
            "cc_copy_wait_miss", "cc_readahead_ios", "cc_lazy_ios", "cc_lazy_pages", "io_rd_ops", "io_wr_ops",
            "io_rd_kb", "io_wr_kb", "ctx_switches", "syscalls", "gms_avail_kb", "gms_load")
CTR_FIELDS = ("utc", "step", "when", "read", "at", "host_s") + CTR_KEYS + ("note",)
FILE_FIELDS = ("utc", "step", "when", "host_s", "config_md5", "config_size", "fixed", "fixed_size", "changed",
               "reg_md5", "reg", "note")
TRIM_FIELDS = ("utc", "step", "host_s", "refused", "why", "how", "debugpriv", "procs", "trimmed", "failed",
               "unopened", "skipped", "ws_before_kb", "ws_after_kb", "note")


def write_row(path, fields, row):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in fields})


class AgentBox:
    """The box through v56k_bench.Box (as pagereads.py and games_gone.py): one short connection per
    command, closed gracefully - and nothing that is not on ALLOWED."""

    def __init__(self, host):
        sys.path.insert(0, str(HERE.parents[4] / "scripts" / "benchmarks"))
        from v56k_bench import Box
        self.b = Box(host)
        self.sent = []

    def _ok(self, command):
        if not allowed(command):
            raise PermissionError(f"not on cswbox.py's ALLOWED list: {command[:90]}")
        self.sent.append(command)

    async def text(self, command, timeout=60.0):
        self._ok(command)
        return await self.b.text(command, timeout)

    async def exec_(self, cmdline, timeout=90.0):
        self._ok("EXEC " + cmdline)
        return await self.b.exec_(cmdline, timeout)

    async def upload(self, remote, data):
        self._ok("UPLOAD " + remote)
        return await self.b.upload(remote, data)

    async def download(self, remote):
        self._ok("DOWNLOAD " + remote)
        return await self.b.download(remote)


def timed():
    t0 = time.monotonic()
    return lambda: round(time.monotonic() - t0, 2)


# ---------------------------------------------------------------- reads (never raise)
async def read_sys(box, out, step, when, say):
    el = timed()
    row = {"utc": utc(), "step": step, "when": when}
    try:
        j = json.loads(await box.text("SYSINFO", timeout=30))
        m = j.get("memory") or {}
        row.update(avail_mb=m.get("avail_mb"), load_pct=m.get("load_percent"), uptime_s=j.get("uptime_seconds"))
    except Exception as e:                              # noqa: BLE001
        row["note"] = f"no answer: {type(e).__name__}: {squash(str(e), 90)}"
    row["host_s"] = el()
    write_row(Path(out) / "sys.csv", SYS_FIELDS, row)
    say(f"  sys   {step} {when}: avail {row.get('avail_mb')} MB, up {row.get('uptime_s')} s"
        + (f" ({row['note']})" if row.get("note") else ""))
    return row


async def read_mem(box, out, step, when, read, say):
    el = timed()
    row = {"utc": utc(), "step": step, "when": when, "read": read}
    note, v, query = "", None, "full"
    try:
        ans = await box.exec_(MEM_READ, timeout=90)
        v = parse_mem(ans)
        if v is None:
            note = "fallback 1 (the full read gave: " + squash(ans, 60) + "); "
            query = "core"
            ans = await box.exec_(MEM_READ_CORE, timeout=90)
            v = parse_mem(ans)
        if v is None:
            note += "fallback 2 (the core read gave: " + squash(ans, 60) + "); "
            query = "one"
            ans = await box.exec_(MEM_READ_ONE, timeout=90)
            v = parse_mem(ans)
        if v is None:
            note += "no number in: " + squash(ans)
    except Exception as e:                              # noqa: BLE001 - reported, never fatal
        note += f"no answer: {type(e).__name__}: {squash(str(e), 90)}"
    row.update(v or {})
    row.update(host_s=el(), query=query if v else "", note=note[:240])
    write_row(Path(out) / "mem.csv", MEM_FIELDS, row)
    if v:
        mb = lambda k: "-" if v.get(k) is None else f"{v[k] / 1048576:.1f}"   # noqa: E731
        say(f"  {read:<5} {step} {when}: avail {mb('AvailableBytes')} MB, cache {mb('CacheBytes')} MB, "
            f"pool np {mb('PoolNonpagedBytes')} p {mb('PoolPagedBytes')} MB, page reads {v.get('PageReadsPersec')}"
            f" ({row['host_s']} s{', ' + query if query != 'full' else ''})")
    else:
        say(f"  {read:<5} {step} {when}: NO NUMBER ({note[:100]})")
    return v


async def read_procs(box, out, step, when, say):
    el = timed()
    try:
        ans = await box.exec_(PROC_READ, timeout=90)
        recs = parse_procs(ans)
        note = "" if recs else "no process in: " + squash(ans)
    except Exception as e:                              # noqa: BLE001
        recs, note = [], f"no answer: {type(e).__name__}: {squash(str(e), 90)}"
    host_s = el()
    stamp = utc()
    p = Path(out) / "procs.csv"
    if not recs:
        write_row(p, PROC_COLS, {"utc": stamp, "step": step, "when": when, "note": f"{note[:200]} ({host_s} s)"})
    for r in recs:
        write_row(p, PROC_COLS, {"utc": stamp, "step": step, "when": when, "pid": r.get("ProcessId"),
                                 "name": r.get("Name"), "ws": r.get("WorkingSetSize"), "pf": r.get("PageFaults"),
                                 "private": r.get("PrivatePageCount"), "kernel_100ns": r.get("KernelModeTime"),
                                 "user_100ns": r.get("UserModeTime"), "note": f"{host_s} s"})
    top = sorted((r for r in recs if r.get("WorkingSetSize") is not None), key=lambda r: -r["WorkingSetSize"])[:3]
    say(f"  procs {step} {when}: {len(recs)} processes; largest "
        + (", ".join(f"{r['Name']} {r['WorkingSetSize'] / 1048576:.1f} MB" for r in top) or "-")
        + (f" ({note[:80]})" if note else f" ({host_s} s)"))
    return recs


def write_ctr(out, step, when, read, d, host_s, note=""):
    """One ctr.csv row from a parsed counter line (or a row with only a note)."""
    row = {"utc": utc(), "step": step, "when": when, "read": read, "host_s": host_s, "note": note}
    if d:
        row.update({k: d.get(k) for k in CTR_KEYS})
        row["at"] = d.get("at")
        if d.get("version") != CPULOOP_VERSION:
            row["note"] = (note + "; " if note else "") + f"counter line {d.get('version')}, not {CPULOOP_VERSION}"
    write_row(Path(out) / "ctr.csv", CTR_FIELDS, row)
    return row


async def read_cpu(box, out, step, when, say):
    """The CPU loop: its line (cpu.csv) and the counters it read before and after the loop (ctr.csv, cpu0/cpu1)."""
    el = timed()
    row = {"utc": utc(), "step": step, "when": when}
    ctrs = {}
    try:
        ans = await box.exec_(CPU_RUN, timeout=90)
        d = parse_cpu(ans)
        ctrs = parse_ctr(ans)
        if d is None:
            row["note"] = "no cpuloop line in: " + squash(ans)
        else:
            row.update({k: d.get(k) for k in CPU_KEYS})
            if d.get("version") != CPULOOP_VERSION:
                row["note"] = f"cpuloop {d.get('version')}, not {CPULOOP_VERSION}"
            if d.get("same") != "1":
                row["note"] = (row.get("note", "") + "; " if row.get("note") else "") + \
                    "the two runs did not compute the same result"
    except Exception as e:                              # noqa: BLE001
        row["note"] = f"no answer: {type(e).__name__}: {squash(str(e), 90)}"
    row["host_s"] = el()
    write_row(Path(out) / "cpu.csv", CPU_FIELDS, row)
    for at, read in (("start", "cpu0"), ("end", "cpu1")):
        write_ctr(out, step, when, read, ctrs.get(at), row["host_s"],
                  "" if ctrs.get(at) else "no counter line" + (f" ({row['note'][:80]})" if row.get("note") else ""))
    if row.get("n_wall_us"):
        say(f"  cpu   {step} {when}: normal {float(row['n_wall_us']) / 1000:.1f} ms (own {float(row['n_cpu_us']) / 1000:.0f} ms,"
            f" dpc+intr {row.get('n_dpc_us')}+{row.get('n_intr_us')} us), critical {float(row['c_wall_us']) / 1000:.1f} ms,"
            f" {row.get('n_mhz')} MHz TSC, qpf {row.get('qpf')}; counters {'read' if len(ctrs) == 2 else 'MISSING'}")
    else:
        say(f"  cpu   {step} {when}: NO LINE ({row.get('note', '')[:100]})")
    return row


async def read_ctr(box, out, step, when, read, say):
    """One counter read (cpuloop.exe ctr): no loop, no WMI. Never raises."""
    el = timed()
    d, note = None, ""
    try:
        ans = await box.exec_(CTR_RUN, timeout=60)
        d = parse_ctr(ans).get("only")
        if d is None:
            note = "no counter line in: " + squash(ans)
    except Exception as e:                              # noqa: BLE001
        note = f"no answer: {type(e).__name__}: {squash(str(e), 90)}"
    row = write_ctr(out, step, when, read, d, el(), note)
    if d:
        say(f"  {read:<5} {step} {when}: avail {int(d.get('avail_pages') or 0) * 4 // 1024} MB, pages in "
            f"{d.get('pages_in')}, page reads {d.get('page_reads')}, faults {d.get('faults')}, spi={d.get('spi')} "
            f"({row['host_s']} s)")
    else:
        say(f"  {read:<5} {step} {when}: NO COUNTERS ({note[:100]})")
    return d


def _fdir(out):
    return Path(out) / "files"


async def read_files(box, out, step, when, say):
    """DIRLISTs, md5s and the Valve registry key; a JSON per set, a row per set. Never writes the box."""
    el = timed()
    rec = {"utc": utc(), "step": step, "when": when, "listing": {}, "md5": {}, "size": {}, "changed": [],
           "reg": None, "notes": []}
    for d in DIRS:
        try:
            rec["listing"][d] = {k: list(v) for k, v in parse_dirlist(await box.text(f"DIRLIST {d}", timeout=60)).items()}
        except Exception as e:                          # noqa: BLE001
            rec["listing"][d] = None
            rec["notes"].append(f"DIRLIST {d}: {type(e).__name__}: {squash(str(e), 60)}")
    # the fixed files: fetched only when their folder's listing shows them at DYN_BYTES or less (a larger
    # one is recorded by size, an unlisted one as absent); with no listing of a folder, only config.cfg is
    # fetched (the one the step needs, a few KB everywhere it has been seen)
    fetch = []
    for p in FIXED_FILES:
        d, name = p.rsplit("\\", 1)
        lst = rec["listing"].get(d)
        if lst is None:
            if p == CONFIG:
                fetch.append(p)
            else:
                rec["notes"].append(f"{name}: folder not listed, not fetched")
            continue
        e = lst.get(name.lower())
        if e is None:
            rec["md5"][p] = None
            rec["size"][p] = "absent"
        elif e[2] > DYN_BYTES:
            rec["md5"][p] = None
            rec["size"][p] = e[2]
            rec["notes"].append(f"{name}: {e[2]} bytes, over {DYN_BYTES} - not fetched")
        else:
            fetch.append(p)
    nfixed = len(fetch)
    if when == "after":
        bpath = _fdir(out) / f"{step}_before.json"
        try:
            before = json.loads(bpath.read_text())["listing"]
        except Exception:                               # noqa: BLE001
            before = None
            rec["notes"].append("no BEFORE set to compare with")
        if before:
            for d in DIRS:
                a, b = rec["listing"].get(d), before.get(d)
                if a is None or b is None:
                    continue
                for k in sorted(set(a) | set(b)):
                    if a.get(k) != b.get(k):
                        name = (a.get(k) or b.get(k))[0]
                        is_dir = (a.get(k) or b.get(k))[1]
                        what = "new" if k not in b else "gone" if k not in a else "changed"
                        rec["changed"].append(f"{d}\\{name}:{what}")
                        p = f"{d}\\{name}"
                        if (what != "gone" and not is_dir and k not in BENCH_OWN
                                and p.lower() not in {x.lower() for x in (*FIXED_FILES, *fetch)}
                                and len(fetch) < nfixed + DYN_MAX and a[k][2] <= DYN_BYTES):
                            fetch.append(p)
    for p in fetch:
        try:
            data = await box.download(p)
            rec["md5"][p] = None if data is None else hashlib.md5(data).hexdigest()
            rec["size"][p] = None if data is None else len(data)
            if p == CONFIG and data is not None:
                keep_config(out, step, when, data)
        except Exception as e:                          # noqa: BLE001
            rec["md5"][p] = None
            rec["notes"].append(f"DOWNLOAD {p}: {type(e).__name__}")
    try:
        rec["reg"] = parse_reg(await box.text(f"REGREAD HKCU {REG_KEY}", timeout=30))
    except Exception as e:                              # noqa: BLE001
        rec["notes"].append(f"REGREAD: {type(e).__name__}: {squash(str(e), 60)}")
    rec["host_s"] = el()
    _fdir(out).mkdir(parents=True, exist_ok=True)
    (_fdir(out) / f"{step}_{when}.json").write_text(json.dumps(rec, sort_keys=True, separators=(",", ":")))
    regs = None if rec["reg"] is None else ";".join(f"{k}={v}" for k, v in sorted(rec["reg"].items()))
    write_row(Path(out) / "files.csv", FILE_FIELDS, {
        "utc": rec["utc"], "step": step, "when": when, "host_s": rec["host_s"],
        "config_md5": rec["md5"].get(CONFIG), "config_size": rec["size"].get(CONFIG),
        "fixed": json.dumps({Path(p.replace("\\", "/")).name: rec["md5"].get(p) for p in FIXED_FILES}, sort_keys=True),
        "fixed_size": json.dumps({Path(p.replace("\\", "/")).name: rec["size"].get(p) for p in FIXED_FILES},
                                 sort_keys=True),
        "changed": json.dumps(rec["changed"]), "reg_md5": None if regs is None else hashlib.md5(regs.encode()).hexdigest(),
        "reg": regs, "note": "; ".join(rec["notes"])[:240]})
    short = ", ".join(c.split("\\")[-1] for c in rec["changed"][:6])
    say(f"  files {step} {when}: config.cfg {str(rec['md5'].get(CONFIG))[:8]}, {len(rec['changed'])} changed"
        + (f": {short}" if short else "")
        + f", registry {'read' if rec['reg'] is not None else 'NOT READ'} ({rec['host_s']} s)"
        + (f" [{'; '.join(rec['notes'])[:100]}]" if rec["notes"] else ""))
    return rec


def keep_config(out, step, when, data):
    """reads/cfg/config_<step>_<when>_<md5>.cfg when config.cfg differs from the last copy kept."""
    d = Path(out) / "cfg"
    d.mkdir(parents=True, exist_ok=True)
    m = hashlib.md5(data).hexdigest()
    last = d / "last_md5.txt"
    if last.exists() and last.read_text().strip() == m:
        return None
    p = d / f"config_{step}_{when}_{m[:8]}.cfg"
    p.write_bytes(data)
    last.write_text(m + "\n")
    return p


async def around(box, out, step, when, say=print):
    """One read set (the order in the module docstring). Every read runs whatever the one before did."""
    await read_sys(box, out, step, when, say)
    await read_cpu(box, out, step, when, say)
    await read_mem(box, out, step, when, "mem", say)
    await read_procs(box, out, step, when, say)
    await read_files(box, out, step, when, say)
    await read_mem(box, out, step, when, "mem2", say)
    await read_ctr(box, out, step, when, "ctr", say)
    return 0


CALIB_SEQ = ("k0", "k1", "c1", "k2", "kill", "k3", "c2", "k4", "c3", "k5", "procs", "k6", "cpu", "k7", "files", "k8")


async def calib(box, out, label, say=print):
    """What each read costs (module docstring): a ctr read (k*) between every two reads."""
    step = f"calib_{label}"
    for what in CALIB_SEQ:
        if re.fullmatch(r"k\d", what):
            await read_ctr(box, out, step, "calib", what, say)
        elif re.fullmatch(r"c\d", what):
            await read_mem(box, out, step, "calib", what, say)
        elif what == "kill":
            try:
                await box.exec_(KILL_WMI, timeout=60)
            except Exception as e:                      # noqa: BLE001
                say(f"  calib {label}: the wmiprvse kill got no answer ({type(e).__name__})")
        elif what == "procs":
            await read_procs(box, out, step, "calib", say)
        elif what == "cpu":
            await read_cpu(box, out, step, "calib", say)
        else:
            await read_files(box, out, step, "calib", say)
    return 0


# ---------------------------------------------------------------- changes (stage, trim, unstage)
def dir_names(text):
    return {k: v for k, v in parse_dirlist(text).items()}


async def stage(box, out, exes, say=print):
    """MKDIR cr when absent, UPLOAD both tools, DOWNLOAD each back. 0 = both on the box, md5 equal.
    stage.json is written before every change is sent (mkdir_sent before the MKDIR, each file before its
    upload) and once more at the end - also when the stage is cut off (a cancel: written, then re-raised) -
    so unstage always knows what this step may have put there."""
    rec = {"utc": utc(), "cr_existed": None, "mkdir_sent": False, "cr_created": False, "files": {}}
    sp = Path(out) / "stage.json"
    sp.parent.mkdir(parents=True, exist_ok=True)

    def save():
        sp.write_text(json.dumps(rec, indent=1))
    try:
        ra = dir_names(await box.text(f"DIRLIST {RA}", timeout=30))
        rec["cr_existed"] = "cr" in ra and ra["cr"][1]
        if not rec["cr_existed"]:
            rec["mkdir_sent"] = True
            save()
            await box.text(f"MKDIR {CR}", timeout=30)
            ra = dir_names(await box.text(f"DIRLIST {RA}", timeout=30))
            rec["cr_created"] = "cr" in ra and ra["cr"][1]
            if not rec["cr_created"]:
                raise RuntimeError(f"{CR} is still absent after MKDIR")
        have = dir_names(await box.text(f"DIRLIST {CR}", timeout=30))
        for tool, remote in TOOLS.items():
            data = Path(exes[tool]).read_bytes()
            want = hashlib.md5(data).hexdigest()
            name = remote.split("\\")[-1].lower()
            f = rec["files"][remote] = {"local": str(exes[tool]), "md5": want, "existed_before": name in have}
            save()                                      # what may be on the box, before each upload
            await box.upload(remote, data)
            back = await box.download(remote)
            f["md5_box"] = None if back is None else hashlib.md5(back).hexdigest()
            f["ok"] = f["md5_box"] == want
            say(f"  stage {remote}: {want[:8]} -> box {str(f['md5_box'])[:8]} {'OK' if f['ok'] else 'MISMATCH'}")
    except Exception as e:                              # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {squash(str(e), 160)}"
        say(f"!!! stage: {rec['error']}")
    except BaseException as e:                          # a cancel or ^C: record it, then let it end the stage
        rec["error"] = f"cut off: {type(e).__name__}"
        save()
        raise
    save()
    ok = not rec.get("error") and len(rec["files"]) == len(TOOLS) and all(f.get("ok") for f in rec["files"].values())
    say(f"stage: {'both tools on the box, md5 read back' if ok else 'NOT STAGED'}"
        f" (C:\\RETRO_AGENT\\cr {'made by this step' if rec['cr_created'] else 'was there' if rec['cr_existed'] else '?'})")
    return 0 if ok else 1


def cr_is_ours(st):
    """May unstage remove C:\\RETRO_AGENT\\cr? Only when this step made it: stage saw it made, or sent the
    MKDIR into a folder it had listed absent (a stage cut off between the MKDIR and the next listing)."""
    return bool(st.get("cr_created") or (st.get("cr_existed") is False and st.get("mkdir_sent")))


async def unstage(box, out, say=print):
    """The tools (and the gstats name) deleted and listed gone; cr removed only when stage made it."""
    rec = {"utc": utc(), "deleted": [], "left": [], "notes": []}
    st = {}
    try:
        st = json.loads((Path(out) / "stage.json").read_text())
    except Exception:                                   # noqa: BLE001
        rec["notes"].append("no stage.json: C:\\RETRO_AGENT\\cr is treated as found (never removed)")
    names = {r.split("\\")[-1].lower(): r for r in (*TOOLS.values(), GSTATS)}
    absent = False
    try:
        have = dir_names(await box.text(f"DIRLIST {CR}", timeout=30))
    except Exception as e:                              # noqa: BLE001
        have = None
        rec["notes"].append(f"DIRLIST {CR}: {type(e).__name__}: {squash(str(e), 60)}")
        try:                                            # a stage that never made the folder left nothing
            ra = dir_names(await box.text(f"DIRLIST {RA}", timeout=30))
            absent = "cr" not in ra
            if absent:
                rec["notes"].append(f"{CR} is absent: nothing of this step is there")
        except Exception as e2:                         # noqa: BLE001
            rec["notes"].append(f"DIRLIST {RA}: {type(e2).__name__}")
    if absent:
        pass
    elif have is not None:
        for n, remote in names.items():
            if n in have:
                if remote == GSTATS:
                    rec["notes"].append("cswarm_tse.gstats EXISTED: something read FX_GLIDE_STATS after all")
                try:
                    await box.text(f"DELETE {remote}", timeout=30)
                    rec["deleted"].append(remote)
                except Exception as e:                  # noqa: BLE001
                    rec["notes"].append(f"DELETE {remote}: {type(e).__name__}")
        try:
            have = dir_names(await box.text(f"DIRLIST {CR}", timeout=30))
            rec["left"] = sorted(names[n] for n in names if n in have)
        except Exception as e:                          # noqa: BLE001
            rec["left"] = ["(could not list C:\\RETRO_AGENT\\cr again)"]
            have = None
        if have is not None and not have and cr_is_ours(st):
            try:
                await box.exec_(RD_CR, timeout=30)
                ra = dir_names(await box.text(f"DIRLIST {RA}", timeout=30))
                rec["cr_removed"] = "cr" not in ra
            except Exception as e:                      # noqa: BLE001
                rec["notes"].append(f"rd: {type(e).__name__}")
                rec["cr_removed"] = False
    else:
        rec["left"] = ["(C:\\RETRO_AGENT\\cr could not be listed)"]
    ok = not rec["left"] and (absent or not cr_is_ours(st) or rec.get("cr_removed"))
    text = (f"unstage {rec['utc']}: deleted {', '.join(rec['deleted']) or 'nothing'}; "
            f"left: {', '.join(rec['left']) or 'nothing'}"
            + (f"; C:\\RETRO_AGENT\\cr removed: {rec.get('cr_removed')}" if cr_is_ours(st) and not absent else "")
            + (f"; {'; '.join(rec['notes'])}" if rec["notes"] else "") + f" -> {'OK' if ok else 'NOT CLEAN'}")
    (Path(out) / "unstage.txt").write_text(text + "\n")
    say(text)
    return 0 if ok else 1


async def trim(box, out, say=print):
    """PROCLIST + WINLIST, then memtrim.exe trim - or a refusal (exit 3) that runs nothing."""
    el = timed()
    row = {"utc": utc(), "step": "trim"}
    try:
        pl = await box.text("PROCLIST", timeout=60)
    except Exception as e:                              # noqa: BLE001
        pl = f"<{type(e).__name__}>"
    try:
        wl = await box.text("WINLIST", timeout=60)
    except Exception as e:                              # noqa: BLE001
        wl = f"<{type(e).__name__}>"
    why = trim_refusal(pl, wl)
    text = ""
    if why:
        row.update(refused=1, why=why)
        rc = 3
    else:
        await read_mem(box, out, "trim", "before", "trim", say)
        await read_ctr(box, out, "trim", "before", "t0", say)
        try:
            text = await box.exec_(TRIM_RUN, timeout=180)
            summ, _ = parse_trim(text)
            if summ is None:
                row.update(refused="", note="no memtrim line in: " + squash(text))
                rc = 1
            else:
                row.update(refused=summ.get("refused"), why=summ.get("why"), **{k: summ.get(k) for k in TRIM_FIELDS
                                                                                 if k in summ and k not in ("refused", "why")})
                rc = 3 if summ.get("refused") == "1" else 0
        except Exception as e:                          # noqa: BLE001
            row["note"] = f"no answer: {type(e).__name__}: {squash(str(e), 90)}"
            rc = 1
        await read_ctr(box, out, "trim", "after", "t1", say)
        await read_mem(box, out, "trim", "after", "trim", say)
    row["host_s"] = el()
    write_row(Path(out) / "trim.csv", TRIM_FIELDS, row)
    (Path(out) / "trim.txt").write_text(f"trim {row['utc']}: " + (f"REFUSED - {why}" if why else "memtrim.exe trim")
                                        + "\n" + (text or "").replace("\r", "") + "\n")
    if why:
        say(f"trim: REFUSED - {why}")
    elif rc == 3:
        say(f"trim: refused by memtrim.exe itself - {row.get('why')}")
    elif rc == 0:
        say(f"trim: emptied the working sets of {row.get('trimmed')} of {row.get('procs')} processes (failed "
            f"{row.get('failed')}, unopened {row.get('unopened')}, skipped {row.get('skipped')}); working sets "
            f"{row.get('ws_before_kb')} -> {row.get('ws_after_kb')} KB")
    else:
        say(f"trim: NO RESULT - {row.get('note')}")
    return rc


# ---------------------------------------------------------------- selftest
class FakeBox:
    """Answers by exact command (or a callable); records what was sent; checks ALLOWED like AgentBox."""

    def __init__(self, answers, files=None):
        self.answers, self.sent, self.files, self.uploads = dict(answers), [], dict(files or {}), {}

    def _ok(self, command):
        if not allowed(command):
            raise PermissionError(command)
        self.sent.append(command)

    def _ans(self, command):
        a = self.answers.get(command)
        if callable(a):
            a = a()
        if isinstance(a, Exception):
            raise a
        if a is None:
            raise RuntimeError(f"no answer for {command}")
        return a

    async def text(self, command, timeout=60.0):
        self._ok(command)
        return self._ans(command)

    async def exec_(self, cmdline, timeout=90.0):
        self._ok("EXEC " + cmdline)
        return self._ans("EXEC " + cmdline)

    async def upload(self, remote, data):
        self._ok("UPLOAD " + remote)
        self.uploads[remote] = data
        self.files[remote] = data

    async def download(self, remote):
        self._ok("DOWNLOAD " + remote)
        a = self.files.get(remote)
        if isinstance(a, Exception):
            raise a
        return a


def _mem_answer(**over):
    base = {n: 1000 + i for i, n in enumerate(MEM_COUNTERS)}
    base.update(over)
    return "\r\r\n\r\r\n" + "".join(f"{k}={v}\r\r\n" for k, v in sorted(base.items())) + "\r\r\n"


def _dirlist(*entries):
    return json.dumps([{"name": n, "is_dir": d, "size": s, "modified": m, "hidden": False, "readonly": False}
                       for n, d, s, m in entries])


def selftest():
    import tempfile
    bad = []

    def check(cond, what):
        if not cond:
            bad.append(what)

    # parsers
    m = parse_mem(_mem_answer(AvailableBytes=183500800))
    check(m and m["AvailableBytes"] == 183500800 and m["CacheFaultsPersec"] is not None, f"parse_mem full: {m}")
    m = parse_mem("\x00".join("AvailableBytes=5\r\nCacheBytes=7\r\n") + "\x00")
    check(m and m["AvailableBytes"] == 5 and m["CacheBytes"] == 7 and m["PageReadsPersec"] is None, f"parse_mem NULs: {m}")
    m = parse_mem("PageReadsPersec  \r\r\n123456           \r\r\n\r\r\n")
    check(m and m["PageReadsPersec"] == 123456 and m["AvailableBytes"] is None, f"parse_mem one: {m}")
    for junk in ("ERROR:\r\nDescription = Invalid query\r\n", "", None, "AvailableBytes=\r\n", "AvailableBytes=12ab\r\n",
                 "Node - X\r\nERROR: Code = 0x80041017\r\n"):
        check(parse_mem(junk) is None, f"parse_mem({junk!r}) must be None")
    procs = parse_procs("\r\r\n\r\r\nKernelModeTime=10\r\r\nName=System Idle Process\r\r\nPageFaults=0\r\r\n"
                        "PrivatePageCount=0\r\r\nProcessId=0\r\r\nUserModeTime=0\r\r\nWorkingSetSize=16384\r\r\n\r\r\n\r\r\n"
                        "KernelModeTime=\r\r\nName=hl.exe\r\r\nPageFaults=55\r\r\nPrivatePageCount=4096\r\r\n"
                        "ProcessId=1234\r\r\nUserModeTime=20\r\r\nWorkingSetSize=50331648\r\r\n\r\r\n")
    check(len(procs) == 2 and procs[1]["Name"] == "hl.exe" and procs[1]["KernelModeTime"] is None
          and procs[1]["WorkingSetSize"] == 50331648 and procs[0]["ProcessId"] == 0, f"parse_procs: {procs}")
    check(parse_procs("") == [] and parse_procs(None) == [], "parse_procs empty")
    def ctrline(at, k=0):
        return (f"ctr v2 at={at} qpf=3579545 qpc={1000000 + k} tick_ms={500000 + k} sppi=1 ncpu=1 cpu_idle={10 ** 9 + k} "
                f"cpu_kern={2 * 10 ** 9 + k} cpu_user={10 ** 9} cpu_dpc={5000 + k} cpu_intr={7000 + k} intr_count={900 + k} "
                f"gst_idle={10 ** 9 + k} gst_kern={2 * 10 ** 9 + k} gst_user={10 ** 9} spi=1 spi_len=312 "
                f"avail_pages={33000 - k} commit_pages=40000 commit_limit=120000 faults={500000 + k} cow_faults=10 "
                f"trans_faults={90000 + k} cache_trans=5 dz_faults=40 pages_in={20000 + k} page_reads={6000 + k} "
                f"cache_reads=1 cache_ios=1 dirty_pages_out=30 dirty_writes=3 mapped_pages_out=4 mapped_writes=1 "
                f"ppool_pages=5000 nppool_pages=2100 ppool_allocs=9 ppool_frees=8 nppool_allocs=7 nppool_frees=6 "
                f"free_ptes=60000 syscache_res=4000 ppool_res=3000 drv_res=900 code_res=400 cc_copy_wait=1 "
                f"cc_copy_wait_miss=1 cc_readahead_ios=1 cc_lazy_ios=1 cc_lazy_pages=1 io_rd_ops=1 io_wr_ops=1 "
                f"io_rd_kb=1 io_wr_kb=1 ctx_switches={77000 + k} syscalls={880000 + k} gms_avail_kb={(33000 - k) * 4} "
                f"gms_load=48")
    line = ("cpuloop v2 iters=100000000 qpf=3579545 gst=1 sppi=1 crit=1 pclass_was=20 n_wall_us=512000 n_tsc=1024000000 "
            "n_cpu_us=500000 n_idle_us=0 n_kern_us=10 n_user_us=511990 n_dpc_us=1000 n_intr_us=2000 n_intr_n=60 "
            "n_mhz=2000.00 c_wall_us=511000 c_tsc=1022000000 c_cpu_us=510000 c_idle_us=na c_kern_us=na c_user_us=na "
            "c_dpc_us=na c_intr_us=na c_intr_n=na c_mhz=2000.00 chk=0a0b0c0d/1275 same=1")
    loop_out = ctrline("start") + "\r\n" + line + "\r\n" + ctrline("end", 40) + "\r\n"
    c = parse_cpu("junk\r\n" + loop_out)
    check(c and c["version"] == "v2" and c["n_wall_us"] == "512000" and c["c_idle_us"] == "na" and c["same"] == "1"
          and c["n_dpc_us"] == "1000", f"parse_cpu: {c}")
    check(parse_cpu("cpuloop v2 usage: cpuloop.exe [iters 1..2] | cpuloop.exe ctr") is None and parse_cpu(None) is None,
          "parse_cpu junk")
    cc = parse_ctr(loop_out)
    check(set(cc) == {"start", "end"} and cc["end"]["page_reads"] == "6040" and cc["start"]["spi"] == "1"
          and all(k in cc["start"] for k in CTR_KEYS if k != "spi_status"), f"parse_ctr: {sorted(cc)}")
    check(parse_ctr("ctr v2 at=only qpf=1 qpc=2 sppi=0 spi=0 spi_status=c0000004 gms_avail_kb=1 gms_load=2")["only"]
          ["spi_status"] == "c0000004" and parse_ctr("ctr v2 junk") == {} and parse_ctr(None) == {}, "parse_ctr junk")
    s, ls = parse_trim("  pid=8 name=a.exe ws_kb=100->4 result=trimmed\r\nmemtrim v1 mode=trim refused=0 "
                       "how=EmptyWorkingSet debugpriv=1 procs=20 trimmed=15 failed=0 unopened=1 skipped=4 listed=0 "
                       "ws_before_kb=50000 ws_after_kb=3000\r\n")
    check(s and s["trimmed"] == "15" and s["refused"] == "0" and len(ls) == 1, f"parse_trim: {s} {ls}")
    d = parse_dirlist(_dirlist(("config.cfg", False, 3824, "2026-12-23 10:00:00"), ("maps", True, 0, "")))
    check(d["config.cfg"] == ("config.cfg", False, 3824, "2026-12-23 10:00:00") and d["maps"][1], f"parse_dirlist: {d}")
    check(parse_reg('{"root":"HKCU","path":"x","values":[{"name":"ScreenWidth","type":"REG_DWORD","data":1024}],'
                    '"subkeys":[]}') == {"ScreenWidth": "1024"}, "parse_reg")
    r = parse_reg('{"root":"HKCU","path":"x","values":[{"name":"Key","type":"REG_SZ","data":"0000000000000"},'
                  '{"name":"User Token 2","type":"REG_SZ","data":"abc"},{"name":"User Token 3","type":"REG_SZ",'
                  '"data":""},{"name":"EngineD3DDevice","type":"REG_SZ","data":"Primary"}],"subkeys":[]}')
    check(r == {"Key": REDACTED, "User Token 2": REDACTED, "User Token 3": "", "EngineD3DDevice": "Primary"},
          f"parse_reg must redact secret-named values: {r}")

    # the allowlist: what the step needs is on it, what it must never send is not
    for cmd in ("PING", "SYSINFO", "PROCLIST", "WINLIST", f"EXEC {MEM_READ}", f"EXEC {PROC_READ}", f"EXEC {CPU_RUN}",
                f"EXEC {CTR_RUN}",
                f"EXEC {TRIM_RUN}", f"EXEC {KILL_WMI}", f"REGREAD HKCU {REG_KEY}", f"DIRLIST {DIRS[1]}",
                f"DOWNLOAD {CONFIG}", rf"DOWNLOAD {CS}\cstrike\(null).cfg", f"UPLOAD {TOOLS['cpuloop']}",
                f"DELETE {GSTATS}", f"MKDIR {CR}", f"EXEC {RD_CR}"):
        check(allowed(cmd), f"must be allowed: {cmd}")
    for cmd in ("REBOOT", "QUIT", "RESTART", "SHUTDOWN", "PROCKILL 1234", f"REGWRITE HKCU {REG_KEY} X REG_SZ 1",
                f"REGDELETE HKCU {REG_KEY}", r"REGWRITE HKLM SYSTEM\CurrentControlSet\Services\vcrmp\Diag SliAA REG_DWORD 1",
                rf"DELETE {CS}\cstrike\config.cfg", r"DELETE C:\RETRO_AGENT\cr\other.exe", r"UPLOAD C:\WINDOWS\system32\retroicd.dll",
                rf"UPLOAD {CS}\cstrike\config.cfg", 'EXEC cmd /c taskkill /f /im "hl.exe"', 'EXEC cmd /c rd /s /q "C:\\RETRO_AGENT\\cr"',
                rf"DOWNLOAD {CS}\..\x.txt", rf"DOWNLOAD {CS}\cstrike\*.cfg", r"DOWNLOAD C:\WINDOWS\system32\config\SAM",
                f"EXEC {CPU_RUN} 5", f"EXEC {CPU_RUN} ctr x", "LAUNCH hl.exe", "GAMESYNC START", "DISPLAYCFG set 640 480"):
        check(not allowed(cmd), f"must NOT be allowed: {cmd}")

    # trim refusals
    pl = json.dumps([{"pid": 4, "name": "System"}, {"pid": 800, "name": "explorer.exe"}])
    wl_ok = json.dumps({"windows": [{"pid": 800, "title": "Program Manager"}], "foreground": {"pid": 800}})
    check(trim_refusal(pl, wl_ok) is None, "trim on a quiet box")
    check("a game runs" in (trim_refusal(json.dumps([{"pid": 9, "name": "HL.EXE"}]), wl_ok) or ""), "trim: hl.exe")
    pl2 = json.dumps([{"pid": 800, "name": "explorer.exe"}, {"pid": 77, "name": "SeriousSam.exe"}])
    check("a game runs" in (trim_refusal(pl2, wl_ok) or ""), "trim: SeriousSam")
    check("unreadable" in (trim_refusal("<TimeoutError>", wl_ok) or ""), "trim: no PROCLIST")
    check("unreadable" in (trim_refusal(pl, "<OSError>") or ""), "trim: no WINLIST")
    check("no process" in (trim_refusal("[]", wl_ok) or ""), "trim: empty PROCLIST")

    with tempfile.TemporaryDirectory() as tdir:
        out = Path(tdir)
        say = lambda s: None                                                    # noqa: E731
        cfg1, cfg2 = b"gl_vsync \"0\"\r\n", b"gl_vsync \"0\"\r\nfps_max \"999\"\r\n"
        files = {CONFIG: cfg1, FIXED_FILES[1]: b"\x00\x00\x00\x00", FIXED_FILES[2]: b"H" * (DYN_BYTES + 1),
                 FIXED_FILES[3]: b"vdf"}
        lst = {DIRS[0]: _dirlist(("qconsole.log", False, 600, "2026-12-23 10:00:00"), ("hl.exe", False, 86077, "x")),
               DIRS[1]: _dirlist(("config.cfg", False, len(cfg1), "2026-12-23 10:00:00"), ("listip.cfg", False, 0, "y"),
                                 ("voice_ban.dt", False, 4, "v"), ("custom.hpk", False, DYN_BYTES + 1, "h")),
               DIRS[2]: _dirlist(("serverbrowser.vdf", False, 3, "z")), DIRS[3]: RuntimeError("gone")}
        answers = {"SYSINFO": json.dumps({"memory": {"avail_mb": 131, "load_percent": 48}, "uptime_seconds": 400}),
                   f"EXEC {MEM_READ}": _mem_answer(AvailableBytes=137363456), f"EXEC {PROC_READ}":
                   "Name=explorer.exe\r\nProcessId=800\r\nWorkingSetSize=9000000\r\n", f"EXEC {CPU_RUN}": loop_out,
                   f"EXEC {CTR_RUN}": ctrline("only", 90),
                   f"REGREAD HKCU {REG_KEY}": '{"values":[{"name":"ScreenWidth","data":1024}]}'}
        answers.update({f"DIRLIST {k}": v for k, v in lst.items()})
        fb = FakeBox(answers, files)
        asyncio.run(around(fb, out, "c01_warm", "before", say))
        want = ["SYSINFO", f"EXEC {CPU_RUN}", f"EXEC {MEM_READ}", f"EXEC {PROC_READ}"] + [f"DIRLIST {d}" for d in DIRS] + \
               [f"DOWNLOAD {p}" for p in (FIXED_FILES[0], FIXED_FILES[1], FIXED_FILES[3])] + \
               [f"REGREAD HKCU {REG_KEY}", f"EXEC {MEM_READ}", f"EXEC {CTR_RUN}"]
        check(fb.sent == want, f"before order (custom.hpk over the bound is not fetched): {fb.sent}")
        fj = json.loads((out / "files" / "c01_warm_before.json").read_text())
        check(fj["size"][FIXED_FILES[2]] == DYN_BYTES + 1 and any("custom.hpk" in n and "not fetched" in n
                                                                 for n in fj["notes"]), f"files: the bound: {fj}")
        # the run rewrites config.cfg (same time stamp format), qconsole.log and adds a file
        files[CONFIG] = cfg2
        files[rf"{CS}\cstrike\banned.cfg"] = b"x"
        answers[f"DIRLIST {DIRS[1]}"] = _dirlist(("config.cfg", False, len(cfg2), "2026-12-23 10:01:00"),
                                                 ("listip.cfg", False, 0, "y"), ("banned.cfg", False, 1, "w"))
        answers[f"DIRLIST {DIRS[0]}"] = _dirlist(("qconsole.log", False, 700, "2026-12-23 10:01:00"), ("hl.exe", False, 86077, "x"))
        answers[f"EXEC {MEM_READ}"] = lambda: TimeoutError("late")
        answers[f"EXEC {MEM_READ_CORE}"] = "ERROR:\r\nDescription = Invalid query\r\n"
        answers[f"EXEC {MEM_READ_ONE}"] = "PageReadsPersec\r\n4242\r\n"
        fb2 = FakeBox(answers, files)
        asyncio.run(around(fb2, out, "c01_warm", "after", say))
        check(fb2.sent[:3] == ["SYSINFO", f"EXEC {CPU_RUN}", f"EXEC {MEM_READ}"] and fb2.sent[-1] == f"EXEC {CTR_RUN}",
              f"after order: {fb2.sent}")
        check(rf"DOWNLOAD {CS}\cstrike\banned.cfg" in fb2.sent and rf"DOWNLOAD {CS}\qconsole.log" not in fb2.sent,
              f"after: a changed file is fetched, the bench's own log is not: {fb2.sent}")
        check(fb2.sent.count(f"EXEC {MEM_READ}") == 2 and fb2.sent[-2] == f"EXEC {MEM_READ}", f"after: mem2, then ctr: {fb2.sent}")
        ct = list(csv.DictReader((out / "ctr.csv").open()))
        check([(r["when"], r["read"], r["at"]) for r in ct] == [("before", "cpu0", "start"), ("before", "cpu1", "end"),
                                                              ("before", "ctr", "only"), ("after", "cpu0", "start"),
                                                              ("after", "cpu1", "end"), ("after", "ctr", "only")]
              and ct[1]["page_reads"] == "6040" and ct[2]["avail_pages"] == "32910", f"ctr rows: {ct}")
        rows = list(csv.DictReader((out / "mem.csv").open()))
        check([r["read"] for r in rows] == ["mem", "mem2", "mem", "mem2"], f"mem rows {[r['read'] for r in rows]}")
        check(rows[0]["AvailableBytes"] == "137363456" and rows[0]["query"] == "full", f"mem row 1: {rows[0]}")
        # the after mem read timed out, so it was not retried (a dead read is one row with a note)
        check(rows[2]["AvailableBytes"] == "" and "no answer" in rows[2]["note"], f"mem row 3: {rows[2]}")
        fr = list(csv.DictReader((out / "files.csv").open()))
        check(fr[0]["config_md5"] == hashlib.md5(cfg1).hexdigest() and fr[1]["config_md5"] == hashlib.md5(cfg2).hexdigest(),
              "files: config md5s")
        ch = json.loads(fr[1]["changed"])
        check(any("config.cfg:changed" in x for x in ch) and any("banned.cfg:new" in x for x in ch)
              and any("qconsole.log:changed" in x for x in ch), f"files: changed {ch}")
        check("DIRLIST" in fr[0]["note"] and fr[0]["reg"] == "ScreenWidth=1024", f"files row: {fr[0]}")
        kept = sorted(p.name for p in (out / "cfg").glob("config_*.cfg"))
        check(len(kept) == 2 and any("_before_" in k for k in kept) and any("_after_" in k for k in kept),
              f"kept configs: {kept}")
        cp = list(csv.DictReader((out / "cpu.csv").open()))
        check(cp[0]["n_wall_us"] == "512000" and cp[0]["same"] == "1" and cp[0]["n_intr_us"] == "2000"
              and not cp[0]["note"], f"cpu row: {cp[0]}")
        # no listing of cstrike: only config.cfg of its fixed files is fetched
        answers2 = dict(answers)
        answers2[f"DIRLIST {DIRS[1]}"] = RuntimeError("busy")
        fbl = FakeBox(answers2, files)
        asyncio.run(read_files(fbl, out, "c02", "before", say))
        dl = [c for c in fbl.sent if c.startswith("DOWNLOAD")]
        check(dl == [f"DOWNLOAD {CONFIG}", f"DOWNLOAD {FIXED_FILES[3]}"], f"no listing: {dl}")
        pr = list(csv.DictReader((out / "procs.csv").open()))
        check(pr[0]["name"] == "explorer.exe" and pr[0]["ws"] == "9000000", f"procs row: {pr[0]}")
        # the fallback chain: full -> core -> one
        answers[f"EXEC {MEM_READ}"] = "ERROR:\r\nDescription = Invalid query\r\n"
        fb3 = FakeBox(answers, files)
        v = asyncio.run(read_mem(fb3, out, "x", "before", "mem", say))
        check(v and v["PageReadsPersec"] == 4242 and fb3.sent == [f"EXEC {MEM_READ}", f"EXEC {MEM_READ_CORE}",
                                                                   f"EXEC {MEM_READ_ONE}"], f"fallback: {fb3.sent}")
        # calibration order
        answers[f"EXEC {MEM_READ}"] = _mem_answer()
        answers[f"EXEC {KILL_WMI}"] = "SUCCESS"
        fb4 = FakeBox(answers, files)
        asyncio.run(calib(fb4, out, "end", say))
        seq = [c for c in fb4.sent if c.startswith("EXEC")]
        K, M = f"EXEC {CTR_RUN}", f"EXEC {MEM_READ}"
        check(seq == [K, K, M, K, f"EXEC {KILL_WMI}", K, M, K, M, K, f"EXEC {PROC_READ}", K, f"EXEC {CPU_RUN}", K, K],
              f"calib: {seq}")
        ck = [r["read"] for r in csv.DictReader((out / "ctr.csv").open()) if r["step"] == "calib_end"]
        check(ck == ["k0", "k1", "k2", "k3", "k4", "k5", "k6", "cpu0", "cpu1", "k7", "k8"], f"calib ctr rows: {ck}")
        # trim: refused on a game, run on a quiet box
        fb5 = FakeBox({"PROCLIST": pl2, "WINLIST": wl_ok})
        check(asyncio.run(trim(fb5, out, say)) == 3 and not any(c.startswith("EXEC") for c in fb5.sent), "trim refused")
        trim_out = ("  pid=800 name=explorer.exe ws_kb=9000->200 result=trimmed\r\nmemtrim v1 mode=trim refused=0 "
                    "how=EmptyWorkingSet debugpriv=1 procs=3 trimmed=1 failed=0 unopened=0 skipped=2 listed=0 "
                    "ws_before_kb=9000 ws_after_kb=200\r\n")
        fb6 = FakeBox({"PROCLIST": pl, "WINLIST": wl_ok, f"EXEC {TRIM_RUN}": trim_out, f"EXEC {MEM_READ}": _mem_answer(),
                       f"EXEC {CTR_RUN}": ctrline("only")})
        check(asyncio.run(trim(fb6, out, say)) == 0 and fb6.sent == ["PROCLIST", "WINLIST", f"EXEC {MEM_READ}",
                                                                      f"EXEC {CTR_RUN}", f"EXEC {TRIM_RUN}",
                                                                      f"EXEC {CTR_RUN}", f"EXEC {MEM_READ}"],
              f"trim ran, a mem read and a counter read on each side: {fb6.sent}")
        fb7 = FakeBox({"PROCLIST": pl, "WINLIST": wl_ok, f"EXEC {MEM_READ}": _mem_answer(), f"EXEC {CTR_RUN}": ctrline("only"),
                       f"EXEC {TRIM_RUN}": "memtrim v1 mode=trim refused=1 why=game-running game=hl.exe pid=9\r\n"})
        check(asyncio.run(trim(fb7, out, say)) == 3, "trim: memtrim's own refusal")
        tr = list(csv.DictReader((out / "trim.csv").open()))
        check([r["refused"] for r in tr] == ["1", "0", "1"] and tr[1]["trimmed"] == "1" and tr[1]["ws_after_kb"] == "200",
              f"trim rows: {tr}")
        # stage then unstage: cr made by the step, removed when empty
        sd = out / "st"
        exes = {}
        for t in TOOLS:
            exes[t] = out / f"{t}.exe"
            exes[t].write_bytes(b"MZ" + t.encode())
        state = {"cr": False, "files": set()}

        def ra():
            return _dirlist(*([("cr", True, 0, "")] if state["cr"] else []), ("agent.log", False, 9, ""))

        def crl():
            return _dirlist(*[(n, False, 1, "") for n in sorted(state["files"])])

        def mk():
            state["cr"] = True
            return "OK"

        def rm(name):
            def f():
                state["files"].discard(name)
                return "OK"
            return f

        def rd():
            state["cr"] = bool(state["files"])
            return ""
        ans = {f"DIRLIST {RA}": ra, f"MKDIR {CR}": mk, f"DIRLIST {CR}": crl, f"EXEC {RD_CR}": rd}
        for r in (*TOOLS.values(), GSTATS):
            ans[f"DELETE {r}"] = rm(r.split("\\")[-1].lower())
        fb8 = FakeBox(ans)
        orig_upload = fb8.upload

        async def up(remote, data):
            await orig_upload(remote, data)
            state["files"].add(remote.split("\\")[-1].lower())
        fb8.upload = up
        check(asyncio.run(stage(fb8, sd, exes, say)) == 0, "stage ok")
        stj = json.loads((sd / "stage.json").read_text())
        check(stj["cr_created"] and stj["cr_existed"] is False and all(f["ok"] for f in stj["files"].values()), f"stage: {stj}")
        state["files"].add("cswarm_tse.gstats")                  # as if something had read the variable
        check(asyncio.run(unstage(fb8, sd, say)) == 0 and not state["files"] and not state["cr"], "unstage clean")
        ut = (sd / "unstage.txt").read_text()
        check("EXISTED" in ut and "removed: True" in ut, f"unstage text: {ut}")
        # a mismatching read-back fails the stage; cr that was there is never removed
        state.update(cr=True, files=set())
        fb9 = FakeBox(ans)

        async def up_bad(remote, data):
            fb9.files[remote] = data + b"!"
            state["files"].add(remote.split("\\")[-1].lower())
        fb9.upload = up_bad
        sd2 = out / "st2"
        check(asyncio.run(stage(fb9, sd2, exes, say)) == 1, "stage must fail on a bad read-back")
        check(asyncio.run(unstage(fb9, sd2, say)) == 0 and state["cr"] and RD_CR not in " ".join(fb9.sent),
              "unstage: a cr that was found stays")
        # a stage that died before MKDIR: cr absent -> nothing to remove, clean; unlistable box -> NOT clean
        state.update(cr=False, files=set())
        ans_gone = dict(ans)
        ans_gone[f"DIRLIST {CR}"] = RuntimeError("ERR path not found")
        sd3 = out / "st3"
        sd3.mkdir()
        check(asyncio.run(unstage(FakeBox(ans_gone), sd3, say)) == 0
              and "is absent" in (sd3 / "unstage.txt").read_text(), "unstage: an absent cr is clean")
        ans_dead = {k: RuntimeError("no answer") for k in ans}
        check(asyncio.run(unstage(FakeBox(ans_dead), sd3, say)) == 1, "unstage: a box that cannot be listed is NOT clean")
        # a stage cut off (^C) right after the MKDIR: stage.json says the MKDIR was sent, so unstage removes cr
        state.update(cr=False, files=set())
        ans_cut = dict(ans)

        def mk_then_cancel():
            state["cr"] = True
            raise KeyboardInterrupt
        ans_cut[f"MKDIR {CR}"] = mk_then_cancel
        sd4 = out / "st4"
        try:
            asyncio.run(stage(FakeBox(ans_cut), sd4, exes, say))
            check(False, "a cancelled stage must re-raise")
        except KeyboardInterrupt:
            pass
        st4 = json.loads((sd4 / "stage.json").read_text())
        check(st4["mkdir_sent"] and st4["cr_existed"] is False and not st4["cr_created"]
              and "cut off" in st4.get("error", ""), f"cut-off stage.json: {st4}")
        check(asyncio.run(unstage(FakeBox(ans), sd4, say)) == 0 and not state["cr"], "unstage after a cut-off stage")
        check(cr_is_ours({"cr_existed": True, "mkdir_sent": True}) is False and cr_is_ours({"cr_created": True}),
              "cr_is_ours")
    # the reads' commands are exactly the ones the docstring names
    check(MEM_READ.startswith("wmic path Win32_PerfRawData_PerfOS_Memory get AvailableBytes,CacheBytes,CacheBytesPeak,"
                              "PoolNonpagedBytes,PoolPagedBytes,CommittedBytes,PageReadsPersec,PagesInputPersec,"
                              "PageWritesPersec,PagesOutputPersec,PageFaultsPersec,") and MEM_READ.endswith(" /value"),
          "MEM_READ")
    check(PROC_READ == "wmic process get Name,ProcessId,WorkingSetSize,PageFaults,PrivatePageCount,KernelModeTime,"
                       "UserModeTime /value", "PROC_READ")
    check(KILL_WMI == 'cmd /c taskkill /f /im "wmiprvse.exe"' and "/s" not in RD_CR, "KILL_WMI / RD_CR")
    for b in bad:
        print(f"SELFTEST FAIL: {b}")
    print("SELFTEST ok: parsers (cpuloop v2 loop and counter lines), the allowlist, read-set order and rows, the "
          "size bound on fetched files, the mem fallbacks, calib order, trim refusals and order, stage/unstage (also "
          "cut off by a cancel)" if not bad else "SELFTEST FAILED")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="?", choices=("around", "stage", "trim", "calib", "unstage"))
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--step")
    ap.add_argument("--when", choices=("before", "after"))
    ap.add_argument("--label")
    ap.add_argument("--cpuloop", type=Path)
    ap.add_argument("--memtrim", type=Path)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.what or not a.out:
        ap.error("a subcommand and --out")
    a.out.mkdir(parents=True, exist_ok=True)
    box = AgentBox(a.host)
    if a.what == "around":
        if not (a.step and a.when) or not re.fullmatch(r"[A-Za-z0-9_]+", a.step):
            ap.error("around needs --step (letters, digits, _) and --when")
        return asyncio.run(around(box, a.out, a.step, a.when))
    if a.what == "calib":
        if not a.label or not re.fullmatch(r"[A-Za-z0-9_]+", a.label):
            ap.error("calib needs --label (letters, digits, _)")
        return asyncio.run(calib(box, a.out, a.label))
    if a.what == "stage":
        if not (a.cpuloop and a.memtrim and a.cpuloop.is_file() and a.memtrim.is_file()):
            ap.error("stage needs --cpuloop and --memtrim (files)")
        return asyncio.run(stage(box, a.out, {"cpuloop": a.cpuloop, "memtrim": a.memtrim}))
    if a.what == "trim":
        return asyncio.run(trim(box, a.out))
    return asyncio.run(unstage(box, a.out))


if __name__ == "__main__":
    sys.exit(main())
