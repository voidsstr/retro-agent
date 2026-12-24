#!/usr/bin/env python3
r"""mkcells_def.py - the plan of lever D's two .124 steps (clean-room lane, 2026-12-24). It writes each step's
cells and pieces files and checks them. Nothing here talks to the box.

    python3 checks/mkcells_def.py            write a/ and b/: cells_<round>.json, pieces_<round>.txt, shots.txt
    python3 checks/mkcells_def.py --check    exit 1 when a file differs from the plan or the plan breaks a rule
    python3 checks/mkcells_def.py --list A   the step in run order, one line a step (run_step.sh reads it):
                                             piece <round> <cell> <dll C|L|P> <game image> <sysicd 0|1>
                                             shot <label> <dll> <rtcw|quake3> <depth> <trishot args...>

The contract is perf_1223/rtlevers/README.md section 3.3. Step A is the ICD candidate 0.1.108-defer; step B is
the Glide side (no new build). Each runs in its own clean cfg 5 boot through v56k_aa_round.py.

AN ARM IS A CELL'S OWN ENVIRONMENT (v56k_bench --env: the game's launch batch only), so both arms run in one
round, interleaved cell by cell, on ONE DLL. Every cell states every switch, so a value stored where the agent's
environment would hand it to a game cannot arm a cell the plan did not arm:
    d0     RETROGL_DEFER=0   RETROGL_TEST_WDEPTH=0 RETROGL_TEST_WHITE=0 FX_PROFILE= (unset)
    d940   RETROGL_DEFER=940 (the rest as d0)
    c0     d0 with FX_PROFILE=1 (A0: the B0 counters)      c940  d940 with FX_PROFILE=1 (A0: D's counters)
    C, L   A7's layout arms, both d0: C = the candidate, L = 0.1.105, the last ICD a gate measured whole
    off, W, white, both   A8: RETROGL_TEST_WDEPTH and RETROGL_TEST_WHITE 0/1, at RETROGL_DEFER=0
    m0     B1: FX_GLIDE_SHADOWFIFO=0              k<cap>  B1: FX_GLIDE_SHADOWFIFO=2 FX_GLIDE_SHADOWFIFO_CAP=<cap>
           and every B1 cell FX_GLIDE_SHADOWFIFO_LOG=C:\RETRO_AGENT\cr\sf_<cell>.log (094m writes it when armed)
A warm-up runs the arm of the cell after it, and is never counted.

ONE PIECE = ONE CELL = one v56k_aa_round invocation (pieces_<round>.txt: "<piece> <dll> <cell>"), so one
boxbusy.py look comes before every cell and each piece starts one game image. <dll> is the ICD the piece's bench
stages: C (0.1.108-defer 171734cf), L (0.1.105 a73eb2b5) or P (0.1.100 aa5b20e2, the box's own: step B).
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent          # defer124/
STEPS = {"A": HERE / "a", "B": HERE / "b"}

DLL = {"C": ("opengl32_retail_v0.1.108-defer_171734cf.dll", "171734cf0ecc54e0d6f1af1066cc3512", "0.1.108-defer"),
       "L": ("opengl32_retail_v0.1.105_a73eb2b5.dll", "a73eb2b53d134e16d83e492016f6dbf2", "0.1.105"),
       "P": ("opengl32_retail_v0.1.100.dll", "aa5b20e2", "0.1.100")}          # tracked: perf_1219/icd0100
GLIDE_B = ("glide3x_h5_094m_shadow_c_f202aa9a.dll", "f202aa9ae2aad657577af63222a3388e")

# the cells' titles, as the 0.1.106 gate (perf_1223/icd0106) and the shadow gate (glide094m_shadow) ran them
RT_CVARS = ["--cvar", "r_textureMode=GL_LINEAR_MIPMAP_NEAREST", "--cvar", "r_ext_compressed_textures=1",
            "--cvar", "nextdemo=quit"]
TITLE = {"rt16": ("rtcw:retrogl", "1024x768", 16, RT_CVARS),
         "q3_16": ("quake3:retrogl", "1024x768", 16, ["--cvar", "r_ext_compressed_textures=0"]),
         "q3_32": ("quake3:retrogl", "1024x768", 32, ["--cvar", "r_ext_compressed_textures=0"]),
         "tse": ("serioussam2:opengl-speed", "1024x768", 32, []),
         "q2_32": ("quake2:retrogl", "1024x768", 32, []),
         "d3": ("doom3:retrogl", "640x480", 32, ["--max-run", "1800", "--cvar", "image_useNormalCompression=1"]),
         "bq3_16": ("quake3:allours", "1024x768", 16, ["--cvar", "r_ext_compressed_textures=0"])}
IMAGE = {"rt16": "wolfmp.exe", "q3_16": "quake3.exe", "q3_32": "quake3.exe", "tse": "serioussam.exe",
         "q2_32": "quake2.exe", "d3": "doom3.exe", "bq3_16": "quake3.exe"}
SYSTEM_ICD = {"rtcw", "doom3"}        # these titles' bench stages the ICD as the SYSTEM ICD (read back)
NO_ICD = {"serioussam2"}              # this one stages none: run_step.sh installs the piece's DLL first

OFF = {"RETROGL_DEFER": "0", "RETROGL_TEST_WDEPTH": "0", "RETROGL_TEST_WHITE": "0", "FX_PROFILE": ""}
ENV = {"d0": dict(OFF), "d940": {**OFF, "RETROGL_DEFER": "940"},
       "c0": {**OFF, "FX_PROFILE": "1"}, "c940": {**OFF, "RETROGL_DEFER": "940", "FX_PROFILE": "1"},
       "C": dict(OFF), "L": dict(OFF),
       "off": dict(OFF), "W": {**OFF, "RETROGL_TEST_WDEPTH": "1"}, "white": {**OFF, "RETROGL_TEST_WHITE": "1"},
       "both": {**OFF, "RETROGL_TEST_WDEPTH": "1", "RETROGL_TEST_WHITE": "1"}}
CAPS = (16384, 4096, 1024, 0)
SF = "C:\\RETRO_AGENT\\cr"


def b_env(arm, name):
    if arm == "m0":
        e = {"FX_GLIDE_SHADOWFIFO": "0"}
    else:
        e = {"FX_GLIDE_SHADOWFIFO": "2", "FX_GLIDE_SHADOWFIFO_CAP": arm[1:]}
    e["FX_GLIDE_SHADOWFIFO_LOG"] = f"{SF}\\sf_{name}.log"
    return e


def abba(a, b, n):
    """n runs of each arm, interleaved a b b a | a b b a ...: a drift linear in time cancels in every four"""
    seq, blk = [], [a, b, b, a]
    while len(seq) < 2 * n:
        seq += blk
    return seq[:2 * n]


def rotate(arms, n):
    """n runs of each arm: the arms in order, then reversed, then in order ..."""
    seq = []
    for i in range(n):
        seq += list(arms) if i % 2 == 0 else list(reversed(arms))
    return seq


def series(key, arms, dll="C"):
    """[(name, key, arm, dll)]: a warm-up on the first arm, then the arms' runs numbered per arm"""
    out, n = [(f"{key}_warm", key, arms[0], dll if not isinstance(dll, dict) else dll[arms[0]])], {}
    for a in arms:
        n[a] = n.get(a, 0) + 1
        out.append((f"{key}_{a}_{n[a]}", key, a, dll if not isinstance(dll, dict) else dll[a]))
    return out


