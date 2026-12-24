#!/usr/bin/env python3
r"""mksyn_def.py - synthetic step folders for defsum.py's dry run and its tests (lever D on .124, ICD candidate
0.1.108-defer, clean-room lane, 2026-12-24), built from REAL .124 data of earlier gates the way the out-of-sample
PGO step's checks/mksyn_oos.py builds oossum.py's. It reads finished gates' folders (tracked files only) and writes
only under <out>. Nothing here talks to the box.

    python3 checks/mksyn_def.py A|B <out> good|faults|answers      write a set
    python3 checks/mksyn_def.py A|B --want good|faults|answers <defsum output>
        exit 0 when defsum.py's output holds every line the set was built to give (WANT), else 1

STEP A, good: every round, cell and frame of checks/mkcells_def.py's plan, laid out as run_step.sh writes them
(one v56k_aa_round invocation a cell: round_<round>/<cell>/<cell>/results.csv). Every row is a REAL .124 row of
the same title and mode from the 0.1.106 gate (../../perf_1223/icd0106: RtCW, Quake III x16 and x32, Quake II
x32, Serious Sam TSE, DOOM 3 640x480x32) with: icd_md5 = the cell's DLL (C 171734cf..., L a73eb2b5...),
glide3x_md5 = the box's d2c099dc..., status ok, the version in the engine text the DLL's, the engine's `[env ...]`
the cell's switches after the bench's FX_GLIDE_SWAPINTERVAL=0, the stamp a synthetic clock (a minute a cell in
the plan's order) and the fps SET from GOOD_A (synthetic numbers; TSE's through its note's "N frames in S s",
DOOM 3's through frames/seconds; DOOM 3's row note emptied and its exe the 1.3 one). Beside each row a real
versions.json carrying today's kernel pair, and for DOOM 3 a SYNTHETIC game log whose "guid set to" line is
redacted (no real DOOM 3 log is ever copied). Each cell's ICD log is a REAL 0.1.106-gate process block of its
title (Quake II's from ../../perf_1220/ubcolor/gate) with the lines this build writes for the cell's arm PLANTED
in the fork's formats (fxdd.c:1826, fxtris.c:796/810/840): the switch line after each context's "color16:" line,
D's totals at each "wglDeleteContext: enter" (deferrals ~90 a frame), and A0's B0 / DEFER lines every 100 frames.
The frames: the 0.1.106 gate's real triples (rta16 / rtb16 / rta16r, q3a16 / q3b16 / q3a16r, q3a32 / q3b32 /
q3a32r: 0 px B-specific there) under this step's labels, and the control's middle a2_q3_16_d0L = q3a16 with a
64x64 block raised 40 levels in both captures (a synthetic stand-in for FX_LOD_BIAS=1); each game.log a synthetic
line naming 0.1.108-defer. kmd_before.txt and kmd_after.txt: kmd_state.py's lines for today's pair.
Expected: RESULT: VALID, no problem, no answer note, exit 0, and DECISION D PASSES, B "A0 holds" (waiting for
A1), W "question 2" (RtCW W +2.50 %), C36 "joins the build after next" (white +1.87 %, beyond off's spread).

STEP A, faults: good, then 16 planted faults, each one problem line (EXPECTED_FAULT_LINES_A); the missing frame
also leaves its triple with no verdict (1 answer note, EXPECTED_FAULT_NOTES_A); RESULT: INVALID, exit 1:
   1 a3/rt16_d940_2 loaded L's ICD                    9 DOOM 3's warm-up ran the other DOOM3.exe (1.3.1)
   2 a4/q3_32_d940_3 has no row                       10 DOOM 3's d0 game log has an unredacted guid line
   3 a5/tse_d0_2's ICD log has D's switch line        11 DOOM 3's d940 CD key could NOT be put back
   4 a6q/q2_32_d940_1's ICD log has none              12 a4/q3_16_d0_2 ran another Glide
   5 a3/rt16_d0_3's ICD log: one line x150 (I7)       13 a8/rt16_W_2 ran without RETROGL_TEST_WDEPTH=1
   6 frame a2_q3_16_d940 names build 0.1.105          14 a0/q3_16_c0_1's ICD log has no B0 line
   7 the kernel pair after the step differs           15 frame a2_rt16_d0r was never taken
   8 a7m/q3_16_C_1 has no versions.json               16 a7t/tse_C_1's ICD log was never fetched
STEP A, answers: good with ANSWERS_A's numbers: RtCW d940 +0.59 % (the D rule fails, and under about +1 %: the
stall model is wrong), Quake III x32 d940 SLOWER (speed_verdict's note and D's cost), A0's stop rule met (RtCW's
eligible draws carry 0.40 of the vertex bytes), Quake III x32's d940 frame with a 16x16 block raised (DIFFERS), no
deferral in any Quake III x16 d940 cell (D did not engage), the layout arm C slower than L in RtCW, and A8's W
+1.56 % (drop W) and white +0.94 % (C36 not shown). Exactly EXPECTED_ANSWER_NOTES_A (8) answer notes, no
problem, RESULT: VALID, exit 0.

STEP B, good: round B1 (a warm-up and 4 runs of each of m0, k16384, k4096, k1024, k0) from P1's REAL Quake III
x16 rows (../../perf_1223/glide094m_shadow round_q3: ICD 0.1.100 aa5b20e2 over the staged 094m f202aa9a, 1260
frames) with the cell's environment (FX_GLIDE_SHADOWFIFO, _CAP, _LOG) in the engine, the fps set so that each
cap's frame time over m0's is B_GOOD_MS (cap 0 +0.20 ms: under +0.376 and +0.702; 4096 +0.70 and 1024 +0.24:
inside H0; 16384 +0.90 as P1 measured), and each armed cell's shadow log P1's real sf_q3_16_m2_1.log lines with
cap= the cell's cap (sflogs/; absent.txt names the m0 cells and the warm-up); every glidelog verdict 0 error lines;
regcheck, clear and unstage clean; the kernel pair. Expected: RESULT: VALID, no problem, no answer note.
STEP B, faults: good, then 11 planted faults, each one problem line (EXPECTED_FAULT_LINES_B), no answer note:
   1 m0_2 left a shadow log            5 unstage_after.txt has no UNSTAGE line   9 regcheck: a stored knob
   2 k4096_m2_2's log has cap=16384    6 k16384_m2_4's log was never fetched     10 k1024_m2_1's bench log says
   3 k1024_m2_3's glidelog: an error   7 m0_3's environment carries _CAP         FORCE-killed
   4 k0_m2_1 drew 1259 frames          8 k4096_m2_1 loaded C's ICD               11 the kernel pair changed
STEP B, answers: good with cap 0 at +0.515 ms (NOT SEPARATED from +0.515) and cap 4096 at +0.45 ms (off both
prediction columns: the model's mode-2 physics is wrong). Exactly EXPECTED_ANSWER_NOTES_B (2), no problem.
"""
import csv
import io
import json
import re
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent                   # defer124/checks
EV = HERE.parents[2]                                      # .../evidence
sys.path.insert(0, str(HERE))
import mkcells_def as mk  # noqa: E402

