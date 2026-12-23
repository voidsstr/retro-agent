#!/usr/bin/env python3
r"""cswsum.py - the cswarm step's table (clean-room lane, .124, 2026-12-23). MEASUREMENTS ONLY: it
decides nothing about any driver, and it runs on whatever part of the step finished.

  cswsum.py [DIR] [--csv FILE]   DIR = the step folder (default: this file's folder). Prints:
      0. THE OBSERVATIONS this step follows up (ICD, Glide, lane, numbers, source) against what THIS run
         ran (from its bench rows, else state.txt) - flagged where they differ;
      1. one row per cell, in the plan's order: ICD, Glide, fps, frames, seconds, the box's uptime before
         the cell (min); AvailableBytes, CacheBytes and the two pools before -> after (MB, wmic); the
         cell's hard page reads and DPC + interrupt ms from XP's own counters (no WMI: the BEFORE set's
         last read -> the AFTER set's first); the CPU loop before -> after (normal-priority wall ms,
         time-critical wall ms, the process's own CPU ms, TSC MHz); whether cstrike\config.cfg or the
         Valve registry key changed across the cell;
      2. the per-cell delta of every wmic memory counter (after.mem - before.mem2: it holds the AFTER
         set's cold WMI start, which the bench's quiesce makes happen every cell);
      2b. the same interval from the counters cpuloop.exe reads (no WMI): wall s, CPU busy and idle s,
         DPC and interrupt ms, interrupts, context switches, system calls, hard page reads, pages read in,
         faults (all / transition / demand zero), pages written out, and available memory, the system
         cache's and the pools' resident sizes before -> after;
      3. the five largest working sets after each cell, the CPU seconds each process took between the two
         process lists around it, the processes that started inside that interval (all their CPU is in
         it) and the ones that ended inside it (what they took is not known); hl.exe is in neither list:
         it starts after the first and has left before the second - its time is in 2b's busy seconds;
      4. OBSERVATIONS - numbers only: the fps and uptime of each block, Pearson r between fps and each
         reading (with n), the pools' growth, the CPU loop when Counter-Strike is slow against when it is
         fast, QueryPerformanceFrequency, the trim's and the TSE run's neighbours with their per-run
         trend, the ICD swaps, every config change, what the reads cost (calib, and each read set).
    --csv FILE writes every number, one row per cell (run_cswarm.sh: cswsum.csv).
  cswsum.py --check-plan [DIR]   plan.txt is the brief's sequence (stage, icd A, boot, A x10, icd B,
                                 B x4, icd A, A x6, trim, A x3, TSE x1, A x4, calib) and agrees with
                                 cells_cs.json / cells_tse.json; exit 1 when not.
  cswsum.py --selftest           synthetic sets (whole, and partial) - no network, no child process.

Inputs (all optional except plan.txt): round_<cell>/<cell>/results.csv (v56k_bench's row),
round_<cell>/round.json, state.txt (run_cswarm.sh: the box state found), reads/{mem,sys,cpu,ctr,procs,
files,trim}.csv (cswbox.py). A missing input is a '-' in the table and a line under MISSING, never an
error.
"""
import argparse
import csv
import json
import math
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cswbox  # noqa: E402  (field names and the TSE stats path; imports nothing that talks)

MB = 1048576.0
PAGE_MB = 4096.0 / MB
ARMS = {"A": "a73eb2b5", "B": "8b5f1da7"}
COUNTERS = cswbox.MEM_COUNTERS
INSTANT = ("AvailableBytes", "CacheBytes", "CacheBytesPeak", "PoolNonpagedBytes", "PoolPagedBytes", "CommittedBytes",
           "SystemCacheResidentBytes")
BOOT_ONLY = "boot0"      # the boot round's --only: names no cell
QPF_ACPI = 3579545       # XP's ACPI HAL: QueryPerformanceCounter is the ACPI PM timer, not the CPU clock
# cpuloop.exe's counters (ctr.csv): totals since boot (32-bit unless named in CTR_TIMES), and instant values
CTR_DELTA = ("page_reads", "pages_in", "faults", "trans_faults", "dz_faults", "cache_trans", "cow_faults",
             "dirty_pages_out", "dirty_writes", "mapped_pages_out", "mapped_writes", "cache_reads", "cache_ios",
             "ppool_allocs", "ppool_frees", "nppool_allocs", "nppool_frees", "ctx_switches", "syscalls", "io_rd_ops",
             "io_wr_ops", "intr_count", "cc_copy_wait", "cc_copy_wait_miss", "cc_readahead_ios", "cc_lazy_ios",
             "cc_lazy_pages")
CTR_TIMES = ("cpu_idle", "cpu_kern", "cpu_user", "cpu_dpc", "cpu_intr", "io_rd_kb", "io_wr_kb")   # 64-bit
CTR_INSTANT = ("avail_pages", "commit_pages", "syscache_res", "ppool_pages", "nppool_pages", "ppool_res", "drv_res",
               "code_res", "free_ptes")
# the three observations the step follows up (README.md, "Why"): label, source, ICD, Glide, lane, numbers
OBSERVATIONS = (
    ("1. after a reboot", "perf_1223/icd0106 round_cs_a1", "a73eb2b5", "d2c099dc",
     "cs16, system32 Glide 094g",
     "46.4, 57.6, 62.1, 61.5, 75.7, 83.3, 98.5, 126.0, 129.0, 129.7, 131.0 fps; mem_avail_mb 131 .. 175"),
    ("2. after a swap to 0.1.106 and back", "perf_1223/icd0106 round_cs_a2 (B between: round_cs_b, 8 runs)",
     "a73eb2b5", "d2c099dc", "cs16, system32 Glide 094g",
     "70.7, 87.7, 92.0, 95.2, 99.3, 100.3 fps at 174, then 168-169 MB (B: 119.0, then 130.7-133.5 at 174-175)"),
    ("3. after one Serious Sam TSE run", "perf_1222/icd0105_rtcs b1_post / b2_post (README lines 55-68)",
     "a73eb2b5", "877684c2",
     "cs16:allours - 094i BESIDE the game (V56K_CLEANROOM_GLIDE); TSE serioussam2:opengl-speed+ours (b1: the 10 s "
     "close, b2: FX_GLIDE_STATS, the 60 s close)",
     "63.0, 108.1, 132.7 (boot 1); 60.2, 104.3, 130.2 (boot 2)"),
)
THIS_LANE = ("cs16 over system32 Glide; TSE serioussam2:opengl-speed over system32 Glide with FX_GLIDE_STATS (the "
             "bench's 60 s close); each cell its own v56k_aa_round with a read set on each side")


# ---------------------------------------------------------------- plan
def read_plan(d):
    steps = []
    for ln in (Path(d) / "plan.txt").read_text().splitlines():
        ln = ln.split("#", 1)[0].strip()
        if ln:
            steps.append(ln.split())
    return steps


def plan_cells(steps):
    """[(order, cell, arm, title-kind 'cs'|'tse', block label)] in plan order."""
    out, label, prev_kind, n = [], "after the reboot", None, 0
    for st in steps:
        if st[0] == "icd" and n:
            label = f"after the swap to {st[1]}"
        elif st[0] == "trim":
            label = "after the trim"
        elif st[0] == "cell":
            kind = "tse" if st[1].startswith("tse") else "cs"
            if kind == "tse":
                lab = "TSE"
            else:
                if prev_kind == "tse":
                    label = "after TSE"
                lab = label
            n += 1
            out.append((n, st[1], st[2], kind, lab))
            prev_kind = kind
    return out


def check_plan(d):
    """Problems with plan.txt against the brief and the cells files ([] = none)."""
    d = Path(d)
    bad = []
    try:
        steps = read_plan(d)
        cs = json.loads((d / "cells_cs.json").read_text())
        tse = json.loads((d / "cells_tse.json").read_text())
    except Exception as e:                              # noqa: BLE001
        return [f"cannot read the plan or the cells files: {type(e).__name__}: {e}"]
    shape = []
    for st in steps:
        if st[0] == "cell":
            k = ("tse" if st[1].startswith("tse") else "cs") + ":" + st[2]
            if shape and shape[-1][0] == k:
                shape[-1][1] += 1
            else:
                shape.append([k, 1])
        else:
            shape.append([" ".join(st), 1])
    want = [["stage", 1], ["icd A", 1], ["boot", 1], ["cs:A", 10], ["icd B", 1], ["cs:B", 4], ["icd A", 1],
            ["cs:A", 6], ["trim", 1], ["cs:A", 3], ["tse:A", 1], ["cs:A", 4], ["calib", 1]]
    if shape != want:
        bad.append(f"the plan's shape is {shape}, not the brief's {want}")
    names = [st[1] for st in steps if st[0] == "cell"]
    if len(set(names)) != len(names):
        bad.append("a cell name repeats in plan.txt")
    if BOOT_ONLY in names or BOOT_ONLY in [c[0] for c in cs + tse]:
        bad.append(f"{BOOT_ONLY} names a cell: the boot round would run it")
    for st in steps:
        if st[0] not in ("stage", "icd", "boot", "cell", "trim", "calib"):
            bad.append(f"unknown plan step {st}")
        if st[0] in ("icd", "cell") and st[-1] not in ARMS:
            bad.append(f"unknown arm in {st}")
    cs_names = [c[0] for c in cs]
    tse_names = [c[0] for c in tse]
    for n in names:
        if n not in cs_names + tse_names:
            bad.append(f"{n} is in plan.txt and in no cells file")
    for n in cs_names + tse_names:
        if n not in names:
            bad.append(f"{n} is in a cells file and not in plan.txt")
    for c in cs:
        if c[1:4] != ["cs16", "1024x768", 32] or (len(c) > 4 and c[4]):
            bad.append(f"{c[0]}: not cs16 1024x768x32 with no extra argument: {c}")
    for c in tse:
        if c[1:4] != ["serioussam2:opengl-speed", "1024x768", 32] or \
                (c[4] if len(c) > 4 else []) != ["--env", f"FX_GLIDE_STATS={cswbox.GSTATS}"]:
            bad.append(f"{c[0]}: not serioussam2:opengl-speed 1024x768x32 with only the FX_GLIDE_STATS close: {c}")
    for lst in (cs, tse):
        if lst and not lst[0][0].endswith("_warm"):
            bad.append(f"{lst[0][0]}: the first cell of a title must be *_warm (v56k_aa_round.load_cells)")
    return bad


