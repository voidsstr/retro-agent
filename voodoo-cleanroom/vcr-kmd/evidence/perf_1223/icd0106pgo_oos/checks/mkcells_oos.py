#!/usr/bin/env python3
r"""mkcells_oos.py - writes the cells and pieces files of the OUT-OF-SAMPLE PGO step on .124 (clean-room
lane, 2026-12-24), and the table of what each cell plays (oos_plan.txt). A copy of the in-sample step's
checks/mkcells.py (perf_1223/icd0106pgo) with other cells, no training round and no page-read pieces;
the round, piece and file formats are that file's, unchanged.

    python3 checks/mkcells_oos.py [<step folder>]          (default: this file's parent's parent)
    python3 checks/mkcells_oos.py --check [<step folder>]  exit 1 when a file there differs from the plan,
                                                           or when a cell plays what the training played

Arms: A = plain ICD 0.1.106 8b5f1da7, B = 0.1.106-pgo124h 5599d4d2 - the in-sample step's PGO+LTO build,
trained on .124 on the cells of ../icd0106pgo/cells_train.json and found faster there (Quake III
1024x768x16 +4.17 %, Serious Sam TSE +4.15 %, DOOM 3 640x480 +9.28 %, all CONFIRMED). Those gains are
IN-SAMPLE: B was timed on the very titles, demos and modes it was trained on. This step times B
against A on cells the training never ran.

WHAT THE TRAINING RAN (cells_train.json, each title once on the instrumented build): Quake II demo1.dm2
1024x768x32; RtCW wolfbench 1024x768x16; Quake III `demo four` 1024x768x32 and 1024x768x16; Serious Sam
TSE auto-demo0001 1024x768x32 (speed preset); DOOM 3 demo1 640x480x32; Counter-Strike cs16_bench
1024x768x32. Every cell below differs from every one of those in what it plays - game folder, demo,
or mode (width x height x depth): --check derives the three from v56k_bench's own title classes (the
config or launch line each one sends) and refuses a cell that equals a training cell. The AXIS says
which of the three differs from the nearest training cell:

    q2d2     quake2d2:retrogl              1024x768x32  demo   demo2.dm2 (map waste2), not demo1.dm2
    q2_16    quake2:retrogl                1024x768x16  mode   demo1.dm2 at 16 bpp, not 32
    q3_640   quake3:retrogl                640x480x32   mode   demo four at 640x480, not 1024x768
    rt_640   rtcw:retrogl                  640x480x16   mode   wolfbench at 640x480, not 1024x768
    tsed2    serioussam2_d2:opengl-speed   1024x768x32  demo   TSE auto-demo0002, not auto-demo0001
    tfe      serioussam_mp1:opengl-quality 1024x768x16  title  The First Encounter (auto-demoMP0001)

DROPPED BY THE USER, 2026-12-28 (before the run): d3_1024 doom3:retrogl 1024x768x32 (mode, demo1 at
1024x768, not 640x480). The user said that day that DOOM 3 and Counter-Strike: Source are abandoned on
the V5 6000, so the step does not run its DOOM 3 cell. It is kept in DROPPED, out of ROWS and ORDER:
no d3_* round, cells file or pieces file is part of the plan, oos_plan.txt names it as dropped, and
oossum.py reports it as "dropped by the user" - never as a missing cell or a failure. --check refuses
a cells_/pieces_ file of a round that is not in ORDER (a stale cells_d3_*.json would otherwise sit
beside the plan looking live).

A MODE cell runs the training's demo through mostly the same code at another size or depth (16 bpp
does take other pixel paths in the ICD than 32): a gain there says less about generalisation than a
new demo or a new game does. The README says so beside the answer.

Rounds (A B A, the in-sample step's order; arm = the ICD every cell of the round stages or finds):

    main_a1 (A)  main_b (B)  main_a2 (A)            Quake II (both cells), Quake III, RtCW
    ss_a1 (A)  ss_b (B)  ss_a2 (A)                  Serious Sam (TSE, TFE)
    (d3_a1 d3_b d3_a2, which sat between them, were dropped with DOOM 3 on 2026-12-28)

Counted runs: a1 a2 in main_a1 and a3 a4 in main_a2, b1 ... b4 in main_b (the in-sample's 2-4-2); the
Serious Sam cells a1 / b1 b2 / a2, one A run each side of B (the in-sample's TSE).
One warm-up (*_warm) before every title in every round - v56k_aa_round refuses a cell list whose first
cell for a title (the part of its title before ":") is not *_warm, and quake2d2 / quake2 and
serioussam2_d2 / serioussam_mp1 are four titles to it. Warm-ups are never counted.

Pieces (pieces_<round>.txt: "<piece> - <cell>", one v56k_aa_round invocation each, `--only <cell>`
against the round's whole cells file): ONE CELL A PIECE, in every round. The step takes one boxbusy.py
look before every piece and clears and fetches the ICD log around it, so with one cell a piece a person
who sits down at .124 between two cells gets no further game launch and no forced close: the next look
stops the step (review of 2026-12-24 - a 10-cell Quake II piece ran about 5 min, and a 6-cell Serious
Sam piece about 21 min, past one look). One cell is also one game image, which the step's put-back must
know (games_gone.py --mine), and DOOM 3's "guid set to" log line is redacted after each DOOM 3 cell (the
bench deletes C:\retrogl.log as it stages each DOOM 3 run). --only keeps v56k_aa_round's warm-up rule
whole: load_cells checks the full cells file before --only filters it. Every piece is named after its
cell. No page-read pieces: page reads were an in-sample question.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[5]
TRAIN = HERE.parents[1] / "icd0106pgo" / "cells_train.json"

Q3 = ["--cvar", "r_ext_compressed_textures=0"]                    # the in-sample's Quake III arguments
RT = ["--cvar", "r_textureMode=GL_LINEAR_MIPMAP_NEAREST", "--cvar", "r_ext_compressed_textures=1",
      "--cvar", "nextdemo=quit"]                                    # the in-sample's RtCW arguments
D3 = ["--max-run", "1800", "--cvar", "image_useNormalCompression=1"]   # the in-sample's DOOM 3 arguments

# key -> (title spec, WxH, depth, extra bench args, axis, the library's evidence for what it plays)
L = r"\\192.168.1.122\files\Files\Games-Library"
ROWS = {
    "q2d2": ("quake2d2:retrogl", "1024x768", 32, [], "demo",
             rf"{L}\Quake2Complete\baseq2\pak0.pak: demos/demo2.dm2 140969 B (protocol 26, maps/waste2.bsp,"
             " 'Pumping Station 1')"),
    "q2_16": ("quake2:retrogl", "1024x768", 16, [], "mode",
              rf"{L}\Quake2Complete\baseq2\pak0.pak: demos/demo1.dm2 132293 B (protocol 26, map base2)"),
    "q3_640": ("quake3:retrogl", "640x480", 32, Q3, "mode",
               rf"{L}\Quake3-TeamArena\baseq3\pak6.pk3 demos/four.dm_66 and pak8.pk3 demos/four.dm_68,"
               " 152158 B each (the only demo the 1.32 exe plays there)"),
    "rt_640": ("rtcw:retrogl", "640x480", 16, RT, "mode",
               r"scripts\benchmarks\demos\wolfbench.dm_60 27146 B (the bench's own demo; game tree "
               rf"{L}\ReturnToCastleWolfenstein, WolfMP.exe 1077310 B)"),
    "tsed2": ("serioussam2_d2:opengl-speed", "1024x768", 32, [], "demo",
              rf"{L}\SeriousSamSecondEncounter\Demos\auto-demo0002.dem 2592877 B (NEVER played by the bench"
              " on .124 before this step)"),
    "tfe": ("serioussam_mp1:opengl-quality", "1024x768", 16, [], "title",
            rf"{L}\SeriousSamFirstEncounter\Demos\auto-demoMP0001.dem 1645431 B (run on .124 2026-12-15,"
            " perf_1215/reinventfx/tfe_mp1_cfg5)"),
}
# rows the step had, dropped before the run: key -> (the row as it was, date, who, why). Not in ROWS, so
# no round, cells file, pieces file or speed verdict has them; oos_plan.txt and oossum.py name them.
DROPPED = {
    "d3_1024": (("doom3:retrogl", "1024x768", 32, D3, "mode",
                 rf"{L}\Doom3\base\pak000.pk4: demos/demo1.demo 74967621 B"),
                "2026-12-28", "the user",
                "DOOM 3 and Counter-Strike: Source are abandoned on the V5 6000"),
}
MAIN = ("q2d2", "q2_16", "q3_640", "rt_640")
SS = ("tsed2", "tfe")

# round -> (arm, [(row key, warm-ups, counted run names)], pieces)
# pieces: [(piece, 0, [row keys whose cells it runs] or "each:<key>" = one piece a cell of that key)].
# This step uses "each:" for every key: one cell a piece, so one look before every cell (see above).
ROUNDS = {}


def _r(name, arm, rows, pieces):
    ROUNDS[name] = (arm, rows, pieces)


for rnd, arm, runs in (("main_a1", "A", ["a1", "a2"]), ("main_b", "B", ["b1", "b2", "b3", "b4"]),
                       ("main_a2", "A", ["a3", "a4"])):
    _r(rnd, arm, [(k, 1, runs) for k in MAIN], [("each", 0, f"each:{k}") for k in MAIN])
for rnd, arm, runs in (("ss_a1", "A", ["a1"]), ("ss_b", "B", ["b1", "b2"]), ("ss_a2", "A", ["a2"])):
    _r(rnd, arm, [(k, 1, runs) for k in SS], [("each", 0, f"each:{k}") for k in SS])

ORDER = ("main_a1", "main_b", "main_a2", "ss_a1", "ss_b", "ss_a2")      # d3_a1 d3_b d3_a2 dropped 2026-12-28
assert tuple(sorted(ORDER)) == tuple(sorted(ROUNDS)), "ORDER and ROUNDS disagree"

# the game image a piece's cells start (games_gone.py --mine; v56k_bench Title.proc, lower case)
IMAGE = {"q2d2": "quake2.exe", "q2_16": "quake2.exe", "q3_640": "quake3.exe", "rt_640": "wolfmp.exe",
         "tsed2": "serioussam.exe", "tfe": "serioussam.exe"}


def sysicd_first(rnd, i, piece):
    """does the step put the round's arm in system32 (restore_icd.py, no guard) before this piece? Every
    Serious Sam round's first piece: v56k_bench's SeriousSam stages no ICD, it draws with system32's."""
    return i == 0 and rnd.startswith("ss_")


