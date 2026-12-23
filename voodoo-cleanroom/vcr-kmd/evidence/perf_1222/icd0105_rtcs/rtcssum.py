#!/usr/bin/env python3
r"""rtcssum.py - the icd0105_rtcs step's summary (clean-room lane, V5 6000 on vcr-kmd, written 2026-12-22).

    rtcssum.py [<step dir>] [--d3redo <its summary.txt>]   writes <step dir>/summary.txt and prints it
    rtcssum.py --plan [<step dir>]                          the cells files against the plan; reads nothing else

GOAL A - the two verdicts the ICD 0.1.105 gate could not give (speed cs, speed rt16) - is judged by the
gate's OWN gatesum.py (../../perf_1221/icd0105/gatesum.py), loaded as a module and called, never copied:
gatesum's functions take no list of rounds - cells(), speed() (its Counter-Strike "still warming up"
check), icd_rounds() and plan_problems() read the module globals ROUNDS, PLAN and PLAN_PROOF - so this
script rebinds those three to this step's six rounds and plan, and calls gatesum's cells, speed,
cells_criterion, icd_rounds, box_restored and plan_problems. Every threshold (CS_CLIMB 3 %, SPREAD_MAX
cs 3 % and rt16 2 %, RT_GAME_SPREAD_MAX 5 %, PASS when 0.1.105 is no slower than the noise allows) and
the RtCW demo-body method (../../perf_1221/rtmodes) are gatesum's.

THE FULL 0.1.105 VERDICT (the line "== ICD 0.1.105 FULL VERDICT") is PASS only when
  - ../icd0105_d3redo/summary.txt holds 16 required criteria, of which the 14 other than speed rt16 and
    speed cs are PASS, and
  - speed cs and speed rt16 here are PASS, and
  - this step's own "cells" and "icd log, timed rounds" are PASS (the runs were on the arm's ICD and on
    094i): the gate requires the same two of its own runs, and
  - no goal-A close was FORCE-killed, could not be killed, or (RtCW: no cleanup line on a measured run) had
    its taskkill time out: goal A is judged in a boot free of forced kills.

GOAL B - the DIAGNOSIS of Counter-Strike's slowdown - is this script's own, and says what the data shows
and never why: per boot, CS fps before and after one Serious Sam TSE run, whether that run was
FORCE-killed (v56k_bench's own line, "... was FORCE-killed"; "hung-unkillable" when it could not even be
killed), and what differs between the read-only snapshots (snap.py) around it. The thresholds are the
diagnosis's own, NOT gatesum's:
  REPRODUCED      the best of the post-TSE runs more than 10 % below the best timed run before the TSE
  NOT REPRODUCED  within gatesum's CS spread ceiling (3 %) of it
  UNCLEAR         between the two, or the pre-TSE runs themselves more than 10 % below this step's fastest
                  goal-A 0.1.105 run (the boot was not in the fast regime before the TSE)
  NO DATA         no timed run before the TSE, or fewer than 3 runs after it
Each boot starts with its own safe-reboot (b1_pre's, b2_pre's), so the two differ only in the TSE cell's
FX_GLIDE_STATS. Boot 2 is the control: its TSE run has 60 s to exit (FX_GLIDE_STATS set, which nothing in
this stack reads); if it was forced anyway, or did not run, the control is VOID; if boot 1's run was not
force-killed either, there is NO CONTRAST to draw.

Exit status: 0 when the full verdict is PASS (--plan: when the cells files are as planned), else 1.
"""
import argparse
import collections
import csv
import importlib.util
import io
import json
import re
import statistics
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True               # nothing lands in the gate's folder or the rtmodes folder
HERE = Path(__file__).resolve().parent
EVID = HERE.parents[1]                       # vcr-kmd/evidence
GATE = EVID / "perf_1221" / "icd0105"
D3REDO = EVID / "perf_1222" / "icd0105_d3redo" / "summary.txt"

# goal A: round -> the arm whose DLL it runs (as gatesum.ROUNDS); r o r by round, CS first, then RtCW
GOAL_A = (("sys_105a", "r"), ("sys_104", "o"), ("sys_105b", "r"),
          ("rt_105a", "r"), ("rt_104", "o"), ("rt_105b", "r"))
PLAN_A = {("cs", "r"): 4, ("cs", "o"): 4, ("rt16", "r"): 4, ("rt16", "o"): 4}
# the gate's RtCW cells, entry for entry (this step's rt_* <- the gate's main_*)
RT_FROM_GATE = {"rt_105a": "main_105a", "rt_104": "main_104", "rt_105b": "main_105b"}
DECIDE = ("speed rt16", "speed cs")          # the two this step decides (gatesum's criterion names)
CHECKS = ("cells", "icd log")                # this step's own, which the full verdict also needs
# goal B: round -> (boot, phase)
GOAL_B = (("b1_pre", 1, "pre"), ("b1_tse", 1, "tse"), ("b1_post", 1, "post"),
          ("b2_pre", 2, "pre"), ("b2_tse", 2, "tse"), ("b2_post", 2, "post"))
WARMS = ["cs_warm"] + [f"cs_warm{i}" for i in range(2, 6)]
B_NAMES = {"pre": WARMS + ["cs_pre1", "cs_pre2", "cs_pre3"],
           "post": ["cs_post1_warm", "cs_post2", "cs_post3", "cs_post4", "cs_post5"]}