# ---------------------------------------------------------------- loading
def rows(path):
    try:
        with open(path, newline="") as f:
            return list(csv.DictReader(f))
    except (OSError, csv.Error):
        return []


def num(v):
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def read_state(d):
    """{state, glide, icd} from run_cswarm.sh's state.txt ('state=0100 glide=d2c099dc icd=aa5b20e2'), or {}."""
    try:
        return dict(t.split("=", 1) for t in (Path(d) / "state.txt").read_text().split() if "=" in t)
    except OSError:
        return {}


def load(d):
    d = Path(d)
    r = d / "reads"
    data = {"mem": {}, "sys": {}, "cpu": {}, "ctr": {}, "procs": {}, "files": {}, "trim": rows(r / "trim.csv"),
            "results": {}, "round": {}, "state": read_state(d), "notes": []}
    for row in rows(r / "mem.csv"):
        data["mem"][(row.get("step"), row.get("when"), row.get("read"))] = row
    for row in rows(r / "sys.csv"):
        data["sys"][(row.get("step"), row.get("when"))] = row
    for row in rows(r / "cpu.csv"):
        data["cpu"][(row.get("step"), row.get("when"))] = row
    for row in rows(r / "ctr.csv"):
        data["ctr"][(row.get("step"), row.get("when"), row.get("read"))] = row
    for row in rows(r / "procs.csv"):
        data["procs"].setdefault((row.get("step"), row.get("when")), []).append(row)
    for row in rows(r / "files.csv"):
        data["files"][(row.get("step"), row.get("when"))] = row
    for rd in sorted(d.glob("round_*")):
        if not rd.is_dir():
            continue
        cell = rd.name[len("round_"):]
        res = rows(rd / cell / "results.csv")
        if res:
            data["results"][cell] = res[-1]
        try:
            data["round"][cell] = json.loads((rd / "round.json").read_text())
        except (OSError, ValueError):
            pass
    return data


def memv(data, step, when, read, k):
    row = data["mem"].get((step, when, read))
    return num(row.get(k)) if row else None


def cpuv(data, step, when, k):
    row = data["cpu"].get((step, when))
    return num(row.get(k)) if row else None


def ctrv(data, key, k):
    row = data["ctr"].get(key)
    return num(row.get(k)) if row else None


def ctr_delta(data, a, b, k):
    """b - a for one counter between two counter reads (keys (step, when, read)); a 32-bit total that
    wrapped is taken once round. None when either read lacks it."""
    x, y = ctrv(data, a, k), ctrv(data, b, k)
    if None in (x, y):
        return None
    d = y - x
    if d < 0 and k not in CTR_TIMES and k not in CTR_INSTANT:
        d += 2 ** 32
    return d


def ctr_span(data, a, b):
    """{wall_s, busy_s, idle_s, dpc_ms, intr_ms, busy_pct, <CTR_DELTA>...} between two counter reads."""
    out = {}
    qa, qb, qf = ctrv(data, a, "qpc"), ctrv(data, b, "qpc"), ctrv(data, b, "qpf") or ctrv(data, a, "qpf")
    out["wall_s"] = None if None in (qa, qb) or not qf else (qb - qa) / qf
    t = {k: ctr_delta(data, a, b, k) for k in ("cpu_idle", "cpu_kern", "cpu_user", "cpu_dpc", "cpu_intr")}
    out["busy_s"] = None if None in (t["cpu_kern"], t["cpu_user"], t["cpu_idle"]) else \
        (t["cpu_kern"] + t["cpu_user"] - t["cpu_idle"]) / 1e7
    out["idle_s"] = None if t["cpu_idle"] is None else t["cpu_idle"] / 1e7
    out["dpc_ms"] = None if t["cpu_dpc"] is None else t["cpu_dpc"] / 1e4
    out["intr_ms"] = None if t["cpu_intr"] is None else t["cpu_intr"] / 1e4
    out["busy_pct"] = None if None in (out["busy_s"], out["wall_s"]) or not out["wall_s"] else \
        100.0 * out["busy_s"] / out["wall_s"]
    for k in CTR_DELTA + ("io_rd_kb", "io_wr_kb"):
        out[k] = ctr_delta(data, a, b, k)
    po = [out.get("dirty_pages_out"), out.get("mapped_pages_out")]
    out["pages_out"] = None if None in po else po[0] + po[1]
    return out


def others_pct(data, step, when, p="n"):
    """Share of the loop's wall time OTHER threads ran: (system busy - the loop's own CPU - DPC - interrupt
    time) / wall, where system busy = kernel + user - idle (NT's kernel time includes idle, DPC and
    interrupt time; .124 has one CPU). The loop's own time, DPC and interrupt time come in clock ticks
    (15.6 ms on XP), so a few percent either way is the tick, not a thread."""
    i, k, u, own, wall = (cpuv(data, step, when, f"{p}_{x}") for x in ("idle_us", "kern_us", "user_us", "cpu_us",
                                                                        "wall_us"))
    if None in (i, k, u, own, wall) or wall <= 0:
        return None
    dpc, intr = cpuv(data, step, when, f"{p}_dpc_us"), cpuv(data, step, when, f"{p}_intr_us")
    return 100.0 * ((k + u - i) - own - (dpc or 0.0) - (intr or 0.0)) / wall


def dpcintr_pct(data, step, when, p="n"):
    """DPC + interrupt time over the loop, % of its wall (XP charges it to no thread)."""
    dpc, intr, wall = (cpuv(data, step, when, f"{p}_{x}") for x in ("dpc_us", "intr_us", "wall_us"))
    return None if None in (dpc, intr, wall) or wall <= 0 else 100.0 * (dpc + intr) / wall


def pearson(xs, ys):
    pts = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(pts) < 3:
        return None, len(pts)
    mx = statistics.fmean(p[0] for p in pts)
    my = statistics.fmean(p[1] for p in pts)
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    syy = sum((p[1] - my) ** 2 for p in pts)
    if sxx <= 0 or syy <= 0:
        return None, len(pts)
    return sum((p[0] - mx) * (p[1] - my) for p in pts) / math.sqrt(sxx * syy), len(pts)


def proc_cpu(data, step):
    """Between the two process lists around a step, from wmic's 100 ns counts: ({name: seconds} of kernel +
    user time per process - a process in BOTH lists (same pid and name) by difference, one in the AFTER list
    only by its whole time, since it started inside the interval -, the System Idle Process's seconds
    (pid 0), [processes that started inside it], [processes in the BEFORE list only: they ended inside
    it, and what they took before ending is not known])."""
    b = {(r.get("pid"), r.get("name")): r for r in data["procs"].get((step, "before"), [])}
    a = {(r.get("pid"), r.get("name")): r for r in data["procs"].get((step, "after"), [])}
    took, idle, new, gone = {}, None, [], []
    if not a or not b:
        return took, idle, new, gone
    for key, ra in a.items():
        rb = b.get(key)
        ka, ua = num(ra.get("kernel_100ns")), num(ra.get("user_100ns"))
        if None in (ka, ua):
            continue
        kb = ub = None
        if rb is not None:
            kb, ub = num(rb.get("kernel_100ns")), num(rb.get("user_100ns"))
            if None in (kb, ub):
                continue
        if rb is None or (ka + ua) < (kb + ub):         # started inside it (a smaller total: the pid was reused)
            s = (ka + ua) / 1e7
            new.append(f"{key[1]}:{s:.2f}")
            if rb is not None:
                gone.append(key[1])
        else:
            s = ((ka + ua) - (kb + ub)) / 1e7
        if key[0] == "0":
            idle = s
        else:
            took[key[1]] = took.get(key[1], 0.0) + s
    gone = sorted(gone + [k[1] for k in b if k not in a])
    return took, idle, new, gone