EXPECTED_FAULT_LINES_A = 16
EXPECTED_FAULT_NOTES_A = 1
EXPECTED_ANSWER_NOTES_A = 8
EXPECTED_FAULT_LINES_B = 11
EXPECTED_FAULT_NOTES_B = 0
EXPECTED_ANSWER_NOTES_B = 2

G6 = EV / "perf_1223" / "icd0106"
GS = EV / "perf_1223" / "glide094m_shadow"
VERSIONS = EV / "perf_1222" / "icd0106q" / "round_main_a1" / "q2_32_a1" / "versions.json"
TEMPLATES_A = {"rt16": G6 / "round_main_a1/q2rt/rt16_a1", "q3_16": G6 / "round_main_a1/q316/q3_16_a1",
               "q3_32": G6 / "round_main_a1/q3_32_a1/q3_32_a1", "q2_32": G6 / "round_main_a1/q2rt/q2_32_a1",
               "tse": G6 / "round_tse_a1/all/tse_a1", "d3": G6 / "round_d3_a1/d3_a1/d3_a1"}
LOGS_A = {"rt16": G6 / "icdlog_shot_rta16.log", "q3_16": G6 / "icdlog_shot_q3a16.log",
          "q3_32": G6 / "icdlog_shot_q3a32.log", "q2_32": EV / "perf_1220/ubcolor/gate/icdlog_q2.log",
          "tse": G6 / "icdlog_tse_a1.log", "d3": G6 / "icdlog_d3_a1.log"}
SHOT_SRC = {"a2_rt16_d0": "rta16", "a2_rt16_d940": "rtb16", "a2_rt16_d0r": "rta16r",
            "a2_q3_16_d0": "q3a16", "a2_q3_16_d940": "q3b16", "a2_q3_16_d0L": "q3a16", "a2_q3_16_d0r": "q3a16r",
            "a2_q3_32_d0": "q3a32", "a2_q3_32_d940": "q3b32", "a2_q3_32_d0r": "q3a32r"}
TEMPLATES_B = {"m0": GS / "round_q3/q3_16_m0_1", "m2": GS / "round_q3/q3_16_m2_1"}
SFLOG_B = GS / "sflogs" / "sf_q3_16_m2_1.log"
D3LOG = "doom3-retrogl_640x480_32_cfg5.log"
D3_13, D3_131 = "7cd77c22b38c223ef1047083e374875a", "aeb70394c2fb93a8d16b727c66fcaf38"
GLIDE_A = "d2c099dcec69fad30b6aace6d3eecf5f"
P_MD5 = "aa5b20e20f4d8e4e973c2073b158aa31"
KMD = {"vcr_display": ("C:\\WINDOWS\\system32\\vcrdd.dll", "52818d769bdde94bdadcb96c943771f8", "140670"),
       "vcr_miniport": ("C:\\WINDOWS\\system32\\drivers\\vcrmp.sys", "acded001a9557f87e8ff8891c2590913", "138035")}
NOTE_FRAMES = re.compile(r"(\d+) frames in ([\d.]+) s")
CLOCK = "2026-12-25T00:00:00Z"
KNOB_SUFFIX = " (a test knob: the picture is wrong on purpose)"