TSE_NAME = {1: "tse_b1_warm", 2: "tse_b2_warm"}
STATS_ENV = r"FX_GLIDE_STATS=C:\RETRO_AGENT\cr\rtcs_b2_tse.gstats"
TSE_EXTRA = {1: [], 2: ["--env", STATS_ENV]}
# the snapshots, in the order taken: (tag, what it follows). No S0: b1_pre's safe-reboot would leave it in
# goal A's boot, which the ring windows cannot compare
SNAPS = {1: (("S0T", "b1_pre"), ("S1", "the TSE run"), ("S2", "b1_post")),
         2: (("C0T", "b2_pre"), ("C1", "the TSE run"), ("C2", "b2_post"))}
REPRO, MIN_POST = 0.10, 3
FORCED = "FORCE-killed"                      # v56k_bench run_one: "... was FORCE-killed" (never bare FORCE:
UNKILLABLE = "hung-unkillable"               # every cell log carries FX_GL_FORCE_16BPP_TEXTURES)
# v56k_bench titles of this step's cells whose cleanup step ALWAYS logs a line ("cleanup: ..." or "!! CLEANUP
# FAILED"): run_one skips it only when its taskkill timed out (unkillable), so a measured cell of one of these
# with no such line had its close time out. Counter-Strike (cs16) has no cleanup step: there that leaves no
# trace. Pinned against v56k_bench by test_close_of_cleanup_titles_are_the_benchs
CLEANUP_TIDS = ("rtcw", "serioussam", "serioussam2")
NOT_CLEAN = ("forced", "unkillable", "kill-timeout")
LEVEL = {0: "ERROR", 1: "WARN", 2: "INFO", 3: "DEBUG", 4: "TRACE"}
OWN_LINE = re.compile(r"^FIFO (?:query|request) @6:|core clock at first request")
INFO_KEYS = ("cur", "cur_mode", "exclusive_pid", "hwc_requests", "dd_mode", "glide_chips", "sli_active",
             "sli_chips", "sli_result", "flags", "boot_attempts", "boot_good", "clock_6k_hz", "nmodes",
             "log_next_seq")
FIFO_KEYS = ("answer", "result", "on_before", "owners", "owner_pid", "forgotten", "resets", "fails", "refusals",
             "slots")
CLOCK_KEYS = ("result", "boot_khz", "cur_khz", "glide_pid", "chips")
# snap.py's typeperf item (perf.json), in its PERF_COUNTERS order (pinned by a test)
PERF_KEYS = ("cpu_pct", "privileged_pct", "interrupt_pct", "dpc_pct", "interrupts_per_s", "cache_mb",
             "pool_nonpaged_mb")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def gatesum():
    """the gate's gatesum.py, bound to this step's rounds and plan (the only globals it reads them from)"""
    gs = load("icd0105_gatesum", GATE / "gatesum.py")
    gs.ROUNDS = GOAL_A
    gs.PLAN = dict(PLAN_A)
    gs.PLAN_PROOF = {}
    return gs


# ---- the plan --------------------------------------------------------------------------------------

def read_cells(root, rnd):
    try:
        return json.loads((root / f"cells_{rnd}.json").read_text())
    except (OSError, ValueError):
        return None


def plan_problems(gs, root):
    """gatesum's plan check on goal A, then this step's own: the RtCW cells are the gate's, entry for
    entry; the CS rounds hold Counter-Strike only; goal B's cells are as planned"""
    probs = gs.plan_problems(root)
    for rnd, dll in GOAL_A:
        cells = read_cells(root, rnd) or []
        if rnd.startswith("sys_") and any(c[1] != gs.LANE["cs"][0] for c in cells):
            probs.append(f"{rnd}: a cell that is not Counter-Strike (goal A runs nothing killable before it ends)")
        if rnd in RT_FROM_GATE:
            gate = [c for c in (read_cells(GATE, RT_FROM_GATE[rnd]) or []) if c[0].startswith("rt16_")]
            if cells != gate:
                probs.append(f"{rnd}: its cells are not the gate's {RT_FROM_GATE[rnd]} RtCW cells, entry for entry")
    cs, tse = gs.LANE["cs"], gs.LANE["tse"]
    for rnd, boot, phase in GOAL_B:
        cells = read_cells(root, rnd)
        if cells is None:
            probs.append(f"cells_{rnd}.json: unreadable")
            continue
        if phase == "tse":
            want = [[TSE_NAME[boot], tse[0], tse[1], tse[2], TSE_EXTRA[boot]]]
        else:
            want = [[n, cs[0], cs[1], cs[2], []] for n in B_NAMES[phase]]
        if cells != want:
            probs.append(f"{rnd}: its cells are not the plan's ({', '.join(c[0] for c in cells)})")
    return probs


# ---- goal A -----------------------------------------------------------------------------------------

def d3redo_rows(path):
    """(rows, problem): the required criteria of the d3redo summary as (verdict, text)"""
    try:
        text = Path(path).read_text("latin-1", "replace")
    except OSError as e:
        return [], f"{path} unreadable ({e.__class__.__name__})"
    rows = []
    for line in text.splitlines():
        m = re.match(r"^(PASS|FAIL|NO VERDICT) +(\S.*)$", line)
        if m and not line.rstrip().endswith("[does not decide the gate]"):
            rows.append((m.group(1), m.group(2)))
    return rows, ""