def cell_row(data, order, cell, arm, kind, block):
    res = data["results"].get(cell, {})
    rnd = data["round"].get(cell, {})
    rc = (rnd.get("cells") or [{}])[0] if rnd.get("cells") else {}
    row = {"order": order, "cell": cell, "arm": arm, "kind": kind, "block": block,
           "icd": (res.get("icd_md5") or "")[:8] or None, "glide": (res.get("glide3x_md5") or "")[:8] or None,
           "fps": num(res.get("avg_fps")), "frames": num(res.get("frames")), "seconds": num(res.get("seconds")),
           "bench_wall_s": num(rc.get("seconds")), "bench_mem_avail_mb": num(res.get("mem_avail_mb")),
           "status": res.get("status"), "row_notes": res.get("notes"), "round_stopped": rnd.get("stopped")}
    row["icd_is_arm"] = None if not row["icd"] else row["icd"] == ARMS.get(arm)
    for k in COUNTERS:
        b, a = memv(data, cell, "before", "mem2", k), memv(data, cell, "after", "mem", k)
        row[f"d_{k}"] = None if None in (a, b) else a - b
    for k in INSTANT:
        row[f"b_{k}"] = memv(data, cell, "before", "mem2", k)
        row[f"a_{k}"] = memv(data, cell, "after", "mem", k)
    # the cell from XP's own counters, no WMI: the BEFORE set's last read -> the AFTER set's first
    kb, ka = (cell, "before", "ctr"), (cell, "after", "cpu0")
    for k, v in ctr_span(data, kb, ka).items():
        row[f"k_{k}"] = v
    for k in CTR_INSTANT:
        row[f"kb_{k}"] = ctrv(data, kb, k)
        row[f"ka_{k}"] = ctrv(data, ka, k)
    for w in ("before", "after"):
        for k in ("n_wall_us", "c_wall_us", "n_cpu_us", "c_cpu_us", "n_tsc", "n_mhz", "c_mhz", "qpf", "n_dpc_us",
                  "n_intr_us", "c_dpc_us", "c_intr_us"):
            row[f"{w[0]}_{k}"] = cpuv(data, cell, w, k)
        row[f"{w[0]}_others_pct"] = others_pct(data, cell, w, "n")
        row[f"{w[0]}_others_pct_crit"] = others_pct(data, cell, w, "c")
        row[f"{w[0]}_dpcintr_pct"] = dpcintr_pct(data, cell, w, "n")
        s = data["sys"].get((cell, w)) or {}
        row[f"{w[0]}_uptime_s"] = num(s.get("uptime_s"))
        row[f"{w[0]}_avail_mb_sysinfo"] = num(s.get("avail_mb"))
        # the read set's own cost after its CPU loop (two mem reads, the process list, the file reads)
        sc = ctr_span(data, (cell, w, "cpu1"), (cell, w, "ctr"))
        row[f"{w[0]}_set_page_reads"] = sc["page_reads"]
        row[f"{w[0]}_set_faults"] = sc["faults"]
        row[f"{w[0]}_set_busy_s"] = sc["busy_s"]
        row[f"{w[0]}_set_wall_s"] = sc["wall_s"]
    fb, fa = data["files"].get((cell, "before")), data["files"].get((cell, "after"))
    row["cfg_md5_before"] = (fb or {}).get("config_md5") or None
    row["cfg_md5_after"] = (fa or {}).get("config_md5") or None
    row["cfg_changed"] = None if not (row["cfg_md5_before"] and row["cfg_md5_after"]) else \
        row["cfg_md5_before"] != row["cfg_md5_after"]
    rb, ra = (fb or {}).get("reg_md5") or None, (fa or {}).get("reg_md5") or None
    row["reg_changed"] = None if not (rb and ra) else rb != ra
    try:
        ch = json.loads((fa or {}).get("changed") or "[]")
    except ValueError:
        ch = []
    row["files_changed"] = ";".join(c.split("\\")[-1] for c in ch
                                    if c.split("\\")[-1].split(":")[0].lower() not in cswbox.BENCH_OWN)
    after = [p for p in data["procs"].get((cell, "after"), []) if num(p.get("ws")) is not None]
    top = sorted(after, key=lambda p: -num(p.get("ws")))[:5]
    row["top5_ws_after"] = ";".join(f"{p.get('name')}:{num(p.get('ws')) / MB:.1f}" for p in top)
    took, idle, new, gone = proc_cpu(data, cell)
    row["others_cpu_top3"] = ";".join(f"{n}:{s:.2f}" for n, s in sorted(took.items(), key=lambda x: -x[1])[:3]
                                      if s > 0)
    row["idle_s_between_lists"] = idle
    row["others_cpu_s"] = sum(s for n, s in took.items() if s > 0) if took else None
    row["procs_new"] = ";".join(new)
    row["procs_gone"] = ";".join(gone)
    return row


def build(d):
    d = Path(d)
    steps = read_plan(d if (d / "plan.txt").is_file() else HERE)   # the plan lives beside this tool
    data = load(d)
    return [cell_row(data, *c) for c in plan_cells(steps)], data, steps


# ---------------------------------------------------------------- text
def f(v, fmt="{:.1f}", none="-"):
    return none if v is None else fmt.format(v)


def mb(v):
    return None if v is None else v / MB


def pmb(v):
    """pages -> MB"""
    return None if v is None else v * PAGE_MB


def run_glides(cells, data):
    """This run's Glide: the bench rows' glide3x_md5 (first 8), else state.txt's; and where it came from."""
    g = sorted({r["glide"] for r in cells if r["glide"]})
    if g:
        return g, "the bench rows"
    if data["state"].get("glide"):
        return [data["state"]["glide"]], "state.txt (no bench row yet)"
    return [], "nothing yet (no bench row, no state.txt)"


def header(cells, data):
    out = ["0. THE OBSERVATIONS THIS STEP FOLLOWS UP, AND WHAT THIS RUN RAN"]
    for label, src, icd, glide, lane, nums in OBSERVATIONS:
        out.append(f"  {label}: {src}")
        out.append(f"      ICD {icd}, Glide {glide}, {lane}")
        out.append(f"      {nums}")
    icds = sorted({r["icd"] for r in cells if r["icd"]})
    glides, gsrc = run_glides(cells, data)
    st = data["state"]
    out.append(f"  THIS RUN: arms A {ARMS['A']} / B {ARMS['B']} (ICDs seen on its rows: {', '.join(icds) or '-'}); Glide "
               f"{', '.join(glides) or '-'} (from {gsrc}); box state found: {st.get('state', '-')}; {THIS_LANE}")
    if not glides:
        out.append("  !!! this run's Glide is not known yet - nothing below can be set against observations 1 and 2")
    elif glides != ["d2c099dc"]:
        out.append(f"  !!! this run's Glide is {', '.join(glides)}, NOT observations 1 and 2's d2c099dc (094g): those two are "
                   "not repeated on their Glide" + (" - box state 0104 (094i 877684c2 in system32)"
                                                     if "877684c2" in glides else ""))
    else:
        out.append("  observations 1 and 2 ran on this run's Glide (d2c099dc) and lane")
    out.append("  observation 3 ran another lane (cs16:allours with 094i BESIDE the game, TSE '+ours'): this run asks the "
               "same question on plain cs16 over system32 Glide - not the same configuration")
    out.append("  B here is 4 runs (the brief's plan); observation 2's B round ran 8. Here every cell is its own round with a "
               "read set on each side, so cells are further apart than in round_cs_a1/a2 (one round, ~41-62 s a run)")
    return out


def table(cells):
    out = ["1. ONE ROW PER CELL (b>a = the last read before the cell > the first read after it; MB unless said; 'up' = "
           "the box's uptime before the cell, min; 'hard rd' and 'dpc+in' = the cell from XP's counters, no WMI)",
           f"{'#':>2} {'cell':<10} {'arm':<3} {'icd':<8} {'glide':<8} {'fps':>7} {'frames':>6} {'sec':>7} {'up':>5}  "
           f"{'avail b>a':>13} {'cache b>a':>11} {'np pool b>a':>11} {'p pool b>a':>11} {'hard rd':>7} {'dpc+in':>6} "
           f"{'cpu ms b>a':>11} {'crit ms b>a':>11} {'own ms b>a':>9} {'MHz b>a':>13} {'cfg':>4} {'reg':>4}"]
    for r in cells:
        def ba(k, scale=mb, fmt="{:.1f}"):
            return f"{f(scale(r['b_' + k]), fmt)}>{f(scale(r['a_' + k]), fmt)}"
        ms = (lambda v: None if v is None else v / 1000.0)
        di = None if None in (r["k_dpc_ms"], r["k_intr_ms"]) else r["k_dpc_ms"] + r["k_intr_ms"]
        out.append(
            f"{r['order']:>2} {r['cell']:<10} {r['arm']:<3} {(r['icd'] or '-'):<8} {(r['glide'] or '-'):<8} "
            f"{f(r['fps'], '{:.2f}'):>7} {f(r['frames'], '{:.0f}'):>6} {f(r['seconds'], '{:.2f}'):>7} "
            f"{f(None if r['b_uptime_s'] is None else r['b_uptime_s'] / 60.0, '{:.1f}'):>5}  {ba('AvailableBytes'):>13} "
            f"{ba('CacheBytes'):>11} {ba('PoolNonpagedBytes', fmt='{:.2f}'):>11} {ba('PoolPagedBytes'):>11} "
            f"{f(r['k_page_reads'], '{:.0f}'):>7} {f(di, '{:.0f}'):>6} "
            f"{f(ms(r['b_n_wall_us']), '{:.0f}')}>{f(ms(r['a_n_wall_us']), '{:.0f}'):<5} "
            f"{f(ms(r['b_c_wall_us']), '{:.0f}')}>{f(ms(r['a_c_wall_us']), '{:.0f}'):<5} "
            f"{f(ms(r['b_n_cpu_us']), '{:.0f}')}>{f(ms(r['a_n_cpu_us']), '{:.0f}'):<4} "
            f"{f(r['b_n_mhz'], '{:.0f}')}>{f(r['a_n_mhz'], '{:.0f}'):<6} "
            f"{'-' if r['cfg_changed'] is None else 'CHG' if r['cfg_changed'] else 'same':>4} "
            f"{'-' if r['reg_changed'] is None else 'CHG' if r['reg_changed'] else 'same':>4}")
    return out