def warm_names(key, n):
    """q3_640_warm, q3_640_warm2, ... - v56k_aa_round: a title's first cell ends in _warm"""
    return [f"{key}_warm"] + [f"{key}_warm{i}" for i in range(2, n + 1)]


def cells(rnd):
    _arm, rows, _pieces = ROUNDS[rnd]
    out = []
    for key, warm, runs in rows:
        title, res, depth, extra = ROWS[key][:4]
        out += [[w, title, res, depth, list(extra)] for w in warm_names(key, warm)]
        out += [[f"{key}_{r}", title, res, depth, list(extra)] for r in runs]
    return out


def key_of(name):
    """q3_640_a1 -> q3_640, tsed2_warm -> tsed2, d3_1024_b2 -> d3_1024"""
    return name.split("_warm")[0] if "_warm" in name else name.rsplit("_", 1)[0]


def pieces(rnd):
    """[(piece, 0, [cell names])] in run order; every cell exactly once"""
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
    for _p, _r, ns in out:
        assert len({IMAGE[key_of(n)] for n in ns}) == 1, f"{rnd}/{_p}: more than one game image in a piece"
        assert ns == [_p], f"{rnd}/{_p}: a piece must be one cell, named after it (one look before each cell)"
    return out


def piece_image(rnd, piece):
    """the one game image the piece's cells start"""
    for p, _r, ns in pieces(rnd):
        if p == piece:
            return IMAGE[key_of(ns[0])]
    raise KeyError(f"{rnd}/{piece}")


