#!/usr/bin/env python3
r"""defsum.py - the table of lever D's two .124 steps (ICD candidate 0.1.108-defer, clean-room lane, 2026-12-24).
It reads files only and never talks to the box. The contract is perf_1223/rtlevers/README.md sections 3.3 and
3.4; the plan is checks/mkcells_def.py (every round, cell, arm, DLL and frame comes from there, never from the
folder, so a folder cannot shrink the question).

    defsum.py A <step folder a/> [--glide <8 hex>]    step A (the ICD candidate); --glide: the box's system Glide
    defsum.py B <step folder b/> [--glide <8 hex>]    step B (the Glide side); --glide: P1's 094m (f202aa9a)
    exit 1 = RESULT: INVALID (a PROBLEMS line)

A run is laid out as run_step.sh writes it: one v56k_aa_round invocation a cell, so a cell's row is
round_<round>/<cell>/<cell>/results.csv, its bench log round_<round>/<cell>/<cell>.log and its piece's kernel ring
round_<round>/<cell>/ring_cfg5.txt; step A's ICD log of a cell is icdlog_<round>_<cell>.log and of a frame
icdlog_shot_<label>.log; the frames are shots/<label>/ (trishot.py: fb1.png, fb2.png, game.log, run.json).

THREE KINDS OF LINE (as pgosum.py, ../../perf_1223/icd0106pgo):
- PROBLEMS (!!!): the data are not whole or not right. Any one makes RESULT: INVALID and exit 1.
- ANSWER NOTES (>>>): what the answer says when the data are whole - a cost, a no-verdict, a frame that differs,
  the lever not engaging, a stop rule met. With no PROBLEMS the RESULT is VALID, whatever they say.
- DECISIONS: section 3.4's rows the data reach, always printed (they are the step's output).

STEP A
1. CELLS (problems). Every planned cell (warm-ups too) has a row: status ok, an avg_fps, icd_md5 = its piece's
   DLL (C 171734cf, L a73eb2b5), glide3x_md5 = --glide, and the row's engine `[env ...]` carrying EVERY switch
   of the cell's arm with the plan's value (an empty value as `K=`: v56k_bench writes `set K=`, which unsets K).
   A cell with a problem is left out of the speed parts.
2. THE ICD LOG (problems). Every cell's and frame's C:\retrogl.log copy exists; pgosum.log_part's I7 rule (no
   process over 400 lines or with one line x100: a per-frame writer = log growth) on every log but A0's (FX_PROFILE
   writes its counters every 100 frames by design: printed, not judged). THE SWITCH LINE (fxdd.c:1826: printed at
   every context when RETROGL_DEFER > 0 or a test knob is on): an arm with D and the knobs off has none; any
   other has at least one and every one is exactly
       RETROGL_DEFER=<b> RETROGL_TEST_WDEPTH=<w> RETROGL_TEST_WHITE=<c>[ (a test knob: the picture is wrong on purpose)]
   so a cell cannot have run another arm than the plan's. 0.1.105 (L) prints none whatever its environment.
   D's totals (fxtris.c:840, at every context's destroy when D is on) are summed per cell: deferrals 0 in every
   d940 cell of RtCW or Quake III is an ANSWER NOTE (the lever did not engage), not a problem.
3. A0 (problems when the counters are missing; the answer otherwise). The B0 lines (fxtris.c:810, every 100
   frames under FX_PROFILE) of each c0/c940 cell, averaged: eligKB/f over allKB/f, and (kcyc_vtx + kcyc_emit)/f
   in ms at .124's 2,004.5 cycles a us. THE STOP RULE (RtCW c0): B stops when eligible draws carry under about
   half of the vertex bytes or the timed vertex + emit work is under about 0.5 ms a frame (an ANSWER NOTE; a value
   within 10 % of a line is said to be near it). D's counters (the DEFER lines of c940: deferrals, and the PIPE /
   STATE flush sites) are printed - RtCW's against the model's 90.8 deferrals = 65.7 state + 25.1 vertex-work
   flushes a frame (rt_defer.txt, which models RtCW alone; Quake III's are printed with no model). In this build
   both kinds land at the PIPE site (fxSetupFXUnits runs inside fxRunPipeline after its entry flush,
   fxtris.c:2373), so PIPE is compared with 90.8 and STATE with 0: report only.
4. SPEED. The fps a run counts is pgosum.run_fps (DOOM 3 frames/seconds, TSE its note, the rest avg_fps).
   - A3, RtCW x16 (THE D RULE, interleave/README.md D3): d940's mean at least +1.5 % over d0's AND every d940
     run above d0's median. Under about +1 %: the stall model is wrong on the card (ANSWER NOTE; DECISION: do not
     build B on it). pgosum.speed_verdict's line is printed beside it (A = d0, B = d940).
   - A4 Quake III x16 / x32, A5 TSE, A6 Quake II x32 (with pgosum's Quake II pair rule): pgosum.speed_verdict
     with A = d0, B = d940. "slower" = D COSTS that title (ANSWER NOTE; D does not pass). Faster, confirmed or not,
     is reported: the contract's "within d0's spread" is read as "not slower" [I].
   - A6 DOOM 3, 1 + 1: printed, never a verdict (speed_verdict needs two A runs, one on each side of B).
   - A7 layout: pgosum.speed_verdict with A = L (0.1.105), B = C (the candidate), both at d0, for RtCW x16, Quake
     III x16 and TSE. C slower is an ANSWER NOTE (code layout costs it; D's verdicts compare C with C).
   - A8 byte slope (RtCW x16, Quake III x16, all at d0): off / W / white / both. gain = (mean X - mean off) /
     mean off; "beyond off's spread" = mean X - mean off > max(range(off), resolution). The rotation
     (mkcells_def.rotate: off W white both both white W off off W white both) does NOT put off on both sides of
     every arm, so speed_verdict cannot judge it; the arms' mean time positions are printed beside the slopes.
     DECISIONS: W in RtCW under about +2 % -> drop W without asking; +2 % or more -> question 2 in section 4.
     The white arm meets its model slope (RtCW +1.7 % or more [I: bytes/README.md section 8's reviewed lower
     bound for a 12.6 % cut] and beyond off's spread) -> C36 joins the build after next. No picture verdict.
5. FRAMES (problems when a shot is missing or names another build; the answer otherwise). pgosum's computation
   (load_label, diffset) on each TRIPLE d0 / d940 / d0r over the rows stable in all three: d940-specific = the
   pixels d940 differs in from BOTH d0 shots, less those the two d0 shots differ in. 0 px wanted. No verdict
   (ANSWER NOTE) under 90 % stable rows or beyond 1,000 px of d0-d0r noise. The CONTROL (d0, d0 with
   FX_LOD_BIAS=1, d0r) must come out specific, or every frame verdict is void (the comparison is blind).
6. THE KERNEL PAIR, CLOSES, DOOM 3 (oossum.py's parts, ../../perf_1223/icd0106pgo_oos): kmd_before.txt =
   kmd_after.txt and every cell's versions.json the same pair (problems); pgosum.closes_part (DOOM 3 and TSE
   closes from the rings, reported only); pgosum.key_part (a CD key the bench could not put back: a problem);
   DOOM 3's exe one of 1.3.1 aeb70394 / 1.3 7cd77c22 and the same in every cell; no unredacted "guid set to".
7. DECISIONS (section 3.4): D passes iff the D rule holds, no other title is slower, every triple is 0 px
   d940-specific with the control seeing, and RESULT is VALID; B (the lever) per the D gain and the stop rule
   (A1, glidelab's memory walk, is not built: B waits for it either way); W and C36 per A8.

STEP B (round B1: Quake III x16 on P1's Glide 094m f202aa9a, staged by quake3:allours, over the box's ICD 0.1.100)
1. CELLS (problems): a row with status ok, icd_md5 aa5b20e2, and sfstep.judge_row (glide3x = f202aa9a, the row's
   environment carries FX_GLIDE_SHADOWFIFO=<the arm's>, no forced close in the row or the bench's cell log); a
   k<cap> cell's environment carries FX_GLIDE_SHADOWFIFO_CAP=<cap> and an m0 cell's none; every row the same
   frame count (one demo: a lost frame is a problem).
2. THE SHADOW LOGS (problems): sfstep.judge_log on each cell's fetched sflogs/sf_<cell>.log with the cap the cell
   set (an m0 cell must leave none; an armed one must open, run armed at its cap, close and carry bytes); a log
   neither saved nor listed in sflogs/absent.txt is unknown, a problem.
3. THE BOX (problems): regcheck.txt says nothing stored, sfclear.txt none left, every glidelog/<cell>.verdict
   0 Glide error lines, unstage_after.txt's UNSTAGE line clean, the kernel pair as in step A.
4. B1 (the answer). Frame time = 1000 / avg_fps. Per cap: delta = mean(arm) - mean(m0) in ms, u = half the
   range of m0's runs + half the range of the arm's (each at least half a unit of the printed fps).
   calib/README.md's deciders on cap 0, each "under" (delta + u below the line), "over" (delta - u above it) or
   NOT SEPARATED (an ANSWER NOTE): +0.376 ms (under: c_u under 377 cycles, even the every-site trickle clears
   +3 % on both baselines), +0.702 ms (under: c_u under 835 cycles, the batched P3 clears +3 % on both),
   +0.515 ms (over: the trickle fails even on its own baseline). Caps 16384 / 4096 / 1024 against the two
   prediction columns H0 / H1: a cap whose [delta - u, delta + u] lies wholly outside BOTH columns widened by
   0.05 ms is an ANSWER NOTE, and for 4096 or 1024 the DECISION that the model's mode-2 physics is wrong (its P3
   numbers are not used). Every outcome: refit m, c_u and the extra cost on the four caps and re-run
   calib/calib.py's P3 step.

NOT RUN ON SILICON: until run_step.sh runs, this reads only checks/mksyn_def.py's synthetic sets.
"""
import argparse
import collections
import importlib.util
import json
import re
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent                   # perf_1224/defer124
EV = HERE.parents[1]                                      # .../evidence


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P = _load("pgosum_for_defsum", EV / "perf_1223" / "icd0106pgo" / "pgosum.py")
SF = _load("sfstep_for_defsum", EV / "perf_1223" / "glide094m_shadow" / "sfstep.py")
MK = _load("mkcells_def_for_defsum", HERE / "checks" / "mkcells_def.py")


