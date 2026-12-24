#!/usr/bin/env python3
r"""sfstep.py - the 094n shadow-FIFO P2 step's chores and verdicts (clean-room lane, OUR h5 Glide on .124, fork
voidsstr/retro3dfx-glide branch retro3dfx-094n-trickle 6d23793 = 185e733 + the reviews' log fields; 2026-12-24). HOST-TESTED ONLY: NOT RUN.

Every cell sets FX_GLIDE_SHADOWFIFO_LOG=C:\RETRO_AGENT\cr\sf_<cell>.log (mkcells.py). The DLL appends a line
there when the switch asks for the shadow - `at=open`, `at=close`, `at=reopen` - and writes NOTHING when the
switch is 0. The lines are h5shadow.h's h5sfFormat, version 2 in 094n: golden_lines.txt beside this file holds
what the TRUE glue writes (tests/python/test_h5_shadowglue_p2.py generates it and keeps it current), and the
selftest judges those lines, never a format made up here.

The box chores are P1's, AS COMMITTED (../../perf_1223/glide094m_shadow/sfstep.py, md5 checked at import): they
read and delete only the cells' own logs and never judge an arm:

  sfstep.py files <cells.json|shots.json>...   every log path under C:\RETRO_AGENT\cr, sf_<cell>.log, one per
                                               cell, and each cell's FX_GLIDE_SHADOWFIFO its arm's; exit 1 otherwise
  sfstep.py regcheck [--host H]                READ-ONLY: no FX_GLIDE_SHADOWFIFO* value stored where hwcGetenv or
                                               a reboot's environment would hand it to a game (P1's)
  sfstep.py clear [--host H] <files>...        each cell's old log deleted and listed gone (P1's)
  sfstep.py fetch <dir> [--host H] <files>...  each cell's log DOWNLOADed and deleted on the box (P1's)
  sfstep.py glidelog <dir> <tag> [--host H]    the Glide error lines in the ICD's and our Glide's logs (P1's)
  sfstep.py judge <logdir> <root> <files>...   the verdict per cell (below); exit 1 on any FAIL
  sfstep.py closed <logdir> <cell> <files>...  after a capture: exit 1 when an armed capture left no at=close line
  sfstep.py forced <root> <files>...           after a round: exit 1 when an ARMED cell's log says FORCE-killed,
                                               WEDGE or hung-unkillable
  sfstep.py p2 <logdir> <root> <files>...      P2's reading (below): exit 1 when a title's split of the bytes is
                                               outside the prediction's range, its bytes a frame are not P1's, or
                                               it cannot be read
  sfstep.py selftest                           every verdict on the TRUE glue's lines and synthetic rows; no network
  sfstep.py --plan                             what each chore asks the box; no connection

THE VERDICT PER CELL (judge):
  * m0: NO log;
  * m1: an `at=open` and an `at=close` (or `at=reopen`) line; every line `h5shadow v2 mode=1 armed=1 refused=-
    badknob=0`, `tsc` > 0 (the TSC's rate, measured at the open), `fence` > 0, and the knobs the cell asked for
    (alias, cap, slice, lead, bw: the defaults 1, 16384, 896, 940, 230 unless the cell's own environment sets
    FX_GLIDE_SHADOWFIFO_ALIAS / _CAP, as Unreal Gold's do); an aliased open `views` > 0. A close line: bytes
    carried, no packet-end drain (mode 3's path), `disarm=-` (a disarm MID-RUN fails: the rest ran direct), and
    over the cell's close lines at least one trickle copy (`trickle_copies` > 0: mode 1 that never trickled is not
    the arm). `discards` > 0 is a NOTE;
  * every cell: its results.csv row ok with an avg_fps, the Glide it loaded this step's 415b3dda, the row's
    environment carrying the cell's FX_GLIDE_SHADOWFIFO value, no WEDGE / FORCE / hung / Traceback / wrong- line;
  * per title with a fixed demo (Quake II, Quake III, RtCW): every cell's frame count present and the same.

P2'S READING (p2), per title: the arms' fps (ABBA pairs), the change m1 against m0 (the means, and the mean of the
adjacent pairs with its spread), the off arm's own spread, the SIMULATOR'S PREDICTION for this build
(results/predictions.json from predict_p2.py: the `built` arm - 094n's cap and L - central A, the range within
the 1-point tolerance and over the five NO-GO calibrations; Unreal Gold reads `built_ug` on the UT 436 trace),
and the SPLIT: the share of the bytes the m1 cells' close lines carried at Glide's sites (bytes_trickle) against
forced (bytes_forced: the cap and the alias window) and the sync drains (bytes_sync), against the prediction's.
The split passes when the measured site share lies inside the prediction's site share over the calibrations within
the tolerance, widened by 2 points (P1's mode-2 logs split within 0.3 points of the simulator's demo frames; review
2026-12-24 - a 10-point window around the central split could not catch a weak trickle); a split outside it, a
bytes-a-frame more than 10 % from what P1's committed mode-2 cells carried for the same demo (RtCW, Quake III: the
stream is the same in every mode), or a title with no m1 log, is exit 1. Also printed: the slow copies' share of the
timed copies, and the per-copy cost the trickle's own timing shows (cyc_trickle, 6d23793) - (cyc_trickle - its
stores' time at 3746.4 MB/s) / trickle_copies - read against the re-calibration's worlds (A <= 350 cycles, B >= 450),
a second reading independent of fps. For RtCW it says which world the cell supports, from the ABBA PAIRS - their
mean change and its 95 % interval (t with n-1 degrees of freedom; the off arm's range is only printed, as drift):
  * central  (the pairs' mean >= +3 % and the interval above +1.5 %): build P3. The `built` arm predicts +5.2 %;
             at the as-built cost (predict_p2.py's built_cost arms, +100..+300 cycles a copy) +3.8 to +4.7 %;
  * NO-GO    (the mean <= +1.5 % and the interval below +3 %): close the line (the NO-GO calibrations: -2.1 to +0.5 %);
  * undecided otherwise - more RtCW pairs.
Speed is REPORTED, never judged: the step's exit does not depend on it.
"""
import argparse
import asyncio
import csv
import hashlib
import importlib.util
import json
import re
import statistics
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
P1_SF = HERE.parent.parent / "perf_1223" / "glide094m_shadow" / "sfstep.py"
P1_SF_MD5 = "b02dfcb18671beeeeea24cc3b8f75341"


def _p1():
    if hashlib.md5(P1_SF.read_bytes()).hexdigest() != P1_SF_MD5:
        raise SystemExit(f"sfstep.py: {P1_SF} is not the committed P1 file (md5) - its box chores are not known")
    spec = importlib.util.spec_from_file_location("sfstep_p1", P1_SF)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P1 = _p1()