def b1_series():
    """B1: a warm-up, then the five arms in order, reversed, in order, reversed - every arm's mean position in
    time the same. Names q3_16_m0_<n> and q3_16_k<cap>_m2_<n>: sfstep.py's NAME reads arm m0 or m2 from them"""
    arms = ["m0"] + [f"k{c}" for c in CAPS]
    out, n = [("q3_16_warm", "bq3_16", "m0", "P")], {}
    for a in rotate(arms, 4):
        n[a] = n.get(a, 0) + 1
        out.append((f"q3_16_m0_{n[a]}" if a == "m0" else f"q3_16_{a}_m2_{n[a]}", "bq3_16", a, "P"))
    return out


LAYOUT = {"L": "L", "C": "C"}
ROUNDS = {
    "A": [("a0", series("rt16", ["c0", "c940"]) + series("q3_16", ["c0", "c940"])),
          ("a3", series("rt16", abba("d0", "d940", 6))),
          ("a4", series("q3_16", abba("d0", "d940", 4)) + series("q3_32", abba("d0", "d940", 4))),
          ("a8", series("rt16", rotate(["off", "W", "white", "both"], 3))
           + series("q3_16", rotate(["off", "W", "white", "both"], 3))),
          ("a7m", series("rt16", ["L", "L", "C", "C", "L", "L"], LAYOUT)
           + series("q3_16", ["L", "L", "C", "C", "L", "L"], LAYOUT)),
          ("a6q", series("q2_32", ["d0", "d940", "d940", "d0", "d940", "d0"])),   # 3 + 3: A first and last
          ("a5", series("tse", abba("d0", "d940", 2))),
          ("a7t", series("tse", ["L", "L", "C", "C", "L", "L"], LAYOUT)),
          ("a6d", series("d3", ["d0", "d940"]))],
    "B": [("b1", b1_series())],
}
# A2: frozen frames at demo frame 300 (trishot.py through xshot.py: two vcrctl fbshot --clut 3 s apart in each);
# label, trishot title, depth, arm. Each title is a TRIPLE d0 / d940 / d0r (pgosum.py's computation: d940's
# pixels that differ from BOTH d0 shots, less those the two d0 shots differ in - the 0.1.106 gates measured 0 to
# 111 px between two runs of one build at this frame, so a d0/d940 PAIR would read run-to-run noise as D's).
# q3_16_d0L is the control, d0 with FX_LOD_BIAS=1 as the triple's middle: it MUST come out specific, or the
# computation is blind
SHOTS = {"A": [("a2_rt16_d0", "rtcw", 16, "d0"), ("a2_rt16_d940", "rtcw", 16, "d940"), ("a2_rt16_d0r", "rtcw", 16, "d0"),
               ("a2_q3_16_d0", "quake3", 16, "d0"), ("a2_q3_16_d940", "quake3", 16, "d940"),
               ("a2_q3_16_d0L", "quake3", 16, "d0"), ("a2_q3_16_d0r", "quake3", 16, "d0"),
               ("a2_q3_32_d0", "quake3", 32, "d0"), ("a2_q3_32_d940", "quake3", 32, "d940"),
               ("a2_q3_32_d0r", "quake3", 32, "d0")],
         "B": []}