def title_key(name):
    """rt16_d940_3 -> rt16, q3_16_warm -> q3_16, q3_16_k4096_m2_2 -> q3_16 (mkcells_def.NAME's key)"""
    m = MK.NAME.match(name)
    return m.group("key") if m else name


P.title_key = title_key                  # closes_part and key_part read it: this step's names
P.CLOSE_KEYS = ("d3", "tse")

CYC_US = 2004.5                          # .124's Athlon XP, cycles a microsecond
MODEL_DEFER = (90.8, 65.7, 25.1)         # deferrals, state flushes, vertex-work flushes a frame (rt_defer.txt)
D_RULE = 1.5                             # % RtCW d940 over d0 (section 3.4)
D_MODEL = 1.0                            # % "about +1 %": under it the stall model is wrong
A0_SHARE, A0_MS = 0.5, 0.5               # the stop rule: eligible share of the vertex bytes; vertex + emit ms
ABOUT = 0.10                             # "about": within 10 % of a line, said to be near it
W_LINE = 2.0                             # % A8: W in RtCW
WHITE_SLOPE = 1.7                        # % [I] the white arm's model slope (bytes/README.md section 8)
BYTES_CUT = {"W": 12.6, "white": 12.6, "both": 25.2}     # % of the FIFO bytes each arm removes (bytes/README.md)
MODEL_A8 = {"rt16": "model: W +3.40 % (bytes only; +1.7..+3.5 % after the review), W + all colour +6.90 %",
            "q3_16": "model: W +1.71 %, W + all colour +3.37 %"}
KNOB_SUFFIX = " (a test knob: the picture is wrong on purpose)"
SWITCH = re.compile(r"^RETROGL_DEFER=-?\d+ RETROGL_TEST_WDEPTH=-?\d+ RETROGL_TEST_WHITE=-?\d+")
TOTALS = re.compile(r"^RETROGL_DEFER=(-?\d+) totals: deferrals (\d+) \((\d+) KB held\)")
KV = re.compile(r"([A-Za-z_]+(?:/[a-z]+)?)=(-?\d+)")
TAG_C, TAG_L, TAG_P = MK.DLL["C"][2], MK.DLL["L"][2], MK.DLL["P"][2]
KMD_FILES = {r"c:\windows\system32\vcrdd.dll": "vcr_display", r"c:\windows\system32\drivers\vcrmp.sys": "vcr_miniport"}
KMD_LINE = re.compile(r"^(C:\\\S+): ([0-9a-f]{32}) (\d+) B$", re.I)
D3_EXES = {"aeb70394c2fb93a8d16b727c66fcaf38": "1.3.1 (5,836,800 B, the library's)",
           "7cd77c22b38c223ef1047083e374875a": "1.3 (5,832,704 B, what .124 had)"}
GUID = re.compile(rb"guid set to (?!<redacted>)")
# B1: calib/README.md "Predicted mode 2 - m0 for Quake III x16, ms": (H0 lo, hi), (H1 lo, hi)
B1_COLUMNS = {16384: ((0.870, 0.873), (0.946, 0.950)), 4096: ((0.700, 0.711), (0.627, 0.640)),
              1024: ((0.235, 0.259), (0.179, 0.205))}
B1_CAP0 = "+0.17..+0.45 (H0, by c_u = 0.2 b / 0.5 b / b) / +0.12..+0.44 (H1)"
B1_MEASURED_16384 = 0.903                # P1's gate (glide094m_shadow/speed.txt)
COLUMN_SLACK = 0.05
B1_LINES = ((0.376, "under", "c_u under 377 cycles: even the every-site trickle clears +3 % on both baselines"),
            (0.702, "under", "c_u under 835 cycles: the batched P3 clears +3 % on both baselines"),
            (0.515, "over", "c_u over 571 cycles: the trickle fails even on its own baseline - build the batched sites"))


# ---------------------------------------------------------------- the plan
def cell_env(step, rnd, name):
    """the cell's own environment, from the plan (mkcells_def.cell_json's --env pairs)"""
    for r, cells in MK.ROUNDS[step]:
        if r != rnd:
            continue
        for c in cells:
            if c[0] == name:
                out, extra = {}, MK.cell_json(*c)[4]
                for i, x in enumerate(extra):
                    if x == "--env" and i + 1 < len(extra):
                        k, _, v = extra[i + 1].partition("=")
                        out[k] = v
                return out, c[2], c[3]
    raise KeyError(f"{rnd}/{name}")