HOST, CR = P1.HOST, P1.CR
GLIDE = "415b3dda"
ARM_VALUE = {"m0": "0", "m1": "1"}
DEFAULT_KNOBS = {"alias": "1", "cap": "16384", "slice": "896", "lead": "940", "bw": "230"}
MIDRUN_DISARM = P1.MIDRUN_DISARM
GOLDEN = HERE / "golden_lines.txt"
PRED = HERE / "results" / "predictions.json"
NAME = re.compile(r"^(?P<t>.+?)_(?:(?P<arm>m[01])_(?P<n>\d+)|warm\d*)$")
LOGNAME = P1.LOGNAME
FIXED_FRAMES = {"q2", "q3_16", "rt16"}
# title prefix -> (predict_p2.py's title, its arm)
PRED_OF = {"rt16": ("rt", "built"), "q3_16": ("q3", "built"), "tse": ("tse", "built"), "ug": ("ut", "built_ug")}
# the split: the measured site share must lie inside the prediction's site share over the calibrations within the
# tolerance (site_pct_range), widened by SPLIT_TOL_PP. Review 2026-12-24: 10 points around the central split was ~30x
# the agreement P1's own data shows - its mode-2 logs (the whole run, loading included) and the simulator's demo frames
# split within 0.3 points (RtCW sync 2.6 against 2.9 %, Quake III 4.8 against 4.6 %) - so it could not catch a trickle
# sending far less than the policy allows
SPLIT_TOL_PP = 2.0
GO_P3_PCT, CLOSE_PCT = 3.0, 1.5
# the bytes a frame: an m1 cell's close lines must carry what P1's mode-2 cells carried for the same demo (the stream
# is the same in every mode), within BYTES_TOL - a log that misses bytes, or another stream (an ICD that moved on)
BYTES_TOL = 0.10
P1_DIR = P1_SF.parent
P1_ROUND = {"rt16": "rt", "q3_16": "q3"}
# the per-copy cost the trickle's own timing shows (cyc_trickle), against the re-calibration's two worlds: A charges a
# copy call ~35 cycles (plus what 094n's path adds, ~150-250 cycles [I], review 2026-12-24), B ~550-675
COPY_MBPS = 3746.4            # shadowsim2's measured cached copy rate (ringcost): the stores' own time
COST_A_MAX, COST_B_MIN = 350.0, 450.0
# Student's t, two-sided 95 %, by degrees of freedom (the ABBA pairs' interval)
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228}


# --------------------------------------------------------------------------- the cells
def load(files):
    """[(name, round file stem, arm, env dict)] for every cell of the cells or shots files"""
    out = []
    for f in files:
        f = Path(f)
        for c in json.loads(f.read_text()):
            name, extra = c[0], c[4]
            if f.name == "shots.json":
                arm = c[3]
            else:
                m = NAME.match(name)
                arm = m.group("arm") if m and m.group("arm") else "m0"
            env = {}
            for i, x in enumerate(extra):
                if x == "--env" and i + 1 < len(extra):
                    k, _, v = extra[i + 1].partition("=")
                    env[k] = v
            out.append((name, f.stem, arm, env))
    return out


def want_knobs(env):
    """the knobs an armed line must show: the defaults, unless the cell's own environment sets ALIAS or CAP"""
    w = dict(DEFAULT_KNOBS)
    if "FX_GLIDE_SHADOWFIFO_ALIAS" in env:
        w["alias"] = env["FX_GLIDE_SHADOWFIFO_ALIAS"]
    if "FX_GLIDE_SHADOWFIFO_CAP" in env:
        v = env["FX_GLIDE_SHADOWFIFO_CAP"]
        w["cap"] = str(int(v, 16) if v.lower().startswith("0x") else int(v))
    return w


def do_files(files):
    bad, seen = [], set()
    cells = load(files)
    for name, rnd, arm, env in cells:
        p = env.get("FX_GLIDE_SHADOWFIFO_LOG", "")
        folder, _, base = p.rpartition("\\")
        if folder.lower() != CR.lower() or base.lower() != f"sf_{name}.log".lower() or not LOGNAME.match(base):
            bad.append(f"{rnd}/{name}: log {p!r} is not {CR}\\sf_{name}.log")
        if base.lower() in seen:
            bad.append(f"{rnd}/{name}: log {base} named twice")
        seen.add(base.lower())
        if env.get("FX_GLIDE_SHADOWFIFO") != ARM_VALUE.get(arm):
            bad.append(f"{rnd}/{name}: FX_GLIDE_SHADOWFIFO={env.get('FX_GLIDE_SHADOWFIFO')!r}, arm {arm}")
        for k in env:
            if k.startswith("FX_GLIDE_SHADOWFIFO_") and k not in ("FX_GLIDE_SHADOWFIFO_LOG", "FX_GLIDE_SHADOWFIFO_ALIAS",
                                                                  "FX_GLIDE_SHADOWFIFO_CAP"):
                bad.append(f"{rnd}/{name}: {k} - a knob this step does not judge")
    for b in bad:
        print("!!! " + b)
    print(f"{len(cells)} cell(s), {len(seen)} log name(s) under {CR}: " + ("ok" if not bad else f"{len(bad)} problem(s)"))
    return 1 if bad else 0


# --------------------------------------------------------------------------- the verdicts
parse_lines, last_row, cell_dir = P1.parse_lines, P1.last_row, P1.cell_dir


def _int(d, k):
    try:
        return int(d.get(k, ""))
    except ValueError:
        return 0