def deltas(cells):
    short = {"AvailableBytes": "Avail", "CacheBytes": "Cache", "CacheBytesPeak": "CachePk", "PoolNonpagedBytes": "NPpool",
             "PoolPagedBytes": "Ppool", "CommittedBytes": "Commit", "PageReadsPersec": "PgRdOps",
             "PagesInputPersec": "PgIn", "PageWritesPersec": "PgWrOps", "PagesOutputPersec": "PgOut",
             "PageFaultsPersec": "Faults", "SystemCacheResidentBytes": "SysCache", "PoolNonpagedAllocs": "NPallocs",
             "PoolPagedAllocs": "Pallocs", "TransitionFaultsPersec": "TransFlt", "CacheFaultsPersec": "CacheFlt"}
    out = ["2. PER-CELL DELTA OF EVERY WMIC COUNTER (after.mem - before.mem2; byte counters in KB, the rest as counted;"
           " it HOLDS the AFTER set's cold WMI start - 2b has the cell without it)",
           f"{'#':>2} {'cell':<10} " + " ".join(f"{short[k]:>9}" for k in COUNTERS)]
    for r in cells:
        vals = []
        for k in COUNTERS:
            v = r[f"d_{k}"]
            vals.append(f"{f(v / 1024.0 if (v is not None and k.endswith('Bytes')) else v, '{:.0f}'):>9}")
        out.append(f"{r['order']:>2} {r['cell']:<10} " + " ".join(vals))
    return out


def kdeltas(cells):
    out = ["2b. THE CELL FROM XP'S OWN COUNTERS, NO WMI (the BEFORE set's last read -> the AFTER set's first: the round "
           "itself - its waits, the bench, the game - and nothing of either set's wmic reads; ms and counts, MB b>a)",
           f"{'#':>2} {'cell':<10} {'wall s':>6} {'busy s':>6} {'idle s':>6} {'dpc ms':>6} {'int ms':>6} {'ints':>7} "
           f"{'ctxsw k':>7} {'sysc k':>7} {'hard rd':>7} {'pg in':>7} {'faults':>8} {'trans':>7} {'dz':>7} {'pg out':>6} "
           f"{'avail b>a':>11} {'syscache b>a':>12} {'p pool b>a':>11} {'np pool b>a':>11}"]
    for r in cells:
        def ba(k, fmt="{:.1f}"):
            return f"{f(pmb(r['kb_' + k]), fmt)}>{f(pmb(r['ka_' + k]), fmt)}"
        k1 = (lambda v: None if v is None else v / 1000.0)
        out.append(
            f"{r['order']:>2} {r['cell']:<10} {f(r['k_wall_s']):>6} {f(r['k_busy_s']):>6} {f(r['k_idle_s']):>6} "
            f"{f(r['k_dpc_ms'], '{:.0f}'):>6} {f(r['k_intr_ms'], '{:.0f}'):>6} {f(r['k_intr_count'], '{:.0f}'):>7} "
            f"{f(k1(r['k_ctx_switches'])):>7} {f(k1(r['k_syscalls'])):>7} {f(r['k_page_reads'], '{:.0f}'):>7} "
            f"{f(r['k_pages_in'], '{:.0f}'):>7} {f(r['k_faults'], '{:.0f}'):>8} {f(r['k_trans_faults'], '{:.0f}'):>7} "
            f"{f(r['k_dz_faults'], '{:.0f}'):>7} {f(r['k_pages_out'], '{:.0f}'):>6} {ba('avail_pages'):>11} "
            f"{ba('syscache_res'):>12} {ba('ppool_pages'):>11} {ba('nppool_pages', '{:.2f}'):>11}")
    return out


def procs_section(cells):
    out = ["3. THE FIVE LARGEST WORKING SETS AFTER EACH CELL (MB); CPU SECONDS EACH PROCESS TOOK BETWEEN THE TWO PROCESS "
           "LISTS AROUND IT (idle = the System Idle Process); processes that STARTED in that interval (all their CPU is in"
           " it) and ones that ENDED in it (what they took is not known). hl.exe is in neither list: see 2b's busy s"]
    for r in cells:
        out.append(f"{r['order']:>2} {r['cell']:<10} ws: {r['top5_ws_after'] or '-'}")
        out.append(f"{'':>13} cpu: {r['others_cpu_top3'] or '-'}; all others {f(r['others_cpu_s'], '{:.2f}')} s, "
                   f"idle {f(r['idle_s_between_lists'], '{:.1f}')} s; started: {r['procs_new'] or '-'}; ended: "
                   f"{r['procs_gone'] or '-'}")
    return out


def trend(xs):
    """The mean change from one run to the next, or None."""
    xs = [x for x in xs if x is not None]
    return None if len(xs) < 2 else (xs[-1] - xs[0]) / (len(xs) - 1)