def env_block(engine):
    """the row engine's `[env K=V ...]` -> {K: V}, or None when the row has none"""
    m = re.search(r"\[env ([^\]]*)\]", engine or "")
    if not m:
        return None
    out = {}
    for tok in m.group(1).split(" "):
        if tok:
            k, _, v = tok.partition("=")
            out[k] = v
    return out


def cells_part(step, gate, glide, problems):
    """-> every {(rnd, cell): (piece, row)} (pgosum's shape: piece = the cell), ok {(rnd, cell)} = no problem"""
    print("== 1. CELLS: every planned cell's row (results.csv), the DLL it loaded and the switches it ran with")
    every, ok = {}, set()
    for p in MK.plan(step):
        if p[0] != "piece":
            continue
        _, rnd, name, dll = p[:4]
        row = P.read_row(gate / f"round_{rnd}" / name / name / "results.csv")
        every[(rnd, name)] = (name, row)
        env, arm, _ = cell_env(step, rnd, name)
        why = []
        if row is None:
            why.append("no results.csv row (the cell never ran, or its piece stopped)")
        else:
            if (row.get("status") or "").strip() != "ok":
                why.append(f"status {row.get('status')!r}")
            try:
                float(row.get("avg_fps") or "")
            except ValueError:
                why.append("no avg_fps")
            if P.stamp_of(row) is None:
                why.append(f"no stamp ({row.get('stamp')!r}): the run cannot be placed in time")
            want = MK.DLL[dll][1][:8]
            if not (row.get("icd_md5") or "").lower().startswith(want):
                why.append(f"icd_md5 {(row.get('icd_md5') or '?')[:8]}, not {dll}'s {want}")
            if step == "A" and glide and not (row.get("glide3x_md5") or "").lower().startswith(glide.lower()):
                why.append(f"glide3x_md5 {(row.get('glide3x_md5') or '?')[:8]}, not the box's {glide}")
            have = env_block(row.get("engine"))
            if have is None:
                why.append("the row's engine has no [env ...] (v56k_bench knob_tag): the arm is not on record")
            else:
                for k, v in env.items():
                    if have.get(k) != v:
                        why.append(f"the row's environment has {k}={have.get(k)!r}, the plan's {k}={v!r}")
                if step == "B":
                    if arm.startswith("k") and "FX_GLIDE_SHADOWFIFO_CAP" not in have:
                        why.append("a k<cap> cell without FX_GLIDE_SHADOWFIFO_CAP in its environment")
                    if arm == "m0" and "FX_GLIDE_SHADOWFIFO_CAP" in have:
                        why.append("an m0 cell with FX_GLIDE_SHADOWFIFO_CAP in its environment")
        if why:
            problems.append(f"round_{rnd}/{name} ({arm}, {dll}): " + "; ".join(why))
        else:
            ok.add((rnd, name))
    n = len(every)
    print(f"  {n} planned cell(s): {len(ok)} whole, {n - len(ok)} with a problem (left out of the speed parts)")
    return every, ok


# ---------------------------------------------------------------- 2: the ICD log (step A)
def want_switch(env):
    b = int(env.get("RETROGL_DEFER") or 0)
    w = int(env.get("RETROGL_TEST_WDEPTH") or 0)
    c = int(env.get("RETROGL_TEST_WHITE") or 0)
    if b > 0 or w or c:
        return f"RETROGL_DEFER={b} RETROGL_TEST_WDEPTH={w} RETROGL_TEST_WHITE={c}" + (KNOB_SUFFIX if w or c else "")
    return None


def read_log(path):
    try:
        return path.read_bytes().decode("latin-1", "replace").splitlines()
    except OSError:
        return None


def switch_check(label, lines, want, dll, problems):
    """problems when the log's switch lines are not the arm's; -> deferral totals (sum, n totals lines)"""
    sw = [l.rstrip() for l in lines if SWITCH.match(l)]
    tot = [TOTALS.match(l) for l in lines]
    tot = [m for m in tot if m]
    if dll == "L":
        want = None                                       # 0.1.105 has no D: it prints none whatever its env
    if want is None and sw:
        problems.append(f"{label}: {len(sw)} switch line(s) ({sw[0][:60]}...) where the arm has D and the knobs off")
    elif want is not None and not sw:
        problems.append(f"{label}: no switch line - the arm wants '{want[:60]}': the switches did not reach the ICD")
    elif want is not None and any(l != want for l in sw):
        bad = next(l for l in sw if l != want)
        problems.append(f"{label}: a switch line '{bad[:80]}' - the arm's is '{want[:80]}'")
    return sum(int(m.group(2)) for m in tot), len(tot), len(sw)


def avg_kv(lines, prefix):
    """the average of every k=v of the lines starting with prefix -> ({key: mean}, n lines)"""
    rows = [dict((k, int(v)) for k, v in KV.findall(l)) for l in lines if l.startswith(prefix)]
    if not rows:
        return {}, 0
    keys = set().union(*rows)
    return {k: statistics.mean(r.get(k, 0) for r in rows) for k in keys}, len(rows)


def i7_part(files, problems, frames_of, arm_of, judged):
    """pgosum.log_part's I7 rule on [(label, path)], through its own blocks/block_facts: a process over
    LINES_FAIL lines or with one line (digits folded) REPEAT_FAIL times is a per-frame writer (log growth)"""
    for label, path in files:
        if not path.is_file():
            problems.append(f"{path.name} is missing (the ICD log of {label})")
            continue
        bl = P.blocks(path.read_bytes().decode("latin-1", "replace"))
        if not bl:
            problems.append(f"{path.name}: no process block")
        facts = [P.block_facts(b) for b in bl]
        for i, f in enumerate(facts, 1):
            fr = frames_of.get(label) if i == len(facts) else None
            per = f", {f['lines'] / fr:.3f} lines a frame over {fr} frames" if fr else ""
            print(f"  {label:22s} {arm_of.get(label, '?'):5s} #{i} {f['exe']:16s} {f['lines']:4d} lines {f['bytes']:6d} B"
                  f"{per}; most repeated x{f['top_n']}: {f['top'][:60]}")
            if f["top_n"] >= P.REPEAT_FAIL or f["lines"] > P.LINES_FAIL:
                if judged:
                    problems.append(f"I7: {label} process #{i} ({f['exe']}) wrote {f['lines']} lines, one of them "
                                    f"x{f['top_n']}: a per-frame writer?")
                else:
                    print(f"      (A0: FX_PROFILE writes its counters every 100 frames by design - printed, not judged)")


