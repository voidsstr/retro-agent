#!/usr/bin/env python3
r"""mkcells_c36.py - the plan of the ICD 0.1.110-c36 step on .124 (clean-room lane, written 2026-12-25). It writes
the step's cells and pieces files and checks them. Nothing here talks to the box.

    python3 checks/mkcells_c36.py            write run/: cells_<round>.json, pieces_<round>.txt, shots.txt
    python3 checks/mkcells_c36.py --check    exit 1 when a file differs from the plan or the plan breaks a rule
    python3 checks/mkcells_c36.py --list     the step in run order, one line a step (run_step.sh reads it):
                                             piece <round> <cell> <dll C> <game image> <sysicd 0|1>
                                             shot <label> <dll> <rtcw|quake3> <depth> <trishot args...>

The candidate is ICD 0.1.110-c36 (fork retro3dfx-0110-c36 dd2420c, DLL 94245806): RETROGL_C36=1 makes a two-unit
draw whose every vertex carries one RGBA take that colour from the constant register, so Glide sends no PARGB.
Unset or 0 it is 0.1.109-border's Glide stream call for call. The step is modelled on perf_1224/defer124 step A.

AN ARM IS A CELL'S OWN ENVIRONMENT (v56k_bench --env: the game's launch batch only), so both arms run in one round,
interleaved cell by cell, on ONE DLL (build-to-build layout alone moved Quake III 2 % on this box). Every cell
states both switches, so a value stored where the agent's environment would hand it to a game cannot arm a cell
the plan did not arm:
    c0   RETROGL_C36=0 FX_PROFILE= (unset)          c1   RETROGL_C36=1 FX_PROFILE= (unset)
    p0   RETROGL_C36=0 FX_PROFILE=1                 p1   RETROGL_C36=1 FX_PROFILE=1      (round p: untimed counters)
A warm-up runs the arm of the cell after it, and is never counted.

ONE PIECE = ONE CELL = one v56k_aa_round invocation (pieces_<round>.txt: "<piece> <dll> <cell>"), so one
boxbusy.py look comes before every cell and each piece starts one game image. <dll> is always C, the candidate;
P (0.1.100 aa5b20e2, the box's own) is only what the step puts back.
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent          # c36/
RUN = HERE / "run"

DLL = {"C": ("opengl32_retail_v0.1.110-c36_94245806.dll", "94245806a62c04a707e986a21d1b9cc1", "0.1.110-c36"),
       "P": ("opengl32_retail_v0.1.100.dll", "aa5b20e2", "0.1.100")}          # tracked: perf_1219/icd0100

# the cells' titles, as the defer124 step (perf_1224/defer124) ran them
RT_CVARS = ["--cvar", "r_textureMode=GL_LINEAR_MIPMAP_NEAREST", "--cvar", "r_ext_compressed_textures=1",
            "--cvar", "nextdemo=quit"]
TITLE = {"rt16": ("rtcw:retrogl", "1024x768", 16, RT_CVARS),
         "q3_16": ("quake3:retrogl", "1024x768", 16, ["--cvar", "r_ext_compressed_textures=0"]),
         "q3_32": ("quake3:retrogl", "1024x768", 32, ["--cvar", "r_ext_compressed_textures=0"]),
         "tse": ("serioussam2:opengl-speed", "1024x768", 32, []),
         "q2_32": ("quake2:retrogl", "1024x768", 32, [])}
IMAGE = {"rt16": "wolfmp.exe", "q3_16": "quake3.exe", "q3_32": "quake3.exe", "tse": "serioussam.exe",
         "q2_32": "quake2.exe"}
SYSTEM_ICD = {"rtcw"}                 # this title's bench stages the ICD as the SYSTEM ICD (read back)
NO_ICD = {"serioussam2"}              # this one stages none: run_step.sh installs the piece's DLL first

ENV = {"c0": {"RETROGL_C36": "0", "FX_PROFILE": ""}, "c1": {"RETROGL_C36": "1", "FX_PROFILE": ""},
       "p0": {"RETROGL_C36": "0", "FX_PROFILE": "1"}, "p1": {"RETROGL_C36": "1", "FX_PROFILE": "1"}}
ON = {"c0": False, "c1": True, "p0": False, "p1": True}     # is C36 on in the arm


def abba(a, b, n):
    """n runs of each arm, interleaved a b b a | a b b a ...: a drift linear in time cancels in every four"""
    seq, blk = [], [a, b, b, a]
    while len(seq) < 2 * n:
        seq += blk
    return seq[:2 * n]


def series(key, arms, dll="C"):
    """[(name, key, arm, dll)]: a warm-up on the first arm, then the arms' runs numbered per arm"""
    out, n = [(f"{key}_warm", key, arms[0], dll)], {}
    for a in arms:
        n[a] = n.get(a, 0) + 1
        out.append((f"{key}_{a}_{n[a]}", key, a, dll))
    return out


