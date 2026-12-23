#!/usr/bin/env python3
r"""gatesum.py - the verdict of the ICD 0.1.105 release gate on .124 (clean-room lane, 2026-12-22).

Read-only: it reads the gate's folder (run_gate.sh's outputs), writes <folder>/summary.txt and prints
it. It never talks to the box.

    gatesum.py [folder]           the verdict (default folder: the one this script is in)
    gatesum.py --plan [folder]    check the cells files against the plan below, before the gate runs

THE ARMS
  r  0.1.105, opengl32_retail_v0.1.105_a73eb2b5.dll, every switch at its default (RETROGL_TEXROUND,
     RETROGL_D3PALSSE and RETROGL_COMPACT2 on)
  c  the same DLL with RETROGL_COMPACT2=0 (DOOM 3 only)
  t  the same DLL with RETROGL_TEXROUND=0 (one Quake III picture)
  o  0.1.104, ../icd0104/opengl32_retail_v0.1.104.dll (c8a1f86d)
Every cell and picture has our h5 Glide 094i (877684c2) beside the game. A timed cell is named
<group>_<arm><n> (q3_16_r1, d3_c2, cs_o3); <group>_warm and <group>_warmN are warm-ups, never
counted; d3_proof is one untimed 0.1.105 DOOM 3 run with the sampling profiler, which makes the bench
give DOOM 3 60 s to exit after WM_CLOSE, so the ICD's exit lines reach the log.
A round runs ONE DLL (the bench stages the ICD once per process), so the arms alternate by round:
r o r for the game-local titles, DOOM 3, and CS 1.6 + Serious Sam TSE (ROUNDS below). Each 0.1.104
round holds as many timed cells as the two 0.1.105 rounds together, so the arms sit in A B B A order.

THE CRITERIA - one PASS / FAIL / NO VERDICT line each. The gate PASSES (exit 0) only when every
required criterion is PASS; otherwise exit 1.
  speed <group>   0.1.105 is not slower than 0.1.104 by more than the noise:
                  mean(r) / mean(o) - 1 >= -noise, noise = the larger of the two arms' own spreads
                  (max / min - 1). An arm whose own runs spread beyond the title's ceiling
                  (SPREAD_MAX: 1 % Quake III, Quake II and DOOM 3, 2 % RtCW's demo body, 3 % CS 1.6
                  and TSE, 5 % RtCW's own fps) gives NO VERDICT: one disturbed run must not widen
                  the allowance (the pictures' rule). The ceilings sit above every arm of the
                  earlier .124 gates (perf_1220-1221: Quake III 16 bpp 0.58 % at most, 32 bpp
                  0.00 %, Quake II 0.29 %, DOOM 3 0.28 %, TSE 2.34 %, a warmed-up CS 1.83 %; RtCW's
                  demo body 1.0 % over ../rtmodes' 14 runs) - except RtCW's own fps, 4.2 % in
                  ../rtmodes but 2.8-19.9 % in the gates, so that fallback will often give NO
                  VERDICT. Fewer than two timed cells in an arm: NO VERDICT. fps: frames /
                  seconds where the run is at least 10 s (DOOM 3, CS 1.6) or TSE's own "N frames in
                  S s" note, else the game's printed fps; RtCW: the demo body's fps from each run's
                  frame records (../rtmodes/analyse_rtmodes.py's method: 419 frames, the first demo
                  frame left out), and the game's fps only when a run has no usable record. The
                  window must take the time the game printed for its 421 frames (within
                  RT_ALIGN_MAX); where the rtmodes finder's window does not, the longest frame
                  before 300 over 250 ms whose window does is the load frame (2026-12-23).
                  CS 1.6's fps climbs with run order (../glide094i, ../icd0104): a round whose
                  first timed CS run is more than 3 % below its fastest is still warming up, and
                  then the CS verdict is NO VERDICT.
  doom3 pairs     each 0.1.105 DOOM 3 cell against its RETROGL_COMPACT2=0 partner run next to it in
                  the same round (d3_r1 / d3_c1, d3_r2 / d3_c2), noise = the larger of the two arms'
                  own spreads: PASS when both pairs are faster beyond the noise, FAIL when one is
                  slower beyond it, NO VERDICT when a pair is within it (two pairs judged by their
                  sign alone are a coin toss when COMPACT2's gain is below DOOM 3's run spread) or an
                  arm spreads beyond its 1 % ceiling.
  cells           every planned cell ran (bench exit 0, status ok), on the arm's ICD (results.csv
                  icd_md5) and on 094i (glide3x_md5, or the engine text where the bench reads no
                  md5), and its game log names the arm's version. Quake III, Quake II, RtCW and
                  DOOM 3 print GL_VERSION in theirs, so a log of those lanes that names no build is
                  a problem too; CS 1.6's and TSE's logs never name one.
  icd log         C:\retrogl.log, fetched after each round. The Quake, RtCW and DOOM 3 lanes delete it
                  at every run, so only the round's last process is left; CS 1.6 and TSE keep every
                  process. Each process's switch lines are its arm's - 0.1.105: texround, d3palsse and
                  compact2 lines, =1 (compact2=0 in a c cell; d3palsse names the SSE builders);
                  0.1.104: none of the three; ubcolor=1 in both - its exe is the cell's game and its
                  glide3x.dll the game folder's (094i), not system32's.
  pictures        Quake III frozen at demo frame 300, no HUD, compression off, r_texturebits = the
                  depth (trishot.py, two fbshot --clut captures each; a pair is compared over the
                  rows both labels' own two captures agree on, framecmp.py's rule). Two shots of
                  each arm, in A B B A order, so every claim has REPEATS (two shots of one DLL):
                    32 bpp  0.1.105 = 0.1.104      (32-bit textures: no 16-bit packer, and COMPACT2
                                                    and D3PALSSE do not change Quake III's draws)
                    16 bpp  0.1.105 != 0.1.104     (TEXROUND acting: the positive control)
                    16 bpp  RETROGL_TEXROUND=0 = 0.1.104
                  This frame is not perfectly still: with nothing changed, two runs differ in 1-3
                  rows in about a third of runs (../../perf_1220/trilist/README.md, 17 runs). So a
                  claim is judged in rows against that measured noise, 3 rows: "=" passes when no
                  cross-arm pair differs in more than 3 rows and fails otherwise; "!=" passes when
                  every cross-arm pair differs in more, and fails when none does (TEXROUND did not
                  act). A repeat that itself differs in more than 3 rows means that arm is not
                  reproducible (the frame moved, or a shot is not its arm's): no verdict, never a
                  wider allowance. A claim whose captures held fewer than half the rows still: no
                  verdict. Each shot's run.json, game log and ICD log must be its arm's.
  compact2 on the card
                  COMPACT2 ran on the card, read from every ICD log the gate fetched (rounds, shots,
                  frame runs). The counters are process-wide and printed at every context's end, so
                  a process's LAST totals lines are its totals (DOOM 3 ends three contexts, the first
                  two at 0). FAIL: a process of an arm with COMPACT2 on (r, t) wrote "tnl compact
                  totals: RETROGL_TNL_COMPACT=1" and no "compact2 totals" (COMPACT2 did not run), or
                  its gathers do not add up (drawn from the one pass's numbering + numbered chunk by
                  chunk != gathered: every gather of t_array_api.c's COMPACT2 path counts in exactly
                  one), or a process of a COMPACT2=0 or 0.1.104 arm wrote "compact2 totals". PASS:
                  no fault, and at least one process drew gathers from the one pass's numbering
                  (DOOM 3's d3_proof and frame runs, TSE). Otherwise NO VERDICT: every such process
                  was closed by force, or none of its gathers was numbered by the one pass.
  doom3 frames    COMPACT2 on (r) against RETROGL_COMPACT2=0 (c), two DOOM 3 demo runs each with
                  seven screenshots (d3frames.py). Each run must have saved all seven (640x480_0 to
                  _6), its log must name the 0.1.105 system ICD and its staged Glide gone, its
                  console log 0.1.105 and its ICD log its arm: a run that does not gives NO VERDICT,
                  and that one decides (the gate does not pass). A frame that repeats exactly in
                  both arms (each arm's two runs pixel-identical) must be pixel-identical across
                  them: one that is not FAILS, as does one ../../perf_1220/trilist/gate/cmp_tl.py
                  calls CHANGED (its runs drift only below 8 levels within each arm and beyond them
                  across). A frame that drifts cannot show identity; cmp_tl.py's "beyond spread" on
                  it is listed to look at and does not decide (with two runs an arm, 2 same-arm
                  pairs against 4 cross pairs, a drifting frame reads "beyond" about 2 times in 3
                  with nothing changed; the trilist gate looked at two such frames and found
                  drift). PASS: at least one repeating frame, all identical across. All four runs
                  whole and no frame repeating: NO VERDICT, the host proof (../icd0105_compact2)
                  stands, and only this one outcome leaves the gate to the other criteria.
  doom3 exit      (does not decide the gate) d3_proof's process exited and its ICD's last
                  "compact2 totals" and "d3palsse totals": how many draws COMPACT2's one pass
                  numbered and how many palettes the SSE builders made, in DOOM 3 on the card.
  box restored    box_state.py after the gate: "BOX STATE: as found" against the baseline
                  run_gate.sh found and put back (FOUND_*: the gates' 0.1.100 aa5b20e2 + 094g
                  d2c099dc, or ../deploy0104's 0.1.104 c8a1f86d + 094i 877684c2 - system ICD, every
                  game's retrogl.dll, system32 Glide, no glide3x.dll in the three folders it reads),
                  and local_glides.py: "LOCAL GLIDES: none".
"""
import csv
import importlib.util
import itertools
import json
import re
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVID = HERE.parents[1]                      # vcr-kmd/evidence