def logs_part_a(gate, every, problems, notes):
    print("\n== 2. THE ICD LOG (C:\\retrogl.log after every cell and frame): I7 on every log but A0's; the switch"
          " line; D's totals")
    files, a0_files, arm_of, frames_of = [], [], {}, {}
    for p in MK.plan("A"):
        if p[0] == "piece":
            rnd, name = p[1], p[2]
            label = f"{rnd}/{name}"
            (a0_files if rnd == "a0" else files).append((label, gate / f"icdlog_{rnd}_{name}.log"))
            arm_of[label] = cell_env("A", rnd, name)[1]
            row = every.get((rnd, name), (None, None))[1]
            try:
                frames_of[label] = int((row or {}).get("frames") or 0) or None
            except ValueError:
                frames_of[label] = None
        else:
            label = f"shot_{p[1]}"
            files.append((label, gate / f"icdlog_shot_{p[1]}.log"))
            arm_of[label] = next(a for lab, _t, _d, a in MK.SHOTS["A"] if lab == p[1])
    i7_part(files, problems, frames_of, arm_of, True)
    i7_part(a0_files, problems, frames_of, arm_of, False)
    print("\n  the switch line (fxdd.c:1826) and D's totals (fxtris.c:840):")
    defers = collections.defaultdict(list)          # (title, arm) -> [deferrals of each timed cell with totals]
    nsw = collections.Counter()
    for p in MK.plan("A"):
        if p[0] == "piece":
            rnd, name, dll = p[1], p[2], p[3]
            env, arm, _ = cell_env("A", rnd, name)
            label, path = f"{rnd}/{name}", gate / f"icdlog_{rnd}_{name}.log"
        else:
            label, path, dll = f"shot_{p[1]}", gate / f"icdlog_shot_{p[1]}.log", p[2]
            env = dict(x.split("=", 1) for x in p[5] if "=" in x)
            arm = arm_of[label]
        lines = read_log(path)
        if lines is None:
            continue                                # i7_part reported it missing
        want = want_switch(env)
        d, nt, ns = switch_check(label, lines, want, dll, problems)
        nsw["with" if ns else "without"] += 1
        if want and want.startswith("RETROGL_DEFER=940"):
            print(f"    {label:22s} {arm:5s} {ns} switch line(s); D totals: "
                  + (f"{d} deferral(s) over {nt} context(s)" if nt else "none (no context destroyed: a forced close?)"))
            if nt and p[0] == "piece" and rnd != "a0":
                defers[(title_key(name), arm)].append(d)
    print(f"  {nsw['with']} log(s) with switch lines, {nsw['without']} without (each as its arm wants, or a PROBLEM"
          " below)")
    for key in ("rt16", "q3_16", "q3_32"):
        got = defers.get((key, "d940"), [])
        if got and all(x == 0 for x in got):
            notes.append(f"D did not engage in {key}: 0 deferrals in every d940 cell's totals ({len(got)} cell(s)) -"
                         " its speed is d0's by construction")


def a0_part(gate, every, ok, problems, notes):
    print("\n== 3. A0: B's step-0 counters (B0 lines) and D's counters (DEFER lines), FX_PROFILE=1, untimed")
    res = {}
    for rnd, cells in MK.ROUNDS["A"]:
        if rnd != "a0":
            continue
        for name, key, arm, dll in cells:
            if name.endswith("_warm"):
                continue
            lines = read_log(gate / f"icdlog_a0_{name}.log")
            if lines is None:
                continue
            b0, nb = avg_kv(lines, "B0 f=")
            df, nd = avg_kv(lines, "DEFER f=")
            if not nb:
                problems.append(f"a0/{name}: no B0 line in its ICD log - FX_PROFILE=1 did not reach the ICD, or the"
                                " build has no step-0 counters")
                continue
            if arm == "c940" and not nd:
                problems.append(f"a0/{name}: no DEFER line in its ICD log - D was off or FX_PROFILE did not reach it")
            share = b0.get("eligKB/f", 0) / b0["allKB/f"] if b0.get("allKB/f") else 0.0
            ms = (b0.get("kcyc_vtx/f", 0) + b0.get("kcyc_emit/f", 0)) / CYC_US
            res[(key, arm)] = (share, ms, b0, df, nd)
            print(f"  a0/{name:14s} {nb} B0 line(s): eligible {b0.get('eligKB/f', 0):.0f} of {b0.get('allKB/f', 0):.0f}"
                  f" KB a frame = {share:.3f}; kcyc_vtx {b0.get('kcyc_vtx/f', 0):.0f} + kcyc_emit"
                  f" {b0.get('kcyc_emit/f', 0):.0f} = {ms:.3f} ms a frame; elig/f {b0.get('elig/f', 0):.0f},"
                  f" clipdraws/f {b0.get('clipdraws/f', 0):.0f}, tris/elig {b0.get('tris/elig', 0):.0f}")
            if nd and key == "rt16":   # rt_defer.txt's model is RtCW's
                print(f"      {nd} DEFER line(s): defer/f {df.get('defer/f', 0):.1f} (model {MODEL_DEFER[0]}), pipe"
                      f" {df.get('pipe', 0):.1f} (model {MODEL_DEFER[1]} + {MODEL_DEFER[2]} = {MODEL_DEFER[0]}: both"
                      f" kinds land there in this build), state {df.get('state', 0):.1f} (0 expected), heldB/f"
                      f" {df.get('heldB/f', 0):.0f} - report only")
            elif nd:
                print(f"      {nd} DEFER line(s): defer/f {df.get('defer/f', 0):.1f}, pipe {df.get('pipe', 0):.1f},"
                      f" state {df.get('state', 0):.1f} (0 expected), heldB/f {df.get('heldB/f', 0):.0f} - report"
                      " only (rt_defer.txt models RtCW alone: no model for this title)")
    stop = None
    if ("rt16", "c0") in res:
        share, ms, *_ = res[("rt16", "c0")]
        why = []
        if share < A0_SHARE:
            why.append(f"eligible draws carry {share:.3f} of RtCW's vertex bytes (under about half)")
        if ms < A0_MS:
            why.append(f"kcyc_vtx + kcyc_emit is {ms:.3f} ms a frame (under about 0.5 ms)")
        near = [f"{what} {v:.3f} is within 10 % of {line}" for what, v, line in
                (("the share", share, A0_SHARE), ("the work", ms, A0_MS)) if abs(v - line) <= ABOUT * line]
        stop = bool(why)
        print("  THE STOP RULE (RtCW c0): " + ("MET - " + "; ".join(why) if why else
                                              f"holds (share {share:.3f} >= {A0_SHARE}, {ms:.3f} ms >= {A0_MS})")
              + (" [near the line: " + "; ".join(near) + "]" if near else ""))
        if why:
            notes.append("A0 stop rule met: " + "; ".join(why) + " - do not build B")
    return stop


# ---------------------------------------------------------------- 4: speed (step A)
def runs_of(every, ok, rnd, key, arm):
    """[(name, fps, stamp)] of the round's whole timed cells of one title and arm, and the title's resolution"""
    out, floor = [], 0.0
    for r, cells in MK.ROUNDS["A"]:
        if r != rnd:
            continue
        for name, k, a, _dll in cells:
            if k != key or a != arm or name.endswith("_warm") or (rnd, name) not in ok:
                continue
            row = every[(rnd, name)][1]
            try:
                fps, res, _how = P.run_fps(key, row)
            except (ValueError, TypeError):
                continue
            out.append((name, fps, P.stamp_of(row)))
            floor = max(floor, res)
    return out, floor


def verdict(a, b, key, floor, legend, notes):
    lines, vnotes, v = P.speed_verdict(a, b, key, floor or P.STEP_FPS)
    for l in lines:
        print(l)
    notes.extend(f"{legend}: {n}" for n in vnotes)
    return v