AB3 = ["c0", "c1", "c1", "c0", "c1", "c0"]         # 3 + 3 with c0 first AND last (abba's 3 + 3 ends on c1)
ROUNDS = [("p", series("rt16", ["p0", "p1"]) + series("q3_16", ["p0", "p1"]) + series("q3_32", ["p0", "p1"])),
          ("r", series("rt16", abba("c0", "c1", 6))),                                   # THE DECIDING TITLE
          ("q", series("q3_16", abba("c0", "c1", 4)) + series("q3_32", abba("c0", "c1", 4))),
          ("t", series("tse", AB3)),
          ("q2", series("q2_32", AB3))]                                                 # regression check
TIMED = {"r": 12, "q": 16, "t": 6, "q2": 6}          # the counted runs: 40
COUNTERS = {"p"}                                      # untimed: FX_PROFILE writes its counters every 100 frames
# FRAMES, frozen at demo frame 300 (trishot.py through xshot.py: two vcrctl fbshot --clut 3 s apart in each);
# label, trishot title, depth, arm. Each title is a TRIPLE c0 / c1 / c0r (pgosum.py's computation: c1's pixels
# that differ from BOTH c0 shots, less those the two c0 shots differ in - two runs of one build differ by 0 to
# 111 px at this frame, so a c0/c1 PAIR would read run-to-run noise as C36's). s_q3_16_c0L is the control, c0 with
# FX_LOD_BIAS=1 as the triple's middle: it MUST come out specific, or the comparison is blind
SHOTS = [("s_rt16_c0", "rtcw", 16, "c0"), ("s_rt16_c1", "rtcw", 16, "c1"), ("s_rt16_c0r", "rtcw", 16, "c0"),
         ("s_q3_16_c0", "quake3", 16, "c0"), ("s_q3_16_c1", "quake3", 16, "c1"),
         ("s_q3_16_c0L", "quake3", 16, "c0"), ("s_q3_16_c0r", "quake3", 16, "c0"),
         ("s_q3_32_c0", "quake3", 32, "c0"), ("s_q3_32_c1", "quake3", 32, "c1"), ("s_q3_32_c0r", "quake3", 32, "c0")]
SHOT_EXTRA = {"rtcw": ["--texmode", "GL_LINEAR_MIPMAP_NEAREST"], "quake3": []}
TRIPLES = [("RtCW 1024x768x16", "s_rt16_c0", "s_rt16_c1", "s_rt16_c0r"),
           ("Quake III 1024x768x16", "s_q3_16_c0", "s_q3_16_c1", "s_q3_16_c0r"),
           ("Quake III 1024x768x32", "s_q3_32_c0", "s_q3_32_c1", "s_q3_32_c0r")]
CONTROL = ("s_q3_16_c0", "s_q3_16_c0L", "s_q3_16_c0r")
# framecmp.py's pairs (printed for continuity with the earlier gates; c36sum.py decides)
FRAME_PAIRS = [p for _, a1, b, a2 in TRIPLES for p in ((a1, b), (a2, b), (a1, a2))] + [(CONTROL[0], CONTROL[1])]
NAME = re.compile(r"^(?P<key>[a-z0-9]+(?:_(?:16|32))?)_(?:warm|(?P<arm>[A-Za-z0-9]+)_(?P<n>\d+))$")


def shot_env(label, arm):
    e = dict(ENV[arm])
    if label.endswith("L"):
        e["FX_LOD_BIAS"] = "1"
    return e


def cell_json(name, key, arm, dll):
    title, res, depth, extra = TITLE[key]
    out = list(extra)
    for k, v in ENV[arm].items():
        out += ["--env", f"{k}={v}"]
    return [name, title, res, depth, out]


def files():
    """{relative path: text} - every file the step's folder holds from the plan"""
    out = {}
    for rnd, cells in ROUNDS:
        out[f"cells_{rnd}.json"] = json.dumps([cell_json(*c) for c in cells], indent=1) + "\n"
        out[f"pieces_{rnd}.txt"] = "".join(f"{c[0]} {c[3]} {c[0]}\n" for c in cells)
    out["shots.txt"] = "".join(x + "\n" for x in list_lines() if x.startswith("shot "))
    return out


def shot_args(label, title, arm):
    return SHOT_EXTRA[title] + [x for k, v in shot_env(label, arm).items() for x in ("--env", f"{k}={v}")]