def full_verdict(gs, crit, d3path, forced_a=()):
    """the one line: the d3redo's 14 PASS plus this step's speed cs and speed rt16 - and no goal-A close that
    was not clean (forced_a: forced_in over goal A)"""
    rows, prob = d3redo_rows(d3path)
    why = [prob] if prob else []
    kept = [(v, t) for v, t in rows if not t.startswith(DECIDE)]
    swapped = [t.split(":")[0] for v, t in rows if t.startswith(DECIDE)]
    if not prob:
        if len(rows) != 16 or len(swapped) != 2:
            why.append(f"the d3redo summary holds {len(rows)} required criteria ({len(swapped)} of them speed cs "
                       f"/ speed rt16), not the gate's 16")
        bad = [t.split(":")[0] for v, t in kept if v != gs.PASS]
        if bad:
            why.append("not PASS in the d3redo summary: " + "; ".join(bad))
    here = {}
    for v, t, _ in crit:
        for k in DECIDE + CHECKS:
            if t.startswith(k):
                here[k] = (v, t.split(":")[0])
    for k in DECIDE + CHECKS:
        v = here.get(k, (gs.NOV, k))[0]
        if v != gs.PASS:
            why.append(f"{here.get(k, (None, k))[1]} here: {v}")
    if forced_a:
        why.append("a goal-A close was not clean (" + ", ".join(f"{r}/{n} {w}" for r, n, w in forced_a)
                   + "): goal A is judged only in a boot free of forced kills")
    n_ok = sum(v == gs.PASS for v, _ in kept) + sum(here.get(k, ("",))[0] == gs.PASS for k in DECIDE)
    if not why:
        return True, (f"== ICD 0.1.105 FULL VERDICT: PASS - {n_ok} of 16 required criteria: the {len(kept)} PASS "
                      f"of ../icd0105_d3redo/summary.txt, and speed cs and speed rt16 PASS here (this step's "
                      f"cells and icd log PASS)")
    return False, ("== ICD 0.1.105 FULL VERDICT: NOT PASSED - " + "; ".join(why))


def goal_a(gs, root, out, notes):
    try:
        rtm = gs.load_module("analyse_rtmodes", EVID / "perf_1221" / "rtmodes" / "analyse_rtmodes.py")
    except (OSError, ImportError, AttributeError):
        rtm = None
    cs = gs.cells(root, rtm)
    out += ["== goal A: the cells, in the order they ran (gatesum.py's reading)",
            f"{'round':<11s} {'cell':<12s} {'arm':<3s} {'fps':>10s} {'how':<13s} {'icd':<8s} {'glide':<8s} "
            f"{'tag':<8s} problems"]
    for c in cs:
        fps = f"{c['fps']:.4f}" if c["fps"] is not None else "-"
        out.append(f"{c['round']:<11s} {c['name']:<12s} {c['arm'] or '-':<3s} {fps:>10s} {c['how']:<13s} "
                   f"{(c.get('icd') or '-')[:8]:<8s} {(c.get('glide') or '-')[:8]:<8s} {c.get('tag') or '-':<8s} "
                   f"{'; '.join(c['problems'])}")
    rt = gs.timed(cs, "rt16")
    if rt:
        out += ["", "== RtCW: the game's fps and the demo body's (419 frames from the frame records)"]
        for c in rt:
            g, b = c["fps"], c.get("body")
            out.append(f"{c['name']:<10s} game {g if g is not None else float('nan'):8.2f}  "
                       + ((f"body {b:8.2f}" + (f"  ({c['body_why']})" if c.get("body_why") else ""))
                          if b else f"body - ({c.get('body_why')})"))
    label = dict(gs.GROUPS)
    crit = []
    for g in ("cs", "rt16"):
        v, t = gs.speed(cs, g, label[g], notes)
        crit.append((v, t, []))
    crit.append(gs.cells_criterion(cs))
    crit.append(gs.icd_rounds(root, cs, notes))
    return cs, crit


def forced_in(root, rounds):
    """[(round, cell, what)] for every cell of these rounds whose close was NOT clean: forced, unkillable, or
    kill-timeout (a CLEANUP_TIDS title only - a Counter-Strike cell whose taskkill timed out leaves no trace
    on a measured row)"""
    hits = []
    for rnd in rounds:
        rd = root / f"round_{rnd}"
        for cell in read_cells(root, rnd) or []:
            what = close_of(rd, cell[0], cleanup=str(cell[1]).split(":")[0] in CLEANUP_TIDS)
            if what in NOT_CLEAN:
                hits.append((rnd, cell[0], what))
    return hits


# ---- goal B: the diagnosis ----------------------------------------------------------------------------

def read_text(p):
    try:
        return p.read_text("latin-1", "replace")
    except OSError:
        return None


def close_of(rd, name, cleanup=False):
    """how a cell's game was closed - forced / unkillable / kill-timeout / clean / unknown / not run - from
    v56k_bench's own words in the round's cell log (<round>/<cell>.log) and the cell's results.csv:
      forced        "<exe> was still running <wait> s after WM_CLOSE and was FORCE-killed" (run_one)
      unkillable    status hung-unkillable (taskkill itself timed out, and the cell measured nothing)
      kill-timeout  cleanup=True (a CLEANUP_TIDS title), the cell measured (bench exit 0, status ok) and
                    neither "cleanup:" nor "CLEANUP FAILED" in its log: run_one skips the cleanup only when
                    its taskkill timed out, which on a measured cell leaves no other word on the row - the
                    game may have outlived the run
      clean         neither, the cell measured, and (cleanup=True) its cleanup line is there
      unknown       anything else (the cell did not measure)"""
    log, csvt = read_text(rd / f"{name}.log"), read_text(rd / name / "results.csv")
    rj = round_cells(rd).get(name)
    if rj is None and log is None and csvt is None:
        return "not run"
    t = (log or "") + "\n" + (csvt or "")
    if UNKILLABLE in t:
        return "unkillable"
    if FORCED in t:
        return "forced"
    row = None
    if csvt is not None:
        rows = [r for r in csv.DictReader(io.StringIO(csvt))]
        row = rows[-1] if rows else None
    if rj is None or rj.get("bench_rc") != 0 or row is None or row.get("status") != "ok":
        return "unknown"
    if cleanup and not re.search(r"\bcleanup: |CLEANUP FAILED", log or ""):
        return "kill-timeout"
    return "clean"