def speed_part(every, ok, notes):
    print("\n== 4. SPEED (A = d0, B = d940 unless said; pgosum.speed_verdict's lines)")
    out = {}
    d0, fl = runs_of(every, ok, "a3", "rt16", "d0")
    d9, fl2 = runs_of(every, ok, "a3", "rt16", "d940")
    print("  A3 RtCW x16 - THE D RULE: d940's mean >= +1.5 % over d0's and every d940 run above d0's median")
    if len(d0) >= 2 and d9:
        f0, f9 = [f for _, f, _ in d0], [f for _, f, _ in d9]
        gain = (statistics.mean(f9) - statistics.mean(f0)) / statistics.mean(f0) * 100.0
        med = statistics.median(f0)
        above = sum(f > med for f in f9)
        rule = gain >= D_RULE - 1e-9 and above == len(f9)
        print(f"    d0 {len(f0)} runs mean {statistics.mean(f0):.3f} median {med:.3f}; d940 {len(f9)} runs mean"
              f" {statistics.mean(f9):.3f}: {gain:+.2f} %, {above} of {len(f9)} d940 runs above d0's median ->"
              f" {'HOLDS' if rule else 'FAILS'}")
        verdict(d0, d9, "rt16", max(fl, fl2), "RtCW x16 (A = d0, B = d940)", notes)
        if not rule:
            notes.append(f"D does NOT pass RtCW's rule: {gain:+.2f} % (want >= +{D_RULE} %), {above} of {len(f9)}"
                         f" d940 runs above d0's median {med:.3f}")
        if gain < D_MODEL:
            near = " (near the line)" if abs(gain - D_MODEL) <= ABOUT * D_MODEL else ""
            notes.append(f"D gains {gain:+.2f} % in RtCW, under about +1 %{near}: the stall model is wrong on the"
                         " card - do not build B on it; read A0 and A1 first")
        out["rt16"] = (rule, gain)
    else:
        print(f"    d0 {len(d0)} run(s), d940 {len(d9)} - no verdict")
        notes.append(f"RtCW x16: d0 {len(d0)} run(s), d940 {len(d9)} - the D rule has no verdict")
        out["rt16"] = (None, None)
    for rnd, key, what in (("a4", "q3_16", "Quake III x16"), ("a4", "q3_32", "Quake III x32"), ("a5", "tse", "TSE x32"),
                           ("a6q", "q2_32", "Quake II x32")):
        a, fa = runs_of(every, ok, rnd, key, "d0")
        b, fb = runs_of(every, ok, rnd, key, "d940")
        print(f"  {rnd.upper()} {what}:")
        v = verdict(a, b, key, max(fa, fb), f"{what} (A = d0, B = d940)", notes)
        out[key] = v
        if v and v[0] == "slower":
            notes.append(f"D COSTS {what}: d940 {v[1]:+.2f} % against d0, beyond d0's spread - D does not pass")
    a, _ = runs_of(every, ok, "a6d", "d3", "d0")
    b, _ = runs_of(every, ok, "a6d", "d3", "d940")
    if a and b:
        print(f"  A6 DOOM 3 640x480x32, 1 + 1 (reported, never a verdict): d0 {a[0][1]:.3f}, d940 {b[0][1]:.3f} fps"
              f" (frames/seconds): {(b[0][1] - a[0][1]) / a[0][1] * 100:+.2f} %")
    else:
        print(f"  A6 DOOM 3: d0 {len(a)} run(s), d940 {len(b)} - nothing to print")
    print("  A7 layout (A = L 0.1.105, B = C the candidate, both at d0):")
    for rnd, key, what in (("a7m", "rt16", "RtCW x16"), ("a7m", "q3_16", "Quake III x16"), ("a7t", "tse", "TSE x32")):
        a, fa = runs_of(every, ok, rnd, key, "L")
        b, fb = runs_of(every, ok, rnd, key, "C")
        lines, vnotes, v = P.speed_verdict(a, b, key, max(fa, fb) or P.STEP_FPS)
        for l in lines:
            print(l)
        for n in vnotes:
            print(f"    (layout, reported: {n})")
        if v and v[0] == "slower":
            notes.append(f"layout (A7) {what}: the candidate C is SLOWER than 0.1.105 at d0 ({v[1]:+.2f} %) - code"
                         " layout costs it; D's A3-A6 verdicts compare C with C, so it does not enter them")
        if v is None and not (a and b):
            print(f"    (layout {what}: L {len(a)} run(s), C {len(b)} - nothing to compare)")
    print("  A8 byte slope (RtCW x16 and Quake III x16, all at d0; the pictures are wrong by design - no picture verdict):")
    slopes = {}
    for key, what in (("rt16", "RtCW x16"), ("q3_16", "Quake III x16")):
        off, f0 = runs_of(every, ok, "a8", key, "off")
        if len(off) < 2:
            print(f"    {what}: off {len(off)} run(s) - no slope")
            continue
        fo = [f for _, f, _ in off]
        mo, spread = statistics.mean(fo), max(max(fo) - min(fo), f0 or P.STEP_FPS)
        t0 = min(s for _, _, s in off)
        pos = lambda rr: statistics.mean((s - t0).total_seconds() / 60 for _, _, s in rr)
        print(f"    {what}: off mean {mo:.3f} (range {max(fo) - min(fo):.3f}, spread used {spread:.3f}), mean time"
              f" {pos(off):+.1f} min; {MODEL_A8[key]}")
        for arm in ("W", "white", "both"):
            x, fx = runs_of(every, ok, "a8", key, arm)
            if not x:
                print(f"      {arm:6s} no run")
                continue
            mx = statistics.mean(f for _, f, _ in x)
            gain = (mx - mo) / mo * 100.0
            beyond = mx - mo > spread + 1e-9
            slopes[(key, arm)] = (gain, beyond)
            print(f"      {arm:6s} {len(x)} runs mean {mx:.3f}: {gain:+.2f} % ({gain / BYTES_CUT[arm]:+.3f} % a % of the"
                  f" FIFO bytes cut, {BYTES_CUT[arm]} % cut), {'beyond' if beyond else 'within'} off's spread; mean"
                  f" time {pos(x):+.1f} min")
    return out, slopes