def judge_log(arm, lines, want=None):
    """(fails, notes) for one cell's shadow-log lines (h5sfFormat v2: golden_lines.txt)"""
    want = want or DEFAULT_KNOBS
    fails, notes = [], []
    if arm == "m0":
        if lines is not None:
            fails.append(f"an OFF cell left a shadow log ({len(lines)} line(s))")
        return fails, notes
    if lines is None:
        return [f"no shadow log - the {arm} arm is NOT proven to have run"], notes
    if any("_bad" in d for d in lines):
        fails.append("a line that is not the DLL's: " + next(d["_bad"] for d in lines if "_bad" in d))
    lines = [d for d in lines if "_bad" not in d]
    opens = [d for d in lines if d.get("at") == "open"]
    closes = [d for d in lines if d.get("at") in ("close", "reopen")]
    if not opens:
        fails.append("no at=open line")
    for d in lines:
        if d.get("_v") != "2":
            fails.append(f"log version {d.get('_v')} (094n writes v2)")
        if d.get("at") not in ("open", "close", "reopen"):
            fails.append(f"at={d.get('at')} is not a point the DLL writes")
        if d.get("mode") != ARM_VALUE[arm]:
            fails.append(f"mode={d.get('mode')} in a {arm} cell")
        if d.get("badknob") != "0":
            fails.append(f"badknob={d.get('badknob')}")
        if d.get("armed") != "1" or d.get("refused") != "-":
            fails.append(f"not armed (armed={d.get('armed')} refused={d.get('refused')})")
            continue
        for k, v in want.items():
            if d.get(k) != v:
                fails.append(f"{k}={d.get(k)} (the cell asked for {k}={v}: a stored knob?)")
        if _int(d, "fence") <= 0:
            fails.append(f"fence={d.get('fence')} on an armed line (the saved fence limit must be > 0)")
        if _int(d, "tsc") <= 0:
            fails.append(f"tsc={d.get('tsc')} on an armed mode-1 line (the TSC's rate is measured at the open)")
        if d.get("at") == "open" and want.get("alias") == "1" and _int(d, "views") <= 0:
            fails.append(f"views={d.get('views')} on an armed aliased open line")
    if not closes:
        fails.append("no at=close line - the game ended without closing Glide (a forced end?)")
    trickled = 0
    for d in closes:
        if d.get("armed") != "1":
            continue
        if _int(d, "bytes_sites") + _int(d, "bytes_forced") <= 0:
            fails.append("a close line with no bytes carried")
        if d.get("d_packet", "0/0").split("/")[0].strip("0"):
            fails.append("mode 1 drained at packet ends (d_packet) - that is mode 3's path")
        dis = d.get("disarm")
        if dis in MIDRUN_DISARM:
            fails.append(f"the shadow went off MID-RUN (disarm={dis}): the rest of the context ran direct, so the "
                         "cell's frames and speed are not the arm's")
        elif dis != "-":
            fails.append(f"disarm={dis} is not a value the DLL writes at a close")
        if d.get("discards", "0") != "0":
            notes.append(f"discards={d.get('discards')} (a lost context)")
        trickled += _int(d, "trickle_copies")
    if closes and not trickled and not fails:
        fails.append("trickle_copies=0 in every close line: mode 1 never trickled (not the arm)")
    return list(dict.fromkeys(fails)), list(dict.fromkeys(notes))


def judge_row(arm, env, row, log_text, shot):
    """P1's row verdict with this step's Glide and arm values"""
    fails = []
    for ln in (log_text or "").splitlines():
        if P1.BAD_LOG.search(ln) or (ln.lstrip().startswith("!!!") and "glide" in ln.lower()):
            fails.append("log: " + ln.strip()[:140])
            break
    if shot:
        return fails
    if row is None:
        return ["no results.csv row (the cell never ran)"]
    if (row.get("status") or "").strip() != "ok":
        fails.append(f"row status {row.get('status')!r}")
    try:
        float(row.get("avg_fps") or "")
    except ValueError:
        fails.append("no avg_fps")
    md5 = (row.get("glide3x_md5") or "").strip().lower()
    md5 = md5 if re.fullmatch(r"[0-9a-f]{8,32}", md5) else ""
    m = re.search(r"glide3x(?: \([^)]*\))? md5 ([0-9a-f]{8,32})", row.get("engine") or "")
    seen = md5 or (m.group(1) if m else "")
    if not seen.startswith(GLIDE):
        fails.append(f"glide3x {seen[:8] or 'not recorded'} (want {GLIDE})")
    w = f"FX_GLIDE_SHADOWFIFO={ARM_VALUE[arm]}"
    if not re.search(re.escape(w) + r"(?![0-9A-Za-z_])", row.get("engine") or ""):
        fails.append(f"the row's environment does not carry {w}")
    if "FORCE-killed" in (row.get("notes") or ""):
        fails.append("the row says the game was FORCE-killed")
    return list(dict.fromkeys(fails))


def facts(logdir, root, files):
    logdir = Path(logdir)
    absent = set((logdir / "absent.txt").read_text().split()) if (logdir / "absent.txt").is_file() else set()
    out = []
    for name, rnd, arm, env in load(files):
        f = logdir / f"sf_{name}.log"
        if f.is_file():
            lines = parse_lines(f.read_text(errors="replace"))
        elif name in absent:
            lines = None
        else:
            lines = "unknown"
        d = cell_dir(root, rnd, name)
        row = last_row(d / name / "results.csv")
        lt = (d / f"{name}.log").read_text(errors="replace") if (d / f"{name}.log").is_file() else ""
        out.append((name, rnd, arm, env, lines, row, lt))
    return out


def do_judge(logdir, root, files):
    fails_total, rows, frames = 0, [], {}
    for name, rnd, arm, env, lines, row, lt in facts(logdir, root, files):
        shot = rnd == "shots"
        if lines == "unknown":
            lf, ln = ["its log was never fetched (not saved, and not listed absent)"], []
        else:
            lf, ln = judge_log(arm, lines, want_knobs(env))
        rf = judge_row(arm, env, row, lt, shot)
        if shot:
            w = f"FX_GLIDE_SHADOWFIFO={ARM_VALUE[arm]}"
            if not lt:
                rf.append("no log of the capture (it never ran)")
            elif not re.search(re.escape(w) + r"(?![0-9A-Za-z_])", lt):
                rf.append(f"the capture's log does not carry {w} (v56k_shots' --env line)")
            if not any((cell_dir(root, rnd, name) / name).rglob("*.png")):
                rf.append("no PNG captured")
        f = lf + rf
        fails_total += len(f)
        if row is not None and not shot:
            m = NAME.match(name)
            frames.setdefault(m.group("t") if m else name, {})[name] = (row.get("frames") or "").strip()
        rows.append(f"  {'FAIL' if f else 'ok  '} {rnd:11s} {name:16s} {arm}  " + ("; ".join(f + ln) if f or ln else "")
                    + (("  NOTE: " + "; ".join(ln)) if ln and not f else ""))
    print("\n".join(rows))
    for t, fr in frames.items():
        vals = {v for v in fr.values() if v}
        if t not in FIXED_FRAMES:
            print(f"  --   frames of {t}: {', '.join(sorted(vals)) or 'none recorded'} - not judged (a flyby, or no count)")
            continue
        missing = sorted(k for k, v in fr.items() if not v)
        if missing:
            fails_total += 1
            print(f"  FAIL frames of {t}: {len(fr) - len(missing)} of {len(fr)} cell(s) recorded a count; none in "
                  + ", ".join(missing))
        elif len(vals) > 1:
            fails_total += 1
            print(f"  FAIL frames of {t}: " + ", ".join(f"{k}={v}" for k, v in fr.items()) + " - a lost frame?")
        else:
            print(f"  ok   frames of {t}: {', '.join(vals)} in all {len(fr)} cell(s), each of which recorded a count")
    print("JUDGE: " + (f"every cell proves its arm, ran, loaded {GLIDE} and lost no frame" if not fails_total
                       else f"{fails_total} FAIL(s)"))
    print(UNPROVEN_TEXT)
    return 1 if fails_total else 0


