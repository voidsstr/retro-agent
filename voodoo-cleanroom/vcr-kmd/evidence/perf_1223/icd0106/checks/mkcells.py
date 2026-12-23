#!/usr/bin/env python3
"""mkcells.py - writes the ICD 0.1.106 gate's cells and pieces files (clean-room lane, 2026-12-23).

    python3 checks/mkcells.py [<gate folder>]      (default: this file's parent's parent)
    python3 checks/mkcells.py --check [<gate folder>]   exit 1 when a file there differs from the plan

Arms: A = ICD 0.1.105 a73eb2b5 (perf_1221/icd0105), B = ICD 0.1.106 8b5f1da7 (this folder: 0.1.105 merged
with 0.1.106-quality, plus the LOD-bias early exit). v56k_bench reads V56K_CLEANROOM_ICD once per
process and v56k_aa_round passes its own environment to every cell, so the arm changes only between
ROUNDS. Twelve rounds in ONE cfg 5 boot, A B A per title group, in this order:

    cs_a1 (A, the clean cfg 5 boot)  cs_b (B)  cs_a2 (A)             Counter-Strike 1.6 FIRST
    main_a1 (A)  main_b (B)  main_a2 (A)                             Quake II, RtCW, Quake III 32 and 16
    tse_a1 (A)  d3_a1 (A)  tse_b (B)  d3_b (B)  tse_a2 (A)  d3_a2 (A)   Serious Sam TSE and DOOM 3 LAST

Why this order. Counter-Strike runs first, before anything the bench may force-close: the 0.1.105
gate read it 22-32 % slower after forced TSE kills in the same boot (retro-3dfx FINDINGS 2026-12-22
21:15). perf_1222/icd0105_rtcs then found those slow runs inside the warm-up CS needs after any reboot,
and neither showed nor ruled out a forced kill's part; running CS first costs nothing either way. In
the 0.1.106-quality gate DOOM 3 was force-killed after all 7 of its runs and TSE after 4 of 7, so those
two run last. Master's bench (3288fa10) gives DOOM 3 60 s to close; TSE still gets 10 s.

Warm-ups. Counter-Strike starts COLD after a reboot and takes about eight runs to reach full speed
(icd0105_rtcs: 0.1.105, the A arm, after three safe-reboots with no forced kill before them ran
43 57 60 61 70 80 87 | 47 60 63 61 77 85 104 127 | 43 60 60 62 67 87 112 130 fps, run by run). So the
boot's first round, cs_a1, has CS_WARM_FIRST = 9 warm-ups: its timed runs are the boot's 10th and
11th. After a swap of the system ICD in a warm boot it took 1-2 runs (rtcs sys_104: 108 128 ...,
sys_105b: 117 130 ...), so cs_b and cs_a2 have CS_WARM_SWAP = 4 each. g106sum.py gives Counter-Strike
NO speed verdict when a CS round's first timed run is more than 3 % below that round's fastest run,
warm-ups included (the 0.1.105 gate's gatesum rule, over warm-ups too). Every other title: 1 warm-up
per round. Counted runs: 2 per A round, 4 in B, so A runs a1 a2 (first A round) ... a3 a4 (last),
B b1 ... b4 (DOOM 3 and TSE: 1 per A round, 2 in B), and g106sum.py pairs a1-b1 ... - A's runs sit on
both sides of B's.

A round runs as one or more PIECES, each one v56k_aa_round invocation (--only <its cells>, its own
--outdir round_<round>/<piece>). A piece marked P has XP's hard page-read counter read right before
and right after it (pagereads.py): every Quake III 32-bit cell and every DOOM 3 cell is a piece of
its own, so the reads bracket exactly one cell. pieces_<round>.txt: "<piece> <P|-> <cell,cell,...>".
Quake III 16-bit stays the LAST piece of a main round, so the C:\\retrogl.log block left after the
round is a timedemo of known length (the I7 check).
The cell arguments are those of the 0.1.106-quality gate (perf_1222/icd0106q) and the 0.1.105 gate's
Counter-Strike cells (perf_1221/icd0105) without its local Glide: every arm here runs over the box's
system32 Glide, as in the 0.1.106-quality gate.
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

# round -> (arm, [(row, warm-ups, counted run names)], pieces)
# pieces: [(piece, page reads 0/1, [title keys whose cells it runs] or "each:<key>" = one piece a cell)]
ROUNDS = {}


def _r(name, arm, rows, pieces):
    ROUNDS[name] = (arm, rows, pieces)


CS_WARM_FIRST = 9      # the boot's first Counter-Strike round: about 9 runs after a reboot (above)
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

ORDER = ("cs_a1", "cs_b", "cs_a2", "main_a1", "main_b", "main_a2",
         "tse_a1", "d3_a1", "tse_b", "d3_b", "tse_a2", "d3_a2")
assert tuple(sorted(ORDER)) == tuple(sorted(ROUNDS)), "ORDER and ROUNDS disagree"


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
    """q3_16_a1 -> q3_16, cs_warm3 -> cs, d3_b2 -> d3"""
    return name.split("_warm")[0] if "_warm" in name else name.rsplit("_", 1)[0]


def pieces(rnd):
    """[(piece, page reads 0/1, [cell names])] in run order; every cell exactly once"""
    _arm, _rows, plan = ROUNDS[rnd]
    names = [c[0] for c in cells(rnd)]
    out = []
    for piece, pr, what in plan:
        if isinstance(what, str) and what.startswith("each:"):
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