MD5 = {"r": "a73eb2b53d134e16d83e492016f6dbf2", "o": "c8a1f86d84f149cb9de5e269db243ae5"}
MD5["c"] = MD5["t"] = MD5["r"]
VERSION = {"r": "0.1.105", "c": "0.1.105", "t": "0.1.105", "o": "0.1.104"}
G094I = "877684c2b8fd60dd92fa6a5c9699aeb0"
# round -> the DLL it stages, in the order run_gate.sh runs them
ROUNDS = (("main_105a", "r"), ("main_104", "o"), ("main_105b", "r"),
          ("doom3_105a", "r"), ("doom3_104", "o"), ("doom3_105b", "r"),
          ("sys_105a", "r"), ("sys_104", "o"), ("sys_105b", "r"))
GROUPS = (("q3_16", "Quake III 1024x768x16"), ("q3_32", "Quake III 1024x768x32"),
          ("q2", "Quake II 1024x768x32"), ("rt16", "RtCW 1024x768x16"),
          ("cs", "Counter-Strike 1.6 1024x768x32"), ("tse", "Serious Sam TSE 1024x768x32"),
          ("d3", "DOOM 3 640x480x32"))
# group -> (lane, resolution, depth, the extra arguments every cell of it carries besides --env)
LANE = {"q3_16": ("quake3:allours", "1024x768", 16, ["--cvar", "r_ext_compressed_textures=0"]),
        "q3_32": ("quake3:allours", "1024x768", 32, ["--cvar", "r_ext_compressed_textures=0"]),
        "q2": ("quake2:allours", "1024x768", 32, []),
        "rt16": ("rtcw:allours", "1024x768", 16, []),
        "cs": ("cs16:allours", "1024x768", 32, []),
        "tse": ("serioussam2:opengl-speed+ours", "1024x768", 32, []),
        "d3": ("doom3:allours", "640x480", 32, ["--max-run", "1800", "--cvar", "image_useNormalCompression=1"])}
# timed cells the plan holds per group and arm, and its untimed proof cells (cell -> round)
PLAN = {("q3_16", "r"): 4, ("q3_16", "o"): 4, ("q3_32", "r"): 4, ("q3_32", "o"): 4,
        ("q2", "r"): 4, ("q2", "o"): 4, ("rt16", "r"): 4, ("rt16", "o"): 4,
        ("cs", "r"): 4, ("cs", "o"): 4, ("tse", "r"): 2, ("tse", "o"): 2,
        ("d3", "r"): 2, ("d3", "c"): 2, ("d3", "o"): 2}
PLAN_PROOF = {"d3_proof": "doom3_105b"}
EXE = {"q3_16": "quake3.exe", "q3_32": "quake3.exe", "q2": "quake2.exe", "rt16": "wolfmp.exe",
       "cs": "hl.exe", "tse": "serioussam.exe", "d3": "doom3.exe"}
CELL = re.compile(r"^(?P<group>.+)_(?P<arm>[roc])(?P<n>\d+)$")
WARM = re.compile(r"^(?P<group>.+)_warm\d*$")
PROOF = re.compile(r"^(?P<group>.+)_proof$")
SWITCH_ENV = ("RETROGL_COMPACT2", "RETROGL_TEXROUND", "RETROGL_D3PALSSE")
TAG = re.compile(r"\[voodoo-cleanroom (\d+\.\d+\.\d+(?:-[A-Za-z0-9._]+)?)\]")
GAME_RT = re.compile(r"^(\d+) frames, ([\d.]+) seconds: ([\d.]+) fps")
NOTE_FPS = re.compile(r"(\d+) frames in ([\d.]+) s\b")
CS_CLIMB = 0.03
RT_DEMO = 421
# The rtmodes finder takes the last frame before frame 300 that is over 250 ms AND followed by one under
# 1 ms as the map load. Some runs have no such follow-up (86 and 40 ms in two of icd0105_rtcs's 0.1.104
# runs; 0.1.104's rt16_o4 here, 2026-12-21), and the finder then returns an EARLIER long frame (the
# one near frame 12), so the window covers the load: rt16_o4 read 45.97 fps for a 106.0 fps demo body
# and was called a stall. So the window is checked against the game's own clock: 421 frames from the
# frame two after the load must take the 421 / fps seconds the game printed, within RT_ALIGN_MAX.
# Measured on all 31 RtCW records in perf_1221/1222 (rtmodes, icd0105, icd0105_rtcs, rtstk): the
# finder's window, in the 27 where it is right, is 1.6-7.7 % LONGER than the game's time; in the 4
# where it is wrong, 123-131 % longer. It is long because the game's own 421 frames start one frame
# earlier, at the sub-ms frame after the load (within 0.0-3.6 % of its time on the 14 rtmodes runs),
# so this window also takes in the frame after the demo ends, 61-179 ms. The re-aligned windows of
# the 4 are 4.3-10.4 % long, and their bodies (105.1-106.0 fps) sit with their arms' other runs.
RT_ALIGN_MAX = 0.15
# the widest spread (max / min - 1) an arm's own timed runs may show before its speed criterion gives
# NO VERDICT; above every arm of the earlier .124 gates (the docstring); RtCW's own fps, used only when
# a run has no frame record, has its own ceiling
SPREAD_MAX = {"q3_16": 0.01, "q3_32": 0.01, "q2": 0.01, "rt16": 0.02, "cs": 0.03, "tse": 0.03, "d3": 0.01}
RT_GAME_SPREAD_MAX = 0.05
# the lanes whose game log prints GL_VERSION (the bench's quake3/quake2/rtcw/doom3 logs do; cs16's and
# serioussam2's never do): there a log that names no build is a problem
GLVER = ("q3_16", "q3_32", "q2", "rt16", "d3")

