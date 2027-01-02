#!/usr/bin/env python3
"""mkcells.py - the plan of the ICD 0.1.107 gate (perf_0102/icd0107trilin, clean-room lane, 2027-01-02):
every piece (one v56k_aa_round.py invocation), its arm and its cells, written as cells_<piece>.json and
pieces.txt. The plan is data, so run_step.sh and gatesum.py read the same files; --check says whether
the committed files are this plan (run_step.sh refuses to start otherwise).

    mkcells.py --write <step dir>      write cells_*.json and pieces.txt
    mkcells.py --check <step dir>      exit 1 unless the files on disk are exactly what --write writes

ARMS: A = 0.1.106-pgo124h 5599d4d2 (the deployed ship candidate), B = 0.1.107-pgo124h db0685a6 (the
same recipe and profile on the 0.1.107 source), Z = B with RETROGL_TRILINEAR=0 (the opt-out).
Rounds A1, B, A2 (A B A). The first piece safe-reboots into cfg 5; every other is --no-reboot.

CELLS. The smoke set is perf_1229/deploy0106pgo/cells_smoke.json's seven titles, same args: their
texture filtering is pinned BILINEAR where the bench pins it (Quake III and RtCW rows; Quake II's
default gl_texturemode is GL_LINEAR_MIPMAP_NEAREST), so the new default does not apply there and B
must equal A. Serious Sam TSE and Counter-Strike 1.6 choose their own filtering. UT99 runs Glide
through g2on3 and loads no ICD: it is the box-drift control. The trilinear set asks for
GL_LINEAR_MIPMAP_LINEAR where the dither applies: perf_1219/trilin/cells_trilin4.json's three cells
(RtCW x16 and x32, Quake III x32, same cvars), where cull3 measured the dither's cost.
A round's A cells: one timed run a title; B's: two (so A1 + A2 = 2 A runs against 2 B runs).
"""
import json
import sys
from pathlib import Path

RT_BI = ["--cvar", "r_textureMode=GL_LINEAR_MIPMAP_NEAREST", "--cvar", "r_ext_compressed_textures=1",
         "--cvar", "nextdemo=quit"]
RT_TRI = ["--cvar", "r_textureMode=GL_LINEAR_MIPMAP_LINEAR", "--cvar", "r_ext_compressed_textures=1",
          "--cvar", "nextdemo=quit"]
Q3_BI = ["--cvar", "r_ext_compressed_textures=0"]
Q3_TRI = ["--cvar", "r_textureMode=GL_LINEAR_MIPMAP_LINEAR", "--cvar", "r_ext_compressed_textures=1"]
# title key -> (bench title, res, depth, args); the order is deploy0106pgo's smoke order
SMOKE = [("tse", "serioussam2:opengl-speed", "1024x768", 32, []),
         ("rt16", "rtcw:retrogl", "1024x768", 16, RT_BI),
         ("q3_16", "quake3:retrogl", "1024x768", 16, Q3_BI),
         ("q3_32", "quake3:retrogl", "1024x768", 32, Q3_BI),
         ("cs", "cs16", "1024x768", 32, []),
         ("ut", "ut99:glide", "1024x768", 16, []),
         ("q2", "quake2:retrogl", "1024x768", 32, [])]
TRI = [("rt16t", "rtcw:retrogl", "1024x768", 16, RT_TRI),
       ("rt32t", "rtcw:retrogl", "1024x768", 32, RT_TRI),
       ("q3t32", "quake3:retrogl", "1024x768", 32, Q3_TRI)]
OPTOUT = ["--env", "RETROGL_TRILINEAR=0"]
# the rounds: (round, arm, timed runs a title)
ROUNDS = [("a1", "A", 1), ("b", "B", 2), ("a2", "A", 1)]


def cell(label, t, extra=()):
    return [label, t[1], t[2], t[3], list(t[4]) + list(extra)]


def plan():
    """[(piece, arm, reboot, [cells])] in run order."""
    out = []
    for rnd, arm, n in ROUNDS:
        tag = "b" if arm == "B" else rnd           # a1 / b / a2 in the cell labels
        cells = []
        for t in SMOKE:
            cells.append(cell(f"{t[0]}_warm", t))
            cells += [cell(f"{t[0]}_{tag[0]}{i if arm == 'B' else tag[1]}", t) for i in range(1, n + 1)]
        out.append((f"smoke_{rnd}", arm, not out, cells))
        for t in TRI:
            cs = [cell(f"{t[0]}_warm", t)]
            cs += [cell(f"{t[0]}_{tag[0]}{i if arm == 'B' else tag[1]}", t) for i in range(1, n + 1)]
            out.append((f"tri_{rnd}_{t[0]}", arm, False, cs))
        if arm == "B":
            for t in TRI:
                cs = [cell(f"{t[0]}_warm", t, OPTOUT)] + [cell(f"{t[0]}_z{i}", t, OPTOUT) for i in (1, 2)]
                out.append((f"tri_z_{t[0]}", "Z", False, cs))
    return out


def files():
    f = {}
    lines = ["# <piece> <arm A|B|Z> <reboot 1|0> <cells file> - written by checks/mkcells.py --write"]
    for piece, arm, reboot, cells in plan():
        name = f"cells_{piece}.json"
        f[name] = json.dumps(cells, indent=1) + "\n"
        lines.append(f"{piece} {arm} {int(reboot)} {name}")
    f["pieces.txt"] = "\n".join(lines) + "\n"
    return f


def main(argv):
    if len(argv) != 3 or argv[1] not in ("--write", "--check"):
        raise SystemExit(__doc__)
    d = Path(argv[2])
    want = files()
    if argv[1] == "--write":
        for old in d.glob("cells_*.json"):
            if old.name not in want:
                old.unlink()
        for n, text in want.items():
            (d / n).write_text(text)
        print(f"wrote {len(want)} files ({len(want) - 1} pieces)")
        return 0
    bad = [n for n, text in want.items() if not (d / n).is_file() or (d / n).read_text() != text]
    bad += [p.name for p in d.glob("cells_*.json") if p.name not in want]
    if bad:
        print("NOT THE PLAN: " + ", ".join(sorted(bad)))
        return 1
    print(f"plan OK: {len(want) - 1} pieces")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
