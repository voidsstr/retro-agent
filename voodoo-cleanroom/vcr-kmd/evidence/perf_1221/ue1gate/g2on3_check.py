#!/usr/bin/env python3
r"""g2on3_check.py - which Glide 3 did each UE1 cell really run on? (perf_1221/ue1gate, 2026-12-22)

Why. On .124 the UE1 Glide titles (UT 436, Unreal Gold, Deus Ex; GlideDrv) load system32's
glide2x.dll, which is our g2on3 (md5 2902ff25, fork retro3dfx-glide, branch retro3dfx-g2on3,
79983c9). g2on3 loads its Glide 3 BY FULL PATH (glide2x/g2on3/g2on3.c, g3_open): FX_G2ON3_GLIDE3
when it is set, else glide3x.dll beside itself (system32), else the system directory. It never
looks in the game's folder. v56k_bench's "+ours" UE1 lane stages the candidate as
<root>\System\glide3x.dll and its log says the title loads it. It did not: every "+ours" UE1 cell
before this step ran system32's 0.94g (d2c099dc).

So this step's cells name the Glide 3 themselves and make g2on3 say what it loaded:
  every cell   --env FX_G2ON3_LOG=C:\vcr\<prefix><cell>.log
               g2on3 appends one flushed line per event, and "g2on3 0.1 over <path>" once it
               has loaded a Glide 3 (g3_load)
  a B cell     --env FX_G2ON3_GLIDE3=<root>\System\glide3x.dll   (the file the lane stages)
  an A cell    --env FX_G2ON3_GLIDE3=    (blank: the launch batch's "set FX_G2ON3_GLIDE3="
               unsets it, so g2on3 takes its own default, system32, whatever the agent's
               environment holds)
This checker accepts a cell only when its fetched log says g2on3 ran over the Glide its arm names.
A cell with no log, no "over" line, a load failure or another Glide is FAILED, printed loudly,
and never reaches a mean.

  g2on3_check.py cells CELLS.json...
      check the cells' own --env before anything runs: every cell has its own log path, every
      B cell names its title's System\glide3x.dll, every A cell blanks FX_G2ON3_GLIDE3
  g2on3_check.py verify --logs DIR CELLS.json...
      check every cell's fetched log DIR\<cell>.log against its arm (exit 0 all verified, 1 not)
  g2on3_check.py report --logs DIR --round ROUND.json [--round ...] CELLS.json...
      run verify, then print every run in order (the round.json files' order, with fps); per
      title, the A and B means of the VERIFIED timed cells, B vs A and the A arm's spread; the
      REFUSED lines; and the pass rule. A run v56k_aa_round itself counts FAILED (its
      cell_failure: timed out, a non-zero v56k_bench exit, THE BOARD IS WEDGED in the bench's
      output - the round's <cell>.log beside round.json - or no fps) is said on its row and kept
      out of every mean: the round still parses an fps from a timed-out bench's partial output

Arms: a cell whose lane ends "+ours" is B, any other cell A. Kinds: a cell named "*_warm" with no
"_pic" in it is the warm-up, a name with "_pic" is the untimed picture cell, and neither enters a
mean. Every other cell is timed.

The pass rule is INFORMATION for the deploy decision (deploy0104), not a gate this step enforces.
Per title: the B mean is not below the A mean by more than the A arm's own spread (max - min of
the verified timed A cells), and no REFUSED line appears only in B cells.

Exit (report): 0 = every cell verified, every timed cell has an fps and the pass rule is met for
every title; 1 = a cell FAILED its log check, never ran, a run FAILED in v56k_bench (warm-ups
included), or a timed cell has no fps (the table is incomplete); 3 = every cell verified, the pass
rule NOT met; 2 = bad input.
"""
import argparse
import json
import re
import sys
from pathlib import Path