SHOTS = ("q3r32", "q3o32", "q3o32b", "q3r32b", "q3r16", "q3o16", "q3t16", "q3t16b", "q3o16b", "q3r16b")
SHOT = re.compile(r"^q3(?P<arm>[rot])(?P<depth>\d+)(?P<rep>b?)$")
# (label, kind, arm A's two shots, arm B's two shots)
CLAIMS = (("pictures 32 bpp: 0.1.105 = 0.1.104", "same", ("q3r32", "q3r32b"), ("q3o32", "q3o32b")),
          ("pictures 16 bpp: 0.1.105 != 0.1.104 (TEXROUND acts)", "differ", ("q3r16", "q3r16b"), ("q3o16", "q3o16b")),
          ("pictures 16 bpp: RETROGL_TEXROUND=0 = 0.1.104", "same", ("q3t16", "q3t16b"), ("q3o16", "q3o16b")))
NOISE_ROWS = 3          # ../../perf_1220/trilist/README.md: 1-3 rows in a third of runs, nothing changed
D3RUNS = {"r": ("on1", "on2"), "c": ("off1", "off2")}
D3SHOTS, D3RES = 7, "640x480"   # d3frames.py's runs: seven screenshots (d3shots_tl.py's --waits), at --res
C2TOT = re.compile(r"compact2 totals: RETROGL_COMPACT2=1 - of the gathered draws above, (\d+) drawn from "
                   r"the one pass's numbering, (\d+) numbered chunk by chunk; (\d+) pass\(es\) ran again")
D3TOT = re.compile(r"d3palsse totals: RETROGL_D3PALSSE=(\d) - (\d+) of the (\d+) palette\(s\) built above")
# fxapi.c's line: RETROGL_TNL_COMPACT=%d%s, %s being "" or " [unknown value: on]"
TNLTOT = re.compile(r"tnl compact totals: RETROGL_TNL_COMPACT=(\d+)(?: \[[^\]]*\])? - glDrawElements: (\d+) on "
                    r"Mesa's own range path, (\d+) rebased, (\d+) gathered \((\d+) chunk\(s\)\)")

PASS, FAIL, NOV = "PASS", "FAIL", "NO VERDICT"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fmt_pct(x):
    return f"{100 * x:+.2f} %"


def spread(v):
    return max(v) / min(v) - 1 if v and min(v) > 0 else 0.0


def classify(name):
    """(kind, group, arm, n): kind timed / warm / proof, or None for a name outside the scheme"""
    m = CELL.match(name)
    if m:
        return "timed", m["group"], m["arm"], int(m["n"])
    for kind, rx in (("warm", WARM), ("proof", PROOF)):
        m = rx.match(name)
        if m:
            return kind, m["group"], None, None
    return None, "?", None, None


# ---- the plan -----------------------------------------------------------------------------------

def split_extra(extra):
    """({--env KEY: VAL}, the other arguments in order)"""
    env, rest, i = {}, [], 0
    while i < len(extra):
        if extra[i] == "--env" and i + 1 < len(extra) and "=" in extra[i + 1]:
            k, v = extra[i + 1].split("=", 1)
            env[k] = v
            i += 2
        else:
            rest.append(extra[i])
            i += 1
    return env, rest


def plan_problems(root):
    """every way the cells files differ from the plan above (empty = as planned)"""
    probs, seen, counts, proofs = [], set(), {}, {}
    for rnd, dll in ROUNDS:
        p = root / f"cells_{rnd}.json"
        try:
            cells = json.loads(p.read_text())
        except (OSError, ValueError) as e:
            probs.append(f"{p.name}: unreadable ({e.__class__.__name__})")
            continue
        bases = set()
        for cell in cells:
            name, title = cell[0], cell[1]
            extra = cell[4] if len(cell) > 4 else []
            env, rest = split_extra(extra)
            kind, g, arm, n = classify(name)
            tb = title.split(":")[0]
            if tb not in bases:
                bases.add(tb)
                if kind != "warm":
                    probs.append(f"{rnd}: {name} is the first {tb} cell and not a warm-up")
            if kind is None or g not in LANE:
                probs.append(f"{rnd}: {name} is not <group>_<arm><n>, a warm-up or a proof cell of a planned group")
                continue
            lane, res, depth, base = LANE[g]
            if (title, cell[2], cell[3], rest) != (lane, res, depth, base):
                probs.append(f"{rnd}: {name} is {title} {cell[2]}x{cell[3]} {rest}, the plan says "
                             f"{lane} {res}x{depth} {base}")
            if kind == "warm":                    # every round warms up again: the names repeat
                if env:
                    probs.append(f"{rnd}: the warm-up {name} sets {sorted(env)}")
                continue
            if name in seen:
                probs.append(f"{rnd}: {name} is in two rounds")
            seen.add(name)
            if kind == "proof":
                proofs[name] = rnd
                if dll != "r":
                    probs.append(f"{rnd}: the proof cell {name} is in a round that stages the {dll} DLL")
                if set(env) & set(SWITCH_ENV) or env.get("RETROGL_PROF") != rf"C:\RETRO_AGENT\cr\g105_{name}.txt":
                    probs.append(f"{rnd}: the proof cell {name}'s env {env} is not the plan's")
                continue
            if (arm == "o") != (dll == "o"):
                probs.append(f"{rnd}: {name} is arm {arm} in a round that stages the {dll} DLL")
            if env.get("RETROGL_COMPACT2") != ("0" if arm == "c" else None):
                probs.append(f"{rnd}: {name} sets RETROGL_COMPACT2={env.get('RETROGL_COMPACT2')}")
            for k in ("RETROGL_TEXROUND", "RETROGL_D3PALSSE"):
                if k in env:
                    probs.append(f"{rnd}: {name} sets {k}")
            want = ({"RETROGL_PROF": rf"C:\RETRO_AGENT\cr\g105_{name}.txt", "RETROGL_PROF_STACK": "1"}
                    if g == "rt16" else {})
            have = {k: v for k, v in env.items() if k.startswith("RETROGL_PROF")}
            if have != want:
                probs.append(f"{rnd}: {name}'s profiler env {have} is not the plan's {want}")
            counts[(g, arm)] = counts.get((g, arm), 0) + 1
    for k, n in PLAN.items():
        if counts.get(k, 0) != n:
            probs.append(f"{k[0]} arm {k[1]}: {counts.get(k, 0)} timed cell(s), the plan has {n}")
    for k in counts:
        if k not in PLAN:
            probs.append(f"{k[0]} arm {k[1]}: not in the plan")
    if proofs != PLAN_PROOF:
        probs.append(f"proof cells {proofs}, the plan has {PLAN_PROOF}")
    return probs


# ---- the cells ----------------------------------------------------------------------------------

def last_csv_row(p):
    try:
        with open(p, newline="") as f:
            rows = list(csv.DictReader(f))
        return rows[-1] if rows else None
    except OSError:
        return None


def game_logs(d):
    return sorted(x for x in d.glob("*.log") if x.is_file())


def log_tag(text):
    """the voodoo-cleanroom version the LAST GL_VERSION (or GL_RENDERER) line names, or None"""
    for key in ("GL_VERSION", "GL_RENDERER"):
        lines = re.findall(key + r":\s*(.+)", text)
        if lines:
            m = TAG.search(lines[-1])
            if m:
                return m.group(1)
    return None


def csv_fps(row):
    try:
        frames, secs = int(row.get("frames") or 0), float(row.get("seconds") or 0)
    except ValueError:
        frames, secs = 0, 0.0
    if frames and secs >= 10:
        return frames / secs, "frames/s"
    m = NOTE_FPS.search(row.get("notes") or "")
    if m and float(m.group(2)) > 0:
        return int(m.group(1)) / float(m.group(2)), "note frames/s"
    try:
        return float(row.get("avg_fps")), "game fps"
    except (TypeError, ValueError):
        return None, "no fps"


