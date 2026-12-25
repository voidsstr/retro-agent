#!/usr/bin/env python3
r"""mksyn_c36.py - synthetic step folders for c36sum.py's dry run and its tests (ICD 0.1.110-c36 on .124,
clean-room lane, 2026-12-25), built from REAL .124 data of earlier gates the way perf_1224/defer124's
checks/mksyn_def.py builds defsum.py's. It reads finished gates' folders (tracked files only) and writes only
under <out>. Nothing here talks to the box.

    python3 checks/mksyn_c36.py <out> good|faults|nogo|between      write a set
    python3 checks/mksyn_c36.py --want good|faults|nogo|between <c36sum output>
        exit 0 when c36sum.py's output holds every line the set was built to give (WANT), else 1

good: every round, cell and frame of checks/mkcells_c36.py's plan, laid out as run_step.sh writes them (one
v56k_aa_round invocation a cell: round_<round>/<cell>/<cell>/results.csv). Every row is a REAL .124 row of the
same title and mode from the 0.1.106 gate (../../perf_1223/icd0106: RtCW, Quake III x16 and x32, Quake II x32,
Serious Sam TSE) with: icd_md5 = the candidate's 94245806..., glide3x_md5 = the box's d2c099dc..., status ok, the
version in the engine text 0.1.110-c36, the engine's `[env ...]` the cell's switches after the bench's
FX_GLIDE_SWAPINTERVAL=0, the stamp a synthetic clock (a minute a cell in the plan's order) and the fps SET from
GOOD (synthetic numbers; TSE's through its note's "N frames in S s"). Beside each row a real versions.json
carrying today's kernel pair. Each cell's ICD log is a REAL 0.1.106-gate process block of its title (Quake II's
from ../../perf_1220/ubcolor/gate) with the lines this build writes for the cell's arm PLANTED in the fork's
formats (fxapi.c dd2420c): the c36 switch line after each context's "color16:" line, C36's totals at each
"wglDeleteContext: enter" when the arm has it on, and round p's PROF / STATETEX lines every 100 frames. The
frames: the 0.1.106 gate's real triples (rta16 / rtb16 / rta16r, q3a16 / q3b16 / q3a16r, q3a32 / q3b32 / q3a32r:
0 px B-specific there) under this step's labels, and the control's middle s_q3_16_c0L = q3a16 with a 64x64 block
raised 40 levels in both captures (a synthetic stand-in for FX_LOD_BIAS=1); each game.log a synthetic line naming
0.1.110-c36. kmd_before.txt and kmd_after.txt: kmd_state.py's lines for today's pair.
Expected: RESULT: VALID, no problem, no answer note, exit 0, and DECISION: PASS (RtCW c1 +2.08 %).

faults: good, then 13 planted faults, each one problem line (EXPECTED_FAULT_LINES); the missing frame also
leaves its triple with no verdict (1 answer note, EXPECTED_FAULT_NOTES); RESULT: INVALID, exit 1:
   1 r/rt16_c1_2 loaded the box's 0.1.100 (aa5b20e2)       8 q/q3_16_c1_1 has no versions.json
   2 q/q3_32_c1_3 has no row                               9 q/q3_16_c0_2 ran another Glide
   3 t/tse_c0_2's ICD log has a RETROGL_C36=1 line        10 r/rt16_c1_4's row ran RETROGL_C36=0
   4 q2/q2_32_c1_1's ICD log has no switch line           11 q/q3_16_c0_4's (C36 off) log has a totals line
   5 r/rt16_c0_3's ICD log: one line x150 (I7)           12 frame s_rt16_c0r was never taken
   6 frame s_q3_16_c1 names build 0.1.109-border          13 t/tse_c1_1's ICD log was never fetched
   7 the kernel pair after the step differs
nogo: good with RtCW c1 +0.59 % (the rule fails, and under +1 %: NO-GO), Quake III x32 c1 SLOWER (speed_verdict's
note and C36's cost), Quake III x32's c1 frame with a 16x16 block raised (DIFFERS), and 0 constant draws in every
Quake III x16 c1 cell (C36 did not engage). Exactly EXPECTED_NOGO_NOTES (5) answer notes, no problem, RESULT:
VALID, DECISION: NO-GO, exit 0.
between: good with RtCW c1 +1.28 %, every c1 run above c0's median: the rule fails, not a NO-GO. Exactly
EXPECTED_BETWEEN_NOTES (1) answer note, no problem, RESULT: VALID, DECISION: NOT-PASS, exit 0.
"""
import csv
import io
import json
import re
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent                   # c36/checks
EV = HERE.parents[2]                                      # .../evidence
sys.path.insert(0, str(HERE))
import mkcells_c36 as mk  # noqa: E402