SYSTEM_GLIDE3 = r"C:\WINDOWS\system32\glide3x.dll"   # g2on3 0.1's default on .124 (perf_1219 logs)
LOG_DIR = r"C:\vcr"
# the UE1 Glide titles' roots, as v56k_bench.py has them (UT99Bench, _ugold, _deusex); the lane's
# local_glide_dir is <root>\System (v56k_bench.py, Unreal1.__init__)
UE1_ROOTS = {"ut99": r"C:\Games\UnrealTournament436",
             "unrealgold": r"C:\Games\UnrealGold",
             "deusex": r"C:\Games\DeusEx"}

OVER = re.compile(r"^g2on3 (\S+) over (.+?)\s*$")
REFUSED = re.compile(r"^REFUSED (.+?) \(refusal #\d+\)\s*$")
LOAD_FAIL = re.compile(r"glide3x\.dll NOT FOUND|Glide 3 entry point\(s\) missing|^glide3x lacks ")
PER_CALL = re.compile(r"LOD/aspect out of range|ITRGB_DELTA0 drawn as iterated RGB")
OPEN = re.compile(r"^grSstWinOpen\(")


# v56k_aa_round's own rule for a FAILED cell (cell_failure, WEDGED_TEXT) - the same tests in the same
# order and the same words, pinned to the round's function by test_g2on3_check.py
WEDGED_TEXT = "THE BOARD IS WEDGED"
NO_BENCH_RC = object()      # a round.json row without a bench_rc: it cannot be shown to have ended cleanly


def bench_failure(rc, out, fps):
    """Why v56k_aa_round counts this run FAILED, or None. rc: v56k_bench's exit status (None when
    the cell timed out); out: what the bench printed (the round's <cell>.log, None when there is
    none); fps: the row's fps. A failed run's fps never enters a mean - the round still parses one
    from a timed-out bench's partial output (v56k_aa_round's cell loop)."""
    if rc is NO_BENCH_RC:
        return "round.json gives no bench_rc for this run"
    if WEDGED_TEXT in (out or ""):
        return f"v56k_bench: {WEDGED_TEXT} (exit {rc})"
    if rc is None:
        return "the cell timed out"
    if rc != 0:
        return f"v56k_bench exit {rc}"
    if fps is None:
        return "no fps"
    return None


def norm(path):
    """a Windows path for comparison: no surrounding space, backslashes, lower case"""
    return (path or "").strip().replace("/", "\\").lower()


def staged_path(base):
    """the file the "+ours" lane stages for a UE1 title, and the value a B cell names"""
    return UE1_ROOTS[base] + r"\System\glide3x.dll"


def cell_env(extra):
    """{K: V} for every `--env K=V` (or `--env=K=V`) among a cell's extra v56k_bench arguments -
    the same parse as v56k_aa_round.cell_env, so the checker reads what the bench is handed"""
    out, i, extra = {}, 0, [str(x) for x in (extra or [])]
    while i < len(extra):
        a = extra[i]
        kv = extra[i + 1] if a == "--env" and i + 1 < len(extra) else \
            a[len("--env="):] if a.startswith("--env=") else None
        if kv is not None:
            k, sep, v = kv.partition("=")
            if sep and k:
                out[k] = v
            i += 2 if a == "--env" else 1
            continue
        i += 1
    return out


class Cell:
    def __init__(self, raw, src=""):
        self.name, self.title, self.res, self.depth = (str(raw[0]), str(raw[1]), str(raw[2]), raw[3])
        self.extra = list(raw[4]) if len(raw) > 4 else []
        self.src = src
        self.base, _, self.lane = self.title.partition(":")
        self.arm = "B" if self.lane.endswith("+ours") else "A"
        self.kind = ("picture" if "_pic" in self.name else
                     "warm-up" if self.name.endswith("_warm") else "timed")
        self.env = cell_env(self.extra)
        self.log_box = self.env.get("FX_G2ON3_LOG")

    def want(self, system_glide3=SYSTEM_GLIDE3):
        """the Glide 3 this cell's g2on3 must say it ran over"""
        return self.env.get("FX_G2ON3_GLIDE3") if self.arm == "B" else system_glide3


def load_cells(paths):
    cells = []
    for p in paths:
        for raw in json.loads(Path(p).read_text()):
            cells.append(Cell(raw, Path(p).name))
    return cells