def rt_body(root, name, game_text, rtm):
    """(RtCW demo-body fps from <root>/prof/<name>.txt.stk.xz, why not) - ../rtmodes method"""
    if rtm is None:
        return None, "the rtmodes method could not be loaded"
    stk = root / "prof" / f"{name}.txt.stk.xz"
    if not stk.is_file():
        return None, "no frame records"
    try:
        st = rtm.icdprof.parse_stk(rtm.icdprof.read_stk(stk))
    except (OSError, ValueError, EOFError, KeyError, IndexError) as e:
        return None, f"frame records unreadable ({e.__class__.__name__})"
    d = [x / 1000.0 for x in st["durs"]]
    games = [GAME_RT.match(l.strip()) for l in game_text.splitlines()]
    games = [g for g in games if g]
    if not games or int(games[-1].group(1)) != RT_DEMO:
        return None, "the game counted no 421-frame demo"
    fps = float(games[-1].group(3))
    x = rtm.load_frame(d)
    how = ""
    if x is None or rt_align(d, x, fps) > RT_ALIGN_MAX:
        # the finder's frame does not start the demo the game timed (RT_ALIGN_MAX's comment): take the
        # longest frame before 300 over 250 ms whose window does and whose body holds no frame over
        # 250 ms - the load is longer than the slow first demo frame two after it, whose own window can
        # line up too, and an early window that lines up by chance holds the load itself
        cands = [k for k in range(0, min(300, len(d) - 1))
                 if d[k] > 250 and rt_align(d, k, fps) <= RT_ALIGN_MAX
                 and max(d[k + 3:k + 1 + RT_DEMO], default=0.0) <= 250]
        if not cands:
            if x is None:
                return None, "no load frame in the records"
            return None, (f"the frame records do not line up with the game's own demo time (the load "
                          f"frame {x}'s window is {100 * rt_align(d, x, fps):.0f} % off, no other is "
                          f"within {100 * RT_ALIGN_MAX:.0f} %)")
        k = max(cands, key=lambda c: d[c])
        how = (f"re-aligned to the game's clock: load frame {k}, not the finder's {x}"
               + (f" (its window {100 * rt_align(d, x, fps):.0f} % off)" if x is not None else ""))
        x = k
    f = x + 2
    n = f + RT_DEMO - 1
    if n > len(d):
        return None, "the records end before the demo does"
    body = d[f + 1:n]
    return 1000.0 * len(body) / sum(body), how


def rt_align(d, x, fps):
    """how far (a fraction) the RT_DEMO frames from x + 2 are from the demo time the game printed;
    1.0 when the records end before the demo does"""
    w = d[x + 2:x + 2 + RT_DEMO]
    if len(w) < RT_DEMO or fps <= 0:
        return 1.0
    want = RT_DEMO / fps * 1000.0
    return abs(sum(w) - want) / want


def cells(root, rtm):
    """every planned cell, in round order, with what the gate left of it"""
    out = []
    for rnd, dll in ROUNDS:
        try:
            plan = json.loads((root / f"cells_{rnd}.json").read_text())
        except (OSError, ValueError):
            plan = []
        rd = root / f"round_{rnd}"
        try:
            ran = {c["name"]: c for c in json.loads((rd / "round.json").read_text())["cells"]}
        except (OSError, ValueError, KeyError, TypeError):
            ran = {}
        for cell in plan:
            name = cell[0]
            kind, g, arm, n = classify(name)
            c = {"round": rnd, "dll": dll, "name": name, "title": cell[1], "kind": kind, "group": g,
                 "arm": arm, "n": n, "fps": None, "how": "", "problems": []}
            out.append(c)
            r = ran.get(name)
            if r is None:
                c["problems"].append("did not run")
                continue
            if r.get("bench_rc") != 0:
                c["problems"].append(f"bench exit {r.get('bench_rc')}")
            d = rd / name
            row = last_csv_row(d / "results.csv")
            if row is None:
                c["problems"].append("no results.csv")
                continue
            c["status"] = row.get("status")
            if row.get("status") != "ok":
                c["problems"].append(f"status {row.get('status')}")
            c["icd"] = (row.get("icd_md5") or "")[:32]
            if c["icd"] != MD5[dll]:
                c["problems"].append(f"icd_md5 {c['icd'][:8] or '-'}, not the {dll} arm's {MD5[dll][:8]}")
            g3 = (row.get("glide3x_md5") or "").strip()
            in_engine = G094I[:8] in (row.get("engine") or "")
            c["glide"] = g3[:8] if g3 and g3 != "-" else ("877684c2 (engine text)" if in_engine else "-")
            if not (g3 == G094I or (g3 in ("", "-") and in_engine)):
                c["problems"].append(f"Glide {g3[:8] or '-'} is not 094i 877684c2")
            text = "\n".join(p.read_text("latin-1", "replace") for p in game_logs(d))
            c["tag"] = log_tag(text)
            if c["tag"] is None:
                if g in GLVER:
                    c["problems"].append("the game log names no build (this lane's log prints GL_VERSION)")
            elif c["tag"] != VERSION[dll]:
                c["problems"].append(f"the game log names voodoo-cleanroom {c['tag']}, not {VERSION[dll]}")
            c["fps"], c["how"] = csv_fps(row)
            if g == "rt16" and kind == "timed":
                c["body"], c["body_why"] = rt_body(root, name, text, rtm)
            if c["fps"] is None:
                c["problems"].append("no fps")
    return out


# ---- speed --------------------------------------------------------------------------------------

def timed(cs, group, arm=None):
    return [c for c in cs if c["kind"] == "timed" and c["group"] == group and (arm is None or c["arm"] == arm)]


def arm_values(cs, group, arm, key="fps"):
    return [c[key] for c in timed(cs, group, arm) if not c["problems"] and c.get(key) is not None]


def speed(cs, group, label, notes):
    key, how = "fps", ""
    if group == "rt16":
        good = [c for c in timed(cs, "rt16") if not c["problems"]]
        if good and all(c.get("body") for c in good):
            key, how = "body", " (demo-body fps from the frame records)"
            moved = [c["name"] for c in good if c.get("body_why")]
            if moved:
                how = (" (demo-body fps from the frame records; re-aligned to the game's clock: "
                       + ", ".join(moved) + ")")
        else:
            miss = [f"{c['name']}: {c.get('body_why')}" for c in good if not c.get("body")]
            how = " (the game's fps: a run has no usable frame record - " + "; ".join(miss[:4]) + ")"
    r, o = arm_values(cs, group, "r", key), arm_values(cs, group, "o", key)
    if group == "cs":
        climbing = []
        for rnd, _ in ROUNDS:
            seq = [c["fps"] for c in timed(cs, "cs") if c["round"] == rnd and c["fps"] is not None]
            warm = [c["fps"] for c in cs if c["round"] == rnd and c["group"] == "cs" and c["kind"] == "warm"
                    and c["fps"] is not None]
            if seq:
                notes.append(f"CS 1.6 {rnd}: warm-ups {', '.join(f'{x:.1f}' for x in warm) or '-'}; "
                             f"timed {', '.join(f'{x:.1f}' for x in seq)}")
                if seq[0] < max(seq) * (1 - CS_CLIMB):
                    climbing.append(rnd)
        if climbing:
            return NOV, (f"speed cs - {label}: still warming up in {', '.join(climbing)} (a first timed "
                         f"run more than {100 * CS_CLIMB:.0f} % below that round's fastest)")
    if len(r) < 2 or len(o) < 2:
        return NOV, f"speed {group} - {label}: {len(r)} 0.1.105 and {len(o)} 0.1.104 cell(s) measured{how}"
    mr, mo = statistics.mean(r), statistics.mean(o)
    sr, so = spread(r), spread(o)
    d = mr / mo - 1
    what = (f"0.1.105 {mr:.3f} fps (n={len(r)}, spread {100 * sr:.2f} %) vs 0.1.104 {mo:.3f} (n={len(o)}, "
            f"spread {100 * so:.2f} %): {fmt_pct(d)}")
    cap = RT_GAME_SPREAD_MAX if group == "rt16" and key == "fps" else SPREAD_MAX[group]
    wide = [arm for arm, s in (("0.1.105", sr), ("0.1.104", so)) if s > cap]
    if wide:
        return NOV, (f"speed {group} - {label}{how}: {' and '.join(wide)} spread beyond this title's "
                     f"{100 * cap:.0f} % ceiling - a disturbed run gives no verdict, never a wider allowance; "
                     f"{what}")
    noise = max(sr, so)
    sep = ("0.1.105 faster in every cell" if min(r) > max(o) else
           "0.1.104 faster in every cell" if max(r) < min(o) else "the arms overlap")
    v = PASS if d >= -noise else FAIL
    return v, f"speed {group} - {label}{how}: {what}, noise {100 * noise:.2f} %; {sep}"