def observations(cells, data):
    out = ["4. OBSERVATIONS (measurements only - nothing here decides anything about a driver)"]
    cs = [r for r in cells if r["kind"] == "cs"]
    have = [r for r in cs if r["fps"] is not None]
    # blocks, with the box's uptime (F8: the climb may follow the time since the boot, not the runs)
    blocks = []
    for r in cells:
        if not blocks or blocks[-1][0] != r["block"]:
            blocks.append([r["block"], []])
        blocks[-1][1].append(r)
    for label, rs in blocks:
        fp = [r["fps"] for r in rs if r["fps"] is not None]
        line = f"  fps {label} ({rs[0]['arm']}, {len(rs)} cell(s)): " + ", ".join(f(r["fps"], "{:.1f}") for r in rs)
        if len(fp) >= 2 and max(fp) > 0:
            line += f" - first {100.0 * fp[0] / max(fp):.0f} % of the block's fastest"
        out.append(line)
        up = [None if r["b_uptime_s"] is None else r["b_uptime_s"] / 60.0 for r in rs]
        if any(u is not None for u in up):
            r_, n = pearson(up, [r["fps"] for r in rs])
            out.append(f"      uptime before each cell, min: {', '.join(f(u) for u in up)}; r(fps, uptime) in the block "
                       f"= {f(r_, '{:+.2f}')} (n {n})")
    # correlations
    out.append(f"  Pearson r across the Counter-Strike cells with an fps ({len(have)} of {len(cs)}), fps against:")
    for r in cells:
        r["k_dpcintr_ms"] = None if None in (r["k_dpc_ms"], r["k_intr_ms"]) else r["k_dpc_ms"] + r["k_intr_ms"]
    pairs = [("AvailableBytes before", "b_AvailableBytes"), ("CacheBytes before", "b_CacheBytes"),
             ("SystemCacheResidentBytes before", "b_SystemCacheResidentBytes"),
             ("PoolNonpagedBytes before", "b_PoolNonpagedBytes"), ("PoolPagedBytes before", "b_PoolPagedBytes"),
             ("CommittedBytes before", "b_CommittedBytes"),
             ("the cell's hard page reads (no WMI)", "k_page_reads"), ("the cell's pages read in (no WMI)", "k_pages_in"),
             ("the cell's page faults (no WMI)", "k_faults"), ("the cell's transition faults (no WMI)", "k_trans_faults"),
             ("the cell's hard page reads (wmic, + a WMI start)", "d_PageReadsPersec"),
             ("the cell's cache faults (wmic)", "d_CacheFaultsPersec"),
             ("the cell's DPC + interrupt ms (no WMI)", "k_dpcintr_ms"), ("the cell's CPU busy % (no WMI)", "k_busy_pct"),
             ("system cache resident before (no WMI)", "kb_syscache_res"), ("available pages before (no WMI)", "kb_avail_pages"),
             ("CPU loop wall before", "b_n_wall_us"), ("CPU loop time-critical wall before", "b_c_wall_us"),
             ("CPU loop TSC MHz before", "b_n_mhz"), ("CPU loop DPC + interrupt % before", "b_dpcintr_pct"),
             ("other processes' CPU s during the cell", "others_cpu_s"), ("uptime before", "b_uptime_s"),
             ("the bench row's mem_avail_mb", "bench_mem_avail_mb")]
    for what, k in pairs:
        r_, n = pearson([r[k] for r in have], [r["fps"] for r in have])
        out.append(f"    {what:<48} r = {f(r_, '{:+.2f}')} (n {n})")
    # pools
    seq = []
    for (step, when, read), row in data["mem"].items():
        if num(row.get("PoolNonpagedBytes")) is not None:
            seq.append((row.get("utc") or "", step, when, read, row))
    seq.sort(key=lambda x: x[0])
    if len(seq) >= 2:
        a, b = seq[0][4], seq[-1][4]

        def g(k, s=1.0, d=2):
            x, y = num(a.get(k)), num(b.get(k))
            return "-" if None in (x, y) else f"{x / s:.{d}f} -> {y / s:.{d}f} ({(y - x) / s:+.{d}f})"
        out.append(f"  pools, first read ({seq[0][1]} {seq[0][2]}) to last ({seq[-1][1]} {seq[-1][2]}): nonpaged "
                   f"{g('PoolNonpagedBytes', MB)} MB, paged {g('PoolPagedBytes', MB)} MB; allocations nonpaged "
                   f"{g('PoolNonpagedAllocs', d=0)}, paged {g('PoolPagedAllocs', d=0)}")
        out.append(f"  AvailableBytes first -> last {g('AvailableBytes', MB)} MB; CacheBytes {g('CacheBytes', MB)} MB; "
                   f"CommittedBytes {g('CommittedBytes', MB)} MB")
    else:
        out.append("  pools: fewer than two memory reads")
    kseq = sorted(((row.get("utc") or "", num(row.get("tick_ms")) or 0.0, key) for key, row in data["ctr"].items()
                   if num(row.get("nppool_pages")) is not None), key=lambda x: (x[0], x[1]))
    if len(kseq) >= 2:
        k0, k1 = kseq[0][2], kseq[-1][2]

        def gk(k, d=2):
            x, y = pmb(ctrv(data, k0, k)), pmb(ctrv(data, k1, k))
            return "-" if None in (x, y) else f"{x:.{d}f} -> {y:.{d}f} ({y - x:+.{d}f})"
        out.append(f"  the same from XP's counters, first read ({' '.join(k0)}) to last ({' '.join(k1)}): nonpaged pool "
                   f"{gk('nppool_pages')} MB, paged pool {gk('ppool_pages')} MB (resident {gk('ppool_res')}), system cache "
                   f"resident {gk('syscache_res', 1)} MB, available {gk('avail_pages', 1)} MB, free system PTEs "
                   f"{f(ctrv(data, k0, 'free_ptes'), '{:.0f}')} -> {f(ctrv(data, k1, 'free_ptes'), '{:.0f}')}")
    # CPU loop, slow against fast
    if len(have) >= 2:
        top = max(r["fps"] for r in have)
        slow = [r for r in have if r["fps"] < 0.8 * top]
        fast = [r for r in have if r["fps"] >= 0.95 * top]

        def mean(rs, k):
            v = [r[k] for r in rs if r[k] is not None]
            return statistics.fmean(v) if v else None
        for label, k, scale in (("normal-priority wall", "b_n_wall_us", 1000), ("time-critical wall", "b_c_wall_us", 1000),
                                ("own CPU (normal)", "b_n_cpu_us", 1000), ("DPC + interrupt during it, % of wall",
                                                                          "b_dpcintr_pct", 1),
                                ("other threads during it, % of wall", "b_others_pct", 1)):
            s, fa = mean(slow, k), mean(fast, k)
            ratio = f" - slow/fast {s / fa:.3f}" if s and fa else ""
            unit = " ms" if scale == 1000 else ""
            out.append(f"  CPU loop {label} before a cell: slow cells (< 80 % of {top:.1f} fps, n {len(slow)}) "
                       f"{f(None if s is None else s / scale, '{:.1f}')}{unit}, fast cells (>= 95 %, n {len(fast)}) "
                       f"{f(None if fa is None else fa / scale, '{:.1f}')}{unit}{ratio}")
    mhz = [v for r in cells for v in (r["b_n_mhz"], r["a_n_mhz"]) if v is not None]
    walls = [v / 1000 for r in cells for v in (r["b_n_wall_us"], r["a_n_wall_us"]) if v is not None]
    cwalls = [v / 1000 for r in cells for v in (r["b_c_wall_us"], r["a_c_wall_us"]) if v is not None]
    busy = [v for r in cells for v in (r["b_others_pct"], r["a_others_pct"]) if v is not None]
    busyc = [v for r in cells for v in (r["b_others_pct_crit"], r["a_others_pct_crit"]) if v is not None]
    dpi = [v for r in cells for v in (r["b_dpcintr_pct"], r["a_dpcintr_pct"]) if v is not None]
    if mhz:
        out.append(f"  CPU loop over {len(mhz)} reads: TSC {min(mhz):.1f}..{max(mhz):.1f} MHz; normal wall "
                   f"{min(walls):.1f}..{max(walls):.1f} ms (median {statistics.median(walls):.1f})"
                   + (f", time-critical {min(cwalls):.1f}..{max(cwalls):.1f} ms (median {statistics.median(cwalls):.1f})"
                      if cwalls else "")
                   + (f"; other threads ran {min(busy):+.0f}..{max(busy):+.0f} % of the normal loop's wall time" if busy else "")
                   + (f" and {min(busyc):+.0f}..{max(busyc):+.0f} % of the time-critical one's" if busyc else "")
                   + (f"; DPC + interrupt {min(dpi):.0f}..{max(dpi):.0f} %" if dpi else ""))
    qpfs = sorted({int(v) for r in cells for v in (r["b_qpf"], r["a_qpf"]) if v is not None})
    if qpfs == [QPF_ACPI]:
        out.append(f"  QueryPerformanceFrequency {QPF_ACPI} on every read: the ACPI PM timer - the loop's wall time does "
                   "not follow the CPU's clock")
    elif qpfs:
        out.append(f"  !!! QueryPerformanceFrequency {', '.join(map(str, qpfs))}: NOT the ACPI PM timer's {QPF_ACPI} - the "
                   "loop's wall time may follow the CPU's clock, so a slower CPU need not show as a longer wall")
    else:
        out.append("  QueryPerformanceFrequency: no CPU-loop read")
    names = [r["cell"] for r in cells]

    def around_step(label, before_cells, after_cells, caveat=""):
        bf = [r["fps"] for r in cells if r["cell"] in before_cells and r["fps"] is not None]
        af = [r["fps"] for r in cells if r["cell"] in after_cells and r["fps"] is not None]
        tb, ta = trend(bf), trend(af)
        out.append(f"  {label}: Counter-Strike {', '.join(f'{x:.1f}' for x in bf) or '-'} before -> "
                   f"{', '.join(f'{x:.1f}' for x in af) or '-'} after; per-run change {f(tb, '{:+.1f}')} fps over the runs "
                   f"before, {f(ta, '{:+.1f}')} over the runs after{caveat}")
    # the trim: its own reads, then its neighbours
    tb = data["mem"].get(("trim", "before", "trim"))
    ta = data["mem"].get(("trim", "after", "trim"))
    tr = data["trim"][-1] if data["trim"] else None
    if tr:
        line = (f"  trim: refused={tr.get('refused')}{' ' + tr['why'] if tr.get('why') else ''}, trimmed {tr.get('trimmed') or '-'} of "
                f"{tr.get('procs') or '-'} processes, working sets {tr.get('ws_before_kb') or '-'} -> "
                f"{tr.get('ws_after_kb') or '-'} KB")
        if tb and ta:
            pw = [num(ta.get("PageWritesPersec")), num(tb.get("PageWritesPersec"))]
            line += (f"; wmic: AvailableBytes {f(mb(num(tb.get('AvailableBytes'))))} -> {f(mb(num(ta.get('AvailableBytes'))))} MB,"
                     f" CacheBytes {f(mb(num(tb.get('CacheBytes'))))} -> {f(mb(num(ta.get('CacheBytes'))))} MB, page "
                     f"writes {f(None if None in pw else pw[0] - pw[1], '{:+.0f}')}")
        out.append(line)
        t0, t1 = ("trim", "before", "t0"), ("trim", "after", "t1")
        sp = ctr_span(data, t0, t1)
        if sp["wall_s"] is not None:
            out.append(f"      across it, XP's counters (t0 -> t1, {sp['wall_s']:.1f} s): available "
                       f"{f(pmb(ctrv(data, t0, 'avail_pages')))} -> {f(pmb(ctrv(data, t1, 'avail_pages')))} MB, modified pages "
                       f"written {f(sp['pages_out'], '{:.0f}')} (in {f(None if None in (sp['dirty_writes'], sp['mapped_writes']) else sp['dirty_writes'] + sp['mapped_writes'], '{:.0f}')} writes), "
                       f"system cache resident {f(pmb(ctrv(data, t0, 'syscache_res')))} -> {f(pmb(ctrv(data, t1, 'syscache_res')))} MB"
                       " - clean pages count as available at once, modified ones only once written")
    else:
        out.append("  trim: not run (no reads/trim.csv)")
    caveat_trim = (" - there is no control run at this point (the same pause without a trim), and the runs before it "
                   "may still be climbing by themselves: the trim's share of any change is not separable here")
    # the plan's swaps, the trim and TSE, found from the blocks
    for i in range(1, len(blocks)):
        prev, cur = blocks[i - 1], blocks[i]
        if cur[0] == "TSE":
            t = cur[1][0]
            out.append(f"  TSE {t['cell']}: {f(t['fps'], '{:.1f}')} fps; across it AvailableBytes "
                       f"{f(mb(t['b_AvailableBytes']))} -> {f(mb(t['a_AvailableBytes']))} MB, CacheBytes "
                       f"{f(mb(t['b_CacheBytes']))} -> {f(mb(t['a_CacheBytes']))} MB, system cache resident (no WMI) "
                       f"{f(pmb(t['kb_syscache_res']))} -> {f(pmb(t['ka_syscache_res']))} MB, hard page reads (no WMI) "
                       f"{f(t['k_page_reads'], '{:.0f}')}")
            continue
        if prev[0] == "TSE":
            pp = blocks[i - 2][1] if i >= 2 else []
            around_step("across TSE", [r["cell"] for r in pp[-3:]], [r["cell"] for r in cur[1][:3]])
        else:
            around_step(f"{cur[0]} ({prev[1][-1]['cell']} -> {cur[1][0]['cell']})",
                        [r["cell"] for r in prev[1][-3:]], [r["cell"] for r in cur[1][:3]],
                        caveat_trim if cur[0] == "after the trim" else "")
    # config / registry
    chg = [r["cell"] for r in cells if r["cfg_changed"]]
    reg = [r["cell"] for r in cells if r["reg_changed"]]
    known = sum(1 for r in cells if r["cfg_changed"] is not None)
    out.append(f"  cstrike\\config.cfg changed across {len(chg)} of {known} cells read: {', '.join(chg) or 'none'};"
               f" the Valve registry key across {len(reg)}: {', '.join(reg) or 'none'}")
    md5s = []
    for r in cells:
        for m in (r["cfg_md5_before"], r["cfg_md5_after"]):
            if m and (not md5s or md5s[-1][1] != m):
                md5s.append((r["cell"], m))
    if md5s:
        out.append("  config.cfg versions in order: " + ", ".join(f"{m[:8]} (from {c})" for c, m in md5s))
    files = {}
    for r in cells:
        for x in (r["files_changed"] or "").split(";"):
            if x:
                files.setdefault(x, []).append(r["cell"])
    if files:
        out.append("  other Counter-Strike files that changed across a cell: "
                   + "; ".join(f"{k} ({len(v)}x)" for k, v in sorted(files.items())))
    # other processes' CPU
    tot, started = {}, {}
    for r in cs:
        for x in (r["others_cpu_top3"] or "").split(";"):
            if ":" in x:
                n, s = x.rsplit(":", 1)
                tot[n] = tot.get(n, 0.0) + float(s)
        for x in (r["procs_new"] or "").split(";"):
            if ":" in x:
                n = x.rsplit(":", 1)[0]
                started[n] = started.get(n, 0) + 1
    if tot:
        out.append("  CPU seconds other processes took during the Counter-Strike cells (summed top-3 entries): "
                   + ", ".join(f"{n} {s:.1f}" for n, s in sorted(tot.items(), key=lambda x: -x[1])[:6]))
    if started:
        out.append("  processes that started between a cell's two process lists: "
                   + ", ".join(f"{n} ({c}x)" for n, c in sorted(started.items(), key=lambda x: (-x[1], x[0]))[:8])
                   + " (wmiprvse.exe every cell is the bench's quiesce killing WMI and the AFTER set's first read "
                   "starting it again)")
    # ICD and Glide check
    wrong = [f"{r['cell']} ran {r['icd']} (arm {r['arm']} = {ARMS.get(r['arm'])})" for r in cells if r["icd_is_arm"] is False]
    out.append("  every cell with a row ran on its arm's ICD" if not wrong else "  NOT ON ITS ARM: " + "; ".join(wrong))
    gl = sorted({r["glide"] for r in cells if r["glide"]})
    out.append(f"  Glide on the rows: {', '.join(gl) or '-'}" + (" - MORE THAN ONE" if len(gl) > 1 else ""))
    # read costs, from XP's counters read between the reads (calib) and around every set
    cal = {}
    for (step, when, read), row in data["ctr"].items():
        if step.startswith("calib_"):
            cal[read] = (step, when, read)
    if cal:
        def cost(a, b):
            if a not in cal or b not in cal:
                return "-"
            sp = ctr_span(data, cal[a], cal[b])
            return (f"{f(sp['page_reads'], '{:+.0f}')} / {f(sp['pages_in'], '{:+.0f}')} / {f(sp['faults'], '{:+.0f}')} / "
                    f"{f(None if sp['busy_s'] is None else sp['busy_s'] * 1000, '{:.0f}')} / "
                    f"{f(None if sp['wall_s'] is None else sp['wall_s'] * 1000, '{:.0f}')}")
        out.append("  what a read costs (calib: XP's counters read between reads; hard page reads / pages in / page faults /"
                   " CPU busy ms / wall ms, each with one counter read):")
        for label, a, b in (("a counter read alone", "k0", "k1"), ("a mem read, WMI running", "k1", "k2"),
                            ("killing wmiprvse.exe (the bench's quiesce)", "k2", "k3"),
                            ("a mem read that starts WMI", "k3", "k4"), ("a mem read, WMI running again", "k4", "k5"),
                            ("the process list", "k5", "k6"), ("the CPU loop", "k6", "k7"), ("the file reads", "k7", "k8")):
            out.append(f"    {label} ({a} -> {b}): {cost(a, b)}")
    sets = {"before": [], "after": []}
    first = None
    for r in cells:
        for w in ("before", "after"):
            v = r[f"{w[0]}_set_page_reads"]
            if v is not None:
                sets[w].append(v)
                if first is None and w == "before":
                    first = (r["cell"], v)
    if sets["before"] or sets["after"]:
        out.append("  a read set's own hard page reads after its CPU loop (counters: set end - loop end; two mem reads, "
                   "the process list, the file reads): BEFORE sets median "
                   f"{f(statistics.median(sets['before']) if sets['before'] else None, '{:.0f}')} (n {len(sets['before'])}),"
                   f" AFTER sets median {f(statistics.median(sets['after']) if sets['after'] else None, '{:.0f}')} "
                   f"(n {len(sets['after'])}; each starts WMI cold)"
                   + (f"; the first set after the boot ({first[0]} before) {first[1]:.0f}" if first else ""))
    return out