SHOT_EXTRA = {"rtcw": ["--texmode", "GL_LINEAR_MIPMAP_NEAREST"], "quake3": []}
TRIPLES = [("RtCW 1024x768x16", "a2_rt16_d0", "a2_rt16_d940", "a2_rt16_d0r"),
           ("Quake III 1024x768x16", "a2_q3_16_d0", "a2_q3_16_d940", "a2_q3_16_d0r"),
           ("Quake III 1024x768x32", "a2_q3_32_d0", "a2_q3_32_d940", "a2_q3_32_d0r")]
CONTROL = ("a2_q3_16_d0", "a2_q3_16_d0L", "a2_q3_16_d0r")
# framecmp.py's pairs (printed for continuity with the earlier gates; defsum.py decides): each triple's three
# pairs, then the control's d0 against d0L
FRAME_PAIRS = [p for _, a1, b, a2 in TRIPLES for p in ((a1, b), (a2, b), (a1, a2))] + [(CONTROL[0], CONTROL[1])]
TIMED = {"a3": 13, "a4": 16, "a5": 4, "a6q": 6, "a6d": 2, "a7m": 12, "a7t": 6, "a8": 24}   # the contract's 83
NAME = re.compile(r"^(?P<key>[a-z0-9]+(?:_(?:16|32))?)_(?:warm|(?P<arm>[A-Za-z0-9]+)(?:_m2)?_(?P<n>\d+))$")


def shot_env(label, arm):
    e = dict(ENV[arm])
    if label.endswith("L"):
        e["FX_LOD_BIAS"] = "1"
    return e


def cell_json(name, key, arm, dll):
    title, res, depth, extra = TITLE[key]
    env = b_env(arm, name) if key == "bq3_16" else ENV[arm]
    out = list(extra)
    for k, v in env.items():
        out += ["--env", f"{k}={v}"]
    return [name, title, res, depth, out]


def files(step):
    """{relative path: text} - every file the step's folder holds from the plan"""
    out = {}
    for rnd, cells in ROUNDS[step]:
        out[f"cells_{rnd}.json"] = json.dumps([cell_json(*c) for c in cells], indent=1) + "\n"
        out[f"pieces_{rnd}.txt"] = "".join(f"{c[0]} {c[3]} {c[0]}\n" for c in cells)
    if SHOTS[step]:
        out["shots.txt"] = "".join(x + "\n" for x in list_lines(step) if x.startswith("shot "))
    return out


def shot_args(label, title, arm):
    return SHOT_EXTRA[title] + [x for k, v in shot_env(label, arm).items() for x in ("--env", f"{k}={v}")]


def plan(step):
    """the step in run order: ("piece", round, cell, dll, image, sysicd) and ("shot", label, dll, title, depth,
    [trishot args]). sysicd: run_step.sh makes the piece's DLL the SYSTEM ICD first (restore_icd.py, read
    back) - before a title whose bench stages no ICD (Serious Sam), at its round's first piece and whenever
    the system ICD the step last put there or a bench staged (RtCW, DOOM 3, an RtCW frame) is another DLL"""
    out, cur = [], "P"            # the start: box_state.py's 0.1.100 is the system ICD
    for rnd, cells in ROUNDS[step]:
        for i, (name, key, _arm, dll) in enumerate(cells):
            base = TITLE[key][0].split(":")[0]
            first = base in NO_ICD and (i == 0 or cur != dll)
            if first or base in SYSTEM_ICD:
                cur = dll
            out.append(("piece", rnd, name, dll, IMAGE[key], first))
    for label, title, depth, arm in SHOTS[step]:
        if title == "rtcw":
            cur = "C"             # trishot's retrogl lane stages RtCW's ICD as the system ICD
        out.append(("shot", label, "C", title, depth, shot_args(label, title, arm)))
    return out