# STEP A's fps: (round, title, arm) -> the arm's runs in order (a warm-up gets its arm's first run's number)
GOOD_A = {("a0", "rt16", "c0"): [95.0], ("a0", "rt16", "c940"): [96.5],
          ("a0", "q3_16", "c0"): [150.0], ("a0", "q3_16", "c940"): [150.5],
          ("a3", "rt16", "d0"): [96.0, 96.2, 95.9, 96.1, 96.0, 96.1],
          ("a3", "rt16", "d940"): [98.0, 98.1, 97.9, 98.2, 98.0, 98.1],             # +2.08 %: the D rule holds
          ("a4", "q3_16", "d0"): [157.1, 157.3, 157.2, 157.0], ("a4", "q3_16", "d940"): [157.2, 157.1, 157.3, 157.2],
          ("a4", "q3_32", "d0"): [122.1, 122.3, 122.2, 122.0], ("a4", "q3_32", "d940"): [122.2, 122.1, 122.2, 122.3],
          ("a8", "rt16", "off"): [96.0, 96.2, 96.1], ("a8", "rt16", "W"): [98.5, 98.4, 98.6],
          ("a8", "rt16", "white"): [97.9, 97.8, 98.0], ("a8", "rt16", "both"): [100.0, 100.1, 99.9],
          ("a8", "q3_16", "off"): [157.0, 157.2, 157.1], ("a8", "q3_16", "W"): [159.8, 159.9, 159.7],
          ("a8", "q3_16", "white"): [158.6, 158.5, 158.7], ("a8", "q3_16", "both"): [162.4, 162.5, 162.3],
          ("a7m", "rt16", "L"): [96.0, 96.2, 96.1, 96.0], ("a7m", "rt16", "C"): [96.1, 96.0],
          ("a7m", "q3_16", "L"): [157.1, 157.3, 157.2, 157.0], ("a7m", "q3_16", "C"): [157.2, 157.1],
          ("a6q", "q2_32", "d0"): [173.1, 173.3, 173.2], ("a6q", "q2_32", "d940"): [173.2, 173.1, 173.3],
          ("a5", "tse", "d0"): [49.40, 49.46], ("a5", "tse", "d940"): [49.43, 49.45],
          ("a7t", "tse", "L"): [49.40, 49.46, 49.42, 49.44], ("a7t", "tse", "C"): [49.43, 49.45],
          ("a6d", "d3", "d0"): [12.10], ("a6d", "d3", "d940"): [12.15]}
ANSWERS_A = {("a3", "rt16", "d940"): [96.6, 96.7, 96.5, 96.6, 96.7, 96.6],     # +0.59 %: fails, under +1 %
             ("a4", "q3_32", "d940"): [121.6, 121.5, 121.7, 121.6],             # beyond d0's spread, below
             ("a8", "rt16", "W"): [97.6, 97.5, 97.7],                           # +1.56 %: drop W
             ("a8", "rt16", "white"): [97.0, 96.9, 97.1],                       # +0.94 %: C36 not shown
             ("a7m", "rt16", "C"): [95.5, 95.4]}                                # layout: C below L
# A0's counters a frame (B0: share eligKB/allKB, kcyc_vtx + kcyc_emit at 2004.5 cycles a us)
B0_GOOD = {"rt16": dict(runs=2400, elig=600, eligKB=6000, allKB=9900, tris=12, clipdraws=40, clipped=300,
                        rejected=900, kcyc_vtx=900, kcyc_emit=700, verts=60000),          # 0.606, 0.798 ms
           "q3_16": dict(runs=1800, elig=500, eligKB=5200, allKB=7400, tris=10, clipdraws=30, clipped=200,
                         rejected=700, kcyc_vtx=700, kcyc_emit=500, verts=45000)}         # 0.703, 0.599 ms
B0_ANSWER_RT = dict(B0_GOOD["rt16"], eligKB=3960)                                         # 0.400: the stop rule
DEFER_PER_FRAME = {"rt16": 91, "q3_16": 62, "q3_32": 62, "q2_32": 40, "tse": 120, "d3": 300}

# STEP B: each arm's frame time over m0's, ms; m0 at M0_FPS; JITTER (fps) by run number
B_GOOD_MS = {"m0": 0.0, "k16384": 0.90, "k4096": 0.70, "k1024": 0.24, "k0": 0.20}
B_ANSWER_MS = {"k0": 0.515, "k4096": 0.45}
M0_FPS = 154.4
JITTER = (0.0, 0.1, -0.1, 0.0)