def do_closed(logdir, name, files):
    cells = {c[0]: c for c in load(files)}
    if name not in cells:
        print(f"!!! {name} is not a cell of {' '.join(map(str, files))}")
        return 2
    arm = cells[name][2]
    if arm == "m0":
        print(f"closed {name}: an off cell (no shadow log expected)")
        return 0
    f = Path(logdir) / f"sf_{name}.log"
    if not f.is_file():
        print(f"!!! {name}: no shadow log was fetched - the {arm} capture is not known to have closed Glide")
        return 1
    lines = [d for d in parse_lines(f.read_text(errors="replace")) if "_bad" not in d]
    if not any(d.get("at") in ("close", "reopen") for d in lines):
        print(f"!!! {name}: an at=open line and no at=close - the game ended without closing Glide (forced?)")
        return 1
    print(f"closed {name}: the {arm} context closed through Glide")
    return 0


def do_forced(root, files):
    hits = []
    for name, rnd, arm, env in load(files):
        if arm == "m0":
            continue
        f = cell_dir(root, rnd, name) / f"{name}.log"
        if f.is_file():
            for ln in f.read_text(errors="replace").splitlines():
                if P1.FORCED.search(ln):
                    hits.append(f"{rnd}/{name}: {ln.strip()[:150]}")
                    break
    for h in hits:
        print(f"!!! {h}")
    print(f"forced: {len(hits)} armed cell(s) forced closed, wedged or unkillable")
    return 1 if hits else 0


UNPROVEN = (
    "drawing inside an LFB lock window (the write-through): no cell draws while a lock is held [V host: "
    "h5_shadowfifo.c]",
    "a lost context (alt-tab): no cell drives one [V host: h5_shadowfifo.c's lost phase, in mode 1 too]",
    "the model's L and BW against the bus while the chip renders: the log's slow_copies counts the feedback, "
    "nothing here measures the posted buffers [I]",
    "a transient ordering fault: every capture is taken after a drain and an idle wait [I]",
    "the transport hand-out and a second fullscreen context: no title here does either [V host: the glue harness]",
)
UNPROVEN_TEXT = ("UNPROVEN ON SILICON by this step (host-only, retro-agent tests/):\n"
                 + "\n".join(f"  - {u}" for u in UNPROVEN))


# --------------------------------------------------------------------------- P2's reading
def predictions():
    if not PRED.is_file():
        return None
    return json.loads(PRED.read_text())


def pair_interval(pairs):
    """(mean, lo, hi) of the ABBA pair changes: mean +- t(n-1, 0.975) x sd / sqrt(n); None with fewer than 2 pairs"""
    if len(pairs) < 2:
        return None
    m = statistics.mean(pairs)
    se = statistics.stdev(pairs) / len(pairs) ** 0.5
    h = T975.get(len(pairs) - 1, 2.0) * se
    return m, m - h, m + h


def world(change, lo, hi):
    """which world a RtCW cell supports, from the ABBA PAIRS: their mean change and its 95 % interval (lo, hi).
    Review 2026-12-24: the off arm's range is a drift diagnostic, never this statistic (it ignores how much the
    pairs disagree, and only grows as pairs are added). The re-calibration: central A ~ +5 %, NO-GO ~ +0 to +1 %;
    at 094n's as-built cost (predict_p2.py's built_cost arms) the central world reads about +4 %."""
    if change is None or lo is None:
        return "no reading (fewer than 2 RtCW pairs)"
    if change >= GO_P3_PCT and lo >= CLOSE_PCT:
        return (f"CENTRAL (pairs {change:+.2f} %, 95 % {lo:+.2f} to {hi:+.2f}: >= +{GO_P3_PCT:g} %, the interval above "
                f"+{CLOSE_PCT:g} %): the copy call is cheap - build P3 (the ICD hook)")
    if change <= CLOSE_PCT and hi <= GO_P3_PCT:
        return (f"NO-GO (pairs {change:+.2f} %, 95 % {lo:+.2f} to {hi:+.2f}: <= +{CLOSE_PCT:g} %, the interval below "
                f"+{GO_P3_PCT:g} %): the copy call is expensive - close the shadow-FIFO line")
    return (f"UNDECIDED (pairs {change:+.2f} %, 95 % {lo:+.2f} to {hi:+.2f}): between +{CLOSE_PCT:g} and "
            f"+{GO_P3_PCT:g} %, or the interval reaches across a line - more RtCW pairs")


def cost_world(overhead):
    """the second, independent reading: the per-copy cost the trickle's own rdtsc timing shows"""
    if overhead is None:
        return "no reading"
    if overhead <= COST_A_MAX:
        return f"A-like (<= {COST_A_MAX:.0f} cycles a copy beyond its stores)"
    if overhead >= COST_B_MIN:
        return f"B-like (>= {COST_B_MIN:.0f} cycles a copy beyond its stores)"
    return f"between A and B ({COST_A_MAX:.0f}-{COST_B_MIN:.0f})"


def p1_bytes_a_frame(t):
    """what P1's committed mode-2 cells of the same demo carried a frame (their close lines' bytes over the row's
    frames, the median), or None"""
    rnd = P1_ROUND.get(t)
    if not rnd:
        return None
    vals = []
    for f in sorted((P1_DIR / "sflogs").glob(f"sf_{t}_m2_*.log")):
        name = f.stem[3:]
        row = last_row(P1_DIR / f"round_{rnd}" / name / "results.csv")
        try:
            frames = int((row or {}).get("frames") or "")
        except ValueError:
            continue
        tot = sum(_int(d, "bytes_sites") + _int(d, "bytes_forced") for d in parse_lines(f.read_text(errors="replace"))
                  if "_bad" not in d and d.get("at") in ("close", "reopen"))
        if frames > 0 and tot > 0:
            vals.append(tot / frames)
    return statistics.median(vals) if vals else None


