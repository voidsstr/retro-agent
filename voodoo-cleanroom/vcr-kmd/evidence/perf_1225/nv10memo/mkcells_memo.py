#!/usr/bin/env python3
r"""mkcells_memo.py - the cells and pieces of the NV10 program-memo step for DOOM 3 on .124, on ICD
0.1.111-nv10memo (clean-room lane, DLL 3dd4688d, written 2026-12-25; perf_1225/icd0108s6's mkcells_s6.py
with this step's two arms). One table here makes both files run_step.sh runs:

    cells_memo.json   v56k_aa_round --cells-file: [name, "doom3:retrogl", "640x480", 32, extras]
    pieces_memo.txt   one line a piece, i.e. one v56k_aa_round invocation (--only <cell>):
                      "<cell> <arm>", in run order

    python3 mkcells_memo.py --write          (re)write both files beside this script
    python3 mkcells_memo.py --check          exit 1 unless both files are exactly what --write
                                             makes, and every cell carries exactly its arm's knobs
    python3 mkcells_memo.py --arm <cell>     the arm letter of one cell

Every cell is DOOM 3 `timedemo demo1 usecache` at 640x480x32 on the system ICD (the bench's doom3:retrogl
lane: system32\retroicd.dll over system32's glide3x.dll, our h5 Glide d2c099dc on .124), with the bench's
own launch environment (vsync off; the ICD and Glide-key pins), --max-run 1800, image_useNormalCompression
1, r_renderer nv10 and r_skipSpecular 0 stated explicitly, and S6's proposed mode RETROGL_NV10=ratio (S6's
arm D, 8.418 fps). The ICD is the same file in every cell; the arms differ ONLY by RETROGL_NV10MEMO:

    O  RETROGL_NV10MEMO=0     the memo off: 0.1.108-int's classifier, answer for answer (S6's arm D)
    M  RETROGL_NV10MEMO=1     the memo on: a draw whose program (constants aside) and mask equal one of the
                              last 16 classified takes that one's answer; the key is not rebuilt
    W  the warm-up: arm O's knobs (its fps are not a result)
    Q  arm M under the ICD's sampling profiler, RETROGL_PROF=C:\RETRO_AGENT\cr\prof_memo_m.txt and
       RETROGL_PROF_FRAME=1000 (its fps are not a result; against S6's prof_d.txt: fxnvClassify's share)

Run order: W, then O M M O O M M O (ABBA twice: 4 runs an arm, a drift over the hour cancels in the means),
then the pictures (run_step.sh: O, M, then O again - the run-to-run control), then Q. One cell a piece,
because the bench deletes C:\retrogl.log at every DOOM 3 cell (stage_icd), so each piece's ICD log is
fetched before the next.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CELLS = HERE / "cells_memo.json"
PIECES = HERE / "pieces_memo.txt"
TITLE, RES, DEPTH = "doom3:retrogl", "640x480", 32
BASE = ["--max-run", "1800", "--cvar", "image_useNormalCompression=1"]
PROF = {"Q": r"C:\RETRO_AGENT\cr\prof_memo_m.txt"}
RATIO = ["--env", "RETROGL_NV10=ratio", "--cvar", "r_renderer=nv10", "--cvar", "r_skipSpecular=0"]
KNOBS = {"O": RATIO + ["--env", "RETROGL_NV10MEMO=0"],
         "M": RATIO + ["--env", "RETROGL_NV10MEMO=1"]}
KNOBS["W"] = KNOBS["O"]
KNOBS["Q"] = KNOBS["M"] + ["--env", "RETROGL_PROF=" + PROF["Q"], "--env", "RETROGL_PROF_FRAME=1000"]
TIMED = "OM"
ABBA = "OMMOOMMO"
ORDER = ([("d3_warm", "W")]
         + [(f"{a.lower()}{ABBA[:i + 1].count(a)}", a) for i, a in enumerate(ABBA)]
         + [("m_prof", "Q")])
# the arm a profiled cell profiles (memosum.py and the step's profile fetch read it)
PROFILED = {"Q": "M"}
# what each arm's knobs must say, read back from the extras (the --check): RETROGL_NV10MEMO, RETROGL_PROF
WANT = {"O": ("0", None), "M": ("1", None), "W": ("0", None), "Q": ("1", PROF["Q"])}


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
        out.append(f"{CELLS.name} is not what mkcells_memo.py --write makes")
    if not PIECES.is_file() or PIECES.read_text() != pieces_text():
        out.append(f"{PIECES.name} is not what mkcells_memo.py --write makes")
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
        memo, prof = WANT[arm]
        if (title, res, depth) != (TITLE, RES, DEPTH):
            out.append(f"{name}: {title} {res}x{depth}, not {TITLE} {RES}x{DEPTH}")
        if env.get("RETROGL_NV10") != "ratio":
            out.append(f"{name} (arm {arm}): RETROGL_NV10={env.get('RETROGL_NV10')!r}, want 'ratio'")
        if env.get("RETROGL_NV10MEMO") != memo:
            out.append(f"{name} (arm {arm}): RETROGL_NV10MEMO={env.get('RETROGL_NV10MEMO')!r}, want {memo!r}")
        if cv.get("r_renderer") != "nv10":
            out.append(f"{name} (arm {arm}): r_renderer {cv.get('r_renderer')!r}, want 'nv10'")
        if cv.get("r_skipSpecular") != "0":
            out.append(f"{name} (arm {arm}): r_skipSpecular {cv.get('r_skipSpecular')!r}, want '0'")
        if cv.get("image_useNormalCompression") != "1":
            out.append(f"{name}: image_useNormalCompression is not 1")
        if env.get("RETROGL_PROF") != prof:
            out.append(f"{name} (arm {arm}): RETROGL_PROF={env.get('RETROGL_PROF')!r}, want {prof!r}")
        if "--max-run" not in extra or extra[extra.index("--max-run") + 1] != "1800":
            out.append(f"{name}: --max-run is not 1800")
        extra_env = set(env) - {"RETROGL_NV10", "RETROGL_NV10MEMO", "RETROGL_PROF", "RETROGL_PROF_FRAME"}
        if extra_env:
            out.append(f"{name}: an --env the plan does not have: {sorted(extra_env)}")
        extra_cv = set(cv) - {"r_renderer", "r_skipSpecular", "image_useNormalCompression"}
        if extra_cv:
            out.append(f"{name}: a --cvar the plan does not have: {sorted(extra_cv)}")
    names = [n for n, _ in ORDER]
    if len(set(names)) != len(names):
        out.append("a cell name repeats")
    timed = "".join(a for _, a in ORDER if a in TIMED)
    if timed != ABBA or ABBA.count("O") != ABBA.count("M") or ABBA.count("O") < 3:
        out.append(f"the timed arms run {timed}, not {ABBA} (ABBA, 3 or more an arm)")
    if ORDER[0] != ("d3_warm", "W") or ORDER[-1] != ("m_prof", "Q"):
        out.append("the warm-up is not first, or the profiled M is not last")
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