WANT = {
    ("A", "good"): ["RESULT: VALID", "  DECISION D: PASSES", "  DECISION B: A0 holds",
                    "  DECISION W: question 2 in section 4 (RtCW +2.50 %", "  DECISION C36: joins the build after next",
                    "THE STOP RULE (RtCW c0): holds", "RtCW x16 - THE D RULE", "+2.08 %, 6 of 6 d940 runs above d0's median -> HOLDS",
                    "RtCW 1024x768x16: a2_rt16_d0/a2_rt16_d940/a2_rt16_d0r", "-> SAME FRAME",
                    "the comparison sees a LOD-bias change", "A6 DOOM 3 640x480x32, 1 + 1 (reported, never a verdict)"],
    ("A", "faults"): ["RESULT: INVALID", "  !!! round_a3/rt16_d940_2 (d940, C): icd_md5 a73eb2b5, not C's 171734cf",
                      "  !!! round_a4/q3_32_d940_3 (d940, C): no results.csv row",
                      "  !!! a5/tse_d0_2: 1 switch line(s)", "  !!! a6q/q2_32_d940_1: no switch line",
                      "  !!! I7: a3/rt16_d0_3 process #1", "  !!! shot a2_q3_16_d940: its game log names build 0.1.105",
                      "  !!! the kernel driver pair changed during the step",
                      "  !!! round_a7m/q3_16_C_1: no readable versions.json",
                      "  !!! the DOOM 3 cells ran more than one DOOM3.exe",
                      "  !!! round_a6d/d3_d0_1/d3_d0_1/doom3-retrogl_640x480_32_cfg5.log: a DOOM 3 'guid set to' line",
                      "  !!! DOOM 3's CD key: a6d/d3_d940_1",
                      "  !!! round_a4/q3_16_d0_2 (d0, C): glide3x_md5 07c96fd9, not the box's d2c099dc",
                      "  !!! round_a8/rt16_W_2 (W, C): the row's environment has RETROGL_TEST_WDEPTH='0', the plan's",
                      "  !!! a0/q3_16_c0_1: no B0 line", "  !!! shot a2_rt16_d0r: missing",
                      "  !!! icdlog_a7t_tse_C_1.log is missing",
                      "  >>> RtCW 1024x768x16: a frame is missing - no frame verdict"],
    ("A", "answers"): ["RESULT: VALID", "  >>> D does NOT pass RtCW's rule: +0.59 %",
                       "  >>> D gains +0.59 % in RtCW, under about +1 %",
                       "  >>> Quake III x32 (A = d0, B = d940): speed q3_32: B SLOWER",
                       "  >>> D COSTS Quake III x32", "  >>> A0 stop rule met: eligible draws carry 0.400",
                       "  >>> Quake III 1024x768x32: d940 DIFFERS from both d0 shots in ",
                       "  >>> D did not engage in q3_16", "  >>> layout (A7) RtCW x16: the candidate C is SLOWER",
                       "  DECISION D: does NOT pass", "  DECISION B: do not build B on this stall model",
                       "  DECISION W: drop W without asking you (RtCW +1.56 %",
                       "  DECISION C36: not shown (white RtCW +0.94 %"],
    ("B", "good"): ["RESULT: VALID", "  DECISION cap 0 UNDER +0.376 ms: c_u under 377 cycles",
                    "  DECISION cap 0 UNDER +0.702 ms: c_u under 835 cycles",
                    "  DECISION cap 0 UNDER +0.515 ms: not that row",
                    "  DECISION mode-2 physics: caps 4096 and 1024 within a prediction column",
                    "  DECISION every B1 outcome: refit m, c_u and the extra cost", "frames: 1260 in all 21 row(s)",
                    "(P1's gate: 6.475 ms)", "glidelog: 21 cell verdict(s) read"],
    ("B", "faults"): ["RESULT: INVALID", "  !!! round_b1/q3_16_m0_2 (m0): an OFF cell left a shadow log",
                      "  !!! round_b1/q3_16_k4096_m2_2 (k4096): cap=16384",
                      "  !!! glidelog/q3_16_k1024_m2_3.verdict: glidelog q3_16_k1024_m2_3: 1 Glide error line(s)",
                      "  !!! the B1 rows do not all draw the same frames (one demo): q3_16_k0_m2_1=1259",
                      "  !!! unstage_after.txt: not clean", "  !!! round_b1/q3_16_k16384_m2_4 (k16384): its shadow log was never fetched",
                      "  !!! round_b1/q3_16_m0_3 (m0, P): an m0 cell with FX_GLIDE_SHADOWFIFO_CAP",
                      "  !!! round_b1/q3_16_k4096_m2_1 (k4096, P): icd_md5 171734cf, not P's aa5b20e2",
                      "  !!! regcheck.txt: not clean", "  !!! round_b1/q3_16_k1024_m2_1 (k1024): log: ",
                      "  !!! the kernel driver pair changed during the step"],
    ("B", "answers"): ["RESULT: VALID", "  DECISION cap 0 against +0.515 ms: NOT SEPARATED",
                       "  >>> B1 cap 0: delta +0.516", "  >>> B1 cap 4096: delta +0.448",
                       "  DECISION mode-2 physics: cap 4096 off both prediction columns",
                       "  DECISION cap 0 UNDER +0.702 ms: c_u under 835 cycles"],
}


# ---------------------------------------------------------------- helpers (mksyn_oos.py's, for this layout)
def read_csv(path):
    return list(csv.DictReader(path.open(newline="", encoding="utf-8", errors="replace")))