def plays(title, res, depth):
    """(game folder, demo, WxHxD) a cell plays, read off v56k_bench's own title class: the config or the
    launch line it sends the game. Offline: imports the bench and builds the title, nothing else."""
    sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
    import v56k_bench as b
    tid, _, api = title.partition(":")
    t = b.TITLES[tid](api) if api else b.TITLES[tid]()
    w, h = (int(x) for x in res.split("x"))
    if isinstance(t, b.Quake2):
        demo = re.search(r"demomap (\S+)", t.bench_cfg()).group(1)
    elif isinstance(t, b.Quake3):
        demo = re.search(r"(?m)^demo (\S+)", t.bench_cfg()).group(1)
    elif isinstance(t, b.SeriousSam):
        demo = t.demo or "auto-demo0001"
    elif isinstance(t, b.CS16):
        demo = t.DEMO
    else:                                   # RtCW, DOOM 3: the demo is on the launch line
        m = re.search(r"\+demo (\S+)|\+timedemo (\S+)", t.launch_bat(w, h, depth, {}))
        demo = m.group(1) or m.group(2)
    return (str(t.root).lower(), Path(demo.lower()).stem if "." in demo else demo.lower(), f"{res}x{depth}")


def oos_check():
    """-> [problem]: a cell playing what a training cell played (or a training file that cannot be read)"""
    try:
        train = json.loads(TRAIN.read_text())
    except (OSError, ValueError) as e:
        return [f"{TRAIN} cannot be read ({e}): out-of-sample cannot be checked"]
    seen = {plays(c[1], c[2], c[3]): c[0] for c in train}
    bad = []
    for key, (title, res, depth, *_rest) in ROWS.items():
        p = plays(title, res, depth)
        if p in seen:
            bad.append(f"{key} plays {p} - the training cell {seen[p]} played that (not out-of-sample)")
    return bad