EXPECTED_FAULT_LINES = 13
EXPECTED_FAULT_NOTES = 1
EXPECTED_NOGO_NOTES = 5
EXPECTED_BETWEEN_NOTES = 1
SETS = ("good", "faults", "nogo", "between")

G6 = EV / "perf_1223" / "icd0106"
VERSIONS = EV / "perf_1222" / "icd0106q" / "round_main_a1" / "q2_32_a1" / "versions.json"
TEMPLATES = {"rt16": G6 / "round_main_a1/q2rt/rt16_a1", "q3_16": G6 / "round_main_a1/q316/q3_16_a1",
             "q3_32": G6 / "round_main_a1/q3_32_a1/q3_32_a1", "q2_32": G6 / "round_main_a1/q2rt/q2_32_a1",
             "tse": G6 / "round_tse_a1/all/tse_a1"}
LOGS = {"rt16": G6 / "icdlog_shot_rta16.log", "q3_16": G6 / "icdlog_shot_q3a16.log",
        "q3_32": G6 / "icdlog_shot_q3a32.log", "q2_32": EV / "perf_1220/ubcolor/gate/icdlog_q2.log",
        "tse": G6 / "icdlog_tse_a1.log"}
SHOT_SRC = {"s_rt16_c0": "rta16", "s_rt16_c1": "rtb16", "s_rt16_c0r": "rta16r",
            "s_q3_16_c0": "q3a16", "s_q3_16_c1": "q3b16", "s_q3_16_c0L": "q3a16", "s_q3_16_c0r": "q3a16r",
            "s_q3_32_c0": "q3a32", "s_q3_32_c1": "q3b32", "s_q3_32_c0r": "q3a32r"}
GLIDE = "d2c099dcec69fad30b6aace6d3eecf5f"
KMD = {"vcr_display": ("C:\\WINDOWS\\system32\\vcrdd.dll", "52818d769bdde94bdadcb96c943771f8", "140670"),
       "vcr_miniport": ("C:\\WINDOWS\\system32\\drivers\\vcrmp.sys", "acded001a9557f87e8ff8891c2590913", "138035")}
NOTE_FRAMES = re.compile(r"(\d+) frames in ([\d.]+) s")
CLOCK = "2026-12-26T00:00:00Z"
SWITCH = {0: "c36: RETROGL_C36=0 (fxc36.h) - every draw reads the iterated colour (0.1.109-border)",
          1: "c36: RETROGL_C36=1 (fxc36.h) - a two-unit draw whose byte colours are all one value takes them from"
             " the constant register, chosen in a texture setup that is pending anyway"}
CDRAWS_PER_FRAME = {"rt16": 310, "q3_16": 420, "q3_32": 420, "q2_32": 180, "tse": 260}

# (round, title, arm) -> the arm's runs in order (a warm-up gets its arm's first run's number)
GOOD = {("p", "rt16", "p0"): [95.0], ("p", "rt16", "p1"): [96.5],
        ("p", "q3_16", "p0"): [150.0], ("p", "q3_16", "p1"): [150.5],
        ("p", "q3_32", "p0"): [118.0], ("p", "q3_32", "p1"): [118.4],
        ("r", "rt16", "c0"): [96.0, 96.2, 95.9, 96.1, 96.0, 96.1],
        ("r", "rt16", "c1"): [98.0, 98.1, 97.9, 98.2, 98.0, 98.1],               # +2.08 %: the rule holds
        ("q", "q3_16", "c0"): [157.1, 157.3, 157.2, 157.0], ("q", "q3_16", "c1"): [157.2, 157.1, 157.3, 157.2],
        ("q", "q3_32", "c0"): [122.1, 122.3, 122.2, 122.0], ("q", "q3_32", "c1"): [122.2, 122.1, 122.2, 122.3],
        ("t", "tse", "c0"): [49.40, 49.46, 49.42], ("t", "tse", "c1"): [49.43, 49.45, 49.44],
        ("q2", "q2_32", "c0"): [173.1, 173.3, 173.2], ("q2", "q2_32", "c1"): [173.2, 173.1, 173.3]}
NOGO = {("r", "rt16", "c1"): [96.6, 96.7, 96.5, 96.6, 96.7, 96.6],              # +0.59 %: NO-GO
        ("q", "q3_32", "c1"): [121.6, 121.5, 121.7, 121.6]}                     # beyond c0's spread, below