def write_row(path, row, **change):
    row = dict(row, **change)
    path.parent.mkdir(parents=True, exist_ok=True)
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=list(row.keys()), lineterminator="\n")
    w.writeheader()
    w.writerow(row)
    path.write_text(out.getvalue())


def set_row(path, **change):
    write_row(path, read_csv(path)[-1], **change)


def fps_fields(key, row, fps):
    """the fields that carry `fps` for this title (pgosum.run_fps reads them back)"""
    if key == "tse":
        notes = row.get("notes") or ""
        m = NOTE_FRAMES.search(notes)
        if not m:
            raise SystemExit("mksyn_def: the TSE template's note has no 'N frames in S s'")
        s = float(m.group(2))
        n = round(fps * s)
        return {"notes": notes[:m.start()] + f"{n} frames in {m.group(2)} s" + notes[m.end():], "avg_fps": f"{n / s:.1f}"}
    if key == "d3":
        frames = int(row["frames"])
        secs = f"{frames / fps:.1f}"
        return {"seconds": secs, "avg_fps": f"{frames / float(secs):.1f}"}
    return {"avg_fps": f"{fps:.1f}"}


def stamp(i):
    t0 = datetime.strptime(CLOCK, "%Y-%m-%dT%H:%M:%SZ")
    return (t0 + timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:%SZ")


def kmd_text(display_md5=None):
    lines = []
    for k in ("vcr_display", "vcr_miniport"):
        path, md5, size = KMD[k]
        lines.append(f"{path}: {display_md5 if k == 'vcr_display' and display_md5 else md5} {size} B")
    return "\n".join(lines + ["KMD STATE: read"]) + "\n"


def versions_json(path):
    d = json.loads(VERSIONS.read_text())
    files = d.setdefault("files", {})
    for k, (p, md5, size) in KMD.items():
        files[k] = {"path": p, "size": size, "md5": md5}
    path.write_text(json.dumps(d, indent=1) + "\n")


def d3_log(path, guid="<redacted>"):
    """a SYNTHETIC DOOM 3 game log (never a real one): the lines the step's checks read"""
    path.write_text("--------- Initializing File System ----------\nCurrent search path:\n  C:/Games/Doom3/base\n"
                    f"guid set to {guid}\n--------- Game Map Shutdown ----------\nshutdown terminal support\n")


def cell_env(rnd, name, step="A"):
    for r, cells in mk.ROUNDS[step]:
        if r == rnd:
            for c in cells:
                if c[0] == name:
                    extra = mk.cell_json(*c)[4]
                    env = {}
                    for i, x in enumerate(extra):
                        if x == "--env":
                            k, _, v = extra[i + 1].partition("=")
                            env[k] = v
                    return env, c
    raise KeyError(f"{rnd}/{name}")


def switch_line(env):
    b, w, c = (int(env.get(k) or 0) for k in ("RETROGL_DEFER", "RETROGL_TEST_WDEPTH", "RETROGL_TEST_WHITE"))
    if b > 0 or w or c:
        return f"RETROGL_DEFER={b} RETROGL_TEST_WDEPTH={w} RETROGL_TEST_WHITE={c}" + (KNOB_SUFFIX if w or c else "")
    return None


def totals_line(budget, deferrals):
    return (f"RETROGL_DEFER={budget} totals: deferrals {deferrals} ({deferrals * 7 // 10} KB held), holds"
            f" {deferrals * 11}, drained {deferrals * 8}, splits {deferrals}, eligible runs {deferrals}, copied vertices"
            f" {deferrals * 14}; flushes by site: pipe {deferrals} state 0 draw 0 clear 0 swap 0 lfb 0 texdl 0 flush 0"
            " ctx 0 query 0 full 0")


def b0_lines(b0, frames, defer=None, budget=940):
    out = []
    for f in range(100, frames + 1, 100):
        if defer is not None:
            out.append(f"DEFER f={f} budget={budget} defer/f={defer} heldB/f={defer * 790} holds/f={defer * 11}"
                       f" drained/f={defer * 8} splits/f={defer} elig/f={defer} copies/f={defer * 14} flush/f:"
                       f" pipe={defer} state=0 draw=0 clear=0 swap=0 lfb=0 texdl=0 flush=0 ctx=0 query=0 full=0")
        out.append(f"B0 f={f} runs/f={b0['runs']} elig/f={b0['elig']} eligKB/f={b0['eligKB']} allKB/f={b0['allKB']}"
                   f" tris/elig={b0['tris']} clipdraws/f={b0['clipdraws']} clipped/f={b0['clipped']}"
                   f" rejected/f={b0['rejected']} kcyc_vtx/f={b0['kcyc_vtx']} kcyc_emit/f={b0['kcyc_emit']}"
                   f" verts/f={b0['verts']} VSZ=28")
    return out


def icd_log(src, dst, env, frames, key, defer=None, b0=None):
    """a real process block of the title with this build's lines for the arm planted where the fork prints them"""
    sw = switch_line(env)
    budget = int(env.get("RETROGL_DEFER") or 0)
    lines = src.read_text(encoding="latin-1").splitlines()
    last_del = max((i for i, l in enumerate(lines) if l.startswith("wglDeleteContext: enter")), default=None)
    out = []
    for i, l in enumerate(lines):
        if b0 is not None and i == last_del:
            out += b0_lines(b0, frames, DEFER_PER_FRAME[key] if budget > 0 else None, budget)
        out.append(l)
        if sw and l.startswith("color16:"):
            out.append(sw)
        if budget > 0 and l.startswith("wglDeleteContext: enter"):
            out.append(totals_line(budget, (frames * DEFER_PER_FRAME[key]) if defer is None else defer))
    dst.write_text("\n".join(out) + "\n", encoding="latin-1")


def plant_line(path, line, times=1, after="host process"):
    lines = path.read_text(encoding="latin-1").splitlines()
    i = next(n for n, l in enumerate(lines) if after in l) + 1
    path.write_text("\n".join(lines[:i] + [line] * times + lines[i:]) + "\n", encoding="latin-1")


def stable_rows(d):
    from PIL import Image
    a = Image.open(d / "fb1.png").convert("RGB")
    b = Image.open(d / "fb2.png").convert("RGB")
    w, h = a.size
    pa, pb, s = a.tobytes(), b.tobytes(), w * 3
    return {y for y in range(h) if pa[y * s:(y + 1) * s] == pb[y * s:(y + 1) * s]}


def block_rows(srcs, n):
    """the first n consecutive rows stable in every source frame"""
    rows = set.intersection(*(stable_rows(G6 / "shots" / s) for s in srcs))
    for y0 in sorted(rows):
        if all(y in rows for y in range(y0, y0 + n)):
            return y0
    raise SystemExit(f"mksyn_def: no {n} rows stable in all of {srcs}")


def raise_block(d, x0, y0, n):
    """a block raised 40 levels in BOTH captures (their rows stay stable)"""
    from PIL import Image
    for name in ("fb1.png", "fb2.png"):
        im = Image.open(d / name).convert("RGB")
        px = im.load()
        for y in range(y0, y0 + n):
            for x in range(x0, x0 + n):
                px[x, y] = tuple(min(255, c + 40) if c < 200 else c - 40 for c in px[x, y])
        im.save(d / name)


def shot_tag_log(d, tag):
    (d / "game.log").write_text("------- console log -------\nGL_VENDOR: Brian Paul\nGL_VERSION: 1.2 Mesa 6.2.2"
                                f" [voodoo-cleanroom {tag}]\n")


# ---------------------------------------------------------------- step A
def a_cell_dir(out, rnd, name):
    return out / f"round_{rnd}" / name


def good_a(out, table=None, answers=False):
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for f, text in mk.files("A").items():
        (out / f).write_text(text)
    fps_t = {**GOOD_A, **(table or {})}
    tmpl = {k: read_csv(d / "results.csv")[-1] for k, d in TEMPLATES_A.items()}
    i = 0
    for rnd, cells in mk.ROUNDS["A"]:
        for name, key, arm, dll in cells:
            env, _c = cell_env(rnd, name)
            m = mk.NAME.match(name)
            n = int(m.group("n")) if m.group("n") else 1
            fps = fps_t[(rnd, key, arm)][n - 1]
            row = dict(tmpl[key])
            if key == "d3":
                row["notes"] = ""
                row["game_md5"], row["game_size"] = D3_13, "5832704"
            tag = mk.DLL[dll][2]
            engine = row["engine"].replace("voodoo-cleanroom 0.1.105", f"voodoo-cleanroom {tag}")
            engine = engine.replace("[env FX_GLIDE_SWAPINTERVAL=0]", "[env FX_GLIDE_SWAPINTERVAL=0 "
                                    + " ".join(f"{k}={v}" for k, v in env.items()) + "]")
            d = a_cell_dir(out, rnd, name)
            write_row(d / name / "results.csv", row, icd_md5=mk.DLL[dll][1], glide3x_md5=GLIDE_A, status="ok",
                      stamp=stamp(i), engine=engine, **fps_fields(key, row, fps))
            versions_json(d / name / "versions.json")
            (d / f"{name}.log").write_text(f"[synthetic bench log] {name}: {key} {arm} done\n")
            if key == "d3":
                d3_log(d / name / D3LOG)
            frames = int(row.get("frames") or 0) or 1000
            b0 = None
            if rnd == "a0":
                b0 = B0_ANSWER_RT if (answers and key == "rt16" and arm == "c0") else B0_GOOD[key]
            defer = 0 if (answers and key == "q3_16" and arm == "d940" and rnd == "a4") else None
            icd_log(LOGS_A[key], out / f"icdlog_{rnd}_{name}.log", env, frames, key, defer=defer, b0=b0)
            i += 1
    y16 = block_rows(["q3a16", "q3a16r"], 64)
    for label, title, depth, arm in mk.SHOTS["A"]:
        src = G6 / "shots" / SHOT_SRC[label]
        d = out / "shots" / label
        d.mkdir(parents=True)
        for f in ("fb1.png", "fb2.png"):
            shutil.copy(src / f, d / f)
        (d / "run.json").write_text(json.dumps({"label": label, "still_rows": True, "synthetic": "mksyn_def.py"}) + "\n")
        shot_tag_log(d, mk.DLL["C"][2])
        env = mk.shot_env(label, arm)
        icd_log(G6 / f"icdlog_shot_{SHOT_SRC[label]}.log", out / f"icdlog_shot_{label}.log", env, 300,
                "rt16" if title == "rtcw" else "q3_16")
        i += 1
    raise_block(out / "shots" / "a2_q3_16_d0L", 480, y16, 64)
    (out / "kmd_before.txt").write_text(kmd_text())
    (out / "kmd_after.txt").write_text(kmd_text())
    print(f"mksyn_def: step A good set in {out}")


def faults_a(out):
    good_a(out)
    rc = lambda rnd, name: a_cell_dir(out, rnd, name) / name / "results.csv"
    set_row(rc("a3", "rt16_d940_2"), icd_md5=mk.DLL["L"][1])                                           # 1
    rc("a4", "q3_32_d940_3").unlink()                                                                   # 2
    plant_line(out / "icdlog_a5_tse_d0_2.log", "RETROGL_DEFER=940 RETROGL_TEST_WDEPTH=0 RETROGL_TEST_WHITE=0",
               after="color16:")                                                                       # 3
    p = out / "icdlog_a6q_q2_32_d940_1.log"                                                             # 4
    p.write_text("".join(l + "\n" for l in p.read_text(encoding="latin-1").splitlines()
                         if not l.startswith("RETROGL_DEFER=940 RETROGL_TEST")), encoding="latin-1")
    plant_line(out / "icdlog_a3_rt16_d0_3.log", "fxSomething: frame 1 drew 2412 triangles", 150)        # 5
    shot_tag_log(out / "shots" / "a2_q3_16_d940", mk.DLL["L"][2])                                       # 6
    (out / "kmd_after.txt").write_text(kmd_text(display_md5="f8364ee63bf1341166534e4190058760"))        # 7
    (a_cell_dir(out, "a7m", "q3_16_C_1") / "q3_16_C_1" / "versions.json").unlink()                      # 8
    set_row(rc("a6d", "d3_warm"), game_md5=D3_131, game_size="5836800")                                 # 9
    d3_log(a_cell_dir(out, "a6d", "d3_d0_1") / "d3_d0_1" / D3LOG, guid="SYNTHETIC0GUID")               # 10
    set_row(rc("a6d", "d3_d940_1"), notes="base\\doomkey could NOT be put back from the library")       # 11
    set_row(rc("a4", "q3_16_d0_2"), glide3x_md5="07c96fd9035cbe325a7b4d188b23ff37")                     # 12
    p = rc("a8", "rt16_W_2")                                                                            # 13
    set_row(p, engine=read_csv(p)[-1]["engine"].replace("RETROGL_TEST_WDEPTH=1", "RETROGL_TEST_WDEPTH=0"))
    p = out / "icdlog_a0_q3_16_c0_1.log"                                                                # 14
    p.write_text("".join(l + "\n" for l in p.read_text(encoding="latin-1").splitlines()
                         if not l.startswith("B0 f=")), encoding="latin-1")
    shutil.rmtree(out / "shots" / "a2_rt16_d0r")                                                        # 15
    (out / "icdlog_a7t_tse_C_1.log").unlink()                                                           # 16
    print(f"mksyn_def: step A, 16 faults planted ({EXPECTED_FAULT_LINES_A} problem lines and"
          f" {EXPECTED_FAULT_NOTES_A} answer note expected)")


def answers_a(out):
    good_a(out, ANSWERS_A, answers=True)
    y32 = block_rows(["q3a32", "q3b32", "q3a32r"], 16)
    raise_block(out / "shots" / "a2_q3_32_d940", 200, y32, 16)
    print(f"mksyn_def: step A answers set ({EXPECTED_ANSWER_NOTES_A} answer notes and no problem expected)")


# ---------------------------------------------------------------- step B
def b_fps(arm, n, table):
    ms = 1000.0 / M0_FPS + table[arm]
    return round(1000.0 / ms, 1) + JITTER[(n - 1) % len(JITTER)]


def good_b(out, table=None):
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for f, text in mk.files("B").items():
        (out / f).write_text(text)
    ms_t = {**B_GOOD_MS, **(table or {})}
    tmpl = {k: read_csv(d / "results.csv")[-1] for k, d in TEMPLATES_B.items()}
    sflines = SFLOG_B.read_text().splitlines()
    (out / "sflogs").mkdir()
    (out / "glidelog").mkdir()
    absent = []
    for i, (name, key, arm, dll) in enumerate(mk.ROUNDS["B"][0][1]):
        env = mk.b_env(arm, name)
        m = mk.NAME.match(name)
        n = int(m.group("n")) if m.group("n") else 1
        row = dict(tmpl["m0" if arm == "m0" else "m2"])
        tagged = "[env FX_GLIDE_SWAPINTERVAL=0 " + " ".join(f"{k}={v}" for k, v in env.items()) + "]"
        engine = re.sub(r"\[env [^\]]*\]", lambda _m: tagged, row["engine"])
        d = out / "round_b1" / name
        write_row(d / name / "results.csv", row, icd_md5=P_MD5, status="ok", stamp=stamp(i), engine=engine,
                  avg_fps=f"{b_fps(arm, n, ms_t):.1f}", frames="1260", notes="")
        versions_json(d / name / "versions.json")
        (d / f"{name}.log").write_text(f"[synthetic bench log] {name}: quake3 {arm} done\n")
        if arm == "m0":
            absent.append(name)
        else:
            cap = env["FX_GLIDE_SHADOWFIFO_CAP"]
            (out / "sflogs" / f"sf_{name}.log").write_text(
                "".join(re.sub(r"\bcap=\d+", f"cap={cap}", l) + "\n" for l in sflines))
        (out / "glidelog" / f"{name}.verdict").write_text(f"glidelog {name}: 0 Glide error line(s)\n")
    (out / "sflogs" / "absent.txt").write_text("".join(f"{x}\n" for x in sorted(absent)))
    (out / "glidelog" / "before.verdict").write_text("glidelog before: 0 Glide error line(s)\n")
    (out / "regcheck.txt").write_text("regcheck: 7 key(s): 0 stored FX_GLIDE_SHADOWFIFO* value(s), 0 unreadable,"
                                      " 7 absent\n")
    (out / "sfclear.txt").write_text("clear: 21 name(s); 0 old copies found, 0 deleted and listed gone; none left\n")
    (out / "unstage_after.txt").write_text(
        "C:\\Games\\Quake3-TeamArena\\glide3x.dll: deleted, listed gone\nUNSTAGE: no game-local glide3x.dll in any of"
        " the 9 folders - every title is on system32's Glide\n")
    (out / "kmd_before.txt").write_text(kmd_text())
    (out / "kmd_after.txt").write_text(kmd_text())
    print(f"mksyn_def: step B good set in {out}")


def faults_b(out):
    good_b(out)
    rc = lambda name: out / "round_b1" / name / name / "results.csv"
    shutil.copy(out / "sflogs" / "sf_q3_16_k16384_m2_1.log", out / "sflogs" / "sf_q3_16_m0_2.log")          # 1
    p = out / "sflogs" / "sf_q3_16_k4096_m2_2.log"                                                          # 2
    p.write_text(p.read_text().replace("cap=4096", "cap=16384"))
    (out / "glidelog" / "q3_16_k1024_m2_3.verdict").write_text(                                             # 3
        "glidelog q3_16_k1024_m2_3: 1 Glide error line(s)\n")
    set_row(rc("q3_16_k0_m2_1"), frames="1259")                                                             # 4
    (out / "unstage_after.txt").write_text("C:\\Games\\Quake3-TeamArena\\glide3x.dll: STILL THERE\n")       # 5
    (out / "sflogs" / "sf_q3_16_k16384_m2_4.log").unlink()                                                  # 6
    p = rc("q3_16_m0_3")                                                                                    # 7
    set_row(p, engine=read_csv(p)[-1]["engine"].replace("FX_GLIDE_SHADOWFIFO=0 ",
                                                        "FX_GLIDE_SHADOWFIFO=0 FX_GLIDE_SHADOWFIFO_CAP=0 "))
    set_row(rc("q3_16_k4096_m2_1"), icd_md5=mk.DLL["C"][1])                                                 # 8
    (out / "regcheck.txt").write_text("regcheck: 7 key(s): 1 stored FX_GLIDE_SHADOWFIFO* value(s), 0 unreadable,"
                                      " 6 absent\n")                                                       # 9
    (out / "round_b1" / "q3_16_k1024_m2_1" / "q3_16_k1024_m2_1.log").write_text(                             # 10
        "quake3: no exit after WM_CLOSE - FORCE-killed\n")
    (out / "kmd_after.txt").write_text(kmd_text(display_md5="f8364ee63bf1341166534e4190058760"))            # 11
    print(f"mksyn_def: step B, 11 faults planted ({EXPECTED_FAULT_LINES_B} problem lines expected)")


def answers_b(out):
    good_b(out, B_ANSWER_MS)
    print(f"mksyn_def: step B answers set ({EXPECTED_ANSWER_NOTES_B} answer notes and no problem expected)")


# ---------------------------------------------------------------- --want
def want(step, which, path):
    text = Path(path).read_text(errors="replace")
    bad = 0
    for w in WANT[(step, which)]:
        if w in text:
            print(f"  ok {w}")
        else:
            print(f"  MISSING {w}")
            bad += 1
    print(f"want {step} {which}: {len(WANT[(step, which)]) - bad} of {len(WANT[(step, which)])} line(s) found")
    return 1 if bad else 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) < 3 or a[0] not in ("A", "B"):
        raise SystemExit(__doc__)
    if a[1] == "--want":
        if len(a) != 4 or a[2] not in ("good", "faults", "answers"):
            raise SystemExit(__doc__)
        return want(a[0], a[2], a[3])
    out, which = Path(a[1]), a[2]
    {("A", "good"): good_a, ("A", "faults"): faults_a, ("A", "answers"): answers_a,
     ("B", "good"): good_b, ("B", "faults"): faults_b, ("B", "answers"): answers_b}[(a[0], which)](out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
