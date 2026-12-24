#!/usr/bin/env python3
r"""mkcells.py - the 094n shadow-FIFO P2 step's cells (clean-room lane, OUR h5 Glide on .124; 2026-12-24).

ONE Glide for every cell - glide3x_h5_094n_p2_c_8da9eb23.dll, staged beside each game by the lanes
(V56K_CLEANROOM_GLIDE) - and the ARM is the cell's own process environment (v56k_bench --env, which reaches
only that game's launch batch):

  m0  FX_GLIDE_SHADOWFIFO=0   off. Said explicitly, so a value stored in a Glide key can never apply
  m1  FX_GLIDE_SHADOWFIFO=1   the shadow and the trickle (P2): whole packets at Glide's own room checks while
                              the model of the posted-write buffer has room; the cap and the sync points as P1

and every cell, the off ones included, FX_GLIDE_SHADOWFIFO_LOG=C:\RETRO_AGENT\cr\sf_<cell>.log. The DLL writes
that file only when the switch asks for the shadow, so an m0 cell must leave NO file and an m1 cell its v2
line: that is how sfstep.py judge proves each arm ran. The cells pass the defaults (L 940, BW 230, slice 896,
cap 16 KB, the aliased mirror) by passing nothing - except Unreal Gold, whose cells (both arms, so the two
environments differ in the switch alone) pass FX_GLIDE_SHADOWFIFO_ALIAS=0 and FX_GLIDE_SHADOWFIFO_CAP=0x40000:
a plain mirror and a 256 KB cap, so a texture burst fits under the cap (design 7.2; the aliased mirror's cap
is at most 32 KB, h5sfCapMax).

The arms alternate ABBA, pair by pair - m0 m1 | m1 m0 | m0 m1 ... - so a drift in time falls on both alike.
A warm-up (m0) opens every title's block: a cold first run reads low. The Quake II captures run three per arm,
m0 m1 m1 m0 m0 m1, so q2diff.py has a stable set per arm.

    mkcells.py           write the cells files beside this script
    mkcells.py --check   exit 1 if a cells file differs from what this would write
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOGDIR = "C:\\RETRO_AGENT\\cr"
ARMS = {"m0": "0", "m1": "1"}
Q3 = ["--cvar", "r_ext_compressed_textures=0"]
RT = ["--cvar", "r_textureMode=GL_LINEAR_MIPMAP_NEAREST", "--cvar", "r_ext_compressed_textures=1",
      "--cvar", "nextdemo=quit"]
# TSE: FX_GLIDE_STATS=1 only buys the 60 s close (v56k_bench close_wait_s), as P1's gate
TSE = ["--env", "FX_GLIDE_STATS=1"]
UG_KNOBS = ["--env", "FX_GLIDE_SHADOWFIFO_ALIAS=0", "--env", "FX_GLIDE_SHADOWFIFO_CAP=0x40000"]

# round -> [(prefix, lane, res, depth, extra, pairs, warm-ups)], in the round's order
ROUNDS = {
    "rt":  [("rt16", "rtcw:allours", "1024x768", 16, RT, 5, 1)],
    "q3":  [("q3_16", "quake3:allours", "1024x768", 16, Q3, 3, 1)],
    "tse": [("tse", "serioussam2:opengl-speed+ours", "1024x768", 32, TSE, 3, 1)],
    "ue1": [("ug", "unrealgold:glide+ours", "1024x768", 16, UG_KNOBS, 2, 1)],
}
# v56k_shots runs after the RtCW and Quake III rounds: (game, depth) and the arm order of its runs
SHOTS = [("quake2", 32)]
SHOT_ORDER = ["m0", "m1", "m1", "m0", "m0", "m1"]


def order(pairs):
    """[(arm, n)]: m0 m1, then m1 m0, alternating (ABBA) - `pairs` pairs, so each arm runs `pairs` times"""
    out, seen = [], {a: 0 for a in ARMS}
    for b in range(pairs):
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
    for prefix, lane, res, depth, extra, pairs, warm in ROUNDS[rnd]:
        for w in range(warm):
            out.append(cell(f"{prefix}_warm{w + 1 if w else ''}", "m0", lane, res, depth, extra))
        for arm, n in order(pairs):
            out.append(cell(f"{prefix}_{arm}_{n}", arm, lane, res, depth, extra))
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