BETWEEN = {("r", "rt16", "c1"): [97.3, 97.2, 97.4, 97.3, 97.2, 97.3]}           # +1.28 %, all above the median

WANT = {
    "good": ["RESULT: VALID", "DECISION: PASS", "  DECISION C36: PASSES", "PROBLEMS: none", "ANSWER NOTES: none",
             "RtCW x16 - THE C36 RULE", "+2.08 %, 6 of 6 c1 runs above c0's median -> HOLDS",
             "RtCW 1024x768x16: s_rt16_c0/s_rt16_c1/s_rt16_c0r", "-> SAME FRAME",
             "the comparison sees a LOD-bias change", "round p (FX_PROFILE=1, untimed)",
             "rt16 p1: 4 PROF line(s), 4 STATETEX line(s)"],
    "faults": ["RESULT: INVALID", "DECISION: NOT-PASS",
               "  !!! round_r/rt16_c1_2 (c1, C): icd_md5 aa5b20e2, not C's 94245806",
               "  !!! round_q/q3_32_c1_3 (c1, C): no results.csv row",
               "  !!! t/tse_c0_2: a switch line 'c36: RETROGL_C36=1", "  !!! q2/q2_32_c1_1: no c36 switch line",
               "  !!! I7: r/rt16_c0_3 process #1", "  !!! shot s_q3_16_c1: its game log names build 0.1.109-border",
               "  !!! the kernel driver pair changed during the step",
               "  !!! round_q/q3_16_c1_1: no readable versions.json",
               "  !!! round_q/q3_16_c0_2 (c0, C): glide3x_md5 07c96fd9, not the box's d2c099dc",
               "  !!! round_r/rt16_c1_4 (c1, C): the row's environment has RETROGL_C36='0', the plan's",
               "  !!! q/q3_16_c0_4: 1 c36 totals line(s) in a C36-off log",
               "  !!! shot s_rt16_c0r: missing", "  !!! icdlog_t_tse_c1_1.log is missing",
               "  >>> RtCW 1024x768x16: a frame is missing - no frame verdict"],
    "nogo": ["RESULT: VALID", "DECISION: NO-GO", "  DECISION C36: NO-GO - RtCW c1 +0.59 %",
             "  >>> C36 does NOT pass RtCW's rule: +0.59 %",
             "  >>> Quake III x32 (A = c0, B = c1): speed q3_32: B SLOWER", "  >>> C36 COSTS Quake III x32",
             "  >>> Quake III 1024x768x32: c1 DIFFERS from both c0 shots in ", "  >>> C36 did not engage in q3_16",
             "PROBLEMS: none"],
    "between": ["RESULT: VALID", "DECISION: NOT-PASS", "  >>> C36 does NOT pass RtCW's rule: +1.28 %",
                "(not a NO-GO: RtCW's gain is +1 % or more)", "PROBLEMS: none"],
}
EXPECTED_NOTES = {"good": 0, "faults": EXPECTED_FAULT_NOTES, "nogo": EXPECTED_NOGO_NOTES,
                  "between": EXPECTED_BETWEEN_NOTES}
EXPECTED_PROBLEMS = {"good": 0, "faults": EXPECTED_FAULT_LINES, "nogo": 0, "between": 0}
EXPECTED_RC = {"good": 0, "faults": 1, "nogo": 0, "between": 0}


# ---------------------------------------------------------------- helpers (mksyn_def.py's)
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
            raise SystemExit("mksyn_c36: the TSE template's note has no 'N frames in S s'")
        s = float(m.group(2))
        n = round(fps * s)
        return {"notes": notes[:m.start()] + f"{n} frames in {m.group(2)} s" + notes[m.end():], "avg_fps": f"{n / s:.1f}"}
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


def totals_line(frames, key, cdraws=None):
    n = frames * CDRAWS_PER_FRAME[key] if cdraws is None else cdraws
    runs = frames * 900
    return (f"c36 totals: {runs} pipeline run(s), {runs // 2} eligible, {max(n, 1) * 2} of them one colour; {frames * 3}"
            f" setup(s) asked for the constant, {frames * 2} put it in force; {frames} setup(s) redone for a draw that"
            f" was not one colour (the validations C36 adds), {frames * 2} constant rewrite(s); {n} draw(s) with the"
            " constant in force")