def plan():
    """the step in run order: ("piece", round, cell, dll, image, sysicd) and ("shot", label, dll, title, depth,
    [trishot args]). sysicd: run_step.sh makes the piece's DLL the SYSTEM ICD first (restore_icd.py, read back) -
    before a title whose bench stages no ICD (Serious Sam), at its round's first piece and whenever the system
    ICD the step last put there or a bench staged (RtCW, an RtCW frame) is another DLL"""
    out, cur = [], "P"            # the start: box_state.py's 0.1.100 is the system ICD
    for rnd, cells in ROUNDS:
        for i, (name, key, _arm, dll) in enumerate(cells):
            base = TITLE[key][0].split(":")[0]
            first = base in NO_ICD and (i == 0 or cur != dll)
            if first or base in SYSTEM_ICD:
                cur = dll
            out.append(("piece", rnd, name, dll, IMAGE[key], first))
    for label, title, depth, arm in SHOTS:
        out.append(("shot", label, "C", title, depth, shot_args(label, title, arm)))
    return out


def list_lines():
    out = []
    for p in plan():
        if p[0] == "piece":
            out.append(f"piece {p[1]} {p[2]} {p[3]} {p[4]} {int(p[5])}")
        else:
            out.append(f"shot {p[1]} {p[2]} {p[3]} {p[4]} " + " ".join(p[5]))
    return out


def rules():
    """the plan's own rules -> problems"""
    p = []
    for rnd, cells in ROUNDS:
        first, seen = {}, set()          # a cell's folder is round_<rnd>/<cell>: unique in its round
        for name, key, arm, dll in cells:
            if not NAME.match(name):
                p.append(f"{rnd}/{name}: not a <key>_<arm>_<n> or <key>_warm name")
            if name in seen:
                p.append(f"{rnd}/{name}: named twice in the round")
            seen.add(name)
            if key not in first:
                first[key] = name
                if not name.endswith("_warm"):
                    p.append(f"{rnd}: the first {key} cell {name} is not a warm-up")
            if dll != "C":
                p.append(f"{rnd}/{name}: dll {dll} - every piece runs the candidate C")
            if (rnd in COUNTERS) != arm.startswith("p"):
                p.append(f"{rnd}/{name}: arm {arm} in the wrong round (p0/p1 only in the counter round)")
        timed = [c for c in cells if not c[0].endswith("_warm")]
        if rnd in TIMED and len(timed) != TIMED[rnd]:
            p.append(f"{rnd}: {len(timed)} timed cells, want {TIMED[rnd]}")
        for key in dict.fromkeys(c[1] for c in timed):
            mine = [c[2] for c in timed if c[1] == key]
            if len(set(mine.count(a) for a in set(mine))) != 1:
                p.append(f"{rnd}/{key}: the arms do not run equally often: {mine}")
            run, last, worst = 0, None, 0
            for a in mine:
                run = run + 1 if a == last else 1
                last, worst = a, max(worst, run)
            if worst > 2:
                p.append(f"{rnd}/{key}: one arm runs {worst} times in a row - not interleaved")
            # speed_verdict judges only when A's runs lie on both sides of B's in time
            if rnd in TIMED and (mine[0] != "c0" or mine[-1] != "c0"):
                p.append(f"{rnd}/{key}: c0 is not first and last ({' '.join(mine)}) - speed_verdict gives no verdict")
    if sum(TIMED.values()) != 40:
        p.append(f"the plan's timed cells are 40, TIMED has {sum(TIMED.values())}")
    rt = [c[2] for c in dict(ROUNDS)["r"] if not c[0].endswith("_warm")]
    if rt.count("c0") != 6 or rt.count("c1") != 6:
        p.append(f"RtCW x16 decides the step: 6 + 6, the plan has {rt.count('c0')} + {rt.count('c1')}")
    return p


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    if a.list:
        print("\n".join(list_lines()))
        return 0
    bad = rules()
    for rel, text in files().items():
        f = RUN / rel
        if a.check:
            if not f.is_file() or f.read_text() != text:
                bad.append(f"{f.relative_to(HERE)} is not the plan's (python3 checks/mkcells_c36.py writes it)")
        else:
            RUN.mkdir(exist_ok=True)
            f.write_text(text)
    if a.check:
        planned = set(files())
        for pat in ("cells_*.json", "pieces_*.txt"):
            for f in RUN.glob(pat):
                if f.name not in planned:
                    bad.append(f"{f.relative_to(HERE)} is in no round of the plan")
    for b in bad:
        print("!!! " + b)
    n = sum(len(c) for _, c in ROUNDS)
    print(f"plan: {len(ROUNDS)} rounds, {n} pieces ({sum(TIMED.values())} timed cells), {len(SHOTS)} frames - "
          + ("ok" if not bad else f"{len(bad)} problem(s)"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
