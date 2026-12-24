#!/usr/bin/env python3
"""mkcells.py - writes the cells and pieces files of the ICD 0.1.106 PGO step on .124 (clean-room lane,
2026-12-23). A copy of perf_1223/icd0106/checks/mkcells.py with the training round added in front;
the twelve gate rounds and their cells are that gate's, unchanged.

    python3 checks/mkcells.py [<step folder>]          (default: this file's parent's parent)
    python3 checks/mkcells.py --check [<step folder>]  exit 1 when a file there differs from the plan

Arms: T = the INSTRUMENTED build opengl32_retail_v0.1.106-gen_fe275ffe.dll (this folder, pgo_build.sh
gen: 88d45a2 + -fprofile-generate=C:/pgo + the dump hook fxpgo.c), A = plain ICD 0.1.106 8b5f1da7
(perf_1223/icd0106), B = the PGO+LTO build trained on .124 (pgo_build.sh use, built by the step from
the profile training wrote). v56k_bench reads V56K_CLEANROOM_ICD once per process and v56k_aa_round
passes its own environment to every cell, so the arm changes only between ROUNDS (pieces). Thirteen
rounds in TWO clean cfg 5 boots (the review, 2026-12-23: run_step.sh lets cs_a1's first piece
safe-reboot too - the training force-kills TSE and DOOM 3, and after a forced kill Counter-Strike runs
22-32 % slower for the rest of the boot, retro-3dfx FINDINGS 2026-12-22 21:15):

    train (T, its own clean cfg 5 boot)   one cell per kind of gate cell, each a piece of its own:
         tq2_32_warm  trt16_warm  tq3_32_warm  tq3_16_warm  ttse_warm  td3_warm  tcs_warm
    cs_a1 (A, the gate's clean cfg 5 boot)  cs_b (B)  cs_a2 (A)   Counter-Strike 1.6
    main_a1 (A)  main_b (B)  main_a2 (A)                         Quake II, RtCW, Quake III 32 and 16
    tse_a1 (A)  d3_a1 (A)  tse_b (B)  d3_b (B)  tse_a2 (A)  d3_a2 (A)   Serious Sam TSE and DOOM 3 LAST

Training. Each training cell runs the gate cell's own title, mode and arguments once on T, so the
profile describes the paths the gate times. Its fps is instrumented, NOT a result. Every name ends in
_warm because v56k_aa_round refuses a cell list whose first cell of a title is not *_warm, and none of
them is a counted run. Each is a piece of its own so the step can read C:\\pgo after it (pgobox.py
snap) and stop before the next when its counts did not arrive. Counter-Strike trains LAST. That was
for the gate's first round (Counter-Strike) to start with CS's files in the cache instead of after
DOOM 3 and TSE (perf_1223/cswarm: a CS run after TSE read 62.3 fps; slow CS runs wait on disk reads).
Since the review the gate starts in a boot of its own, which empties the cache, so the order no longer
reaches the gate; it is kept, and the first round keeps the 0.1.106 gate's 9 warm-ups (CS needs about
9 runs after a reboot, perf_1222/icd0105_rtcs).

The gate rounds, warm-ups, counted runs and pieces are perf_1223/icd0106's (its checks/mkcells.py
says why: Counter-Strike first among them, DOOM 3 and TSE last, 9 CS warm-ups in the first round and 4
after each system-ICD swap, 1 warm-up for every other title; 2 counted runs per A round and 4 in B, 1
and 2 for DOOM 3 and TSE; every Quake III 32-bit and DOOM 3 cell a P piece of its own, paging counters
read around it; Quake III 16-bit the last piece of a main round). pieces_<round>.txt:
"<piece> <P|-> <cell,cell,...>".
"""
import json
import sys
from pathlib import Path

Q3 = ["--cvar", "r_ext_compressed_textures=0"]
RT = ["--cvar", "r_textureMode=GL_LINEAR_MIPMAP_NEAREST", "--cvar", "r_ext_compressed_textures=1",
      "--cvar", "nextdemo=quit"]
D3 = ["--max-run", "1800", "--cvar", "image_useNormalCompression=1"]
CS = ("cs", "cs16", "1024x768", 32, [])
MAIN = [("q2_32", "quake2:retrogl", "1024x768", 32, []),
        ("rt16", "rtcw:retrogl", "1024x768", 16, RT),
        ("q3_32", "quake3:retrogl", "1024x768", 32, Q3),
        ("q3_16", "quake3:retrogl", "1024x768", 16, Q3)]          # last: its log block is kept
TSE = ("tse", "serioussam2:opengl-speed", "1024x768", 32, [])
D3ROW = ("d3", "doom3:retrogl", "640x480", 32, D3)
# the training cells: the gate's rows under a "t" key, in training order (Counter-Strike last)
TRAIN = [("t" + key, title, res, depth, extra)
         for key, title, res, depth, extra in (MAIN + [TSE, D3ROW, CS])]

# round -> (arm, [(row, warm-ups, counted run names)], pieces)
# pieces: [(piece, page reads 0/1, [title keys whose cells it runs] or "each:<key>" = one piece a cell
#          of that key, "each:*" = one piece a cell)]
ROUNDS = {}


def _r(name, arm, rows, pieces):
    ROUNDS[name] = (arm, rows, pieces)