def prof_lines(frames):
    out = []
    for f in range(100, frames + 1, 100):
        out.append(f"PROF f={f} tri/f=2412 setup/f=640 ms/f=10.2")
        out.append(f"STATETEX f={f} cc 3/720 ac 3/720 tpair 246/518 ccv 0/0 hint 84/415")
    return out


def icd_log(src, dst, env, frames, key, cdraws=None):
    """a real process block of the title with this build's lines for the arm planted where the fork prints them"""
    on = env.get("RETROGL_C36") == "1"
    prof = env.get("FX_PROFILE") == "1"
    lines = src.read_text(encoding="latin-1").splitlines()
    last_del = max((i for i, l in enumerate(lines) if l.startswith("wglDeleteContext: enter")), default=None)
    out = []
    for i, l in enumerate(lines):
        if prof and i == last_del:
            out += prof_lines(frames)
        out.append(l)
        if l.startswith("color16:"):
            out.append(SWITCH[1 if on else 0])
        if on and l.startswith("wglDeleteContext: enter"):
            out.append(totals_line(frames, key, cdraws))
    dst.write_text("\n".join(out) + "\n", encoding="latin-1")


def plant_line(path, line, times=1, after="host process"):
    lines = path.read_text(encoding="latin-1").splitlines()
    i = next(n for n, l in enumerate(lines) if after in l) + 1
    path.write_text("\n".join(lines[:i] + [line] * times + lines[i:]) + "\n", encoding="latin-1")


def drop_lines(path, prefix):
    path.write_text("".join(l + "\n" for l in path.read_text(encoding="latin-1").splitlines()
                            if not l.startswith(prefix)), encoding="latin-1")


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
    raise SystemExit(f"mksyn_c36: no {n} rows stable in all of {srcs}")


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


def cell_env(rnd, name):
    for r, cells in mk.ROUNDS:
        if r == rnd:
            for c in cells:
                if c[0] == name:
                    extra = mk.cell_json(*c)[4]
                    env = {}
                    for i, x in enumerate(extra):
                        if x == "--env":
                            k, _, v = extra[i + 1].partition("=")
                            env[k] = v
                    return env
    raise KeyError(f"{rnd}/{name}")


def cell_dir(out, rnd, name):
    return out / f"round_{rnd}" / name


# ---------------------------------------------------------------- the sets
def good(out, table=None, nodraw=()):
    """nodraw: titles whose timed c1 cells' totals say 0 constant draws"""
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for f, text in mk.files().items():
        (out / f).write_text(text)
    fps_t = {**GOOD, **(table or {})}
    tmpl = {k: read_csv(d / "results.csv")[-1] for k, d in TEMPLATES.items()}
    i = 0
    for rnd, cells in mk.ROUNDS:
        for name, key, arm, dll in cells:
            env = cell_env(rnd, name)
            m = mk.NAME.match(name)
            n = int(m.group("n")) if m.group("n") else 1
            fps = fps_t[(rnd, key, arm)][n - 1]
            row = dict(tmpl[key])
            engine = re.sub(r"voodoo-cleanroom 0\.1\.\d+[A-Za-z0-9.-]*", f"voodoo-cleanroom {mk.DLL[dll][2]}", row["engine"])
            engine = engine.replace("[env FX_GLIDE_SWAPINTERVAL=0]", "[env FX_GLIDE_SWAPINTERVAL=0 "
                                    + " ".join(f"{k}={v}" for k, v in env.items()) + "]")
            if "[env " not in engine:
                raise SystemExit(f"mksyn_c36: the {key} template's engine has no [env ...]")
            d = cell_dir(out, rnd, name)
            write_row(d / name / "results.csv", row, icd_md5=mk.DLL[dll][1], glide3x_md5=GLIDE, status="ok",
                      stamp=stamp(i), engine=engine, **fps_fields(key, row, fps))
            versions_json(d / name / "versions.json")
            (d / f"{name}.log").write_text(f"[synthetic bench log] {name}: {key} {arm} done\n")
            frames = int(row.get("frames") or 0) or 1000
            cd = 0 if (key in nodraw and not name.endswith("_warm") and rnd not in mk.COUNTERS) else None
            icd_log(LOGS[key], out / f"icdlog_{rnd}_{name}.log", env, frames, key, cdraws=cd)
            i += 1
    y16 = block_rows(["q3a16", "q3a16r"], 64)
    for label, title, depth, arm in mk.SHOTS:
        src = G6 / "shots" / SHOT_SRC[label]
        d = out / "shots" / label
        d.mkdir(parents=True)
        for f in ("fb1.png", "fb2.png"):
            shutil.copy(src / f, d / f)
        (d / "run.json").write_text(json.dumps({"label": label, "still_rows": True, "synthetic": "mksyn_c36.py"}) + "\n")
        shot_tag_log(d, mk.DLL["C"][2])
        env = mk.shot_env(label, arm)
        icd_log(G6 / f"icdlog_shot_{SHOT_SRC[label]}.log", out / f"icdlog_shot_{label}.log", env, 300,
                "rt16" if title == "rtcw" else "q3_16")
        i += 1
    raise_block(out / "shots" / "s_q3_16_c0L", 480, y16, 64)
    (out / "kmd_before.txt").write_text(kmd_text())
    (out / "kmd_after.txt").write_text(kmd_text())
    print(f"mksyn_c36: good set in {out}")