# ---------------------------------------------------------------- 5: frames (step A)
def frames_part(gate, problems, notes):
    print("\n== 5. FRAMES: each triple d0 / d940 / d0r frozen at demo frame 300, over rows stable in all three"
          " (pgosum's load_label and diffset); 0 px d940-specific wanted")
    shots, loaded, verdicts = gate / "shots", {}, {}

    def get(label):
        if label not in loaded:
            d = shots / label
            if not d.is_dir():
                problems.append(f"shot {label}: missing (no {d.name}/ under shots/ - the frame was never taken)")
                loaded[label] = None
                return None
            try:
                loaded[label] = P.load_label(d)
            except (OSError, ValueError) as e:
                problems.append(f"shot {label}: {e}")
                loaded[label] = None
            tag = P.shot_tag(d)
            if tag != TAG_C:
                problems.append(f"shot {label}: its game log names build {tag or 'none'} (want {TAG_C})")
            try:
                rj = json.loads((d / "run.json").read_text())
                if not rj.get("still_rows"):
                    print(f"  ({label}: trishot's own check says the frame MOVED between its two captures)")
            except (OSError, ValueError):
                pass
        return loaded[label]

    def triple(what, a1, b, a2):
        la, lb, lc = get(a1), get(b), get(a2)
        if not (la and lb and lc):
            notes.append(f"{what}: a frame is missing - no frame verdict")
            print(f"  {what}: {a1}/{b}/{a2}: a frame is missing - no verdict")
            return None
        if not (la[0] == lb[0] == lc[0]):
            notes.append(f"{what}: frame sizes differ {la[0]} {lb[0]} {lc[0]} - no frame verdict")
            print(f"  {what}: frame sizes differ - no verdict")
            return None
        (w, h) = la[0]
        rows = la[2] & lb[2] & lc[2]
        d1, d2, n = P.diffset(lb[1], la[1], w, rows), P.diffset(lb[1], lc[1], w, rows), P.diffset(la[1], lc[1], w, rows)
        spec = (d1 & d2) - n
        line = (f"  {what}: {a1}/{b}/{a2}, {len(rows)} of {h} rows stable in all three; middle vs d0 {len(d1)} px,"
                f" vs d0r {len(d2)} px, d0 vs d0r {len(n)} px (repeat noise, bound {P.NOISE_MAX}); specific {len(spec)} px")
        if len(rows) < P.STABLE_MIN * h:
            print(line + " -> NO VERDICT (too few stable rows)")
            notes.append(f"{what}: only {len(rows)} of {h} rows stable - no frame verdict")
            return None
        if len(n) > P.NOISE_MAX:
            print(line + " -> NO VERDICT (the two d0 shots differ beyond the bound)")
            notes.append(f"{what}: the two d0 shots differ in {len(n)} px, beyond the {P.NOISE_MAX} px bound - no verdict")
            return None
        print(line, end="")
        return spec

    for what, a1, b, a2 in MK.TRIPLES:
        spec = triple(what, a1, b, a2)
        verdicts[what] = None if spec is None else ("DIFFERS" if spec else "SAME")
        if spec is None:
            continue
        if spec:
            ys = sorted({y for _, y in spec})
            print(f" -> DIFFERS; rows {ys[:8]}")
            notes.append(f"{what}: d940 DIFFERS from both d0 shots in {len(spec)} px (rows {ys[:8]}) - D must draw"
                         " d0's frame")
        else:
            print(" -> SAME FRAME")
    a1, b, a2 = MK.CONTROL
    spec = triple("CONTROL (FX_LOD_BIAS=1 as the middle)", a1, b, a2)
    if spec is None:
        notes[-1] += " - so the frame verdicts above are unproven"
        verdicts = {k: None for k in verdicts}
    elif spec:
        print(" -> the comparison sees a LOD-bias change")
    else:
        print(" -> NOTHING: the comparison is blind")
        notes.append("control: FX_LOD_BIAS=1 made no specific pixel - the frame verdicts give no verdict")
        verdicts = {k: None for k in verdicts}
    return verdicts


# ---------------------------------------------------------------- 6: kernel pair, DOOM 3 (oossum.py's parts)
def kmd_part(gate, every, problems, head):
    print(f"\n== {head}. THE KERNEL DRIVER PAIR (vcr-kmd: vcrdd.dll, vcrmp.sys): it must not change during the step")
    reads = {}
    for f in ("kmd_before.txt", "kmd_after.txt"):
        try:
            text = (gate / f).read_text(errors="replace")
        except OSError:
            problems.append(f"{f} is missing (kmd_state.py's read of the kernel pair)")
            continue
        vals = {}
        for line in text.splitlines():
            m = KMD_LINE.match(line.strip())
            if m and m.group(1).lower() in KMD_FILES:
                vals[KMD_FILES[m.group(1).lower()]] = (m.group(2).lower(), int(m.group(3)))
        if "KMD STATE: read" not in text or len(vals) != 2:
            problems.append(f"{f}: kmd_state.py did not read both files (vcrdd.dll, vcrmp.sys)")
            continue
        reads[f] = vals
        print(f"  {f:15s} " + "   ".join(f"{k} {v[0]} {v[1]} B" for k, v in sorted(vals.items())))
    if len(reads) == 2 and reads["kmd_before.txt"] != reads["kmd_after.txt"]:
        problems.append("the kernel driver pair changed during the step (kmd_before.txt / kmd_after.txt)")
    pairs = collections.defaultdict(list)
    for (rnd, name), (piece, row) in every.items():
        if row is None:
            continue
        vj = gate / f"round_{rnd}" / piece / name / "versions.json"
        try:
            files = json.loads(vj.read_text()).get("files") or {}
        except (OSError, ValueError):
            problems.append(f"round_{rnd}/{name}: no readable versions.json (the kernel pair the cell ran on)")
            continue
        pair = tuple(((files.get(k) or {}).get("md5") or "?").lower() for k in ("vcr_display", "vcr_miniport"))
        pairs[pair].append(f"{rnd}/{name}")
    for pair, cells in sorted(pairs.items(), key=lambda kv: -len(kv[1])):
        print(f"  cells' versions.json: vcr_display {pair[0]} vcr_miniport {pair[1]}: {len(cells)} cell(s)")
    if len(pairs) > 1:
        problems.append("the cells ran on more than one kernel driver pair (versions.json): "
                        + "; ".join(f"{p[0][:8]}/{p[1][:8]} x{len(c)}" for p, c in pairs.items()))
    before = reads.get("kmd_before.txt")
    if before and len(pairs) == 1:
        want = (before["vcr_display"][0], before["vcr_miniport"][0])
        if next(iter(pairs)) != want:
            problems.append(f"the cells' kernel pair {next(iter(pairs))[0][:8]}/{next(iter(pairs))[1][:8]} is not the"
                            f" one kmd_state.py read before the step ({want[0][:8]}/{want[1][:8]})")


def d3exe_part(every, problems):
    print("\n== 7b. DOOM 3's exe (the row's game_md5): both arms must run one exe, either build accepted")
    seen = collections.defaultdict(list)
    for (rnd, name), (_piece, row) in every.items():
        if title_key(name) == "d3" and row:
            seen[(row.get("game_md5") or "").lower()].append(f"{rnd}/{name}")
    if not seen:
        print("  no DOOM 3 row")
    for md5, cells in seen.items():
        print(f"  DOOM3.exe {md5 or '?'} = {D3_EXES.get(md5, 'NOT an exe this step knows')}: {len(cells)} cell(s)")
        if md5 not in D3_EXES:
            problems.append(f"DOOM 3 ran an exe the step does not know (game_md5 {md5[:8] or '?'}: {cells[0]} ...)")
    if len(seen) > 1:
        problems.append("the DOOM 3 cells ran more than one DOOM3.exe ("
                        + ", ".join(f"{m[:8] or '?'} x{len(c)}" for m, c in seen.items()) + ")")


def guid_part(gate, problems):
    print("\n== 7c. DOOM 3's 'guid set to' lines: redacted by run_step.sh after every DOOM 3 piece")
    files = [p for p in sorted(gate.glob("round_a6d/**/*")) if p.is_file()]
    files += [p for p in sorted(gate.glob("*")) if p.is_file() and p.suffix.lower() in (".log", ".txt")]
    left = [p for p in files if GUID.search(p.read_bytes())]
    print(f"  {len(files)} file(s) read, {len(left)} with an unredacted line")
    for p in left:
        problems.append(f"{p.relative_to(gate)}: a DOOM 3 'guid set to' line is not redacted")