def missing(cells, data):
    out = []
    for r in cells:
        miss = []
        if r["fps"] is None:
            miss.append("no bench row" + (f" (round stopped: {r['round_stopped']})" if r["round_stopped"] else ""))
        for w, rd in (("before", "mem2"), ("after", "mem")):
            if (r["cell"], w, rd) not in data["mem"] or memv(data, r["cell"], w, rd, "AvailableBytes") is None:
                miss.append(f"{w} memory read")
        for w in ("before", "after"):
            if cpuv(data, r["cell"], w, "n_wall_us") is None:
                miss.append(f"{w} CPU loop")
            if (r["cell"], w) not in data["files"]:
                miss.append(f"{w} file reads")
        for w, rd in (("before", "ctr"), ("after", "cpu0")):
            if ctrv(data, (r["cell"], w, rd), "qpc") is None:
                miss.append(f"{w} counters ({rd})")
        if miss:
            out.append(f"  {r['cell']}: " + ", ".join(miss))
    return out


CSV_SKIP = ("block",)


def write_csv(cells, path):
    keys = [k for k in cells[0].keys() if k not in CSV_SKIP] if cells else []
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for r in cells:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in keys})


def report(d, csv_path=None):
    cells, data, steps = build(d)
    lines = [f"cswarm summary - {Path(d).resolve()}",
             f"{sum(1 for r in cells if r['fps'] is not None)} of {len(cells)} cells have a bench row; "
             f"{len(data['mem'])} memory reads, {len(data['cpu'])} CPU-loop reads, {len(data['ctr'])} counter reads, "
             f"{len(data['procs'])} process lists, {len(data['files'])} file-read sets", ""]
    lines += header(cells, data) + [""] + table(cells) + [""] + deltas(cells) + [""] + kdeltas(cells) + [""] + \
        procs_section(cells) + [""] + observations(cells, data)
    m = missing(cells, data)
    lines += ["", "MISSING (" + str(len(m)) + " cell(s) with a gap)"] + (m or ["  nothing"])
    if csv_path:
        write_csv(cells, csv_path)
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- selftest
class _K:
    """Synthetic cpuloop counters: cumulative values, written as ctr.csv rows."""

    def __init__(self, reads):
        self.reads = reads
        self.v = {k: 0 for k in cswbox.CTR_KEYS if k not in ("qpf", "sppi", "spi", "spi_len", "spi_status", "ncpu")}
        self.v.update(qpc=10 ** 9, tick_ms=600000, avail_pages=33000, syscache_res=10000, ppool_pages=5000,
                      nppool_pages=2000, ppool_res=3000, free_ptes=60000, commit_pages=40000)

    def add(self, **inc):
        for k, x in inc.items():
            if k == "secs":
                self.v["qpc"] += int(x * QPF_ACPI)
                self.v["tick_ms"] += int(x * 1000)
            else:
                self.v[k] += x

    def set(self, **val):
        self.v.update(val)

    def read(self, step, when, read, at="only"):
        row = dict(self.v, step=step, when=when, read=read, at=at, qpf=QPF_ACPI, sppi=1, ncpu=1, spi=1, spi_len=312,
                   utc=f"2026-12-23T12:00:00Z", host_s=0.5)
        cswbox.write_row(self.reads / "ctr.csv", cswbox.CTR_FIELDS, row)