def cells_problems(cells):
    """why these cells cannot prove which Glide ran - empty when they can"""
    out, seen_names, seen_logs, prefixes = [], {}, {}, set()
    for c in cells:
        where = f"{c.name} ({c.src})"
        if c.name in seen_names:
            out.append(f"{where}: the cell name is used twice (also in {seen_names[c.name]})")
        seen_names[c.name] = c.src
        if c.base not in UE1_ROOTS:
            out.append(f"{where}: {c.title} is not a UE1 Glide title this check knows "
                       f"({', '.join(UE1_ROOTS)})")
            continue
        for k, v in c.env.items():
            if k.startswith("FX_G2ON3_") and re.search(r"\s", v):
                out.append(f"{where}: {k} holds white space: {v!r}")
        log = c.log_box
        if not log:
            out.append(f"{where}: no --env FX_G2ON3_LOG - its g2on3 log would prove nothing")
        else:
            base = norm(log).rsplit("\\", 1)
            if len(base) != 2 or base[0] != norm(LOG_DIR):
                out.append(f"{where}: FX_G2ON3_LOG {log} is not in {LOG_DIR}")
            elif not base[1].startswith("g2on3_") or not base[1].endswith("_" + c.name.lower() + ".log"):
                out.append(f"{where}: FX_G2ON3_LOG {log} is not g2on3_<step>_{c.name}.log")
            else:
                prefixes.add(base[1][:-len(c.name + ".log")])
            if norm(log) in seen_logs:
                out.append(f"{where}: FX_G2ON3_LOG {log} is also {seen_logs[norm(log)]}'s")
            seen_logs[norm(log)] = c.name
        g = c.env.get("FX_G2ON3_GLIDE3")
        if c.arm == "B":
            if g != staged_path(c.base):
                out.append(f"{where}: a B cell must name the staged file, FX_G2ON3_GLIDE3="
                           f"{staged_path(c.base)} - it has {g!r}")
        elif g is None:
            out.append(f"{where}: an A cell must blank FX_G2ON3_GLIDE3 (--env FX_G2ON3_GLIDE3=), so "
                       f"an inherited or bench-added value cannot pick its Glide")
        elif g != "":
            out.append(f"{where}: an A cell names FX_G2ON3_GLIDE3={g} - A is the system32 Glide, "
                       f"g2on3's own default")
    if len(prefixes) > 1:
        out.append(f"the cells' logs use {len(prefixes)} prefixes ({', '.join(sorted(prefixes))}) - "
                   f"one step, one prefix, so one clear before the round removes them all")
    return out


