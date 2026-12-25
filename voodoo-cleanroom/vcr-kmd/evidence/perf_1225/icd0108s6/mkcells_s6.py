#!/usr/bin/env python3
r"""mkcells_s6.py - the cells and pieces of the S6 step for DOOM 3's NV10 back end on .124, on ICD
0.1.108-int (clean-room lane, DLL 2a627af5, 2026-12-25). One table here makes both files run_step.sh runs:

    cells_s6.json     v56k_aa_round --cells-file: [name, "doom3:retrogl", "640x480", 32, extras]
    pieces_s6.txt     one line a piece, i.e. one v56k_aa_round invocation (--only <cell>):
                      "<cell> <arm>", in run order

    python3 mkcells_s6.py --write            (re)write both files beside this script
    python3 mkcells_s6.py --check            exit 1 unless both files are exactly what --write
                                             makes, and every cell carries exactly its arm's knobs
    python3 mkcells_s6.py --arm <cell>       the arm letter of one cell

Every cell is DOOM 3 `timedemo demo1 usecache` at 640x480x32 on the system ICD (the bench's doom3:retrogl
lane: system32\retroicd.dll over system32's glide3x.dll, our h5 Glide d2c099dc on .124), with the bench's
own launch environment (vsync off: FX_GLIDE_SWAPINTERVAL=0 and r_swapInterval 0; the ICD and Glide-key
pins), --max-run 1800, image_useNormalCompression 1, an EXPLICIT r_renderer (with the switch on, "best"
picks NV10: design section 8, risk 5) and an EXPLICIT r_skipSpecular (arm E sets it to 1, and id Tech 4
archives what a +set gives it at a clean quit, so every other arm states 0: no cell inherits E's). The
ICD is the same file in every cell (0.1.108-int, which holds S4's flat and S5's ratio P4); the arms
differ only by RETROGL_NV10, r_renderer and r_skipSpecular (design section 7, "The .124 gate (S6)"):

    A  RETROGL_NV10 unset ("set RETROGL_NV10=")  arb    skipSpecular 0   the ARB path: with the switch
                                                                         unset the DLL is 0.1.106's ICD
    B  RETROGL_NV10=flat                          arb    0                advertised, unused: must equal A
    C  RETROGL_NV10=flat                          nv10   0                the NV10 back end, P4 drawn flat
    D  RETROGL_NV10=ratio                         nv10   0                the proposed mode (S5)
    E  RETROGL_NV10=ratio                         nv10   1                NV10's cost without specular
    W  the warm-up: arm A's knobs (its fps are not a result)
    P  arm C under the ICD's sampling profiler, RETROGL_PROF=C:\RETRO_AGENT\cr\prof_s6_c.txt and
       RETROGL_PROF_FRAME=1000; Q  arm D the same way (prof_s6_d.txt); their fps are not results

F (RETROGL_NV10=fold) is not in this step: the fold mode is S7 and is not built.
Run order: W, then A B C D E three times over, then P and Q. One cell a piece, because the bench deletes
C:\retrogl.log at every DOOM 3 cell (stage_icd), so each piece's ICD log is fetched before the next.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CELLS = HERE / "cells_s6.json"
PIECES = HERE / "pieces_s6.txt"
TITLE, RES, DEPTH = "doom3:retrogl", "640x480", 32
BASE = ["--max-run", "1800", "--cvar", "image_useNormalCompression=1"]
PROF = {"P": r"C:\RETRO_AGENT\cr\prof_s6_c.txt", "Q": r"C:\RETRO_AGENT\cr\prof_s6_d.txt"}
KNOBS = {"A": ["--env", "RETROGL_NV10=", "--cvar", "r_renderer=arb", "--cvar", "r_skipSpecular=0"],
         "B": ["--env", "RETROGL_NV10=flat", "--cvar", "r_renderer=arb", "--cvar", "r_skipSpecular=0"],
         "C": ["--env", "RETROGL_NV10=flat", "--cvar", "r_renderer=nv10", "--cvar", "r_skipSpecular=0"],
         "D": ["--env", "RETROGL_NV10=ratio", "--cvar", "r_renderer=nv10", "--cvar", "r_skipSpecular=0"],
         "E": ["--env", "RETROGL_NV10=ratio", "--cvar", "r_renderer=nv10", "--cvar", "r_skipSpecular=1"]}
KNOBS["W"] = KNOBS["A"]
KNOBS["P"] = KNOBS["C"] + ["--env", "RETROGL_PROF=" + PROF["P"], "--env", "RETROGL_PROF_FRAME=1000"]
KNOBS["Q"] = KNOBS["D"] + ["--env", "RETROGL_PROF=" + PROF["Q"], "--env", "RETROGL_PROF_FRAME=1000"]
TIMED = "ABCDE"
ORDER = ([("d3_warm", "W")]
         + [(f"{a.lower()}{n}", a) for n in (1, 2, 3) for a in TIMED]
         + [("c_prof", "P"), ("d_prof", "Q")])
# the arm a profiled cell profiles (cmp_s6.py and the step's profile fetch read it)
PROFILED = {"P": "C", "Q": "D"}
# what each arm's knobs must say, read back from the extras (the --check): RETROGL_NV10, r_renderer,
# r_skipSpecular, RETROGL_PROF
WANT = {"A": ("", "arb", "0", None), "B": ("flat", "arb", "0", None), "C": ("flat", "nv10", "0", None),
        "D": ("ratio", "nv10", "0", None), "E": ("ratio", "nv10", "1", None),
        "W": ("", "arb", "0", None), "P": ("flat", "nv10", "0", PROF["P"]), "Q": ("ratio", "nv10", "0", PROF["Q"])}


def cells():
    return [[name, TITLE, RES, DEPTH, BASE + KNOBS[arm]] for name, arm in ORDER]


def cells_text():
    return json.dumps(cells(), indent=1) + "\n"


def pieces_text():
    return "".join(f"{name} {arm}\n" for name, arm in ORDER)


def knobs_of(extra):
    """(env dict, cvar dict) of a cell's extras, as v56k_bench would read them"""
    env, cv = {}, {}
    for flag, val in zip(extra, extra[1:]):
        if flag == "--env" and "=" in val:
            k, v = val.split("=", 1)
            env[k] = v
        elif flag == "--cvar" and "=" in val:
            k, v = val.split("=", 1)
            cv[k] = v
    return env, cv