def d3_pairs(cs, notes):
    by = {(c["arm"], c["n"]): c for c in timed(cs, "d3")}
    r, c, o = (arm_values(cs, "d3", a) for a in ("r", "c", "o"))
    sr, sc = spread(r), spread(c)
    noise = max(sr, sc)
    parts, ds, missing = [], [], 0
    for n in (1, 2):
        rc, cc = by.get(("r", n)), by.get(("c", n))
        if not rc or not cc or rc["problems"] or cc["problems"] or rc["fps"] is None or cc["fps"] is None:
            missing += 1
            parts.append(f"pair {n}: not measured")
            continue
        d = rc["fps"] / cc["fps"] - 1
        ds.append(d)
        parts.append(f"d3_r{n} {rc['fps']:.4f} vs d3_c{n} {cc['fps']:.4f} ({fmt_pct(d)})")
    if r and c:
        notes.append(f"DOOM 3: COMPACT2 on / off - 1 = {fmt_pct(statistics.mean(r) / statistics.mean(c) - 1)} "
                     f"over the means ({len(r)} and {len(c)} runs)")
    if c and o:
        notes.append(f"DOOM 3: 0.1.105 with RETROGL_COMPACT2=0 / 0.1.104 - 1 = "
                     f"{fmt_pct(statistics.mean(c) / statistics.mean(o) - 1)} (D3PALSSE and TEXROUND "
                     f"against 0.1.104; ../icd0105_d3sse measured D3PALSSE alone at +0.69 %)")
    cap = SPREAD_MAX["d3"]
    head = (f"doom3 pairs: 0.1.105 against its RETROGL_COMPACT2=0 partner, noise {100 * noise:.2f} % "
            f"(spreads {100 * sr:.2f} % and {100 * sc:.2f} %) - ")
    if missing:
        v, why = NOV, "a pair was not measured"
    elif max(sr, sc) > cap:
        v, why = NOV, f"an arm spread beyond its {100 * cap:.0f} % ceiling (no verdict, never a wider allowance)"
    elif any(d < -noise for d in ds):
        v, why = FAIL, "COMPACT2 slower than its partner beyond the noise"
    elif all(d > noise for d in ds):
        v, why = PASS, "COMPACT2 faster than its partner beyond the noise in both pairs"
    else:
        v, why = NOV, "a pair within the noise shows nothing either way"
    return v, head + why + ": " + "; ".join(parts)


def cells_criterion(cs):
    bad = [c for c in cs if c["problems"]]
    lines = [f"    {c['round']}/{c['name']}: {'; '.join(c['problems'])}" for c in bad]
    return (PASS if not bad else FAIL), (f"cells: {len(cs) - len(bad)} of {len(cs)} planned cells ran, on the "
                                         f"arm's ICD and on 094i" + ("" if not bad else f"; {len(bad)} did not:")), lines


# ---- the ICD log --------------------------------------------------------------------------------

ATTACH = re.compile(r"### DllMain PROCESS_ATTACH: retrogl LOADED by '([^']*)' \(pid=(\d+)\) ###")
SW = {"texround": re.compile(r"^texround: RETROGL_TEXROUND=(\d)[^(]*\(texround16\.h\) - (.*)$"),
      "d3palsse": re.compile(r"^d3palsse: RETROGL_D3PALSSE=(\d)[^(]*\(fxd3psse\.h\) - (.*)$"),
      "compact2": re.compile(r"^compact2: RETROGL_COMPACT2=(\d)[^(]*\(tnl/t_array_api\.c\) - (.*)$"),
      "ubcolor": re.compile(r"^ubcolor: RETROGL_UBCOLOR=(\d)[^(]*\(fxubcol\.h\) - (.*)$")}
TEXT = {("texround", "1"): "a 16-bit texel is stored as the code nearest its source",
        ("texround", "0"): "a 16-bit texel keeps its source's top bits",
        ("d3palsse", "1"): "each palette's entries four at a time with SSE",
        ("compact2", "1"): "on: one pass over the indices",
        ("compact2", "0"): "off: 0.1.104's compaction passes",
        ("ubcolor", "1"): "a GL_UNSIGNED_BYTE colour array goes into the vertex as its own bytes"}
WANT = {"r": {"texround": "1", "d3palsse": "1", "compact2": "1", "ubcolor": "1"},
        "c": {"texround": "1", "d3palsse": "1", "compact2": "0", "ubcolor": "1"},
        "t": {"texround": "0", "d3palsse": "1", "compact2": "1", "ubcolor": "1"},
        "o": {"texround": None, "d3palsse": None, "compact2": None, "ubcolor": "1"}}


def blocks(text):
    out, cur = [], None
    for line in text.splitlines():
        if "DllMain PROCESS_ATTACH" in line:
            cur = [line]
            out.append(cur)
        elif cur is not None:
            cur.append(line)
    return out


def block_state(lines):
    m = ATTACH.search(lines[0])
    st = {"exe": m.group(1).replace("\\", "/").rsplit("/", 1)[-1].lower() if m else "?",
          "glide": None, "detach": any("DllMain PROCESS_DETACH" in l for l in lines), "totals": []}
    for l in lines:
        s = l.strip()
        if l.startswith("  glide3x.dll  :") and st["glide"] is None:
            st["glide"] = l.split(":", 1)[1].split(" (module=")[0].strip()
        for k, rx in SW.items():
            mm = rx.match(s)
            if mm and k not in st:
                st[k] = (mm.group(1), mm.group(2))
        if s.startswith(("compact2 totals:", "d3palsse totals:", "tnl compact totals:")):
            st["totals"].append(s)
    return st


def check_block(st, arm, exe):
    probs = []
    if st["exe"] != exe:
        probs.append(f"loaded by {st['exe']}, not {exe}")
    g = (st["glide"] or "").lower()
    if not g or "not loaded" in g or "\\windows\\system32\\" in g:
        probs.append(f"glide3x.dll {st['glide'] or 'not named'} is not the game folder's (094i)")
    for k, want in WANT[arm].items():
        have = st.get(k)
        if want is None:
            if have is not None:
                probs.append(f"a {k}: line (0.1.104 has none)")
        elif have is None:
            probs.append(f"no {k}: line")
        elif have[0] != want or not have[1].startswith(TEXT.get((k, want), "")):
            probs.append(f"{k}: {have[0]} - {have[1][:70]}")
    return probs


def read_blocks(p):
    try:
        return [block_state(b) for b in blocks(p.read_text("latin-1", "replace"))]
    except OSError:
        return None