def list_lines(step):
    out = []
    for p in plan(step):
        if p[0] == "piece":
            out.append(f"piece {p[1]} {p[2]} {p[3]} {p[4]} {int(p[5])}")
        else:
            out.append(f"shot {p[1]} {p[2]} {p[3]} {p[4]} " + " ".join(p[5]))
    return out


def rules():
    """the plan's own rules -> problems"""
    p = []
    for step, rounds in ROUNDS.items():
        for rnd, cells in rounds:
            first, seen = {}, set()          # a cell's folder is round_<rnd>/<cell>: unique in its round
            for name, key, arm, dll in cells:
                m = NAME.match(name)
                if not m:
                    p.append(f"{step}/{rnd}/{name}: not a <key>_<arm>_<n> or <key>_warm name")
                if name in seen:
                    p.append(f"{step}/{rnd}/{name}: named twice in the round")
                seen.add(name)
                base = TITLE[key][0].split(":")[0]
                if base not in first:
                    first[base] = name
                    if not name.endswith("_warm"):
                        p.append(f"{step}/{rnd}: the first {base} cell {name} is not a warm-up")
                if dll not in DLL:
                    p.append(f"{step}/{rnd}/{name}: dll {dll}")
                if step == "B" and (dll != "P" or key != "bq3_16"):
                    p.append(f"{step}/{rnd}/{name}: step B runs Quake III x16 on the box's own ICD only")
            timed = [c for c in cells if not c[0].endswith("_warm")]
            if rnd in TIMED:
                want = TIMED[rnd] - (1 if rnd == "a3" else 0)    # A3 counts its warm-up (13 = 6 + 6 + 1)
                if len(timed) != want:
                    p.append(f"{rnd}: {len(timed)} timed cells, want {want}")
            arms = {}
            for c in timed:
                arms[(c[1], c[2])] = arms.get((c[1], c[2]), 0) + 1
            if rnd in ("a3", "a4", "a6q", "a5", "a6d") and len(set(arms.values())) != 1:
                p.append(f"{rnd}: the arms do not run equally often: {arms}")
            # interleaved: no arm runs more than twice in a row inside one title (ABBA allows two)
            for key in {c[1] for c in timed}:
                run, last, worst = 0, None, 0
                for c in timed:
                    if c[1] != key:
                        continue
                    run = run + 1 if c[2] == last else 1
                    last, worst = c[2], max(worst, run)
                if worst > 2 and not rnd.startswith("a7"):
                    p.append(f"{rnd}/{key}: one arm runs {worst} times in a row - not interleaved")
    total = sum(TIMED.values())
    if total != 83:
        p.append(f"the contract's timed cells are 83, the plan has {total}")
    b1 = [c for c in ROUNDS["B"][0][1] if not c[0].endswith("_warm")]
    for a in ["m0"] + [f"k{c}" for c in CAPS]:
        if sum(1 for c in b1 if c[2] == a) < 3:
            p.append(f"B1: arm {a} has under 3 runs")
    return p


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", choices=("A", "B"))
    a = ap.parse_args(argv)
    if a.list:
        print("\n".join(list_lines(a.list)))
        return 0
    bad = rules()
    for step, folder in STEPS.items():
        for rel, text in files(step).items():
            f = folder / rel
            if a.check:
                if not f.is_file() or f.read_text() != text:
                    bad.append(f"{f.relative_to(HERE)} is not the plan's (python3 checks/mkcells_def.py writes it)")
            else:
                folder.mkdir(exist_ok=True)
                f.write_text(text)
        if a.check:
            planned = set(files(step))
            for f in folder.glob("cells_*.json"):
                if f.name not in planned:
                    bad.append(f"{f.relative_to(HERE)} is in no round of the plan")
            for f in folder.glob("pieces_*.txt"):
                if f.name not in planned:
                    bad.append(f"{f.relative_to(HERE)} is in no round of the plan")
    for b in bad:
        print("!!! " + b)
    na = sum(len(c) for _, c in ROUNDS["A"])
    nb = sum(len(c) for _, c in ROUNDS["B"])
    print(f"plan: step A {len(ROUNDS['A'])} rounds, {na} pieces ({sum(TIMED.values())} timed cells), "
          f"{len(SHOTS['A'])} frames; step B {len(ROUNDS['B'])} round, {nb} pieces - "
          + ("ok" if not bad else f"{len(bad)} problem(s)"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