def do_p2(logdir, root, files):
    pred = predictions()
    per, split = {}, {}
    for name, rnd, arm, env, lines, row, lt in facts(logdir, root, files):
        m = NAME.match(name)
        if rnd == "shots" or not m or not m.group("arm"):
            continue
        t = m.group("t")
        if row is not None:
            try:
                per.setdefault(t, {}).setdefault(arm, []).append((int(m.group("n")), float(row.get("avg_fps") or "")))
            except ValueError:
                pass
        if arm == "m1" and isinstance(lines, list):
            s = split.setdefault(t, {"trickle": 0, "sync": 0, "forced": 0, "cells": 0, "slow": 0, "copies": 0,
                                     "cyc": 0, "timed": 0, "tsc": 0, "bpf": []})
            s["cells"] += 1
            cell_bytes = 0
            for d in lines:
                if "_bad" in d or d.get("at") not in ("close", "reopen") or d.get("armed") != "1":
                    continue
                s["trickle"] += _int(d, "bytes_trickle")
                s["sync"] += _int(d, "bytes_sync")
                s["forced"] += _int(d, "bytes_forced")
                s["slow"] += _int(d, "slow_copies")
                s["copies"] += _int(d, "trickle_copies")
                s["cyc"] += _int(d, "cyc_trickle")
                s["timed"] += _int(d, "timed_copies")
                s["tsc"] = s["tsc"] or _int(d, "tsc")
                cell_bytes += _int(d, "bytes_sites") + _int(d, "bytes_forced")
            try:
                frames = int((row or {}).get("frames") or "")
            except ValueError:
                frames = 0
            if frames > 0 and cell_bytes > 0:
                s["bpf"].append(cell_bytes / frames)
    bad = 0
    print("P2 (FX_GLIDE_SHADOWFIFO=1) against off, per title [fps]; the prediction is predict_p2.py's `built` arm "
          "(094n's cap and L), central A, within the tolerance, and over the five NO-GO calibrations [I]")
    rt_reading = rt_cost = None
    present = set()
    for name, rnd, arm, env in load(files):
        m = NAME.match(name)
        if rnd != "shots" and m:
            present.add(m.group("t"))
    for t in sorted(present):
        p = per.get(t, {})
        m0 = [f for _, f in sorted(p.get("m0", []))]
        m1 = [f for _, f in sorted(p.get("m1", []))]
        key, arm = PRED_OF.get(t, (None, None))
        ps = pred["summary"].get(key, {}).get(arm) if pred and key else None
        line = f"{t:6s} m0 {' / '.join(f'{x:g}' for x in m0) or '-'}  m1 {' / '.join(f'{x:g}' for x in m1) or '-'}"
        change = spread = iv = None
        if m0 and m1:
            change = 100.0 * (statistics.mean(m1) - statistics.mean(m0)) / statistics.mean(m0)
            pairs = [100.0 * (b - a) / a for (_, a), (_, b) in zip(sorted(p["m0"]), sorted(p["m1"]))]
            pr = statistics.mean(pairs)
            psd = statistics.stdev(pairs) if len(pairs) > 1 else 0.0
            iv = pair_interval(pairs)
            spread = 100.0 * (max(m0) - min(m0)) / statistics.mean(m0) if len(m0) > 1 else 0.0
            line += (f"  change {change:+.2f} % (pairs {pr:+.2f} +- {psd:.2f} % sd, {len(pairs)} of them"
                     + (f", 95 % {iv[1]:+.2f} to {iv[2]:+.2f}" if iv else "") + f"); off arm's range {spread:.2f} % "
                     "(drift, a diagnostic)")
        if ps:
            ng = ps["nogo_range_pct"]
            line += (f"  | predicted {ps['central_pct']:+.2f} % (within {ps['within_range_pct'][0]:+.2f} to "
                     f"{ps['within_range_pct'][1]:+.2f}, NO-GO {ng[0]:+.2f} to {ng[1]:+.2f})")
        print(line)
        if pred and key:
            for carm, cs in sorted((a, v) for a, v in pred["summary"].get(key, {}).items() if a.startswith("built_cost")):
                print(f"       at the as-built cost {cs.get('cost', carm)}: predicted {cs['central_pct']:+.2f} % "
                      f"(NO-GO {cs['nogo_range_pct'][0]:+.2f} to {cs['nogo_range_pct'][1]:+.2f})")
        s = split.get(t)
        if ps and s and (s["trickle"] + s["sync"] + s["forced"]) > 0:
            tot = s["trickle"] + s["sync"] + s["forced"]
            got = {"site": 100.0 * s["trickle"] / tot, "forced": 100.0 * s["forced"] / tot, "sync": 100.0 * s["sync"] / tot}
            want = ps["central_split"]
            lo, hi = ps.get("site_pct_range") or (want["site_pct"], want["site_pct"])
            lo, hi = lo - SPLIT_TOL_PP, hi + SPLIT_TOL_PP
            verdict = "ok" if lo <= got["site"] <= hi else "FAIL"
            bad += verdict == "FAIL"
            print(f"       split (sites / forced / sync) measured {got['site']:.1f} / {got['forced']:.1f} / {got['sync']:.1f} % "
                  f"over {s['cells']} m1 cell(s), predicted {want['site_pct']:.1f} / {want['forced_pct']:.1f} / "
                  f"{want['sync_pct']:.1f} %: {verdict} (the site share must lie in {lo:.1f}-{hi:.1f} %: the "
                  f"calibrations' range +- {SPLIT_TOL_PP:g}); {s['copies']} trickle copies, {s['slow']} slow copies "
                  f"of {s['timed']} timed (the feedback; " + (f"{100.0 * s['slow'] / s['timed']:.1f} %" if s["timed"] else "-")
                  + " - far above 0 is itself a sign of world B)")
            ref = p1_bytes_a_frame(t)
            if ref and s["bpf"]:
                got_bpf = statistics.median(s["bpf"])
                v = "ok" if abs(got_bpf / ref - 1.0) <= BYTES_TOL else "FAIL"
                bad += v == "FAIL"
                print(f"       bytes a frame {got_bpf / 1024:.0f} KB against P1's mode-2 cells' {ref / 1024:.0f} KB: {v} "
                      f"({100.0 * (got_bpf / ref - 1.0):+.1f} %, {100 * BYTES_TOL:g} % allowed; the stream is the same "
                      "in every mode - beyond it, a log missed bytes or the ICD moved on)")
            if s["copies"] and s["tsc"]:
                ovh = (s["cyc"] - s["trickle"] * s["tsc"] / COPY_MBPS) / s["copies"]
                print(f"       the trickle's own timing: {s['cyc'] / s['copies']:.0f} cycles a copy, "
                      f"{ovh:.0f} beyond its stores at {COPY_MBPS:g} MB/s - {cost_world(ovh)} [a second reading of the "
                      "world, independent of fps; it includes any bus stall the feedback flags]")
                if t == "rt16":
                    rt_cost = ovh
        elif t in PRED_OF:
            bad += 1
            print(f"       split: FAIL - " + ("no prediction (results/predictions.json)" if not ps
                                             else "no m1 close line carried bytes"))
        if t == "rt16":
            rt_reading = (iv[0], iv[1], iv[2]) if iv else (change, None, None)
    if rt_reading is not None:
        print("RtCW, which world (the ABBA pairs): " + world(*rt_reading))
        print("RtCW, the per-copy cost: " + cost_world(rt_cost))
    else:
        print("RtCW, which world: no RtCW cells")
    print("P2: " + ("every split within its prediction" if not bad else f"{bad} split(s) beyond or missing")
          + " (speed reported, not judged)")
    return 1 if bad else 0