def icd_rounds(root, cs, notes):
    lines, bad, missing = [], 0, 0
    for rnd, dll in ROUNDS:
        p = root / f"icdlog_{rnd}.log"
        bl = read_blocks(p)
        ran = [c for c in cs if c["round"] == rnd and "did not run" not in c["problems"]]
        if not ran:
            lines.append(f"    {p.name}: no cell of the round ran")
            missing += 1
            continue
        if not bl:
            lines.append(f"    {p.name}: {'not there' if bl is None else 'no process in it'}")
            missing += 1
            continue
        if rnd.startswith("sys_"):
            arm = "o" if dll == "o" else "r"
            groups = sorted({c["group"] for c in ran})
            for g in groups:
                gc = [c for c in ran if c["group"] == g]
                gb = [b for b in bl if b["exe"] == EXE[g]]
                if len(gb) != len(gc):
                    bad += 1
                    lines.append(f"    {p.name}: {len(gb)} {EXE[g]} process(es) for {len(gc)} {g} run(s)")
                for b, c in zip(gb, gc):
                    pr = check_block(b, arm, EXE[g])
                    if pr:
                        bad += 1
                        lines.append(f"    {p.name} {c['name']}: {'; '.join(pr)}")
                    if g == "tse" and c["kind"] == "timed" and arm == "r":
                        tot = [t for t in b["totals"] if t.startswith("compact2 totals")]
                        notes.append(f"TSE {c['name']}: " + (tot[-1][:230] if tot else
                                     "no compact2 totals line (the process did not exit cleanly)"))
            stray = [b["exe"] for b in bl if b["exe"] not in {EXE[g] for g in groups}]
            if stray:
                bad += 1
                lines.append(f"    {p.name}: process(es) of no cell of the round: {', '.join(stray)}")
            lines.append(f"    {p.name}: {len(bl)} process(es) for {len(ran)} run(s), "
                         f"{sum(b['detach'] for b in bl)} exited cleanly")
        else:
            last = ran[-1]
            arm = "o" if dll == "o" else (last["arm"] or "r")
            pr = check_block(bl[-1], arm, EXE.get(last["group"], "?"))
            bad += bool(pr)
            lines.append(f"    {p.name} (last cell {last['name']}, arm {arm}): {'; '.join(pr) or 'as its arm'}")
    v = FAIL if bad else NOV if missing else PASS
    return v, "icd log, timed rounds: each process's switch lines are its arm's", lines


def last_totals(st):
    """(tnl compact, compact2, d3palsse) totals matches - each kind's LAST line in the process. The
    counters are process-wide and never reset, and fxapi.c prints them at the end of EVERY context, so
    the last line of each kind is the process's total (DOOM 3 ends three contexts: two at 0 first)."""
    tn = c2 = d3 = None
    for t in st["totals"]:
        tn = TNLTOT.match(t) or tn
        c2 = C2TOT.match(t) or c2
        d3 = D3TOT.match(t) or d3
    return tn, c2, d3


def arm_blocks(root, cs):
    """([(where, arm, block state)] for every process an ICD log the gate fetched holds whose arm is
    known, [logs not there]). The Quake, RtCW and DOOM 3 rounds' logs keep only the last process (the
    last cell's arm); the CS/TSE rounds' keep every process, all of the round's DLL."""
    out, gone = [], []
    for rnd, dll in ROUNDS:
        p = root / f"icdlog_{rnd}.log"
        bl = read_blocks(p)
        ran = [c for c in cs if c["round"] == rnd and "did not run" not in c["problems"]]
        if not bl or not ran:
            gone.append(p.name)
            continue
        if rnd.startswith("sys_"):
            out += [(f"{p.name} process {i + 1} ({b['exe']})", "o" if dll == "o" else "r", b)
                    for i, b in enumerate(bl)]
        else:
            last = ran[-1]
            out.append((f"{p.name} (last cell {last['name']})", "o" if dll == "o" else (last["arm"] or "r"), bl[-1]))
    for label in SHOTS:
        p = root / f"icdlog_shot_{label}.log"
        bl = read_blocks(p)
        if bl:
            out.append((p.name, SHOT.match(label)["arm"], bl[-1]))
        else:
            gone.append(p.name)
    for arm, tags in D3RUNS.items():
        for tag in tags:
            p = root / f"icdlog_d3f_{tag}.log"
            bl = read_blocks(p)
            if bl:
                out.append((p.name, arm, bl[-1]))
            else:
                gone.append(p.name)
    return out, gone


def compact2_card(root, cs):
    """did COMPACT2 run on the card, and do its counters add up (the docstring's rule)"""
    faults, lines, proof, quiet, chunked, untold = [], [], [], 0, 0, []
    procs, gone = arm_blocks(root, cs)
    for where, arm, st in procs:
        tn, c2, _ = last_totals(st)
        has_c2 = any(t.startswith("compact2 totals:") for t in st["totals"])
        if arm not in ("r", "t"):              # COMPACT2=0 (c) or 0.1.104 (o): it must not have run
            if has_c2:
                faults.append(f"{where} (arm {arm}): wrote compact2 totals - COMPACT2 ran in an arm where it is off")
            continue
        if tn is None:
            if has_c2:
                faults.append(f"{where}: compact2 totals and no tnl compact totals line")
            else:
                untold.append(where)           # ended no context: closed by force
            continue
        if tn.group(1) == "0":
            faults.append(f"{where}: RETROGL_TNL_COMPACT=0 - no compaction ran, so no COMPACT2 (the plan never sets it)")
            continue
        if c2 is None:
            faults.append(f"{where} (arm {arm}): tnl compact totals and no compact2 totals line - COMPACT2 did "
                          f"not run where it is on")
            continue
        gathered, one, chunk = int(tn.group(4)), int(c2.group(1)), int(c2.group(2))
        if one + chunk != gathered:
            faults.append(f"{where}: {one} + {chunk} gathers numbered, {gathered} gathered - the counters disagree")
            continue
        if gathered == 0:
            quiet += 1
            continue
        lines.append(f"    {where} (arm {arm}): {gathered} gathered - {one} drawn from the one pass's numbering, "
                     f"{chunk} numbered chunk by chunk, {c2.group(3)} pass(es) ran again"
                     + ("" if st["detach"] else " (no process-exit line)"))
        if one > 0:
            proof.append(where)
        else:
            chunked += 1
    lines += [f"    {w}: no totals (it ended no context - closed by force)" for w in untold]
    lines += [f"    !!! {f}" for f in faults]
    lines.append(f"    {len(procs)} process(es) read, {quiet} with COMPACT2 on and no gather (Quake III, RtCW, "
                 f"CS 1.6 gather none); {len(gone)} log(s) not there" + (f": {', '.join(gone[:6])}" if gone else ""))
    if faults:
        return FAIL, f"compact2 on the card: {len(faults)} process(es) contradict COMPACT2's switch or counters", lines
    if proof:
        return PASS, (f"compact2 on the card: {len(proof)} process(es) drew gathers from COMPACT2's one-pass "
                      f"numbering, and every COMPACT2 process's gathers add up"), lines
    return NOV, (f"compact2 on the card: no process with COMPACT2 on drew a gather from its one pass's numbering "
                 f"({chunked} gathered and numbered every gather chunk by chunk, {quiet} gathered none, "
                 f"{len(untold)} closed by force) - COMPACT2's one pass is not shown on the card"), lines


def d3_exit(root):
    bl = read_blocks(root / "icdlog_doom3_105b.log")
    if not bl:
        return NOV, "doom3 exit: no ICD log of round doom3_105b", []
    b = bl[-1]
    tn, c2, d3 = last_totals(b)
    lines = [f"    (last of {sum(t.startswith(m.string.split(':')[0] + ':') for t in b['totals'])}) {m.string[:240]}"
             for m in (tn, c2, d3) if m]
    if b["exe"] != "doom3.exe":
        return NOV, f"doom3 exit: the round's last process is {b['exe']}, not DOOM 3", lines
    if not b["detach"]:
        return NOV, "doom3 exit: d3_proof's DOOM 3 was closed by force - no exit lines", lines
    if not (c2 and d3):
        return NOV, (f"doom3 exit: DOOM 3 exited but wrote no {'compact2' if not c2 else 'd3palsse'} "
                     f"totals line"), lines
    one, chunk, again = (int(c2.group(i)) for i in (1, 2, 3))
    sse, built = int(d3.group(2)), int(d3.group(3))
    v = PASS if one > 0 and sse > 0 else NOV
    return v, (f"doom3 exit: COMPACT2's one pass numbered {one} gathered draw(s) ({chunk} chunk by chunk, "
               f"{again} pass(es) ran again" + (f"; {tn.group(4)} gathered in all" if tn else "") +
               f"), D3PALSSE built {sse} of {built} palette(s) with SSE"), lines


