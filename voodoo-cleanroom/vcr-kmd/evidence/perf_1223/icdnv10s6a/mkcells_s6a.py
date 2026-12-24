#!/usr/bin/env python3
r"""mkcells_s6a.py - the cells and pieces of the reduced S6 step for NV10 stage S4 on .124 (clean-room
lane, ICD 0.1.107-nv10 26623b36, 2026-12-23). One table here makes both files run_step.sh runs:

    cells_s6a.json    v56k_aa_round --cells-file: [name, "doom3:retrogl", "640x480", 32, extras]
    pieces_s6a.txt    one line a piece, i.e. one v56k_aa_round invocation (--only <cell>):
                      "<cell> <arm>", in run order

    python3 mkcells_s6a.py --write            (re)write both files beside this script
    python3 mkcells_s6a.py --check            exit 1 unless both files are exactly what --write
                                              makes, and every cell carries exactly its arm's knobs
    python3 mkcells_s6a.py --arm <cell>       the arm letter of one cell

Every cell is DOOM 3 1.3 `timedemo demo1 usecache` at 640x480x32 on the system ICD (the bench's
doom3:retrogl lane: system32\retroicd.dll over system32's glide3x.dll, our h5 Glide d2c099dc on .124),
with the bench's own launch environment (vsync off: FX_GLIDE_SWAPINTERVAL=0 and r_swapInterval 0; the
ICD and Glide-key pins), --max-run 1800, image_useNormalCompression 1 and an EXPLICIT r_renderer
(with the switch on, "best" picks NV10: design section 8, risk 5). The ICD is the same file in every
cell (S4's DLL); the arms differ only by RETROGL_NV10 and r_renderer:

    A  RETROGL_NV10 unset ("set RETROGL_NV10=")  r_renderer arb    the ARB path; with the switch unset
                                                                   the DLL is 0.1.105's ICD
    B  RETROGL_NV10=flat                          r_renderer arb    the extension advertised, unused:
                                                                   must equal A
    C  RETROGL_NV10=flat                          r_renderer nv10   the NV10 back end, P4 drawn flat
    W  the warm-up: arm A's knobs (its fps are not a result)
    P  arm C under the ICD's sampling profiler, RETROGL_PROF=C:\RETRO_AGENT\cr\prof_s6a_c.txt and
       RETROGL_PROF_FRAME=1000 (the d3redo gate's d3_proof cell); its fps are not a result

Run order: W, then A B C three times over, then P. One cell a piece, because the bench deletes
C:\retrogl.log at every DOOM 3 cell (stage_icd), so each piece's ICD log is fetched before the next.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CELLS = HERE / "cells_s6a.json"
PIECES = HERE / "pieces_s6a.txt"
TITLE, RES, DEPTH = "doom3:retrogl", "640x480", 32
BASE = ["--max-run", "1800", "--cvar", "image_useNormalCompression=1"]
PROF = r"C:\RETRO_AGENT\cr\prof_s6a_c.txt"
KNOBS = {"A": ["--env", "RETROGL_NV10=", "--cvar", "r_renderer=arb"],
         "B": ["--env", "RETROGL_NV10=flat", "--cvar", "r_renderer=arb"],
         "C": ["--env", "RETROGL_NV10=flat", "--cvar", "r_renderer=nv10"]}
KNOBS["W"] = KNOBS["A"]
KNOBS["P"] = KNOBS["C"] + ["--env", "RETROGL_PROF=" + PROF, "--env", "RETROGL_PROF_FRAME=1000"]
ORDER = [("d3_warm", "W"),
         ("a1", "A"), ("b1", "B"), ("c1", "C"),
         ("a2", "A"), ("b2", "B"), ("c2", "C"),
         ("a3", "A"), ("b3", "B"), ("c3", "C"),
         ("c_prof", "P")]
# what each arm's knobs must say, read back from the extras (the --check)
WANT = {"A": ("", "arb", None), "B": ("flat", "arb", None), "C": ("flat", "nv10", None),
        "W": ("", "arb", None), "P": ("flat", "nv10", PROF)}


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
        out.append(f"{CELLS.name} is not what mkcells_s6a.py --write makes")
    if not PIECES.is_file() or PIECES.read_text() != pieces_text():
        out.append(f"{PIECES.name} is not what mkcells_s6a.py --write makes")
    for name, title, res, depth, extra in cells():
        arm = dict(ORDER)[name]
        env, cv = knobs_of(extra)
        nv10, rend, prof = WANT[arm]
        if (title, res, depth) != (TITLE, RES, DEPTH):
            out.append(f"{name}: {title} {res}x{depth}, not {TITLE} {RES}x{DEPTH}")
        if env.get("RETROGL_NV10", None) != nv10:
            out.append(f"{name} (arm {arm}): RETROGL_NV10={env.get('RETROGL_NV10')!r}, want {nv10!r}")
        if cv.get("r_renderer") != rend:
            out.append(f"{name} (arm {arm}): r_renderer {cv.get('r_renderer')!r}, want {rend!r}")
        if cv.get("image_useNormalCompression") != "1":
            out.append(f"{name}: image_useNormalCompression is not 1")
        if env.get("RETROGL_PROF") != prof:
            out.append(f"{name} (arm {arm}): RETROGL_PROF={env.get('RETROGL_PROF')!r}, want {prof!r}")
        extra_env = set(env) - {"RETROGL_NV10", "RETROGL_PROF", "RETROGL_PROF_FRAME"}
        if extra_env:
            out.append(f"{name}: an --env the plan does not have: {sorted(extra_env)}")
    names = [n for n, _ in ORDER]
    if len(set(names)) != len(names):
        out.append("a cell name repeats")
    timed = [a for _, a in ORDER if a in "ABC"]
    if [timed.count(a) for a in "ABC"] != [3, 3, 3] or "".join(timed) != "ABC" * 3:
        out.append(f"the timed arms run {''.join(timed)}, not ABC ABC ABC")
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