# ---------------------------------------------------------------- 7: the decisions (step A)
def decisions_a(speed, slopes, frames, stop, problems):
    print("\n== 8. DECISIONS (perf_1223/rtlevers/README.md section 3.4)")
    rt_rule, rt_gain = speed.get("rt16", (None, None))
    others = {k: speed.get(k) for k in ("q3_16", "q3_32", "tse", "q2_32")}
    slower = [k for k, v in others.items() if v and v[0] == "slower"]
    nov = [k for k, v in others.items() if v is None]
    pics = [k for k, v in frames.items() if v != "SAME"]
    why = []
    if rt_rule is not True:
        why.append("RtCW's rule " + ("has no verdict" if rt_rule is None else f"fails ({rt_gain:+.2f} %)"))
    if slower:
        why.append("slower in " + ", ".join(slower))
    if pics:
        why.append("frames not proven the same: " + ", ".join(pics))
    if problems:
        why.append(f"RESULT INVALID ({len(problems)} problem(s))")
    print("  DECISION D: " + ("PASSES - it can be the default in the next ICD; making it .124's system ICD waits for"
                              " your READY, as deploy0104 does" if not why else "does NOT pass - " + "; ".join(why))
          + (f" (no speed verdict for {', '.join(nov)}: those titles do not decide it)" if nov else ""))
    if rt_gain is not None and rt_gain < D_MODEL:
        print("  DECISION B: do not build B on this stall model (D gains under about +1 % in RtCW); read A0 and A1"
              " first")
    elif stop:
        print("  DECISION B: do not build B (A0's stop rule is met)")
    elif stop is None:
        print("  DECISION B: A0 has no RtCW c0 counters - B is not decided here")
    else:
        print("  DECISION B: A0 holds; B step 1 still waits for A1 (glidelab's memory walk, section 3.1 item 4,"
              " is not built)")
    w = slopes.get(("rt16", "W"))
    if w is None:
        print("  DECISION W: no RtCW W slope - not decided")
    else:
        near = " (near the line)" if abs(w[0] - W_LINE) <= ABOUT * W_LINE else ""
        print(f"  DECISION W: " + (f"drop W without asking you (RtCW {w[0]:+.2f} %, under about +2 %){near}"
                                   if w[0] < W_LINE else f"question 2 in section 4 (RtCW {w[0]:+.2f} %, +2 % or more){near}"))
    c = slopes.get(("rt16", "white"))
    if c is None:
        print("  DECISION C36: no RtCW white slope - not decided")
    else:
        meets = c[0] >= WHITE_SLOPE - 1e-9 and c[1]
        print("  DECISION C36: " + (f"joins the build after next (white RtCW {c[0]:+.2f} % >= +{WHITE_SLOPE} %, beyond"
                                    " off's spread)" if meets else
                                    f"not shown (white RtCW {c[0]:+.2f} %{'' if c[1] else ', within off spread'}; the"
                                    f" model slope needs +{WHITE_SLOPE} % beyond off's spread)"))


# ---------------------------------------------------------------- step B
def b_part(gate, every, ok, problems, notes):
    print("\n== 2. THE SHADOW LOGS (sfstep.judge_log at each cell's own cap) and the bench's cell logs (judge_row)")
    logdir = gate / "sflogs"
    absent = set((logdir / "absent.txt").read_text().split()) if (logdir / "absent.txt").is_file() else set()
    base = dict(SF.WANT_KNOBS)
    frames = {}
    for (rnd, name), (piece, row) in every.items():
        env, arm, _ = cell_env("B", rnd, name)
        sfarm = "m0" if arm == "m0" else "m2"
        cap = env.get("FX_GLIDE_SHADOWFIFO_CAP")
        f = logdir / f"sf_{name}.log"
        if f.is_file():
            lines = SF.parse_lines(f.read_text(errors="replace"))
        elif name in absent:
            lines = None
        else:
            lines = "unknown"
        SF.WANT_KNOBS = dict(base, cap=cap if cap is not None else base["cap"])
        try:
            if lines == "unknown":
                lf, ln = ["its shadow log was never fetched (not saved, and not listed absent)"], []
            else:
                lf, ln = SF.judge_log(sfarm, lines, False)
                if cap is not None:   # sfstep's wording assumes the default cap; here the cell's environment set it
                    lf = [x.replace(f"(the cells rely on the default cap={cap}: a stored knob?)",
                                    f"(the cell's environment set cap={cap}: the knob did not reach Glide)")
                          for x in lf]
        finally:
            SF.WANT_KNOBS = base
        lt = (gate / f"round_{rnd}" / name / f"{name}.log")
        lt = lt.read_text(errors="replace") if lt.is_file() else ""
        rf = SF.judge_row(sfarm, env, row, lt, False) if row is not None else []
        why = lf + [x for x in rf if not x.startswith("no results.csv row")]
        if why:
            problems.append(f"round_{rnd}/{name} ({arm}): " + "; ".join(why))
            ok.discard((rnd, name))
        if ln:
            print(f"  round_{rnd}/{name}: NOTE " + "; ".join(ln))
        if row is not None:
            frames[name] = (row.get("frames") or "").strip()
    vals = collections.Counter(frames.values())
    if len(vals) == 1 and "" not in vals:
        print(f"  frames: {next(iter(vals))} in all {len(frames)} row(s)")
    elif frames:
        common = vals.most_common(1)[0][0]
        odd = {k: v for k, v in frames.items() if v != common}
        problems.append("the B1 rows do not all draw the same frames (one demo): "
                        + ", ".join(f"{k}={v or 'none'}" for k, v in sorted(odd.items())) + f" against {common}")
    print("\n== 3. THE BOX: stored shadow knobs, old shadow logs, Glide error lines, the staged Glide, the kernel pair")
    for f, need, what in (("regcheck.txt", re.compile(r"^regcheck: \d+ key\(s\): 0 stored .* 0 unreadable"),
                           "a shadow knob stored on the box, or a key unread"),
                          ("sfclear.txt", re.compile(r"^clear: .*none left$"), "an old shadow log left on the box"),
                          ("unstage_after.txt", re.compile(r"^UNSTAGE: no game-local glide3x\.dll in any"),
                           "the staged Glide not known to be gone")):
        try:
            text = (gate / f).read_text(errors="replace")
        except OSError:
            problems.append(f"{f} is missing ({what}?)")
            continue
        hit = [l for l in text.splitlines() if need.match(l.strip())]
        print(f"  {f}: " + (hit[-1].strip()[:140] if hit else "NOT clean"))
        if not hit:
            problems.append(f"{f}: not clean - {what}")
    for name in ["before"] + [n for (_r, n) in every]:
        v = gate / "glidelog" / f"{name}.verdict"
        try:
            t = v.read_text(errors="replace")
        except OSError:
            problems.append(f"glidelog/{name}.verdict is missing (the Glide logs after it were not read)")
            continue
        if not re.search(rf"glidelog {re.escape(name)}: 0 Glide error line\(s\)(?! - a log)", t):
            if name == "before":
                print(f"  glidelog/before.verdict: {t.strip()[-120:]} (on the box before the step: said, not counted)")
            else:
                problems.append(f"glidelog/{name}.verdict: {t.strip().splitlines()[-1][:140] if t.strip() else 'empty'}")
    print(f"  glidelog: {len(every)} cell verdict(s) read")