def _synth(d, partial=False, glide="d2c099dc"):
    """A plan, cells files, bench rows and reads with known numbers: fps = 40 + AvailableMB - 130; the
    cell's hard page reads (counters) = 200 - 2 x order; every BEFORE set costs 5 hard page reads after its
    CPU loop, every AFTER set 40."""
    import shutil
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    for name in ("plan.txt", "cells_cs.json", "cells_tse.json"):
        shutil.copy(HERE / name, d / name)
    (d / "state.txt").write_text(f"state=0100 glide={glide} icd=aa5b20e2\n")
    steps = read_plan(d)
    cells = plan_cells(steps)
    hdr = cswbox.MEM_FIELDS
    reads = d / "reads"
    reads.mkdir(parents=True, exist_ok=True)
    K = _K(reads)
    t = 0
    for order, cell, arm, kind, block in cells:
        if partial and order > 20:
            break
        avail = 130 + order * 2                         # MB, before the cell
        fps = 40.0 + (avail - 130) * 1.0 if kind == "cs" else 49.5
        icd = ARMS[arm] + "0" * 24
        rd = d / f"round_{cell}" / cell
        rd.mkdir(parents=True, exist_ok=True)
        with open(rd / "results.csv", "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["stamp", "title", "avg_fps", "frames", "seconds", "glide3x_md5", "icd_md5", "mem_avail_mb", "status", "notes"])
            w.writerow(["2026-12-23T12:00:00Z", "x", f"{fps:.3f}", 1045, f"{1045 / fps:.3f}", glide + "0" * 24, icd,
                        avail, "ok", ""])
        (d / f"round_{cell}" / "round.json").write_text(json.dumps({"cells": [{"name": cell, "fps": fps, "seconds": 45.0}]}))
        for when, reads_ in (("before", ("mem", "mem2")), ("after", ("mem", "mem2"))):
            if partial and order == 5 and when == "after":
                continue                                    # a lost read set
            # the set: CPU loop (counters at its start and end), then the reads, then one counter read
            K.add(secs=2)
            K.read(cell, when, "cpu0", "start")
            K.add(secs=1, page_reads=1, cpu_kern=200000, cpu_user=9800000, cpu_idle=0, faults=30)
            K.read(cell, when, "cpu1", "end")
            for rdn in reads_:
                t += 1
                a = avail if when == "before" else avail - 3
                row = {"utc": f"2026-12-23T12:{t // 60:02d}:{t % 60:02d}Z", "step": cell, "when": when, "read": rdn,
                       "host_s": 0.5, "query": "full"}
                for i, k in enumerate(COUNTERS):
                    row[k] = 1000 * t + i
                row.update(AvailableBytes=int(a * MB), CacheBytes=int((60 + order) * MB),
                           PoolNonpagedBytes=int((8 + order * 0.01) * MB), PoolPagedBytes=int(20 * MB),
                           PageReadsPersec=t * 10, PoolNonpagedAllocs=50000 + order * 7)
                cswbox.write_row(reads / "mem.csv", hdr, row)
            K.add(secs=5, page_reads=5 if when == "before" else 40, faults=900, cpu_kern=20000000, cpu_user=10000000,
                  cpu_idle=10000000)
            K.read(cell, when, "ctr")
            if when == "before":
                # the cell itself: the round, the bench, the game
                K.add(secs=45, page_reads=(200 - 2 * order) if kind == "cs" else 300, pages_in=800 - 8 * order,
                      faults=50000, trans_faults=9000, dz_faults=7000, cpu_kern=150000000, cpu_user=250000000,
                      cpu_idle=50000000, cpu_dpc=2000000, cpu_intr=1500000, intr_count=45000, ctx_switches=90000,
                      syscalls=2000000, dirty_pages_out=12, mapped_pages_out=3)
                K.set(avail_pages=int(avail * 256) - 768, syscache_res=10000 + 100 * order)
            cswbox.write_row(reads / "cpu.csv", cswbox.CPU_FIELDS, {
                "step": cell, "when": when, "qpf": QPF_ACPI,
                "n_wall_us": 400000 + (2 * (130 - avail) + 300) * 1000 if kind == "cs" else 400000,
                "c_wall_us": 399000, "n_cpu_us": 390000, "n_tsc": 800000000, "n_mhz": 2000.0, "n_idle_us": 1000,
                "n_kern_us": 21000, "n_user_us": 380000, "n_dpc_us": 2000, "n_intr_us": 3000, "same": 1})
            cswbox.write_row(reads / "sys.csv", cswbox.SYS_FIELDS, {"step": cell, "when": when, "avail_mb": avail,
                                                                    "uptime_s": 90 * order + (0 if when == "before" else 60)})
            plist = [("0", "System Idle Process", 16384, 10 ** 7 * t), ("4", "System", 200000, 50),
                     ("1500", "retro_agent.exe", 9 * MB, 10 ** 6 * t), ("800", "explorer.exe", 12 * MB, 10),
                     ("900", "svchost.exe", 15 * MB, 100), ("950", "winlogon.exe", 3 * MB, 7),
                     ("990", "csrss.exe", 4 * MB, 5)]
            # WMI: the BEFORE set's provider is killed by the bench's quiesce, the AFTER set starts a new one
            plist.append((str(1000 + order), "wmiprvse.exe", 5 * MB, 3000000) if when == "before" else
                         (str(2000 + order), "wmiprvse.exe", 5 * MB, 5000000))
            for pid, name, ws, kt in plist:
                cswbox.write_row(reads / "procs.csv", cswbox.PROC_COLS, {
                    "step": cell, "when": when, "pid": pid, "name": name, "ws": int(ws), "kernel_100ns": kt,
                    "user_100ns": 0})
            cfg = "c" * 32
            if cell == "cs11" and when == "after":
                cfg = "d" * 32                              # B's first run rewrote config.cfg
            if order > 11:
                cfg = "d" * 32
            cswbox.write_row(reads / "files.csv", cswbox.FILE_FIELDS, {
                "step": cell, "when": when, "config_md5": cfg, "reg_md5": "e" * 32,
                "changed": json.dumps([r"C:\Games\CounterStrike16\cstrike\config.cfg:changed",
                                       r"C:\Games\CounterStrike16\qconsole.log:changed"] if when == "after" else [])})
        if cell == "cs20" and not partial:
            for when in ("before", "after"):
                cswbox.write_row(reads / "mem.csv", hdr, {"step": "trim", "when": when, "read": "trim",
                                                         "AvailableBytes": int((120 if when == "before" else 170) * MB),
                                                         "CacheBytes": int(80 * MB), "PageWritesPersec": 5 if when == "before" else 9})
            K.set(avail_pages=120 * 256)
            K.read("trim", "before", "t0")
            K.add(secs=3, dirty_pages_out=500, dirty_writes=10)
            K.set(avail_pages=170 * 256)
            K.read("trim", "after", "t1")
            cswbox.write_row(reads / "trim.csv", cswbox.TRIM_FIELDS, {"step": "trim", "refused": 0, "trimmed": 18,
                                                                      "procs": 24, "ws_before_kb": 60000,
                                                                      "ws_after_kb": 4000})
    if not partial:
        for i, rdn in enumerate(("c1", "c2", "c3")):
            cswbox.write_row(reads / "mem.csv", hdr, {"utc": "2026-12-23T13:59:59Z", "step": "calib_end", "when": "calib",
                                                     "read": rdn, "PageReadsPersec": 100 + i,
                                                     "PageFaultsPersec": 1000 + 50 * i, "AvailableBytes": int(170 * MB)})
        for rdn, inc in (("k0", 0), ("k1", 0), ("k2", 3), ("k3", 2), ("k4", 24), ("k5", 4), ("k6", 6), ("k7", 1),
                         ("k8", 9)):
            K.add(secs=1, page_reads=inc)
            K.read("calib_end", "calib", rdn)
    return d


def selftest():
    import tempfile
    bad = []

    def check(c, what):
        if not c:
            bad.append(what)
    probs = check_plan(HERE)
    check(probs == [], f"check_plan on this folder: {probs}")

    def line(txt, has):
        got = [ln for ln in txt.splitlines() if has in ln]
        return got[0] if got else ""
    with tempfile.TemporaryDirectory() as t:
        d = _synth(Path(t) / "whole")
        txt = report(d, Path(t) / "whole.csv")
        cells, data, steps = build(d)
        check(len(cells) == 28 and sum(1 for r in cells if r["kind"] == "tse") == 1, f"28 cells, one TSE: {len(cells)}")
        check([r["block"] for r in cells][:11] == ["after the reboot"] * 10 + ["after the swap to B"], "blocks 1-2")
        check(cells[23]["block"] == "TSE" and cells[24]["block"] == "after TSE" and cells[20]["block"] == "after the trim",
              f"blocks: {[r['block'] for r in cells[19:26]]}")
        check(all(r["icd_is_arm"] for r in cells), "every synthetic cell on its arm")
        r1 = cells[0]
        check(abs(r1["d_AvailableBytes"] - (-3 * MB)) < 1, f"Avail delta {r1['d_AvailableBytes']}")
        check(r1["d_PageReadsPersec"] == 10, f"page read delta {r1['d_PageReadsPersec']} (mem2 before -> mem after = 1 read)")
        # the cell from the counters (no WMI): exactly what the cell added, none of either set's reads
        check(r1["k_page_reads"] == 198 and abs(r1["k_wall_s"] - 47.0) < 1e-3 and r1["k_pages_in"] == 792,
              f"counter deltas: {r1['k_page_reads']} {r1['k_wall_s']} {r1['k_pages_in']}")
        check(abs(r1["k_busy_s"] - 35.0) < 1e-6 and abs(r1["k_dpc_ms"] - 200.0) < 1e-6 and abs(r1["k_intr_ms"] - 150.0) < 1e-6
              and r1["k_pages_out"] == 15 and r1["k_intr_count"] == 45000, f"counter cpu: {r1['k_busy_s']} {r1['k_dpc_ms']}")
        check(r1["b_set_page_reads"] == 5 and r1["a_set_page_reads"] == 40, "set costs")
        check(r1["top5_ws_after"].startswith("svchost.exe:15.0;explorer.exe:12.0;retro_agent.exe:9.0"), r1["top5_ws_after"])
        check(r1["others_cpu_top3"].startswith("wmiprvse.exe:0.50;retro_agent.exe:0.20"), f"others: {r1['others_cpu_top3']}")
        check(r1["procs_new"] == "wmiprvse.exe:0.50" and r1["procs_gone"] == "wmiprvse.exe",
              f"started/ended: {r1['procs_new']} / {r1['procs_gone']}")
        check(cells[10]["cfg_changed"] is True and cells[11]["cfg_changed"] is False and r1["cfg_changed"] is False,
              "config change found on cs11 only")
        check("r = +1.00" in line(txt, "AvailableBytes before"), "r(fps, avail) = +1")
        check("r = -1.00" in line(txt, "CPU loop wall before"), "r(fps, cpu wall) = -1")
        check("r = -1.00" in line(txt, "the cell's hard page reads (no WMI)"), "r(fps, counter page reads) = -1")
        check("r(fps, uptime) in the block = +1.00 (n 10)" in txt, "uptime within the first block")
        check(" up " in line(txt, "avail b>a") and "  1.5  " in line(txt, " cs01_warm "), "the uptime column")
        check("trimmed 18 of 24" in txt and "AvailableBytes 120.0 -> 170.0" in txt, "trim line")
        check("available 120.0 -> 170.0 MB, modified pages written 500 (in 10 writes)" in txt, "trim counters line")
        check("per-run change +2.0 fps over the runs before, +2.0 over the runs after - there is no control run" in
              line(txt, "after the trim (cs20 -> cs21)"), f"trim neighbours: {line(txt, 'after the trim (cs20')}")
        check(abs(r1["b_others_pct"] - 100.0 * ((21000 + 380000 - 1000) - 390000 - 5000) / 696000) < 1e-6,
              f"others share {r1['b_others_pct']}")
        check(abs(r1["b_dpcintr_pct"] - 100.0 * 5000 / 696000) < 1e-6, f"dpc+intr share {r1['b_dpcintr_pct']}")
        check("across TSE: Counter-Strike" in txt and "TSE tse1_warm: 49.5 fps" in txt, "TSE lines")
        check("after the swap to B (cs10 -> cs11)" in txt, "swap line")
        check("config.cfg changed across 1 of 28" in txt and "cs11" in txt, "config line")
        check("config.cfg:changed" not in txt or "qconsole.log" not in txt.split("other Counter-Strike files")[1],
              "the bench's own qconsole.log is not reported as a changed file")
        check("a mem read that starts WMI (k3 -> k4): +24 / " in txt and "a counter read alone (k0 -> k1): +0 / " in txt,
              "calib lines")
        check("BEFORE sets median 5 (n 28), AFTER sets median 40 (n 28" in txt and
              "the first set after the boot (cs01_warm before) 5" in txt, "set cost line")
        check(f"QueryPerformanceFrequency {QPF_ACPI} on every read" in txt, "qpf line")
        check("observations 1 and 2 ran on this run's Glide (d2c099dc)" in txt and "observation 3 ran another lane" in txt,
              "the header")
        check("wmiprvse.exe (27x)" in txt, "WMI restarts counted (Counter-Strike cells)")
        check("Glide on the rows: d2c099dc" in txt and "MORE THAN ONE" not in txt, "Glide line")
        check("MISSING (0 cell(s) with a gap)" in txt, "nothing missing in the whole set")
        rows_ = list(csv.DictReader(open(Path(t) / "whole.csv")))
        check(len(rows_) == 28 and "d_CacheFaultsPersec" in rows_[0] and "k_page_reads" in rows_[0]
              and rows_[0]["cell"] == "cs01_warm", "csv")
        # a 0104 run: the Glide differs from observations 1 and 2
        d4 = _synth(Path(t) / "s0104", glide="877684c2")
        txt4 = report(d4)
        check("!!! this run's Glide is 877684c2, NOT observations 1 and 2's d2c099dc" in txt4 and "box state 0104" in txt4,
              "0104 flagged")
        # a qpf that is not the ACPI timer
        cpu = (d4 / "reads" / "cpu.csv")
        cpu.write_text(cpu.read_text().replace(f",{QPF_ACPI},", ",10000000,", 1))
        check("!!! QueryPerformanceFrequency 3579545, 10000000: NOT the ACPI PM timer" in report(d4), "qpf flagged")
        # partial: 20 cells, one lost after-set, no trim, no calib
        dp = _synth(Path(t) / "part", partial=True)
        txt2 = report(dp)
        check("20 of 28 cells have a bench row" in txt2, "partial count")
        check("cs05: after memory read, after CPU loop, after file reads, after counters (cpu0)" in txt2,
              "partial: the lost read set is named")
        check("trim: not run" in txt2 and "cs27: no bench row" in txt2, "partial: trim and later cells")
        # a cell on the wrong ICD
        res = dp / "round_cs03" / "cs03" / "results.csv"
        res.write_text(res.read_text().replace(ARMS["A"], ARMS["B"]))
        check("NOT ON ITS ARM: cs03 ran 8b5f1da7" in report(dp), "wrong ICD reported")
        # an empty folder (plan only)
        de = Path(t) / "empty"
        de.mkdir()
        for name in ("plan.txt", "cells_cs.json", "cells_tse.json"):
            (de / name).write_text((HERE / name).read_text())
        txte = report(de)
        check("0 of 28 cells have a bench row" in txte and "this run's Glide is not known yet" in txte,
              "an empty step folder still reports")
        # the plan check catches a changed plan
        (de / "plan.txt").write_text((HERE / "plan.txt").read_text().replace("cell cs11 B", "cell cs11 A"))
        check(check_plan(de), "check_plan must catch an arm change")
        (de / "plan.txt").write_text((HERE / "plan.txt").read_text().replace("trim\n", ""))
        check(check_plan(de), "check_plan must catch a missing trim")
        cj = json.loads((HERE / "cells_tse.json").read_text())
        cj[0][4] = ["--env", "RETROGL_PROF=C:\\x.txt"]
        (de / "plan.txt").write_text((HERE / "plan.txt").read_text())
        (de / "cells_tse.json").write_text(json.dumps(cj))
        check(check_plan(de), "check_plan must refuse a TSE cell that sets the ICD's profiler")
    r_, n = pearson([1, 2, 3, None], [2, 4, 6, 8])
    check(abs(r_ - 1.0) < 1e-9 and n == 3, "pearson")
    check(pearson([1, 1, 1], [1, 2, 3])[0] is None, "pearson: no variance")
    check(trend([10.0, 12.0, 16.0]) == 3.0 and trend([5.0]) is None, "trend")
    # a pid reused between the two lists is a new process, not a negative time
    dd = {"procs": {("x", "before"): [{"pid": "7", "name": "a.exe", "kernel_100ns": "900", "user_100ns": "0"}],
                    ("x", "after"): [{"pid": "7", "name": "a.exe", "kernel_100ns": "100", "user_100ns": "0"}]}}
    took, idle, new, gone = proc_cpu(dd, "x")
    check(new == ["a.exe:0.00"] and gone == ["a.exe"] and took == {"a.exe": 1e-5}, f"pid reuse: {took} {new} {gone}")
    for b in bad:
        print(f"SELFTEST FAIL: {b}")
    print("SELFTEST ok: plan check, the observations header (0100 and 0104), blocks with uptime, wmic and counter "
          "deltas, set and calib costs, working sets, CPU per process with started/ended ones, config changes, "
          "correlations, qpf, trim/TSE/swap lines with their trends, partial and empty sets, the CSV" if not bad
          else "SELFTEST FAILED")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir", nargs="?", default=str(HERE))
    ap.add_argument("--csv")
    ap.add_argument("--check-plan", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.check_plan:
        probs = check_plan(a.dir)
        for p in probs:
            print(f"!!! {p}")
        cells = plan_cells(read_plan(a.dir)) if not probs else []
        print(f"plan: {'OK' if not probs else 'NOT the brief'}"
              + (f" - {len(cells)} cells ({sum(1 for c in cells if c[3] == 'cs')} Counter-Strike, "
                 f"{sum(1 for c in cells if c[3] == 'tse')} TSE)" if cells else ""))
        return 1 if probs else 0
    try:
        sys.stdout.write(report(a.dir, a.csv))
    except OSError as e:
        print(f"!!! {a.dir}: {e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