_r("train", "T", [(row, 1, []) for row in TRAIN], [("each", 0, "each:*")])
CS_WARM_FIRST = 9      # the gate's first Counter-Strike round (icd0106: about 9 runs after a reboot)
CS_WARM_SWAP = 4       # each later one, after a system-ICD swap in a warm boot
_r("cs_a1", "A", [(CS, CS_WARM_FIRST, ["a1", "a2"])], [("all", 0, ["cs"])])
_r("cs_b", "B", [(CS, CS_WARM_SWAP, ["b1", "b2", "b3", "b4"])], [("all", 0, ["cs"])])
_r("cs_a2", "A", [(CS, CS_WARM_SWAP, ["a3", "a4"])], [("all", 0, ["cs"])])
for rnd, arm, runs in (("main_a1", "A", ["a1", "a2"]), ("main_b", "B", ["b1", "b2", "b3", "b4"]),
                       ("main_a2", "A", ["a3", "a4"])):
    _r(rnd, arm, [(row, 1, runs) for row in MAIN],
       [("q2rt", 0, ["q2_32", "rt16"]), ("each", 1, "each:q3_32"), ("q316", 0, ["q3_16"])])
for rnd, arm, runs in (("tse_a1", "A", ["a1"]), ("tse_b", "B", ["b1", "b2"]), ("tse_a2", "A", ["a2"])):
    _r(rnd, arm, [(TSE, 1, runs)], [("all", 0, ["tse"])])
for rnd, arm, runs in (("d3_a1", "A", ["a1"]), ("d3_b", "B", ["b1", "b2"]), ("d3_a2", "A", ["a2"])):
    _r(rnd, arm, [(D3ROW, 1, runs)], [("each", 1, "each:d3")])

GATE_ORDER = ("cs_a1", "cs_b", "cs_a2", "main_a1", "main_b", "main_a2",
              "tse_a1", "d3_a1", "tse_b", "d3_b", "tse_a2", "d3_a2")
ORDER = ("train",) + GATE_ORDER
assert tuple(sorted(ORDER)) == tuple(sorted(ROUNDS)), "ORDER and ROUNDS disagree"


# the training round's cells whose title stages no ICD (v56k_bench: CS16 and SeriousSam have no stage_icd):
# run_step.sh puts arm T in system32 with restore_icd.py before each (sysicd T)
TRAIN_SYSICD = ("ttse_warm", "tcs_warm")


def sysicd_first(rnd, i, piece):
    """does the step put the round's arm in system32 (restore_icd.py, no guard) before this piece?
    Every Counter-Strike and TSE round's first piece (the 0.1.106 gate's rule), and the training round's
    TSE and Counter-Strike cells."""
    if rnd == "train":
        return piece in TRAIN_SYSICD
    return i == 0 and rnd.startswith(("cs_", "tse_"))


def warm_names(key, n):
    """cs_warm, cs_warm2, ... - v56k_aa_round: a title's first cell ends in _warm"""
    return [f"{key}_warm"] + [f"{key}_warm{i}" for i in range(2, n + 1)]


def cells(rnd):
    _arm, rows, _pieces = ROUNDS[rnd]
    out = []
    for (key, title, res, depth, extra), warm, runs in rows:
        out += [[w, title, res, depth, list(extra)] for w in warm_names(key, warm)]
        out += [[f"{key}_{r}", title, res, depth, list(extra)] for r in runs]
    return out


def key_of(name):
    """q3_16_a1 -> q3_16, cs_warm3 -> cs, d3_b2 -> d3, tq2_32_warm -> tq2_32"""
    return name.split("_warm")[0] if "_warm" in name else name.rsplit("_", 1)[0]


def pieces(rnd):
    """[(piece, page reads 0/1, [cell names])] in run order; every cell exactly once"""
    _arm, _rows, plan = ROUNDS[rnd]
    names = [c[0] for c in cells(rnd)]
    out = []
    for piece, pr, what in plan:
        if what == "each:*":
            out += [(n, pr, [n]) for n in names]
        elif isinstance(what, str) and what.startswith("each:"):
            k = what.split(":", 1)[1]
            out += [(n, pr, [n]) for n in names if key_of(n) == k]
        else:
            out.append((piece, pr, [n for n in names if key_of(n) in what]))
    got = [n for _p, _r, ns in out for n in ns]
    assert sorted(got) == sorted(names) and len(got) == len(set(got)), (rnd, got, names)
    order = {n: i for i, n in enumerate(names)}
    assert got == sorted(got, key=order.get), f"{rnd}: the pieces do not run the cells in file order"
    return out


def files():
    """{file name: text} - everything this plan writes"""
    out = {}
    for rnd in ORDER:
        out[f"cells_{rnd}.json"] = json.dumps(cells(rnd), indent=1) + "\n"
        out[f"pieces_{rnd}.txt"] = "".join(f"{p} {'P' if pr else '-'} {','.join(ns)}\n" for p, pr, ns in pieces(rnd))
    return out


def main():
    args = [a for a in sys.argv[1:] if a != "--check"]
    gate = Path(args[0]) if args else Path(__file__).resolve().parents[1]
    bad = 0
    for name, text in files().items():
        p = gate / name
        if "--check" in sys.argv:
            if not p.is_file() or p.read_text() != text:
                print(f"!!! {name} is not the plan (python3 checks/mkcells.py writes it)")
                bad = 1
        else:
            p.write_text(text)
            print(f"{name}: {text.count(chr(10)) if name.startswith('pieces') else len(json.loads(text))}"
                  f" {'piece(s)' if name.startswith('pieces') else 'cells'}")
    if "--check" in sys.argv and not bad:
        print(f"mkcells --check: the {len(ORDER)} rounds' cells and pieces files are the plan")
    return bad


if __name__ == "__main__":
    sys.exit(main())