def round_cells(rd):
    try:
        return {c["name"]: c for c in json.loads((rd / "round.json").read_text())["cells"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def phase_runs(gs, root, rnd):
    """[{name, fps, mem, problems}] of a goal-B round's cells, in plan order (gatesum's fps reading)"""
    rd = root / f"round_{rnd}"
    ran = round_cells(rd)
    out = []
    for cell in read_cells(root, rnd) or []:
        name, r = cell[0], ran.get(cell[0])
        c = {"name": name, "fps": None, "mem": None, "problems": []}
        out.append(c)
        if r is None:
            c["problems"].append("did not run")
            continue
        row = gs.last_csv_row(rd / name / "results.csv")
        if r.get("bench_rc") != 0:
            c["problems"].append(f"bench exit {r.get('bench_rc')}")
        if row is None:
            c["fps"] = r.get("fps")
            c["problems"].append("no results.csv")
            continue
        if row.get("status") != "ok":
            c["problems"].append(f"status {row.get('status')}")
        if (row.get("icd_md5") or "")[:32] != gs.MD5["r"]:
            c["problems"].append(f"icd_md5 {(row.get('icd_md5') or '-')[:8]}, not 0.1.105's")
        # gatesum.cells' own Glide check (094i by the row's md5, or - TSE's row has none - by the engine text)
        g3 = (row.get("glide3x_md5") or "").strip()
        if not (g3 == gs.G094I or (g3 in ("", "-") and gs.G094I[:8] in (row.get("engine") or ""))):
            c["problems"].append(f"Glide {g3[:8] or '-'} is not 094i {gs.G094I[:8]}")
        c["fps"] = gs.csv_fps(row)[0]
        try:
            c["mem"] = int(row.get("mem_avail_mb") or "")
        except ValueError:
            pass
    return out


def tse_info(gs, root, boot):
    rnd = f"b{boot}_tse"
    rd = root / f"round_{rnd}"
    name = TSE_NAME[boot]
    close = close_of(rd, name, cleanup=True)
    runs = phase_runs(gs, root, rnd)
    fps = runs[0]["fps"] if runs else None
    bl = gs.read_blocks(root / f"icdlog_{rnd}.log")
    tse = [b for b in (bl or []) if b["exe"] == gs.EXE["tse"]]
    # shown, never used for the verdict: the gate's sys_104 has PROCESS_DETACH for two TSE processes
    # v56k_bench FORCE-killed (the ICD detaches as the game starts to exit; something later holds it)
    icd = ("ICD log not fetched" if bl is None else
           f"ICD log: {len(tse)} serioussam.exe process(es), {sum(b['detach'] for b in tse)} reached "
           f"PROCESS_DETACH (a forced one can have too)")
    return {"close": close, "fps": fps, "icd": icd, "problems": runs[0]["problems"] if runs else ["not planned"]}


def regime(pre_t, post, fast_a):
    """(verdict, why) for one boot: the best post-TSE run against the best timed run before it"""
    if not pre_t or len(post) < MIN_POST:
        return "NO DATA", (f"{len(pre_t)} timed run(s) before the TSE and {len(post)} after it "
                           f"(needs 1 and {MIN_POST})")
    ref, best = max(pre_t), max(post)
    d = best / ref - 1
    head = f"best after the TSE {best:.1f} fps against {ref:.1f} before it ({100 * d:+.1f} %)"
    if fast_a and ref < fast_a * (1 - REPRO):
        return "UNCLEAR", (head + f"; but the runs before the TSE were already more than {100 * REPRO:.0f} % below "
                           f"this step's fastest goal-A 0.1.105 run ({fast_a:.1f}): the boot was not in the fast "
                           f"regime before the TSE")
    if d < -REPRO:
        return "REPRODUCED", head
    if d >= -SPREAD_CS:
        return "NOT REPRODUCED", head
    return "UNCLEAR", head + f" - between the {100 * SPREAD_CS:.0f} % and {100 * REPRO:.0f} % marks"


SPREAD_CS = 0.03                             # rebound to gatesum's SPREAD_MAX["cs"] in main()


def fnum(x, nd=1):
    return "-" if x is None else f"{x:.{nd}f}"


# ---- snapshots ------------------------------------------------------------------------------------------

def read_json(p):
    try:
        return json.loads(Path(p).read_text("latin-1", "replace"))
    except (OSError, ValueError):
        return None


def vcrctl_json(p):
    try:
        for line in Path(p).read_text("latin-1", "replace").splitlines():
            if line.strip().startswith("{"):
                return json.loads(line.strip())
    except (OSError, ValueError):
        pass
    return None


def read_ring(p):
    """(header, [(seq, src, level, pid, msg)]) of a `vcrctl log` dump, or (None, [])"""
    try:
        lines = Path(p).read_text("latin-1", "replace").splitlines()
    except OSError:
        return None, []
    hdr, rows = {}, []
    if lines and lines[0].startswith("#vcrlog"):
        for kv in lines[0].split()[1:]:
            if "=" in kv:
                k, v = kv.split("=", 1)
                hdr[k] = v
    for line in lines[1:]:
        f = line.split("\t")
        if len(f) < 11:
            continue
        try:
            rows.append((int(f[0]), int(f[2]), int(f[3]), int(f[5]), "\t".join(f[10:]).strip()))
        except ValueError:
            continue
    return (hdr or None), rows


def template(msg):
    return re.sub(r"\b[0-9a-fA-F]*\d[0-9a-fA-F]*\b", "#", msg)


def snap(root, tag):
    d = root / f"snap_{tag}"
    s = {"tag": tag, "taken": d.is_dir(), "meta": read_json(d / "snap.json") or {}}
    procs = read_json(d / "proclist.json")
    s["procs"] = procs if isinstance(procs, list) else None
    si = read_json(d / "sysinfo.json")
    s["mem"] = (si or {}).get("memory") if isinstance(si, dict) else None
    dc = read_json(d / "displaycfg.json")
    s["display"] = (f"{dc.get('width')}x{dc.get('height')}x{dc.get('bpp')}@{dc.get('refresh')}"
                    if isinstance(dc, dict) and "width" in dc else None)
    s["info"], s["fifo"], s["clock"] = (vcrctl_json(d / f"vcrctl_{k}.txt") for k in ("info", "fifo", "clock"))
    pf = read_json(d / "perf.json")
    s["perf"] = pf.get("counters") if isinstance(pf, dict) and isinstance(pf.get("counters"), dict) else None
    s["ring_hdr"], s["ring"] = read_ring(d / f"ring_rtcs_{tag}.txt")
    return s


def field(j, k):
    if j is None:
        return "-"
    if j.get("ok") is False:
        return "(ok:false)"
    v = j.get(k)
    if k == "slots" and isinstance(v, list):
        return ",".join(f"{x.get('pid')}:{x.get('state')}" for x in v) or "none"
    if k == "chips" and isinstance(v, list):
        return "/".join(str(x.get("cur_khz")) for x in v)
    return "-" if v is None else str(v)


def perf_cell(p, k):
    """one typeperf counter of a snapshot: mean (min-max) of its samples, or -"""
    m = (p or {}).get(k)
    if not isinstance(m, dict) or m.get("mean") is None:
        return "-"
    return f"{m['mean']:.1f} ({m['min']:.0f}-{m['max']:.0f})"


def snap_rows(ss):
    """(label, [value per snapshot]) for the table"""
    rows = [("taken", ["yes" if s["taken"] else "NO" for s in ss]),
            ("snap.py status", [", ".join(sorted({v.get("status", "?") for v in s["meta"].get("items", {}).values()}))
                                or (s["meta"].get("stopped") or "-") for s in ss]),
            ("processes", [str(len(s["procs"])) if s["procs"] is not None else "-" for s in ss])]
    for k in ("avail_mb", "load_percent", "avail_page_mb"):
        rows.append((f"memory {k}", [str(s["mem"].get(k)) if s["mem"] else "-" for s in ss]))
    rows.append(("display (DISPLAYCFG)", [s["display"] or "-" for s in ss]))
    rows += [(f"perf {k}", [perf_cell(s.get("perf"), k) for s in ss]) for k in PERF_KEYS]
    rows += [(f"info {k}", [field(s["info"], k) for s in ss]) for k in INFO_KEYS]
    rows += [(f"fifo {k}", [field(s["fifo"], k) for s in ss]) for k in FIFO_KEYS]
    rows += [(f"clock {k}", [field(s["clock"], k) for s in ss]) for k in CLOCK_KEYS]
    rows.append(("ring boot_count", [(s["ring_hdr"] or {}).get("boot_count", "-") for s in ss]))
    rows.append(("ring next_seq", [(s["ring_hdr"] or {}).get("next_seq", "-") for s in ss]))
    return rows


def proc_diff(a, b):
    """what differs between two PROCLISTs: names appeared / gone (by count), same name new pid, threads"""
    if a is None or b is None:
        return "processes: not both read"
    na = collections.Counter(str(p.get("name", "")).lower() for p in a)
    nb = collections.Counter(str(p.get("name", "")).lower() for p in b)
    up, gone = nb - na, na - nb
    pa = {p.get("pid"): p for p in a}
    pb = {p.get("pid"): p for p in b}
    renew = sorted({str(p.get("name", "")).lower() for pid, p in pb.items() if pid not in pa}
                   - set(up))
    thr = sorted(((p.get("name"), pa[pid].get("threads"), p.get("threads")) for pid, p in pb.items()
                  if pid in pa and pa[pid].get("threads") != p.get("threads")),
                 key=lambda x: -abs((x[2] or 0) - (x[1] or 0)))
    parts = [f"appeared: {', '.join(f'{n} x{c}' if c > 1 else n for n, c in sorted(up.items())) or 'none'}",
             f"gone: {', '.join(f'{n} x{c}' if c > 1 else n for n, c in sorted(gone.items())) or 'none'}"]
    if renew:
        parts.append(f"same name, new pid: {', '.join(renew)}")
    if thr:
        parts.append("threads: " + ", ".join(f"{n} {x}->{y}" for n, x, y in thr[:6])
                     + (f" (+{len(thr) - 6} more)" if len(thr) > 6 else ""))
    return "processes " + "; ".join(parts)


def ring_window(prev, cur, seen):
    """lines in cur's ring after prev's last line: (summary lines). seen = templates already in this boot"""
    if cur["ring_hdr"] is None:
        return ["ring: not saved"]
    if prev is None or prev["ring_hdr"] is None:
        return ["ring: no earlier ring in this boot to start from"]
    if prev["ring_hdr"].get("boot_count") != cur["ring_hdr"].get("boot_count"):
        return [f"ring: a different boot (boot_count {prev['ring_hdr'].get('boot_count')} -> "
                f"{cur['ring_hdr'].get('boot_count')})"]
    last = max((r[0] for r in prev["ring"]), default=int(prev["ring_hdr"].get("next_seq", 1)) - 1)
    new = [r for r in cur["ring"] if r[0] > last]
    out = []
    first = min((r[0] for r in cur["ring"]), default=last + 1)
    if first > last + 1:
        out.append(f"ring: WRAPPED - {first - last - 1} line(s) after the earlier snapshot were overwritten")
    own = [r for r in new if OWN_LINE.search(r[4]) or r[1] == 4]
    lv = collections.Counter(LEVEL.get(r[2], str(r[2])) for r in new)
    out.append(f"ring: {len(new)} line(s) ({', '.join(f'{k} {v}' for k, v in sorted(lv.items())) or 'none'})"
               + (f", {len(own)} of them the snapshot's own vcrctl queries" if own else ""))
    warn = collections.Counter()
    ex = {}
    for r in new:
        if r[2] <= 1 and r not in own:
            t = template(r[4])
            warn[t] += 1
            ex.setdefault(t, r)
    for t, n in warn.most_common(12):
        r = ex[t]
        out.append(f"  {LEVEL.get(r[2])} x{n}: {r[4][:150]} (seq {r[0]}, pid {r[3]})")
    if len(warn) > 12:
        out.append(f"  ... {len(warn) - 12} more WARN/ERROR template(s)")
    fresh = collections.OrderedDict()
    for r in new:
        t = template(r[4])
        if r[2] <= 2 and t not in seen and r not in own and t not in warn:
            fresh.setdefault(t, r)
    for t, r in list(fresh.items())[:10]:
        out.append(f"  new in this boot's ring ({LEVEL.get(r[2])}): {r[4][:150]} (seq {r[0]}, pid {r[3]})")
    if len(fresh) > 10:
        out.append(f"  ... {len(fresh) - 10} more line template(s) new in this boot")
    for line in own[:3]:
        out.append(f"  (the snapshot's own) {line[4][:150]}")
    return out


CLOSE_WORDS = {"forced": "FORCE-killed", "unkillable": "could not be killed (hung-unkillable)",
               "kill-timeout": "measured, but its taskkill timed out (no cleanup line: the bench skips the "
                               "cleanup only then), so it may have outlived the run",
               "clean": "exited by itself", "unknown": "close not confirmed (the cell did not measure)",
               "not run": "did not run"}
# the rounds of each boot before and after its TSE run, for the other forced closes in that boot (each boot
# starts with its pre round's safe-reboot)
BEFORE = {1: ["b1_pre"], 2: ["b2_pre"]}
AFTER = {1: ["b1_post"], 2: ["b2_post"]}


def diagnose(gs, root, cs_a):
    """per boot: the CS runs before and after the TSE run, how the TSE run closed, the verdict"""
    fast_a = max([c["fps"] for c in cs_a if c["group"] == "cs" and c["kind"] == "timed" and c["arm"] == "r"
                  and c["fps"] is not None and not c["problems"]], default=None)
    res = {"fast_a": fast_a}
    for boot in (1, 2):
        pre, post = phase_runs(gs, root, f"b{boot}_pre"), phase_runs(gs, root, f"b{boot}_post")
        tse = tse_info(gs, root, boot)
        pre_t = [c["fps"] for c in pre if c["name"].startswith("cs_pre") and c["fps"] is not None
                 and not c["problems"]]
        post_f = [c["fps"] for c in post if c["fps"] is not None and not c["problems"]]
        v, why = regime(pre_t, post_f, fast_a)
        res[boot] = {"pre": pre, "post": post, "tse": tse, "close": tse["close"], "verdict": v, "why": why,
                     "forced_before": forced_in(root, BEFORE[boot]), "forced_after": forced_in(root, AFTER[boot])}
    return res


def statements(res):
    """the plain sentences: did the slowdown reproduce, did the clean-exit control avoid it"""
    b1, b2 = res[1], res[2]
    c1, v1, w1 = b1["close"], b1["verdict"], b1["why"]
    c2, v2, w2 = b2["close"], b2["verdict"], b2["why"]
    out = []
    if c1 == "forced":
        out.append({"REPRODUCED": f"REPRODUCED: Counter-Strike was slower after boot 1's FORCE-killed TSE run ({w1}).",
                    "NOT REPRODUCED": f"NOT REPRODUCED: Counter-Strike kept its speed after boot 1's FORCE-killed TSE "
                                      f"run ({w1})."}.get(v1, f"Whether the slowdown reproduced after boot 1's "
                                                              f"FORCE-killed TSE run is {v1}: {w1}."))
    elif c1 == "clean":
        out.append(f"Boot 1's TSE run exited by itself within its 10 s, so this run did NOT test a forced kill. "
                   f"Counter-Strike after it: {v1} - {w1}.")
    elif c1 == "not run":
        out.append("Boot 1's TSE run did not run: the slowdown was not tested.")
    else:
        out.append(f"Boot 1's TSE run: {CLOSE_WORDS[c1]} - whether it was force-killed is not known. "
                   f"Counter-Strike after it: {v1} - {w1}.")
    if c2 != "clean":
        cv = "void"
        out.append(f"CONTROL VOID: boot 2's TSE run {CLOSE_WORDS[c2]}"
                   + (" even with 60 s to exit" if c2 == "forced" else "")
                   + f", so the control says nothing about a clean exit (Counter-Strike after it: {v2} - {w2}).")
    elif c1 != "forced":
        cv = "no contrast"
        out.append(f"NO CONTRAST: boot 2's TSE run exited by itself, but boot 1's was not a FORCE-killed run "
                   + ("either: it exited by itself too" if c1 == "clean" else f"either ({CLOSE_WORDS[c1]})")
                   + f", so there is no forced kill to set the clean exit against (Counter-Strike after boot 2's: "
                   f"{v2} - {w2}).")
    else:
        cv = "valid"
        out.append({"NOT REPRODUCED": f"The clean-exit control AVOIDED the slowdown: Counter-Strike kept its speed "
                                      f"after boot 2's TSE run, which exited by itself ({w2}).",
                    "REPRODUCED": f"The clean-exit control did NOT avoid the slowdown: Counter-Strike was slower "
                                  f"after boot 2's TSE run, which exited by itself ({w2})."}.get(
            v2, f"The clean-exit control (boot 2's TSE run exited by itself) is {v2}: {w2}."))
    for boot in (1, 2):
        fb, fa = res[boot]["forced_before"], res[boot]["forced_after"]
        if fb:
            out.append(f"Boot {boot}: a close was forced BEFORE its TSE run, so the runs before it were not free of "
                       f"forced kills: " + ", ".join(f"{r}/{n} ({w})" for r, n, w in fb) + ".")
        if fa:
            out.append(f"Boot {boot}: a close was forced after its TSE run too: "
                       + ", ".join(f"{r}/{n} ({w})" for r, n, w in fa) + ".")
    if c1 == "forced" and v1 == "REPRODUCED" and cv == "valid" and v2 == "NOT REPRODUCED":
        out.append("Together: the slowdown followed the forced kill and not the clean exit, one boot of each. "
                   "That is consistent with the forced close being involved; it does not show what the forced "
                   "close changes, and one boot of each is not a rate.")
    elif v1 == "REPRODUCED" and cv == "valid" and v2 == "REPRODUCED":
        out.append("Together: Counter-Strike slowed after a TSE run whether or not that run was force-killed, so "
                   "this data does not tie the slowdown to the forced kill.")
    elif c1 == "forced" and v1 == "NOT REPRODUCED":
        out.append("Together: one forced TSE kill did not slow Counter-Strike in this boot. The gate's boot "
                   "force-killed TSE twice in a row (sys_105a's tse_warm and tse_r1) before its slow runs; this "
                   "data does not say which difference matters.")
    elif c1 == "clean" and c2 == "clean" and v1 == "REPRODUCED" and v2 == "NOT REPRODUCED":
        out.append("Together: both TSE runs exited by themselves and only boot 1 slowed, so what differed "
                   "between the boots was not a forced kill (boot 2's TSE cell also set FX_GLIDE_STATS, which "
                   "nothing in this stack reads).")
    elif c1 == "clean" and c2 == "clean" and v1 == "REPRODUCED" and v2 == "REPRODUCED":
        out.append("Together: Counter-Strike slowed after both TSE runs and neither was force-killed: in this "
                   "data the slowdown did not need a forced kill.")
    out.append("No cause is claimed. The snapshot differences below say what changed between the snapshots, "
               "not why Counter-Strike's speed changed.")
    head = (f"== DIAGNOSIS RESULT: boot 1 - TSE {c1}, Counter-Strike after it {v1}; boot 2 (control) - TSE {c2}, "
            f"Counter-Strike after it {v2}; control {cv}")
    return head, out


def diagnosis(gs, root, cs_a, out):
    res = diagnose(gs, root, cs_a)
    out += ["", "== DIAGNOSIS: Counter-Strike 1.6 1024x768x32 on 0.1.105 before and after ONE Serious Sam TSE run",
            f"   this step's own reading and marks, not gatesum's: REPRODUCED = the best run after the TSE more "
            f"than {100 * REPRO:.0f} % below the best timed run before it, NOT REPRODUCED = within "
            f"{100 * SPREAD_CS:.0f} %; fastest goal-A 0.1.105 CS run: {fnum(res['fast_a'])} fps",
            f"{'boot':<5s}{'phase':<6s}{'round':<9s}{'runs':>5s}  {'CS fps in order (| = timed after the warm-ups)':<60s}"
            f"{'best':>7s} {'mem_avail_mb':>13s}"]
    for boot in (1, 2):
        r = res[boot]
        tse = r["tse"]
        for phase in ("pre", "tse", "post"):
            if phase == "tse":
                wait = 10 if boot == 1 else 60
                out.append(f"{boot:<5d}{'tse':<6s}{f'b{boot}_tse':<9s}{1 if tse['fps'] is not None else 0:>5d}  "
                           f"TSE {fnum(tse['fps'])} fps, {CLOSE_WORDS[tse['close']]} (the bench's wait: {wait} s); "
                           f"{tse['icd']}" + (f"; problems: {'; '.join(tse['problems'])}" if tse["problems"] else ""))
                continue
            runs = r[phase]
            fps = [c["fps"] for c in runs if c["fps"] is not None]
            seq = []
            for c in runs:
                if c["name"] == "cs_pre1":
                    seq.append("|")
                seq.append(fnum(c["fps"]) + ("!" if c["problems"] else ""))
            mem = [c["mem"] for c in runs if c["mem"] is not None]
            out.append(f"{boot:<5d}{phase:<6s}{f'b{boot}_{phase}':<9s}{len(fps):>5d}  {' '.join(seq):<60s}"
                       f"{fnum(max(fps) if fps else None):>7s} {fnum(statistics.mean(mem) if mem else None, 0):>13s}")
        bad = [f"{c['name']}: {'; '.join(c['problems'])}" for c in r["pre"] + r["post"] if c["problems"]]
        if bad:
            out.append(f"     ! runs with problems (marked !, left out of the verdict): {'; '.join(bad[:6])}")
        k = min(len(r["pre"]), len(r["post"]))
        if k:
            out.append("     run by run from each round's start (before / after the TSE): " + ", ".join(
                f"{i + 1}: {fnum(r['pre'][i]['fps'])}/{fnum(r['post'][i]['fps'])}" for i in range(k)))
        out.append(f"     boot {boot}: {r['verdict']} - {r['why']}")
    head, lines = statements(res)
    out += ["", head] + lines
    for boot in (1, 2):
        tags = SNAPS[boot]
        ss = [snap(root, t) for t, _ in tags]
        out += ["", f"== snapshots, boot {boot}: " + ", ".join(f"{t} after {w}" for t, w in tags)
                + ("  (S0T and C0T, just before each TSE run, stand in for the asked-for S0: b1_pre's "
                   "safe-reboot would leave an S0 in goal A's boot)" if boot == 1 else "")]
        rows = snap_rows(ss)
        width = 26
        out.append(f"{'':<{width}s}" + "".join(f"{t:<22s}" for t, _ in tags))
        same = []
        for label, vals in rows:
            if len(set(vals)) == 1 and label != "taken":
                same.append(f"{label}={vals[0]}")
                continue
            out.append(f"{label:<{width}s}" + "".join(f"{v[:21]:<22s}" for v in vals))
        if same:
            out.append("unchanged: " + "; ".join(x[:60] for x in same))
        seen = set()
        for i, s in enumerate(ss):
            if i:
                out.append(f"-- {ss[i - 1]['tag']} -> {s['tag']} ({tags[i][1]} in between):")
                out.append("   " + proc_diff(ss[i - 1]["procs"], s["procs"]))
                out += ["   " + x for x in ring_window(ss[i - 1], s, seen)]
            seen |= {template(r[4]) for r in s["ring"]}
        if ss[0]["procs"] is not None and ss[-1]["procs"] is not None:
            out.append(f"-- {ss[0]['tag']} -> {ss[-1]['tag']} (the whole window): "
                       + proc_diff(ss[0]["procs"], ss[-1]["procs"]))
    return res


def main(argv):
    global SPREAD_CS
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", nargs="?", default=str(HERE))
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--d3redo", default=str(D3REDO))
    a = ap.parse_args(argv[1:])
    root = Path(a.root).resolve()
    gs = gatesum()
    SPREAD_CS = gs.SPREAD_MAX["cs"]
    probs = plan_problems(gs, root)
    if a.plan:
        for p in probs:
            print("!!!", p)
        rounds = [r for r, _ in GOAL_A] + [r for r, _, _ in GOAL_B]
        n = sum(len(read_cells(root, r) or []) for r in rounds)
        print(f"PLAN {'OK' if not probs else 'NOT AS PLANNED'}: {len(rounds)} rounds, {n} cells "
              f"(goal A judged by {GATE.relative_to(EVID.parents[2])}/gatesum.py)")
        return 1 if probs else 0
    notes = [f"the cells files differ from the plan: {p}" for p in probs]
    out = [f"icd0105_rtcs - rtcssum.py, {time.strftime('%Y-%m-%d %H:%M:%S')}",
           f"r = 0.1.105 ({gs.MD5['r'][:8]}), o = 0.1.104 ({gs.MD5['o'][:8]}); h5 Glide 094i ({gs.G094I[:8]}) beside "
           f"every game; goal A judged by the gate's own gatesum.py (rounds and plan rebound, nothing else)", ""]
    cs, crit = goal_a(gs, root, out, notes)
    forced_a = forced_in(root, [r for r, _ in GOAL_A])
    if forced_a:
        notes.append("a goal-A cell's close was not clean, so later goal-A runs did not run in a boot free of "
                     "forced kills (the full verdict is NOT PASSED for it): "
                     + ", ".join(f"{r}/{n} ({w})" for r, n, w in forced_a))
    try:
        base = [l for l in (root / "box_state_before.txt").read_text("latin-1", "replace").splitlines()
                if l.startswith("BASELINE:")]
    except OSError:
        base = []
    if base:
        notes.append(base[-1])
    out += ["", "== goal A criteria (gatesum.py's speed, cells_criterion and icd_rounds)"]
    for v, t, lines in crit:
        out.append(f"{v:<10s}  {t}")
        out += lines
    v, t, lines = gs.box_restored(root)
    out += ["", "== this step's put-back (not part of the ICD's verdict)", f"{v:<10s}  {t.replace('the gate', 'this step')}"]
    out += lines
    out += ["", "== notes"] + [f"  {n}" for n in notes or ["(none)"]]
    res = diagnosis(gs, root, cs, out)
    passed, line = full_verdict(gs, crit, a.d3redo, forced_a)
    out += ["", statements(res)[0], line]
    text = "\n".join(out) + "\n"
    (root / "summary.txt").write_text(text)
    sys.stdout.write(text)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