def frame_ms(row):
    fps = float(row.get("avg_fps") or "nan")
    return 1000.0 / fps, 1000.0 * 0.05 / (fps * fps)          # the time, half a unit of the printed fps


def b1_part(every, ok, notes):
    print("\n== 4. B1: mode 2 - m0 frame time per cap (ms), against calib/README.md's deciders and columns")
    arms = collections.defaultdict(list)
    for (rnd, name), (_piece, row) in every.items():
        if name.endswith("_warm") or (rnd, name) not in ok or row is None:
            continue
        _env, arm, _ = cell_env("B", rnd, name)
        try:
            arms[arm].append(frame_ms(row))
        except (ValueError, ZeroDivisionError):
            continue
    out = {}
    m0 = arms.get("m0", [])
    if len(m0) < 2:
        print(f"  m0: {len(m0)} run(s) - no B1 answer")
        notes.append(f"B1: m0 has {len(m0)} whole run(s) - no B1 answer")
        return out
    t0 = [t for t, _ in m0]
    h0 = max((max(t0) - min(t0)) / 2, max(r for _, r in m0))
    print(f"  m0 {len(t0)} runs mean {statistics.mean(t0):.4f} ms ({1000 / statistics.mean(t0):.1f} fps), half-range"
          f" {h0:.4f} (P1's gate: 6.475 ms)")
    for cap in MK.CAPS:
        r = arms.get(f"k{cap}", [])
        if len(r) < 2:
            print(f"  cap {cap}: {len(r)} run(s) - no answer")
            notes.append(f"B1 cap {cap}: {len(r)} whole run(s) - no answer")
            continue
        t = [x for x, _ in r]
        ha = max((max(t) - min(t)) / 2, max(x for _, x in r))
        d = statistics.mean(t) - statistics.mean(t0)
        u = h0 + ha
        se = (statistics.variance(t) / len(t) + statistics.variance(t0) / len(t0)) ** 0.5
        out[cap] = (d, u)
        cols = B1_COLUMNS.get(cap)
        desc = f"  cap {cap:5d}: {len(t)} runs, delta {d:+.4f} ms +- {u:.4f} (se {se:.4f})"
        if cols:
            off = [n for n, (lo, hi) in zip(("H0", "H1"), cols)
                   if d + u < lo - COLUMN_SLACK or d - u > hi + COLUMN_SLACK]
            inside = [n for n, (lo, hi) in zip(("H0", "H1"), cols) if lo - COLUMN_SLACK <= d <= hi + COLUMN_SLACK]
            print(desc + f"; H0 {cols[0][0]:+.3f}..{cols[0][1]:+.3f}, H1 {cols[1][0]:+.3f}..{cols[1][1]:+.3f}"
                  + (f" (P1 measured +{B1_MEASURED_16384})" if cap == 16384 else "")
                  + f" -> {'OFF BOTH columns' if len(off) == 2 else 'in ' + (', '.join(inside) or 'neither, not off both')}")
            if len(off) == 2:
                notes.append(f"B1 cap {cap}: delta {d:+.4f} +- {u:.4f} ms lies outside both prediction columns by more"
                             f" than {COLUMN_SLACK} ms")
        else:
            print(desc + f"; predicted {B1_CAP0}")
    return out


def decisions_b(b1, notes):
    print("\n== 5. DECISIONS (perf_1223/rtlevers/README.md section 3.4, B1)")
    if 0 in b1:
        d, u = b1[0]
        for line, good, text in B1_LINES:
            if d + u < line:
                word = "UNDER"
            elif d - u > line:
                word = "OVER"
            else:
                word = None
            if word is None:
                print(f"  DECISION cap 0 against +{line:.3f} ms: NOT SEPARATED (delta {d:+.4f} +- {u:.4f})")
                notes.append(f"B1 cap 0: delta {d:+.4f} +- {u:.4f} ms is not separated from +{line:.3f} ms - that"
                             " decider has no verdict")
            elif word.lower() == good:
                print(f"  DECISION cap 0 {word} +{line:.3f} ms: {text}")
            else:
                print(f"  DECISION cap 0 {word} +{line:.3f} ms: not that row (its row needs {good} +{line:.3f})")
    else:
        print("  DECISION cap 0: no answer (no whole cap 0 runs)")
    wrong = [cap for cap in (4096, 1024) if cap in b1 and all(
        b1[cap][0] + b1[cap][1] < lo - COLUMN_SLACK or b1[cap][0] - b1[cap][1] > hi + COLUMN_SLACK
        for lo, hi in B1_COLUMNS[cap])]
    print("  DECISION mode-2 physics: " + (f"cap {' and '.join(map(str, wrong))} off both prediction columns by more"
                                           f" than {COLUMN_SLACK} ms - the model's mode-2 physics is wrong; its P3"
                                           " numbers are not used" if wrong else
                                           "caps 4096 and 1024 within a prediction column (or no answer)"))
    print("  DECISION every B1 outcome: refit m, c_u and the extra cost on the four caps, and re-run calib/calib.py's"
          " P3 step")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("A", "B"))
    ap.add_argument("gate", type=Path)
    ap.add_argument("--glide", help="the Glide every row must show (8 hex): A the box's system32 Glide, B P1's 094m")
    a = ap.parse_args()
    gate, problems, notes = a.gate, [], []
    print(f"lever D on .124, step {a.step}: {gate}")
    if a.step == "A":
        print(f"  C = {MK.DLL['C'][0]} ({TAG_C}), L = {MK.DLL['L'][0]} ({TAG_L}); arms are cell environments"
              " (checks/mkcells_def.py ENV)")
        print()
        every, ok = cells_part("A", gate, a.glide, problems)
        logs_part_a(gate, every, problems, notes)
        stop = a0_part(gate, every, ok, problems, notes)
        speed, slopes = speed_part(every, ok, notes)
        frames = frames_part(gate, problems, notes)
        P.closes_part(gate, every)                  # == 6. (pgosum.py's)
        P.key_part(gate, every, problems)           # == 7.
        d3exe_part(every, problems)
        guid_part(gate, problems)
        kmd_part(gate, every, problems, "7d")
        decisions_a(speed, slopes, frames, stop, problems)
    else:
        print(f"  ICD {MK.DLL['P'][0]} ({TAG_P}) over P1's Glide {MK.GLIDE_B[0]}, staged beside quake3.exe")
        print()
        if a.glide:
            SF.GLIDE = a.glide.lower()                  # judge_row checks every row's Glide against it
        every, ok = cells_part("B", gate, None, problems)
        b_part(gate, every, ok, problems, notes)
        kmd_part(gate, every, problems, "3b")
        b1 = b1_part(every, ok, notes)
        decisions_b(b1, notes)
    print("\nANSWER NOTES (what the answer says - never a fault of the step):" if notes else "\nANSWER NOTES: none")
    for n in notes:
        print(f"  >>> {n}")
    print("\nPROBLEMS:" if problems else "\nPROBLEMS: none")
    for p in problems:
        print(f"  !!! {p}")
    print("\nRESULT: " + (f"INVALID - {len(problems)} problem(s): the answer above does not stand" if problems else
                          "VALID - every cell, log, frame and check is whole and right: the answer above stands (its"
                          " ANSWER NOTES and DECISIONS are part of it)"))
    print("NOT RUN ON SILICON until run_step.sh runs: lever D's numbers come from .124 only.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