def shot_info(root, label):
    m = SHOT.match(label)
    arm, depth = m["arm"], m["depth"]
    probs = []
    d = root / "shots" / label
    try:
        rec = json.loads((d / "run.json").read_text())
    except (OSError, ValueError):
        return {"ok": False, "problems": ["no run.json"]}
    if str(rec.get("depth")) != depth:
        probs.append(f"depth {rec.get('depth')}")
    if rec.get("lane") != "quake3:allours":
        probs.append(f"lane {rec.get('lane')}")
    tr = (rec.get("env") or {}).get("RETROGL_TEXROUND")
    if (tr != "0") if arm == "t" else (tr is not None):
        probs.append(f"RETROGL_TEXROUND={tr}")
    glide = str(rec.get("glide"))
    if G094I[:8] not in glide or "game-local" not in glide:
        probs.append(f"Glide {rec.get('glide')!r} is not 094i beside the game")
    if not ((d / "fb1.png").is_file() and (d / "fb2.png").is_file()):
        probs.append("no fb1.png/fb2.png")
    try:
        tag = log_tag((d / "game.log").read_text("latin-1", "replace"))
    except OSError:
        tag = None
    if tag != VERSION[arm]:
        probs.append(f"the game log names {tag or 'no build'}, not {VERSION[arm]}")
    bl = read_blocks(root / f"icdlog_shot_{label}.log")
    if not bl:
        probs.append("no ICD log")
    else:
        probs += check_block(bl[-1], arm, "quake3.exe")
    return {"ok": not probs, "problems": probs, "close": rec.get("close")}


# ---- the pictures -------------------------------------------------------------------------------

def pair(fc, root, la, lb):
    """{px, rows (set of differing rows), compared, height} over the rows both labels' captures agree
    on (framecmp.py's stable_rows), or None"""
    try:
        ia, ra = fc.stable_rows(root / "shots" / la)
        ib, rb = fc.stable_rows(root / "shots" / lb)
    except (OSError, SystemExit, ValueError):
        return None
    if ia.size != ib.size:
        return None
    w, h = ia.size
    pa, pb = ia.tobytes(), ib.tobytes()
    rows, px = set(), 0
    for y in sorted(ra & rb):
        a, b = pa[y * w * 3:(y + 1) * w * 3], pb[y * w * 3:(y + 1) * w * 3]
        if a != b:
            rows.add(y)
            px += sum(1 for x in range(0, 3 * w, 3) if a[x:x + 3] != b[x:x + 3])
    return {"px": px, "rows": rows, "compared": len(ra & rb), "height": h}


def pictures(root):
    out = []
    try:
        fc = load_module("framecmp", EVID / "perf_1220" / "trilist" / "framecmp.py")
    except (OSError, ImportError) as e:
        return [(NOV, f"pictures: framecmp.py could not be loaded ({e})", [])]
    shots = {l: shot_info(root, l) for l in SHOTS}
    shot_lines = [f"    shot {l}: {'ok' if s['ok'] else '; '.join(s['problems'])}"
                  + ("" if s.get("close") in (True, None) else " (closed by force)") for l, s in shots.items()]
    cache = {}

    def get(a, b):
        if (a, b) not in cache:
            cache[(a, b)] = pair(fc, root, a, b)
        return cache[(a, b)]

    def show(a, b, p):
        if p is None:
            return f"{a} vs {b}: not compared"
        rows = sorted(p["rows"])
        return (f"{a} vs {b}: {p['px']} px in {len(rows)} of {p['compared']} rows compared"
                + (f" (rows {', '.join(map(str, rows[:8]))}{' ...' if len(rows) > 8 else ''})" if rows else ""))

    for i, (label, kind, arm_a, arm_b) in enumerate(CLAIMS):
        lines = list(shot_lines) if i == 0 else []
        reps = [(arm_a[0], arm_a[1]), (arm_b[0], arm_b[1])]
        cross = [(x, y) for x in arm_a for y in arm_b]
        rp = [(x, y, get(x, y)) for x, y in reps]
        cp = [(x, y, get(x, y)) for x, y in cross]
        lines += [f"    repeat {show(x, y, q)}" for x, y, q in rp] + [f"    cross  {show(x, y, q)}" for x, y, q in cp]
        bad_shots = sorted(l for l in set(arm_a) | set(arm_b) if not shots[l]["ok"])
        allp = [q for _, _, q in rp + cp]
        if any(q is None for q in allp):
            v, why = NOV, "a pair could not be compared"
        elif any(2 * q["compared"] < q["height"] for q in allp):
            v, why = NOV, "fewer than half the frame's rows held still in a capture pair"
        elif bad_shots:
            v, why = NOV, f"shot(s) not their arm's: {', '.join(bad_shots)}"
        else:
            allow = NOISE_ROWS
            rows = [len(q["rows"]) for _, _, q in cp]
            px = [q["px"] for _, _, q in cp]
            reprows = [len(q["rows"]) for _, _, q in rp]
            what = (f"cross-arm pairs differ in {', '.join(map(str, rows))} row(s) ({', '.join(map(str, px))} px); "
                    f"the repeats in {', '.join(map(str, reprows))}; this frame's run-to-run noise: {allow} row(s)")
            if max(reprows) > allow:
                v, why = NOV, "an arm's own two shots differ beyond the frame's noise (not reproducible) - " + what
            elif kind == "same":
                v = PASS if max(rows) <= allow else FAIL
                why = (("0 pixels differ across the arms" if max(px) == 0 else "within the frame's own noise - " + what)
                       if v == PASS else "beyond the frame's own noise - " + what)
            else:
                if min(rows) > allow:
                    v, why = PASS, "every cross-arm pair beyond the frame's own noise - " + what
                elif max(rows) <= allow:
                    v, why = FAIL, "TEXROUND changed no more than the frame's own noise - " + what
                else:
                    v, why = NOV, "some cross-arm pairs beyond the noise and some not - " + what
        out.append((v, f"{label}: {why}", lines))
    return out