# --------------------------------------------------------------------------- selftest
def golden():
    out, cur = {}, None
    for ln in GOLDEN.read_text().splitlines():
        if ln.startswith("## "):
            cur = ln[3:].split()[0]
            out[cur] = []
        elif ln and not ln.startswith("#") and cur:
            out[cur].append(ln + "\r\n")
    return out


tweak = P1.tweak


def synth_row(name, arm, fps=100.0, frames=1000, md5=GLIDE + "0" * 24, status="ok"):
    return {"stamp": "x", "engine": f"t (over OUR h5 glide3x md5 {md5[:8]}) [env FX_GLIDE_SWAPINTERVAL=0 "
                                    f"FX_GLIDE_SHADOWFIFO={ARM_VALUE[arm]} FX_GLIDE_SHADOWFIFO_LOG=x]",
            "avg_fps": f"{fps}", "frames": f"{frames}", "glide3x_md5": md5, "status": status}


def write_row(d, name, arm, **kw):
    d.mkdir(parents=True, exist_ok=True)
    r = synth_row(name, arm, **kw)
    with (d / "results.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(r))
        w.writeheader()
        w.writerow(r)


def selftest():
    ok = [0, 0]

    def expect(what, got, want):
        ok[0 if got == want else 1] += 1
        print(f"  {'ok  ' if got == want else 'FAIL'} {what}" + ("" if got == want else f": got {got!r}, want {want!r}"))

    if not GOLDEN.is_file():
        print(f"SELFTEST: 0 ok, 1 FAIL - {GOLDEN.name} is missing (python3 tests/python/test_h5_shadowglue_p2.py --golden)")
        return 1
    G = golden()
    need = ("m1_arm", "m1_plain", "m1_ug", "m1_knobs", "m1_bad_knobs", "m1_window", "m1_reopen", "m1_two_contexts",
            "m1_no_tsc", "m1_ring_fails", "m2_no_clock", "arm_mode3", "refuse_badvalue")
    expect("golden: every scenario the selftest judges is there", sorted(k for k in need if k not in G), [])
    if any(k not in G for k in need):
        print(f"SELFTEST: {ok[0]} ok, {ok[1]} FAIL")
        return 1
    head = re.search(r"\(fork ([0-9a-f]{7,40})\)", GOLDEN.read_text())
    built = re.search(r"^commit ([0-9a-f]{40})$", (HERE / "BUILT_FROM.txt").read_text(), re.M)
    expect("golden: the lines are the commit BUILT_FROM.txt records",
           bool(head and built and built.group(1).startswith(head.group(1))), True)
    expect("the P1 box chores are the committed file", hashlib.md5(P1_SF.read_bytes()).hexdigest(), P1_SF_MD5)

    J = lambda key, want=None, arm="m1": judge_log(arm, parse_lines("".join(G[key] if isinstance(key, str) else key)), want)
    UG = want_knobs({"FX_GLIDE_SHADOWFIFO_ALIAS": "0", "FX_GLIDE_SHADOWFIFO_CAP": "0x40000"})
    expect("want: Unreal Gold's knobs are a plain mirror and 262144", (UG["alias"], UG["cap"]), ("0", "262144"))
    expect("judge: a true mode-1 open and close (two trickles) pass", J("m1_arm"), ([], []))
    expect("judge: the Unreal Gold cells' true lines pass with their own knobs", J("m1_ug", UG), ([], []))
    f, _ = J("m1_ug")
    expect("judge: ... and fail against the defaults (alias=0, cap=262144, and no views for an aliased open)",
           sorted(x.split()[0] for x in f), ["alias=0", "cap=262144", "views=0"])
    f, _ = J("m1_plain")
    expect("judge: a plain mirror the cell did not ask for fails", any(x.startswith("alias=0") for x in f), True)
    f, _ = J("m1_knobs")
    expect("judge: lead=512 bw=100 slice=256 (stored knobs) fail",
           sorted(x.split()[0] for x in f if x.split()[0].split("=")[0] in ("lead", "bw", "slice")),
           ["bw=100", "lead=512", "slice=256"])
    f, _ = J("m1_bad_knobs")
    expect("judge: badknob=1 fails", "badknob=1" in f, True)
    f, _ = J("m1_reopen")
    expect("judge: a reopen with no trickle in either close fails (mode 1 never trickled)",
           any("never trickled" in x for x in f), True)
    expect("judge: ... and passes once a close line counts a trickle copy",
           J([G["m1_reopen"][0], tweak(G["m1_reopen"][1], trickle_copies="3")] + G["m1_reopen"][2:]), ([], []))
    f, _ = J("m1_window")
    expect("judge: disarm=packet-over-window (the shadow off mid-run) fails", any("MID-RUN" in x for x in f), True)
    f, _ = J("m1_two_contexts")
    expect("judge: disarm=transport fails", any("MID-RUN" in x for x in f), True)
    f, _ = J("m1_no_tsc")
    expect("judge: a no-tsc refusal fails", any("refused=no-tsc" in x for x in f), True)
    f, _ = J("m1_ring_fails")
    expect("judge: a ring-alloc refusal fails", any("refused=ring-alloc" in x for x in f), True)
    f, _ = J("m2_no_clock")
    expect("judge: a mode-2 line in an m1 cell fails", any(x.startswith("mode=2") for x in f), True)
    f, _ = J("arm_mode3")
    expect("judge: a mode-3 line (packet drains) in an m1 cell fails", any(x.startswith("mode=3") for x in f), True)
    f, _ = J([G["m1_arm"][0], tweak(G["m1_arm"][1], d_packet="3/768")])
    expect("judge: packet-end drains in mode 1 fail", any("d_packet" in x for x in f), True)
    f, _ = J([tweak(x, tsc="0") for x in G["m1_arm"]])
    expect("judge: tsc=0 on an armed line fails", any(x.startswith("tsc=0") for x in f), True)
    f, _ = J([tweak(G["m1_arm"][0], views="0"), G["m1_arm"][1]])
    expect("judge: views=0 on an aliased open fails", any(x.startswith("views=0") for x in f), True)
    f, _ = J([G["m1_arm"][0].replace("h5shadow v2", "h5shadow v1"), G["m1_arm"][1]])
    expect("judge: a v1 line (094m's) fails", any("version 1" in x for x in f), True)
    f, _ = J("refuse_badvalue")
    expect("judge: a badvalue refusal fails", bool(f), True)
    f, n = J([G["m1_arm"][0], tweak(G["m1_arm"][1], discards="2")])
    expect("judge: discards>0 is a note", (f, n), ([], ["discards=2 (a lost context)"]))
    expect("judge: an off cell with no log passes", judge_log("m0", None), ([], []))
    f, _ = judge_log("m0", parse_lines("".join(G["m1_arm"])))
    expect("judge: an off cell WITH a log fails", bool(f), True)
    W = lambda pairs: world(*pair_interval(pairs))
    expect("world: pairs +5.0 +5.4 +4.8 +5.6 +5.2 are the central world", W([5.0, 5.4, 4.8, 5.6, 5.2]).startswith("CENTRAL"), True)
    expect("world: pairs +0.3 +0.8 +0.1 +0.6 +0.5 are the NO-GO world", W([0.3, 0.8, 0.1, 0.6, 0.5]).startswith("NO-GO"), True)
    expect("world: pairs about +2.2 are undecided", W([2.0, 2.4, 2.1, 2.3, 2.2]).startswith("UNDECIDED"), True)
    expect("world: NOISY pairs +10 -3 +8 -4 +6 (mean +3.4) are undecided, whatever the off arm did (review 2026-12-24)",
           W([10.0, -3.0, 8.0, -4.0, 6.0]).startswith("UNDECIDED"), True)
    expect("world: steady pairs at +3.95 are central (P1's off-arm range of 2.45 % no longer decides it)",
           W([3.9, 4.0, 3.95, 3.92, 3.98]).startswith("CENTRAL"), True)
    expect("world: one pair is no reading", world(5.0, None, None).startswith("no reading"), True)
    expect("cost: 220 cycles a copy is A-like, 600 B-like, 400 between",
           (cost_world(220).split()[0], cost_world(600).split()[0], cost_world(400).split()[0]), ("A-like", "B-like", "between"))
    expect("bytes: P1's committed RtCW mode-2 cells carried about 807 KB a frame",
           round((p1_bytes_a_frame("rt16") or 0) / 1024), 807)

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # every cells file of this step is well formed, and a wrong arm or knob is refused
        real = sorted(HERE.glob("cells_*.json")) + [HERE / "shots.json"]
        expect("files: every cells file of this step is well formed", do_files([p for p in real if p.is_file()]), 0)
        cells = [["rt16_warm", "x", "1024x768", 16, ["--env", "FX_GLIDE_SHADOWFIFO=0", "--env",
                                                      f"FX_GLIDE_SHADOWFIFO_LOG={CR}\\sf_rt16_warm.log"]]]
        for arm, n in (("m0", 1), ("m1", 1), ("m1", 2), ("m0", 2)):
            nm = f"rt16_{arm}_{n}"
            cells.append([nm, "x", "1024x768", 16, ["--env", f"FX_GLIDE_SHADOWFIFO={ARM_VALUE[arm]}", "--env",
                                                    f"FX_GLIDE_SHADOWFIFO_LOG={CR}\\sf_{nm}.log"]])
        cf = td / "cells_t.json"
        cf.write_text(json.dumps(cells))
        expect("files: the selftest's cells are well formed", do_files([cf]), 0)
        bad = json.loads(cf.read_text())
        bad[2][4][1] = "FX_GLIDE_SHADOWFIFO=2"
        bf = td / "cells_bad.json"
        bf.write_text(json.dumps(bad))
        expect("files: an m1 cell asking for mode 2 is refused", do_files([bf]), 1)
        bad = json.loads(cf.read_text())
        bad[2][4] += ["--env", "FX_GLIDE_SHADOWFIFO_LEAD=512"]
        bf.write_text(json.dumps(bad))
        expect("files: a knob the step does not judge (LEAD) is refused", do_files([bf]), 1)
        # the box chores (P1's) on this step's cells
        run = asyncio.run
        good = {"sf_rt16_m1_1.log": "".join(G["m1_arm"]).encode(), "sf_rt16_m1_2.log": "".join(G["m1_arm"]).encode()}
        b = P1.FakeBox(list(good.items()) + [("other.bin", b"x")])
        out = td / "logs"
        expect("fetch (P1's): the two m1 logs saved and removed", (run(P1.do_fetch(b, out, [cf])), sorted(b.disk)),
               (0, ["other.bin"]))
        expect("fetch: absent.txt names the off cells", sorted((out / "absent.txt").read_text().split()),
               ["rt16_m0_1", "rt16_m0_2", "rt16_warm"])
        b = P1.FakeBox([("sf_rt16_m1_1.log", b"old")])
        expect("clear (P1's): an old log deleted and listed gone", (run(P1.do_clear(b, [cf])), sorted(b.disk)), (0, []))
        # judge and p2 on fetched logs and synthetic rows
        root = td / "root"
        rdir = root / "round_t"
        fps = {"rt16_warm": 95.0, "rt16_m0_1": 100.0, "rt16_m1_1": 105.0, "rt16_m1_2": 105.5, "rt16_m0_2": 100.5}
        for name, _, arm, _ in load([cf]):
            write_row(rdir / name, name, arm, fps=fps[name])
            (rdir / f"{name}.log").write_text("cell ok\n")
        expect("judge: a good set passes", do_judge(out, root, [cf]), 0)
        (out / "sf_rt16_m0_1.log").write_text(G["m1_arm"][0])
        expect("judge: an off cell with a log fails", do_judge(out, root, [cf]), 1)
        (out / "sf_rt16_m0_1.log").unlink()
        (out / "sf_rt16_m1_1.log").write_text(G["m1_arm"][0])
        expect("judge: no close line (a forced end) fails", do_judge(out, root, [cf]), 1)
        (out / "sf_rt16_m1_1.log").write_text(good["sf_rt16_m1_1.log"].decode())
        write_row(rdir / "rt16_m1_1", "rt16_m1_1", "m1", fps=105.0, md5="f202aa9a" + "0" * 24)
        expect("judge: P1's Glide (f202aa9a) loaded fails", do_judge(out, root, [cf]), 1)
        write_row(rdir / "rt16_m1_1", "rt16_m1_1", "m1", fps=105.0, frames=999)
        expect("judge: one frame fewer fails", do_judge(out, root, [cf]), 1)
        write_row(rdir / "rt16_m1_1", "rt16_m1_1", "m1", fps=105.0)
        r = synth_row("rt16_m1_1", "m1")
        r["engine"] = r["engine"].replace("FX_GLIDE_SHADOWFIFO=1", "FX_GLIDE_SHADOWFIFO=12")
        expect("judge: a row carrying FX_GLIDE_SHADOWFIFO=12 is not the m1 arm",
               judge_row("m1", {}, r, "", False), ["the row's environment does not carry FX_GLIDE_SHADOWFIFO=1"])
        (rdir / "rt16_m1_2.log").write_text("  rt16_m1_2 FORCE-killed after 60 s\n")
        expect("forced: an armed cell's forced close stops it", do_forced(root, [cf]), 1)
        (rdir / "rt16_m1_2.log").write_text("cell ok\n")
        expect("forced: none in a good set", do_forced(root, [cf]), 0)
        expect("judge: the good set passes again", do_judge(out, root, [cf]), 0)
        # p2: the split of the golden m1_arm lines (all bytes at sync drains but 512 trickled of 768)
        pred = predictions()
        expect("p2: the predictions file is there (predict_p2.py)", pred is not None, True)
        if pred is not None:
            rp = pred["summary"]["rt"]["built"]
            want, rng = rp["central_split"]["site_pct"], rp["site_pct_range"]
            # per mille of a frame's bytes, scaled so a cell (1000 frames) carries P1's RtCW bytes a frame
            u = int(p1_bytes_a_frame("rt16"))

            def line(site, scale=1.0, cyc_a_copy=220):
                b = lambda x: str(int(x * u * scale))
                copies = 1361000
                return [G["m1_arm"][0], tweak(G["m1_arm"][1], bytes_trickle=b(site), bytes_sites=b(site + 12),
                                              bytes_sync=b(12), bytes_forced=b(1000 - site - 12), trickle_copies=str(copies),
                                              tsc="2005", timed_copies=str(copies + 10000),
                                              cyc_trickle=str(int(site * u * scale * 2005 / COPY_MBPS + copies * cyc_a_copy)))]

            def put(*a, **k):
                for n in ("sf_rt16_m1_1.log", "sf_rt16_m1_2.log"):
                    (out / n).write_text("".join(line(*a, **k)))
            put(int(round(want * 10)))
            expect("p2: a split at the prediction passes", do_p2(out, root, [cf]), 0)
            put(int(round((want - 15) * 10)))
            expect("p2: a split 15 points under it fails", do_p2(out, root, [cf]), 1)
            put(int(round((rng[0] - 4.0) * 10)))
            expect("p2: a site share 4 points below the calibrations' range fails (a weak trickle; 2 allowed)",
                   do_p2(out, root, [cf]), 1)
            put(int(round((rng[0] - 1.0) * 10)))
            expect("p2: a site share 1 point below the calibrations' range passes", do_p2(out, root, [cf]), 0)
            put(int(round(want * 10)), scale=0.8)
            expect("p2: 20 % fewer bytes a frame than P1's mode-2 cells fails", do_p2(out, root, [cf]), 1)
            put(int(round(want * 10)), scale=1.05)
            expect("p2: 5 % more bytes a frame passes", do_p2(out, root, [cf]), 0)
            import contextlib
            import io
            for cyc, word in ((220, "A-like"), (650, "B-like")):
                put(int(round(want * 10)), cyc_a_copy=cyc)
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    do_p2(out, root, [cf])
                expect(f"p2: {cyc} cycles a trickle copy reads {word}", f"RtCW, the per-copy cost: {word}" in buf.getvalue(), True)
            # the world is read from the PAIRS, not the off arm's range (review 2026-12-24): a steady off arm (100,
            # 100.2) with pairs of +10 and -2.2 % (means +3.9 %) is no central reading
            put(int(round(want * 10)))
            for name, fps_ in (("rt16_m0_1", 100.0), ("rt16_m1_1", 110.0), ("rt16_m1_2", 98.0), ("rt16_m0_2", 100.2)):
                write_row(rdir / name, name, name.split("_")[1], fps=fps_)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                do_p2(out, root, [cf])
            expect("p2: noisy pairs under a steady off arm read UNDECIDED, not CENTRAL",
                   "RtCW, which world (the ABBA pairs): UNDECIDED" in buf.getvalue(), True)
            for name, fps_ in (("rt16_m0_1", 100.0), ("rt16_m1_1", 104.0), ("rt16_m1_2", 106.3), ("rt16_m0_2", 102.5)):
                write_row(rdir / name, name, name.split("_")[1], fps=fps_)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                do_p2(out, root, [cf])
            expect("p2: steady pairs (+4.0, +3.7 %) under a drifting off arm (2.5 %) read CENTRAL",
                   "RtCW, which world (the ABBA pairs): CENTRAL" in buf.getvalue(), True)
            (out / "sf_rt16_m1_1.log").unlink()
            (out / "sf_rt16_m1_2.log").unlink()
            (out / "absent.txt").write_text("rt16_m0_1\nrt16_m0_2\nrt16_warm\nrt16_m1_1\nrt16_m1_2\n")
            expect("p2: a title with no m1 log fails", do_p2(out, root, [cf]), 1)
    print(f"SELFTEST: {ok[0]} ok, {ok[1]} FAIL")
    return 1 if ok[1] else 0


# --------------------------------------------------------------------------- main
PLAN = P1.PLAN.replace("judge, forced, closed, sum, selftest", "judge, forced, closed, p2, selftest")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true")
    sub = ap.add_subparsers(dest="what")
    p = sub.add_parser("files")
    p.add_argument("cells", nargs="+")
    p = sub.add_parser("regcheck")
    p.add_argument("--host", default=HOST)
    for n in ("clear", "fetch"):
        p = sub.add_parser(n)
        if n == "fetch":
            p.add_argument("dir")
        p.add_argument("--host", default=HOST)
        p.add_argument("cells", nargs="+")
    for n in ("judge", "p2"):
        p = sub.add_parser(n)
        p.add_argument("logdir")
        p.add_argument("root")
        p.add_argument("cells", nargs="+")
    p = sub.add_parser("closed")
    p.add_argument("logdir")
    p.add_argument("cell")
    p.add_argument("cells", nargs="+")
    p = sub.add_parser("forced")
    p.add_argument("root")
    p.add_argument("cells", nargs="+")
    p = sub.add_parser("glidelog")
    p.add_argument("dir")
    p.add_argument("tag")
    p.add_argument("--host", default=HOST)
    sub.add_parser("selftest")
    a = ap.parse_args(argv)
    if a.plan:
        print(PLAN)
        return 0
    if a.what == "files":
        return do_files(a.cells)
    if a.what == "regcheck":
        return asyncio.run(P1.do_regcheck(P1.real_box(a.host)))
    if a.what == "clear":
        return asyncio.run(P1.do_clear(P1.real_box(a.host), a.cells))
    if a.what == "fetch":
        return asyncio.run(P1.do_fetch(P1.real_box(a.host), a.dir, a.cells))
    if a.what == "glidelog":
        return asyncio.run(P1.do_glidelog(P1.real_box(a.host), a.dir, a.tag))
    if a.what == "judge":
        return do_judge(a.logdir, a.root, a.cells)
    if a.what == "p2":
        return do_p2(a.logdir, a.root, a.cells)
    if a.what == "closed":
        return do_closed(a.logdir, a.cell, a.cells)
    if a.what == "forced":
        return do_forced(a.root, a.cells)
    if a.what == "selftest":
        return selftest()
    ap.error("a subcommand or --plan")


if __name__ == "__main__":
    sys.exit(main())