def read_log(text):
    """what one g2on3 log says"""
    over, refused, fails, per_call, opens, lines = [], [], [], 0, 0, 0
    for line in (text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        lines += 1
        m = OVER.match(s)
        if m:
            over.append((m.group(1), m.group(2)))
            continue
        m = REFUSED.match(s)
        if m:
            refused.append(m.group(1))
            continue
        if LOAD_FAIL.search(s):
            fails.append(s)
        elif PER_CALL.search(s):
            per_call += 1
        elif OPEN.match(s):
            opens += 1
    return {"over": over, "refused": refused, "fails": fails, "per_call": per_call,
            "opens": opens, "lines": lines}


def judge(cell, text, system_glide3=SYSTEM_GLIDE3):
    """{ok, why, ...}: did this cell's g2on3 run over the Glide its arm names?
    text None = no log was fetched for the cell."""
    want = cell.want(system_glide3)
    if text is None:
        return {"ok": False, "why": "NO g2on3 LOG - the cell never ran g2on3, or FX_G2ON3_LOG never "
                                     "reached it", "want": want, "info": None}
    info = read_log(text)
    paths = [p for _, p in info["over"]]
    if info["fails"]:
        why = "g2on3 could not load a Glide 3: " + info["fails"][0]
    elif not paths:
        why = "no 'g2on3 ... over' line - g2on3 never loaded a Glide 3 in this cell"
    elif not want:
        why = "the cell names no Glide 3 to expect (a B cell without FX_G2ON3_GLIDE3)"
    elif any(norm(p) != norm(want) for p in paths):
        wrong = next(p for p in paths if norm(p) != norm(want))
        why = f"ran over {wrong}, not {want}"
    else:
        why = ""
    return {"ok": not why, "why": why or "over " + paths[0], "want": want, "info": info,
            "versions": sorted({v for v, _ in info["over"]})}


def read_logs(cells, logdir):
    out = {}
    for c in cells:
        p = Path(logdir) / f"{c.name}.log"
        out[c.name] = p.read_text(errors="replace") if p.is_file() else None
    return out


def round_rows(round_paths):
    """[(name, fps, bench_rc, bench output)] in the order the rounds ran them. The output is the
    round's own <cell>.log beside round.json (v56k_aa_round writes v56k_bench's output there), None
    when there is none; bench_rc is NO_BENCH_RC when the row has none."""
    rows = []
    for p in round_paths:
        rec = json.loads(Path(p).read_text())
        for r in rec.get("cells") or []:
            name = r.get("name")
            log = Path(p).parent / f"{name}.log"
            out = log.read_text(errors="replace") if name and log.is_file() else None
            rows.append((name, r.get("fps"), r["bench_rc"] if "bench_rc" in r else NO_BENCH_RC, out))
    return rows


def full_rows(rows):
    """rows as (name, fps, bench_rc, output): a row without the output (3 fields) has none"""
    return [(r[0], r[1], r[2], r[3] if len(r) > 3 else None) for r in rows]


def bench_failures(rows):
    """{name: why} for every run v56k_aa_round counts FAILED (a name run twice: its last run)"""
    out = {}
    for name, f, rc, text in full_rows(rows):
        why = bench_failure(rc, text, f)
        if why:
            out[name] = why
        else:
            out.pop(name, None)
    return out


def fmt(x, nd=2):
    return "-" if x is None else f"{x:.{nd}f}"


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def verify_lines(cells, verdicts):
    lines, failed = [], 0
    for c in cells:
        v = verdicts[c.name]
        info = v.get("info") or {}
        extra = []
        if info.get("refused"):
            extra.append(f"REFUSED x{len(info['refused'])}")
        if info.get("per_call"):
            extra.append(f"{info['per_call']} per-call line(s), each an fflush")
        if len(info.get("over") or ()) > 1:
            extra.append(f"{len(info['over'])} loads")
        if not v["ok"]:
            failed += 1
        lines.append(f"  {c.name:14s} {c.arm}  {c.kind:8s} {'ok    ' if v['ok'] else '!!! FAILED'} "
                     f"{v['why']}{'  [' + '; '.join(extra) + ']' if extra else ''}")
    return lines, failed


def evaluate(cells, verdicts, rows):
    """per title: the verified timed A and B fps of runs that did not FAIL in v56k_bench, the means,
    the spread and the pass rule"""
    fps = {}
    order = []
    for name, f, rc, _ in full_rows(rows):
        fps[name] = (f, rc)
        order.append(name)
    bench = bench_failures(rows)
    titles = []
    for c in cells:
        if c.base not in titles:
            titles.append(c.base)
    per = {}
    for t in titles:
        tc = [c for c in cells if c.base == t]
        arm = {"A": [], "B": []}
        missing, failed_runs = [], []
        for c in tc:
            if c.kind != "timed":
                continue
            f = fps.get(c.name, (None, None))[0]
            if not verdicts[c.name]["ok"]:
                continue
            if c.name in bench:                 # timed out, a non-zero exit, a wedged board, no fps
                failed_runs.append((c.name, bench[c.name]))
                continue
            if f is None:
                missing.append(c.name)
                continue
            arm[c.arm].append((c.name, float(f)))
        refA = {w for c in tc if c.arm == "A" for w in (verdicts[c.name].get("info") or {}).get("refused", [])}
        refB = {w for c in tc if c.arm == "B" for w in (verdicts[c.name].get("info") or {}).get("refused", [])}
        a = [f for _, f in arm["A"]]
        b = [f for _, f in arm["B"]]
        ma, mb = mean(a), mean(b)
        spread = (max(a) - min(a)) if len(a) >= 2 else None
        n_timed = {k: sum(1 for c in tc if c.kind == "timed" and c.arm == k) for k in "AB"}
        if len(a) < 2 or len(b) < 2:
            rule, why = None, (f"cannot judge: {len(a)} verified A and {len(b)} verified B timed cell(s) "
                               f"with an fps (2 of each needed)")
        else:
            speed_ok = mb >= ma - spread
            only_b = sorted(refB - refA)
            rule = speed_ok and not only_b
            why = (f"B {fmt(mb)} {'>=' if speed_ok else '<'} A {fmt(ma)} - spread {fmt(spread)} = "
                   f"{fmt(ma - spread)}"
                   + (f"; REFUSED only in B: {only_b}" if only_b else "; no REFUSED line only in B"))
        per[t] = {"A": arm["A"], "B": arm["B"], "mA": ma, "mB": mb, "spread": spread,
                  "rel": (100.0 * (mb / ma - 1.0)) if ma and mb else None,
                  "n_timed": n_timed, "missing_fps": missing, "failed_runs": failed_runs, "refA": sorted(refA),
                  "refB": sorted(refB), "only_b": sorted(refB - refA), "rule": rule, "why": why}
    return titles, per, order


def report(cells, logs, rows, system_glide3=SYSTEM_GLIDE3):
    """(text, exit code)"""
    verdicts = {c.name: judge(c, logs.get(c.name), system_glide3) for c in cells}
    rows = full_rows(rows)
    out = [f"g2on3 log check: {len(cells)} cell(s); A = system32 ({system_glide3}), "
           f"B = the cell's FX_G2ON3_GLIDE3"]
    vl, failed = verify_lines(cells, verdicts)
    out += vl
    ran = {name for name, _, _, _ in rows}
    not_run = [c.name for c in cells if c.name not in ran]
    if failed:
        out.append(f"!!! {failed} CELL(S) FAILED THE g2on3 CHECK - not one of them is in any mean below:")
        out += [f"!!!   {c.name}: {verdicts[c.name]['why']}" for c in cells if not verdicts[c.name]["ok"]]
    byname = {c.name: c for c in cells}
    out.append("")
    out.append("every run in order (round.json):")
    out.append(f"  {'#':>3}  {'cell':14s} arm kind     {'fps':>8}  g2on3")
    for i, (name, f, rc, text) in enumerate(rows, 1):
        why = bench_failure(rc, text, f)
        mark = f"  !!! v56k_bench run FAILED: {why}" if why else ""
        c = byname.get(name)
        if c is None:
            out.append(f"  {i:3d}  {name:14s} ?   (not in the cells files given)  {fmt(f)}{mark}")
            continue
        v = verdicts[name]
        out.append(f"  {i:3d}  {name:14s} {c.arm}   {c.kind:8s} {fmt(f):>8}  "
                   f"{'ok' if v['ok'] else '!!! FAILED'}: {v['why']}{mark}")
    if not_run:
        out.append(f"!!! {len(not_run)} cell(s) in the cells files never ran: {', '.join(not_run)}")
    bench = {n: w for n, w in bench_failures(rows).items() if n in byname}
    if bench:
        out.append(f"!!! {len(bench)} run(s) FAILED in v56k_bench by v56k_aa_round's own rule (timed out, a "
                   f"non-zero exit, a wedged board, no fps) - not one of them is in any mean below:")
        out += [f"!!!   {n}: {w}" for n, w in bench.items()]
    titles, per, _ = evaluate(cells, verdicts, rows)
    out.append("")
    out.append("per title, VERIFIED timed cells only (warm-up and picture cells are not timed):")
    out.append(f"  {'title':11s} {'A mean':>8} {'n':>2} {'spread':>7} {'B mean':>8} {'n':>2} {'B vs A':>8}  "
               f"pass rule (information for deploy0104)")
    no_fps, rule_bad, rule_unknown = [], [], []
    for t in titles:
        r = per[t]
        verdict = ("met" if r["rule"] else "NOT MET" if r["rule"] is False else "cannot judge")
        out.append(f"  {t:11s} {fmt(r['mA']):>8} {len(r['A']):2d} {fmt(r['spread']):>7} {fmt(r['mB']):>8} "
                   f"{len(r['B']):2d} {(fmt(r['rel'], 1) + ' %') if r['rel'] is not None else '-':>8}  "
                   f"{verdict}: {r['why']}")
        out.append(f"      A: {' '.join(f'{n}={f:.1f}' for n, f in r['A']) or '-'}")
        out.append(f"      B: {' '.join(f'{n}={f:.1f}' for n, f in r['B']) or '-'}")
        if r["refA"] or r["refB"]:
            out.append(f"      REFUSED in A cells: {r['refA'] or '-'}")
            out.append(f"      REFUSED in B cells: {r['refB'] or '-'}")
        else:
            out.append("      REFUSED: none in any cell of this title")
        if r["missing_fps"]:
            no_fps += r["missing_fps"]
            out.append(f"      !!! no fps: {', '.join(r['missing_fps'])}")
        for why in dict.fromkeys(w for _, w in r["failed_runs"]):
            out.append(f"      !!! {why}: {', '.join(n for n, w in r['failed_runs'] if w == why)} - not in the mean")
        if r["rule"] is False:
            rule_bad.append(t)
        elif r["rule"] is None:
            rule_unknown.append(t)
    out.append("")
    if failed or not_run or no_fps or bench:
        rc = 1
        out.append(f"!!! THE TABLE IS INCOMPLETE: {failed} cell(s) failed the g2on3 check, "
                   f"{len(not_run)} never ran, {len(bench)} run(s) FAILED in v56k_bench, "
                   f"{len(no_fps)} verified timed cell(s) have no fps")
    elif rule_bad or rule_unknown:
        rc = 3 if rule_bad else 1
        out.append(f"!!! PASS RULE NOT MET for {', '.join(rule_bad) or '-'}"
                   + (f"; cannot judge {', '.join(rule_unknown)}" if rule_unknown else ""))
    else:
        rc = 0
        out.append("every cell verified; the pass rule is met for every title")
    return "\n".join(out) + "\n", rc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("cells", "verify", "report"))
    ap.add_argument("cells", nargs="+", help="the cells JSON files, in the order they ran")
    ap.add_argument("--logs", help="the folder of fetched logs, <cell>.log")
    ap.add_argument("--round", action="append", default=[], help="a round.json, in run order (report)")
    ap.add_argument("--system-glide3", default=SYSTEM_GLIDE3)
    a = ap.parse_args(argv)
    try:
        cells = load_cells(a.cells)
    except (OSError, ValueError, IndexError, TypeError) as e:
        print(f"!!! the cells files cannot be read: {e}")
        return 2
    probs = cells_problems(cells)
    if a.what == "cells":
        for p in probs:
            print("!!! " + p)
        n = {k: sum(1 for c in cells if c.arm == k) for k in "AB"}
        print(f"{len(cells)} cell(s) ({n['A']} A, {n['B']} B): "
              + ("every cell carries its own g2on3 log and names its Glide 3" if not probs
                 else f"{len(probs)} problem(s) - not fit to run"))
        return 1 if probs else 0
    if probs:
        for p in probs:
            print("!!! " + p)
        print("!!! the cells cannot prove which Glide ran - nothing checked")
        return 2
    if not a.logs:
        ap.error(f"{a.what} needs --logs")
    logs = read_logs(cells, a.logs)
    if a.what == "verify":
        verdicts = {c.name: judge(c, logs[c.name], a.system_glide3) for c in cells}
        lines, failed = verify_lines(cells, verdicts)
        print("\n".join(lines))
        print(f"!!! {failed} of {len(cells)} cell(s) FAILED the g2on3 check" if failed else
              f"g2on3: all {len(cells)} cell(s) ran over the Glide 3 their arm names")
        return 1 if failed else 0
    try:
        rows = round_rows(a.round)
    except (OSError, ValueError) as e:
        print(f"!!! a round.json cannot be read: {e}")
        return 2
    text, rc = report(cells, logs, rows, a.system_glide3)
    print(text, end="")
    return rc


if __name__ == "__main__":
    sys.exit(main())