def plan_text():
    """oos_plan.txt: one block a row - what it plays, its axis, the nearest training cell, the evidence"""
    try:
        train = json.loads(TRAIN.read_text())
    except (OSError, ValueError):
        train = []
    tp = [(c[0], plays(c[1], c[2], c[3])) for c in train]
    out = ["# the out-of-sample cells (checks/mkcells_oos.py writes this file; --check compares it)\n",
           "# key  title  mode  axis | plays: game folder | demo | WxHxD | the training's cells of that game\n"]
    for key, (title, res, depth, _extra, axis, ev) in ROWS.items():
        p = plays(title, res, depth)
        same_game = [(n, q) for n, q in tp if q[0] == p[0]]
        if same_game:
            near = "; ".join(f"{n}: {q[1]} {q[2]} (differs in "
                             + "/".join(w for w, a, b in zip(("demo", "mode"), q[1:], p[1:]) if a != b) + ")"
                             for n, q in same_game)
        else:
            near = "none - no training cell plays this game folder"
        out.append(f"{key} {title} {res}x{depth} {axis} | {p[0]} | {p[1]} | {p[2]} | training: {near}\n"
                   f"    library: {ev}\n")
    for key, ((title, res, depth, _extra, axis, _ev), when, who, why) in DROPPED.items():
        out.append(f"# DROPPED {when} by {who}, before the run: {key} {title} {res}x{depth} {axis} - {why};"
                   f" not run, no round\n")
    return "".join(out)


def files():
    """{file name: text} - everything this plan writes"""
    out = {}
    for rnd in ORDER:
        out[f"cells_{rnd}.json"] = json.dumps(cells(rnd), indent=1) + "\n"
        out[f"pieces_{rnd}.txt"] = "".join(f"{p} {'P' if pr else '-'} {','.join(ns)}\n" for p, pr, ns in pieces(rnd))
    out["oos_plan.txt"] = plan_text()
    return out


def main():
    args = [a for a in sys.argv[1:] if a != "--check"]
    gate = Path(args[0]) if args else HERE.parent
    bad = 0
    try:
        found = oos_check()
        made = files()
    except KeyError as e:          # v56k_bench.TITLES has no such title
        print(f"!!! v56k_bench.py has no title {e} - this step needs the bench's quake2d2 and serioussam2_d2"
              " titles (the step's own extension, tests/python/test_icd0106pgo_oos.py)")
        return 1
    for x in found:
        print(f"!!! {x}")
        bad = 1
    if "--check" in sys.argv:
        for p in sorted(gate.glob("cells_*.json")) + sorted(gate.glob("pieces_*.txt")):
            if p.name not in made:
                print(f"!!! {p.name} is not part of the plan (no round {p.stem.split('_', 1)[1]} in ORDER) - remove it")
                bad = 1
    for name, text in made.items():
        p = gate / name
        if "--check" in sys.argv:
            if not p.is_file() or p.read_text() != text:
                print(f"!!! {name} is not the plan (python3 checks/mkcells_oos.py writes it)")
                bad = 1
        else:
            p.write_text(text)
            what = ("rows" if name == "oos_plan.txt" else "piece(s)" if name.startswith("pieces") else "cells")
            n = (len(ROWS) if name == "oos_plan.txt" else text.count(chr(10)) if name.startswith("pieces")
                 else len(json.loads(text)))
            print(f"{name}: {n} {what}")
    if "--check" in sys.argv and not bad:
        print(f"mkcells_oos --check: the {len(ORDER)} rounds' cells and pieces files and oos_plan.txt are the"
              f" plan, and no cell plays what a training cell played")
    return bad


if __name__ == "__main__":
    sys.exit(main())
