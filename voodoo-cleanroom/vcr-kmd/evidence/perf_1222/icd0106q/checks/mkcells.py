#!/usr/bin/env python3
"""mkcells.py - writes the ICD 0.1.106-quality gate's nine cells files (clean-room lane, 2026-12-22).

    python3 checks/mkcells.py [<gate folder>]      (default: this file's parent's parent)

Arms: A = ICD 0.1.104 c8a1f86d (the release), B = ICD 0.1.106-quality 7cc87709 (the candidate, built from 455aae9).
v56k_bench reads V56K_CLEANROOM_ICD once per process and v56k_aa_round passes its own environment
to every cell, so the arm can change only between ROUNDS. Rounds, all in one boot, in this order:

    main_a1 (A, the clean cfg 5 boot)  d3_a1 (A)  tse_a1 (A)
    main_b  (B)                        d3_b  (B)  tse_b  (B)
    main_a2 (A)                        d3_a2 (A)  tse_a2 (A)

A main round: Quake II 1024x768x32, RtCW 1024x768x16, Quake III 1024x768x32, Quake III 1024x768x16,
each a warm-up that is not counted + 2 (A) or + 4 (B). Quake III 16-bit is LAST, so the C:\\retrogl.log
block left after the round (the clean-room classes delete the log at every run) is a timedemo of a
known frame count - q106sum.py sets it against the Quake III shots' blocks (thousands of frames of one
frozen frame) for I7. DOOM 3 640x480x32 and Serious Sam TSE 1024x768x32 have their own rounds (warm-up
+ 1 per A round, + 2 in B): DOOM 3's runs are long, and TSE draws through the SYSTEM ICD, which the
gate sets to the round's arm with restore_icd.py before each TSE round.

Per title: A runs a1 a2 (first A rounds) ... a3 a4 (last), B runs b1 ... b4; q106sum.py pairs a1-b1,
a2-b2, a3-b3, a4-b4 - A's runs sit on both sides of B's, so a drift linear in time cancels.
The cell arguments are those of the 0.1.104 gate (perf_1221/icd0104) and the deploy0104 smoke cells.
"""
import json
import sys
from pathlib import Path

Q3 = ["--cvar", "r_ext_compressed_textures=0"]
RT = ["--cvar", "r_textureMode=GL_LINEAR_MIPMAP_NEAREST", "--cvar", "r_ext_compressed_textures=1",
      "--cvar", "nextdemo=quit"]
D3 = ["--max-run", "1800", "--cvar", "image_useNormalCompression=1"]
MAIN = [("q2_32", "quake2:retrogl", "1024x768", 32, []),
        ("rt16", "rtcw:retrogl", "1024x768", 16, RT),
        ("q3_32", "quake3:retrogl", "1024x768", 32, Q3),
        ("q3_16", "quake3:retrogl", "1024x768", 16, Q3)]          # last: its log block is kept
D3ROW = [("d3", "doom3:retrogl", "640x480", 32, D3)]
TSEROW = [("tse", "serioussam2:opengl-speed", "1024x768", 32, [])]

# round -> (rows, round tag, counted run names)
ROUNDS = {
    "main_a1": (MAIN, "a1", ["a1", "a2"]), "main_b": (MAIN, "b", ["b1", "b2", "b3", "b4"]),
    "main_a2": (MAIN, "a2", ["a3", "a4"]),
    "d3_a1": (D3ROW, "a1", ["a1"]), "d3_b": (D3ROW, "b", ["b1", "b2"]), "d3_a2": (D3ROW, "a2", ["a2"]),
    "tse_a1": (TSEROW, "a1", ["a1"]), "tse_b": (TSEROW, "b", ["b1", "b2"]), "tse_a2": (TSEROW, "a2", ["a2"]),
}


def cells(rnd):
    rows, _tag, runs = ROUNDS[rnd]
    out = []
    for key, title, res, depth, extra in rows:
        out.append([f"{key}_warm", title, res, depth, list(extra)])   # v56k_aa_round: a title's first cell ends in _warm
        out += [[f"{key}_{r}", title, res, depth, list(extra)] for r in runs]
    return out


def main():
    gate = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    for rnd in ROUNDS:
        p = gate / f"cells_{rnd}.json"
        p.write_text(json.dumps(cells(rnd), indent=1) + "\n")
        print(f"{p.name}: {len(cells(rnd))} cells")
    return 0


if __name__ == "__main__":
    sys.exit(main())
