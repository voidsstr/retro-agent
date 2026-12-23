#!/usr/bin/env python3
r"""mkcells.py - the 094m shadow-FIFO gate's cells (clean-room lane, OUR h5 Glide on .124; 2026-12-23).

ONE Glide for every cell - glide3x_h5_094m_shadow_c_f202aa9a.dll, staged beside each game by the
lanes (V56K_CLEANROOM_GLIDE) - and the ARM is the cell's own process environment (v56k_bench --env,
which reaches only that game's launch batch):

  m0  FX_GLIDE_SHADOWFIFO=0   off. Said explicitly, so a value stored in a Glide key can never apply
  m2  FX_GLIDE_SHADOWFIFO=2   the shadow; copies at the sync points and the cap
  m3  FX_GLIDE_SHADOWFIFO=3   the shadow; a drain at every packet end (the bisect mode)

and every cell, the off ones included, FX_GLIDE_SHADOWFIFO_LOG=C:\RETRO_AGENT\cr\sf_<cell>.log. The
DLL writes that file only when the switch asks for the shadow (an `at=open` line when it arms or
refuses, an `at=close` line at grSstWinClose), so an m0 cell must leave NO file and an m2/m3 cell must
leave its line: that is how sfstep.py judge proves each arm ran.

The arms alternate cell by cell, m0 m2 m3 | m3 m2 m0 | m0 m2 m3 ..., so a drift in time falls on all
three alike. A warm-up (m0) opens every title's block: a cold first run reads low. Counter-Strike opens the
boot and climbs for about 8 runs after every reboot (43, 56, 60, 61, 70, 80, 87, then 104-130 fps;
remaining-work.md, b4815918), so it gets NINE warm-ups (review 2, 2026-12-23) - with two, its timed cells sat
inside the climb and each arm's spread was about 50 %. The captures run three per arm,
m0 m2 m3 m3 m2 m0 m0 m2 m3, so q2diff.py has a stable set per arm (as the 094k gate after its review).

    mkcells.py           write the cells files beside this script
    mkcells.py --check   exit 1 if a cells file differs from what this would write
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOGDIR = "C:\\RETRO_AGENT\\cr"
ARMS = {"m0": "0", "m2": "2", "m3": "3"}
Q3 = ["--cvar", "r_ext_compressed_textures=0"]
RT = ["--cvar", "r_textureMode=GL_LINEAR_MIPMAP_NEAREST", "--cvar", "r_ext_compressed_textures=1",
      "--cvar", "nextdemo=quit"]
D3 = ["--max-run", "1800", "--cvar", "image_useNormalCompression=1"]
# TSE: FX_GLIDE_STATS=1 only buys the 60 s close (v56k_bench close_wait_s, EXIT_FILE_ENV). Nothing in this
# stack reads it (no "FX_GLIDE_STATS" string in the 094m DLL, nor in ICD 0.1.100 or 0.1.104). At 10 s TSE
# was FORCE-killed in about half its runs (094i, 094k, icd0106q), and a forced end writes no `at=close`
# line. DOOM 3 needs nothing: the bench gives it 60 s itself (Doom3.close_allowance_s).
TSE = ["--env", "FX_GLIDE_STATS=1"]

# round -> [(prefix, lane, res, depth, extra, runs per arm, warm-ups)], in the round's order
ROUNDS = {
    "cs":  [("cs", "cs16:allours", "1024x768", 32, [], 3, 9)],
    "q2":  [("q2", "quake2:allours", "1024x768", 32, [], 3, 1)],
    "q3":  [("q3_16", "quake3:allours", "1024x768", 16, Q3, 3, 1),
            ("q3_32", "quake3:allours", "1024x768", 32, Q3, 3, 1)],
    "rt":  [("rt16", "rtcw:allours", "1024x768", 16, RT, 5, 1)],
    "tse": [("tse", "serioussam2:opengl-speed+ours", "1024x768", 32, TSE, 3, 1)],
    "d3":  [("d3", "doom3:allours", "640x480", 32, D3, 2, 1)],
    "ue1": [("ut", "ut99:glide+ours", "1024x768", 16, [], 2, 1),
            ("ug", "unrealgold:glide+ours", "1024x768", 16, [], 2, 1),
            ("dx", "deusex:glide+ours", "1024x768", 16, [], 2, 1)],
}
# the AA round - in the gate by default since review 1 (run_gate.sh; AA_ROUND=0 or a file NO_AA_ROUND leaves it
# out), its own clean boot at cfg 7 (4 chips, 4x): the shadow must
# REFUSE there (refused=aa: the forced AA pixel format makes grPixelSample 4 before _grShadowOpen runs), so
# every cell asks for it, the warm-up too
AA = [("aa_q3", "quake3:allours", "1024x768", 16, Q3)]
# v56k_shots runs after the timed rounds: (game, depth) and the arm order of its runs
SHOTS = [("quake2", 32), ("quake3", 16)]
SHOT_ORDER = ["m0", "m2", "m3", "m3", "m2", "m0", "m0", "m2", "m3"]


def order(runs):
    """[(arm, n)]: m0 m2 m3, then reversed, alternating - runs blocks, so every arm runs `runs` times"""
    out, seen = [], {a: 0 for a in ARMS}
    for b in range(runs):
        for arm in (list(ARMS) if b % 2 == 0 else list(ARMS)[::-1]):
            seen[arm] += 1
            out.append((arm, seen[arm]))
    return out


def env(arm, name):
    return ["--env", f"FX_GLIDE_SHADOWFIFO={ARMS[arm]}", "--env", f"FX_GLIDE_SHADOWFIFO_LOG={LOGDIR}\\sf_{name}.log"]


def cell(name, arm, lane, res, depth, extra):
    return [name, lane, res, depth, list(extra) + env(arm, name)]


def cells_of(rnd):
    out = []
    for prefix, lane, res, depth, extra, runs, warm in ROUNDS[rnd]:
        for w in range(warm):
            # v56k_aa_round: a title's first cell must be <prefix>_warm; later warm-ups _warm2, _warm3 ...
            out.append(cell(f"{prefix}_warm{w + 1 if w else ''}", "m0", lane, res, depth, extra))
        for arm, n in order(runs):
            out.append(cell(f"{prefix}_{arm}_{n}", arm, lane, res, depth, extra))
    return out


def aa_cells():
    out = []
    for prefix, lane, res, depth, extra in AA:
        out.append(cell(f"{prefix}_warm", "m2", lane, res, depth, extra))
        out.append(cell(f"{prefix}_m2_1", "m2", lane, res, depth, extra))
        out.append(cell(f"{prefix}_m3_1", "m3", lane, res, depth, extra))
    return out


def shots():
    """[(name, game, depth, arm)] in run order"""
    out = []
    for game, depth in SHOTS:
        seen = {a: 0 for a in ARMS}
        for arm in SHOT_ORDER:
            seen[arm] += 1
            out.append((f"shot_{game}_{arm}_{seen[arm]}", game, depth, arm))
    return out


def files():
    f = {f"cells_{r}.json": cells_of(r) for r in ROUNDS}
    f["cells_aa.json"] = aa_cells()
    f["shots.json"] = [[n, g, d, a, env(a, n)] for n, g, d, a in shots()]
    return {k: json.dumps(v, indent=1) + "\n" for k, v in f.items()}


def main(argv):
    want = files()
    if argv[1:] == ["--check"]:
        bad = [k for k, v in want.items() if not (HERE / k).is_file() or (HERE / k).read_text() != v]
        print("cells: " + ("every file is mkcells.py's" if not bad else "DIFFERENT: " + ", ".join(bad)))
        return 1 if bad else 0
    if argv[1:]:
        print(__doc__)
        return 2
    for k, v in want.items():
        (HERE / k).write_text(v)
    print(f"wrote {', '.join(sorted(want))}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