def problems():
    out = []
    if not CELLS.is_file() or CELLS.read_text() != cells_text():
        out.append(f"{CELLS.name} is not what mkcells_s6.py --write makes")
    if not PIECES.is_file() or PIECES.read_text() != pieces_text():
        out.append(f"{PIECES.name} is not what mkcells_s6.py --write makes")
    try:
        on_disk = json.loads(CELLS.read_text()) if CELLS.is_file() else []
    except ValueError:
        on_disk = []
        out.append(f"{CELLS.name} is not JSON")
    arms = dict(ORDER)
    for cell in on_disk:
        name, title, res, depth, extra = cell
        arm = arms.get(name)
        if arm is None:
            out.append(f"{name}: not a cell of the plan")
            continue
        env, cv = knobs_of(extra)
        nv10, rend, skip, prof = WANT[arm]
        if (title, res, depth) != (TITLE, RES, DEPTH):
            out.append(f"{name}: {title} {res}x{depth}, not {TITLE} {RES}x{DEPTH}")
        if env.get("RETROGL_NV10", None) != nv10:
            out.append(f"{name} (arm {arm}): RETROGL_NV10={env.get('RETROGL_NV10')!r}, want {nv10!r}")
        if cv.get("r_renderer") != rend:
            out.append(f"{name} (arm {arm}): r_renderer {cv.get('r_renderer')!r}, want {rend!r}")
        if cv.get("r_skipSpecular") != skip:
            out.append(f"{name} (arm {arm}): r_skipSpecular {cv.get('r_skipSpecular')!r}, want {skip!r}")
        if cv.get("image_useNormalCompression") != "1":
            out.append(f"{name}: image_useNormalCompression is not 1")
        if env.get("RETROGL_PROF") != prof:
            out.append(f"{name} (arm {arm}): RETROGL_PROF={env.get('RETROGL_PROF')!r}, want {prof!r}")
        if "--max-run" not in extra or extra[extra.index("--max-run") + 1] != "1800":
            out.append(f"{name}: --max-run is not 1800")
        extra_env = set(env) - {"RETROGL_NV10", "RETROGL_PROF", "RETROGL_PROF_FRAME"}
        if extra_env:
            out.append(f"{name}: an --env the plan does not have: {sorted(extra_env)}")
        extra_cv = set(cv) - {"r_renderer", "r_skipSpecular", "image_useNormalCompression"}
        if extra_cv:
            out.append(f"{name}: a --cvar the plan does not have: {sorted(extra_cv)}")
    names = [n for n, _ in ORDER]
    if len(set(names)) != len(names):
        out.append("a cell name repeats")
    timed = "".join(a for _, a in ORDER if a in TIMED)
    if timed != TIMED * 3:
        out.append(f"the timed arms run {timed}, not {' '.join([TIMED] * 3)}")
    if ORDER[0] != ("d3_warm", "W") or [a for _, a in ORDER[-2:]] != ["P", "Q"]:
        out.append("the warm-up is not first, or the profiled C and D are not last")
    return out


def main(argv):
    if argv[:1] == ["--write"]:
        CELLS.write_text(cells_text())
        PIECES.write_text(pieces_text())
        print(f"wrote {CELLS.name} ({len(ORDER)} cells) and {PIECES.name}")
        return 0
    if argv[:1] == ["--check"]:
        bad = problems()
        for p in bad:
            print(f"!!! {p}")
        if not bad:
            print(f"cells and pieces: the plan - {len(ORDER)} cells, "
                  + " ".join(f"{n}:{a}" for n, a in ORDER))
        return 1 if bad else 0
    if argv[:1] == ["--arm"] and len(argv) == 2:
        arm = dict(ORDER).get(argv[1])
        if not arm:
            print(f"!!! {argv[1]} is not a cell of the plan")
            return 1
        print(arm)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