def d3_frames(root):
    """(verdict, text, lines, decides): only "no frame repeats exactly in both arms" - four whole runs
    of the right arms that cannot show identity - leaves the gate to the other criteria"""
    try:
        ct = load_module("cmp_tl", EVID / "perf_1220" / "trilist" / "gate" / "cmp_tl.py")
    except (OSError, ImportError) as e:
        return NOV, f"doom3 frames: cmp_tl.py could not be loaded ({e})", [], True
    lines, probs, runs = [], [], {}
    want = [f"{D3RES}_{i}.png" for i in range(D3SHOTS)]
    for arm, tags in D3RUNS.items():
        for tag in tags:
            f = ct.frames(root / "shots_d3" / f"{tag}_")
            try:
                t = (root / f"d3frames_{tag}.log").read_text("latin-1", "replace")
            except OSError:
                t = ""
            pr = []
            if sorted(f) != want:
                pr.append(f"{len(f)} frame(s), not the {D3SHOTS} it takes ({D3RES}_0 to _{D3SHOTS - 1})"
                          + (f": {', '.join(sorted(set(f) - set(want))[:3])} is not one" if set(f) - set(want) else ""))
            if f"system ICD {MD5['r'][:8]}" not in t:
                pr.append("its log does not name the 0.1.105 system ICD")
            if "(folder listed: gone)" not in t:
                pr.append("its log does not say the staged Glide was removed")
            try:
                tg = log_tag((root / "shots_d3" / f"{tag}_qconsole.log").read_text("latin-1", "replace"))
            except OSError:
                tg = None
            if tg != "0.1.105":
                pr.append(f"the console log names {tg or 'no build'}")
            bl = read_blocks(root / f"icdlog_d3f_{tag}.log")
            pr += ["no ICD log"] if not bl else check_block(bl[-1], arm, "doom3.exe")
            lines.append(f"    run {tag} ({'COMPACT2 on' if arm == 'r' else 'RETROGL_COMPACT2=0'}): "
                         f"{len(f)} frame(s); {'; '.join(pr) or 'ok'}")
            probs += pr
            runs[tag] = f
    if probs:
        return NOV, ("doom3 frames: a run is missing, short of its frames or not its arm's (see below) - the "
                     "frames were not compared, and that decides"), lines, True
    fa = [runs[t] for t in D3RUNS["r"]]
    fb = [runs[t] for t in D3RUNS["c"]]
    ident, bad, look, drift, partial = [], [], [], [], []
    for k in sorted(set().union(*(f.keys() for f in fa + fb))):
        ha = [f[k] for f in fa if k in f]
        hb = [f[k] for f in fb if k in f]
        if len(ha) < 2 or len(hb) < 2:
            partial.append(k)
            lines.append(f"    frame {k}: in {len(ha)} and {len(hb)} of the arms' 2 runs - not judged")
            continue
        A, B = [ct.load(x) for x in ha], [ct.load(x) for x in hb]
        same, same_any, cross, cross_any = [], False, [], False
        for arm_frames in (A, B):
            for x, y in itertools.combinations(arm_frames, 2):
                sh, anyd = ct.changed(x, y, 8)
                same.append(sh)
                same_any |= anyd
        for x, y in itertools.product(A, B):
            sh, anyd = ct.changed(x, y, 8)
            cross.append(sh)
            cross_any |= anyd
        v = ct.judge(same, cross, same_any, cross_any)
        if not same_any:                          # each arm's runs pixel-identical: a repeating frame
            if cross_any:
                bad.append(k)
                note = "REPEATS in each arm and DIFFERS across them"
            else:
                ident.append(k)
                note = "identical in all four runs"
        elif v == "CHANGED":
            bad.append(k)
            note = "CHANGED (drifts only below 8 levels within each arm, beyond them across)"
        elif v == "beyond spread":
            look.append(k)
            note = "drifts; cross max beyond the same-arm max - to look at"
        else:
            drift.append(k)
            note = f"drifts; {v}"
        lines.append(f"    frame {k}: same max {100 * max(same):.3f} %, cross max {100 * max(cross):.3f} % - {note}")
    tail = (f"; {len(look)} drifting frame(s) to look at ({', '.join(look)})" if look else "")
    if bad:
        return FAIL, f"doom3 frames: COMPACT2 changes pixels its own runs do not, in {', '.join(bad)}" + tail, \
            lines, True
    if ident:
        return PASS, (f"doom3 frames: {len(ident)} frame(s) repeat exactly in both arms and are identical across "
                      f"them ({', '.join(ident)}); {len(drift) + len(look)} drift" + tail), lines, True
    return NOV, ("doom3 frames: no frame repeats exactly in both arms - DOOM 3's frames cannot show it here; "
                 "the host proof (../icd0105_compact2) stands (all four runs whole and their arms', so this "
                 "alone does not decide)" + tail), lines, False


def box_restored(root):
    lines, ok = [], True
    for f, want in (("box_state_after.txt", "BOX STATE: as found"), ("local_glides_after.txt", "LOCAL GLIDES: none")):
        try:
            t = (root / f).read_text("latin-1", "replace")
        except OSError:
            lines.append(f"    {f}: not there")
            ok = False
            continue
        last = [l for l in t.splitlines() if l.startswith(want.split(":")[0] + ":")]
        good = bool(last) and last[-1].startswith(want)
        ok &= good
        lines.append(f"    {f}: {last[-1] if last else 'no verdict line'}")
    return (PASS if ok else FAIL), "box restored: as the gate found it", lines


# ---- the report ---------------------------------------------------------------------------------

def main(argv):
    plan_only = "--plan" in argv
    args = [a for a in argv[1:] if a != "--plan"]
    root = Path(args[0]).resolve() if args else HERE
    probs = plan_problems(root)
    if plan_only:
        for p in probs:
            print("!!!", p)
        n = sum(len(json.loads((root / f"cells_{r}.json").read_text())) for r, _ in ROUNDS
                if (root / f"cells_{r}.json").is_file())
        print(f"PLAN {'OK' if not probs else 'NOT AS PLANNED'}: {len(ROUNDS)} rounds, {n} cells")
        return 1 if probs else 0
    try:
        rtm = load_module("analyse_rtmodes", EVID / "perf_1221" / "rtmodes" / "analyse_rtmodes.py")
    except (OSError, ImportError, AttributeError):
        rtm = None
    cs = cells(root, rtm)
    notes = [f"the cells files differ from the plan: {p}" for p in probs]
    try:
        base = [l for l in (root / "box_state_before.txt").read_text("latin-1", "replace").splitlines()
                if l.startswith("BASELINE:")]
    except OSError:
        base = []
    if base:
        notes.append(base[-1])
        if G094I[:8] in base[-1]:
            notes.append("system32's Glide is 094i too, so a cell's glide3x_md5 cannot tell the copy beside the "
                         "game from system32's: only the ICD log's glide path shows which loaded, for the "
                         "processes the logs keep (each main round's last, every shot and frames run, every "
                         "CS and TSE process)")
    out = [f"ICD 0.1.105 release gate on .124 - gatesum.py, {time.strftime('%Y-%m-%d %H:%M:%S')}",
           f"r = 0.1.105 ({MD5['r'][:8]}), c = r with RETROGL_COMPACT2=0, o = 0.1.104 ({MD5['o'][:8]}); "
           f"h5 Glide 094i ({G094I[:8]}) beside every game", "", "== cells, in the order they ran",
           f"{'round':<11s} {'cell':<12s} {'arm':<3s} {'fps':>10s} {'how':<13s} {'icd':<8s} {'glide':<8s} "
           f"{'tag':<8s} problems"]
    for c in cs:
        fps = f"{c['fps']:.4f}" if c["fps"] is not None else "-"
        out.append(f"{c['round']:<11s} {c['name']:<12s} {c['arm'] or '-':<3s} {fps:>10s} {c['how']:<13s} "
                   f"{(c.get('icd') or '-')[:8]:<8s} {(c.get('glide') or '-')[:8]:<8s} {c.get('tag') or '-':<8s} "
                   f"{'; '.join(c['problems'])}")
    rt = timed(cs, "rt16")
    if rt:
        out += ["", "== RtCW: the game's fps and the demo body's (419 frames from the frame records)"]
        for c in rt:
            g, b = c["fps"], c.get("body")
            out.append(f"{c['name']:<10s} game {g if g is not None else float('nan'):8.2f}  "
                       + ((f"body {b:8.2f}" + (f"  ({c['body_why']})" if c.get("body_why") else ""))
                          if b else f"body - ({c.get('body_why')})"))
    crit = []                        # (required, verdict, text, detail lines)
    for g, label in GROUPS:
        v, t = speed(cs, g, label, notes)
        crit.append((True, v, t, []))
    v, t = d3_pairs(cs, notes)
    crit.append((True, v, t, []))
    v, t, lines = cells_criterion(cs)
    crit.append((True, v, t, lines))
    v, t, lines = icd_rounds(root, cs, notes)
    crit.append((True, v, t, lines))
    for v, t, lines in pictures(root):
        crit.append((True, v, t, lines))
    v, t, lines = compact2_card(root, cs)
    crit.append((True, v, t, lines))
    v, t, lines, decides = d3_frames(root)
    crit.append((decides, v, t, lines))
    v, t, lines = d3_exit(root)
    crit.append((False, v, t, lines))
    v, t, lines = box_restored(root)
    crit.append((True, v, t, lines))
    out += ["", "== criteria"]
    for req, v, t, lines in crit:
        out.append(f"{v:<10s}  {t}" + ("" if req else "   [does not decide the gate]"))
        out += lines
    out += ["", "== notes"] + [f"  {n}" for n in notes or ["(none)"]]
    req = [(v, t) for r, v, t, _ in crit if r]
    failed = [t.split(":")[0] for v, t in req if v != PASS]
    out += ["", "== GATE: " + (f"PASS - all {len(req)} required criteria passed" if not failed else
                              f"NOT PASSED - {len(failed)} of {len(req)} required criteria are not PASS: "
                              + "; ".join(failed))]
    text = "\n".join(out) + "\n"
    (root / "summary.txt").write_text(text)
    sys.stdout.write(text)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