def faults(out):
    good(out)
    rc = lambda rnd, name: cell_dir(out, rnd, name) / name / "results.csv"
    set_row(rc("r", "rt16_c1_2"), icd_md5=mk.DLL["P"][1] + "0f4d8e4e973c2073b158aa31")                  # 1
    rc("q", "q3_32_c1_3").unlink()                                                                       # 2
    plant_line(out / "icdlog_t_tse_c0_2.log", SWITCH[1], after="color16:")                               # 3
    drop_lines(out / "icdlog_q2_q2_32_c1_1.log", "c36: RETROGL_C36=")                                    # 4
    plant_line(out / "icdlog_r_rt16_c0_3.log", "fxSomething: frame 1 drew 2412 triangles", 150)          # 5
    shot_tag_log(out / "shots" / "s_q3_16_c1", "0.1.109-border")                                         # 6
    (out / "kmd_after.txt").write_text(kmd_text(display_md5="f8364ee63bf1341166534e4190058760"))         # 7
    (cell_dir(out, "q", "q3_16_c1_1") / "q3_16_c1_1" / "versions.json").unlink()                         # 8
    set_row(rc("q", "q3_16_c0_2"), glide3x_md5="07c96fd9035cbe325a7b4d188b23ff37")                       # 9
    p = rc("r", "rt16_c1_4")                                                                             # 10
    set_row(p, engine=read_csv(p)[-1]["engine"].replace("RETROGL_C36=1", "RETROGL_C36=0"))
    plant_line(out / "icdlog_q_q3_16_c0_4.log", totals_line(1260, "q3_16"), after="wglDeleteContext: enter")  # 11
    shutil.rmtree(out / "shots" / "s_rt16_c0r")                                                          # 12
    (out / "icdlog_t_tse_c1_1.log").unlink()                                                             # 13
    print(f"mksyn_c36: 13 faults planted ({EXPECTED_FAULT_LINES} problem lines and {EXPECTED_FAULT_NOTES} answer"
          " note expected)")


def nogo(out):
    good(out, NOGO, nodraw=("q3_16",))
    y32 = block_rows(["q3a32", "q3b32", "q3a32r"], 16)
    raise_block(out / "shots" / "s_q3_32_c1", 200, y32, 16)
    print(f"mksyn_c36: nogo set ({EXPECTED_NOGO_NOTES} answer notes and no problem expected)")


def between(out):
    good(out, BETWEEN)
    print(f"mksyn_c36: between set ({EXPECTED_BETWEEN_NOTES} answer note and no problem expected)")


# ---------------------------------------------------------------- --want
def want(which, path):
    text = Path(path).read_text(errors="replace")
    bad = 0
    for w in WANT[which]:
        if w in text:
            print(f"  ok {w}")
        else:
            print(f"  MISSING {w}")
            bad += 1
    probs = sum(1 for l in text.splitlines() if l.startswith("  !!! "))
    notes = sum(1 for l in text.splitlines() if l.startswith("  >>> "))
    for what, got, exp in (("problem line(s)", probs, EXPECTED_PROBLEMS[which]),
                           ("answer note(s)", notes, EXPECTED_NOTES[which])):
        if got != exp:
            print(f"  MISSING exactly {exp} {what}: {got}")
            bad += 1
    print(f"want {which}: {len(WANT[which]) + 2 - bad} of {len(WANT[which]) + 2} check(s) hold")
    return 1 if bad else 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) == 3 and a[0] == "--want" and a[1] in SETS:
        return want(a[1], a[2])
    if len(a) != 2 or a[1] not in SETS:
        raise SystemExit(__doc__)
    {"good": good, "faults": faults, "nogo": nogo, "between": between}[a[1]](Path(a[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
