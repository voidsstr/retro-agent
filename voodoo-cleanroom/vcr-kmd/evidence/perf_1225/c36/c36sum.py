#!/usr/bin/env python3
r"""c36sum.py - the table and the decision of the ICD 0.1.110-c36 step on .124 (clean-room lane, written
2026-12-25; adapted from perf_1224/defer124/defsum.py step A). It reads files only and never talks to the box.
The plan is checks/mkcells_c36.py (every round, cell, arm and frame comes from there, never from the folder, so a
folder cannot shrink the question).

    c36sum.py <step folder run/> [--glide <8 hex>]    --glide: the box's system Glide every row must show
    exit 1 = RESULT: INVALID (a PROBLEMS line)

A run is laid out as run_step.sh writes it: one v56k_aa_round invocation a cell, so a cell's row is
round_<round>/<cell>/<cell>/results.csv, its bench log round_<round>/<cell>/<cell>.log and its piece's kernel ring
round_<round>/<cell>/ring_cfg5.txt; the ICD log of a cell is icdlog_<round>_<cell>.log and of a frame
icdlog_shot_<label>.log; the frames are shots/<label>/ (trishot.py: fb1.png, fb2.png, game.log, run.json).

THREE KINDS OF LINE (as pgosum.py, ../../perf_1223/icd0106pgo):
- PROBLEMS (!!!): the data are not whole or not right. Any one makes RESULT: INVALID and exit 1.
- ANSWER NOTES (>>>): what the answer says when the data are whole - a cost, a no-verdict, a frame that differs,
  C36 not engaging. With no PROBLEMS the RESULT is VALID, whatever they say.
- DECISION: always printed (it is the step's output).

1. CELLS (problems). Every planned cell (warm-ups too) has a row: status ok, an avg_fps, a stamp, icd_md5 = the
   candidate's 94245806, glide3x_md5 = --glide, and the row's engine `[env ...]` carrying EVERY switch of the
   cell's arm with the plan's value (an empty value as `K=`: v56k_bench writes `set K=`, which unsets K). A cell
   with a problem is left out of the speed parts.
2. THE ICD LOG (problems). Every cell's and frame's C:\retrogl.log copy exists; pgosum.log_part's I7 rule (no
   process over 400 lines or with one line x100: a per-frame writer = log growth) on every log but round p's
   (FX_PROFILE writes its counters every 100 frames by design: printed, not judged). THE SWITCH LINE (fxapi.c,
   printed at every context whatever the value): every log has at least one and every one is exactly the arm's
       c36: RETROGL_C36=0 (fxc36.h) - every draw reads the iterated colour (0.1.109-border)
       c36: RETROGL_C36=1 (fxc36.h) - a two-unit draw whose byte colours are all one value takes them ...
   so a cell cannot have run the other arm. THE TOTALS (fxapi.c, at every context's destroy, only when on): a
   C36-off log has none; a C36-on log's totals are summed per cell. 0 draws with the constant in force in every
   c1 cell of a title is an ANSWER NOTE (C36 did not engage: its speed is c0's by construction), not a problem.
   Round p's counters (FX_PROFILE's PROF and STATETEX lines, p0 against p1) are printed, never judged.
3. SPEED. The fps a run counts is pgosum.run_fps (TSE its note's frames over seconds, the rest avg_fps).
   - RtCW 1024x768x16 (round r, THE DECIDING TITLE, 6 + 6 ABBA): c1's mean at least +1.5 % over c0's AND every
     c1 run above c0's median -> the C36 rule HOLDS. pgosum.speed_verdict's line is printed beside it
     (A = c0, B = c1).
   - Quake III x16 and x32 (round q, 4 + 4 each), TSE x32 (round t, 3 + 3), Quake II x32 (round q2, 3 + 3,
     with pgosum's Quake II pair rule): pgosum.speed_verdict with A = c0, B = c1. "slower" = C36 COSTS that
     title (ANSWER NOTE; C36 does not pass). "within c0's spread or faster" is the pass.
4. FRAMES (problems when a shot is missing or names another build; the answer otherwise). pgosum's computation
   (load_label, diffset) on each TRIPLE c0 / c1 / c0r over the rows stable in all three: c1-specific = the
   pixels c1 differs in from BOTH c0 shots, less those the two c0 shots differ in. 0 px wanted (C36 must draw
   the same values). No verdict (ANSWER NOTE) under 90 % stable rows or beyond 1,000 px of c0-c0r noise. The
   CONTROL (c0, c0 with FX_LOD_BIAS=1, c0r) must come out specific, or every frame verdict is void.
5. THE KERNEL PAIR (section 5) and TSE's closes (section 6): kmd_before.txt = kmd_after.txt and every cell's versions.json the same pair
   (problems); pgosum.closes_part (TSE closes from the rings, reported only).
7. DECISION:
   PASS   iff RtCW's rule holds (c1 >= +1.5 % with every c1 run above c0's median), no other title is slower,
          every triple is 0 px c1-specific with the control seeing, no I7 log growth, and RESULT is VALID;
   NO-GO  when RtCW's c1 gain is under +1 % (C36's byte cut does not buy speed on the card: do not make it the
          default; the white arm of perf_1224/defer124 A8 is then not what C36 delivers);
   else   does NOT pass, and not a NO-GO (between +1 % and +1.5 %, or a frame / another title / the data):
          the reason is printed.
   The expectation, a MODEL and not a measurement: at most what A8's white knob bought (RtCW +3.26 %, Quake III
   +2.08 %), as C36 removes the same 4 of 36 bytes a vertex only on the draws it can prove are one colour.

NOT RUN ON SILICON: until run_step.sh runs, this reads only checks/mksyn_c36.py's synthetic sets.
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
HERE = Path(__file__).resolve().parent                   # perf_1225/c36
EV = HERE.parents[1]                                      # .../evidence


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P = _load("pgosum_for_c36sum", EV / "perf_1223" / "icd0106pgo" / "pgosum.py")
MK = _load("mkcells_c36_for_c36sum", HERE / "checks" / "mkcells_c36.py")


def title_key(name):
    """rt16_c1_3 -> rt16, q3_16_warm -> q3_16 (mkcells_c36.NAME's key)"""
    m = MK.NAME.match(name)
    return m.group("key") if m else name


P.title_key = title_key                  # closes_part reads it: this step's names
P.CLOSE_KEYS = ("tse",)

C36_RULE = 1.5                           # % RtCW c1 over c0
C36_NOGO = 1.0                           # % under it: NO-GO
EXPECT = "RtCW +3.26 %, Quake III +2.08 % at most (A8's white knob, perf_1224/defer124) - a model, not a measurement"
SWITCH_TEXT = {0: "c36: RETROGL_C36=0 (fxc36.h) - every draw reads the iterated colour (0.1.109-border)",
               1: "c36: RETROGL_C36=1 (fxc36.h) - a two-unit draw whose byte colours are all one value takes them"
                  " from the constant register, chosen in a texture setup that is pending anyway"}
SWITCH = re.compile(r"^c36: RETROGL_C36=")
TOTALS = re.compile(r"^c36 totals: (\d+) pipeline run\(s\), (\d+) eligible, (\d+) of them one colour; (\d+) setup\(s\)"
                    r" asked for the constant, (\d+) put it in force; (\d+) setup\(s\) redone for a draw that was not"
                    r" one colour \(the validations C36 adds\), (\d+) constant rewrite\(s\); (\d+) draw\(s\) with the"
                    r" constant in force")
TOTAL_NAMES = ("runs", "eligible", "one_colour", "asked", "in_force", "redone", "rewrites", "cdraws")
PROF = re.compile(r"^(PROF|STATETEX) ")
TAG_C = MK.DLL["C"][2]
KMD_FILES = {r"c:\windows\system32\vcrdd.dll": "vcr_display", r"c:\windows\system32\drivers\vcrmp.sys": "vcr_miniport"}
KMD_LINE = re.compile(r"^(C:\\\S+): ([0-9a-f]{32}) (\d+) B$", re.I)
OTHERS = (("q", "q3_16", "Quake III x16"), ("q", "q3_32", "Quake III x32"), ("t", "tse", "TSE x32"),
          ("q2", "q2_32", "Quake II x32"))


# ---------------------------------------------------------------- the plan
def cell_env(rnd, name):
    """the cell's own environment, from the plan (mkcells_c36.cell_json's --env pairs), its arm, its dll"""
    for r, cells in MK.ROUNDS:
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


def cells_part(gate, glide, problems):
    """-> every {(rnd, cell): (piece, row)} (pgosum's shape: piece = the cell), ok {(rnd, cell)} = no problem"""
    print("== 1. CELLS: every planned cell's row (results.csv), the DLL it loaded and the switches it ran with")
    every, ok = {}, set()
    for p in MK.plan():
        if p[0] != "piece":
            continue
        _, rnd, name, dll = p[:4]
        row = P.read_row(gate / f"round_{rnd}" / name / name / "results.csv")
        every[(rnd, name)] = (name, row)
        env, arm, _ = cell_env(rnd, name)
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
            if glide and not (row.get("glide3x_md5") or "").lower().startswith(glide.lower()):
                why.append(f"glide3x_md5 {(row.get('glide3x_md5') or '?')[:8]}, not the box's {glide}")
            have = env_block(row.get("engine"))
            if have is None:
                why.append("the row's engine has no [env ...] (v56k_bench knob_tag): the arm is not on record")
            else:
                for k, v in env.items():
                    if have.get(k) != v:
                        why.append(f"the row's environment has {k}={have.get(k)!r}, the plan's {k}={v!r}")
        if why:
            problems.append(f"round_{rnd}/{name} ({arm}, {dll}): " + "; ".join(why))
        else:
            ok.add((rnd, name))
    n = len(every)
    print(f"  {n} planned cell(s): {len(ok)} whole, {n - len(ok)} with a problem (left out of the speed parts)")
    return every, ok


# ---------------------------------------------------------------- 2: the ICD log
def read_log(path):
    try:
        return path.read_bytes().decode("latin-1", "replace").splitlines()
    except OSError:
        return None


def switch_check(label, lines, on, problems):
    """problems when the log's switch / totals lines are not the arm's -> (summed totals or None, n totals, n sw)"""
    sw = [l.rstrip() for l in lines if SWITCH.match(l)]
    tot = [m for m in (TOTALS.match(l.rstrip()) for l in lines) if m]
    bad_tot = [l.rstrip() for l in lines if l.startswith("c36 totals:") and not TOTALS.match(l.rstrip())]
    want = SWITCH_TEXT[1 if on else 0]
    if not sw:
        problems.append(f"{label}: no c36 switch line - the ICD that wrote this log is not 0.1.110-c36, or no"
                        " context was made")
    elif any(l != want for l in sw):
        bad = next(l for l in sw if l != want)
        problems.append(f"{label}: a switch line '{bad[:90]}' - the arm's is '{want[:90]}'")
    if bad_tot:
        problems.append(f"{label}: a c36 totals line this step cannot read: '{bad_tot[0][:90]}'")
    if not on and tot:
        problems.append(f"{label}: {len(tot)} c36 totals line(s) in a C36-off log (they print only when C36 is on)")
    if on and tot:
        s = [sum(int(m.group(i + 1)) for m in tot) for i in range(len(TOTAL_NAMES))]
        return dict(zip(TOTAL_NAMES, s)), len(tot), len(sw)
    return None, len(tot), len(sw)


def i7_part(files, problems, frames_of, arm_of, judged):
    """pgosum.log_part's I7 rule on [(label, path)], through its own blocks/block_facts: a process over
    LINES_FAIL lines or with one line (digits folded) REPEAT_FAIL times is a per-frame writer (log growth)"""
    grew = False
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
            print(f"  {label:22s} {arm_of.get(label, '?'):3s} #{i} {f['exe']:16s} {f['lines']:4d} lines {f['bytes']:6d} B"
                  f"{per}; most repeated x{f['top_n']}: {f['top'][:60]}")
            if f["top_n"] >= P.REPEAT_FAIL or f["lines"] > P.LINES_FAIL:
                if judged:
                    grew = True
                    problems.append(f"I7: {label} process #{i} ({f['exe']}) wrote {f['lines']} lines, one of them "
                                    f"x{f['top_n']}: a per-frame writer (log growth)?")
                else:
                    print("      (round p: FX_PROFILE writes its counters every 100 frames by design - printed, not judged)")
    return grew


def logs_part(gate, every, problems, notes):
    print("\n== 2. THE ICD LOG (C:\\retrogl.log after every cell and frame): I7 on every log but round p's; the c36"
          " switch line; C36's totals")
    files, p_files, arm_of, frames_of = [], [], {}, {}
    for p in MK.plan():
        if p[0] == "piece":
            rnd, name = p[1], p[2]
            label = f"{rnd}/{name}"
            (p_files if rnd in MK.COUNTERS else files).append((label, gate / f"icdlog_{rnd}_{name}.log"))
            arm_of[label] = cell_env(rnd, name)[1]
            row = every.get((rnd, name), (None, None))[1]
            try:
                frames_of[label] = int((row or {}).get("frames") or 0) or None
            except ValueError:
                frames_of[label] = None
        else:
            label = f"shot_{p[1]}"
            files.append((label, gate / f"icdlog_shot_{p[1]}.log"))
            arm_of[label] = next(a for lab, _t, _d, a in MK.SHOTS if lab == p[1])
    grew = i7_part(files, problems, frames_of, arm_of, True)
    i7_part(p_files, problems, frames_of, arm_of, False)
    print("\n  the c36 switch line and C36's totals (fxapi.c):")
    cdraws = collections.defaultdict(list)          # title -> [constant draws of each timed c1 cell]
    profs = {}
    nsw = collections.Counter()
    for p in MK.plan():
        if p[0] == "piece":
            rnd, name = p[1], p[2]
            arm = cell_env(rnd, name)[1]
            label, path = f"{rnd}/{name}", gate / f"icdlog_{rnd}_{name}.log"
        else:
            rnd, name = None, None
            label, path = f"shot_{p[1]}", gate / f"icdlog_shot_{p[1]}.log"
            arm = arm_of[label]
        lines = read_log(path)
        if lines is None:
            continue                                # i7_part reported it missing
        on = MK.ON[arm]
        t, nt, ns = switch_check(label, lines, on, problems)
        nsw[ns > 0] += 1
        if on:
            print(f"    {label:22s} {arm:3s} {ns} switch line(s); totals: "
                  + (" ".join(f"{k} {v}" for k, v in t.items()) + f" over {nt} context(s)" if t
                     else "none (no context destroyed: a forced close?)"))
            if t and p[0] == "piece" and rnd not in MK.COUNTERS and not name.endswith("_warm"):
                cdraws[title_key(name)].append(t["cdraws"])
        if p[0] == "piece" and rnd in MK.COUNTERS and not name.endswith("_warm"):
            profs[(title_key(name), arm)] = [l.rstrip() for l in lines if PROF.match(l)]
    print(f"  {nsw[True]} log(s) with the switch line, {nsw[False]} without (a PROBLEM above each)")
    for key in ("rt16", "q3_16", "q3_32", "tse", "q2_32"):
        got = cdraws.get(key, [])
        if got and all(x == 0 for x in got):
            notes.append(f"C36 did not engage in {key}: 0 draws with the constant in force in every c1 cell's totals"
                         f" ({len(got)} cell(s)) - its speed is c0's by construction")
    print("\n  round p (FX_PROFILE=1, untimed): the counters, p0 against p1 - printed, never judged")
    for key in ("rt16", "q3_16", "q3_32"):
        for arm in ("p0", "p1"):
            ls = profs.get((key, arm))
            if ls is None:
                print(f"    {key} {arm}: no log")
                continue
            st = [l for l in ls if l.startswith("STATETEX ")]
            pr = [l for l in ls if l.startswith("PROF ")]
            print(f"    {key} {arm}: {len(pr)} PROF line(s), {len(st)} STATETEX line(s)"
                  + (f"; last STATETEX: {st[-1][:120]}" if st else ""))
    return grew


# ---------------------------------------------------------------- 3: speed
def runs_of(every, ok, rnd, key, arm):
    """[(name, fps, stamp)] of the round's whole timed cells of one title and arm, and the title's resolution"""
    out, floor = [], 0.0
    for r, cells in MK.ROUNDS:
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
    print("\n== 3. SPEED (A = c0, B = c1; pgosum.speed_verdict's lines)")
    out = {}
    c0, fl = runs_of(every, ok, "r", "rt16", "c0")
    c1, fl2 = runs_of(every, ok, "r", "rt16", "c1")
    print("  RtCW x16 - THE C36 RULE: c1's mean >= +1.5 % over c0's and every c1 run above c0's median")
    if len(c0) >= 2 and c1:
        f0, f1 = [f for _, f, _ in c0], [f for _, f, _ in c1]
        gain = (statistics.mean(f1) - statistics.mean(f0)) / statistics.mean(f0) * 100.0
        med = statistics.median(f0)
        above = sum(f > med for f in f1)
        rule = gain >= C36_RULE - 1e-9 and above == len(f1)
        print(f"    c0 {len(f0)} runs mean {statistics.mean(f0):.3f} median {med:.3f}; c1 {len(f1)} runs mean"
              f" {statistics.mean(f1):.3f}: {gain:+.2f} %, {above} of {len(f1)} c1 runs above c0's median ->"
              f" {'HOLDS' if rule else 'FAILS'}")
        verdict(c0, c1, "rt16", max(fl, fl2), "RtCW x16 (A = c0, B = c1)", notes)
        if not rule:
            notes.append(f"C36 does NOT pass RtCW's rule: {gain:+.2f} % (want >= +{C36_RULE} %), {above} of {len(f1)}"
                         f" c1 runs above c0's median {med:.3f}")
        out["rt16"] = (rule, gain)
    else:
        print(f"    c0 {len(c0)} run(s), c1 {len(c1)} - no verdict")
        notes.append(f"RtCW x16: c0 {len(c0)} run(s), c1 {len(c1)} - the C36 rule has no verdict")
        out["rt16"] = (None, None)
    for rnd, key, what in OTHERS:
        a, fa = runs_of(every, ok, rnd, key, "c0")
        b, fb = runs_of(every, ok, rnd, key, "c1")
        print(f"  round {rnd} {what}:")
        v = verdict(a, b, key, max(fa, fb), f"{what} (A = c0, B = c1)", notes)
        out[key] = v
        if v and v[0] == "slower":
            notes.append(f"C36 COSTS {what}: c1 {v[1]:+.2f} % against c0, beyond c0's spread - C36 does not pass")
    return out


# ---------------------------------------------------------------- 4: frames
def frames_part(gate, problems, notes):
    print("\n== 4. FRAMES: each triple c0 / c1 / c0r frozen at demo frame 300, over rows stable in all three"
          " (pgosum's load_label and diffset); 0 px c1-specific wanted")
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
        line = (f"  {what}: {a1}/{b}/{a2}, {len(rows)} of {h} rows stable in all three; middle vs c0 {len(d1)} px,"
                f" vs c0r {len(d2)} px, c0 vs c0r {len(n)} px (repeat noise, bound {P.NOISE_MAX}); specific {len(spec)} px")
        if len(rows) < P.STABLE_MIN * h:
            print(line + " -> NO VERDICT (too few stable rows)")
            notes.append(f"{what}: only {len(rows)} of {h} rows stable - no frame verdict")
            return None
        if len(n) > P.NOISE_MAX:
            print(line + " -> NO VERDICT (the two c0 shots differ beyond the bound)")
            notes.append(f"{what}: the two c0 shots differ in {len(n)} px, beyond the {P.NOISE_MAX} px bound - no verdict")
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
            notes.append(f"{what}: c1 DIFFERS from both c0 shots in {len(spec)} px (rows {ys[:8]}) - C36 must draw"
                         " c0's frame")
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


# ---------------------------------------------------------------- 5: kernel pair
def kmd_part(gate, every, problems):
    print("\n== 5. THE KERNEL DRIVER PAIR (vcr-kmd: vcrdd.dll, vcrmp.sys): it must not change during the step")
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


# ---------------------------------------------------------------- 6: the decision
def decision(speed, frames, grew, problems):
    """-> 'PASS', 'NO-GO' or 'NOT-PASS' (printed with its reasons)"""
    print("\n== 7. DECISION")
    rt_rule, rt_gain = speed.get("rt16", (None, None))
    others = {k: speed.get(k) for _r, k, _w in OTHERS}
    slower = [k for k, v in others.items() if v and v[0] == "slower"]
    nov = [k for k, v in others.items() if v is None]
    pics = [k for k, v in frames.items() if v != "SAME"]
    why = []
    if rt_rule is not True:
        why.append("RtCW's rule " + ("has no verdict" if rt_rule is None else f"fails ({rt_gain:+.2f} %)"))
    if slower:
        why.append("slower in " + ", ".join(slower))
    if nov:
        why.append("no speed verdict for " + ", ".join(nov))
    if pics:
        why.append("frames not proven the same: " + ", ".join(pics))
    if grew:
        why.append("log growth (I7)")
    if problems:
        why.append(f"RESULT INVALID ({len(problems)} problem(s))")
    if rt_gain is not None and rt_gain < C36_NOGO and not problems:
        word = "NO-GO"
        print(f"  DECISION C36: NO-GO - RtCW c1 {rt_gain:+.2f} % against c0, under +{C36_NOGO} %: the byte cut does"
              " not buy speed on the card; RETROGL_C36 stays off and is not made a default"
              + (f" (also: {'; '.join(w for w in why if not w.startswith('RtCW'))})" if len(why) > 1 else ""))
    elif not why:
        word = "PASS"
        print(f"  DECISION C36: PASSES - RtCW c1 {rt_gain:+.2f} % with every c1 run above c0's median, no other title"
              " slower, every triple 0 px with the control seeing, no log growth: RETROGL_C36=1 can be the default"
              " in the next ICD; making it .124's system ICD waits for your READY, as deploy0104 does")
    else:
        word = "NOT-PASS"
        print("  DECISION C36: does NOT pass - " + "; ".join(why)
              + (" (not a NO-GO: RtCW's gain is +1 % or more)" if rt_gain is not None and rt_gain >= C36_NOGO else ""))
    print(f"  (expected best case, {EXPECT})")
    return word


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gate", type=Path)
    ap.add_argument("--glide", help="the Glide every row must show (8 hex): the box's system32 Glide")
    a = ap.parse_args(argv)
    gate, problems, notes = a.gate, [], []
    print(f"ICD 0.1.110-c36 on .124: {gate}")
    print(f"  C = {MK.DLL['C'][0]} ({TAG_C}); arms are cell environments (checks/mkcells_c36.py ENV): c0 RETROGL_C36=0,"
          " c1 RETROGL_C36=1")
    print()
    every, ok = cells_part(gate, a.glide, problems)
    grew = logs_part(gate, every, problems, notes)
    speed = speed_part(every, ok, notes)
    frames = frames_part(gate, problems, notes)
    P.closes_part(gate, every)                  # == 6. CLOSES (pgosum.py's; TSE only here)
    kmd_part(gate, every, problems)
    word = decision(speed, frames, grew, problems)
    print("\nANSWER NOTES (what the answer says - never a fault of the step):" if notes else "\nANSWER NOTES: none")
    for n in notes:
        print(f"  >>> {n}")
    print("\nPROBLEMS:" if problems else "\nPROBLEMS: none")
    for p in problems:
        print(f"  !!! {p}")
    print(f"\nDECISION: {word}")
    print("RESULT: " + (f"INVALID - {len(problems)} problem(s): the answer above does not stand" if problems else
                        "VALID - every cell, log, frame and check is whole and right: the answer above stands (its"
                        " ANSWER NOTES and DECISION are part of it)"))
    print("NOT RUN ON SILICON until run_step.sh runs: C36's numbers come from .124 only.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
